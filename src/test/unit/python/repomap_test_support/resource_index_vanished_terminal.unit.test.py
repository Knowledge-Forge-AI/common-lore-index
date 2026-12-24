"""CLOE-RC010-TEST-ADMISSION-SCOPE1-FIX1: vanished terminal runs retire in recovery."""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path

import pytest

import test_hygiene_maintenance as maintenance_tool
from common_lore_index_test_support import resource_index_recovery as recovery
from common_lore_index_test_support import resource_index_records as records
from common_lore_index_test_support.resource_hygiene_policy import HygieneProfile
from common_lore_index_test_support.resource_index import AdvisoryIndex
from common_lore_index_test_support.resource_index_recovery_records import plan_recovery_records
from common_lore_index_test_support.resource_ledger_io import write_private_json_exclusive
from common_lore_index_test_support.resource_lifecycle_claim import ClaimRegistry
from common_lore_index_test_support.resource_scratch import measure_scratch

PROJECT = "repo-map_dev"
QUOTA_BYTES, QUOTA_INODES = HygieneProfile.ORDINARY.quota
LEGACY_SUMMARY = {"schema": "repomap-test-hygiene-index-summary-v1", "generation": 4,
                  "allocated_bytes": 0, "inode_count": 0}


def _index(root: Path) -> Path:
    root.chmod(0o700)
    index_root = root / ".index" / PROJECT
    (index_root / "runs").mkdir(mode=0o700, parents=True)
    (root / ".index").chmod(0o700)
    index_root.chmod(0o700)
    write_private_json_exclusive(index_root / "summary.json", LEGACY_SUMMARY)
    return index_root


def _dir(root: Path, relative: str, payload: bytes = b"bytes") -> Path:
    path = root / relative
    path.mkdir(mode=0o700, parents=True)
    (path / "payload.bin").write_bytes(payload)
    return path


def _admission(run_id: str, version: int = 2) -> dict:
    if version == 1:
        return {"schema": "repomap-test-hygiene-admission-v1", "run_id": run_id,
                "phase": "run-tests-unit", "profile": "ordinary", "byte_quota": QUOTA_BYTES,
                "inode_quota": QUOTA_INODES, "admitted_at_seconds": 10}
    return {"schema": records.ADMISSION_SCHEMA, "run_id": run_id, "phase": "run-tests-unit",
            "profile": "ordinary", "byte_quota": QUOTA_BYTES, "inode_quota": QUOTA_INODES,
            "process_id": os.getpid(), "process_start_evidence": "a" * 64,
            "owner_token": "b" * 32, "configuration_sha256": "c" * 64,
            "admitted_at_seconds": 10}


def _close(run_id: str, version: int = 2, phase: str = "run-tests-unit") -> dict:
    if version == 1:
        return {"schema": "repomap-test-hygiene-close-v1", "run_id": run_id, "phase": phase,
                "retention_class": "successful-evidence", "allocated_bytes": 4_096,
                "inode_count": 3, "closed_at_seconds": 19}
    return {"schema": records.CLOSE_SCHEMA, "run_id": run_id, "phase": phase,
            "terminal_outcome": "passed", "retention_class": "successful-evidence",
            "allocated_bytes": 4_096, "inode_count": 3, "retained_evidence_bytes": 0,
            "closed_at_seconds": 19}


def _pair(index_root: Path, run_id: str, *, admitted: int = 2, closed: int = 2,
          close_phase: str = "run-tests-unit") -> None:
    runs = index_root / "runs"
    write_private_json_exclusive(runs / f"{run_id}.admitted.json", _admission(run_id, admitted))
    write_private_json_exclusive(runs / f"{run_id}.closed.json",
                                 _close(run_id, closed, close_phase))


def _recover(root: Path, **kwargs):
    registry = ClaimRegistry(root)
    handle = registry.acquire_maintenance("recover-index", now_seconds=10)
    try:
        binding = recovery.MaintenanceIndexBinding.bind(root, registry, handle)
        return recovery.recover_index(binding, registry, handle, now_seconds=20, **kwargs)
    finally:
        registry.release_maintenance(handle)


def _state(index_root: Path) -> tuple:
    files = sorted((index_root / "runs").iterdir())
    return (tuple((p.name, p.read_bytes()) for p in files),
            (index_root / "summary.json").read_bytes(),
            (index_root / "admission.lock").exists())


