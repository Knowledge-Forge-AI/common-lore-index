"""Synthetic vector and grade custody probes for the matched PostgreSQL integration case."""

import json
from collections.abc import Callable, Iterator, Mapping
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest
import retrieval_w5_matched_postgres as matched_pg
import retrieval_w5_matched_synthetic_vector as matched_vector
from common_lore_index.ops.config_records import OpsConfig
from retrieval_body_study_files import publish_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_views import MaterializedNativeView
from retrieval_public_text_contracts import PrivateMarkerScope, PublicTextDescriptor
from retrieval_public_text_descriptors import PublicTextPreparation
from retrieval_public_text_excerpt import model_text_input_digest
from retrieval_public_text_fusion import _ISSUED_PROJECTIONS, study_arm_id
from retrieval_public_text_request import ARM_PTX
from retrieval_public_text_response import ArmSeal
from retrieval_semantic_experiment_contracts import canonical_json_bytes
from retrieval_semantic_generator_kernel import SemanticMode
from retrieval_semantic_generator_worker_protocol import parse_worker_request
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_attempt import ClosedRanking, MatchedAttempt, SlotPlan, classify_preflight
from retrieval_w5_matched_baselines import attest_matched_baselines, execute_matched_fusion
from retrieval_w5_matched_design import ObservationState, Outcome, Postflight, Preflight
from retrieval_w5_matched_exact import build_matched_worker_request, matched_worker_fit, matched_worker_seal
from retrieval_w5_matched_grade_process import (
    GRADE_MEMBER,
    GraderRuntimeWitness,
    MatchedGradePlan,
    run_matched_grading,
)
from retrieval_w5_matched_launch import MatchedLaunchPlan, ranking_reservation
from retrieval_w5_matched_postgres import MatchedPostgres
from retrieval_w5_matched_publications import MatchedPublications, ProvisioningPublications
from retrieval_w5_matched_synthetic_vector import (
    project_synthetic_exact_arm,
    read_synthetic_exact_arm,
)
from retrieval_w5_matched_vector_read import MatchedVectorRead
from retrieval_w5_matched_worker_queries import matched_worker_queries

from common_lore_index_test_support.postgres_harness import PostgresCluster
from common_lore_index_test_support.retrieval_body_publication_fixture import (
    BodyStoreFixture,
)
from common_lore_index_test_support.retrieval_w5_matched_fixture import (
    make_synthetic_archives,
    synthetic_result,
    synthetic_tar,
)

from common_lore_index_test_support.w5_public_text_artifacts import synthetic_raw_component


