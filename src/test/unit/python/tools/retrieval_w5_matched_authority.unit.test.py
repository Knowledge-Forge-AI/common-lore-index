"""Prove the exact split authority before evaluator or grading access."""

from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
from typing import cast

import pytest
from common_lore_index.ops.config_records import OpsConfig, OpsGraphConfig

from retrieval_body_study_journal_io import root_identity
from retrieval_public_text_sources import closure_identity
from retrieval_semantic_bridge_transport import ReadyEvent
from retrieval_semantic_experiment_bridge import ComponentExchange
from retrieval_semantic_generator_worker_contracts import CONTROLLER_ADMISSION_SCHEMA, REQUEST_SCHEMA
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_authority import PostgresAuthority, RankExitEvidence, SplitRuntimeAuthority
from retrieval_w5_matched_grade_plan import GRADE_PLAN_MEMBER, read_grading_plan
from retrieval_w5_matched_grade_process import GraderRuntimeWitness, MatchedGradePlan, run_matched_grading
from retrieval_w5_matched_grading_handoff import reopen_released_ranking
from retrieval_w5_matched_inputs import InputCommitment
from retrieval_w5_matched_launch import (
    MatchedLaunchPlan, MatchedRuntimeWitness, require_matched_worker_admission, run_matched_ranking,
)
from retrieval_w5_matched_publications import GradeConfigurationBinding, MatchedPublications
from retrieval_w5_matched_rank_plan import decode_ranking_plan, ranking_plan_identity, read_ranking_plan


@pytest.fixture
def rank_plan(tmp_path: Path) -> MatchedLaunchPlan:
    dirs = [tmp_path / name for name in ("attempt", "evaluator", "rank", "grade-authority")]
    for root in dirs:
        root.mkdir(mode=0o700)
    commitment = InputCommitment("synthetic-heldout-shape", "1" * 64, "2" * 64, "3" * 64, "4" * 64)
    witness = MatchedRuntimeWitness(*("a" * 64 for _ in range(7)))
    authority = SplitRuntimeAuthority(PostgresAuthority("b" * 64, "rank_fixture"),
                                      PostgresAuthority("c" * 64, "grade_fixture"), "d" * 64)
    attempt, evaluator, rank, grade = map(root_identity, dirs)
    return MatchedLaunchPlan(commitment, "held_out", "e" * 64, "f" * 64, witness,
                             attempt, evaluator, rank, grade, split_runtime=authority)


def test_rank_authorization_requires_exact_bytes_and_independent_scope(tmp_path: Path, rank_plan: MatchedLaunchPlan) -> None:
    raw = canonical_bytes(asdict(rank_plan))
    (tmp_path / "rank-plan.json").write_bytes(raw)
    digest = rank_plan.identity()
    assert read_ranking_plan(tmp_path, expected_plan_sha256=digest, mode="held_out") == rank_plan
    with pytest.raises(ValueError, match="rank_plan_mode"):
        decode_ranking_plan(raw, expected_plan_sha256=digest, mode="synthetic")
    with pytest.raises(ValueError, match="rank_plan_binding"):
        decode_ranking_plan(raw, expected_plan_sha256="0" * 64, mode="held_out")
    with pytest.raises(ValueError, match="wire_noncanonical"):
        decode_ranking_plan(raw + b" ", expected_plan_sha256=digest, mode="held_out")
    reused = replace(rank_plan, split_runtime=None)
    with pytest.raises(ValueError, match="split_authority_required"):
        decode_ranking_plan(canonical_bytes(asdict(reused)), expected_plan_sha256=reused.identity(), mode="held_out")


