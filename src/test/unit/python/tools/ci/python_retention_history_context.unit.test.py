"""Explicit synthetic candidate authority, first-parent predecessor controls and real-edge lineage pairing.

Lineage pairing (ADR 0245): each audited inventory change is checked against the inventory at its real Git
parents. The generated repositories below give fixed dates so ``git log``'s date-ordered flattening is
deterministic, and a side branch merged back reproduces the hosted CI177 refusal of the old neighbour pairing.
"""
from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path
import subprocess
from typing import Any, cast
import pytest
from ci import python_retention_history as history
from ci import python_retention_inventory as inventory
from ci.python_retention_cohorts import validate_cohort_transition
from ci.python_retention_history_git import HistoryContext, HistoryValidationError, resolve_history_basis
from ci.python_retention_history_git_lineage import ancestry_edges
from common_lore_index_test_support.retention_pipeline_fixture import retention_candidate, candidate_context


def git(repo: Path, *arguments: str, when: int = 0) -> str:
    env = os.environ | {"GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
                        "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid"}
    if when:
        env |= {"GIT_AUTHOR_DATE": f"{1_700_000_000 + when} +0000", "GIT_COMMITTER_DATE": f"{1_700_000_000 + when} +0000"}
    return subprocess.run(["git", "-C", str(repo), *arguments], check=True, capture_output=True, env=env,
                          text=True).stdout.strip()


def _entry(name: str) -> dict[str, Any]:
    return {"path": name, "confidence": 0.9, "maintained_executable": True}


def test_explicit_candidate_mismatch_is_rejected(tmp_path: Path) -> None:
    paths = retention_candidate(tmp_path, ("tools/clean.py",), ("admitted",))
    with pytest.raises(inventory.InventoryValidationError, match="GitHub candidate identity differs from HEAD"):
        inventory.validate_inventory(tmp_path, *paths, context=HistoryContext(github_candidate_sha="0" * 40))
    context = candidate_context(tmp_path)
    result = inventory.validate_inventory(tmp_path, *paths, context=context)
    assert result["history"]["candidate"]["commit"] == context.github_candidate_sha


def test_first_parent_audits_both_parent_and_dirty_worktree_predecessor(tmp_path: Path) -> None:
    repo = tmp_path
    git(repo, "init", "-q")
    inventory = repo / "inventory.json"
    inventory.write_text(json.dumps({"files": [_entry("tools/old.py")]}))
    git(repo, "add", "inventory.json")
    git(repo, "commit", "-qm", "commit 1: initial")
    inventory.write_text(json.dumps({"files": [_entry("tools/old.py"), _entry("tools/intermediate.py")]}))
    git(repo, "add", "inventory.json")
    git(repo, "commit", "-qm", "commit 2: intermediate")

    inventory.write_text(json.dumps({"files": [_entry("tools/old.py")]}))
    data = json.loads(inventory.read_text())
    current = {"tools/old.py"}
    with pytest.raises(
        history.HistoryValidationError,
        match="removed path requires explicit scope history: tools/intermediate.py",
    ):
        history.validate_path_history(repo, inventory, current, data, context=candidate_context(repo))

    data["path_transitions"] = [{
        "from": "tools/intermediate.py", "to": None,
        "rationale": "Retired intermediate tool in worktree",
    }]
    inventory.write_text(json.dumps(data))
    result = history.validate_path_history(repo, inventory, current, data, context=candidate_context(repo))
    assert result == data["path_transitions"]
    basis = cast(dict[str, Any], result.evidence["comparison_basis"])
    assert basis["method"] == "first-parent"
    assert basis["worktree_predecessor"] is not None



def _doc(*cohorts: str, rationale: str = "Generated owner") -> dict[str, Any]:
    """One single-member cohort per name; the member path is derived from the name."""
    return {"schema": "repomap-python-retention-inventory-v1", "cohort_schema": "repomap-python-retention-cohorts-v1",
            "files": [{"path": f"tools/{name}.py", "root": "tools", "governing_profile": "clean_tooling",
                       "confidence": 0.9, "maintained_executable": True, "rationale": "r"} for name in cohorts],
            "cohorts": [{"id": name, "root": "tools", "governing_profile": "clean_tooling",
                         "members": [f"tools/{name}.py"], "admission": "admitted",
                         "rationale": rationale if name == "a" else "Generated owner"} for name in cohorts]}


def _commit(repo: Path, data: dict[str, Any] | None, message: str, when: int) -> str:
    if data is None:
        (repo / "unrelated.txt").write_text(message)
        git(repo, "add", "unrelated.txt")
    else:
        (repo / "inventory.json").write_text(json.dumps(data))
        git(repo, "add", "inventory.json")
    git(repo, "commit", "-qm", message, when=when)
    return git(repo, "rev-parse", "HEAD")


