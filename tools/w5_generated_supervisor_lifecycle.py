"""Own the single outer supervisor from exact create through cleanup."""

import re

from retrieval_supplement_primitives import strict_json
from w5_generated_supervisor_envelope import render_supervisor, verify_supervisor


TERMINAL = "cloe-w5-generated-supervisor-terminal-v1"
REFUSAL = "cloe-w5-generated-supervisor-refusal-v1"


def verify_terminal(raw, bundle_sha256):
    if type(raw) is not bytes or not 0 < len(raw) <= 8192:
        raise ValueError("generated supervisor terminal size")
    lines = raw.splitlines()
    if len(lines) != 1:
        raise ValueError("generated supervisor terminal count")
    terminal = strict_json(lines[0], maximum_bytes=8192)
    if (type(terminal) is not dict or set(terminal) != {"schema", "bundle_sha256", "terminal_sha256", "terminal_bytes"}
            or terminal["schema"] != TERMINAL or terminal["bundle_sha256"] != bundle_sha256
            or type(terminal["terminal_sha256"]) is not str
            or re.fullmatch(r"[0-9a-f]{64}", terminal["terminal_sha256"]) is None
            or type(terminal["terminal_bytes"]) is not int or not 0 < terminal["terminal_bytes"] <= 1024 * 1024):
        raise ValueError("generated supervisor terminal identity")
    return terminal


def failure_reason(engine, identifier, *, multiple_frames=False):
    """Retain only a bounded, approved refusal code from the owned stdout."""
    try:
        raw = engine["logs"](identifier)
        if type(raw) is not bytes or not 0 < len(raw) <= 8192:
            return None
        lines = raw.splitlines()
        if len(lines) != 1 and not multiple_frames:
            return None
        refusal = strict_json(lines[-1], maximum_bytes=8192)
        reason = refusal.get("reason") if type(refusal) is dict else None
        if (type(reason) is str and refusal.get("schema") == REFUSAL
                and (re.fullmatch(r"(?:matched_input:)?w5_[a-z0-9_]{1,120}", reason)
                     or reason in {"OSError", "RuntimeError", "ValueError", "TimeoutExpired", "CalledProcessError",
                                   "PermissionError", "FileNotFoundError"})):
            return reason
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def cleanup_owned_supervisor(engine, identifier, *, reconcile_exact_id=False):
    """Clean up the exact ID returned by create even if full inspection refuses."""
    inspection_error = None
    state = None
    try:
        row = engine["inspect"](identifier)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        inspection_error = error
    else:
        if row.get("Id") != identifier:
            if not reconcile_exact_id or engine["census"]() != {identifier}:
                raise RuntimeError("generated supervisor cleanup identity changed")
        else:
            observed_state = row.get("State")
            if type(observed_state) is dict:
                state = observed_state.get("Status")
    if state not in ("created", "exited", "dead"):
        try:
            engine["stop"](identifier)
        except (OSError, RuntimeError, ValueError):
            # Forced removal still targets only the immutable ID from create.
            pass
    try:
        engine["remove_force"](identifier)
    except (OSError, RuntimeError, ValueError):
        if engine["absent"](identifier) is not True:
            raise
    if engine["census"]() or engine["absent"](identifier) is not True:
        raise RuntimeError("generated supervisor cleanup unresolved") from inspection_error


def reconcile_created_supervisor(engine, *, name, image, inputs, bundle_sha256, grant_sha256, verify_envelope=verify_supervisor):
    """Remove only a sole, still-created supervisor matching the exact envelope."""
    candidates = engine["census"]()
    if not candidates:
        return
    if len(candidates) != 1:
        raise RuntimeError("generated supervisor create recovery census")
    identifier, = candidates
    if type(identifier) is not str or re.fullmatch(r"[0-9a-f]{64}", identifier) is None:
        raise RuntimeError("generated supervisor create recovery identifier")
    row = engine["inspect"](identifier)
    verify_envelope(row, name=name, identifier=identifier, image=image, inputs=inputs,
                      bundle_sha256=bundle_sha256, grant_sha256=grant_sha256, status="created")
    if row["State"]["Running"] is not False:
        raise RuntimeError("generated supervisor create recovery running state")
    cleanup_owned_supervisor(engine, identifier)


