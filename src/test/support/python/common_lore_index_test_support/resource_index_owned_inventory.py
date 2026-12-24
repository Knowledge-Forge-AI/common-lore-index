"""Harness-owned accounting scope for advisory-index inventories.

The shared scratch run directory holds other projects' and agents' work. The
watermark bound therefore counts only entries this harness owns: runs named
by its own index records, runs carrying an exact Common Lore Index test
manifest, and members of the previous owned-only inventory whose physical
identity is unchanged (ADR 0048, 2026-12-09 amendment). Every other entry is
tallied but never measured, adopted, or mutated.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Any

from common_lore_index_test_support.resource_index_physical_membership import (
    PHYSICAL_INVENTORY_SCHEMA,
    RECOVERY_PHYSICAL_INVENTORY_SCHEMA,
)
from common_lore_index_test_support.resource_index_records import (
    INVENTORY_MEMBERSHIP_SCHEMA,
    INVENTORY_SCHEMA,
    RECOVERY_INVENTORY_MEMBERSHIP_SCHEMA,
    RECOVERY_INVENTORY_SCHEMA,
    safe_run_id,
)
from common_lore_index_test_support.resource_ledger_io import (
    PrivateJsonError,
    read_private_json,
)
from common_lore_index_test_support.resource_validation import (
    HygieneValidationError,
    exact_object,
    nonnegative_int,
    sha256_hex,
)
from common_lore_index_test_support.test_scratch import (
    MANIFEST_SCHEMA,
    TestScratchError,
    read_run_manifest,
)


OWNED_INVENTORY_SCHEMA = "repomap-test-hygiene-index-inventory-v4"
RECOVERY_OWNED_INVENTORY_SCHEMA = "repomap-test-hygiene-index-recovery-inventory-v5"
ACCOUNTING_SCOPE = "harness_owned_runs"
RECOVER_INDEX_COMMAND = (
    "REPOMAP_TEST_SCRATCH_ROOT=<scratch-root> "
    "python3 tools/test_hygiene_maintenance.py recover-index"
)
FOREIGN_INCLUSIVE_INVENTORY_SCHEMAS = frozenset({
    INVENTORY_SCHEMA,
    INVENTORY_MEMBERSHIP_SCHEMA,
    PHYSICAL_INVENTORY_SCHEMA,
    RECOVERY_INVENTORY_SCHEMA,
    RECOVERY_INVENTORY_MEMBERSHIP_SCHEMA,
    RECOVERY_PHYSICAL_INVENTORY_SCHEMA,
})
MANIFEST_MAX_BYTES = 65_536
_COMMON_KEYS = frozenset({
    "schema", "scratch_filesystem_id", "initialization_mode",
    "inventory_at_seconds", "accounting_scope", "allocated_bytes",
    "inode_count", "population_entry_count", "owned_run_count",
    "uncounted_entry_count", "internal_unsafe_link_count",
    "measured_owned_entries", "provenance_record_id",
})
_RECOVERY_KEYS = _COMMON_KEYS | {
    "recovery_record_id", "generation_basis", "prior_generation",
}


class ForeignInclusiveInventoryError(HygieneValidationError):
    """A pre-amendment inventory counted every entry of the shared run root."""


class OwnedEntryUnsafe(Exception):
    """An entry claimed by an index record is not a safe owned directory."""


class OwnedEntryChanged(Exception):
    """An entry claimed by an index record vanished during classification."""


def validate_owned_inventory(payload: Any) -> dict[str, Any]:
    payload = exact_object(payload, set(_COMMON_KEYS), "owned inventory record")
    if payload["schema"] != OWNED_INVENTORY_SCHEMA:
        raise HygieneValidationError("unsupported owned inventory schema")
    _validate_owned_common(payload)
    return payload


def validate_recovery_owned_inventory(payload: Any) -> dict[str, Any]:
    payload = exact_object(
        payload, set(_RECOVERY_KEYS), "recovery owned inventory record"
    )
    if payload["schema"] != RECOVERY_OWNED_INVENTORY_SCHEMA:
        raise HygieneValidationError("unsupported recovery owned inventory schema")
    _validate_owned_common(payload)
    sha256_hex(payload["recovery_record_id"], "recovery record id")
    basis = payload["generation_basis"]
    if basis not in {"preserved_increment", "recovery_epoch"}:
        raise HygieneValidationError("unsupported recovery generation basis")
    if basis == "preserved_increment":
        nonnegative_int(payload["prior_generation"], "prior generation")
    elif payload["prior_generation"] is not None:
        raise HygieneValidationError("recovery epoch cannot claim prior generation")
    return payload


def owned_entries(
    identities: tuple[tuple[str, int, int], ...],
) -> list[dict[str, int | str]]:
    return [
        {"run_id": run_id, "device": device, "inode": inode}
        for run_id, device, inode in identities
    ]


def harness_record_run_ids(records_path: Path) -> frozenset[str]:
    """Return run IDs named by admission or close record filenames.

    Record contents are validated by their existing readers; a stray name
    can only widen the owned set, which is the conservative direction.
    """
    names = set()
    for path in Path(records_path).iterdir():
        for suffix in (".admitted.json", ".closed.json"):
            if path.name.endswith(suffix):
                try:
                    names.add(safe_run_id(path.name[: -len(suffix)]))
                except HygieneValidationError:
                    pass
    return frozenset(names)


def prior_owned_members(inventory_path: Path) -> dict[str, tuple[int, int]]:
    """Return the previous owned-only membership, or nothing when untrusted."""
    try:
        raw = read_private_json(inventory_path)
        schema = raw.get("schema")
        if schema == OWNED_INVENTORY_SCHEMA:
            payload = validate_owned_inventory(raw)
        elif schema == RECOVERY_OWNED_INVENTORY_SCHEMA:
            payload = validate_recovery_owned_inventory(raw)
        else:
            return {}
    except (OSError, PrivateJsonError, HygieneValidationError):
        return {}
    return {
        entry["run_id"]: (entry["device"], entry["inode"])
        for entry in payload["measured_owned_entries"]
    }


def is_owned_entry(
    run_root: Path,
    *,
    project: str,
    runs_device: int,
    claimed_run_ids: frozenset[str],
    prior_members: dict[str, tuple[int, int]],
) -> bool:
    """Classify one immediate run entry without following links or measuring it."""
    try:
        run_id = safe_run_id(run_root.name)
    except HygieneValidationError:
        return False
    claimed = run_id in claimed_run_ids
    try:
        metadata = run_root.lstat()
    except OSError as error:
        if claimed:
            raise OwnedEntryChanged() from error
        return False
    safe_directory = (
        stat.S_ISDIR(metadata.st_mode)
        and metadata.st_uid == os.getuid()
        and metadata.st_dev == runs_device
    )
    if claimed:
        if not safe_directory:
            raise OwnedEntryUnsafe()
        return True
    if not safe_directory:
        return False
    if prior_members.get(run_id) == (metadata.st_dev, metadata.st_ino):
        return True
    return has_owned_manifest(run_root, project)


def has_owned_manifest(run_root: Path, project: str) -> bool:
    """Accept an exact Common Lore Index test manifest; a ledger is not required."""
    manifest = run_root / "manifest.json"
    try:
        metadata = manifest.lstat()
    except OSError:
        return False
    if (
        not stat.S_ISREG(metadata.st_mode)
        or metadata.st_uid != os.getuid()
        or metadata.st_size > MANIFEST_MAX_BYTES
    ):
        return False
    try:
        payload = read_run_manifest(run_root)
        physical = payload.get("physical_run_root")
        return (
            payload.get("schema") == MANIFEST_SCHEMA
            and payload.get("project") == project
            and payload.get("run_kind") == "test"
            and payload.get("run_id") == run_root.name
            and type(physical) is str
            and bool(physical)
            and Path(physical).resolve() == run_root.resolve()
        )
    except (OSError, RuntimeError, TestScratchError, TypeError, ValueError):
        return False


def _validate_owned_common(payload: dict[str, Any]) -> None:
    sha256_hex(payload["scratch_filesystem_id"], "scratch filesystem identity")
    if payload["initialization_mode"] != "maintenance_inventory":
        raise HygieneValidationError("unsupported maintenance inventory mode")
    if payload["accounting_scope"] != ACCOUNTING_SCOPE:
        raise HygieneValidationError("unsupported inventory accounting scope")
    nonnegative_int(payload["inventory_at_seconds"], "inventory timestamp")
    nonnegative_int(payload["allocated_bytes"], "allocated_bytes")
    nonnegative_int(payload["inode_count"], "inode_count")
    population = nonnegative_int(payload["population_entry_count"], "population count")
    owned = nonnegative_int(payload["owned_run_count"], "owned run count")
    uncounted = nonnegative_int(
        payload["uncounted_entry_count"], "uncounted entry count"
    )
    if owned + uncounted != population:
        raise HygieneValidationError("owned population counts do not reconcile")
    nonnegative_int(
        payload["internal_unsafe_link_count"], "internal unsafe link count"
    )
    entries = payload["measured_owned_entries"]
    if type(entries) is not list or len(entries) != owned:
        raise HygieneValidationError("owned membership count does not reconcile")
    names = []
    folded = set()
    for value in entries:
        entry = exact_object(value, {"run_id", "device", "inode"}, "owned entry")
        name = safe_run_id(entry["run_id"])
        nonnegative_int(entry["device"], "owned entry device")
        nonnegative_int(entry["inode"], "owned entry inode")
        if name.casefold() in folded:
            raise HygieneValidationError("owned run identity is ambiguous")
        folded.add(name.casefold())
        names.append(name)
    if names != sorted(names):
        raise HygieneValidationError("owned entries are not sorted")
    sha256_hex(payload["provenance_record_id"], "provenance record id")


__all__ = [
    "ACCOUNTING_SCOPE",
    "FOREIGN_INCLUSIVE_INVENTORY_SCHEMAS",
    "ForeignInclusiveInventoryError",
    "OWNED_INVENTORY_SCHEMA",
    "OwnedEntryChanged",
    "OwnedEntryUnsafe",
    "RECOVERY_OWNED_INVENTORY_SCHEMA",
    "RECOVER_INDEX_COMMAND",
    "harness_record_run_ids",
    "has_owned_manifest",
    "is_owned_entry",
    "owned_entries",
    "prior_owned_members",
    "validate_owned_inventory",
    "validate_recovery_owned_inventory",
]