def _merge(repo: Path, other: str, data: dict[str, Any], when: int) -> str:
    """A --no-ff merge (as GitHub builds a pull-request merge) whose inventory is written explicitly."""
    git(repo, "merge", "-q", "--no-ff", "--no-commit", "-s", "ours", other, when=when)
    return _commit(repo, data, f"merge {other[:8]}", when)


def _side_branch_world(tmp_path: Path, *, side: tuple[str, ...] = ("a", "s"),
                       merged: tuple[str, ...] = ("a", "r", "s")) -> dict[str, str]:
    """main: base{a} -> r1{a,r} (t=100); side from base: {side} (t=200); feature merge {merged} (t=300)."""
    repo = tmp_path
    git(repo, "init", "-q", "-b", "main")
    ids = {"base": _commit(repo, _doc("a"), "base", 10)}
    git(repo, "checkout", "-q", "-b", "target")
    ids["target"] = _commit(repo, _doc("a", "t"), "target advances", 50)
    git(repo, "checkout", "-q", "-b", "feature", ids["base"])
    ids["r1"] = _commit(repo, _doc("a", "r"), "main line adds cohort r", 100)
    git(repo, "checkout", "-q", "-b", "side", ids["base"])
    ids["side"] = _commit(repo, _doc(*side), "side branch lacks cohort r", 200)
    git(repo, "checkout", "-q", "feature")
    ids["merge"] = _merge(repo, ids["side"], _doc(*merged), 300)
    return ids


def _validate(repo: Path, data: dict[str, Any], context: HistoryContext) -> Any:
    (repo / "inventory.json").write_text(json.dumps(data))
    current = {entry["path"] for entry in data["files"]}
    return history.validate_path_history(repo, repo / "inventory.json", current, data, context=context)


def _pull_request_merge(repo: Path, ids: dict[str, str], data: dict[str, Any]) -> HistoryContext:
    git(repo, "checkout", "-q", "-b", "pr", ids["target"])
    _merge(repo, ids["merge"], data, 400)
    return HistoryContext(pull_request_merge=True)


def _neighbours(basis: Any) -> list[tuple[str, str]]:
    return [pair for lineage in basis.audited_lineages for pair in zip(lineage, lineage[1:])]


