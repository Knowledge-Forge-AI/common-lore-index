"""W5 recovery R2: the launch gate, status mapping and terminal v2 (recovery spec section 3.1; section 9, item 2).

The real ``run_matched_ranking`` runs over generated synthetic archives. Only the runtime is a test double: one
callable object is both the PostgreSQL capture reader that the pair is bound with (``require_postgres_reader``) and
the lexical-admission owner that the floor module reads. The readiness double returns the fit's booleans, a git
identity and ``synthetic_result`` ranks, and fusion slots return ``synthetic_result``. The floor module's three
service seams are stubbed as in R1's detail tests.

The shared helpers live in ``retrieval_w5_matched_launch_terminal_fixtures.py`` and the stage-failure tests in
``retrieval_w5_matched_launch_terminal_stages.unit.test.py`` (split unchanged by CLOE-RC010-RELEASE-HYGIENE1 for the
400-line file-length profile).
"""

from dataclasses import asdict, replace
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index_test_support.retrieval_w5_matched_fixture import synthetic_result
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_attempt import MatchedAttempt
from retrieval_w5_matched_design import Arm, ObservationState, Postflight, Slot
import retrieval_w5_matched_floor as floor
import retrieval_w5_matched_launch as launch
from src.test.unit.python.tools.retrieval_w5_matched_launch_terminal_fixtures import (
    T10, V1_KEYS, _OTHER, _Launch, _below_floor, _resolution, _unstarted, _v2,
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


def test_a_complete_ready_run_keeps_the_exact_v1_terminal(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path)
    plan = run.plan()
    report = run.run(plan)
    terminal = run.terminal(plan)
    assert set(terminal) == V1_KEYS and terminal == {
        "schema": "cloe-w5-matched-ranking-terminal-v1", "mode": "synthetic", "stage": "cleanup",
        "report": json.loads(canonical_bytes(asdict(report)))}
    assert (report.status, report.cleanup, report.ranked_slots, report.refused_slots) == ("ranking_complete", "proven", 64, 8)
    assert run.ranked() and {slot.arm for slot in run.ranked()} == {Arm.NATIVE, Arm.LEXICAL}  # fusion is patched


def test_a_complete_held_out_run_with_the_matching_expected_digest_is_v1(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path, held_out=True)
    plan = run.plan(run.measurement())
    report = run.run(plan)
    assert set(run.terminal(plan)) == V1_KEYS and report.status == "ranking_complete"
    assert (report.ranked_slots, report.refused_slots) == (64, 8)


def test_a_below_floor_fit_is_inconclusive_floor_with_its_names(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path)
    run.make_fit = _below_floor
    plan = run.plan()
    run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "inconclusive_floor", "cleanup", preflight="below_floor", postflight="verified",
        detailed_preflight="below_floor", floor_conditions=["F1_eligible_files"],
        measurement_sha256=terminal["measurement_sha256"])
    assert len(terminal["measurement_sha256"]) == 64 and run.ranked() == []
    _unstarted(run.journal(), "below_floor")


def test_below_floor_with_a_technical_postflight_is_technical_failure(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path)
    run.make_fit = _below_floor
    run.arm = (2, OSError("generated capture read failure"))  # the second owner check is the one after the loop
    plan = run.plan()
    run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "technical_failure", "cleanup", preflight="below_floor", postflight="technical_failure",
        detailed_preflight="below_floor", floor_conditions=["F1_eligible_files"],
        measurement_sha256=terminal["measurement_sha256"])
    _unstarted(run.journal(), "below_floor", "technical_failure")


@pytest.mark.parametrize("cleanup", (True, False))
def test_an_inadmissible_postflight_on_the_normal_path_stays_inadmissible(
    tmp_path: Path, service: dict, cleanup: bool,
) -> None:
    run = _Launch(tmp_path)
    run.make_fit = _below_floor
    run.arm = (2, ValueError("matched_input:generated_capture_drift"))
    run.cleanup = lambda: cleanup
    plan = run.plan()
    report = run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "inadmissible", "cleanup", cleanup="proven" if cleanup else "unverified",
        preflight="below_floor", postflight="inadmissible", detailed_preflight="below_floor",
        floor_conditions=["F1_eligible_files"], measurement_sha256=terminal["measurement_sha256"])
    assert report.status == "inadmissible"
    _unstarted(run.journal(), "below_floor", "inadmissible")