def test_observed_rank_identity_is_the_typed_plan_identity(rank_plan: MatchedLaunchPlan) -> None:
    raw = canonical_bytes(asdict(rank_plan))
    assert ranking_plan_identity(raw, mode="held_out") == rank_plan.identity() != sha256(raw).hexdigest()
    with pytest.raises(ValueError, match="rank_plan_mode"):
        ranking_plan_identity(raw, mode="synthetic")
    with pytest.raises(ValueError, match="wire_noncanonical"):
        ranking_plan_identity(raw + b" ", mode="held_out")
    legacy = canonical_bytes(asdict(replace(rank_plan, split_runtime=None)))
    for decode in (lambda: ranking_plan_identity(legacy, mode="held_out"),
                   lambda: decode_ranking_plan(legacy, expected_plan_sha256="0" * 64, mode="held_out")):
        with pytest.raises(ValueError, match="launch_split_authority_required"):
            decode()


@pytest.mark.parametrize("fault", ("same_login", "same_config"))
def test_roles_and_configuration_must_both_differ(fault: str) -> None:
    rank = PostgresAuthority("a" * 64, "rank_fixture")
    role = rank.login if fault == "same_login" else "grade_fixture"
    digest = rank.configuration_sha256 if fault == "same_config" else "b" * 64
    with pytest.raises(ValueError, match="split_authority_not_independent"):
        SplitRuntimeAuthority(rank, PostgresAuthority(digest, role), "c" * 64)


def test_split_grade_plan_binds_the_original_rank_exit(tmp_path: Path, rank_plan: MatchedLaunchPlan) -> None:
    split = rank_plan.split_runtime
    assert split is not None
    terminal = "8" * 64
    rank_exit = RankExitEvidence(rank_plan.identity(), terminal, 0, True)
    binding = GradeConfigurationBinding(split.rank.configuration_sha256, split.grade.configuration_sha256,
                                        "9" * 64, split)
    plan = MatchedGradePlan(rank_plan.identity(), terminal, rank_plan.operator_decision_sha256,
                           GraderRuntimeWitness("1" * 64, "2" * 64, "3" * 64),
                           (1, 42), rank_plan.grade_authority_owner, binding, rank_exit)
    raw = canonical_bytes(asdict(plan))
    path = tmp_path / GRADE_PLAN_MEMBER
    path.write_bytes(raw)
    digest = plan.identity()
    ranking_digest = rank_plan.identity()
    assert read_grading_plan(tmp_path, expected_plan_sha256=digest, expected_ranking_sha256=ranking_digest) == plan
    with pytest.raises(ValueError, match="grade_plan_binding"):
        read_grading_plan(tmp_path, expected_plan_sha256="0" * 64, expected_ranking_sha256=ranking_digest)
    with pytest.raises(ValueError, match="grade_plan_rank_binding"):
        read_grading_plan(tmp_path, expected_plan_sha256=digest, expected_ranking_sha256="0" * 64)
    path.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="wire_noncanonical"):
        read_grading_plan(tmp_path, expected_plan_sha256=digest, expected_ranking_sha256=ranking_digest)
    for changed in (None, replace(rank_exit, exit_status=1), replace(rank_exit, process_cleanup_verified=False),
                    replace(rank_exit, ranking_terminal_sha256="0" * 64)):
        with pytest.raises(ValueError, match="grade_rank_exit_evidence"):
            replace(plan, rank_exit=changed).identity()


@pytest.mark.parametrize("fault", ("legacy", "wrong_role", "wrong_artifact"))
def test_refused_rank_spends_no_reservation(tmp_path: Path, rank_plan: MatchedLaunchPlan, fault: str) -> None:
    split = rank_plan.split_runtime
    assert split is not None
    plan = replace(rank_plan, split_runtime=None) if fault == "legacy" else rank_plan
    rank = split.grade if fault == "wrong_role" else split.rank
    artifact = "0" * 64 if fault == "wrong_artifact" else split.release_artifact_sha256
    with pytest.raises(ValueError, match="launch_(split_authority_required|rank_authority|release_artifact)"):
        run_matched_ranking(plan, expected_plan_sha256=plan.identity(), evaluator_root=tmp_path / "evaluator",
                            attempt_root=tmp_path / "attempt", authority_root=tmp_path / "rank",
                            observe_runtime=lambda: plan.runtime, open_runtime=lambda _: pytest.fail("evaluator opened"),
                            cleanup_verified=lambda: pytest.fail("runtime started"),
                            observe_rank_authority=lambda: rank, observe_release_artifact=lambda: artifact)
    assert not list((tmp_path / "rank").iterdir())


