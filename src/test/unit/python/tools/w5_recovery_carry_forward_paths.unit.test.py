"""W5 recovery R8: items 1, 2 and the 4(c) path rules on generated repositories (spec 8.1; ADR 0245; spec 9 item 12).

The passing head reproduces the 29-path ADR 0245 table with its statuses and INV4 contents, the one recorded
inventory member, and an unchanged ``43d6659c`` artifact (``tools/ci/semgrep.yml``) that already names a table path.
Each failing case applies one change to that head.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from src.test.unit.python.tools.w5_recovery_carry_forward_repo import GeneratedRepo, codes
from w5_recovery_carry_forward_paths import allowed
from w5_recovery_carry_forward_profile import ADR_0245_TABLE, PROTOCOL, PUBLICATION_PROGRAM

_M = sorted(path for path, status in ADR_0245_TABLE.items() if status == "M")
_A = sorted(path for path, status in ADR_0245_TABLE.items() if status == "A")


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> GeneratedRepo:
    return GeneratedRepo(tmp_path_factory.mktemp("w5cf-paths") / "repo")


def _fails(repo: GeneratedRepo, head: str, item: str, code: str) -> None:
    report = repo.check(head, item)[item]
    assert not report["passed"] and code in codes(report), report["failures"]


def test_the_generated_head_passes_every_item(repo: GeneratedRepo) -> None:
    reports = repo.check(repo.head())
    assert all(report["passed"] for report in reports.values()), {
        name: report["failures"] for name, report in reports.items() if not report["passed"]}
    assert len(ADR_0245_TABLE) == 29 and len(_M) == 14 and len(_A) == 15
    assert reports["4c"]["details"]["artifact_hits"] == []


def test_item_1_refuses_a_head_that_does_not_descend_from_the_base(repo: GeneratedRepo) -> None:
    orphan = repo.commit("refs/heads/orphan", None, repo.head_tree, "orphan")
    _fails(repo, orphan, "1", "not_descendant")
    _fails(repo, orphan, "4c", "inv4_not_ancestor")


@pytest.mark.parametrize("path", ["src/main/python/common_lore_index/storage_extra.py",
                                  "src/test/support/python/common_lore_index_test_support/__init__.py",
                                  "src/test/fixtures/sample.json", "pyproject.toml", "uv.lock"])
def test_item_2_refuses_any_product_path_change(repo: GeneratedRepo, path: str) -> None:
    _fails(repo, repo.head(lambda files: files.update({path: files.get(path, b"") + b"# changed\n"})),
           "2", "product_changed")


def test_a_changed_protocol_file_fails(repo: GeneratedRepo) -> None:
    head = repo.head(lambda files: files.update({PROTOCOL: files[PROTOCOL] + b"changed\n"}))
    _fails(repo, head, "4c", "protocol_changed")


@pytest.mark.parametrize("path", [
    "tools/ci/python_retention_extra.py",  # an extra tools/ci path outside the table
    "src/test/unit/python/tools/retrieval_evaluation_w2_extra.unit.test.py",  # an extra W2 test path
    "tools/w5_static_import_closure.py", "tools/w5_study_publication_reader_core.py", PUBLICATION_PROGRAM[0],
    "tools/w5_role_sources/rank/retrieval_w5_matched_postgres.py", "tools/retrieval_evaluation_extra.py",
    "tools/retrieval_w5_matched_journal.py", "src/test/unit/python/tools/retrieval_evaluation_context_w5.unit.test.py",
    "src/test/unit/python/tools/w5_notes.txt", "src/test/unit/python/tools/nested/w5_case.unit.test.py",
    "tools/nested/w5_tool.py", "docs/specs/cloe-w5-matched-heldout-v1.md",
])
def test_a_changed_path_outside_the_allow_list_fails(repo: GeneratedRepo, path: str) -> None:
    assert not allowed(path)
    head = repo.head(lambda files: files.update({path: files.get(path, b"") + b"# outside\n"}))
    report = repo.check(head, "4c")["4c"]
    assert {"path_not_allowed", "protocol_changed"} & codes(report)


def test_the_allow_list_admits_every_kind_the_spec_lists() -> None:
    for path in ("tools/retrieval_w5_matched_floor.py", "tools/w5_recovery_review.py", "tools/run_w5_heldout_x.py",
                 "tools/w5_role_sources/source-map-v1.json", "tools/w5_role_templates/a/b.template",
                 "tools/w5_native_qualification_host_closure.json", "tools/ci/python_retention_inventory.json",
                 "src/test/int/python/tools/w5_case.int.test.py", "src/test/unit/python/tools/w5_helpers.py",
                 "docs/adr/0244.md", *ADR_0245_TABLE):
        assert allowed(path), path


def test_a_deleted_table_path_fails(repo: GeneratedRepo) -> None:
    _fails(repo, repo.head(lambda files: files.pop(_M[0])), "4c", "table_status")


def test_a_renamed_table_path_fails(repo: GeneratedRepo) -> None:
    def rename(files: dict[str, bytes]) -> None:
        files[_A[0].replace(".py", "_renamed.py")] = files.pop(_A[0])

    report = repo.check(repo.head(rename), "4c")["4c"]
    assert {"table_status", "path_not_allowed"} <= codes(report)


def test_a_table_path_restored_to_its_base_bytes_loses_its_status(repo: GeneratedRepo) -> None:
    head = repo.head(lambda files: files.update({_M[0]: repo.base_tree[_M[0]]}))
    _fails(repo, head, "4c", "table_status")


def test_a_table_path_given_the_other_status_fails(tmp_path) -> None:
    """An ``A`` table path that already exists at the base shows as ``M``."""
    other = GeneratedRepo(tmp_path / "repo", base_extra={_A[0]: b'"""Present at the base."""\n'})
    _fails(other, other.head(), "4c", "table_status")


@pytest.mark.parametrize("path", [_A[0], _M[-1]])
def test_a_table_blob_that_differs_from_inv4_fails(repo: GeneratedRepo, path: str) -> None:
    _fails(repo, repo.head(lambda files: files.update({path: files[path] + b"# after INV4\n"})), "4c", "table_blob")


def test_a_head_that_does_not_descend_from_inv4_fails(repo: GeneratedRepo) -> None:
    _fails(repo, repo.head(parent=repo.base), "4c", "inv4_not_ancestor")


def test_an_inv_commit_that_changed_a_path_outside_the_table_fails(repo: GeneratedRepo) -> None:
    """R8 reading: the INV commits changed only the table, the inventory and docs/**."""
    inv4 = repo.commit("refs/heads/inv4-extra", repo.base,
                       repo.inv4_tree | {"tools/w5_extra.py": b"x = 1\n"}, "INV4 with an extra path")
    head = repo.commit("refs/heads/h-inv4-extra", inv4, repo.head_tree | {"tools/w5_extra.py": b"x = 1\n"}, "H")
    before = repo.profile
    repo.profile = replace(before, inv4=inv4)
    try:
        report = repo.check(head, "4c")["4c"]
    finally:
        repo.profile = before
    assert "inv4_diff_outside_table" in codes(report)
    assert {failure["source"] for failure in report["failures"]} == {"reading"}


@pytest.mark.parametrize("path", ["tools/ci/new-selectors.json", "tools/ci/semgrep.yml"])
def test_a_new_or_changed_artifact_naming_a_table_path_fails(repo: GeneratedRepo, path: str) -> None:
    named = b"selectors:\n  - tools/ci/python_retention_history.py\n"
    report = repo.check(repo.head(lambda files: files.update({path: files.get(path, b"") + named})), "4c")["4c"]
    assert "artifact_names_changed_path" in codes(report)
    assert report["details"]["artifact_hits"][0]["path"] == path


def test_an_artifact_naming_a_changed_module_by_stem_fails(repo: GeneratedRepo) -> None:
    head = repo.head(lambda files: files.update({"tools/ci/notes.cfg": b"module = w5_recovery_review\n"}))
    _fails(repo, head, "4c", "artifact_names_changed_path")
