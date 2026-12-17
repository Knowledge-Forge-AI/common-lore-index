"""Own one generated native supervisor through its live publication handoff (NATIVE7).

This is the v11 successor of w5_native_qualification_supervisor.py. The publication exchange is unchanged.
The difference is that a documented supervisor refusal (cloe-w5-generated-supervisor-refusal-v1) can take the
place of any stage frame after publication, or of the terminal. The exchange checks read_supervisor_refusal
before verify_terminal, and the owner accepts the refusal only as a clean outcome:
- the exit status is exactly 2,
- the final owned stdout equals the verified transcript,
- the lifecycle's own refusal note names the same reason,
- cleanup succeeded.
Anything else still fails closed.

CLOE-RC010-W5-FAILPOINT-TERMINAL1: when the bundle declares ``failure_point``, the final line must instead be the
verified failure terminal for exactly that point (cloe-w5-generated-supervisor-failure-terminal-v1). It is returned
like a terminal, so the lifecycle still requires exit 0, the unchanged transcript and cleanup. A failure terminal
without a declared point, or any other final line with one, fails closed.

W5REC-R7: with no declared point, the final lines may instead be the rank-terminal frame
(cloe-w5-generated-supervisor-rank-terminal-v1) carrying a non-complete rank terminal's witness, followed by the
startup's TERMINAL line, whose ``terminal_sha256`` and ``terminal_bytes`` must equal the witness's. The frame is
returned like a terminal (exit 0, unchanged transcript, cleanup); the runner accepts the witness only after teardown.
"""

from functools import partial
from hashlib import sha256
import re
from time import monotonic, sleep

from w5_generated_supervisor_envelope import render_qualification_supervisor, verify_qualification_supervisor
from w5_generated_supervisor_lifecycle import _run_owned_supervisor, verify_terminal
from w5_native_qualification_observation import read_publication_frame
from w5_native_qualification_stage_frames import (
    FAILURE_POINT_STAGES, read_failure_terminal, read_rank_terminal_frame, read_supervisor_refusal,
)

_DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
REFUSAL_RESULT = "cloe-w5-generated-qualification-refusal-result-v1"
REFUSAL_EXIT_STATUS = 2


def await_publication(engine, identifier, verify, *, deadline, source, owner_plan, cohort, clock=monotonic, pause=sleep):
    """Wait for one complete observation on the exact running outer supervisor."""
    while clock() < deadline:
        verify("running")
        raw = engine["logs"](identifier)
        if raw:
            if type(raw) is not bytes or len(raw) > 4097 or raw.count(b"\n") > 1:
                raise ValueError("generated qualification publication stream")
            if b"\n" not in raw:
                pause(min(0.25, max(0, deadline - clock())))
                continue
            if not raw.endswith(b"\n"):
                raise ValueError("generated qualification publication stream")
            return raw, read_publication_frame(raw[:-1], source=source, owner_plan_sha256=owner_plan, cohort_sha256=cohort)
        pause(min(0.25, max(0, deadline - clock())))
    raise TimeoutError("generated qualification publication timed out")


def run_owned_qualification_supervisor(
    *, engine, root, inputs, image, bundle_sha256, grant_sha256, name, reserve_start, timeout,
    source, owner_plan, cohort, approve, finish, failure_point=None, clock=monotonic, pause=sleep,
):
    """Return the verified terminal, failure terminal or a clean refusal result; fail closed otherwise."""
    if failure_point is not None and (type(failure_point) is not str or failure_point not in FAILURE_POINT_STAGES):
        raise ValueError("generated qualification failure point")
    refused = []
    observed = {}

    def exchange(engine, identifier, verify, seconds):
        deadline = clock() + seconds
        first, observation = await_publication(
            engine, identifier, verify, deadline=deadline, source=source, owner_plan=owner_plan,
            cohort=cohort, clock=clock, pause=pause,
        )
        digest = approve(observation, deadline, lambda: verify("running"))
        if type(digest) is not str or _DIGEST.fullmatch(digest) is None or clock() >= deadline:
            raise ValueError("generated qualification approval digest or deadline")
        verify("running")
        if engine["logs"](identifier) != first:
            raise ValueError("generated qualification publication changed during review")
        if engine["deliver_approval_pin"](identifier, bundle_sha256, grant_sha256, "publication", digest,
                                          timeout=min(10, deadline - clock())) is not True:
            raise ValueError("generated qualification approval delivery refused")
        # A separate exact stage driver verifies all observations between publication and terminal.
        raw, transcript = finish(engine, identifier, verify, first, deadline)
        if clock() >= deadline:
            raise TimeoutError("generated qualification finish timed out")
        if type(raw) is not bytes or not raw.endswith(b"\n") or type(transcript) is not bytes or not transcript.endswith(raw):
            raise ValueError("generated qualification final frame")
        lines = raw[:-1].split(b"\n")
        if len(lines) == 2:
            witness = read_rank_terminal_frame(lines[0], bundle_sha256=bundle_sha256)
            terminal = verify_terminal(lines[1] + b"\n", bundle_sha256)
            if (witness is None or failure_point is not None or terminal["terminal_sha256"] != witness["witness_sha256"]
                    or terminal["terminal_bytes"] != witness["witness_bytes"]):
                raise ValueError("generated qualification rank terminal")
            return witness, transcript
        # The refusal check comes first; any other final line must be the exact terminal.
        reason = read_supervisor_refusal(raw[:-1])
        if reason is not None:
            refused.append((reason, transcript))
            return {"refusal": reason}, transcript
        failure = read_failure_terminal(raw[:-1], bundle_sha256=bundle_sha256)
        if failure is not None or failure_point is not None:
            if failure is None or failure["failure_point"] != failure_point:
                raise ValueError("generated qualification failure terminal")
            return failure, transcript
        return verify_terminal(raw, bundle_sha256), transcript

    def wait(identifier, *, timeout):
        status = engine["wait"](identifier, timeout=timeout)
        observed["status"] = status
        observed["logs"] = engine["logs"](identifier)
        return status

    if engine["legacy_census"]():
        raise ValueError("legacy generated supervisor is active")
    environment = engine["image_environment"](image)
    owned = dict(engine, wait=wait)
    try:
        result = _run_owned_supervisor(
            engine=owned, root=root, inputs=inputs, image=image, bundle_sha256=bundle_sha256,
            grant_sha256=grant_sha256, name=name, reserve_start=reserve_start, timeout=timeout,
            render=render_qualification_supervisor,
            verify_envelope=partial(verify_qualification_supervisor, environment=environment), exchange=exchange,
        )
    except RuntimeError as error:
        if not refused:
            raise
        reason, transcript = refused[0]
        notes = tuple(getattr(error, "__notes__", ()))
        if (len(refused) != 1 or str(error) != "generated supervisor reported failure"
                or observed.get("status") != REFUSAL_EXIT_STATUS or observed.get("logs") != transcript
                or notes != ("generated supervisor refusal " + reason,)):
            raise
        return {
            "schema": REFUSAL_RESULT, "reason": reason, "exit_status": REFUSAL_EXIT_STATUS,
            "frames": transcript.count(b"\n"), "transcript_sha256": sha256(transcript).hexdigest(),
            "bundle_sha256": bundle_sha256, "cleanup_verified": True,
        }
    if refused:
        raise ValueError("generated qualification refusal exited zero")
    return result