@pytest.mark.parametrize("cleanup", (True, False))
def test_an_inadmissible_postflight_on_the_exception_path_stays_inadmissible(
    tmp_path: Path, service: dict, cleanup: bool,
) -> None:
    """``run_next`` raises, ``close`` lowers the postflight, and the replaced cleanup override applies step 1."""
    run = _Launch(tmp_path)
    run.rank_fault = ValueError("matched_input:generated_forbidden_work")
    run.cleanup = lambda: cleanup
    plan = run.plan()
    with pytest.raises(ValueError, match="generated_forbidden_work"):
        run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "inadmissible", "ranking", cleanup="proven" if cleanup else "unverified", preflight="ready",
        postflight="inadmissible", detailed_preflight="ready", measurement_sha256=run.measurement())
    assert run.ranked() == [Slot(1, Arm.NATIVE)]
    journal = run.journal()
    assert journal is not None and journal["postflight"] == "inadmissible"


def test_a_complete_run_with_unproven_cleanup_is_cleanup_unverified(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path)
    run.cleanup = lambda: False
    plan = run.plan()
    report = run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "cleanup_unverified", "cleanup", cleanup="unverified", preflight="ready", postflight="verified",
        detailed_preflight="ready", measurement_sha256=run.measurement())
    assert (report.ranked_slots, report.refused_slots) == (64, 8)


def test_step_5_counts_64_ranked_and_8_control_checked_events(
    tmp_path: Path, service: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A journal whose events are all ranked or control-checked, but 65 and 7, is not complete."""
    real = MatchedAttempt.close

    def close(self: MatchedAttempt, *, postflight: Postflight) -> Any:
        closed = real(self, postflight=postflight)
        events = list(closed.events)
        index = next(i for i, event in enumerate(events) if event.state is ObservationState.CONTROL_CHECKED)
        events[index] = replace(events[index], state=ObservationState.RANKED)
        return replace(closed, events=tuple(events))

    monkeypatch.setattr(MatchedAttempt, "close", close)
    run = _Launch(tmp_path)
    plan = run.plan()
    report = run.run(plan)
    assert (report.status, report.ranked_slots, report.refused_slots) == ("technical_failure", 65, 7)
    _v2(run.terminal(plan), "technical_failure", "cleanup", preflight="ready", postflight="verified",
        detailed_preflight="ready", measurement_sha256=run.measurement())


def test_the_gate_holds_when_the_detailed_verdict_escalates(tmp_path: Path, service: dict) -> None:
    """Journal preflight ``ready``; lexical admission disagrees with the frozen booleans, so the detail gives T9."""
    run = _Launch(tmp_path)
    run.postgres.admits = False
    plan = run.plan()
    run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "technical_failure", "cleanup", preflight="ready", postflight="verified",
        detailed_preflight="technical_failure", technical_conditions=["T9_reachability_disagreement"],
        measurement_sha256=terminal["measurement_sha256"])
    assert run.ranked() == []
    _unstarted(run.journal(), "ready")


def test_the_gate_holds_on_measurement_drift(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path, held_out=True)
    actual = run.measurement()
    plan = run.plan(_OTHER)
    run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "cleanup", preflight="ready", postflight="verified",
        detailed_preflight="ready", technical_conditions=[T10], measurement_sha256=actual)
    assert run.ranked() == []
    _unstarted(run.journal(), "ready")


def test_t10_under_a_below_floor_preflight_is_technical_not_floor(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path, held_out=True)
    run.make_fit = _below_floor
    plan = run.plan(run.measurement())  # the ready fit's digest; the below-floor fit measures differently
    run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "technical_failure", "cleanup", preflight="below_floor", postflight="verified",
        detailed_preflight="below_floor", floor_conditions=["F1_eligible_files"], technical_conditions=[T10],
        measurement_sha256=terminal["measurement_sha256"])
    assert terminal["measurement_sha256"] not in (None, plan.expected_measurement_sha256)
    _unstarted(run.journal(), "below_floor")


def test_t10_with_no_fit_names_t0_and_t10_and_a_null_digest(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path, held_out=True)
    run.make_fit = lambda pair, plan: None
    plan = run.plan(_OTHER)
    run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "cleanup", preflight="technical_failure", postflight="verified",
        detailed_preflight="technical_failure", technical_conditions=["T0_census_shape", T10])
    _unstarted(run.journal(), "technical_failure")


def test_without_an_expected_digest_t10_is_never_evaluated(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path)
    run.make_fit = lambda pair, plan: None
    plan = run.plan()
    run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "cleanup", preflight="technical_failure", postflight="verified",
        detailed_preflight="technical_failure", technical_conditions=["T0_census_shape"])