def assert_matched_worker_shortfall(
    tmp_path: Path, plan: MatchedLaunchPlan, rank_authority: Path,
    provisioning: ProvisioningPublications, prepared: PublicTextPreparation,
    scope: PrivateMarkerScope, view: MaterializedNativeView, pg_reader: MatchedPostgres,
) -> None:
    """Verify a generated over-limit response closes without a vector generation or ranks."""
    shortfall_root = tmp_path / "shortfall"
    shortfall_root.mkdir(mode=0o700)
    shortfall_plan = replace(plan, attempt_owner=root_identity(shortfall_root))
    publish_member(rank_authority, f"reservation-{shortfall_plan.identity()}.json",
                   ranking_reservation(shortfall_plan, shortfall_plan.identity()))
    shortfall_request = assert_matched_worker_request(provisioning, prepared, scope, shortfall_plan.identity())
    shortfall_raw = synthetic_raw_component(
        tmp_path / "worker-shortfall", shortfall_request, truncated=frozenset({0}),
    )
    shortfall = shortfall_raw.parse()
    unprovisioned = provisioning._pair
    early_readiness = attest_matched_baselines(unprovisioned, view, pg_reader)
    with pytest.raises(ValueError, match="matched_exact_fit_plan"):
        matched_worker_fit(unprovisioned, pg_reader, prepared, shortfall, scope=scope,
                           request_sha256=shortfall.request_sha256,
                           controller_admission_sha256=shortfall_raw.digests["admission"],
                           baseline_readiness=early_readiness,
                           expected_artifact_profile_identity=shortfall.artifact_profile_identity,
                           launch_plan_sha256=plan.identity())
    early_fit = matched_worker_fit(
        unprovisioned, pg_reader, prepared, shortfall, scope=scope, request_sha256=shortfall.request_sha256,
        controller_admission_sha256=shortfall_raw.digests["admission"], baseline_readiness=early_readiness,
        expected_artifact_profile_identity=shortfall.artifact_profile_identity, launch_plan_sha256=shortfall_plan.identity(),
    )
    assert max(token for counts in early_fit.document_tokens.values() for token in counts) > 512
    assert classify_preflight(unprovisioned, early_fit) is Preflight.BELOW_FLOOR
    with pytest.raises(ValueError, match="fusion_component_readiness"):
        MatchedAttempt(unprovisioned, replace(early_fit), journal_root=shortfall_root,
                       launch_plan_sha256=shortfall_plan.identity())
    no_ranks = MatchedAttempt(
        unprovisioned, early_fit, journal_root=shortfall_root, launch_plan_sha256=shortfall_plan.identity(),
    )
    assert no_ranks.next_slot() is None
    closed = no_ranks.close(postflight=Postflight.VERIFIED)
    assert closed.preflight is Preflight.BELOW_FLOOR and len(closed.events) == 72
    assert all(event.state is ObservationState.UNSTARTED for event in closed.events)
    assert pg_reader().vector_generation_id is None
    with pytest.raises(ValueError, match="matched_exact_truncated"):
        matched_worker_seal(
            unprovisioned, prepared, shortfall, request_sha256=shortfall.request_sha256,
            controller_admission_sha256=shortfall_raw.digests["admission"],
        )


def assert_matched_worker_request(
    provisioning: ProvisioningPublications, prepared: PublicTextPreparation,
    scope: PrivateMarkerScope, plan_sha256: str,
) -> bytes:
    """Build and verify the generated worker request before the vector batch exists."""
    options = {
        "attempt_id": "matched-vector-integration",
        "launch_plan_sha256": plan_sha256,
        "artifact_profile_identity": "sha256:" + "2" * 64,
    }
    request = build_matched_worker_request(provisioning, prepared, scope=scope, **options)
    header, records = parse_worker_request(request)
    assert request == canonical_json_bytes(header)
    assert header["publication_identity"] == prepared.publication_identity
    assert tuple(record.text for record in records if record.mode is SemanticMode.DOCUMENT) == tuple(
        doc.model_text for doc in prepared.documents
    )
    assert request == build_matched_worker_request(provisioning, prepared, scope=scope, **options)
    other, _ = parse_worker_request(build_matched_worker_request(
        provisioning, prepared, scope=scope, **{**options, "launch_plan_sha256": "2" * 64},
    ))
    assert other["input_identity"] != header["input_identity"]
    with pytest.raises(ValueError, match="matched_exact_preparation"):
        build_matched_worker_request(
            provisioning, prepared, scope=PrivateMarkerScope.create(scope.markers), **options,
        )
    with pytest.raises(ValueError, match="matched_exact_document_input"):
        changed = replace(prepared.documents[0], _model_text="different public text")
        build_matched_worker_request(
            provisioning, replace(prepared, documents=(changed, *prepared.documents[1:])), scope=scope, **options,
        )
    document, *remaining = prepared.documents
    descriptor = document.descriptor
    model = json.loads(document.model_text)
    escaped_marker = "\\u0053" + scope.markers[0][1:]
    private_text = document.model_text.replace(json.dumps(model["excerpt"], ensure_ascii=False), '"' + escaped_marker + '"')
    assert json.loads(private_text)["excerpt"] == scope.markers[0]
    forged_descriptor = PublicTextDescriptor.from_mapping({
        **descriptor.to_dict(), "model_text_bytes": len(private_text.encode("utf-8")),
        "input_digest": model_text_input_digest(private_text),
    })
    forged = replace(document, _model_text=private_text, descriptor=forged_descriptor)
    with pytest.raises(ValueError, match="matched_exact_document_input"):
        build_matched_worker_request(
            provisioning, replace(prepared, documents=(forged, *remaining)), scope=scope, **options,
        )
    stale_descriptor = PublicTextDescriptor.from_mapping({**descriptor.to_dict(), "snapshot_id": "stale-snapshot"})
    for documents in ((replace(document, descriptor=stale_descriptor), *remaining), (document, document, *remaining)):
        with pytest.raises(ValueError, match="matched_exact_document_provenance"):
            build_matched_worker_request(provisioning, replace(prepared, documents=documents), scope=scope, **options)
    for attempt_id, reason in (("../bad", "matched_exact_worker_request"), (scope.markers[0], "matched_exact_worker_privacy")):
        with pytest.raises(ValueError, match=reason):
            build_matched_worker_request(provisioning, prepared, scope=scope, **{**options, "attempt_id": attempt_id})
    expected_queries = matched_worker_queries(provisioning._pair)
    assert tuple(record for record in records if record.mode is SemanticMode.QUERY) == expected_queries
    return request


