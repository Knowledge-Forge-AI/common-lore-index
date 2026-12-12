"""Prove an identity-rewritten predecessor's published commit over a temporary Git repository.

A binding naming ``published_commit`` lets the successor's ancestry check use that commit only after
``predecessor_ancestor`` proves the recorded commit stays off HEAD's history and the published commit carries the same
tree, without replace refs or grafts. Split from w5_native_qualification_host_predecessor.unit.test.py.
"""

from collections.abc import Callable
import dataclasses
from pathlib import Path
import subprocess
from typing import Any

import pytest

from w5_native_qualification_attempt import STAGES, Predecessor, predecessor_ancestor

OLD = ("1" * 40, "2" * 40)
NEW = ("3" * 40, "4" * 40)
FOUR = ["publication", "activation", "rank", "model"]
EXPECTED = Predecessor(kind="refused", phase="RC010-W5-GENERATED-QUALIFICATION-NATIVE6", terminal=Path("/unused"),
                       terminal_receipt=None, projection=Path("/unused"), source=OLD, stages_approved=FOUR,
                       refusal="matched_input:w5_grade_predecessor_plan")
PASSED_EXPECTED = Predecessor(kind="passed", phase="RC010-W5-GENERATED-QUALIFICATION-NATIVE7", terminal=Path("/unused"),
                              terminal_receipt=Path("/unused"), projection=Path("/unused"), source=OLD,
                              stages_approved=list(STAGES), refusal=None, intent=Path("/unused"))


# Rewritten predecessor: R0 <- X (recorded, tree T, on no branch); R0 <- P (published, tree T) <- H (HEAD, tree T2).
def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "commit.gpgsign=false", *args], cwd=repo, check=True, capture_output=True,
                          text=True).stdout.strip()


def _commit(repo: Path, tree: str, message: str, *parents: str) -> str:
    return _git(repo, "commit-tree", tree, *[arg for parent in parents for arg in ("-p", parent)], "-m", message)


def _tree(repo: Path, content: str) -> str:
    (repo / "a.txt").write_text(content)
    _git(repo, "add", "a.txt")
    return _git(repo, "write-tree")


@pytest.fixture
def rewritten(tmp_path: Path) -> dict:
    repo = tmp_path.resolve() / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    rows: dict[str, Any] = {"repo": repo, "T0": _tree(repo, "0"), "T": _tree(repo, "1"), "T2": _tree(repo, "2")}
    rows["R0"] = _commit(repo, rows["T0"], "root")
    rows["X"] = _commit(repo, rows["T"], "recorded before the rewrite", rows["R0"])
    rows["P"] = _commit(repo, rows["T"], "published after the rewrite", rows["R0"])
    rows["S"] = _commit(repo, rows["T"], "side commit carrying the tree", rows["R0"])
    rows["H"] = _commit(repo, rows["T2"], "successor head", rows["P"])
    rows["M"] = _commit(repo, rows["T2"], "head that also reaches the recorded commit", rows["H"], rows["X"])
    _git(repo, "update-ref", "HEAD", rows["H"])
    return rows


def _rewritten(rows: dict, published: str | None, source: tuple[str, str] | None = None) -> Predecessor:
    return dataclasses.replace(PASSED_EXPECTED, source=source or (rows["X"], rows["T"]), published_commit=published)


def test_a_rewritten_predecessor_uses_its_published_commit_for_ancestry(rewritten) -> None:
    rows = rewritten
    assert len({rows["X"], rows["P"], rows["S"]}) == 3
    chosen = predecessor_ancestor(rows["repo"], _rewritten(rows, rows["P"]), rows["H"])
    assert chosen == rows["P"]
    _git(rows["repo"], "merge-base", "--is-ancestor", chosen, rows["H"])
    with pytest.raises(subprocess.CalledProcessError):
        _git(rows["repo"], "merge-base", "--is-ancestor", rows["X"], rows["H"])