def _refused(root: Path, reason: str, **kwargs) -> recovery.IndexRecoveryError:
    with pytest.raises(recovery.IndexRecoveryError) as refused:
        _recover(root, **kwargs)
    assert refused.value.reason == reason
    return refused.value


@pytest.mark.parametrize("version", [1, 2])
def test_vanished_terminal_pairs_retire_with_owned_only_baseline(
    tmp_path: Path, version: int
) -> None:
    index_root = _index(tmp_path)
    for run_id in ("t-gone-1", "t-gone-2", "t-gone-3"):
        _pair(index_root, run_id, admitted=version, closed=version)
    owned = _dir(tmp_path, "r/t-present", b"p" * 30_000)
    _pair(index_root, "t-present")
    _dir(tmp_path, "r/foreign-work", b"f" * 50_000)
    expected = measure_scratch(owned, reject_unsafe_links=False)

    result = _recover(tmp_path)

    assert result.vanished_terminal_pairs_retired == 3
    assert result.redundant_terminal_pairs_reconciled == 4
    assert (result.records_remaining, result.active_runs_remaining) == (0, 0)
    assert list((index_root / "runs").iterdir()) == []
    bound = AdvisoryIndex.open(index_root, scratch_root=tmp_path).reconcile()
    assert (bound.allocated_bytes, bound.inode_count) == (
        expected.allocated_bytes, expected.inode_count)
    assert not (index_root / "admission.lock").exists()


def test_missing_run_root_is_verifiable_absence(tmp_path: Path) -> None:
    index_root = _index(tmp_path)
    _pair(index_root, "t-gone")

    result = _recover(tmp_path)

    assert (result.vanished_terminal_pairs_retired, result.records_remaining) == (1, 0)
    assert AdvisoryIndex.open(index_root, scratch_root=tmp_path).reconcile().allocated_bytes == 0


def test_absent_directory_active_admission_is_kept_not_retired(tmp_path: Path) -> None:
    # Deviation from the literal task text: the current contract keeps (never
    # retires) an absent-directory active admission at its full quota; it is
    # not a refusal (see test_r17 in resource_index_recovery_records).
    index_root = _index(tmp_path)
    write_private_json_exclusive(index_root / "runs" / "t-active.admitted.json",
                                 _admission("t-active"))

    result = _recover(tmp_path)

    assert result.vanished_terminal_pairs_retired == 0
    assert (result.records_remaining, result.active_runs_remaining) == (1, 1)
    assert (index_root / "runs" / "t-active.admitted.json").exists()
    bound = AdvisoryIndex.open(index_root, scratch_root=tmp_path).reconcile()
    assert (bound.allocated_bytes, bound.inode_count) == (QUOTA_BYTES, QUOTA_INODES)


@pytest.mark.parametrize("shape", ["phase", "version"])
def test_mismatched_pair_with_absent_directory_still_refuses(
    tmp_path: Path, shape: str
) -> None:
    index_root = _index(tmp_path)
    if shape == "phase":
        _pair(index_root, "t-gone", close_phase="other-phase")
    else:
        _pair(index_root, "t-gone", admitted=1, closed=2)
    before = _state(index_root)

    _refused(tmp_path, "terminal_pair_mismatch")

    assert _state(index_root) == before


def test_quarantined_terminal_run_is_preserved_not_retired(tmp_path: Path) -> None:
    index_root = _index(tmp_path)
    _dir(tmp_path, f".quarantine/{PROJECT}/t-held")
    _pair(index_root, "t-held")

    result = _recover(tmp_path)

    assert (result.vanished_terminal_pairs_retired, result.records_remaining) == (0, 2)
    assert AdvisoryIndex.open(index_root, scratch_root=tmp_path).reconcile().allocated_bytes == 4_096


def test_unsafe_quarantined_terminal_run_refuses(tmp_path: Path) -> None:
    index_root = _index(tmp_path)
    target = _dir(tmp_path, "elsewhere")
    (tmp_path / ".quarantine" / PROJECT).mkdir(mode=0o700, parents=True)
    (tmp_path / ".quarantine" / PROJECT / "t-held").symlink_to(target, target_is_directory=True)
    _pair(index_root, "t-held")
    before = _state(index_root)

    _refused(tmp_path, "terminal_run_quarantine_unsafe")
    assert _state(index_root) == before


def test_alias_directory_refuses(tmp_path: Path) -> None:
    index_root = _index(tmp_path)
    _dir(tmp_path, "r/T-GONE")
    _pair(index_root, "t-gone")
    before = _state(index_root)

    _refused(tmp_path, "terminal_run_alias")
    assert _state(index_root) == before


