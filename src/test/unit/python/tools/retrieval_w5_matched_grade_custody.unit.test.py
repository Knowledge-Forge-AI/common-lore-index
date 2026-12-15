"""Matched W5 launch, journal and grading custody tests."""

from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
import pytest
from retrieval_body_study_journal_io import JournalRefusal, locked, root_identity
from common_lore_index.retrieval.query_contracts import (
    QueryMode, QueryScope, refused_envelope, stale_envelope, unavailable_envelope,
)
from common_lore_index_test_support.retrieval_w5_matched_fixture import (
    EVALUATOR,
    GRADE,
    make_synthetic_archives,
    ready_fit,
    synthetic_result,
)
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_attempt import MatchedAttempt, RankCoverage
from retrieval_w5_matched_baselines import _lexical_rank
import retrieval_w5_matched_custody as custody
from retrieval_w5_matched_design import (
    Arm, Observation, ObservationState, Outcome, Postflight, Preflight, Slot, assess,
)
from retrieval_w5_matched_grading import grade_closed_ranking
from retrieval_w5_matched_publications import bind_matched_publications
from retrieval_w5_matched_launch import EVALUATOR_MEMBER as LAUNCH_EVALUATOR_MEMBER
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness, run_matched_ranking
from retrieval_w5_matched_grading_handoff import reopen_released_ranking
from retrieval_w5_matched_grade_process import GraderRuntimeWitness, MatchedGradePlan, run_matched_grading
from retrieval_w5_matched_ranking_readback import reopen_closed_ranking
from common_lore_index_test_support.retrieval_w5_matched_fixture import bind_synthetic_w5 as _bind


def test_launch_admission_spends_only_the_bound_grant_before_opening_input(tmp_path: Path) -> None:
    pair, _, _, *_ = _bind(tmp_path)
    authority, evaluator, attempt = (tmp_path / name for name in ("authority", "evaluator", "attempt"))
    grading_authority = tmp_path / "grading-authority"
    for path in (authority, evaluator, attempt, grading_authority):
        path.mkdir(mode=0o700)
    witness = MatchedRuntimeWitness(*("a" * 64 for _ in range(7)))
    plan = MatchedLaunchPlan(
        pair.inputs.commitment, "synthetic", "b" * 64, "c" * 64, witness,
        root_identity(attempt), root_identity(evaluator), root_identity(authority), root_identity(grading_authority),
    )
    expected = plan.identity()
    legacy_fields = asdict(plan)
    # W5 recovery R2 added the optional expected_measurement_sha256; absent, it leaves the v2 identity unchanged.
    del legacy_fields["rank_config_sha256"], legacy_fields["split_runtime"], legacy_fields["expected_measurement_sha256"]
    assert expected == digest_json(
        {"schema": "cloe-w5-matched-launch-v2", "plan": legacy_fields, "planned_slots": 72}
    ).removeprefix("sha256:")

    def launch(observed: MatchedRuntimeWitness = witness, *, active_plan=plan, observed_config=None):
        return run_matched_ranking(
            active_plan, expected_plan_sha256=active_plan.identity(), evaluator_root=evaluator, attempt_root=attempt,
            authority_root=authority, observe_runtime=lambda: observed,
            open_runtime=lambda _: pytest.fail("runtime opened in a refused launch"),
            cleanup_verified=lambda: pytest.fail("cleanup queried before runtime opened"),
            observe_rank_config=observed_config,
        )

    with pytest.raises(ValueError, match="launch_cohort_mode"):
        replace(plan, mode="held_out").identity()
    with pytest.raises(ValueError, match="launch_custody_separation"):
        replace(plan, grade_authority_owner=plan.evaluator_owner).identity()
    with pytest.raises(ValueError, match="launch_runtime_binding"):
        launch(replace(witness, command_sha256="d" * 64))
    bound = replace(plan, rank_config_sha256="e" * 64)
    with pytest.raises(ValueError, match="launch_rank_configuration"):
        launch(active_plan=bound)
    with pytest.raises(ValueError, match="launch_rank_configuration"):
        launch(active_plan=bound, observed_config=lambda: "f" * 64)
    assert list(authority.iterdir()) == []
    with pytest.raises(ValueError, match="member_missing"):
        launch(active_plan=bound, observed_config=lambda: "e" * 64)
    assert (authority / f"reservation-{bound.identity()}.json").is_file()
    with pytest.raises(ValueError, match="member_missing"):
        launch()
    terminal = (authority / f"terminal-{expected}.json").read_bytes()
    status = json.loads(terminal)["report"]
    assert status["status"] == "technical_failure" and status["cleanup"] == "unstarted"
    assert status["journal_sha256"] is None
    assert (authority / f"reservation-{expected}.json").is_file()

    # Even after supplying the evaluator, an already consumed launch cannot open it.
    fixture_root = tmp_path / "fixture"
    make_synthetic_archives().write(fixture_root, include_grade=False)
    (evaluator / LAUNCH_EVALUATOR_MEMBER).write_bytes((fixture_root / EVALUATOR).read_bytes())
    with pytest.raises(ValueError, match="destination_exists"):
        launch()
    # Since W5 recovery R2 this evaluator-stage failure terminal is v2, which the unchanged handoff refuses by keys.
    with pytest.raises(ValueError, match="matched_terminal:unknown_fields"):
        reopen_released_ranking(
            plan, expected_plan_sha256=expected, expected_terminal_sha256=sha256(terminal).hexdigest(),
            authority_root=authority, attempt_root=attempt, publications=pair,
        )

    grade_root = tmp_path / "grading"
    grade_root.mkdir(mode=0o700)
    grader = GraderRuntimeWitness("a" * 64, "b" * 64, "c" * 64)
    grade_plan = MatchedGradePlan(
        expected, sha256(terminal).hexdigest(), "f" * 64, grader,
        root_identity(grade_root), root_identity(grading_authority),
    )
    with pytest.raises(ValueError, match="matched_terminal:unknown_fields"):
        run_matched_grading(
            grade_plan, expected_grade_plan_sha256=grade_plan.identity(), ranking_plan=plan,
            ranking_authority_root=authority, attempt_root=attempt, evaluator_root=evaluator, grade_root=grade_root,
            grade_authority_root=grading_authority, publications=pair, observe_runtime=lambda: grader,
        )
    assert list(grading_authority.iterdir()) == []

