"""Source-only matched vector reader over the owned PostgreSQL study catalog."""

from collections.abc import Callable
import math
from types import MappingProxyType

from common_lore_index.storage.authority import GraphRunId
from common_lore_index.storage.publication_readback import RunPublicationRecord
from common_lore_index.storage.semantic_candidates import CandidatePublication, digest_json
from retrieval_public_text_contracts import (
    PrivateMarkerScope, PublicTextRefusal, require_scope, validate_accepted_reference,
)
from retrieval_public_text_descriptors import PublicTextPreparation, _reference_matches_pin
from retrieval_public_text_excerpt import encode_model_text, map_excerpt
from retrieval_public_text_fusion import _descriptor_map, _project_bound_rows, _verified_vector_arm
from retrieval_public_text_privacy import is_safe_public_excerpt
from retrieval_public_text_request import ARM_PTX, check_request_caps
from retrieval_public_text_response import ArmSeal, SealedRecord, _arm_seal
from retrieval_public_text_study_catalog import StudyCatalog
from retrieval_public_text_study_entries import v2_entries
from retrieval_public_text_study_queries import StudyBatch, StudyQuery
from retrieval_public_text_study_schema import StudyEmbeddingProfile
from retrieval_semantic_experiment_contracts import canonical_json_bytes
from retrieval_semantic_generator_kernel import SemanticMode
from retrieval_semantic_generator_kernel_contracts import MODEL_REVISION
from retrieval_semantic_generator_output_receipt import VerifiedWorkerResponse
from retrieval_semantic_generator_worker_contracts import ATTEMPT_ID_PATTERN, REQUEST_SCHEMA, WorkerRequestError
from retrieval_semantic_generator_worker_protocol import parse_worker_request
from retrieval_supplement_primitives import digest_bytes
from retrieval_w5_matched_attempt import FitObservation, SlotPlan, publication_pair_sha256
from retrieval_w5_matched_baselines import MatchedBaselineReadiness
from retrieval_w5_matched_design import DRY_COHORT, Arm
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_postgres import MatchedPostgres
from retrieval_w5_matched_publications import MatchedPublications, ObservedPublication, ProvisioningPublications
from retrieval_w5_matched_vector_read import MatchedVectorRead, _issue_vector_read
from retrieval_w5_matched_worker_queries import (
    matched_document_records, matched_worker_queries, verify_matched_worker_generation,
)

_VECTOR_LIMIT = 20


def matched_study_profile(artifact_profile_identity: str) -> StudyEmbeddingProfile:
    """Use the same fixed worker identity for provision and ranking."""
    require_match(type(artifact_profile_identity) is str and artifact_profile_identity.startswith("sha256:"),
                  "matched_exact_artifact_profile")
    identity = digest_value(artifact_profile_identity.removeprefix("sha256:"))
    return StudyEmbeddingProfile(
        "BAAI/bge-small-en-v1.5", MODEL_REVISION, "cloe-bge-onnx-cpu", "v1:" + identity,
    ).validate()


def _require_document_scope(publications: MatchedPublications, preparation: PublicTextPreparation) -> None:
    require_match(
        all((doc.descriptor["source_binding_id"], doc.descriptor["source_relative_path"]) in publications.inventory
            for doc in preparation.documents),
        "matched_fit_document_scope",
    )


