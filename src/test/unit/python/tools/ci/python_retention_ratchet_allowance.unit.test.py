"""ADR 0245 ratchet allowance: only a pinned file's exact recorded findings are excused."""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path
import re
from typing import Any

import pytest

from ci import python_retention_inventory as inventory
from ci import python_retention_rationale_allowance as allowance

_REPO_ROOT = Path(__file__).resolve().parents[6]
_PINNED, _OTHER = "tools/pinned.py", "tools/other.py"
_BYTES = b"import os\nimport sys\n"


def _ruff(path: str, code: str = "F401") -> dict[str, Any]:
    return {"path": path, "code": code, "message": "m", "location": {"row": 1, "column": 1}}


def _mypy(path: str, code: str = "attr-defined", **extra: Any) -> dict[str, Any]:
    return {"path": path, "line": 1, "code": code, "message": "m", **extra}


def _check(findings: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {"status": "failed" if findings else "passed", "count": len(findings), "findings": findings,
            "completed": True, **extra}


def _result(ruff: list[dict[str, Any]], mypy: list[dict[str, Any]] | None = None,
            lengths: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    checks = {"ruff": _check(ruff), "mypy": _check(mypy or []), "file_length": _check(lengths or [], limit=400)}
    passed = all(check["status"] == "passed" for check in checks.values())
    return {"schema": "repomap-python-quality-profiles-result-v1", "status": "passed" if passed else "failed",
            "paths": [_PINNED, _OTHER], "analyzed_paths": [_PINNED, _OTHER], "checks": checks}


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "tools").mkdir()
    (tmp_path / _PINNED).write_bytes(_BYTES)
    (tmp_path / _OTHER).write_bytes(_BYTES)
    record = allowance.RatchetAllowance(
        path=_PINNED, sha256=hashlib.sha256(_BYTES).hexdigest(),
        findings=(("ruff", "F401"), ("ruff", "F401")), adr="docs/adr/test.md",
    )
    monkeypatch.setattr(allowance, "RATCHET_ALLOWANCES", (record,))
    return tmp_path


def _unchanged(result: dict[str, Any], repo: Path) -> None:
    before = copy.deepcopy(result)
    assert allowance.excuse_pinned_findings(result, repo) == before


def test_exact_pin_excuses_the_findings_and_passes_the_root(repo: Path) -> None:
    result = _result([_ruff(_PINNED), _ruff(_PINNED)])
    excused = allowance.excuse_pinned_findings(result, repo)
    assert excused["status"] == "passed"
    assert excused["checks"]["ruff"] == {"status": "passed", "count": 0, "findings": [], "completed": True,
                                         "excused_findings": [_ruff(_PINNED), _ruff(_PINNED)]}
    assert excused["checks"]["mypy"] == result["checks"]["mypy"]
    assert result["checks"]["ruff"]["count"] == 2  # the input is not mutated


def test_other_files_keep_their_findings_and_the_root_still_fails(repo: Path) -> None:
    excused = allowance.excuse_pinned_findings(
        _result([_ruff(_PINNED), _ruff(_OTHER), _ruff(_PINNED)], mypy=[_mypy(_OTHER)]), repo)
    assert excused["status"] == "failed"
    assert excused["checks"]["ruff"]["findings"] == [_ruff(_OTHER)]
    assert excused["checks"]["ruff"]["count"] == 1 and excused["checks"]["ruff"]["status"] == "failed"
    assert excused["checks"]["mypy"]["findings"] == [_mypy(_OTHER)]


def test_one_changed_byte_excuses_nothing(repo: Path) -> None:
    (repo / _PINNED).write_bytes(_BYTES + b"\n")
    _unchanged(_result([_ruff(_PINNED), _ruff(_PINNED)]), repo)


@pytest.mark.parametrize(
    "ruff, mypy, lengths",
    [
        pytest.param([_ruff(_PINNED)] * 3, [], [], id="extra-code"),
        pytest.param([_ruff(_PINNED)], [], [], id="missing-code"),
        pytest.param([_ruff(_PINNED), _ruff(_PINNED, "F811")], [], [], id="different-code"),
        pytest.param([_ruff(_PINNED)], [_mypy(_PINNED, "F401")], [], id="mypy-not-ruff"),
        pytest.param([_ruff(_PINNED)] * 2, [_mypy(_PINNED)], [], id="extra-mypy"),
        pytest.param([_ruff(_PINNED)] * 2, [], [{"path": _PINNED, "line_count": 401}], id="extra-length"),
    ],
)
def test_any_other_finding_set_excuses_nothing(
    repo: Path, ruff: list[dict[str, Any]], mypy: list[dict[str, Any]], lengths: list[dict[str, Any]],
) -> None:
    _unchanged(_result(ruff, mypy, lengths), repo)


def test_the_same_bytes_under_another_path_excuse_nothing(repo: Path) -> None:
    _unchanged(_result([_ruff(_OTHER), _ruff(_OTHER)]), repo)


def test_an_unanalyzed_pinned_path_or_absent_file_excuses_nothing(repo: Path) -> None:
    result = _result([_ruff(_PINNED), _ruff(_PINNED)])
    _unchanged(dict(result, analyzed_paths=[_OTHER]), repo)
    (repo / _PINNED).unlink()
    _unchanged(result, repo)


def test_tool_failures_and_incomplete_checks_are_returned_unchanged(repo: Path) -> None:
    result = _result([_ruff(_PINNED), _ruff(_PINNED)])
    _unchanged(dict(result, tool_failure="QualityProfileError", classification="tool-failure"), repo)
    incomplete = copy.deepcopy(result)
    incomplete["checks"]["mypy"]["completed"] = False
    _unchanged(incomplete, repo)
    missing = copy.deepcopy(result)
    del missing["checks"]["file_length"]
    _unchanged(missing, repo)


def test_a_clean_result_is_returned_unchanged(repo: Path) -> None:
    _unchanged(_result([]), repo)


# Production record --------------------------------------------------------

def test_the_inventory_check_applies_the_committed_allowance() -> None:
    assert inventory.excuse_pinned_findings is allowance.excuse_pinned_findings
    source = (_REPO_ROOT / "tools/ci/python_retention_inventory.py").read_text()
    assert "excuse_pinned_findings(compact_profile_result(" in source


def test_production_ratchet_allowance_matches_adr_and_bytes() -> None:
    hex64 = re.compile(r"[0-9a-f]{64}\Z")
    (record,) = allowance.RATCHET_ALLOWANCES
    assert record.path == "tools/retrieval_evaluation_w2_cohort.py"
    assert re.fullmatch(r"tools/retrieval_evaluation[A-Za-z0-9_]*\.py", record.path)
    assert hex64.match(record.sha256)
    assert hashlib.sha256((_REPO_ROOT / record.path).read_bytes()).hexdigest() == record.sha256
    assert record.findings == (("ruff", "F401"), ("ruff", "F401"))
    adr = (_REPO_ROOT / record.adr).read_text(encoding="utf-8")
    assert record.path in adr and record.sha256 in adr and "F401" in adr