def test_matched_custody_refuses_nested_and_aliased_roots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir(mode=0o700)
    second.mkdir(mode=0o700)
    child = first / "child"
    child.mkdir(mode=0o700)
    owners = root_identity(first), root_identity(second)
    custody.check_matched_custody((first, second), owners, operation="grade")
    with pytest.raises(ValueError, match="grade_custody_separation"):
        custody.check_matched_custody((first, child), (owners[0], root_identity(child)), operation="grade")
    monkeypatch.setattr(custody, "root_identity", lambda _: owners[0])
    with pytest.raises(ValueError, match="grade_custody_separation"):
        custody.check_matched_custody((first, second), owners, operation="grade")

def test_read_only_journal_lock_does_not_allow_a_writer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    events = tmp_path / "events"
    events.mkdir(mode=0o700)
    lock_path = events / ".lock"
    lock_path.touch(mode=0o600)
    owner = root_identity(events)
    actual_open = os.open
    access_modes = []

    def observe_open(path, flags):
        if path == lock_path:
            access_modes.append(flags & os.O_ACCMODE)
        return actual_open(path, flags)

    monkeypatch.setattr(os, "open", observe_open)
    with locked(events, owner, read_only=True):
        with locked(events, owner, read_only=True):
            with pytest.raises(JournalRefusal, match="journal_busy"):
                with locked(events, owner):
                    pytest.fail("writer acquired a shared lock")
    assert access_modes == [os.O_RDONLY, os.O_RDONLY, os.O_RDWR]

def test_reopen_ranking_requires_sealed_bytes_and_event_correspondence(tmp_path: Path) -> None:
    pair, _, ledger, *_ = _bind(tmp_path)
    attempt = MatchedAttempt(pair, ready_fit(pair), journal_root=ledger)
    while attempt.run_next(lambda plan: synthetic_result(pair, plan.slot), check_owner=lambda: None):
        pass
    journal = attempt.close(postflight=Postflight.VERIFIED)
    owner = journal.owner_identity
    reopened = reopen_closed_ranking(ledger, pair, journal_sha256=journal.journal_sha256, expected_owner=owner)
    assert reopened is not journal and reopened.events == journal.events
    with pytest.raises(ValueError, match="journal_parent_replaced"):
        reopen_closed_ranking(ledger, pair, journal_sha256=journal.journal_sha256, expected_owner=(owner[0], owner[1] + 1))
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        reopen_closed_ranking(ledger, pair, journal_sha256="0" * 64, expected_owner=owner)

    path = ledger / "matched-ranking.json"
    doc = json.loads(path.read_bytes())
    assert doc["slots"][0]["hits"]
    doc["slots"][0]["hits"].clear()
    altered = canonical_bytes(doc)
    path.write_bytes(altered)
    with pytest.raises(ValueError, match="journal_event_correspondence"):
        reopen_closed_ranking(ledger, pair, journal_sha256=sha256(altered).hexdigest(), expected_owner=owner)

