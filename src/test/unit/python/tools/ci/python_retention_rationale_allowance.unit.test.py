"""ADR 0245 rationale allowance: only the recorded transition may pass."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any

import pytest

from ci import python_retention_history as history
from ci import python_retention_rationale_allowance as allowance
from ci.python_retention_cohorts import validate_cohort_transition
from ci.python_retention_history_git import HistoryContext, HistoryValidationError

_REPO_ROOT = Path(__file__).resolve().parents[6]
_IDS = ("t.alpha", "t.beta", "t.gamma")
_OLD = "Original cohort rationale."
_NEW = "Revised cohort rationale."
_REAL_IDS = {
    "zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_owners",
    "zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_support",
    "zzzzzzzzzzzz.cloe_rc010_w2_supp1.tools",
}
_REFUSED = "cohort rationale cannot change"


def git(repo: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    environment = os.environ | {
        "GIT_AUTHOR_NAME": "RepoMap test",
        "GIT_AUTHOR_EMAIL": "repomap-test@example.invalid",
        "GIT_COMMITTER_NAME": "RepoMap test",
        "GIT_COMMITTER_EMAIL": "repomap-test@example.invalid",
    }
    return subprocess.run(
        ["git", "-C", str(repo), *arguments],
        check=True, capture_output=True, text=True, env=environment,
    )


def _doc(rationales: dict[str, str] | None = None, *, confidence: float = 0.9) -> dict[str, Any]:
    texts = {cid: _OLD for cid in _IDS} | (rationales or {})
    files = [
        {"path": f"tools/{cid[2:]}.py", "root": "tools", "governing_profile": "clean_tooling",
         "confidence": confidence, "maintained_executable": True, "rationale": "r"}
        for cid in texts
    ]
    cohorts = [
        {"id": cid, "root": "tools", "governing_profile": "clean_tooling",
         "members": [f"tools/{cid[2:]}.py"], "rationale": text, "admission": "admitted"}
        for cid, text in sorted(texts.items())
    ]
    return {"cohort_schema": "repomap-python-retention-cohorts-v1", "files": files, "cohorts": cohorts}


def _new(*ids: str, text: str = _NEW) -> dict[str, str]:
    return {cid: text for cid in ids}


def _allow(commit: str, ids: tuple[str, ...] = _IDS) -> None:
    digests = (allowance.rationale_digest(_OLD), allowance.rationale_digest(_NEW))
    record = allowance.RationaleAllowance(
        commit=commit, parent="0" * 40, adr="docs/adr/test.md",
        changes={cid: digests for cid in ids},
    )
    allowance.ALLOWANCES = (record,)


@pytest.fixture(autouse=True)
def _restore_allowances(monkeypatch: pytest.MonkeyPatch) -> None:
    # Records the production tuple so any test replacement is undone afterwards.
    monkeypatch.setattr(allowance, "ALLOWANCES", allowance.ALLOWANCES)


# Cohort-level decisions --------------------------------------------------

_COMMIT = "a" * 40


def _transition(older: dict[str, Any], newer: dict[str, Any], newer_commit: str = _COMMIT) -> None:
    validate_cohort_transition(older, newer, rationale_permit=allowance.lineage_permit(newer_commit))


def test_exact_recorded_transition_passes() -> None:
    _allow(_COMMIT)
    _transition(_doc(), _doc(_new(*_IDS)))


@pytest.mark.parametrize(
    "older, newer",
    [
        pytest.param(_doc(), _doc(_new(*_IDS[:2])), id="only-two-ids"),
        pytest.param(_doc(_new("t.delta", text=_OLD)), _doc(_new(*_IDS, "t.delta")), id="fourth-id"),
        pytest.param(_doc(_new("t.delta", text=_OLD)), _doc(_new(*_IDS[:2], "t.delta")), id="other-id"),
        pytest.param(_doc(), _doc(_new(*_IDS, text="Some other rationale.")), id="other-new-text"),
        pytest.param(_doc(_new(*_IDS, text="Other old.")), _doc(_new(*_IDS)), id="other-old-text"),
        pytest.param(_doc(_new(*_IDS)), _doc(), id="reverse-change"),
    ],
)
def test_any_other_change_still_fails(older: dict[str, Any], newer: dict[str, Any]) -> None:
    _allow(_COMMIT)
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _transition(older, newer)


def test_other_id_set_fails() -> None:
    _allow(_COMMIT, ids=("t.alpha", "t.beta", "t.delta"))
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _transition(_doc(), _doc(_new(*_IDS)))


def test_same_change_on_another_commit_fails() -> None:
    _allow(_COMMIT)
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _transition(_doc(), _doc(_new(*_IDS)), newer_commit="b" * 40)


def test_no_permit_fails_and_earlier_checks_keep_precedence() -> None:
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        validate_cohort_transition(_doc(), _doc(_new(*_IDS)))
    newer = _doc(_new(*_IDS))
    newer["cohorts"] = [c for c in newer["cohorts"] if c["id"] != "t.gamma"]
    newer["files"] = [f for f in newer["files"] if f["path"] != "tools/gamma.py"]
    with pytest.raises(HistoryValidationError, match="cohort cannot disappear: t.gamma"):
        validate_cohort_transition(_doc(), newer)


def test_unchanged_rationales_never_consult_permit() -> None:
    def refuse(_changes: object) -> bool:
        raise AssertionError("permit consulted without a rationale change")

    validate_cohort_transition(_doc(), _doc(confidence=0.95), rationale_permit=refuse)


# Repository history contexts ---------------------------------------------

def _repo(tmp_path: Path) -> tuple[Path, Path]:
    git(tmp_path, "init", "-q", "-b", "main")
    return tmp_path, tmp_path / "inventory.json"


def _commit(repo: Path, inv: Path, data: dict[str, Any], message: str) -> str:
    inv.write_text(json.dumps(data))
    git(repo, "add", "inventory.json")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def _check(repo: Path, inv: Path, context: HistoryContext | None = None) -> None:
    data = json.loads(inv.read_text())
    current = {entry["path"] for entry in data["files"]}
    history.validate_path_history(repo, inv, current, data, context=context or HistoryContext())


def _feature(tmp_path: Path) -> tuple[Path, Path, str, str]:
    """Base (old text) -> A (recorded change) -> B (unrelated inventory edit)."""
    repo, inv = _repo(tmp_path)
    base = _commit(repo, inv, _doc(), "base")
    git(repo, "checkout", "-qb", "feature")
    changed = _commit(repo, inv, _doc(_new(*_IDS)), "recorded change")
    _commit(repo, inv, _doc(_new(*_IDS), confidence=0.95), "unrelated edit")
    _allow(changed)
    return repo, inv, base, changed


def test_first_parent_lineage_and_candidate_pass(tmp_path: Path) -> None:
    repo, inv, _, _ = _feature(tmp_path)
    _check(repo, inv)
    inv.write_text(json.dumps(_doc(_new(*_IDS), confidence=0.97)))
    _check(repo, inv)


def test_candidate_at_recorded_commit_passes(tmp_path: Path) -> None:
    repo, inv, _, changed = _feature(tmp_path)
    git(repo, "checkout", "-q", changed)
    _check(repo, inv)


def test_target_merge_base_context_passes(tmp_path: Path) -> None:
    repo, inv, base, _ = _feature(tmp_path)
    _check(repo, inv, HistoryContext(target_commit=base, pull_request_merge=False))


def test_pull_request_merge_context_passes(tmp_path: Path) -> None:
    repo, inv, _, _ = _feature(tmp_path)
    git(repo, "checkout", "-q", "main")
    (repo / "README").write_text("main moved on\n")
    git(repo, "add", "README")
    git(repo, "commit", "-qm", "main side")
    git(repo, "merge", "-q", "--no-ff", "-m", "merge feature", "feature")
    _check(repo, inv, HistoryContext(pull_request_merge=True))


@pytest.mark.parametrize("text", ["A later rationale.", _OLD], ids=["later-text", "revert"])
def test_later_change_to_same_ids_fails(tmp_path: Path, text: str) -> None:
    repo, inv, _, _ = _feature(tmp_path)
    _commit(repo, inv, _doc(_new(*_IDS, text=text), confidence=0.95), "later change")
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


def test_dirty_worktree_rechange_fails(tmp_path: Path) -> None:
    repo, inv, _, _ = _feature(tmp_path)
    inv.write_text(json.dumps(_doc(_new(*_IDS, text="A later rationale."), confidence=0.95)))
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


def test_same_change_in_unrecorded_commit_fails(tmp_path: Path) -> None:
    repo, inv, _, _ = _feature(tmp_path)
    _allow("c" * 40)
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


def test_candidate_without_recorded_commit_fails(tmp_path: Path) -> None:
    # Lineage has no rationale step and the digests match, so only the
    # candidate-side ancestry gate can refuse the worktree change.
    repo, inv, base, _ = _feature(tmp_path)
    git(repo, "checkout", "-q", base)
    inv.write_text(json.dumps(_doc(_new(*_IDS))))
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


def test_candidate_with_absent_recorded_commit_fails(tmp_path: Path) -> None:
    repo, inv = _repo(tmp_path)
    _commit(repo, inv, _doc(), "base")
    _allow("c" * 40)
    inv.write_text(json.dumps(_doc(_new(*_IDS))))
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


def test_recorded_commit_with_extra_rationale_change_fails(tmp_path: Path) -> None:
    repo, inv = _repo(tmp_path)
    _commit(repo, inv, _doc(_new("t.delta", text=_OLD)), "base")
    changed = _commit(repo, inv, _doc(_new(*_IDS) | {"t.delta": "Changed too."}), "change")
    _allow(changed)
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


# Production record --------------------------------------------------------

def test_production_allowance_matches_adr_and_inventory() -> None:
    hex40, hex64 = re.compile(r"[0-9a-f]{40}\Z"), re.compile(r"[0-9a-f]{64}\Z")
    (record,) = allowance.ALLOWANCES
    assert hex40.match(record.commit) and record.commit.startswith("22e85fae")
    assert hex40.match(record.parent)
    assert set(record.changes) == _REAL_IDS
    inventory = json.loads((_REPO_ROOT / "tools/ci/python_retention_inventory.json").read_text())
    current = {c["id"]: c["rationale"] for c in inventory["cohorts"]}
    adr = (_REPO_ROOT / record.adr).read_text(encoding="utf-8")
    assert record.commit in adr and record.parent in adr
    for cohort_id, (old, new) in record.changes.items():
        assert hex64.match(old) and hex64.match(new) and old != new
        assert allowance.rationale_digest(current[cohort_id]) == new
        assert old in adr and new in adr and cohort_id in adr


def test_production_allowance_old_digests_match_recorded_parent() -> None:
    (record,) = allowance.ALLOWANCES
    present = subprocess.run(
        ["git", "-C", str(_REPO_ROOT), "cat-file", "-e", f"{record.parent}^{{commit}}"],
        capture_output=True, check=False,
    )
    if present.returncode != 0:
        pytest.skip("recorded parent commit is not available in this clone")
    shown = git(_REPO_ROOT, "show", f"{record.parent}:tools/ci/python_retention_inventory.json")
    parent = {c["id"]: c["rationale"] for c in json.loads(shown.stdout)["cohorts"]}
    for cohort_id, (old, _new_digest) in record.changes.items():
        assert allowance.rationale_digest(parent[cohort_id]) == old


def test_production_allowance_has_no_environment_switch() -> None:
    source = (_REPO_ROOT / "tools/ci/python_retention_rationale_allowance.py").read_text()
    for token in ("import os", "os.environ", "getenv", "sys.argv"):
        assert token not in source
