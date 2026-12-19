"""W5 recovery R2: launch-terminal stage failures and forced fits (recovery spec section 3.1; section 9, item 2).

These tests were split unchanged from ``retrieval_w5_matched_launch_terminal.unit.test.py`` by
CLOE-RC010-RELEASE-HYGIENE1 so that each module meets the 400-line file-length profile; no test or assertion was
edited. The shared helpers live in ``retrieval_w5_matched_launch_terminal_fixtures.py``.
"""


from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.retrieval.query_contracts import refused_envelope
from common_lore_index_test_support.retrieval_w5_matched_fixture import (
    EVALUATOR, bind_synthetic_w5, make_synthetic_archives, ready_fit, synthetic_result,
)
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_attempt import FitObservation
from retrieval_w5_matched_design import Arm, Preflight
import retrieval_w5_matched_floor as floor
from retrieval_w5_matched_inputs import _lexical_for, load_matched_input
import retrieval_w5_matched_launch as launch
import w5_generated_rank_interrupt_probe as probe
from src.test.unit.python.tools.retrieval_w5_matched_launch_terminal_fixtures import (
    _OTHER, _Baselines, _Launch, _Postgres, _resolution, _scope, _shortfall, _unstarted, _v2,
)


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The floor module's service seams (as in R1), and fusion slots that return the synthetic observation."""
    seams: dict[str, Any] = {"outcome": _resolution}
    monkeypatch.setattr(floor, "resolve_ops_graph", lambda config, graph_id: SimpleNamespace(id=graph_id))
    monkeypatch.setattr(floor, "build_lexical_generation_policy", lambda graph: ("policy", graph.id))
    monkeypatch.setattr(floor, "resolve_lexical_query_scope",
                        lambda *, graph_id, lexical_policy, request: seams["outcome"](request))
    monkeypatch.setattr(launch, "execute_matched_fusion",
                        lambda slot, pair, postgres, **_: synthetic_result(pair, slot.slot))
    return seams


def test_an_exception_in_the_detailed_evaluation_closes_technical(tmp_path: Path, service: dict) -> None:
    """An unlisted immediate refusal code fails the floor module closed (section 4.3)."""
    service["outcome"] = lambda request: _resolution(request, envelope=refused_envelope(
        requested_mode=request.resolved_requested_mode(), scope=_scope("graph-generated", request),
        refusal_code="generated_unlisted_code"))
    run = _Launch(tmp_path)
    plan = run.plan()
    with pytest.raises(ValueError, match="floor_lexical_refusal_code"):
        run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "ranking", preflight="ready", postflight="technical_failure")
    assert run.ranked() == []
    _unstarted(run.journal(), "ready", "technical_failure")


def test_a_failure_at_stage_evaluator_writes_v2_from_the_initialized_locals(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path, held_out=True)
    run.cleanup = lambda: pytest.fail("cleanup queried before the runtime was entered")
    plan = run.plan(_OTHER, commitment=replace(run.pair.inputs.commitment, evaluation_sha256=_OTHER))
    with pytest.raises(ValueError):
        run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "evaluator", cleanup="unstarted")
    assert run.opened == 0 and run.journal() is None


@pytest.mark.parametrize("cleanup", (True, False))
def test_a_failure_at_stage_runtime_writes_v2_from_the_initialized_locals(
    tmp_path: Path, service: dict, cleanup: bool,
) -> None:
    run = _Launch(tmp_path)
    run.runtime_fault = KeyboardInterrupt()
    run.cleanup = lambda: cleanup
    plan = run.plan()
    with pytest.raises(KeyboardInterrupt):
        run.run(plan)
    status = "technical_failure" if cleanup else "cleanup_unverified"
    _v2(run.terminal(plan), status, "runtime", cleanup="proven" if cleanup else "unverified")
    assert run.opened == 1 and run.journal() is None and not (run.attempt / "ranking").exists()
    if not cleanup:
        # The generated interruption reader accepts exactly this writer's v2 shape (stage runtime, no journal).
        uid = os.getuid()
        reservation = (run.authority / f"reservation-{plan.identity()}.json").read_bytes()
        roots = (run.authority, run.grade, run.attempt)
        owners = tuple((root.lstat().st_dev, root.lstat().st_ino) for root in roots)
        witness = json.loads(probe.verify_generated_interruption_terminal(
            rank_sha256=plan.identity(), authority=run.authority, grade_authority=run.grade, attempt=run.attempt,
            reservation_sha256=sha256(reservation).hexdigest(), guest_uid=uid, expected_owners=owners))
        assert witness["observation_journal_created"] is False