REWRITE_REFUSALS: dict[str, tuple[Callable[[dict], tuple[Predecessor, str]], str]] = {
    "published equals recorded": (lambda rows: (_rewritten(rows, rows["X"]), rows["H"]),
                                  "predecessor_published_distinct"),
    "recorded object missing": (lambda rows: (_rewritten(rows, rows["P"], ("e" * 40, rows["T"])), rows["H"]),
                                "predecessor_recorded_object"),
    "recorded names a tree": (lambda rows: (_rewritten(rows, rows["P"], (rows["T"], rows["T"])), rows["H"]),
                              "predecessor_recorded_object"),
    "recorded commit on another tree": (lambda rows: (_rewritten(rows, rows["P"], (rows["X"], rows["T2"])),
                                                      rows["H"]), "predecessor_recorded_tree"),
    "published on another tree": (lambda rows: (_rewritten(rows, rows["R0"]), rows["H"]),
                                  "predecessor_published_tree"),
    "published object missing": (lambda rows: (_rewritten(rows, "e" * 40), rows["H"]), "predecessor_published_tree"),
    "published not an ancestor": (lambda rows: (_rewritten(rows, rows["S"]), rows["H"]),
                                  "predecessor_published_ancestor"),
    "recorded commit is itself an ancestor": (lambda rows: (_rewritten(rows, rows["P"]), rows["M"]),
                                              "predecessor_recorded_ancestor"),
}


@pytest.mark.parametrize("label", list(REWRITE_REFUSALS))
def test_a_rewritten_predecessor_refuses_each_unproven_equivalence(rewritten, label: str) -> None:
    build, code = REWRITE_REFUSALS[label]
    expected, head = build(rewritten)
    with pytest.raises(ValueError, match="matched_input:w5_qualification_host_" + code + "$"):
        predecessor_ancestor(rewritten["repo"], expected, head)


def test_the_equivalence_ignores_replace_refs(rewritten) -> None:
    rows, repo = rewritten, rewritten["repo"]
    # Honoured, this replace ref would make the off-history side commit S an ancestor of H.
    _git(repo, "replace", rows["H"], _commit(repo, rows["T2"], "replacement head", rows["S"]))
    assert _git(repo, "merge-base", "--is-ancestor", rows["S"], rows["H"]) == ""
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_published_ancestor$"):
        predecessor_ancestor(repo, _rewritten(rows, rows["S"]), rows["H"])
    # Honoured, this one would give an unrelated commit on another tree the recorded tree.
    fake = _commit(repo, rows["T2"], "unrelated", rows["R0"])
    _git(repo, "replace", fake, rows["P"])
    assert _git(repo, "rev-parse", fake + "^{tree}") == rows["T"]
    with pytest.raises(ValueError, match="w5_qualification_host_predecessor_published_tree$"):
        predecessor_ancestor(repo, _rewritten(rows, fake), rows["H"])


def test_a_git_failure_is_not_read_as_a_missing_recorded_object(tmp_path: Path, rewritten) -> None:
    broken = tmp_path.resolve() / "broken"
    broken.mkdir()
    (broken / ".git").write_text("gitdir: " + str(tmp_path.resolve() / "absent") + "\n")
    with pytest.raises(RuntimeError, match="^bounded Git observation failed$"):
        predecessor_ancestor(broken, _rewritten(rewritten, rewritten["P"]), rewritten["H"])


def test_an_absent_published_commit_keeps_the_recorded_commit_without_git(tmp_path: Path) -> None:
    assert PASSED_EXPECTED.published_commit is None and EXPECTED.published_commit is None
    assert predecessor_ancestor(tmp_path / "not-a-repository", PASSED_EXPECTED, NEW[0]) == OLD[0]
    assert predecessor_ancestor(tmp_path / "not-a-repository", EXPECTED, NEW[0]) == OLD[0]
