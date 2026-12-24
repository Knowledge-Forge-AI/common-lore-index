"""Relay exact, ordered rank, model and grade approvals through the outer owner."""

import os
from time import monotonic, sleep

from retrieval_body_study_files import publish_pinned_root_member, read_member, read_pinned_root
from w5_heldout_authority_channel import private_authority_backing
from retrieval_supplement_primitives import digest_bytes, is_digest
from w5_native_qualification_pin import await_pin
from w5_native_role_inspection import Backing, check_role_backings
from w5_native_qualification_stage_frames import (
    FAILURE_POINT_STAGES, read_failure_terminal, read_rank_terminal_frame, read_stage_frame, read_supervisor_refusal,
    verify_stage_reply,
)

_STAGES = ("activation", "rank", "model", "grade")
# W5REC-R7: after the rank approval, a non-complete rank terminal's witness frame may replace the next stage frame.
_RANK_TERMINAL_SLOTS = ("model", "grade")


def verify_outer_backings(approval_mount, control_root, role_roots):
    """Refuse every role backing overlapping the outer approval or digest channel."""
    def identity(path):
        info = path.stat()
        return info.st_dev, info.st_ino

    def backing(root):
        if root.resolve(strict=True) != root or not root.is_dir():
            raise ValueError("generated qualification outer backing")
        return Backing(identity(root), frozenset(identity(parent) for parent in root.parents))

    outer = (backing(approval_mount), backing(control_root))
    if outer[0].overlaps(outer[1]):
        raise ValueError("generated qualification outer backing overlap")
    guests = check_role_backings(rank=role_roots["rank"], grade=role_roots["grade"], model=role_roots["model"])
    for role in guests.values():
        if any(backing.overlaps(guest) for backing in outer for guest in role.values()):
            raise ValueError("generated qualification outer authority overlaps guest")
    return outer


def bind_stage_exchange(*, approval_mount, private_approval, emit, timeout):
    """Read hash-bound stage replies without mapping the approval root into any guest."""
    if (approval_mount.resolve(strict=True) != approval_mount or not approval_mount.is_mount()
            or not os.statvfs(approval_mount).f_flag & os.ST_RDONLY):
        raise ValueError("generated qualification stage approval mount")

    backing = private_authority_backing(private_approval)

    def exchange(stage, frame):
        emit(frame + b"\n")
        expected = await_pin(stage=stage, timeout=timeout)
        if not os.statvfs(approval_mount).f_flag & os.ST_RDONLY:
            raise ValueError("generated qualification stage approval mount changed")
        member = f"{stage}-approval.json"
        reply = read_member(approval_mount, member, max_bytes=4096, expected_sha256=expected)
        verify_stage_reply(reply, stage=stage, request=frame)
        publish_pinned_root_member(private_approval, member, reply, expected_identity=backing.identity)
        with read_pinned_root(private_approval, expected_identity=backing.identity) as read:
            return read(member, max_bytes=4096, expected_sha256=expected)

    return exchange


def _await_next(engine, identifier, verify, prefix, deadline, *, clock, pause, terminal=False, early=False,
                pair=False):
    """Return the next complete line with the owner state observed before reading it.

    ``early`` is the declared failure point's slot: a stage frame or a terminal may arrive there, so it reads with
    terminal semantics but refuses at once in any state other than running or exited. ``pair`` (W5REC-R7) also
    admits the startup's TERMINAL line already following the rank-terminal frame; only the first line is returned.
    """
    terminal = terminal or early
    lines = 2 if pair else 1
    while clock() < deadline:
        # A supervisor may print its refusal and exit between polls, so read the state instead of requiring it.
        current = verify(None)
        if early and current not in ("running", "exited"):
            raise ValueError("generated qualification stage state")
        observed = engine["logs"](identifier)
        if type(observed) is not bytes or not observed.startswith(prefix):
            raise ValueError("generated qualification stage history changed")
        remainder = observed[len(prefix):]
        if remainder:
            if len(remainder) > 4097 * lines or remainder.count(b"\n") > lines:
                raise ValueError("generated qualification stage stream")
            if pair and b"\n" in remainder:
                return remainder[:remainder.index(b"\n") + 1], current
            if b"\n" not in remainder:
                if terminal and current == "exited":
                    raise ValueError("generated qualification exited with partial terminal")
                if not terminal and current != "running":
                    raise ValueError("generated qualification stage state")
                pause(min(0.25, max(0, deadline - clock())))
                continue
            if not remainder.endswith(b"\n"):
                raise ValueError("generated qualification stage stream")
            return remainder, current
        if terminal and current == "exited":
            raise ValueError("generated qualification exited without terminal")
        if not terminal and current != "running":
            raise ValueError("generated qualification stage state")
        pause(min(0.25, max(0, deadline - clock())))
    raise TimeoutError("generated qualification stage observation timed out")


