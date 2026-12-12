"""Prove the host stage driver relays ordered stage approvals and accepts each supervisor refusal position.

Port of the NATIVE7 (v11) live-stages proof against the in-tree driver. The fake reports "exited" only once the
supervisor has actually exited; the silent-exit case exits after the final delivery without a terminal.

A declared failure point (FAILPOINT-TERMINAL1) is accepted only as its own failure terminal at its own slot.
"""

from dataclasses import dataclass
import json

import pytest

from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from w5_native_qualification_live_stages import bind_host_stage_driver
from w5_native_qualification_stage_frames import (
    _STAGE_FIELDS, FAILURE_POINT_STAGES, FAILURE_REFUSALS, QUALIFICATION_FAILURE, SUPERVISOR_FAILURE_TERMINAL,
    failure_terminal_line, make_stage_frame,
)

PUBLICATION = b'{"generated":"publication"}'
TERMINAL = b'{"generated":"terminal"}\n'
PIN = digest_bytes(PUBLICATION)
ID = "a" * 64
REFUSAL = json.dumps({"schema": "cloe-w5-generated-supervisor-refusal-v1",
                      "reason": "matched_input:w5_grade_predecessor_plan"}).encode("ascii") + b"\n"
STAGES = tuple(_STAGE_FIELDS)


def check(fault: str, refuse_after: str | None = None) -> tuple[str, list[str], bytes, object]:
    publication_line = PUBLICATION + b"\n"
    stream = publication_line
    previous = PIN
    lines = []
    for stage in STAGES:
        raw = make_stage_frame(stage, publication_sha256=PIN, previous_sha256=previous,
                               observed=dict.fromkeys(_STAGE_FIELDS[stage], PIN))
        previous = digest_bytes(raw)
        lines.append(raw + b"\n")
    exited = False
    if refuse_after == "publication":
        stream += REFUSAL
        exited = True
    else:
        stream += lines[1] if fault == "wrong-order" else lines[0]
    deliveries: list[str] = []
    approved: list[str] = []

    def verify(status):
        assert status in ("running", None)
        current = "exited" if exited else "running"
        if status is not None and current != status:
            raise ValueError("generated supervisor state changed unexpectedly")
        return current

    def logs(container):
        assert container == ID
        return stream

    def approve(stage, frame, deadline, check_live):
        nonlocal stream
        check_live()
        assert frame["stage"] == stage and deadline == 1
        approved.append(stage)
        if fault == "replay":
            stream += lines[0]
        return "invalid" if fault == "malformed-pin" else PIN

    def deliver(container, bundle, grant, stage, pin, *, timeout):
        nonlocal stream, exited
        assert 0 < timeout <= 10
        assert (container, bundle, grant, pin) == (ID, "b" * 64, "c" * 64, PIN)
        assert stage == approved[-1]
        deliveries.append(stage)
        index = len(deliveries)
        if stage == refuse_after:
            stream += REFUSAL
            exited = True
        elif index < len(lines):
            stream += lines[index]
        elif fault == "silent-exit":
            exited = True
        else:
            stream += TERMINAL
            exited = True
        return fault != "delivery"

    ticks = iter(range(10_000))
    finish = bind_host_stage_driver(bundle_sha256="b" * 64, grant_sha256="c" * 64, approve=approve,
                                    clock=lambda: 0, pause=lambda _seconds: next(ticks))
    try:
        terminal = finish({"logs": logs, "deliver_approval_pin": deliver}, ID, verify, publication_line, 1)
    except ValueError as error:
        return "refused:" + str(error), deliveries, stream, None
    return "ok", deliveries, stream, terminal


CONTROLS = {
    "": ("ok", list(STAGES)),
    "wrong-order": ("refused:matched_input:w5_qualification_stage_frame_binding", []),
    "replay": ("refused:generated qualification stage changed during approval", []),
    "malformed-pin": ("refused:generated qualification stage approval digest or deadline", []),
    "delivery": ("refused:generated qualification stage approval delivery refused", ["activation"]),
    "silent-exit": ("refused:generated qualification exited without terminal", list(STAGES)),
}


@pytest.mark.parametrize("fault", tuple(CONTROLS), ids=lambda fault: fault or "ok")
def test_live_stage_controls_match_the_recorded_native7_outcomes(fault: str) -> None:
    result, deliveries, stream, terminal = check(fault)
    assert (result, deliveries) == CONTROLS[fault]
    if not fault:
        assert terminal == (TERMINAL, stream)


@pytest.mark.parametrize("position", ("publication",) + STAGES)
def test_a_refusal_at_each_position_ends_the_relay_with_the_refusal_line(position: str) -> None:
    result, deliveries, stream, terminal = check("", refuse_after=position)
    assert result == "ok" and terminal == (REFUSAL, stream)
    assert deliveries == ([] if position == "publication" else list(STAGES[:STAGES.index(position) + 1]))


