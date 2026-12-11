"""Name why a failure-point qualification run refused before its point, without leaking any message text.

FAILPOINT-DIAG1: NATIVE8 attempt 1 refused as ``w5_heldout_qualification_failure_scope`` and the run's own error
was discarded. A refusal after a failed run now keeps its existing code as the exact prefix and appends
``__at_<stage>__<cause>``, inside the host's unchanged refusal grammar. Standard library only, so the owner
capsule gains no other member.
"""

from collections.abc import Callable, Mapping
from hashlib import sha256
import os
from pathlib import Path
import re
from typing import Any

# The host's refusal grammar (``read_supervisor_refusal``, the lifecycle and the attempt binding all share it).
REASON = re.compile(r"(?:matched_input:)?w5_[a-z0-9_]{1,120}\Z")
# A refusal-shaped cause, including the ``w5_<area>:<code>`` form of ``require``; anything else is reported by type.
_CAUSE_CODE = re.compile(r"(?:matched_input:)?w5_([a-z0-9_:]{1,160})\Z")
# How far a failed run got, in order. ``_nodb`` is appended when the owned database was never recorded.
PROGRESS = ("start", "runtime", "approved", "reserved", "staged", "rankreq", "ranked", "observed")
_REASON_LIMIT = 120
_MIN_CAUSE = 16


def _coded(error: BaseException) -> bool:
    return _CAUSE_CODE.fullmatch(str(error)) is not None


def _leaf(error: BaseException, depth: int = 0) -> BaseException:
    """The first coded leaf of an exception group (at most four levels deep), else its first leaf."""
    if not isinstance(error, BaseExceptionGroup) or depth >= 4 or not error.exceptions:
        return error
    leaves = [_leaf(member, depth + 1) for member in error.exceptions]
    return next((leaf for leaf in leaves if _coded(leaf)), leaves[0])


def failure_cause(error: BaseException) -> str:
    """Name a failed run's error without its message text unless that message is a refusal code; never raises.

    The deepest coded error on the explicit ``raise ... from`` chain wins, so a lifecycle wrapper such as
    ``RoleOwnershipUnverified`` reports the engine refusal it carries. An uncoded error is reported by type, with
    the hashed source basename and line of its raising frame (the startup's hashed-site scheme).
    """
    try:
        chosen = current = _leaf(error)
        for _ in range(4):
            if current.__cause__ is None:
                break
            current = _leaf(current.__cause__)
            chosen = current if _coded(current) else chosen
        match = _CAUSE_CODE.fullmatch(str(chosen))
        if match is not None:
            return match.group(1).replace(":", "_")
        site, line, frame = "", 0, chosen.__traceback__
        for _ in range(256):
            if frame is None:
                break
            site, line, frame = os.path.basename(frame.tb_frame.f_code.co_filename), frame.tb_lineno, frame.tb_next
        kind = re.sub(r"[^a-z0-9]", "", type(chosen).__name__.lower())[:32] or "error"
        return f"type_{kind}_s{sha256(site.encode('utf-8', 'replace')).hexdigest()[:8]}_l{min(line, 999999)}"
    except Exception:
        return "unknown"


def diagnostic_reason(code: str, stage: str, cause: str) -> str:
    """Extend an existing refusal code with a bounded progress marker and cause; never raises.

    The result keeps ``code`` as its exact prefix and fullmatches ``REASON``. A cause too long for the remaining
    room is cut and given an 8-hex digest suffix; with too little room it is dropped, and the bare code is the last
    fallback.
    """
    try:
        head = f"{code}__at_{stage}"
        room = _REASON_LIMIT - len(head.removeprefix("matched_input:").removeprefix("w5_")) - 2
        cause = re.sub(r"[^a-z0-9_]", "_", cause.lower())
        if room >= _MIN_CAUSE and cause:
            if len(cause) > room:
                cause = cause[:room - 9] + "_" + sha256(cause.encode()).hexdigest()[:8]
            head = f"{head}__{cause}"
        return head if REASON.fullmatch(head) else code
    except Exception:
        return code


def _exists(check: Callable[[], bool]) -> bool:
    try:
        return check() is True
    except Exception:
        return False


def progress_stage(seen: Mapping[str, Any], *, ledger: Path, rank_controls: Callable[[], Path], observed: bool) -> str:
    """How far the run got (``PROGRESS``) from the owner's markers; the two probes only test existence.

    ``reserved`` means a spent ``primary-*`` record is in the ledger and ``staged`` means the rank controls hold
    ``rank-plan.json``; neither member is read, and no probe raises.
    """
    try:
        approved = "approved" in seen
        marks = (("observed", observed), ("ranked", "rank_sha256" in seen), ("rankreq", "rank_request" in seen),
                 ("staged", approved and _exists(lambda: os.path.lexists(rank_controls() / "rank-plan.json"))),
                 ("reserved", approved and _exists(lambda: any(name.startswith("primary-")
                                                               for name in os.listdir(ledger)))),
                 ("approved", approved), ("runtime", "runtime" in seen))
        stage = next((name for name, reached in marks if reached), "start")
        return stage if "database" in seen else stage + "_nodb"
    except Exception:
        return "unknown"
