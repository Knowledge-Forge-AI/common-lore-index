"""The post-H5 descent check (ADR 0245 decision 10; CLOE-RC010-RELEASE-HYGIENE1 prompter ruling).

H5 must be an ancestor of the head, and every path changed in H5..head must be on the post-H5 allow-list. The rule
is checked as a table, on small generated repositories, against the study closures of this working tree, and on
this clone's HEAD.
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
from typing import Any

import pytest

from w5_recovery_carry_forward_closures import restricted_4b
from w5_recovery_carry_forward_git import CheckRefused, run_frozen
from w5_recovery_carry_forward_paths import H5, post_h5_allowed, post_h5_descent
from w5_recovery_carry_forward_profile import (
    CENSUS, FROZEN_FILES, MAP, PROTOCOL, PUBLICATION_PROGRAM, T, T_ROOTS, W4_ROOTS, W5_TOOL_EXCEPTIONS,
)

_CLONE = Path(__file__).resolve().parents[5]
_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "Generated",
        "GIT_AUTHOR_EMAIL": "generated@example.invalid", "GIT_COMMITTER_NAME": "Generated",
        "GIT_COMMITTER_EMAIL": "generated@example.invalid", "GIT_AUTHOR_DATE": "1700000000 +0000",
        "GIT_COMMITTER_DATE": "1700000000 +0000"}

ALLOWED = ("docs/adr/2026/12/0245-retention-inventory-rationale-allowance.md", "docs/status/note.md", "CHANGELOG.md",
           "README.md", "tools/ci/cloe-ci177-allocation.json", "tools/ci/d12_system_grant.py",
           ".github/workflows/repomap-release-qualification.yml", CENSUS,
           "src/test/unit/python/tools/w5_rank_entry_render.unit.test.py",
           "src/test/int/python/repomap_kg/runtime/d12_system_admission.int.test.py",
           "src/test/unit/python/repomap_kg/conftest.py", "tools/w5_rank_floor_journal.py",
           "tools/run_w5_heldout_successor.py", "tools/w5_recovery_carry_forward_paths.py")
REFUSED = ("src/main/python/common_lore_index/__init__.py", "pyproject.toml", "uv.lock", "requirements.txt",
           "src/test/support/python/common_lore_index_test_support/awk.py", "src/test/fixtures/sample.json",
           "tools/ci/pre_review_python.lock", "tools/ci/pre_review_python.in", PROTOCOL, MAP,
           "tools/w5_role_sources/rank/overlay.json", "tools/w5_role_templates/rank.json",
           "src/test/unit/python/tools/retrieval_evaluation_context_custody.unit.test.py",
           "src/test/unit/python/tools/data.json", "tools/retrieval_w5_matched_floor.py",
           "tools/retrieval_evaluation_w2_closure.py", "tools/ci", "tools/w5_notes.md", "tools/sub/w5_x.py",
           "Makefile", "website/index.md", *W5_TOOL_EXCEPTIONS, *PUBLICATION_PROGRAM, *FROZEN_FILES)


@pytest.mark.parametrize("path", ALLOWED)
def test_the_post_h5_allow_list_admits(path: str) -> None:
    assert post_h5_allowed(path)


@pytest.mark.parametrize("path", REFUSED)
def test_the_post_h5_allow_list_refuses(path: str) -> None:
    assert not post_h5_allowed(path)


class _Repo:
    """A small generated repository: a root commit, an H5 commit and heads built on it."""

    def __init__(self, root: Path):
        self.root = root
        root.mkdir(parents=True)
        self.git("init", "-q", "-b", "generated")
        self.root_commit = self.commit({"src/main/python/m.py": "x = 1\n", "docs/a.md": "a\n"}, "root")
        self.h5 = self.commit({"tools/w5_tool.py": "y = 1\n", "pyproject.toml": "[project]\n"}, "h5")

    def git(self, *args: str) -> str:
        return subprocess.run(("git", "-C", str(self.root), "-c", "core.hooksPath=" + os.devnull, *args),
                              check=True, capture_output=True, text=True, env=os.environ | _ENV).stdout.strip()

    def commit(self, files: dict[str, str | None], message: str, parent: str | None = None) -> str:
        if parent is not None:
            self.git("checkout", "-q", "--detach", parent)
        for path, text in files.items():
            target = self.root / path
            if text is None:
                self.git("rm", "-q", path)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
            self.git("add", path)
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def check(self, files: dict[str, str | None]) -> dict:
        return post_h5_descent(self.root, self.commit(files, "head", parent=self.h5), self.h5)


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> _Repo:
    return _Repo(tmp_path_factory.mktemp("w5-post-h5") / "repo")


def test_allowed_changes_after_h5_pass(repo: _Repo) -> None:
    files: dict[str, str | None] = {path: "changed\n" for path in ALLOWED}
    report = repo.check(files)
    assert report["passed"] and report["ancestor"] and report["refused"] == [], report["refused"]
    assert report["h5"] == repo.h5 and set(report["changed"]) == set(ALLOWED)
    assert post_h5_descent(repo.root, repo.h5, repo.h5)["passed"]


@pytest.mark.parametrize("path", [path for path in REFUSED if path != "tools/ci"])
def test_a_refused_path_after_h5_fails_and_is_named(repo: _Repo, path: str) -> None:
    report = repo.check({"docs/b.md": "fine\n", path: "changed\n"})
    assert report["ancestor"] and not report["passed"] and report["refused"] == [path]


def test_deleting_or_renaming_out_of_a_refused_path_fails(repo: _Repo) -> None:
    report = repo.check({"src/main/python/m.py": None, "pyproject.toml": None, "docs/m.py": "x = 1\n"})
    assert not report["passed"] and report["refused"] == ["pyproject.toml", "src/main/python/m.py"]
    assert report["changed"]["src/main/python/m.py"] == "D"


def test_a_head_that_does_not_descend_from_h5_fails(repo: _Repo) -> None:
    sibling = repo.commit({"docs/c.md": "c\n"}, "sibling", parent=repo.root_commit)
    report = post_h5_descent(repo.root, sibling, repo.h5)
    assert not report["ancestor"] and not report["passed"] and report["changed"] == {}


def test_an_unknown_revision_is_refused(repo: _Repo) -> None:
    with pytest.raises(CheckRefused, match="unknown_revision"):
        post_h5_descent(repo.root, "no-such-revision", repo.h5)
    with pytest.raises(CheckRefused, match="unknown_revision"):
        post_h5_descent(repo.root, "HEAD", "f" * 40)


def test_no_study_closure_member_or_frozen_file_is_admitted() -> None:
    """The W2 closure, the 4(a) closure, the restricted 4(b) set and item 5's T closure, on this working tree."""
    entries = sorted(path.name[:-3] for path in (_CLONE / "tools").glob("retrieval_evaluation*.py"))
    sets: dict[str, Any] = {"w2": run_frozen(_CLONE, _CLONE, "w2"),
                            "4a": run_frozen(_CLONE, _CLONE, "closure", {"roots": list(W4_ROOTS), "entries": entries}),
                            "4b": run_frozen(_CLONE, _CLONE, "w4b"),
                            "5": run_frozen(_CLONE, _CLONE, "closure", {"roots": list(T_ROOTS), "entries": list(T)})}
    for name, members in sets.items():
        assert isinstance(members, dict) and set(members) != {"error"} and members, (name, members)
    sets["4b"] = restricted_4b(sets["4b"])
    admitted = {name: sorted(path for path in members if post_h5_allowed(path)) for name, members in sets.items()}
    assert admitted == {name: [] for name in sets}, admitted
    assert not any(post_h5_allowed(path) for path in FROZEN_FILES)


def test_this_clone_head_descends_from_h5_within_the_allow_list() -> None:
    """Hosted CI checks out with full history, so H5 is present; a missing H5 fails, it never skips."""
    present = subprocess.run(("git", "-C", str(_CLONE), "cat-file", "-e", f"{H5}^{{commit}}"),
                             capture_output=True).returncode == 0
    assert present, f"w5_post_h5_object_missing: this clone lacks {H5}"
    report = post_h5_descent(_CLONE)
    assert report["ancestor"], report["head"]
    assert report["passed"] and report["refused"] == [], f"refused post-H5 paths: {report['refused']}"