def _require_request_documents(
    publications: MatchedPublications, preparation: PublicTextPreparation, scope: PrivateMarkerScope,
) -> None:
    pin = publications.postgres
    reference = validate_accepted_reference(preparation.accepted_reference)
    require_match(
        (preparation.graph_id, preparation.backend, preparation.run_id, preparation.generation)
        == (pin.graph_id, pin.backend, pin.run_id, pin.generation) and _reference_matches_pin(reference, pin),
        "matched_exact_preparation",
    )
    sources = {(publications.binding_ids[item.binding], item.path): item for item in publications.inputs.files}
    snapshots = pin.snapshot_by_binding()
    expected = {"candidate_id": pin.graph_candidate_id, "receipt_identity": pin.receipt_identity,
                "policy_digest": pin.policy_digest, "privacy_scope_id": scope.scope_id,
                "accepted_reference": reference}
    keys = set()
    for document in preparation.documents:
        descriptor = document.descriptor
        binding, path = descriptor["source_binding_id"], descriptor["source_relative_path"]
        source = sources.get((binding, path))
        snapshot = snapshots.get(binding)
        key = (descriptor["canonical_key"], binding)
        require_match(
            key not in keys and source is not None and snapshot is not None
            and (descriptor["binding_revision"], descriptor["snapshot_id"]) == snapshot
            and descriptor["artifact_size_bytes"] == len(source.content)
            and descriptor["artifact_content_digest"] == "sha256:" + source.sha256
            and all(descriptor[name] == value for name, value in expected.items()),
            "matched_exact_document_provenance",
        )
        keys.add(key)
        assert source is not None
        span, _ = map_excerpt(source.content, descriptor["start_line"], descriptor["end_line"],
                              projected_raw_line_count=None, private_markers=scope.markers)
        require_match(span is not None, "matched_exact_worker_privacy")
        assert span is not None
        try:
            text = encode_model_text(key[0], descriptor["kind"], descriptor["display_name"], path,
                                     span.excerpt, private_markers=scope.markers)
        except PublicTextRefusal:
            raise ValueError("matched_input:matched_exact_worker_privacy") from None
        require_match(
            text == document.model_text and descriptor["model_text_bytes"] == len(text.encode("utf-8"))
            and all(descriptor[name] == value for name, value in span.public_fields().items()),
            "matched_exact_document_input",
        )


def build_matched_worker_request(
    capture: ProvisioningPublications, preparation: PublicTextPreparation, *, scope: PrivateMarkerScope,
    attempt_id: str, launch_plan_sha256: str, artifact_profile_identity: str,
) -> bytes:
    """Encode the bounded, grade-blind request before a study vector generation exists."""
    require_match(type(capture) is ProvisioningPublications and type(capture._pair) is MatchedPublications,
                  "matched_exact_provisioning_capture")
    publications = capture._pair
    publications.revalidate()
    require_match(publications.postgres_capture.vector_generation_id is None, "matched_exact_batch_already_bound")
    scope = require_scope(scope)
    publication_identity = str(digest_json(publications.postgres.to_dict()))
    require_match(
        type(preparation) is PublicTextPreparation and preparation._scope is scope
        and preparation.privacy_scope_id == scope.scope_id and preparation.publication_identity == publication_identity,
        "matched_exact_preparation",
    )
    require_match(type(attempt_id) is str and ATTEMPT_ID_PATTERN.fullmatch(attempt_id) is not None,
                  "matched_exact_worker_request")
    require_match(not any(marker in attempt_id for marker in scope.markers), "matched_exact_worker_privacy")
    matched_study_profile(artifact_profile_identity)
    plan_identity = digest_value(launch_plan_sha256)
    documents = matched_document_records(preparation)
    require_match(0 < len(documents) <= 80, "matched_exact_record_census")
    _require_request_documents(publications, preparation, scope)
    queries = matched_worker_queries(publications)
    records = (*documents, *queries)
    require_match(all(is_safe_public_excerpt(item.text, private_markers=scope.markers) for item in queries),
                  "matched_exact_worker_privacy")
    report_identity = str(digest_json(preparation.comparable_state()))
    request_records = [{"record_id": item.record_id, "text": item.text, "mode": SemanticMode(item.mode).value} for item in records]
    request = canonical_json_bytes({
        "schema": REQUEST_SCHEMA, "attempt_id": attempt_id,
        "input_identity": digest_json({
            "plan": plan_identity, "evaluator": publications.inputs.commitment.evaluation_sha256,
            "publication": publication_identity, "report": report_identity,
            "profile": artifact_profile_identity, "records": request_records,
        }),
        "representation_report_identity": report_identity, "publication_identity": publication_identity,
        "artifact_profile_identity": artifact_profile_identity, "records": request_records,
    })
    check_request_caps(records, request_bytes=len(request))
    try:
        _, parsed = parse_worker_request(request)
    except WorkerRequestError:
        raise ValueError("matched_input:matched_exact_worker_request") from None
    require_match(parsed == records, "matched_exact_worker_request")
    publications.revalidate()
    return request