# CLOE-RC010-W5-FAILPOINT-TERMINAL1: a declared failure point ends the relay early with its failure terminal.
BUNDLE = "b" * 64


def failure_record(point: str, **changes) -> dict:
    record = {"schema": QUALIFICATION_FAILURE, "point": point, "refusal": FAILURE_REFUSALS[point],
              "reservation_sha256": "1" * 64, "terminal_sha256": "2" * 64,
              "scope": {"catalog_absent": True, "observer_absent": True,
                        "observer_was_login": point == "after_observer", "logins_absent": True}}
    return record | changes


def failure_line(point: str, **changes) -> bytes:
    return failure_terminal_line(canonical_bytes(failure_record(point, **changes)), bundle_sha256=BUNDLE,
                                 failure_point=point) + b"\n"


def raw_failure_line(point: str, record: dict, bundle: str = BUNDLE) -> bytes:
    return canonical_bytes({"schema": SUPERVISOR_FAILURE_TERMINAL, "bundle_sha256": bundle, "failure_point": point,
                            "failure_record": record}) + b"\n"


@dataclass
class RelayState:
    stream: bytes
    status: str = "running"
    emitted: bool = False
    checks: int = 0


def drive(
    declared: str | None, at: str, final: bytes, fault: str = ""
) -> tuple[str, list[str], list[str], tuple[bytes, bytes] | bytes]:
    """Relay normally until the slot `at` (a stage, or "terminal" after grade), where `final` is printed instead."""
    publication_line = PUBLICATION + b"\n"
    previous, lines = PIN, []
    for stage in STAGES:
        raw = make_stage_frame(stage, publication_sha256=PIN, previous_sha256=previous,
                               observed=dict.fromkeys(_STAGE_FIELDS[stage], PIN))
        previous = digest_bytes(raw)
        lines.append(raw + b"\n")
    slots = list(STAGES) + ["terminal"]
    state = RelayState(publication_line)
    deliveries: list[str] = []
    approved: list[str] = []

    def emit(index: int) -> None:
        if slots[index] == at:
            # A paused supervisor never prints; any other prints `final` and exits (or keeps running).
            state.stream += b"" if fault == "paused" else final
            state.emitted = True
            state.status = {"stay-running": "running", "paused": "paused"}.get(fault, "exited")
        elif index < len(lines):
            state.stream += lines[index]
        else:
            state.stream += TERMINAL
            state.status = "exited"

    def verify(status):
        if state.emitted:
            state.checks += 1
            if state.checks == 2 and fault == "drift":
                state.stream += b"late\n"
            if state.checks == 2 and fault == "container":
                raise ValueError("generated supervisor envelope changed")
        if status is not None and state.status != status:
            raise ValueError("generated supervisor state changed unexpectedly")
        return state.status

    def logs(container):
        return state.stream

    def approve(stage, frame, deadline, check_live):
        check_live()
        approved.append(stage)
        return PIN

    def deliver(container, bundle, grant, stage, pin, *, timeout):
        deliveries.append(stage)
        emit(len(deliveries))
        return True

    emit(0)
    ticks = iter(range(10_000))
    try:
        finish = bind_host_stage_driver(bundle_sha256=BUNDLE, grant_sha256="c" * 64, approve=approve,
                                        failure_point=declared, clock=lambda: 0, pause=lambda _s: next(ticks))
        result = finish({"logs": logs, "deliver_approval_pin": deliver}, ID, verify, publication_line, 1)
    except (ValueError, StopIteration) as error:
        return "refused:" + str(error), approved, deliveries, state.stream
    return "ok", approved, deliveries, result


@pytest.mark.parametrize("fault", ("", "stay-running"))
@pytest.mark.parametrize("point, stage", tuple(FAILURE_POINT_STAGES.items()))
def test_a_declared_failure_point_ends_the_relay_with_its_failure_terminal(point: str, stage: str, fault: str) -> None:
    line = failure_line(point)
    outcome, approved, deliveries, result = drive(point, stage, line, fault)
    earlier = list(STAGES[:STAGES.index(stage)])
    assert outcome == "ok" and approved == deliveries == earlier
    assert isinstance(result, tuple)
    terminal, transcript = result
    assert terminal == line and transcript.endswith(line) and transcript.count(b"\n") == len(earlier) + 2


