"""Maintenance-only recovery for untrusted advisory-index authority."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from common_lore_index_test_support.resource_index import (
    lifecycle_record_capacity,
)
from common_lore_index_test_support.resource_index_operations import profile_headroom
from common_lore_index_test_support.resource_index_owned_inventory import (
    OwnedEntryChanged,
    OwnedEntryUnsafe,
    harness_record_run_ids,
    is_owned_entry,
    prior_owned_members,
)
from common_lore_index_test_support.resource_index_records import (
    LOCK_SCHEMA,
    owner_token as validate_owner_token,
    safe_run_id,
)
from common_lore_index_test_support.resource_index_recovery_records import (
    IndexRecoveryError,
)
from common_lore_index_test_support.resource_index_recovery_execution import (
    LEGACY_SUMMARY_SCHEMA as LEGACY_SUMMARY_SCHEMA,
    MAX_PRESERVED_GENERATION as MAX_PRESERVED_GENERATION,
    MaintenanceIndexBinding,
    PostRecoveryLifecycleUnresolved,
    RecordCapUnresolved,
    RecoveryResult,
    SharedStateChanged,
    _authority_snapshot as _authority_snapshot,
    _ensure_private_directory,
    _fsync_directory,
    _generation_rule as _generation_rule,
    execute_recover_index,
)
from common_lore_index_test_support.resource_ledger_io import (
    PrivateJsonError,
    read_private_json,
    write_private_json_exclusive,
)
from common_lore_index_test_support.resource_lifecycle_claim import (
    ClaimRegistry,
    MaintenanceHandle,
)
from common_lore_index_test_support.resource_run_cleanup import process_start_evidence
from common_lore_index_test_support.resource_scratch import (
    ScratchAccountingError,
    measure_scratch,
)
from common_lore_index_test_support.resource_validation import nonnegative_int


@dataclass(frozen=True)
class PopulationScan:
    """Owned-only scan: ``valid`` counts owned runs, ``ambiguous`` the rest."""

    entry_count: int
    valid_run_count: int
    ambiguous_run_count: int
    allocated_bytes: int
    inode_count: int
    internal_unsafe_link_count: int
    measured_names: frozenset[str]
    identities: tuple[tuple[str, int, int], ...]
    observed_names: frozenset[str] = frozenset()


@dataclass(frozen=True)
class AdmissionBarrier:
    owner_token: str
    device: int
    inode: int


def owned_scan_inputs(
    records_path: Path, inventory_path: Path
) -> tuple[frozenset[str], dict[str, tuple[int, int]]]:
    """Return record-claimed run IDs and the previous owned-only membership."""
    try:
        claimed = harness_record_run_ids(records_path)
    except OSError as error:
        raise IndexRecoveryError("index records are unreadable", reason="records_unreadable") from error
    return claimed, prior_owned_members(inventory_path)


def scan_run_population(
    scratch_root: Path,
    project: str,
    *,
    claimed_run_ids: frozenset[str] = frozenset(),
    prior_members: dict[str, tuple[int, int]] | None = None,
) -> PopulationScan:
    """Measure only harness-owned immediate entries; tally the rest unread."""
    project = safe_run_id(project)
    runs_root = Path(scratch_root) / "r"
    if runs_root.is_symlink():
        raise IndexRecoveryError("run population is unsafe", reason="run_population_unsafe")
    if not runs_root.exists():
        return PopulationScan(0, 0, 0, 0, 0, 0, frozenset(), ())
    runs_metadata = _owned_directory(runs_root, "run population")
    prior = dict(prior_members or {})

    def owned(entry: tuple[str, int, int]) -> bool:
        try:
            return is_owned_entry(
                runs_root / entry[0], project=project,
                runs_device=runs_metadata.st_dev,
                claimed_run_ids=claimed_run_ids, prior_members=prior,
            )
        except OwnedEntryUnsafe as error:
            raise IndexRecoveryError(
                "immediate run entry is unsafe", category="physical_entry_unsafe"
            ) from error
        except OwnedEntryChanged as error:
            raise SharedStateChanged() from error

    before = _population_snapshot(runs_root)
    selected = tuple(entry for entry in before if owned(entry))
    folded: dict[str, int] = {}
    for name, _device, _inode in before:
        folded[name.casefold()] = folded.get(name.casefold(), 0) + 1
    if any(folded[name.casefold()] > 1 for name, _d, _i in selected):
        raise IndexRecoveryError("run population identity is ambiguous", reason="run_population_ambiguous")
    allocated = inodes = unsafe_links = 0
    identities: list[tuple[str, int, int]] = []
    for name, device, inode in selected:
        run_root = runs_root / name
        metadata = _measurable_immediate(
            run_root, device, inode, expected_device=runs_metadata.st_dev
        )
        try:
            measurement = measure_scratch(run_root, reject_unsafe_links=False)
        except ScratchAccountingError as error:
            raise IndexRecoveryError(
                "run population is unmeasurable",
                category="physical_entry_unmeasurable",
            ) from error
        current = _measurable_immediate(
            run_root, device, inode, expected_device=runs_metadata.st_dev
        )
        if (current.st_dev, current.st_ino) != (
            metadata.st_dev,
            metadata.st_ino,
        ):
            raise SharedStateChanged()
        allocated += measurement.allocated_bytes
        inodes += measurement.inode_count
        unsafe_links += measurement.unsafe_link_count
        identities.append((name, device, inode))
    after = _population_snapshot(runs_root)
    if not set(selected) <= set(after) or any(
        owned(entry) for entry in after if entry not in set(selected)
    ):
        raise SharedStateChanged()
    return PopulationScan(
        len(before),
        len(selected),
        len(before) - len(selected),
        allocated,
        inodes,
        unsafe_links,
        frozenset(name for name, _device, _inode in selected),
        tuple(sorted(identities)),
        frozenset(name for name, _d, _i in before + after),
    )


def recover_index(
    binding: MaintenanceIndexBinding,
    registry: ClaimRegistry,
    maintenance: MaintenanceHandle,
    *,
    now_seconds: int,
    checkpoint: Callable[[str], None] | None = None,
    admission_barrier: AdmissionBarrier | None = None,
    preserved_terminal_names: frozenset[str] = frozenset(),
) -> RecoveryResult:
    """Install conservative authority without trusting the current summary."""
    return execute_recover_index(
        binding,
        registry,
        maintenance,
        now_seconds=now_seconds,
        checkpoint=checkpoint,
        admission_barrier=admission_barrier,
        preserved_terminal_names=preserved_terminal_names,
        lifecycle_capacity_fn=lifecycle_record_capacity,
    )


def acquire_admission_barrier(
    binding: MaintenanceIndexBinding,
    registry: ClaimRegistry,
    maintenance: MaintenanceHandle,
    *,
    now_seconds: int,
) -> AdmissionBarrier:
    registry.require_maintenance(maintenance)
    binding.revalidate()
    now = nonnegative_int(now_seconds, "admission barrier timestamp")
    _ensure_private_directory(binding.recovery_path)
    token = validate_owner_token(maintenance.owner_token)
    payload = {
        "schema": LOCK_SCHEMA,
        "owner_token": token,
        "process_id": os.getpid(),
        "process_start_evidence": process_start_evidence(),
        "created_at_seconds": now,
    }
    try:
        write_private_json_exclusive(binding.lock_path, payload)
    except FileExistsError as error:
        raise IndexRecoveryError("admission barrier is already held", reason="admission_barrier_held") from error
    metadata = binding.lock_path.stat(follow_symlinks=False)
    return AdmissionBarrier(token, metadata.st_dev, metadata.st_ino)


def require_admission_barrier(
    binding: MaintenanceIndexBinding,
    registry: ClaimRegistry,
    maintenance: MaintenanceHandle,
    barrier: AdmissionBarrier,
) -> None:
    registry.require_maintenance(maintenance)
    binding.revalidate()
    if not isinstance(barrier, AdmissionBarrier):
        raise IndexRecoveryError("admission barrier handle is invalid", reason="admission_barrier_invalid")
    try:
        payload = read_private_json(binding.lock_path)
        metadata = binding.lock_path.stat(follow_symlinks=False)
    except (OSError, PrivateJsonError) as error:
        raise IndexRecoveryError("admission barrier is unavailable", reason="admission_barrier_unavailable") from error
    if (
        payload.get("schema") != LOCK_SCHEMA
        or payload.get("owner_token") != barrier.owner_token
        or barrier.owner_token != maintenance.owner_token
        or (metadata.st_dev, metadata.st_ino) != (barrier.device, barrier.inode)
    ):
        raise IndexRecoveryError("admission barrier ownership changed", reason="admission_barrier_changed")


def release_admission_barrier(
    binding: MaintenanceIndexBinding,
    registry: ClaimRegistry,
    maintenance: MaintenanceHandle,
    barrier: AdmissionBarrier,
) -> None:
    require_admission_barrier(binding, registry, maintenance, barrier)
    tombstone = binding.recovery_path / (
        f"admission-release-{barrier.owner_token}.tmp"
    )
    if tombstone.exists() or tombstone.is_symlink():
        raise IndexRecoveryError("admission barrier release tombstone exists", reason="admission_barrier_tombstone_exists")
    try:
        os.rename(binding.lock_path, tombstone)
        payload = read_private_json(tombstone)
        metadata = tombstone.stat(follow_symlinks=False)
        if (
            payload.get("schema") != LOCK_SCHEMA
            or payload.get("owner_token") != barrier.owner_token
            or (metadata.st_dev, metadata.st_ino) != (barrier.device, barrier.inode)
        ):
            raise IndexRecoveryError("admission barrier ownership changed", reason="admission_barrier_changed")
        tombstone.unlink()
        _fsync_directory(binding.root)
    except (OSError, PrivateJsonError) as error:
        if tombstone.exists() and not binding.lock_path.exists():
            os.rename(tombstone, binding.lock_path)
        raise IndexRecoveryError("admission barrier release failed", reason="admission_barrier_release_failed") from error


def _population_snapshot(root: Path) -> tuple[tuple[str, int, int], ...]:
    # An entry that vanishes between iterdir and lstat is treated as absent:
    # foreign churn is ignored, and a vanished owned run fails the
    # before/after comparison in scan_run_population.
    try:
        values = []
        for path in root.iterdir():
            try:
                metadata = path.lstat()
            except FileNotFoundError:
                continue
            values.append((path.name, metadata.st_dev, metadata.st_ino))
        return tuple(sorted(values))
    except OSError as error:
        raise IndexRecoveryError("run population is unreadable", reason="run_population_unreadable") from error


def _measurable_immediate(
    path: Path,
    device: int,
    inode: int,
    *,
    expected_device: int,
):
    try:
        metadata = path.lstat()
    except OSError as error:
        raise SharedStateChanged() from error
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not (stat.S_ISDIR(metadata.st_mode) or stat.S_ISREG(metadata.st_mode))
        or metadata.st_uid != os.getuid()
        or metadata.st_dev != expected_device
        or (stat.S_ISREG(metadata.st_mode) and metadata.st_nlink != 1)
    ):
        raise IndexRecoveryError(
            "immediate run entry is unsafe", category="physical_entry_unsafe"
        )
    if (metadata.st_dev, metadata.st_ino) != (device, inode):
        raise SharedStateChanged()
    return metadata


def _owned_directory(path: Path, label: str):
    try:
        metadata = path.lstat()
    except OSError as error:
        raise IndexRecoveryError(f"{label} is unavailable", reason="run_population_unavailable") from error
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != os.getuid()
    ):
        raise IndexRecoveryError(f"{label} is unsafe", reason="run_population_unsafe")
    return metadata




__all__ = [
    "AdmissionBarrier",
    "IndexRecoveryError",
    "MaintenanceIndexBinding",
    "PopulationScan",
    "PostRecoveryLifecycleUnresolved",
    "RecordCapUnresolved",
    "RecoveryResult",
    "SharedStateChanged",
    "acquire_admission_barrier",
    "owned_scan_inputs",
    "profile_headroom",
    "release_admission_barrier",
    "recover_index",
    "require_admission_barrier",
    "scan_run_population",
]
