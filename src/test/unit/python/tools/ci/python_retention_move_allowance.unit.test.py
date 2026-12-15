"""ADR 0245 member-move allowance: only the recorded cohort moves may pass."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Mapping

import pytest

from ci import python_retention_history as history
from ci import python_retention_rationale_allowance as allowance
from ci.python_retention_cohorts import validate_cohort_transition
from ci.python_retention_history_git import HistoryContext, HistoryValidationError

_REPO_ROOT = Path(__file__).resolve().parents[6]
_M1, _M2, _EXTRA = "tools/m1.py", "tools/m2.py", "tools/e_move.py"
_OLD = {
    "tools/a_keep.py": "t.a", _M1: "t.a", "tools/b_keep.py": "t.b",
    "tools/c_keep.py": "t.c", _M2: "t.c", "tools/d_keep.py": "t.d",
    "tools/e_keep.py": "t.e", _EXTRA: "t.e",
}
_NEW = _OLD | {_M1: "t.b", _M2: "t.d"}
_RECORDED = {_M1: ("t.a", "t.b"), _M2: ("t.c", "t.d")}
_REFUSED = "admitted successor must remain in original cohort"
_REAL = {
    "src/test/unit/python/tools/retrieval_evaluation_w2_replacement_receipt.unit.test.py": (
        "zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_owners", "zzzzzzzzzzzz.cloe_rc010_w2_supp2b.test_owners",
    ),
    "tools/retrieval_evaluation_w2_replacement_receipt.py": (
        "zzzzzzzzzzzz.cloe_rc010_w2_supp1.tools", "zzzzzzzzzzzz.cloe_rc010_w2_supp2b.tools",
    ),
}
_INVENTORY = "tools/ci/python_retention_inventory.json"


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


def _doc(
    assignment: Mapping[str, str], *, confidence: float = 0.9,
    admission: str = "admitted", rationales: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    files = [
        {"path": path, "root": "tools", "governing_profile": "clean_tooling",
         "confidence": confidence, "maintained_executable": True, "rationale": "r"}
        for path in sorted(assignment)
    ]
    cohorts = [
        {"id": cid, "root": "tools", "governing_profile": "clean_tooling",
         "members": sorted(p for p, c in assignment.items() if c == cid),
         "rationale": (rationales or {}).get(cid, f"Cohort {cid}."), "admission": admission}
        for cid in sorted(set(assignment.values()))
    ]
    return {"cohort_schema": "repomap-python-retention-cohorts-v1", "files": files, "cohorts": cohorts}


def _allow(commit: str, moves: Mapping[str, tuple[str, str]] = _RECORDED) -> None:
    record = allowance.MoveAllowance(commit=commit, parent="0" * 40, adr="docs/adr/test.md", moves=moves)
    allowance.MOVE_ALLOWANCES = (record,)


@pytest.fixture(autouse=True)
def _restore_allowances(monkeypatch: pytest.MonkeyPatch) -> None:
    # Records the production tuples so any test replacement is undone afterwards.
    monkeypatch.setattr(allowance, "MOVE_ALLOWANCES", allowance.MOVE_ALLOWANCES)
    monkeypatch.setattr(allowance, "ALLOWANCES", allowance.ALLOWANCES)


# Cohort-level decisions --------------------------------------------------

_COMMIT = "a" * 40


def _transition(older: dict[str, Any], newer: dict[str, Any], newer_commit: str = _COMMIT) -> None:
    validate_cohort_transition(older, newer, move_permit=allowance.lineage_move_permit(newer_commit))


def test_exact_recorded_moves_pass() -> None:
    _allow(_COMMIT)
    _transition(_doc(_OLD), _doc(_NEW))


@pytest.mark.parametrize(
    "older, newer",
    [
        pytest.param(_OLD, _OLD | {_M1: "t.b"}, id="subset"),
        pytest.param(_OLD, _NEW | {_EXTRA: "t.b"}, id="extra-move"),
        pytest.param(_OLD | {_M1: "t.e"}, _NEW, id="wrong-old-id"),
        pytest.param(_OLD, _NEW | {_M1: "t.d"}, id="wrong-new-id"),
        pytest.param(_NEW, _OLD, id="reverse-move"),
    ],
)
def test_any_other_move_set_fails(older: dict[str, str], newer: dict[str, str]) -> None:
    _allow(_COMMIT)
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _transition(_doc(older), _doc(newer))


def test_other_path_fails() -> None:
    _allow(_COMMIT, moves={_M1: ("t.a", "t.b"), "tools/other.py": ("t.c", "t.d")})
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _transition(_doc(_OLD), _doc(_NEW))


def test_same_moves_on_another_commit_fail() -> None:
    _allow(_COMMIT)
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _transition(_doc(_OLD), _doc(_NEW), newer_commit="b" * 40)


def test_no_permit_fails() -> None:
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        validate_cohort_transition(_doc(_OLD), _doc(_NEW))
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        validate_cohort_transition(_doc(_OLD), _doc(_NEW), move_permit=lambda _moves: False)


def test_pending_cohort_moves_are_not_covered() -> None:
    _allow(_COMMIT)
    with pytest.raises(HistoryValidationError, match="cohort member cannot silently change"):
        _transition(_doc(_OLD, admission="pending"), _doc(_NEW, admission="pending"))


def test_earlier_checks_keep_precedence() -> None:
    _allow(_COMMIT)
    newer = _doc(_NEW, rationales={"t.a": "Changed."})
    with pytest.raises(HistoryValidationError, match="cohort rationale cannot change: t.a"):
        _transition(_doc(_OLD), newer)
    newer = _doc({p: c for p, c in _NEW.items() if c != "t.e"})
    with pytest.raises(HistoryValidationError, match="cohort cannot disappear: t.e"):
        _transition(_doc(_OLD), newer)


def test_unchanged_membership_never_consults_permit() -> None:
    def refuse(_moves: object) -> bool:
        raise AssertionError("permit consulted without a member move")

    validate_cohort_transition(_doc(_OLD), _doc(_OLD, confidence=0.95), move_permit=refuse)


def test_recorded_moves_with_recorded_rationale_change_pass() -> None:
    _allow(_COMMIT)
    digests = (allowance.rationale_digest("Cohort t.a."), allowance.rationale_digest("Changed."))
    allowance.ALLOWANCES = (allowance.RationaleAllowance(
        commit=_COMMIT, parent="0" * 40, adr="docs/adr/test.md", changes={"t.a": digests}),)
    validate_cohort_transition(
        _doc(_OLD), _doc(_NEW, rationales={"t.a": "Changed."}),
        rationale_permit=allowance.lineage_permit(_COMMIT),
        move_permit=allowance.lineage_move_permit(_COMMIT),
    )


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
    """Base (old cohorts) -> A (recorded moves) -> B (unrelated inventory edit)."""
    repo, inv = _repo(tmp_path)
    base = _commit(repo, inv, _doc(_OLD), "base")
    git(repo, "checkout", "-qb", "feature")
    changed = _commit(repo, inv, _doc(_NEW), "recorded moves")
    _commit(repo, inv, _doc(_NEW, confidence=0.95), "unrelated edit")
    _allow(changed)
    return repo, inv, base, changed


def test_first_parent_lineage_and_candidate_pass(tmp_path: Path) -> None:
    repo, inv, _, _ = _feature(tmp_path)
    _check(repo, inv)
    inv.write_text(json.dumps(_doc(_NEW, confidence=0.97)))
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


@pytest.mark.parametrize("target", ["t.a", "t.e"], ids=["move-back", "move-onward"])
def test_later_move_of_same_member_fails(tmp_path: Path, target: str) -> None:
    repo, inv, _, _ = _feature(tmp_path)
    _commit(repo, inv, _doc(_NEW | {_M1: target}, confidence=0.95), "later move")
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


def test_dirty_worktree_moving_member_again_fails(tmp_path: Path) -> None:
    repo, inv, _, _ = _feature(tmp_path)
    inv.write_text(json.dumps(_doc(_NEW | {_M2: "t.e"}, confidence=0.95)))
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


def test_same_moves_in_unrecorded_commit_fail(tmp_path: Path) -> None:
    repo, inv, _, _ = _feature(tmp_path)
    _allow("c" * 40)
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


def test_candidate_without_recorded_commit_fails(tmp_path: Path) -> None:
    # Lineage has no move step and the move set matches, so only the
    # candidate-side ancestry gate can refuse the worktree move.
    repo, inv, base, _ = _feature(tmp_path)
    git(repo, "checkout", "-q", base)
    inv.write_text(json.dumps(_doc(_NEW)))
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


def test_candidate_with_absent_recorded_commit_fails(tmp_path: Path) -> None:
    repo, inv = _repo(tmp_path)
    _commit(repo, inv, _doc(_OLD), "base")
    _allow("c" * 40)
    inv.write_text(json.dumps(_doc(_NEW)))
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


def test_recorded_commit_with_extra_move_fails(tmp_path: Path) -> None:
    repo, inv = _repo(tmp_path)
    _commit(repo, inv, _doc(_OLD), "base")
    changed = _commit(repo, inv, _doc(_NEW | {_EXTRA: "t.b"}), "moves")
    _allow(changed)
    with pytest.raises(HistoryValidationError, match=_REFUSED):
        _check(repo, inv)


# Production record --------------------------------------------------------

def _membership(document: Mapping[str, Any]) -> dict[str, str]:
    return {m: c["id"] for c in document["cohorts"] for m in c["members"]}


def test_production_move_allowance_matches_adr_and_inventory() -> None:
    hex40 = re.compile(r"[0-9a-f]{40}\Z")
    (record,) = allowance.MOVE_ALLOWANCES
    (rationale_record,) = allowance.ALLOWANCES
    assert hex40.match(record.commit) and record.commit.startswith("22e85fae")
    assert hex40.match(record.parent)
    assert (record.commit, record.parent, record.adr) == (
        rationale_record.commit, rationale_record.parent, rationale_record.adr)
    assert dict(record.moves) == _REAL
    current = _membership(json.loads((_REPO_ROOT / _INVENTORY).read_text()))
    adr = (_REPO_ROOT / record.adr).read_text(encoding="utf-8")
    assert record.commit in adr and record.parent in adr
    for path, (old_id, new_id) in record.moves.items():
        assert current[path] == new_id
        assert path in adr and old_id in adr and new_id in adr


def test_production_moves_equal_recorded_commit_transition() -> None:
    (record,) = allowance.MOVE_ALLOWANCES
    present = subprocess.run(
        ["git", "-C", str(_REPO_ROOT), "cat-file", "-e", f"{record.commit}^{{commit}}"],
        capture_output=True, check=False,
    )
    if present.returncode != 0:
        pytest.skip("recorded commit is not available in this clone")
    parents = git(_REPO_ROOT, "rev-list", "--parents", "-n", "1", record.commit).stdout.split()
    assert parents[1:] == [record.parent]
    old = _membership(json.loads(git(_REPO_ROOT, "show", f"{record.parent}:{_INVENTORY}").stdout))
    new = _membership(json.loads(git(_REPO_ROOT, "show", f"{record.commit}:{_INVENTORY}").stdout))
    observed = {p: (old[p], new[p]) for p in old if p in new and old[p] != new[p]}
    assert observed == dict(record.moves)
