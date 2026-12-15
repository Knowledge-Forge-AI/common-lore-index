"""Verify split PostgreSQL configuration custody for the synthetic W5 runtime."""

from contextlib import contextmanager
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
from typing import cast
import pytest
from retrieval_body_study_files import publish_member
from retrieval_body_study_journal_io import root_identity
from common_lore_index_test_support.retrieval_w5_matched_fixture import EVALUATOR, GRADE, ready_fit, synthetic_result
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_attempt import MatchedAttempt
from retrieval_w5_matched_baselines import MatchedBaselineReadiness
from retrieval_w5_matched_design import Arm, Outcome, Postflight, Preflight, Slot
from retrieval_w5_matched_publications import (
    GradeConfigurationBinding, bind_matched_publications, grade_publication_pair_sha256, publication_pair_sha256,
)
import retrieval_w5_matched_launch as launch_module
from retrieval_w5_matched_launch import EVALUATOR_MEMBER as LAUNCH_EVALUATOR_MEMBER
from retrieval_w5_matched_launch import (
    MatchedLaunchPlan, MatchedRankingRuntime, MatchedRankingTerminal, MatchedRuntimeWitness,
    ranking_reservation, run_matched_ranking,
)
from retrieval_w5_matched_postgres import MatchedPostgres
from retrieval_w5_matched_grade_process import GRADE_MEMBER, GraderRuntimeWitness, MatchedGradePlan, run_matched_grading
from common_lore_index_test_support.retrieval_w5_matched_fixture import bind_synthetic_w5 as _bind