def matched_worker_seal(
    publications: MatchedPublications, preparation: PublicTextPreparation, response: VerifiedWorkerResponse, *,
    request_sha256: str, controller_admission_sha256: str,
) -> tuple[ArmSeal, str, Callable[[SlotPlan], tuple[float, ...] | None]]:
    """Bind the accepted document and query census before deriving a batch seal."""
    generation, vectors, read_vector = verify_matched_worker_generation(
        publications, preparation, response, request_sha256=request_sha256,
        controller_admission_sha256=controller_admission_sha256,
    )
    docs = preparation.documents
    require_match(not generation.partial and not any(item.truncated for item in generation.embeddings),
                  "matched_exact_truncated")
    records = []
    for index, (record, observed, vector) in enumerate(zip(response.request_records, generation.embeddings, vectors, strict=True)):
        document = record.mode is SemanticMode.DOCUMENT
        task_id = None if document else record.record_id.removeprefix("query:")
        identity = docs[index].identity if document else str(digest_json(
            {"id": task_id, "evaluator": publications.inputs.commitment.evaluation_sha256}
        ))
        records.append((record, SealedRecord(
            record.record_id, ARM_PTX, observed.mode, identity, vector,
            observed.token_count_before_limit, observed.token_count_used, observed.overflow_chunks, observed.truncated,
        ), task_id))
    coverage = "partial" if preparation.exclusions or len(docs) < preparation.v1_verified_pair_count else "complete"
    seal = _arm_seal(ARM_PTX, records, coverage)
    identity = str(digest_json({"request": request_sha256, "report": response.report_sha256, "arm": seal.to_dict()}))
    return seal, identity, read_vector