def synthetic_vector_reader(
    *,
    read_query: Callable[[SlotPlan], tuple[float, ...] | None],
    vectors_by_slot: Mapping[int, tuple[float, ...]],
    vector_reads: list[int],
    pair: MatchedPublications,
    prepared: PublicTextPreparation,
    seal: ArmSeal,
    scope: PrivateMarkerScope,
    sqlite: BodyStoreFixture,
    seal_for: Callable[[PublicTextPreparation], ArmSeal],
    pg_reader: MatchedPostgres,
    monkeypatch: pytest.MonkeyPatch,
    vector_generation: list[str],
) -> Callable[[SlotPlan], MatchedVectorRead]:
    """Read synthetic vectors and exercise the first-read refusal boundaries."""
    def inert_vector(plan: SlotPlan) -> MatchedVectorRead:
        assert read_query(plan) == vectors_by_slot[plan.slot.ordinal]
        vector_reads.append(plan.slot.ordinal)
        synthetic = synthetic_result(pair, plan.slot)
        chosen = next(
            doc for doc in prepared.documents
            if doc.descriptor["source_binding_id"] == synthetic.hits[0].binding_id
            and doc.descriptor["source_relative_path"] == synthetic.hits[0].source_relative_path
        )
        descriptor = chosen.descriptor
        row = {
            "node_id": 1, "canonical_key": descriptor["canonical_key"], "kind": descriptor["kind"],
            "display_name": descriptor["display_name"], "confidence": "extracted", "conflict": False,
            "source_binding_id": descriptor["source_binding_id"], "input_digest": descriptor["input_digest"],
            "snapshot_id": descriptor["snapshot_id"], "descriptor_identity": chosen.identity, "distance": 0.0,
            "evidence": [{"evidence_key": descriptor["evidence_key"], "path": descriptor["source_relative_path"]}],
        }
        registered = set(_ISSUED_PROJECTIONS)
        arm = project_synthetic_exact_arm(plan, pair, (row,), preparation=prepared, seal=seal, scope=scope)
        assert arm.raw_file_hits == ((synthetic.hits[0], 1, descriptor["canonical_key"]),)
        assert arm.arm_id == study_arm_id("exact_vector", ARM_PTX)
        assert arm.selected_binding_ids == plan.selected_binding_ids
        assert not arm.incomplete and not arm.truncated
        assert set(_ISSUED_PROJECTIONS) == registered
        with pytest.raises(ValueError, match="synthetic_vector_bindings"):
            project_synthetic_exact_arm(
                replace(plan, selected_binding_ids=()), pair, (row,), preparation=prepared, seal=seal, scope=scope,
            )
        with pytest.raises(ValueError, match="public_text_descriptor_mismatch"):
            project_synthetic_exact_arm(
                plan, pair, (row | {"descriptor_identity": "sha256:" + "0" * 64},),
                preparation=prepared, seal=seal, scope=scope,
            )
        if len(vector_reads) == 1:
            sqlite_prepared = sqlite.public_text(scope)
            with pytest.raises(ValueError, match="public_text_publication_mismatch"):
                project_synthetic_exact_arm(
                    plan, pair, (row,), preparation=sqlite_prepared, seal=seal_for(sqlite_prepared), scope=scope,
                )

            partial_record = replace(
                seal.records[0], token_count_before_limit=600, token_count_used=512,
                overflow_chunks=1, truncated=True,
            )
            partial_seal = replace(
                seal, capability="token_partial", records=(partial_record, *seal.records[1:]),
                truncated_document_identities=(partial_record.source_identity,),
            )
            partial = project_synthetic_exact_arm(
                plan, pair, (row,), preparation=prepared, seal=partial_seal, scope=scope,
            )
            assert partial.incomplete and partial.truncated
            with pytest.raises(ValueError, match="vector_refused_or_truncated"):
                execute_matched_fusion(
                    plan, pair, pg_reader, read_exact_v2=lambda active: read_synthetic_exact_arm(
                        active, pair, (row,), preparation=prepared, seal=partial_seal, scope=scope,
                        observed=synthetic.publication,
                    ),
                )

            project_rows = matched_vector._project_bound_rows

            def outside_inventory(*args, **kwargs):
                valid = project_rows(*args, **kwargs)
                hit, rank, key = valid.hits[0]
                return replace(valid, hits=((replace(hit, source_relative_path="not-in-census.py"), rank, key),))

            with monkeypatch.context() as patch:
                patch.setattr(matched_vector, "_project_bound_rows", outside_inventory)
                with pytest.raises(ValueError, match="synthetic_vector_hit_inventory"):
                    project_synthetic_exact_arm(plan, pair, (row,), preparation=prepared, seal=seal, scope=scope)

            class DriftingRows(tuple[dict[str, object], ...]):
                def __iter__(self) -> Iterator[dict[str, object]]:
                    vector_generation[0] = "changed-after-admission"
                    return super().__iter__()

            try:
                with pytest.raises(ValueError, match="postgres_capture_drift"):
                    project_synthetic_exact_arm(
                        plan, pair, DriftingRows((row,)), preparation=prepared, seal=seal, scope=scope,
                    )
            finally:
                vector_generation[0] = "unit-model-unused"
            assert set(_ISSUED_PROJECTIONS) == registered
        return read_synthetic_exact_arm(
            plan, pair, (row,), preparation=prepared, seal=seal, scope=scope, observed=synthetic.publication,
        )

    return inert_vector