def test_legacy_grader_refuses_non_synthetic_before_readback(tmp_path: Path, rank_plan: MatchedLaunchPlan) -> None:
    rank_plan = replace(rank_plan, split_runtime=None)
    plan = MatchedGradePlan(rank_plan.identity(), "0" * 64, rank_plan.operator_decision_sha256,
                            GraderRuntimeWitness("1" * 64, "2" * 64, "3" * 64),
                            (1, 42), rank_plan.grade_authority_owner)
    with pytest.raises(ValueError, match="grade_split_authority_required"):
        run_matched_grading(plan, expected_grade_plan_sha256=plan.identity(), ranking_plan=rank_plan,
                            ranking_authority_root=tmp_path / "rank", attempt_root=tmp_path / "attempt",
                            evaluator_root=tmp_path / "evaluator", grade_root=tmp_path / "absent",
                            grade_authority_root=tmp_path / "grade-authority", publications=cast(MatchedPublications, None),
                            observe_runtime=lambda: pytest.fail("grader runtime opened"))
    assert not list((tmp_path / "grade-authority").iterdir())


def test_publication_pin_refuses_an_unbound_observer_config_before_connecting(monkeypatch: pytest.MonkeyPatch) -> None:
    from retrieval_w5_matched_observer import CatalogObserver
    import retrieval_w5_matched_observer as observer
    from retrieval_public_text_study_schema import StudyNames

    names = StudyNames("sha256:" + "a" * 64)
    with pytest.raises(ValueError, match="observer_split_configuration_required"):
        CatalogObserver("grade_fixture", names, "rank_fixture")
    bound = CatalogObserver("grade_fixture", names, "rank_fixture", "a" * 64)
    monkeypatch.setattr(observer, "config_bytes", lambda _: "sha256:" + "b" * 64)
    monkeypatch.setattr(observer, "lexical_connection_scope", lambda *_a, **_kw: pytest.fail("connection opened"))
    with pytest.raises(ValueError, match="observer_publication_configuration"):
        bound.read_publication(cast(OpsConfig, None), cast(OpsGraphConfig, None), "SELECT 'fixture'")


def test_standalone_handoff_refuses_legacy_non_synthetic_authority(tmp_path: Path, rank_plan: MatchedLaunchPlan) -> None:
    legacy = replace(rank_plan, split_runtime=None)
    with pytest.raises(ValueError, match="grade_split_authority_required"):
        reopen_released_ranking(legacy, expected_plan_sha256=legacy.identity(), expected_terminal_sha256="0" * 64,
                                authority_root=tmp_path / "missing", attempt_root=tmp_path / "attempt",
                                publications=cast(MatchedPublications, None))


@pytest.mark.parametrize("use_binding", (True, False))
def test_legacy_grade_digest_will_not_carry_an_unchecked_rank_exit(rank_plan: MatchedLaunchPlan, use_binding: bool) -> None:
    grade_binding = GradeConfigurationBinding("a" * 64, "b" * 64, "c" * 64) if use_binding else None
    rank_exit = RankExitEvidence(rank_plan.identity(), "1" * 64, 0, True)
    plan = MatchedGradePlan(rank_plan.identity(), "1" * 64, rank_plan.operator_decision_sha256,
                           GraderRuntimeWitness("1" * 64, "2" * 64, "3" * 64),
                           (1, 42), rank_plan.grade_authority_owner, grade_binding, rank_exit)
    with pytest.raises(ValueError, match="grade_rank_exit_evidence"):
        plan.identity()