@pytest.mark.parametrize(
    "finish", ("normal", "signal", "wrong_literal", "absence_other_returns", "bounded_literal", "copied_journal",
               "changed_journal", "changed_event", "forbidden_rank"),
)
def test_grading_opens_only_after_admissible_journal(tmp_path: Path, finish: str) -> None:
    pair, root, ledger, _, _, _ = _bind(tmp_path)
    attempt = MatchedAttempt(pair, ready_fit(pair), journal_root=ledger)
    executed = []

    def execute(plan):
        executed.append(plan.slot)
        assert plan.task is not None and plan.refusal_code is None
        assert plan.slot.ordinal not in (21, 22)
        assert (plan.lexical_request is not None) is (plan.slot.arm is Arm.LEXICAL)
        result = synthetic_result(pair, plan.slot)
        if finish in ("signal", "wrong_literal", "absence_other_returns") and plan.slot.ordinal <= 12 and plan.slot.arm is not Arm.FUSION:
            return replace(result, hits=())
        if finish == "wrong_literal" and plan.slot.ordinal == 23 and plan.slot.arm is Arm.NATIVE:
            return replace(result, hits=())
        if finish == "absence_other_returns" and plan.slot.ordinal == 17:
            return replace(result, hits=synthetic_result(pair, Slot(1, plan.slot.arm)).hits)
        if finish == "bounded_literal" and plan.slot.ordinal == 24:
            return replace(result, coverage=RankCoverage.BOUNDED_PAGE)
        return result

    if finish == "forbidden_rank":
        while (plan := attempt.next_slot()) is not None and plan.refusal_code is None:
            assert attempt.run_next(execute, check_owner=lambda: None)
        assert plan is not None and plan.task is None and plan.slot.ordinal == 21
        assert plan.lexical_request is None and plan.selected_binding_ids == ()
        with pytest.raises(ValueError, match="forbidden_ranked_slot"):
            attempt.record_ranked(plan.slot, synthetic_result(pair, plan.slot))
        assert not attempt.run_next(execute, check_owner=lambda: None)
    else:
        while attempt.run_next(execute, check_owner=lambda: None):
            pass
        assert len(executed) == 64
    journal = attempt.close(postflight=Postflight.VERIFIED)
    if finish in {"copied_journal", "changed_journal", "changed_event"}:
        if finish == "changed_journal":
            (ledger / "matched-ranking.json").write_bytes(b"{}")
        if finish == "changed_event":
            event = ledger / "events/00000.json"
            content = json.loads(event.read_bytes())
            content["payload"]["planned_slots"] = 73
            event.write_bytes(canonical_bytes(content, ascii_only=True) + b"\n")
        result = grade_closed_ranking(replace(journal) if finish == "copied_journal" else journal,
                                      pair, grade_root=tmp_path / "absent", archive_name=GRADE)
        assert result.outcome is Outcome.INADMISSIBLE
        return
    if finish in ("bounded_literal", "forbidden_rank"):
        root = tmp_path / "absent"
    result = grade_closed_ranking(journal, pair, grade_root=root, archive_name=GRADE)
    if finish == "normal":
        assert sum(row.observed is not None for row in journal.events) == 64
    assert result.outcome is {
        "normal": Outcome.NOT_DEMONSTRATED,
        "signal": Outcome.PRESENT,
        "wrong_literal": Outcome.NOT_DEMONSTRATED,
        "absence_other_returns": Outcome.PRESENT,
        "bounded_literal": Outcome.INCOMPLETE,
        "forbidden_rank": Outcome.INADMISSIBLE,
    }[finish]
    if finish == "absence_other_returns":
        assert set(result.absence_gaps) == {Slot(17, arm) for arm in Arm}
    with pytest.raises(ValueError, match="journal_close_state"):
        attempt.close(postflight=Postflight.VERIFIED)

def test_valid_multichunk_projection_stops_at_floor_without_rank(tmp_path: Path) -> None:
    original, _, ledger, captures, _, _ = _bind(tmp_path)
    first, *rest = captures[1].files
    capture = replace(captures[1], files=(replace(first, lexical_entries=2), *rest))
    pair = bind_matched_publications(
        original.inputs, sqlite=original.sqlite, postgres=original.postgres,
        sqlite_policy=original.native_policy, postgres_policy=original.native_policy,
        expected_policy_sha256=original.policy_sha256,
        read_sqlite_capture=lambda: captures[0], read_postgres_capture=lambda: capture,
    )
    attempt = MatchedAttempt(pair, ready_fit(pair), journal_root=ledger)
    assert attempt.preflight is Preflight.BELOW_FLOOR
    assert not attempt.run_next(lambda _: pytest.fail("rank invoked"), check_owner=lambda: None)
    assert attempt.close(postflight=Postflight.VERIFIED).preflight is Preflight.BELOW_FLOOR