def assert_synthetic_grading_custody(
    *,
    plan: MatchedLaunchPlan,
    sealed: ClosedRanking,
    rank_authority: Path,
    grade_authority: Path,
    grade_root: Path,
    attempt_root: Path,
    custody: Path,
    grader_pair: MatchedPublications,
    tmp_path: Path,
) -> None:
    """Exercise the one-use grade release and reject substituted ranking and custody."""
    terminal = canonical_bytes({
        "schema": "cloe-w5-matched-ranking-terminal-v1", "mode": "synthetic", "stage": "cleanup",
        "report": {
            "plan_sha256": plan.identity(), "elapsed_ns": 0, "status": "ranking_complete",
            "cleanup": "proven", "planned_slots": 72, "ranked_slots": 64, "refused_slots": 8,
            "journal_sha256": sealed.journal_sha256, "journal_owner": sealed.owner_identity,
        },
    })
    publish_member(rank_authority, f"terminal-{plan.identity()}.json", terminal)
    grade_witness = GraderRuntimeWitness("d" * 64, "e" * 64, "f" * 64)
    grade_plan = MatchedGradePlan(
        plan.identity(), sha256(terminal).hexdigest(), "1" * 64, grade_witness,
        root_identity(grade_root), root_identity(grade_authority),
    )
    (grade_root / GRADE_MEMBER).write_bytes(synthetic_tar(make_synthetic_archives().grader))

    def grade(approved, authority=grade_authority, ranking_plan=plan):
        return json.loads(run_matched_grading(
            approved, expected_grade_plan_sha256=approved.identity(), ranking_plan=ranking_plan,
            ranking_authority_root=rank_authority, attempt_root=attempt_root, evaluator_root=custody,
            grade_root=grade_root, grade_authority_root=authority, publications=grader_pair,
            observe_runtime=lambda: grade_witness,
        ))

    report = grade(grade_plan)
    assert report["assessment"]["outcome"] == Outcome.NOT_DEMONSTRATED.value
    assert all("by_ordinal" not in row for row in report["assessment"]["contrasts"])
    with pytest.raises(ValueError, match="destination_exists"):
        grade(replace(grade_plan, operator_decision_sha256="2" * 64))
    replacement_authority = tmp_path / "replacement-authority"
    replacement_authority.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="grade_authority_binding"):
        grade(replace(grade_plan, authority_owner=root_identity(replacement_authority)), replacement_authority)
    assert not list(replacement_authority.iterdir())
    new_owner = root_identity(replacement_authority)
    rebound_plan = replace(plan, grade_authority_owner=new_owner)
    rebound_sha = rebound_plan.identity()
    rebound_terminal = json.loads(terminal)
    rebound_terminal["report"]["plan_sha256"] = rebound_sha
    rebound_raw = canonical_bytes(rebound_terminal)
    publish_member(rank_authority, f"terminal-{rebound_sha}.json", rebound_raw)
    rebound_grant = replace(
        grade_plan, ranking_plan_sha256=rebound_sha, ranking_terminal_sha256=sha256(rebound_raw).hexdigest(),
        authority_owner=new_owner,
    )
    with pytest.raises(ValueError, match="member_missing"):
        grade(rebound_grant, replacement_authority, rebound_plan)
    rebound_member = f"reservation-{rebound_sha}.json"
    rebound_reservation = ranking_reservation(rebound_plan, rebound_sha)
    wrong_reservation = rebound_reservation.replace(b'"planned_slots":72', b'"planned_slots":71')
    assert len(wrong_reservation) == len(rebound_reservation) and wrong_reservation != rebound_reservation
    publish_member(rank_authority, rebound_member, wrong_reservation)
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        grade(rebound_grant, replacement_authority, rebound_plan)
    (rank_authority / rebound_member).unlink()
    publish_member(rank_authority, rebound_member, rebound_reservation)
    with pytest.raises(ValueError, match="journal_event_correspondence"):
        grade(rebound_grant, replacement_authority, rebound_plan)
    assert not list(replacement_authority.iterdir())


