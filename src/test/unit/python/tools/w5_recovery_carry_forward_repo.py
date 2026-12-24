"""Generated Git repositories for the W5 carry-forward check's tests (W5 recovery spec 9, item 12).

``GeneratedRepo`` writes commits with ``git fast-import`` (a fixed test identity and date, no hooks, no signing), so
one repository holds the base, INV4 and any number of candidate heads on separate refs. ``check`` evaluates the
named items on one head with the production profile, except ``base``, ``inv4`` and ``w4_entry_count``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any

from src.test.unit.python.tools.w5_recovery_carry_forward_fixtures import base_files, head_files, inv4_files
from w5_recovery_carry_forward_bound import item_6
from w5_recovery_carry_forward_closures import item_3, item_4a, item_4b, item_5, item_7
from w5_recovery_carry_forward_context import Context, Item
from w5_recovery_carry_forward_git import Git
from w5_recovery_carry_forward_inventory import item_4c_inventory
from w5_recovery_carry_forward_paths import item_1, item_2, item_4c_paths
from w5_recovery_carry_forward_profile import PRODUCTION
from w5_recovery_carry_forward_reach import item_4d, item_4e

_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "Generated",
        "GIT_AUTHOR_EMAIL": "generated@example.invalid", "GIT_COMMITTER_NAME": "Generated",
        "GIT_COMMITTER_EMAIL": "generated@example.invalid"}


def _item_4c(context: Context) -> Item:
    item = Item("4c")
    item_4c_paths(context, item)
    item_4c_inventory(context, item)
    return item


RUNNERS: dict[str, Callable[[Context], Item]] = {
    "1": item_1, "2": item_2, "3": item_3, "4a": item_4a, "4b": item_4b, "4c": _item_4c, "4d": item_4d,
    "4e": item_4e, "5": item_5, "6": item_6, "7": item_7}


class GeneratedRepo:
    def __init__(self, root: Path, base_extra: dict[str, bytes] | None = None):
        self.root = root
        root.mkdir(parents=True)
        self.git("init", "-q", "-b", "generated")
        self.base_tree = base_files() | (base_extra or {})
        self.base = self.commit("refs/heads/base", None, self.base_tree, "generated base")
        self.inv4_tree = inv4_files(self.base_tree)
        self.inv4 = self.commit("refs/heads/inv4", self.base, self.inv4_tree, "generated INV4")
        self.head_tree = head_files(self.inv4_tree)
        self.profile = replace(PRODUCTION, base=self.base, inv4=self.inv4, w4_entry_count=None)
        self._heads = 0

    def git(self, *args: str, data: bytes | None = None) -> bytes:
        return subprocess.run(("git", "-C", str(self.root), "-c", "core.hooksPath=" + os.devnull, *args),
                              input=data, check=True, capture_output=True, env=os.environ | _ENV).stdout

    def commit(self, ref: str, parent: str | None, files: dict[str, bytes], message: str) -> str:
        stream = [f"commit {ref}\ncommitter Generated <generated@example.invalid> 1700000000 +0000\n".encode(),
                  b"data %d\n%s\n" % (len(message), message.encode())]
        if parent is not None:
            stream.append(f"from {parent}\n".encode())
        stream.append(b"deleteall\n")
        for path, raw in sorted(files.items()):
            mode = "100755" if path.endswith(".sh") else "100644"
            stream.append(f"M {mode} inline {path}\n".encode() + b"data %d\n" % len(raw) + raw + b"\n")
        self.git("fast-import", "--quiet", "--force", data=b"".join(stream))
        return self.git("rev-parse", ref).decode().strip()

    def head(self, change: Callable[[dict[str, bytes]], Any] | None = None, *, parent: str | None = None,
             base: dict[str, bytes] | None = None) -> str:
        """A new head commit: the passing H tree (or ``base``), edited in place by ``change``, on INV4."""
        files = dict(self.head_tree if base is None else base)
        if change is not None:
            change(files)
        self._heads += 1
        return self.commit(f"refs/heads/h{self._heads}", self.inv4 if parent is None else parent, files,
                           f"generated head {self._heads}")

    def check(self, head: str, *names: str) -> dict[str, dict[str, Any]]:
        """``{item: report}`` for the named items on ``head`` (every item when none is named)."""
        with tempfile.TemporaryDirectory(prefix="w5-cf-test-") as scratch:
            context = Context(Git(self.root), self.profile, head, Path(scratch))
            return {name: RUNNERS[name](context).report() for name in (names or tuple(RUNNERS))}


def codes(report: dict[str, Any]) -> set[str]:
    return {failure["code"] for failure in report["failures"]}