FAILURE_REFUSED = {
    "one slot early": ("before_observer", "rank", failure_line("before_observer"),
                       "generated qualification failure terminal out of place"),
    "after_observer one slot early": ("after_observer", "model", failure_line("after_observer"),
                                      "generated qualification failure terminal out of place"),
    "other point's record": ("before_observer", "model", failure_line("after_observer"),
                             "generated qualification failure terminal point"),
    "after_observer given before_observer": ("after_observer", "grade", failure_line("before_observer"),
                                             "generated qualification failure terminal point"),
    "undeclared at the model slot": (None, "model", failure_line("before_observer"),
                                     "generated qualification failure terminal out of place"),
    "undeclared at the grade slot": (None, "grade", failure_line("after_observer"),
                                     "generated qualification failure terminal out of place"),
    "undeclared at the final slot": (None, "terminal", failure_line("after_observer"),
                                     "generated qualification failure terminal undeclared"),
    "ordinary terminal at the early slot": ("before_observer", "model", TERMINAL,
                                            "generated qualification failure point not reached"),
    "ordinary terminal at the grade slot": ("after_observer", "grade", TERMINAL,
                                            "generated qualification failure point not reached"),
    "wrong refusal": ("before_observer", "model",
                      raw_failure_line("before_observer", failure_record("before_observer",
                                                                         refusal=FAILURE_REFUSALS["after_observer"])),
                      "matched_input:w5_qualification_failure_record_binding"),
    "observer login flag": ("after_observer", "grade",
                            raw_failure_line("after_observer", failure_record("after_observer", scope={
                                "catalog_absent": True, "observer_absent": True, "observer_was_login": False,
                                "logins_absent": True})),
                            "matched_input:w5_qualification_failure_record_binding"),
    "catalog present": ("before_observer", "model",
                        raw_failure_line("before_observer", failure_record("before_observer", scope={
                            "catalog_absent": False, "observer_absent": True, "observer_was_login": False,
                            "logins_absent": True})),
                        "matched_input:w5_qualification_failure_record_binding"),
    "other bundle": ("before_observer", "model", raw_failure_line("before_observer", failure_record("before_observer"),
                                                                  bundle="d" * 64),
                     "matched_input:w5_qualification_failure_terminal_binding"),
    "non-canonical line": ("before_observer", "model",
                           json.dumps({"schema": SUPERVISOR_FAILURE_TERMINAL, "bundle_sha256": BUNDLE,
                                       "failure_point": "before_observer",
                                       "failure_record": failure_record("before_observer")}).encode() + b"\n",
                           "matched_input:w5_qualification_failure_terminal_binding"),
    "record digest not hex": ("before_observer", "model",
                              raw_failure_line("before_observer", failure_record("before_observer",
                                                                                 terminal_sha256="sha256:" + "2" * 64)),
                              "matched_input:w5_qualification_failure_record_binding"),
}


@pytest.mark.parametrize("label", list(FAILURE_REFUSED))
def test_every_other_early_ending_refuses_before_any_further_approval(label: str) -> None:
    declared, at, final, expected = FAILURE_REFUSED[label]
    outcome, approved, deliveries, _ = drive(declared, at, final)
    assert outcome == "refused:" + expected
    slots = list(STAGES) + ["terminal"]
    assert approved == deliveries == list(STAGES[:slots.index(at)])


@pytest.mark.parametrize("point, stage", tuple(FAILURE_POINT_STAGES.items()))
def test_a_declared_point_refuses_a_full_relay(point: str, stage: str) -> None:
    outcome, approved, deliveries, _ = drive(point, "never", b"")
    assert outcome == "refused:generated qualification failure point not reached"
    assert approved == deliveries == list(STAGES[:STAGES.index(stage)])


@pytest.mark.parametrize("fault, expected", (
    ("drift", "generated qualification stage history changed"),
    ("container", "generated supervisor envelope changed"),
    ("paused", "generated qualification stage state"),
))
def test_the_failure_terminal_needs_the_verified_container_and_unchanged_logs(fault: str, expected: str) -> None:
    outcome, approved, deliveries, _ = drive("before_observer", "model", failure_line("before_observer"), fault)
    assert outcome == "refused:" + expected and approved == deliveries == list(STAGES[:2])


@pytest.mark.parametrize("point", ("", "after_grade", "model", 1))
def test_an_unknown_failure_point_refuses_at_bind_time(point: object) -> None:
    with pytest.raises(ValueError, match="generated qualification failure point$"):
        bind_host_stage_driver(bundle_sha256=BUNDLE, grant_sha256="c" * 64, approve=None, failure_point=point)


@pytest.mark.parametrize("slot", STAGES)
def test_a_supervisor_refusal_still_ends_a_failure_point_relay_at_or_before_its_point(slot: str) -> None:
    outcome, approved, deliveries, result = drive("after_observer", slot, REFUSAL)
    assert outcome == "ok" and isinstance(result, tuple) and result[0] == REFUSAL
    assert approved == deliveries == list(STAGES[:STAGES.index(slot)])