def test_alias_removed_between_scan_and_plan_still_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    index_root = _index(tmp_path)
    alias = _dir(tmp_path, "r/T-GONE")
    _pair(index_root, "t-gone")
    real_scan = recovery.scan_run_population

    def scan_then_remove(*args, **kwargs):
        scan = real_scan(*args, **kwargs)
        (alias / "payload.bin").unlink()
        alias.rmdir()
        return scan

    monkeypatch.setattr(recovery, "scan_run_population", scan_then_remove)
    _refused(tmp_path, "terminal_run_alias")
    assert len(list((index_root / "runs").iterdir())) == 2


def test_unsafe_run_root_refuses_absence(tmp_path: Path) -> None:
    index_root = _index(tmp_path)
    (tmp_path / "r").mkdir(mode=0o700)
    _pair(index_root, "t-gone")
    from common_lore_index_test_support.resource_index_vanished_runs import vanished_run_probe

    other_device = (tmp_path / "r").lstat().st_dev + 1
    with pytest.raises(recovery.IndexRecoveryError) as refused:
        vanished_run_probe(tmp_path, PROJECT, other_device)("t-gone")
    assert refused.value.reason == "terminal_run_unobservable"


def test_directory_reappearing_before_install_refuses_and_releases(tmp_path: Path) -> None:
    index_root = _index(tmp_path)
    _pair(index_root, "t-gone")
    before = _state(index_root)

    def reappear(stage: str) -> None:
        if stage == "before_inventory_write":
            _dir(tmp_path, "r/t-gone")

    _refused(tmp_path, "terminal_run_present_unmeasured", checkpoint=reappear)
    assert _state(index_root) == before  # records, summary kept; barrier released


def test_directory_reappearing_before_cleanup_keeps_records_and_barrier(tmp_path: Path) -> None:
    index_root = _index(tmp_path)
    _pair(index_root, "t-gone")
    records_before = _state(index_root)[0]

    def reappear(stage: str) -> None:
        if stage == "after_summary_replace":
            _dir(tmp_path, "r/t-gone")

    error = _refused(tmp_path, "record_cleanup_failed", checkpoint=reappear)
    assert error.__cause__ is not None
    assert _state(index_root)[0] == records_before
    # Post-install failure: the barrier and the recovery intent stay in place.
    assert (index_root / "admission.lock").exists()
    assert len(list((index_root / "recovery").glob("*.intent.json"))) == 1
    summary = json.loads((index_root / "summary.json").read_text())
    bound = AdvisoryIndex(index_root, tmp_path).reconcile()
    assert bound.allocated_bytes >= summary["allocated_bytes"] + 4_096


def test_direct_plan_without_probe_keeps_refusing(tmp_path: Path) -> None:
    index_root = _index(tmp_path)
    _pair(index_root, "t-gone")
    with pytest.raises(recovery.IndexRecoveryError, match="not redundant") as refused:
        plan_recovery_records(index_root / "runs", frozenset())
    assert refused.value.reason == "terminal_run_unmeasured"


def test_cli_refusal_carries_counts_only_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    index_root = _index(tmp_path)
    _pair(index_root, "t-mismatch", close_phase="other-phase")
    monkeypatch.setenv("REPOMAP_TEST_SCRATCH_ROOT", str(tmp_path))

    assert maintenance_tool.main(["recover-index"]) == 2
    output = capsys.readouterr().out
    payload = ast.literal_eval(output.strip())
    assert (payload["outcome"], payload["category"], payload["reason"]) == (
        "index_recovery_refused", "recovery_refused", "terminal_pair_mismatch")
    assert set(payload) <= {"outcome", "category", "reason", "index_parent_mode_action",
                            "index_parent_hardening_count"}
    assert str(tmp_path) not in output and "t-mismatch" not in output


def test_cli_success_reports_vanished_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    index_root = _index(tmp_path)
    _pair(index_root, "t-gone-1")
    _pair(index_root, "t-gone-2")
    monkeypatch.setenv("REPOMAP_TEST_SCRATCH_ROOT", str(tmp_path))

    assert maintenance_tool.main(["recover-index"]) == 0
    output = capsys.readouterr().out
    payload = json.loads(output)
    assert (payload["vanished_terminal_pairs_retired"], payload["terminal_pairs_reconciled"],
            payload["records_remaining"]) == (2, 2, 0)
    assert str(tmp_path) not in output and "t-gone" not in output
