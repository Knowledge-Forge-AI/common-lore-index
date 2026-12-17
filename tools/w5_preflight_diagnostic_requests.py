"""Measurement guest P: the document-only and query-only requests of the W5 preflight diagnostic (ADR 0244).

Recovery spec sections 4.1 and 5.1. P builds the guest's combined record tuple with the reused
``matched_document_records`` and ``matched_worker_queries``, runs the guest's ``0 < documents <= 80`` census and
``check_request_caps`` on it without sending it (``request_caps_passed``), and partitions it into R_D and R_Q. Each
carries the representation, publication and artifact-profile identities of ``build_matched_worker_request`` and its
own ``input_identity``, computed by that function's formula over its own records with the diagnostic plan digest.

The census is not applied to R_D itself, so a cohort with ``F6`` or ``F7`` can still be split and measured. P never
imports the worker output parser or receipt (directly; see the static test for the transitive chains its mandated
reuse brings in), never parses a response and never calls an executor.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from common_lore_index.ops.config_local import local_graph_binding
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.storage.semantic_candidates import digest_json
from retrieval_public_text_contracts import PrivateMarkerScope, SpanRow, require_scope
from retrieval_public_text_descriptors import PublicTextPreparation, prepare_public_text_generation
from retrieval_public_text_privacy import is_safe_public_excerpt
from retrieval_public_text_request import REQUEST_CAP_EXCEEDED, DualArmRequestRefusal, check_request_caps
from retrieval_semantic_experiment_contracts import canonical_json_bytes
from retrieval_semantic_generator_kernel import SemanticMode, SemanticText
from retrieval_semantic_generator_worker_contracts import ATTEMPT_ID_PATTERN, REQUEST_SCHEMA, WorkerRequestError
from retrieval_semantic_generator_worker_protocol import parse_worker_request
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_semantic_representation import validate_canonical_node_representations
from retrieval_w5_matched_exact import _require_request_documents, matched_study_profile
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_publications import MatchedPublications, ProvisioningPublications
from retrieval_w5_matched_worker_queries import matched_document_records, matched_worker_queries
from w5_rank_public_text_readback import decode_rank_text_rows, postgres_text_query

MAX_DOCUMENT_RECORDS = 80


@dataclass(frozen=True, slots=True)
class SplitRequests:
    """R_D and R_Q bytes with their record partitions, and the combined tuple's census and cap result."""

    document: bytes
    query: bytes
    document_records: tuple[SemanticText, ...]
    query_records: tuple[SemanticText, ...]
    request_caps_passed: bool


@dataclass(frozen=True, slots=True)
class MeasuredText:
    """The inputs of the section 5.3 exclusion join, from P's single rank-text read."""

    representations: tuple[Any, ...]
    rows: tuple[SpanRow, ...]
    run_id: int


def split_request_bytes(
    records: Sequence[SemanticText], *, attempt_id: str, plan_identity: str, publications: MatchedPublications,
    publication_identity: str, report_identity: str, artifact_profile_identity: str,
) -> bytes:
    """``build_matched_worker_request``'s encoding (``retrieval_w5_matched_exact.py:140-150``) over ``records``."""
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
    return request


def combined_caps_passed(documents: Sequence[SemanticText], records: Sequence[SemanticText], request_bytes: int) -> bool:
    """The guest's census and ``check_request_caps`` on the combined tuple; only a cap refusal is ``False``."""
    if not 0 < len(documents) <= MAX_DOCUMENT_RECORDS:
        return False
    try:
        check_request_caps(records, request_bytes=request_bytes)
    except DualArmRequestRefusal as refusal:
        if refusal.code == REQUEST_CAP_EXCEEDED:
            return False
        raise
    return True


def _attempt_id(attempt_id: object, scope: PrivateMarkerScope) -> str:
    require_match(type(attempt_id) is str and ATTEMPT_ID_PATTERN.fullmatch(attempt_id) is not None,
                  "matched_exact_worker_request")
    assert isinstance(attempt_id, str)
    require_match(not any(marker in attempt_id for marker in scope.markers), "matched_exact_worker_privacy")
    return attempt_id


def _sendable(raw: bytes, records: tuple[SemanticText, ...]) -> bytes:
    try:
        check_request_caps(records, request_bytes=len(raw))
        _, parsed = parse_worker_request(raw)
    except (DualArmRequestRefusal, WorkerRequestError):
        raise ValueError("matched_input:w5_diagnostic_split_request") from None
    require_match(parsed == records, "w5_diagnostic_split_request")
    return raw


