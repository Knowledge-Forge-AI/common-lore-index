"""Physical absence proof for unmeasured terminal runs during index recovery.

A terminal admitted+closed pair whose run directory is verifiably absent holds
no bytes or inodes, so recovery retires it (ADR 0048, CLOE-RC010-TEST-ADMISSION-
SCOPE1-FIX1 amendment). Absence is proven by exact ``lstat`` under the bound
scratch root's ``r/`` and ``.quarantine/<project>/`` on the bound device; any
alias, unsafe parent, unexpected error, or presence refuses.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Callable

from common_lore_index_test_support.resource_index_recovery_records import (
    QUARANTINED,
    VANISHED,
    IndexRecoveryError,
)


def vanished_run_probe(
    scratch_root: Path,
    project: str,
    scratch_device: int,
    observed_names: frozenset[str] = frozenset(),
) -> Callable[[str], str]:
    """Classify an unmeasured terminal run without reading or mutating it.

    Returns ``VANISHED`` only when the exact run directory is verifiably absent
    from both ``r/`` and ``.quarantine/<project>/`` on the bound scratch
    filesystem (a missing ``r/`` or quarantine directory is itself absence), and
    ``QUARANTINED`` for an exact, safe quarantined directory. Every other
    observation refuses. ``observed_names`` is every ``r/`` name the population
    scan saw; an unmeasured run whose name it saw (exactly or casefolded) is an
    alias or changed during the scan, so it refuses.
    """
    root = Path(scratch_root)
    folded_observed = frozenset(name.casefold() for name in observed_names)

    def probe(run_id: str) -> str:
        if run_id.casefold() in folded_observed:
            raise _ambiguous()
        runs = _directory_names(root / "r", scratch_device)
        if runs is not None:
            if run_id in runs:
                raise _present()
            if run_id.casefold() in {name.casefold() for name in runs}:
                raise _ambiguous()
            if not _absent(root / "r" / run_id):
                raise _present()
        quarantine = root / ".quarantine" / project
        held = None
        if _directory_names(root / ".quarantine", scratch_device) is not None:
            held = _directory_names(quarantine, scratch_device)
        if held is None:
            return VANISHED
        if run_id in held:
            entry = _lstat_or_none(quarantine / run_id)
            if (
                entry is None
                or stat.S_ISLNK(entry.st_mode)
                or not stat.S_ISDIR(entry.st_mode)
                or entry.st_uid != os.getuid()
                or entry.st_dev != scratch_device
            ):
                raise IndexRecoveryError(
                    "quarantined terminal run is unsafe",
                    reason="terminal_run_quarantine_unsafe",
                )
            return QUARANTINED
        if run_id.casefold() in {name.casefold() for name in held} or not _absent(
            quarantine / run_id
        ):
            raise _ambiguous()
        return VANISHED

    return probe


def _ambiguous() -> IndexRecoveryError:
    return IndexRecoveryError(
        "terminal run identity is ambiguous", reason="terminal_run_alias"
    )


def _present() -> IndexRecoveryError:
    return IndexRecoveryError(
        "terminal run is present but unmeasured",
        reason="terminal_run_present_unmeasured",
    )


def _unobservable() -> IndexRecoveryError:
    return IndexRecoveryError(
        "terminal run physical state is unobservable",
        reason="terminal_run_unobservable",
    )


def _lstat_or_none(path: Path) -> os.stat_result | None:
    try:
        return path.lstat()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise _unobservable() from error


def _absent(path: Path) -> bool:
    return _lstat_or_none(path) is None


def _directory_names(path: Path, device: int) -> frozenset[str] | None:
    """List a safe same-device directory; ``None`` when verifiably absent."""
    metadata = _lstat_or_none(path)
    if metadata is None:
        return None
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != os.getuid()
        or metadata.st_dev != device
    ):
        raise _unobservable()
    try:
        return frozenset(entry.name for entry in path.iterdir())
    except OSError as error:
        raise _unobservable() from error


__all__ = ["QUARANTINED", "VANISHED", "vanished_run_probe"]