def test_a_lexical_plan_the_comparator_refuses_ends_at_stage_evaluator(tmp_path: Path, service: dict) -> None:
    """Section 4.1 (Appendix D, N1): a generated archive whose case-1 question has no eligible comparator term."""
    archives = make_synthetic_archives()
    cases = json.loads(archives.evaluator["cases.json"])
    native = json.loads(archives.evaluator["native-plans.json"])
    cases[0]["clue"], native[0]["patterns"] = "Is it so?", ["it"]
    with pytest.raises(ValueError, match="lexical_comparator:question_has_no_terms"):
        _lexical_for(cases[0])
    archives.evaluator["cases.json"] = canonical_bytes(cases)
    archives.evaluator["native-plans.json"] = canonical_bytes(native)
    cohort = json.loads(archives.evaluator["cohort.json"])
    cohort["cases_sha256"] = sha256(archives.evaluator["cases.json"]).hexdigest()
    archives.evaluator["cohort.json"] = canonical_bytes(cohort)
    refused = tmp_path.resolve() / "refused"
    commitment = archives.write(refused)
    with pytest.raises(ValueError, match="lexical_comparator:question_has_no_terms"):
        load_matched_input(refused, EVALUATOR, commitment)
    (tmp_path / "launch").mkdir()
    run = _Launch(tmp_path / "launch", archive=refused)
    plan = run.plan(commitment=commitment)
    with pytest.raises(ValueError, match="lexical_comparator:question_has_no_terms"):
        run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "evaluator", cleanup="unstarted")
    assert run.opened == 0 and run.journal() is None


def test_the_forced_t7_fit_closes_as_a_v2_that_names_t7(tmp_path: Path, service: dict) -> None:
    """R1's forced shortfall-bound fit without ``F8`` (Appendix D, N4), bound to the approved plan digest."""
    run = _Launch(tmp_path, unprovisioned=True)
    run.make_fit = _shortfall()
    plan = run.plan()
    run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "technical_failure", "cleanup", preflight="technical_failure", postflight="verified",
        detailed_preflight="technical_failure", technical_conditions=["T7_fusion_component_unready"],
        measurement_sha256=terminal["measurement_sha256"])
    _unstarted(run.journal(), "technical_failure")


@pytest.mark.parametrize("held_out", (False, True))
def test_a_fit_bound_to_another_plan_ends_at_stage_runtime_with_no_journal(
    tmp_path: Path, service: dict, held_out: bool,
) -> None:
    """Section 4.2 (Appendix D, N2): refused inside the ``MatchedAttempt`` construction, with and without T10."""
    run = _Launch(tmp_path, held_out=held_out, unprovisioned=True)
    run.make_fit = _shortfall(_OTHER)
    plan = run.plan(_OTHER if held_out else None)
    with pytest.raises(ValueError, match="fusion_component_readiness"):
        run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "runtime")
    assert run.journal() is None and list((run.attempt / "ranking").iterdir()) == []


def test_a_ready_journal_with_a_more_severe_detailed_floor_verdict_is_technical(
    tmp_path: Path, service: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Step 4 needs both preflights ``below_floor``. A real detailed ``F3`` needs a ``False`` boolean, which makes
    the journal ``below_floor`` too, and an ``F3`` code against a ``True`` boolean is ``T9`` (spec section 3.1, the
    "more severe" sentence). The pair is therefore unreachable; forced here, it is technical and issues no slot."""
    monkeypatch.setattr(launch, "launch_preflight",
                        lambda *_, **__: (Preflight.BELOW_FLOOR, ("F3_native_plan_empty",), (), "1" * 64))
    run = _Launch(tmp_path)
    plan = run.plan()
    run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "cleanup", preflight="ready", postflight="verified",
        detailed_preflight="below_floor", floor_conditions=["F3_native_plan_empty"], measurement_sha256="1" * 64)
    assert run.ranked() == []


def test_a_true_boolean_against_an_f3_detail_is_t9_not_a_floor(tmp_path: Path, service: dict) -> None:
    """The real half of the unreachability: the journal stays ``ready`` only with every boolean ``True``."""
    pair = bind_synthetic_w5(tmp_path.resolve())[0]
    tasks = list(pair.inputs.tasks)
    first = next(slot for slot in pair.inputs.slots if slot.arm is Arm.NATIVE)
    tasks[first.ordinal - 1] = replace(tasks[first.ordinal - 1], native_patterns=())
    planless = replace(pair, inputs=replace(pair.inputs, tasks=tuple(tasks)))
    fit = ready_fit(pair)
    postgres = _Postgres(None)
    result = floor.launch_preflight(planless, fit, FitObservation, _Baselines(planless, fit, None), postgres,
                                    expected_plan_sha256=_OTHER, expected_measurement_sha256=None)
    assert result[:3] == (Preflight.TECHNICAL_FAILURE, ("F3_native_plan_empty",), ("T9_reachability_disagreement",))
