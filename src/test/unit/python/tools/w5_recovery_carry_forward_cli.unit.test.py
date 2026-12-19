"""W5 recovery R8: the carry-forward checker's CLI, report and exit codes (spec 8.1; spec 9 item 12; ADR 0244).

A generated repository whose H commits the checker files exits 3 without the W4 attestation and 0 with it; a failing
H exits 1; usage errors and refusals exit 2. The production profile runs on the fixed commit H5 (the commit the
check is the check of; ADR 0245 decision 10) and must pass every item; it needs the H5, ``43d6659c`` and INV4 objects
and fails, not skips, when they are missing. Commits after H5 are checked by the separate post-H5 descent check.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess

import pytest

from src.test.unit.python.tools.w5_recovery_carry_forward_repo import GeneratedRepo
import w5_recovery_carry_forward_check as checker
from w5_recovery_carry_forward_paths import H5
from w5_recovery_carry_forward_profile import PRODUCTION, PROTOCOL

_TOOLS = Path(checker.__file__).resolve().parent
_CHECKER_FILES = ("w5_recovery_carry_forward_check.py", *checker.HELPER_SHA256)
_ATTESTATION = ("--w4-attestation-sha256", "a" * 64, "--w4-readback-recomputes", "no")


@pytest.fixture(scope="module")
def committed(tmp_path_factory: pytest.TempPathFactory) -> tuple[GeneratedRepo, str]:
    """A generated repository checked out, clean, at an H that commits the checker files."""
    repo = GeneratedRepo(tmp_path_factory.mktemp("w5cf-cli") / "repo")
    head = repo.head(lambda files: files.update({f"tools/{name}": (_TOOLS / name).read_bytes()
                                                 for name in _CHECKER_FILES}))
    repo.git("checkout", "-q", "--detach", head)
    return repo, head


def _main(repo: GeneratedRepo, head: str, output: Path, *extra: str) -> int:
    return checker.main([head, "--repo", str(repo.root), "--output", str(output), *extra], profile=repo.profile)


def test_the_helper_digests_pinned_in_the_checker_equal_the_helper_files() -> None:
    assert checker.helper_digests() == checker.HELPER_SHA256
    assert sorted(checker.HELPER_SHA256) == sorted(path.name for path in _TOOLS.glob("w5_recovery_carry_forward_*.py")
                                                   if path.name != "w5_recovery_carry_forward_check.py")


def test_a_passing_repository_exits_3_without_the_attestation_and_0_with_it(committed, tmp_path: Path) -> None:
    repo, head = committed
    first, again, attested = tmp_path / "first.json", tmp_path / "again.json", tmp_path / "attested.json"
    assert _main(repo, head, first) == 3
    assert stat.S_IMODE(first.stat().st_mode) == 0o600
    report = json.loads(first.read_bytes())
    assert report["schema"] == checker.SCHEMA and report["passed"] and not report["custodian_pass"]
    assert report["checker_matches_head"] and report["checkout"] == {"clean": True, "head_is_h": True}
    assert set(report["items"]) == set(checker.ITEMS) and report["attestation"] is None
    assert report["checker_sha256"] == checker.sha256((_TOOLS / _CHECKER_FILES[0]).read_bytes()).hexdigest()
    assert report["item_7_sha256"] == checker.sha256(checker.canonical_bytes(report["items"]["7"])).hexdigest()
    assert str(repo.root) not in first.read_text() and "w5-carry-forward-" not in first.read_text()
    assert _main(repo, head, again) == 3 and again.read_bytes() == first.read_bytes()
    assert _main(repo, head, attested, *_ATTESTATION) == 0
    final = json.loads(attested.read_bytes())
    assert final["custodian_pass"] and final["attestation"] == {"w4_run_record_sha256": "a" * 64,
                                                                "w4_readback_recomputes": False}


def test_an_attested_run_is_not_a_custodian_pass_off_h_or_on_a_dirty_checkout(committed, tmp_path: Path) -> None:
    repo, head = committed
    report, status = checker.run(repo.base, repo.root, {"w4_run_record_sha256": "a" * 64,
                                                       "w4_readback_recomputes": True}, repo.profile)
    assert status == 1 and not report["checkout"]["head_is_h"]
    stray = repo.root / "untracked.txt"
    stray.write_text("stray\n")
    try:
        assert _main(repo, head, tmp_path / "dirty.json", *_ATTESTATION) == 3
        assert json.loads((tmp_path / "dirty.json").read_bytes())["checkout"]["clean"] is False
    finally:
        stray.unlink()


def test_a_failing_repository_exits_1_and_names_the_item(committed, tmp_path: Path, capsys) -> None:
    repo, _head = committed
    failing = repo.head(lambda files: files.update({PROTOCOL: files[PROTOCOL] + b"changed\n"}))
    assert _main(repo, failing, tmp_path / "failing.json") == 1
    report = json.loads((tmp_path / "failing.json").read_bytes())
    assert not report["items"]["4c"]["passed"] and report["items"]["1"]["passed"]
    assert "FAIL item 4c" in capsys.readouterr().err


@pytest.mark.parametrize("extra", [("--w4-attestation-sha256", "a" * 64), ("--w4-readback-recomputes", "yes"),
                                   ("--w4-attestation-sha256", "A" * 64, "--w4-readback-recomputes", "no"),
                                   ("--unknown-flag",)])
def test_usage_errors_exit_2(committed, tmp_path: Path, extra: tuple[str, ...]) -> None:
    repo, head = committed
    assert _main(repo, head, tmp_path / "usage.json", *extra) == 2
    assert not (tmp_path / "usage.json").exists()


def test_refusals_exit_2(committed, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, head = committed
    existing = tmp_path / "existing.json"
    existing.write_text("{}")
    assert _main(repo, head, existing) == 2 and existing.read_text() == "{}"
    assert _main(repo, "no-such-revision", tmp_path / "unknown.json") == 2
    monkeypatch.setitem(checker.HELPER_SHA256, "w5_recovery_carry_forward_git.py", "0" * 64)
    assert _main(repo, head, tmp_path / "helper.json") == 2


def test_an_error_outside_an_item_or_an_unwritable_report_exits_2(committed, tmp_path: Path,
                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    """Closeout review F1: exit 1 is reserved for an item failure; any other error exits 2 and leaves no report."""
    repo, head = committed
    assert _main(repo, head, tmp_path / "missing" / "report.json") == 2
    assert not (tmp_path / "missing").exists()

    def broken(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("git", 1)

    monkeypatch.setattr(checker, "run", broken)
    assert _main(repo, head, tmp_path / "timeout.json") == 2 and not (tmp_path / "timeout.json").exists()


def test_a_tree_that_an_attribute_alters_is_refused(tmp_path: Path) -> None:
    """``git archive`` output must equal the tree; an ``export-ignore`` attribute makes the extraction differ."""
    repo = GeneratedRepo(tmp_path / "repo")
    head = repo.head(lambda files: files.update({".gitattributes": b"docs/notes.md export-ignore\n"}))
    assert _main(repo, head, tmp_path / "altered.json") == 2


def test_h5_passes_every_item_under_the_production_profile() -> None:
    """The production run on H5 in this clone (about half a minute: two full extractions and every closure)."""
    clone = _TOOLS.parent
    for revision in (H5, PRODUCTION.base, PRODUCTION.inv4):
        present = subprocess.run(("git", "-C", str(clone), "cat-file", "-e", f"{revision}^{{commit}}"),
                                 capture_output=True).returncode == 0
        assert present, f"w5_carry_forward_objects_missing: this clone lacks {revision}"
    report, status = checker.run(H5, clone, None)
    failing = {name: item["failures"] for name, item in report["items"].items() if not item["passed"]}
    assert report["passed"] and not failing, failing
    assert status == 3 and report["base"]["commit"] == PRODUCTION.base and report["head"]["commit"] == H5
    assert report["items"]["4a"]["details"]["entries"] == 149
    assert report["items"]["7"]["details"]["program_entries"][-1] == "run_w5_heldout_successor"
    assert all(hit["passed"] for hit in report["items"]["4d"]["details"]["hits"])
    assert os.environ.get("PYTHONOPTIMIZE") in (None, "")