def build_split_requests(
    capture: ProvisioningPublications, preparation: PublicTextPreparation, *, scope: PrivateMarkerScope,
    document_attempt_id: str, query_attempt_id: str, plan_sha256: str, artifact_profile_identity: str,
) -> SplitRequests:
    """R_D and R_Q under ``build_matched_worker_request``'s guards, without its census on R_D."""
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
    attempts = (_attempt_id(document_attempt_id, scope), _attempt_id(query_attempt_id, scope))
    require_match(attempts[0] != attempts[1], "w5_diagnostic_attempt_ids")
    matched_study_profile(artifact_profile_identity)
    plan_identity = digest_value(plan_sha256)
    documents = matched_document_records(preparation)
    _require_request_documents(publications, preparation, scope)
    queries = matched_worker_queries(publications)
    require_match(all(is_safe_public_excerpt(item.text, private_markers=scope.markers) for item in queries),
                  "matched_exact_worker_privacy")
    # The worker admits 1 to 500 records, so an empty partition cannot be sent: the diagnostic is then incomplete.
    require_match(bool(documents) and bool(queries), "w5_diagnostic_empty_partition")
    report_identity = str(digest_json(preparation.comparable_state()))

    def encode(records: Sequence[SemanticText], attempt_id: str) -> bytes:
        return split_request_bytes(records, attempt_id=attempt_id, plan_identity=plan_identity,
                                   publications=publications, publication_identity=publication_identity,
                                   report_identity=report_identity, artifact_profile_identity=artifact_profile_identity)

    combined = (*documents, *queries)
    caps = combined_caps_passed(documents, combined, len(encode(combined, attempts[0])))
    split = SplitRequests(_sendable(encode(documents, attempts[0]), documents),
                          _sendable(encode(queries, attempts[1]), queries), documents, queries, caps)
    publications.revalidate()
    return split


def measured_public_text(
    config: OpsConfig, *, pin: VerifiedPublicationPin, observer, readback_adapter, policy, scope,
) -> tuple[PublicTextPreparation, MeasuredText]:
    """``prepare_rank_public_text``, also returning the representation report and span rows it prepared from.

    The body equals ``w5_rank_public_text_readback.prepare_rank_public_text`` statement for statement except the
    representation reader, which keeps the report it returns, and the return (a unit test pins this by AST).
    """
    require_match(type(pin) is VerifiedPublicationPin and pin.is_factory_issued() and pin.backend == "postgresql",
                  "w5_rank_text_pin")
    graph, = (item for item in config.graphs if item.id == pin.graph_id)
    repository = str(local_graph_binding(graph).repository_identity)
    require_match(repository == pin.repository_identity, "w5_rank_text_repository")
    pin.revalidate_current()
    expected = {
        "run_id": pin.run_id, "generation": pin.generation, "publication_bundle_id": pin.publication_bundle_id,
        "snapshot_manifest_id": pin.snapshot_manifest_id, "extraction_receipt_id": pin.extraction_receipt_id,
        "graph_candidate_id": pin.graph_candidate_id, "publication_job_id": str(pin.receipt.attempt.job_id),
        "publication_attempt": int(pin.receipt.attempt.attempt), "snapshot_vector": [list(row) for row in pin.snapshot_vector],
    }
    rows = decode_rank_text_rows(observer.read_rank_text(config, graph, postgres_text_query(repository)), expected)
    pin.revalidate_current()
    reports: list[Any] = []
    read_representations = _keeping(reports, lambda: validate_canonical_node_representations(
        pin, accepted_nodes=rows.nodes, accepted_evidence=rows.evidence,
    ))
    preparation = prepare_public_text_generation(
        publication_pin=pin, readback_adapter=readback_adapter, policy=policy, scope=scope,
        read_representations=read_representations,
        read_v1_evidence=lambda: rows.evidence, read_span_rows=lambda: rows.spans,
    )
    require_match(len(reports) == 1, "w5_diagnostic_representation_read")
    return preparation, MeasuredText(tuple(reports[0].verified_entries), rows.spans, pin.run_id)


def _keeping(reports: list[Any], read: Callable[[], Any]) -> Callable[[], Any]:
    def reader() -> Any:
        report = read()
        reports.append(report)
        return report
    return reader
