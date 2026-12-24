"""CLOE-RC010-TEST-ADMISSION-SCOPE1: watermarks count harness-owned runs only."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

import test_hygiene_maintenance as maintenance_tool
from common_lore_index_test_support import resource_index_recovery as recovery
from common_lore_index_test_support import resource_index_physical_membership as physical
from common_lore_index_test_support import resource_index_records as records
from common_lore_index_test_support.resource_hygiene_policy import GIB, HygieneProfile
from common_lore_index_test_support.resource_index import AdvisoryIndex, HostAdmissionRefused
from common_lore_index_test_support.resource_index_bootstrap import canonical_json, filesystem_identity
from common_lore_index_test_support.resource_index_maintenance import compact_index, rebuild_inventory
from common_lore_index_test_support.resource_index_owned_inventory import (
    RECOVERY_OWNED_INVENTORY_SCHEMA, prior_owned_members,
)
from common_lore_index_test_support.resource_ledger_io import read_private_json, write_private_json, write_private_json_exclusive
from common_lore_index_test_support.resource_lifecycle_claim import ClaimRegistry
from common_lore_index_test_support.resource_scratch import measure_scratch

PROJECT = "repo-map_dev"
QUOTA_BYTES, QUOTA_INODES = HygieneProfile.ORDINARY.quota


def _index_dir(root: Path, summary: dict | None) -> Path:
    root.chmod(0o700)
    index_root = root / ".index" / PROJECT
    (index_root / "runs").mkdir(mode=0o700, parents=True)
    (root / ".index").chmod(0o700)
    index_root.chmod(0o700)
    if summary is not None:
        write_private_json_exclusive(index_root / "summary.json", summary)
    return index_root


def _legacy_summary(generation: int = 4) -> dict:
    return {"schema": "repomap-test-hygiene-index-summary-v1", "generation": generation,
            "allocated_bytes": 0, "inode_count": 0}


def _owned_run(root: Path, run_id: str, payload: bytes = b"owned-bytes") -> Path:
    run = root / "r" / run_id
    run.mkdir(mode=0o700, parents=True)
    (run / "payload.bin").write_bytes(payload)
    (run / "manifest.json").write_text(json.dumps({
        "schema": "repomap-test-scratch-manifest-v1", "project": PROJECT,
        "phase": "SCOPE1", "run_kind": "test", "run_id": run_id,
        "physical_run_root": str(run), "state": "passed",
    }), encoding="utf-8")
    return run


def _plain_dir(root: Path, name: str, payload: bytes = b"foreign") -> Path:
    path = root / "r" / name
    path.mkdir(mode=0o700, parents=True)
    (path / "payload.bin").write_bytes(payload)
    return path


def _foreign_population(root: Path) -> list[Path]:
    nested = _plain_dir(root, "cloe-product256-1122", b"x" * 200_000)
    (nested / "worktree" / "src").mkdir(parents=True)
    (nested / "worktree" / "src" / "big.bin").write_bytes(b"y" * 300_000)
    other = _plain_dir(root, "other-project")
    (other / "manifest.json").write_text(json.dumps({
        "schema": "repomap-test-scratch-manifest-v1", "project": "other_dev",
        "run_kind": "test", "run_id": "other-project",
        "physical_run_root": str(other)}), encoding="utf-8")
    malformed = _plain_dir(root, "malformed")
    (malformed / "manifest.json").write_text("{}", encoding="utf-8")
    invalid = _plain_dir(root, "bad name")
    loose = root / "r" / "loose.txt"
    loose.write_bytes(b"z" * 50_000)
    outside = root / "outside"
    outside.mkdir(mode=0o700)
    (outside / "payload.bin").write_bytes(b"o" * 400_000)
    (root / "r" / "linked").symlink_to(outside, target_is_directory=True)
    return [nested, other, malformed, invalid, loose, outside]


def _tree_identity(paths: list[Path]) -> tuple:
    seen = []
    for top in paths:
        items = [top] + (sorted(top.rglob("*")) if top.is_dir() else [])
        for item in items:
            meta = item.lstat()
            seen.append((str(item), meta.st_ino, meta.st_size, meta.st_mtime_ns))
    return tuple(seen)


def _maintenance(root: Path, purpose: str, now: int = 10):
    registry = ClaimRegistry(root)
    return registry, registry.acquire_maintenance(purpose, now_seconds=now)


def _recover(root: Path, now: int = 20):
    registry, handle = _maintenance(root, "recover-index", now - 10)
    binding = recovery.MaintenanceIndexBinding.bind(root, registry, handle)
    result = recovery.recover_index(binding, registry, handle, now_seconds=now)
    registry.release_maintenance(handle)
    return result


def _admission(run_id: str) -> dict:
    return {"schema": records.ADMISSION_SCHEMA, "run_id": run_id, "phase": "SCOPE1",
            "profile": "ordinary", "byte_quota": QUOTA_BYTES, "inode_quota": QUOTA_INODES,
            "process_id": os.getpid(), "process_start_evidence": "a" * 64,
            "owner_token": "b" * 32, "configuration_sha256": "c" * 64,
            "admitted_at_seconds": 10}


def _pair(records_path: Path, run_id: str, closed_at: int = 19) -> None:
    write_private_json_exclusive(records_path / f"{run_id}.admitted.json", _admission(run_id))
    write_private_json_exclusive(records_path / f"{run_id}.closed.json", {
        "schema": records.CLOSE_SCHEMA, "run_id": run_id, "phase": "SCOPE1",
        "terminal_outcome": "passed", "retention_class": "successful-evidence",
        "allocated_bytes": 4_096, "inode_count": 3, "retained_evidence_bytes": 0,
        "closed_at_seconds": closed_at})


def _admit(index: AdvisoryIndex, run_id: str, *, hard_bytes: int, hard_inodes: int):
    return index.admit(
        run_id=run_id, phase="SCOPE1", profile=HygieneProfile.ORDINARY,
        hard_watermark_bytes=hard_bytes, hard_watermark_inodes=hard_inodes,
        admitted_at_seconds=30, process_id=os.getpid(),
        process_start_evidence="d" * 64, owner_token="e" * 32,
        configuration_sha256="f" * 64)


@pytest.mark.parametrize("operation", ["recover_index", "rebuild_inventory"])
def test_a_foreign_and_ambiguous_entries_do_not_contribute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    if operation == "recover_index":
        index_root = _index_dir(tmp_path, _legacy_summary())
    else:
        tmp_path.chmod(0o700)
        index_root = tmp_path / ".index" / PROJECT
        AdvisoryIndex.initialize_empty(index_root, scratch_root=tmp_path,
                                       requesting_run_id=None, initialized_at_seconds=1)
    foreign = _foreign_population(tmp_path)
    owned = _owned_run(tmp_path, "t0000000001")  # manifest, deliberately no ledger
    expected = measure_scratch(owned, reject_unsafe_links=False)
    before = _tree_identity(foreign)
    measured: list[Path] = []
    real_measure = recovery.measure_scratch

    def spy(path: Path, **kwargs):
        measured.append(Path(path))
        return real_measure(path, **kwargs)

    monkeypatch.setattr(recovery, "measure_scratch", spy)
    if operation == "recover_index":
        result = _recover(tmp_path)
        counts = (result.run_root_count, result.valid_run_count, result.ambiguous_run_count)
    else:
        registry, handle = _maintenance(tmp_path, "inventory")
        result = rebuild_inventory(AdvisoryIndex.open(index_root, scratch_root=tmp_path),
                                   registry, handle, now_seconds=20, operator_requested=True)
        counts = (7, result.run_count, result.ambiguous_count)

    assert counts == (7, 1, 6)
    assert measured == [owned]
    assert (result.allocated_bytes, result.inode_count) == (
        expected.allocated_bytes, expected.inode_count)
    inventory = read_private_json(index_root / "inventory.json")
    assert inventory["accounting_scope"] == "harness_owned_runs"
    assert inventory["population_entry_count"] == 7
    assert [e["run_id"] for e in inventory["measured_owned_entries"]] == ["t0000000001"]
    bound = AdvisoryIndex.open(index_root, scratch_root=tmp_path).reconcile()
    assert (bound.allocated_bytes, bound.inode_count) == (
        expected.allocated_bytes, expected.inode_count)
    assert _tree_identity(foreign) == before
    assert (tmp_path / "r" / "linked").is_symlink()


def test_b_owned_closed_and_active_runs_still_count(tmp_path: Path) -> None:
    index_root = _index_dir(tmp_path, _legacy_summary())
    runs = index_root / "runs"
    active = _plain_dir(tmp_path, "t-active", b"a" * 10_000)  # record-only ownership
    write_private_json_exclusive(runs / "t-active.admitted.json", _admission("t-active"))
    closed = _plain_dir(tmp_path, "t-closed", b"c" * 20_000)
    _pair(runs, "t-closed")
    manifest_only = _owned_run(tmp_path, "t-manifest", b"m" * 30_000)
    _plain_dir(tmp_path, "t-foreign", b"f" * 40_000)
    owned = [measure_scratch(p, reject_unsafe_links=False) for p in (active, closed, manifest_only)]

    result = _recover(tmp_path)
    index = AdvisoryIndex.open(index_root, scratch_root=tmp_path)
    bound = index.reconcile()

    assert (result.valid_run_count, result.ambiguous_run_count) == (3, 1)
    assert result.redundant_terminal_pairs_reconciled == 1
    assert bound.active_runs == 1
    assert bound.allocated_bytes == sum(m.allocated_bytes for m in owned) + QUOTA_BYTES
    assert bound.inode_count == sum(m.inode_count for m in owned) + QUOTA_INODES
    # Compaction: an uncounted directory's close folds; a counted member is preserved.
    _pair(runs, "t-foreign")
    _pair(runs, "t-manifest")
    registry, handle = _maintenance(tmp_path, "compact", 30)
    compaction = compact_index(index, registry, handle)
    assert (compaction.accounting_folded_runs, compaction.snapshot_preserved_runs) == (1, 1)
    assert compaction.allocated_bytes == result.allocated_bytes + 4_096


def test_b_prior_owned_member_is_carried_forward_when_manifest_breaks(tmp_path: Path) -> None:
    index_root = _index_dir(tmp_path, _legacy_summary())
    run = _owned_run(tmp_path, "t-member", b"k" * 25_000)
    first = _recover(tmp_path)
    (run / "manifest.json").write_text("{}", encoding="utf-8")
    assert prior_owned_members(index_root / "inventory.json") == {
        "t-member": (run.lstat().st_dev, run.lstat().st_ino)}

    second = _recover(tmp_path, now=21)

    assert second.valid_run_count == 1
    assert second.allocated_bytes == first.allocated_bytes > 0


@pytest.mark.parametrize("dimension", ["bytes", "inodes"])
def test_c_hard_watermark_still_refuses_on_owned_usage(tmp_path: Path, dimension: str) -> None:
    index_root = _index_dir(tmp_path, _legacy_summary())
    _owned_run(tmp_path, "t-owned", b"o" * 70_000)
    big = _plain_dir(tmp_path, "foreign-big", b"F" * 2_000_000)
    _recover(tmp_path)
    index = AdvisoryIndex.open(index_root, scratch_root=tmp_path)
    bound = index.reconcile()
    assert bound.allocated_bytes < measure_scratch(big).allocated_bytes
    exact_bytes = bound.allocated_bytes + QUOTA_BYTES
    exact_inodes = bound.inode_count + QUOTA_INODES

    with pytest.raises(HostAdmissionRefused, match=f"hard_{dimension[:-1]}_watermark"):
        _admit(index, "t-refused",
               hard_bytes=exact_bytes - (dimension == "bytes"),
               hard_inodes=exact_inodes - (dimension == "inodes"))
    assert _admit(index, "t-admitted", hard_bytes=exact_bytes, hard_inodes=exact_inodes)


def _legacy_inventory(schema: str, fs_id: str) -> dict:
    base = {"schema": schema, "scratch_filesystem_id": fs_id,
            "initialization_mode": "maintenance_inventory", "inventory_at_seconds": 5,
            "allocated_bytes": 506_168_860_672, "inode_count": 9_402_527}
    recovery_fields = {"population_entry_count": 0, "valid_run_count": 0,
                       "ambiguous_run_count": 0, "internal_unsafe_link_count": 0,
                       "recovery_record_id": "c" * 64, "generation_basis": "recovery_epoch",
                       "prior_generation": None}
    extras: dict[str, dict[str, object]] = {
        records.INVENTORY_SCHEMA: {},
        records.INVENTORY_MEMBERSHIP_SCHEMA: {"measured_run_entries": []},
        physical.PHYSICAL_INVENTORY_SCHEMA: {"measured_physical_entries": []},
        records.RECOVERY_INVENTORY_SCHEMA: recovery_fields,
        records.RECOVERY_INVENTORY_MEMBERSHIP_SCHEMA: {**recovery_fields, "measured_run_entries": []},
        physical.RECOVERY_PHYSICAL_INVENTORY_SCHEMA: {**recovery_fields, "measured_physical_entries": []},
    }
    extra = extras[schema]
    seed = {**base, **extra}
    return {**seed, "provenance_record_id": hashlib.sha256(canonical_json(seed)).hexdigest()}


LEGACY_VALIDATORS = {
    records.INVENTORY_SCHEMA: records.validate_inventory,
    records.INVENTORY_MEMBERSHIP_SCHEMA: records.validate_inventory_membership,
    physical.PHYSICAL_INVENTORY_SCHEMA: physical.validate_physical_inventory,
    records.RECOVERY_INVENTORY_SCHEMA: records.validate_recovery_inventory,
    records.RECOVERY_INVENTORY_MEMBERSHIP_SCHEMA: records.validate_recovery_inventory_membership,
    physical.RECOVERY_PHYSICAL_INVENTORY_SCHEMA: physical.validate_recovery_physical_inventory,
}


def _install_legacy(root: Path, schema: str, generation: int = 7) -> Path:
    index_root = _index_dir(root, None)
    inventory = _legacy_inventory(schema, filesystem_identity(root))
    assert LEGACY_VALIDATORS[schema](dict(inventory)) == inventory  # integrity-valid fixture
    write_private_json(index_root / "inventory.json", inventory)
    write_private_json(index_root / "summary.json", {
        "schema": records.SUMMARY_SCHEMA, "scratch_filesystem_id": inventory["scratch_filesystem_id"],
        "generation": generation, "initialization_mode": "maintenance_inventory",
        "inventory_at_seconds": 5, "provenance_record_id": inventory["provenance_record_id"],
        "allocated_bytes": inventory["allocated_bytes"], "inode_count": inventory["inode_count"]})
    return index_root


@pytest.mark.parametrize("schema", sorted(LEGACY_VALIDATORS))
def test_d_foreign_inclusive_inventory_is_refused_naming_recover_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, schema: str
) -> None:
    index_root = _install_legacy(tmp_path, schema)

    for attempt in (lambda: AdvisoryIndex.open(index_root, scratch_root=tmp_path),
                    lambda: AdvisoryIndex(index_root, tmp_path).reconcile()):
        with pytest.raises(HostAdmissionRefused) as refused:
            attempt()
        message = str(refused.value)
        assert "recover-index" in message and "maintenance_required" in message
        assert "foreign scratch entries" in message and str(tmp_path) not in message
    monkeypatch.setenv("REPOMAP_TEST_SCRATCH_ROOT", str(tmp_path))
    with pytest.raises(HostAdmissionRefused, match="recover-index"):
        maintenance_tool.main(["inventory"])
    assert prior_owned_members(index_root / "inventory.json") == {}


def test_d_recover_index_migrates_v4_to_owned_baseline(tmp_path: Path) -> None:
    index_root = _install_legacy(tmp_path, physical.RECOVERY_PHYSICAL_INVENTORY_SCHEMA)
    owned = _owned_run(tmp_path, "t-owned")
    _plain_dir(tmp_path, "foreign", b"F" * 500_000)

    result = _recover(tmp_path)

    assert (result.generation, result.generation_basis, result.prior_generation) == (
        8, "preserved_increment", 7)
    assert read_private_json(index_root / "inventory.json")["schema"] == RECOVERY_OWNED_INVENTORY_SCHEMA
    index = AdvisoryIndex.open(index_root, scratch_root=tmp_path)
    assert index.reconcile().allocated_bytes == measure_scratch(owned).allocated_bytes
    assert _admit(index, "t-next", hard_bytes=80 * GIB, hard_inodes=3_000_000)


def test_d_safe_empty_bootstrap_summary_still_opens(tmp_path: Path) -> None:
    tmp_path.chmod(0o700)
    index = AdvisoryIndex.initialize_empty(tmp_path / ".index" / PROJECT, scratch_root=tmp_path,
                                           requesting_run_id=None, initialized_at_seconds=1)
    assert index.reconcile().allocated_bytes == 0


@pytest.mark.parametrize("arrival", ["foreign", "owned"])
def test_population_churn_refuses_only_for_owned_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, arrival: str
) -> None:
    _index_dir(tmp_path, _legacy_summary())
    _owned_run(tmp_path, "t-first")
    real_measure = recovery.measure_scratch

    def arriving(path: Path, **kwargs):
        if arrival == "owned":
            _owned_run(tmp_path, "t-arrived")
        else:
            _plain_dir(tmp_path, "foreign-arrived")
        return real_measure(path, **kwargs)

    monkeypatch.setattr(recovery, "measure_scratch", arriving)
    if arrival == "owned":
        with pytest.raises(recovery.SharedStateChanged):
            _recover(tmp_path)
        return
    assert _recover(tmp_path).valid_run_count == 1


def test_foreign_entry_vanishing_during_snapshot_is_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _owned_run(tmp_path, "t-first")
    runs_root = tmp_path / "r"
    real_iterdir = Path.iterdir

    def with_phantom(self: Path):
        yield from real_iterdir(self)
        if self == runs_root:
            yield runs_root / "foreign-vanished"  # listed, gone before lstat

    monkeypatch.setattr(Path, "iterdir", with_phantom)
    scan = recovery.scan_run_population(tmp_path, PROJECT)
    assert (scan.entry_count, scan.valid_run_count) == (1, 1)


@pytest.mark.parametrize("shape", ["symlink", "file"])
def test_record_claimed_entry_that_is_not_a_directory_refuses(tmp_path: Path, shape: str) -> None:
    index_root = _index_dir(tmp_path, _legacy_summary())
    target = _plain_dir(tmp_path, "elsewhere")
    claimed = tmp_path / "r" / "t-claimed"
    if shape == "symlink":
        claimed.symlink_to(target, target_is_directory=True)
    else:
        claimed.write_bytes(b"not-a-run")
    write_private_json_exclusive(index_root / "runs" / "t-claimed.admitted.json",
                                 _admission("t-claimed"))

    with pytest.raises(recovery.IndexRecoveryError, match="unsafe") as refused:
        _recover(tmp_path)
    assert refused.value.category == "physical_entry_unsafe"
    assert claimed.is_symlink() == (shape == "symlink")


def test_oversized_or_symlinked_manifest_is_not_ownership(tmp_path: Path) -> None:
    from common_lore_index_test_support.resource_index_owned_inventory import has_owned_manifest

    run = _owned_run(tmp_path, "t-big")
    assert has_owned_manifest(run, PROJECT)
    manifest = run / "manifest.json"
    manifest.write_text(manifest.read_text() + " " * 70_000, encoding="utf-8")
    assert not has_owned_manifest(run, PROJECT)
    linked = _owned_run(tmp_path, "t-linked")
    (linked / "manifest.json").rename(tmp_path / "real.json")
    (linked / "manifest.json").symlink_to(tmp_path / "real.json")
    assert not has_owned_manifest(linked, PROJECT)