@pytest.mark.parametrize("fault", (
    "none", "operator", "plan_gate", "protocol_gate", "source", "admission", "request", "legacy_rank",
    "ready_type", "ready_nonce", "ready_attempt", "ready_length", "mutable_request", "duplicate_source", "malformed_source",
))
def test_worker_admission_requires_approved_ranking_authority(
    tmp_path: Path, rank_plan: MatchedLaunchPlan, fault: str,
) -> None:
    # All authority, input and worker identities in this exchange are generated.
    closure = {"fixture.py": "sha256:" + "1" * 64}
    plan = replace(rank_plan, runtime=replace(
        rank_plan.runtime, worker_source_sha256=closure_identity("worker", closure).removeprefix("sha256:"),
    ))
    if fault == "legacy_rank":
        plan = replace(plan, split_runtime=None)
    identities = {
        "input_identity": "sha256:" + "2" * 64,
        "representation_report_identity": "sha256:" + "3" * 64,
        "publication_identity": "sha256:" + "4" * 64,
        "artifact_profile_identity": "sha256:" + plan.runtime.artifact_profile_sha256,
    }
    attempt_id, nonce = "generated-matched-authority", "5" * 64
    request = canonical_bytes({
        "schema": REQUEST_SCHEMA, "attempt_id": attempt_id, **identities,
        "records": [{"record_id": "document:fixture", "text": "generated document", "mode": "document"}],
    })
    request_sha256 = "sha256:" + sha256(request).hexdigest()
    source = {"fixture.py": "sha256:" + "0" * 64} if fault == "source" else closure
    gates = {
        "matched_launch": "sha256:" + ("0" * 64 if fault == "plan_gate" else plan.identity()),
        "matched_protocol": "sha256:" + ("0" * 64 if fault == "protocol_gate" else plan.protocol_sha256),
    }
    operator = "sha256:" + ("0" * 64 if fault == "operator" else plan.operator_decision_sha256)
    raw = canonical_bytes({
        "schema": CONTROLLER_ADMISSION_SCHEMA, "phase": "generated-rank-proof", "scope": "generated fixture",
        "operator_authority_sha256": operator, "gate_references": gates,
        "bounded_component_execution_admitted": True, "request_sha256": request_sha256,
        "candidate_closure_digests": source, **identities,
    })
    digest = "sha256:" + sha256(raw).hexdigest()
    ready = ReadyEvent(nonce, attempt_id, f"{attempt_id}/fixture/request.json", request_sha256, len(request))
    if fault == "ready_type":
        ready = cast(ReadyEvent, object())
    if fault == "ready_nonce":
        ready = replace(ready, nonce="6" * 64)
    if fault == "ready_attempt":
        ready = replace(ready, attempt_id="another-attempt")
    if fault == "ready_length":
        ready = replace(ready, request_bytes=len(request) + 1)
    rows = tuple(source.items())
    if fault == "duplicate_source":
        rows += rows
    if fault == "malformed_source":
        rows = cast(tuple[tuple[str, str], ...], (("fixture.py",),))
    raw_request = cast(bytes, bytearray(request)) if fault == "mutable_request" else request
    exchange = ComponentExchange(attempt_id, nonce, tmp_path, raw_request, raw, digest, ready, rows)
    expected = {
        "expected_plan_sha256": plan.identity(), "expected_admission_sha256": "sha256:" + "0" * 64
        if fault == "admission" else digest,
    }
    expected_request = request + b" " if fault == "request" else request
    if fault == "none":
        result = require_matched_worker_admission(plan, exchange, expected_request=expected_request, **expected)
        assert result.admission_sha256 == digest and dict(result.gate_references) == gates
    else:
        reasons = {
            "legacy_rank": "split_authority", "source": "source_closure", "duplicate_source": "source_closure",
            "malformed_source": "source_closure", "admission": "binding", "request": "request",
            "ready_type": "request", "ready_nonce": "request", "ready_attempt": "request", "ready_length": "request",
            "mutable_request": "request",
        }
        reason = reasons.get(fault, "authority")
        with pytest.raises(ValueError, match=f"worker_admission_{reason}"):
            require_matched_worker_admission(plan, exchange, expected_request=expected_request, **expected)