def assert_live_capture_refusals(
    *,
    database: PostgresCluster,
    pg_reader: MatchedPostgres,
    postgres_home: Path,
    config: OpsConfig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Refuse when live publication, content, policy or configuration is no longer valid."""
    with monkeypatch.context() as patch:
        patch.setattr(matched_pg, "read_accepted_graph_publication", lambda *_args, **_kwargs: None)
        with pytest.raises(ValueError, match="postgres_accepted_missing"):
            pg_reader()

    # Losing all projected documents under the active generation is
    # an integrity violation, including when the authority row still exists.
    assert database.psql_scalar("""
            WITH removed AS (
                DELETE FROM cloe_lexical.documents RETURNING 1
            ) SELECT count(*) FROM removed
        """) == "24"
    with pytest.raises(ValueError, match="postgres_capture_content"):
        pg_reader()

    # A different generation policy receipt is a contradiction even when
    # the active publication, file census and content still match.
    assert database.psql_scalar("""
            WITH changed AS (
                UPDATE cloe_lexical.generations SET binding_policy_digests_json = '{}'
                WHERE state = 'published'
                RETURNING 1
            ) SELECT count(*) FROM changed
        """) == "1"
    with pytest.raises(ValueError, match="postgres_capture_identity"):
        pg_reader()

    config_path = postgres_home / config.config_files[0]
    original = config_path.read_bytes()
    config_path.write_bytes(original + b"\n")
    with pytest.raises(ValueError, match="postgres_config_drift"):
        pg_reader()
