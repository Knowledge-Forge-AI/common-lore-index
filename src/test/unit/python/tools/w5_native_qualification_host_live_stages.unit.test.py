"""Prove the host stage driver relays ordered stage approvals and accepts each supervisor refusal position.

Port of the NATIVE7 (v11) live-stages proof against the in-tree driver. The fake reports "exited" only once the
supervisor has actually exited; the silent-exit case exits after the final delivery without a terminal.
"""

import json

import pytest

from retrieval_supplement_primitives import digest_bytes
from w5_native_qualification_live_stages import bind_host_stage_driver
from w5_native_qualification_stage_frames import _STAGE_FIELDS, make_stage_frame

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
