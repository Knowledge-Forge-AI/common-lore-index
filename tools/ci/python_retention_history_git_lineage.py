"""Enumerate immutable inventory history on Git ancestry paths."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from ci.python_retention_history_git import (
    GitRunner,
    HistoryValidationError,
    SHA_PATTERN,
    _required_sha,
    _run_git,
    _text_output,
)


def merge_base(
    repo_root: Path, commits: Sequence[str], runner: GitRunner
) -> str:
    if len(commits) < 2:
        raise HistoryValidationError(
            "unsupported history: merge lineage has fewer than two parents"
        )
    arguments = ["merge-base"]
    if len(commits) > 2:
        arguments.append("--octopus")
    arguments.extend(commits)
    return _required_sha(
        _run_git(repo_root, arguments, runner), "merge lineage base"
    )


def inventory_history(
    repo_root: Path,
    tip: str,
    inventory_path: str,
    runner: GitRunner,
    *,
    lower: str | None = None,
    first_parent: bool = False,
) -> tuple[str, ...]:
    """Return every inventory-changing revision on one immutable lineage."""
    arguments = ["log", "--format=%H", "--full-history", "--reverse"]
    if first_parent:
        arguments.append("--first-parent")
    if lower is not None:
        arguments.extend(["--ancestry-path", f"{lower}..{tip}"])
    else:
        arguments.append(tip)
    arguments.extend(["--", inventory_path])
    completed = _run_git(repo_root, arguments, runner)
    if completed.returncode != 0:
        raise HistoryValidationError(
            "unsupported history: inventory lineage cannot be enumerated"
        )
    values = tuple(_text_output(completed).split())
    if any(not SHA_PATTERN.fullmatch(value) for value in values):
        raise HistoryValidationError(
            "unsupported history: inventory lineage contains a non-immutable revision"
        )
    return values


def _inventory_object(
    repo_root: Path, commit: str, inventory_path: str, runner: GitRunner
) -> str | None:
    completed = _run_git(repo_root, ["ls-tree", commit, "--", inventory_path], runner)
    if completed.returncode != 0:
        raise HistoryValidationError(
            "unsupported history: inventory edge state cannot be read"
        )
    fields = _text_output(completed).split()
    if not fields:
        return None
    if len(fields) < 3 or not SHA_PATTERN.fullmatch(fields[2]):
        raise HistoryValidationError(
            "unsupported history: inventory edge state is not immutable"
        )
    return fields[2]


def ancestry_edges(
    repo_root: Path,
    base: str,
    tip: str,
    lineage: Sequence[str],
    inventory_path: str,
    runner: GitRunner,
) -> tuple[tuple[str, str], ...]:
    """Pair each audited inventory change with its real parents' inventories.

    ``lineage`` is ``base`` followed by the inventory-changing commits on the
    ancestry path ``base..tip``. ``git log`` lists them in date order, which is
    a flattening of the commit graph, so neighbouring entries need not be
    parent and child. Here every audited commit is paired with the audited
    commit whose inventory each of its Git parents carries; a parent off the
    ancestry path (neither ``base`` nor a descendant of it) is not audited.
    A parent that did not change the inventory carries the inventory of its
    nearest audited ancestor; that equality is checked, not assumed. On a
    linear history the edges equal the neighbouring pairs of ``lineage``.
    """
    audited = set(lineage)
    if not lineage or lineage[0] != base:
        raise HistoryValidationError("unsupported history: lineage does not start at its base")
    if len(lineage) == 1:
        return ()
    completed = _run_git(
        repo_root,
        ["rev-list", "--parents", "--topo-order", "--reverse", "--ancestry-path", f"{base}..{tip}"],
        runner,
    )
    if completed.returncode != 0:
        raise HistoryValidationError("unsupported history: inventory ancestry cannot be enumerated")
    carried: dict[str, tuple[str, ...]] = {base: (base,)}
    objects: dict[str, str | None] = {}

    def state(commit: str) -> str | None:
        if commit not in objects:
            objects[commit] = _inventory_object(repo_root, commit, inventory_path, runner)
        return objects[commit]

    edges: dict[tuple[str, str], None] = {}
    for line in _text_output(completed).splitlines():
        commit, *parents = line.split()
        if any(not SHA_PATTERN.fullmatch(value) for value in (commit, *parents)):
            raise HistoryValidationError(
                "unsupported history: inventory ancestry contains a non-immutable revision"
            )
        counted = [parent for parent in parents if parent in carried]
        if not counted:
            raise HistoryValidationError("unsupported history: inventory ancestry is disconnected")
        if commit not in audited:
            carried[commit] = tuple(dict.fromkeys(
                older for parent in counted for older in carried[parent]
            ))
            continue
        for parent in counted:
            for older in carried[parent]:
                if older != parent and state(older) != state(parent):
                    raise HistoryValidationError(
                        "unsupported history: an unaudited inventory change precedes an audited edge"
                    )
                edges[(older, commit)] = None
        carried[commit] = (commit,)
    if not audited <= carried.keys():
        raise HistoryValidationError("unsupported history: audited inventory change is off its ancestry path")
    return tuple(edges)


__all__ = ["ancestry_edges", "inventory_history", "merge_base"]