def matched_worker_fit(
    publications: MatchedPublications, postgres: MatchedPostgres, preparation: PublicTextPreparation,
    response: VerifiedWorkerResponse, *, scope: PrivateMarkerScope, request_sha256: str,
    controller_admission_sha256: str, baseline_readiness: MatchedBaselineReadiness,
    expected_artifact_profile_identity: str, launch_plan_sha256: str | None = None,
) -> FitObservation:
    """Bind measured fit to the current captures before or after vector provisioning."""
    publications.revalidate()
    require_match(
        type(response) is VerifiedWorkerResponse and response.artifact_profile_identity == expected_artifact_profile_identity,
        "matched_exact_artifact_profile",
    )
    profile = matched_study_profile(response.artifact_profile_identity)
    require_match(type(preparation) is PublicTextPreparation, "matched_exact_preparation")
    _require_document_scope(publications, preparation)
    publications.require_postgres_reader(postgres)
    generation_id = publications.postgres_capture.vector_generation_id
    if generation_id is None:
        require_match(type(launch_plan_sha256) is str, "matched_exact_fit_plan")
        assert launch_plan_sha256 is not None
        request = build_matched_worker_request(
            ProvisioningPublications(publications), preparation, scope=scope, attempt_id=response.attempt_id,
            launch_plan_sha256=launch_plan_sha256, artifact_profile_identity=expected_artifact_profile_identity,
        )
        require_match(request_sha256 == digest_bytes(request), "matched_exact_fit_plan")
        generation, _, _ = verify_matched_worker_generation(
            publications, preparation, response, request_sha256=request_sha256,
            controller_admission_sha256=controller_admission_sha256,
        )
        require_match(generation.partial, "fusion_component_readiness")
    else:
        seal, seal_identity, _ = matched_worker_seal(
            publications, preparation, response, request_sha256=request_sha256,
            controller_admission_sha256=controller_admission_sha256,
        )
        _descriptor_map(preparation, seal, publications.postgres, scope)
        if postgres.study_catalog is None:
            require_match(publications.inputs.commitment.cohort == DRY_COHORT, "postgres_exact_catalog_binding")
        else:
            require_match(postgres.require_study_generation(
                input_identity=response.input_identity, seal_identity=seal_identity, profile_identity=profile.identity,
            ) == generation_id, "matched_exact_vector_generation")
        assert response.generation is not None
        generation = response.generation
    aliases = {publications.binding_ids[alias]: alias for alias in publications.inputs.public_bindings}
    documents: dict[tuple[str, str], list[int]] = {
        (item.binding, item.path): [] for item in publications.inputs.files
    }
    records = (item for item in generation.embeddings if item.mode is SemanticMode.DOCUMENT)
    for document, record in zip(preparation.documents, records, strict=True):
        desc = document.descriptor
        key = (aliases[desc["source_binding_id"]], desc["source_relative_path"])
        documents[key].append(record.token_count_before_limit)
    queries = {
        int(record.record_id.removeprefix("query:matched-")): record.token_count_before_limit
        for record in generation.embeddings if record.mode is SemanticMode.QUERY
    }
    require_match(type(baseline_readiness) is MatchedBaselineReadiness, "baseline_preflight_binding")
    fit = FitObservation(
        publications.inputs.commitment.evaluation_sha256,
        publication_pair_sha256(publications),
        MappingProxyType({key: tuple(counts) for key, counts in documents.items()}),
        MappingProxyType(queries),
        generation.cost.model_input_bytes,
        baseline_readiness.observations(publications),
    )
    if generation_id is None:
        object.__setattr__(fit, "_shortfall_binding", (id(fit), launch_plan_sha256))
    publications.revalidate()
    return fit


def provision_matched_worker_batch(
    capture: ProvisioningPublications, postgres: MatchedPostgres, *, catalog: StudyCatalog,
    preparation: PublicTextPreparation, scope: PrivateMarkerScope,
    response: VerifiedWorkerResponse, request_sha256: str, controller_admission_sha256: str,
    expected_artifact_profile_identity: str,
) -> None:
    """Import only sealed document vectors before binding the ranking capture."""
    require_match(type(capture) is ProvisioningPublications, "matched_exact_provisioning_capture")
    publications = capture._pair
    require_match(
        type(publications) is MatchedPublications and type(postgres) is MatchedPostgres
        and postgres.publication is publications.postgres and postgres.study_catalog is catalog,
        "matched_exact_postgres_binding",
    )
    require_match(
        type(response) is VerifiedWorkerResponse and response.artifact_profile_identity == expected_artifact_profile_identity,
        "matched_exact_artifact_profile",
    )
    profile = matched_study_profile(response.artifact_profile_identity)
    publications.require_postgres_reader(postgres)
    require_match(publications.postgres_capture.vector_generation_id is None, "matched_exact_batch_already_bound")
    seal, seal_identity, _ = matched_worker_seal(
        publications, preparation, response, request_sha256=request_sha256,
        controller_admission_sha256=controller_admission_sha256,
    )
    pin = publications.postgres
    _descriptor_map(preparation, seal, pin, scope)
    _require_document_scope(publications, preparation)
    publication = CandidatePublication(pin.repository_identity, RunPublicationRecord(GraphRunId(pin.run_id), pin.receipt))
    batch = StudyBatch(
        catalog.names.batch_id(pin.generation, ARM_PTX), pin.generation, ARM_PTX, profile, response.input_identity,
        seal_identity, seal.capability, v2_entries(seal, preparation, pin),
    )
    postgres._import_study_batch(catalog, batch, publication)