def run_owned_supervisor(*, engine, root, inputs, image, bundle_sha256, grant_sha256, name, reserve_start, timeout):
    """Exercise only the scoped engine callbacks after the bound start reservation."""
    return _run_owned_supervisor(
        engine=engine, root=root, inputs=inputs, image=image, bundle_sha256=bundle_sha256,
        grant_sha256=grant_sha256, name=name, reserve_start=reserve_start, timeout=timeout,
        render=render_supervisor, verify_envelope=verify_supervisor, exchange=None,
    )


def _run_owned_supervisor(
    *, engine, root, inputs, image, bundle_sha256, grant_sha256, name,
    reserve_start, timeout, render, verify_envelope, exchange,
):
    arguments = render(root=root, inputs=inputs, image=image, bundle_sha256=bundle_sha256,
                                  grant_sha256=grant_sha256, name=name)
    if type(timeout) is not int or not 0 < timeout <= 1200 or engine["census"]():
        raise ValueError("generated supervisor census or timeout")
    if reserve_start(bundle_sha256, grant_sha256, arguments) is not True:
        raise ValueError("generated supervisor start reservation required")
    try:
        identifier = engine["create"](arguments)
        if type(identifier) is not str or re.fullmatch(r"[0-9a-f]{64}", identifier) is None:
            raise ValueError("generated supervisor create identity unresolved")
    except BaseException as error:
        try:
            reconcile_created_supervisor(
                engine, name=name, image=image, inputs=inputs,
                bundle_sha256=bundle_sha256, grant_sha256=grant_sha256, verify_envelope=verify_envelope,
            )
        except Exception as cleanup_error:
            error.add_note("generated supervisor create cleanup failed: " + type(cleanup_error).__name__)
        raise

    def verify(status=None):
        if exchange is not None and engine["census"]() != {identifier}:
            raise RuntimeError("generated qualification supervisor census")
        row = engine["inspect"](identifier)
        current = row["State"]["Status"]
        if status is not None and current != status:
            raise ValueError("generated supervisor state changed unexpectedly")
        verify_envelope(row, name=name, identifier=identifier, image=image, inputs=inputs, bundle_sha256=bundle_sha256,
                          grant_sha256=grant_sha256, status=current)
        return current

    primary = None
    try:
        verify("created")
        if engine["census"]() != {identifier}:
            raise RuntimeError("generated supervisor sole ownership unresolved")
        engine["start"](identifier)
        terminal = None
        if exchange is not None:
            terminal, transcript = exchange(engine, identifier, verify, timeout)
        status = engine["wait"](identifier, timeout=timeout if terminal is None else 10)
        verify("exited")
        if type(status) is not int or status != 0:
            failure = RuntimeError("generated supervisor reported failure")
            if reason := failure_reason(engine, identifier, multiple_frames=exchange is not None):
                failure.add_note("generated supervisor refusal " + reason)
            raise failure
        if exchange is None:
            return verify_terminal(engine["logs"](identifier), bundle_sha256)
        if engine["logs"](identifier) != transcript:
            raise ValueError("generated qualification terminal transcript changed")
        return terminal
    except BaseException as error:
        primary = error
        if exchange is not None and (reason := failure_reason(engine, identifier, multiple_frames=True)):
            note = "generated supervisor refusal " + reason
            if note not in getattr(error, "__notes__", ()):
                error.add_note(note)
        raise
    finally:
        try:
            cleanup_owned_supervisor(engine, identifier, reconcile_exact_id=exchange is not None)
        except Exception as cleanup_error:
            if primary is None:
                raise
            primary.add_note("generated supervisor cleanup failed: " + type(cleanup_error).__name__)