@pytest.mark.parametrize("when", ("opened_capture", "after_rank"))
def test_ranking_refuses_configuration_drift(tmp_path: Path, when: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # This double has no lexical-admission owner; the detailed evaluation (W5 recovery R2) is stubbed as ready.
    monkeypatch.setattr(launch_module, "launch_preflight", lambda *_, **__: (Preflight.READY, (), (), None))
    pair, archive, attempt, captures, *_ = _bind(tmp_path)
    authority, evaluator, grading = (tmp_path / name for name in ("authority", "evaluator", "grading"))
    for path in (authority, evaluator, grading):
        path.mkdir(mode=0o700)
    publish_member(evaluator, LAUNCH_EVALUATOR_MEMBER, (archive / EVALUATOR).read_bytes())
    witness = MatchedRuntimeWitness(*("a" * 64 for _ in range(7)))
    plan = MatchedLaunchPlan(
        pair.inputs.commitment, "synthetic", "b" * 64, "c" * 64, witness, root_identity(attempt),
        root_identity(evaluator), root_identity(authority), root_identity(grading), "d" * 64,
    )
    closed = False
    observed_config = "d" * 64
    executed = []

    def read_capture():
        captured_config = "e" * 64 if when == "opened_capture" else "d" * 64
        return replace(captures[1], store_configuration_sha256="sha256:" + captured_config)

    @contextmanager
    def open_runtime(inputs):
        nonlocal closed
        bound = bind_matched_publications(
            inputs, sqlite=pair.sqlite, postgres=pair.postgres,
            sqlite_policy=pair.native_policy, postgres_policy=pair.native_policy,
            expected_policy_sha256=pair.policy_sha256,
            read_sqlite_capture=lambda: captures[0], read_postgres_capture=read_capture,
        )
        fit = ready_fit(bound)

        class Baselines:
            def observations(self, publications):
                assert publications is bound and when == "after_rank"
                return fit.reachable_baselines

            def rank(self, step):
                nonlocal observed_config
                assert when == "after_rank"
                executed.append(step.slot)
                observed_config = "e" * 64
                return synthetic_result(bound, step.slot)

        try:
            yield MatchedRankingRuntime(
                bound, cast(MatchedBaselineReadiness, Baselines()), cast(MatchedPostgres, read_capture), fit,
                lambda *_: pytest.fail("vector reader called"), lambda: None,
            )
        finally:
            closed = True

    reason = "launch_rank_capture_configuration" if when == "opened_capture" else "launch_rank_configuration"
    with pytest.raises(ValueError, match=reason):
        run_matched_ranking(
            plan, expected_plan_sha256=plan.identity(), evaluator_root=evaluator, attempt_root=attempt,
            authority_root=authority, observe_runtime=lambda: witness, open_runtime=open_runtime,
            cleanup_verified=lambda: closed, observe_rank_config=lambda: observed_config,
        )
    terminal = json.loads((authority / f"terminal-{plan.identity()}.json").read_bytes())["report"]
    # Since W5 recovery R2 an inadmissible journal postflight gives status inadmissible on the exception path too.
    expected = "technical_failure" if when == "opened_capture" else "inadmissible"
    assert terminal["status"] == expected and terminal["cleanup"] == "proven"
    assert terminal["ranked_slots"] == 0
    if when == "opened_capture":
        assert not executed and terminal["journal_sha256"] is None and not (attempt / "ranking").exists()
    else:
        assert executed == [Slot(1, Arm.NATIVE)]
        journal = (attempt / "ranking" / "matched-ranking.json").read_bytes()
        assert sha256(journal).hexdigest() == terminal["journal_sha256"]
        assert json.loads(journal)["postflight"] == Postflight.INADMISSIBLE.value

def test_synthetic_configuration_bindings_refuse_non_dry_cohort(tmp_path: Path) -> None:
    pair, _, ledger, *_ = _bind(tmp_path, cohort="synthetic-non-dry-control")
    assert not list(ledger.iterdir())
    launch = MatchedLaunchPlan(
        pair.inputs.commitment, "held_out", "a" * 64, "b" * 64,
        MatchedRuntimeWitness(*("c" * 64 for _ in range(7))),
        (1, 1), (1, 2), (1, 3), (1, 4),
    )
    assert launch.identity()
    with pytest.raises(ValueError, match="launch_configuration_scope"):
        replace(launch, rank_config_sha256="d" * 64).identity()
    binding = GradeConfigurationBinding("d" * 64, "e" * 64, publication_pair_sha256(pair))
    with pytest.raises(ValueError, match="grade_configuration_scope"):
        grade_publication_pair_sha256(pair, binding)

def test_separate_synthetic_grade_configuration_preserves_rank_authority(tmp_path: Path) -> None:
    pair, archive, ledger, captures, *_ = _bind(tmp_path)
    authority, evaluator, attempt, grade, grade_authority = (
        tmp_path / name for name in ("authority", "evaluator", "attempt", "grade", "grade-authority")
    )
    for path in (authority, evaluator, attempt, grade, grade_authority):
        path.mkdir(mode=0o700)
    rank_config, grade_config = "a" * 64, "b" * 64
    rank_capture = replace(captures[1], store_configuration_sha256="sha256:" + rank_config)
    grade_capture = replace(rank_capture, store_configuration_sha256="sha256:" + grade_config)

    def bind(read_capture):
        return bind_matched_publications(
            pair.inputs, sqlite=pair.sqlite, postgres=pair.postgres,
            sqlite_policy=pair.native_policy, postgres_policy=pair.native_policy,
            expected_policy_sha256=pair.policy_sha256,
            read_sqlite_capture=lambda: captures[0], read_postgres_capture=read_capture,
        )

    ranked = bind(lambda: rank_capture)
    ranking_plan = MatchedLaunchPlan(
        pair.inputs.commitment, "synthetic", "c" * 64, "d" * 64,
        MatchedRuntimeWitness(*("e" * 64 for _ in range(7))), root_identity(attempt),
        root_identity(evaluator), root_identity(authority), root_identity(grade_authority), rank_config,
    )
    launch_id = ranking_plan.identity()
    ledger = ledger.rename(attempt / "ranking")
    running = MatchedAttempt(ranked, ready_fit(ranked), journal_root=ledger, launch_plan_sha256=launch_id)
    while running.run_next(lambda step: synthetic_result(ranked, step.slot), check_owner=lambda: None):
        pass
    journal = running.close(postflight=Postflight.VERIFIED)
    report = MatchedRankingTerminal(launch_id, 0, "ranking_complete", "proven", 72, 64, 8,
                                    journal.journal_sha256, journal.owner_identity)
    terminal = canonical_bytes({"schema": "cloe-w5-matched-ranking-terminal-v1", "mode": "synthetic",
                                "stage": "cleanup", "report": asdict(report)})
    publish_member(authority, f"terminal-{launch_id}.json", terminal)
    publish_member(authority, f"reservation-{launch_id}.json", ranking_reservation(ranking_plan, launch_id))
    witness = GraderRuntimeWitness("a" * 64, "b" * 64, "c" * 64)
    binding = GradeConfigurationBinding(rank_config, grade_config, publication_pair_sha256(ranked))
    plan = MatchedGradePlan(launch_id, sha256(terminal).hexdigest(), "f" * 64, witness,
                            root_identity(grade), root_identity(grade_authority), binding)

    def run(grade_plan, read_capture):
        return run_matched_grading(
            grade_plan, expected_grade_plan_sha256=grade_plan.identity(), ranking_plan=ranking_plan,
            ranking_authority_root=authority, attempt_root=attempt, evaluator_root=evaluator, grade_root=grade,
            grade_authority_root=grade_authority, publications=bind(read_capture), observe_runtime=lambda: witness,
        )

    legacy = replace(plan, grade_binding=None)
    old_fields = asdict(legacy)
    del old_fields["grade_binding"], old_fields["rank_exit"]
    assert legacy.identity() == digest_json({"schema": "cloe-w5-matched-grade-plan-v1", "plan": old_fields}).removeprefix("sha256:")
    for candidate, capture, reason in (
        (legacy, grade_capture, "grade_rank_configuration"),
        (plan, rank_capture, "grade_config_binding"),
        (replace(plan, grade_binding=replace(binding, rank_config_sha256="0" * 64)),
         grade_capture, "grade_rank_configuration"),
        (replace(plan, grade_binding=replace(binding, ranked_pair_sha256="0" * 64)),
         grade_capture, "grade_rank_publication_correspondence"),
        (plan, replace(grade_capture, lexical_generation_id="different"), "grade_rank_publication_correspondence"),
    ):
        with pytest.raises(ValueError, match=reason):
            run(candidate, lambda: capture)
        assert list(grade_authority.iterdir()) == []

    publish_member(grade, GRADE_MEMBER, (archive / GRADE).read_bytes())
    result = json.loads(run(plan, lambda: grade_capture))
    assert result["status"] == "assessed" and result["assessment"]["outcome"] == Outcome.NOT_DEMONSTRATED.value
    assert sha256((ledger / "matched-ranking.json").read_bytes()).hexdigest() == journal.journal_sha256