@pytest.mark.parametrize("failure", ("custody", "reentrant_close"))
def test_owned_attempt_rejects_custody_loss_and_cannot_close_during_rank(tmp_path: Path, failure: str) -> None:
    pair, _, ledger, _, _, _ = _bind(tmp_path)
    attempt = MatchedAttempt(pair, ready_fit(pair), journal_root=ledger)
    lock = ledger / "events/.lock"
    if failure == "custody":
        lock.chmod(0o644)
        with pytest.raises(JournalRefusal, match="journal_custody"):
            attempt.run_next(lambda _: pytest.fail("rank executed"), check_owner=lambda: None)
        lock.chmod(0o600)
    else:
        def execute(_plan):
            attempt.close(postflight=Postflight.VERIFIED)
            pytest.fail("reentrant close succeeded")

        with pytest.raises(ValueError, match="journal_slot_in_progress"):
            attempt.run_next(execute, check_owner=lambda: None)
    assert attempt.next_slot() is None
    assert attempt.close(postflight=Postflight.VERIFIED).postflight is Postflight.INADMISSIBLE

@pytest.mark.parametrize("terminal,reason", (
    ("refused", "baseline_refused_or_stale"), ("stale", "baseline_refused_or_stale"),
    ("unavailable_with_drift", "observation_identity_drift"),
))
def test_lexical_terminal_envelope_preserves_integrity_classification(
    tmp_path: Path, terminal: str, reason: str,
) -> None:
    pair, _, ledger, _, _, _ = _bind(tmp_path)
    attempt = MatchedAttempt(pair, ready_fit(pair), journal_root=ledger)
    assert attempt.run_next(lambda plan: synthetic_result(pair, plan.slot), check_owner=lambda: None)
    plan = attempt.next_slot()
    assert plan is not None and plan.slot.arm is Arm.LEXICAL
    scope = QueryScope(graph_id=pair.postgres.graph_id, backend="postgresql", selected_binding_ids=plan.selected_binding_ids)
    mode = QueryMode.RANKED_DISCOVERY
    if terminal == "refused":
        envelope = refused_envelope(requested_mode=mode, scope=scope, refusal_code="binding_privacy_not_authorized")
    elif terminal == "stale":
        envelope = stale_envelope(requested_mode=mode, scope=scope, detail="lexical_policy_digest_changed")
    else:
        envelope = unavailable_envelope(requested_mode=mode, scope=scope, reason="projection_absent",
                                        provenance={"accepted_run_id": pair.postgres.run_id + 1})
    with pytest.raises(ValueError, match=reason):
        attempt.run_next(lambda active: _lexical_rank(active, pair, envelope), check_owner=lambda: None)
    assert attempt.close(postflight=Postflight.VERIFIED).postflight is Postflight.INADMISSIBLE

def test_below_floor_requires_correct_disposition_if_refusal_completed(tmp_path: Path) -> None:
    pair, _, _, _, _, _ = _bind(tmp_path)
    observations = dict.fromkeys(pair.inputs.slots, Observation(ObservationState.UNSTARTED))
    observations[Slot(21, Arm.NATIVE)] = Observation(ObservationState.CONTROL_CHECKED, control_correct=False)
    result = assess(tuple(task.case for task in pair.inputs.tasks), Preflight.BELOW_FLOOR, observations,
                    postflight=Postflight.VERIFIED)
    assert result.outcome is Outcome.INCOMPLETE

def test_interrupted_reservation_cannot_retry_and_custody_loss_latches(tmp_path: Path) -> None:
    pair, _, ledger, _, _, _ = _bind(tmp_path)
    attempt = MatchedAttempt(pair, ready_fit(pair), journal_root=ledger)

    def interrupted(_plan):
        raise KeyboardInterrupt()

    with pytest.raises(KeyboardInterrupt):
        attempt.run_next(interrupted, check_owner=lambda: None)
    assert attempt.next_slot() is None
    assert not attempt.run_next(lambda _: pytest.fail("pending slot retried"), check_owner=lambda: None)
    lock = ledger / "events/.lock"
    lock.chmod(0o644)
    with pytest.raises(JournalRefusal, match="journal_custody"):
        attempt.close(postflight=Postflight.VERIFIED)
    lock.chmod(0o600)
    assert attempt.close(postflight=Postflight.VERIFIED).postflight is Postflight.INADMISSIBLE

def test_grade_preserves_capture_drift_even_below_floor(tmp_path: Path) -> None:
    pair, _, ledger, captures, _, _ = _bind(tmp_path)
    attempt = MatchedAttempt(pair, None, journal_root=ledger)
    journal = attempt.close(postflight=Postflight.VERIFIED)
    captures[1] = replace(captures[1], lexical_generation_id="post-close-drift")
    assert grade_closed_ranking(journal, pair, grade_root=tmp_path / "absent", archive_name=GRADE).outcome is Outcome.INADMISSIBLE
