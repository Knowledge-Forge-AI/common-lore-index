"""Shared state of one W5 carry-forward run: the two verified extractions, the diff, and cached frozen results.

Each item records its failures as ``{code, source, ...}``; ``source`` is ``spec`` when W5 recovery spec section 8.1
states the rule and ``reading`` when it is a stricter R8 reading (plan-review finding F3), so a stop caused only by
a reading is reported as such for a prompter ruling.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import shutil
from typing import Any

from w5_recovery_carry_forward_git import Git, run_frozen
from w5_recovery_carry_forward_profile import MAP, Profile, T, T_ROOTS


@dataclass
class Item:
    name: str
    failures: list[dict[str, Any]] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def fail(self, code: str, source: str = "spec", **detail: Any) -> None:
        self.failures.append({"code": code, "source": source, **detail})

    def report(self) -> dict[str, Any]:
        return {"passed": not self.failures, "failures": self.failures, "details": self.details}


class Context:
    """Two extracted trees (``base`` and ``head``) and lazily computed, cached frozen results."""

    def __init__(self, git: Git, profile: Profile, head: str, scratch: Path):
        self.git, self.profile, self.scratch = git, profile, scratch
        self.base = git.commit(profile.base)
        self.head = git.commit(head)
        self.inv4 = git.commit(profile.inv4)
        self.trees = {"base": scratch / "base", "head": scratch / "head"}
        self.listings = {name: git.extract(commit, self.trees[name])
                         for name, commit in (("base", self.base), ("head", self.head))}
        self.changed = git.name_status(self.base, self.head)
        self._cache: dict[str, Any] = {}

    def read(self, side: str, path: str) -> bytes | None:
        target = self.trees[side] / path
        return target.read_bytes() if path in self.listings[side] and not target.is_symlink() else None

    def json(self, side: str, path: str) -> Any:
        raw = self.read(side, path)
        return None if raw is None else json.loads(raw)

    def roles(self, side: str) -> dict[str, Any]:
        document = self.json(side, MAP)
        return document["roles"] if isinstance(document, dict) else {}

    def frozen(self, code: str, target: str, kind: str, argument: Any = None) -> Any:
        """``code``'s copy of a frozen function on ``target`` (``base``, ``head`` or a rank view name)."""
        key = json.dumps([code, target, kind, argument], sort_keys=True)
        if key not in self._cache:
            target_tree = self.trees[target] if target in self.trees else self.view(target)
            self._cache[key] = run_frozen(self.trees[code], target_tree, kind, argument)
        return self._cache[key]

    def view(self, name: str) -> Path:
        """``rank-base`` or ``rank-head``: item 5(b)'s rank-effective view of that tree (built once)."""
        side = name.removeprefix("rank-")
        destination = self.scratch / name
        if not destination.exists():
            for root in T_ROOTS:
                shutil.copytree(self.trees[side] / root, destination / root, symlinks=True)
            for key, entry in self.roles(side).get("rank", {}).items():
                if key.startswith("tools/"):
                    origin = self.read(side, entry.get("tracked_origin", ""))
                    if origin is not None:
                        (destination / key).parent.mkdir(parents=True, exist_ok=True)
                        (destination / key).write_bytes(origin)
        return destination

    def t_closure(self, side: str, rank_view: bool) -> Any:
        """Item 5's host view (or rank-effective view) of T, with the ``43d6659c`` copy of ``static_closure``."""
        target = f"rank-{side}" if rank_view else side
        return self.frozen("base", target, "closure", {"roots": list(T_ROOTS), "entries": list(T)})


def error_of(result: Any) -> str | None:
    """The frozen child's error line, if it failed."""
    if isinstance(result, dict) and set(result) == {"error"} and isinstance(result["error"], str):
        return result["error"]
    return None