def bind_matched_exact_reader(
    publications: MatchedPublications, postgres: MatchedPostgres, *, catalog: StudyCatalog,
    preparation: PublicTextPreparation, scope: PrivateMarkerScope,
    response: VerifiedWorkerResponse, request_sha256: str, controller_admission_sha256: str,
    expected_artifact_profile_identity: str,
) -> Callable[[SlotPlan], MatchedVectorRead | None]:
    """Issue a receipt from owned SQL and admitted worker vectors, without caller-supplied rows."""
    require_match(
        type(publications) is MatchedPublications and type(postgres) is MatchedPostgres
        and postgres.publication is publications.postgres and postgres.study_catalog is catalog,
        "matched_exact_postgres_binding",
    )
    require_match(
        type(response) is VerifiedWorkerResponse and response.artifact_profile_identity == expected_artifact_profile_identity,
        "matched_exact_artifact_profile",
    )
    profile = matched_study_profile(response.artifact_profile_identity)
    publications.require_ranking_ready()
    publications.require_postgres_reader(postgres)
    seal, seal_identity, read_vector = matched_worker_seal(
        publications, preparation, response, request_sha256=request_sha256,
        controller_admission_sha256=controller_admission_sha256,
    )
    pin = publications.postgres
    descriptors = _descriptor_map(preparation, seal, pin, scope)
    _require_document_scope(publications, preparation)
    publication = CandidatePublication(pin.repository_identity, RunPublicationRecord(GraphRunId(pin.run_id), pin.receipt))
    batch_id = catalog.names.batch_id(pin.generation, ARM_PTX)
    generation = postgres.require_study_generation(
        input_identity=response.input_identity, seal_identity=seal_identity, profile_identity=profile.identity,
    )
    require_match(generation == publications.postgres_capture.vector_generation_id, "matched_exact_vector_generation")

    def read(plan: SlotPlan) -> MatchedVectorRead | None:
        vector = read_vector(plan)
        if vector is None:
            return None
        selected = plan.selected_binding_ids
        queries = tuple(
            StudyQuery(catalog, batch_id, ARM_PTX, profile, publication, binding, vector, limit=_VECTOR_LIMIT)
            for binding in selected
        )
        readback = postgres.read_exact_study(queries, input_identity=response.input_identity, seal_identity=seal_identity)
        publications.revalidate(Arm.FUSION)
        if readback is None:
            return None
        rows = [row for group in readback.rows for row in group]
        require_match(
            all(type(row.get("distance")) in (int, float) and math.isfinite(row["distance"])
                and all(type(row.get(key)) is str for key in ("canonical_key", "source_binding_id", "input_digest"))
                for row in rows),
            "matched_exact_row_order",
        )
        rows.sort(key=lambda row: (
            row["distance"], row["canonical_key"].encode(), row["source_binding_id"].encode(), row["input_digest"].encode(),
        ))
        projection = _project_bound_rows(
            rows[:_VECTOR_LIMIT], preparation=preparation, descriptors=descriptors, seal=seal, pin=pin, scope=scope,
            task_id=f"matched-{plan.slot.ordinal:02}",
            task_sha256=str(digest_json({
                "request": request_sha256, "report": response.report_sha256,
                "ordinal": plan.slot.ordinal, "bindings": list(selected),
            })),
            selected=selected,
        )
        require_match(all(hit.file_key() in publications.inventory for hit, _, _ in projection.hits),
                      "matched_exact_hit_inventory")
        publications.revalidate(Arm.FUSION)
        observed = ObservedPublication(
            pin.publication_bundle_id, pin.snapshot_manifest_id, pin.run_id,
            vector_generation_id=readback.vector_generation_id,
        )
        publications.check_observed(plan.slot, observed, completed=False)
        return _issue_vector_read(plan, publications, _verified_vector_arm("exact_vector", projection, pin=pin, seal=seal),
                                  observed, owned_sql=True)

    return read