def bind_host_stage_driver(*, bundle_sha256, grant_sha256, approve, failure_point=None, clock=monotonic, pause=sleep):
    """Close the ordered stage stream over the same exact container identity.

    With a declared ``failure_point`` the stream must end early, exactly where that point's stage frame was expected
    (model for before_observer, grade for after_observer), with the failure terminal for that point; no approval or
    delivery follows it. Any other line there, a failure terminal anywhere else, or one when no point is declared,
    refuses. The supervisor-refusal path is unchanged.

    With no declared point (W5REC-R7), the model and grade slots read with the same early semantics, because the
    rank-terminal frame may arrive there and the supervisor then exits. The frame is followed by exactly the
    startup's TERMINAL line and nothing else; both are returned together as the final lines, with no approval or
    delivery after them, and the supervisor requires the TERMINAL line to bind the frame's witness. The frame is
    refused anywhere else, after the loop, and whenever a failure point is declared.
    """
    if failure_point is not None and (type(failure_point) is not str or failure_point not in FAILURE_POINT_STAGES):
        raise ValueError("generated qualification failure point")
    early = None if failure_point is None else FAILURE_POINT_STAGES[failure_point]

    def finish(engine, identifier, verify, publication_line, deadline):
        prefix = publication_line
        publication = digest_bytes(publication_line[:-1])
        previous = publication
        for stage in _STAGES:
            witness_slot = early is None and stage in _RANK_TERMINAL_SLOTS
            line, state = _await_next(engine, identifier, verify, prefix, deadline, clock=clock, pause=pause,
                                      early=stage == early or witness_slot, pair=witness_slot)
            prefix += line
            witness = read_rank_terminal_frame(line[:-1], bundle_sha256=bundle_sha256)
            if witness_slot and witness is None and engine["logs"](identifier) != prefix:
                # Only the rank-terminal frame may be followed (by the TERMINAL line) at a witness slot.
                raise ValueError("generated qualification stage stream")
            if read_supervisor_refusal(line[:-1]) is not None:
                # The documented startup refusal is terminal: no approval or delivery follows it.
                return line, prefix
            failure = read_failure_terminal(line[:-1], bundle_sha256=bundle_sha256)
            if failure is not None:
                if stage != early:
                    raise ValueError("generated qualification failure terminal out of place")
                if failure["failure_point"] != failure_point:
                    raise ValueError("generated qualification failure terminal point")
                verify(None)
                if engine["logs"](identifier) != prefix:
                    raise ValueError("generated qualification stage history changed")
                return line, prefix
            if witness is not None:
                if not witness_slot:
                    raise ValueError("generated qualification rank terminal out of place")
                terminal, _ = _await_next(engine, identifier, verify, prefix, deadline, clock=clock, pause=pause,
                                          terminal=True)
                prefix += terminal
                verify(None)
                if engine["logs"](identifier) != prefix:
                    raise ValueError("generated qualification stage history changed")
                return line + terminal, prefix
            if stage == early:
                raise ValueError("generated qualification failure point not reached")
            if state != "running":
                raise ValueError("generated qualification stage state")
            frame = read_stage_frame(line[:-1], stage=stage, publication_sha256=publication, previous_sha256=previous)
            pin = approve(stage, frame, deadline, lambda: verify("running"))
            if not is_digest(pin) or clock() >= deadline:
                raise ValueError("generated qualification stage approval digest or deadline")
            verify("running")
            if engine["logs"](identifier) != prefix:
                raise ValueError("generated qualification stage changed during approval")
            if engine["deliver_approval_pin"](identifier, bundle_sha256, grant_sha256, stage, pin,
                                              timeout=min(10, deadline - clock())) is not True:
                raise ValueError("generated qualification stage approval delivery refused")
            previous = digest_bytes(line[:-1])
        terminal, _ = _await_next(engine, identifier, verify, prefix, deadline, clock=clock, pause=pause,
                                  terminal=True)
        if read_failure_terminal(terminal[:-1], bundle_sha256=bundle_sha256) is not None:
            raise ValueError("generated qualification failure terminal undeclared")
        if read_rank_terminal_frame(terminal[:-1], bundle_sha256=bundle_sha256) is not None:
            raise ValueError("generated qualification rank terminal out of place")
        return terminal, prefix + terminal

    return finish