def test_a_side_branch_merged_back_is_checked_on_real_edges_not_date_neighbours(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ids = _side_branch_world(tmp_path)
    full = _doc("a", "r", "s", "t")
    context = _pull_request_merge(tmp_path, ids, full)
    basis = resolve_history_basis(tmp_path, tmp_path / "inventory.json", context=context)
    # The old neighbour pairing compares the r1 commit with the side commit, a pair that is no edge.
    assert (ids["r1"], ids["side"]) in _neighbours(basis)
    with pytest.raises(HistoryValidationError, match="cohort cannot disappear: r"):
        validate_cohort_transition(_doc("a", "r"), _doc("a", "s"))
    # End to end: without recorded edges the validator falls back to the old neighbour pairing and refuses
    # this merge exactly as hosted CI177 did.
    monkeypatch.setattr(history, "resolve_history_basis", lambda *args, **kwargs: dataclasses.replace(
        resolve_history_basis(*args, **kwargs), audited_edges=()))
    with pytest.raises(HistoryValidationError, match="cohort cannot disappear: r$"):
        _validate(tmp_path, full, context)
    monkeypatch.undo()
    assert set(basis.audited_edges) == {(ids["base"], ids["target"]), (ids["base"], ids["r1"]),
                                        (ids["base"], ids["side"]), (ids["r1"], ids["merge"]),
                                        (ids["side"], ids["merge"])}
    edges = cast(dict[str, Any], _validate(tmp_path, full, context).evidence["comparison_basis"])["audited_edges"]
    assert {tuple(edge) for edge in edges} == set(basis.audited_edges)
    # A non-merge candidate on the feature line takes the target-merge-base path, which has the same hazard.
    git(tmp_path, "checkout", "-q", "feature")
    _commit(tmp_path, None, "candidate", 500)
    target = HistoryContext(target_commit=ids["target"])
    assert resolve_history_basis(tmp_path, tmp_path / "inventory.json", context=target).selection_method == (
        "target-merge-base")
    _validate(tmp_path, _doc("a", "r", "s"), target)
    _validate(tmp_path, _doc("a", "r", "s"), HistoryContext())


@pytest.mark.parametrize(("side", "merged", "lost"), (
    (("s",), ("a", "r", "s"), "a"),  # the side edge base -> side drops cohort a
    (("a", "s"), ("a", "s"), "r"),  # the merge edge r1 -> merge drops cohort r
))
def test_a_real_disappearance_on_any_edge_still_fails(tmp_path: Path, side: tuple[str, ...],
                                                       merged: tuple[str, ...], lost: str) -> None:
    ids = _side_branch_world(tmp_path, side=side, merged=merged)
    full = _doc("a", "r", "s", "t")
    with pytest.raises(HistoryValidationError, match=f"cohort cannot disappear: {lost}$"):
        _validate(tmp_path, full, _pull_request_merge(tmp_path, ids, full))
    git(tmp_path, "checkout", "-q", "feature")
    _commit(tmp_path, _doc("a", "r", "s", "z"), "candidate restores any lost cohort", 500)
    with pytest.raises(HistoryValidationError, match=f"cohort cannot disappear: {lost}$"):
        _validate(tmp_path, _doc("a", "r", "s", "z"), HistoryContext(target_commit=ids["target"]))


def test_a_linear_history_pairs_exactly_the_old_neighbours(tmp_path: Path) -> None:
    repo = tmp_path
    git(repo, "init", "-q", "-b", "main")
    base = _commit(repo, _doc("a"), "base", 10)
    git(repo, "checkout", "-q", "-b", "target")
    target = _commit(repo, _doc("a", "t"), "target", 20)
    git(repo, "checkout", "-q", "-b", "feature", base)
    for when, names in enumerate((None, ("a", "b"), None, None, ("a", "b", "c"), ("a", "b", "c", "d"), None)):
        _commit(repo, _doc(*names) if names else None, f"step {when}", 100 + when)
    methods = []
    for context in (HistoryContext(), HistoryContext(target_commit=target), None):
        if context is None:
            context = _pull_request_merge(repo, {"target": target, "merge": git(repo, "rev-parse", "feature")},
                                          _doc("a", "b", "c", "d", "t"))
        basis = resolve_history_basis(repo, repo / "inventory.json", context=context)
        methods.append(basis.selection_method)
        assert len(basis.audited_edges) >= 3 and list(basis.audited_edges) == list(dict.fromkeys(_neighbours(basis)))
        _validate(repo, json.loads((repo / "inventory.json").read_text()), context)
    assert methods == ["first-parent", "target-merge-base", "pull-request-merge-parents"]


def test_an_unaudited_inventory_change_or_an_off_path_commit_fails_closed(tmp_path: Path) -> None:
    repo = tmp_path
    git(repo, "init", "-q", "-b", "main")
    base = _commit(repo, _doc("a"), "base", 10)
    hidden = _commit(repo, _doc("a", "b"), "an inventory change Git log failed to list", 20)
    later = _commit(repo, _doc("a", "b", "c"), "later", 30)
    assert ancestry_edges(repo, base, later, (base, hidden, later), "inventory.json", subprocess.run) == (
        (base, hidden), (hidden, later))
    with pytest.raises(HistoryValidationError, match="unaudited inventory change"):
        ancestry_edges(repo, base, later, (base, later), "inventory.json", subprocess.run)
    git(repo, "checkout", "-q", "-b", "other", base)
    stray = _commit(repo, _doc("a", "x"), "off the ancestry path", 40)
    with pytest.raises(HistoryValidationError, match="off its ancestry path"):
        ancestry_edges(repo, base, later, (base, hidden, later, stray), "inventory.json", subprocess.run)


def test_commit_keyed_allowances_stay_exact_on_merge_edges(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A recorded rationale change is permitted on its own commit's edge only; a merge edge that brings in a
    branch forked before it still shows the change under another newer commit and is refused (ADR 0245)."""
    repo = tmp_path
    git(repo, "init", "-q", "-b", "main")
    base = _commit(repo, _doc("a"), "base", 10)
    allowed = _commit(repo, _doc("a", rationale="Recorded new rationale"), "recorded rationale change", 20)
    _commit(repo, None, "candidate", 25)
    monkeypatch.setattr(history, "lineage_permit", lambda newer: lambda changes: newer == allowed)
    monkeypatch.setattr(history, "candidate_permit", lambda *arguments: lambda changes: True)
    _validate(repo, _doc("a", rationale="Recorded new rationale"), HistoryContext(target_commit=base))
    git(repo, "checkout", "-q", "-b", "side", base)
    _commit(repo, _doc("a", "s"), "side forked before the recorded change", 30)
    git(repo, "checkout", "-q", "main")
    merge = _merge(repo, "side", _doc("a", "s", rationale="Recorded new rationale"), 40)
    _commit(repo, None, "candidate after the merge", 50)
    basis = resolve_history_basis(repo, repo / "inventory.json", context=HistoryContext(target_commit=base))
    assert (allowed, merge) in basis.audited_edges and (git(repo, "rev-parse", "side"), merge) in basis.audited_edges
    with pytest.raises(HistoryValidationError, match="cohort rationale cannot change: a"):
        _validate(repo, _doc("a", "s", rationale="Recorded new rationale"), HistoryContext(target_commit=base))
