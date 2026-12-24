"""W5 recovery R8: items 3, 4(a), 4(b), 4(d), 4(e) and 5 on generated repositories (spec 8.1; spec 9 item 12).

Each failing case applies one change to the passing head (or, for a literal that names a changed module, to the
base, so that the member itself is unchanged) and requires the named item to fail with its code.
"""

from __future__ import annotations

import json

import pytest

from src.test.unit.python.tools.w5_recovery_carry_forward_fixtures import (
    CENSUS, EVIDENCE_OWNER, MAP, OVERLAY, SUCCESSOR, source_map,
)
from src.test.unit.python.tools.w5_recovery_carry_forward_repo import GeneratedRepo, codes

_W2_MEMBER = "tools/retrieval_evaluation_w2_cohort.py"
_FLOOR = "tools/retrieval_w5_matched_floor.py"


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> GeneratedRepo:
    return GeneratedRepo(tmp_path_factory.mktemp("w5cf-closures") / "repo")


def _fails(repo: GeneratedRepo, head: str, item: str, code: str) -> dict:
    report = repo.check(head, item)[item]
    assert not report["passed"] and code in codes(report), report["failures"]
    return report


def _append(path: str, text: str):
    return lambda files: files.update({path: files.get(path, b"") + text.encode()})


def _remap(files: dict[str, bytes], **options) -> None:
    files[MAP] = source_map(files, head=True, **options)


def test_item_3_catches_a_new_retrieval_evaluation_module(repo: GeneratedRepo) -> None:
    _fails(repo, repo.head(_append("tools/retrieval_evaluation_extra.py", "x = 1\n")), "3", "w2_closure_changed")


def test_item_4a_catches_a_change_reachable_only_from_a_w4_entry(repo: GeneratedRepo) -> None:
    head = repo.head(_append("tools/retrieval_w4_helper.py", "x = 1\n"))
    _fails(repo, head, "4a", "w4_closure_changed")
    assert repo.check(head, "3")["3"]["passed"]


def test_item_4b_catches_a_new_context_candidate_outside_tools(repo: GeneratedRepo) -> None:
    path = "src/test/unit/python/tools/retrieval_evaluation_context_extra.unit.test.py"
    report = _fails(repo, repo.head(_append(path, "x = 1\n")), "4b", "w4_candidate_set_changed")
    assert report["failures"][0]["paths"] == [path]


def test_item_4b_accepts_the_whole_tools_difference(repo: GeneratedRepo) -> None:
    report = repo.check(repo.head(), "4b")["4b"]
    assert report["passed"] and _FLOOR in report["details"]["whole_tools_difference"]


@pytest.mark.parametrize("text", ["import importlib\n", "__import__('os')\n", "import sys\nsys.path.insert(0, '')\n",
                                  "exec('x = 1')\n", "eval('1')\n", "import runpy\n"])
def test_item_4d_catches_dynamic_reach_added_to_a_w4_closure_member(repo: GeneratedRepo, text: str) -> None:
    report = _fails(repo, repo.head(_append(_W2_MEMBER, text)), "4d", "dynamic_reach")
    assert any(hit["path"] == _W2_MEMBER and not hit["passed"] for hit in report["details"]["hits"])


@pytest.mark.parametrize("name", ["tools/ci/python_retention_cohorts.py", "python_retention_history",
                                  "ci.python_retention_inventory", "python_retention_move_allowance.unit.test"])
def test_item_4d_catches_an_unchanged_literal_that_names_a_changed_module(tmp_path, name: str) -> None:
    """The W2 member is byte-identical at the base, but the literal names an ADR 0245 path, stem or ``ci.<stem>``."""
    other = GeneratedRepo(tmp_path / "repo", base_extra={_W2_MEMBER: f'TARGET = f"{{0}}{name}"\n'.encode()})
    report = _fails(other, other.head(lambda files: files.update({_W2_MEMBER: other.base_tree[_W2_MEMBER]})),
                    "4d", "dynamic_reach")
    assert {(failure["kind"], failure["token"]) for failure in report["failures"]} >= {("literal", name)}


def test_item_4d_catches_a_raw_literal_in_a_non_python_member(tmp_path) -> None:
    """R8 reading (plan-review finding F1): non-Python closure members are scanned on their bytes."""
    other = GeneratedRepo(tmp_path / "repo", base_extra={"pyproject.toml": b"# see w5_recovery_review\n"})
    report = _fails(other, other.head(), "4d", "dynamic_reach")
    assert {failure["source"] for failure in report["failures"]} == {"reading"}


def test_item_4e_catches_a_ci_import_reachable_from_a_w4_entry(repo: GeneratedRepo) -> None:
    head = repo.head(_append(_W2_MEMBER, "import ci.python_retention_cohorts\n"))
    report = _fails(repo, head, "4e", "table_path_in_closure")
    assert {failure["set"] for failure in report["failures"] if failure["code"] == "table_path_in_closure"} >= {
        "w2", "4a"}


def test_item_4e_catches_a_ci_import_reachable_from_t_through_the_floor_module(repo: GeneratedRepo) -> None:
    head = repo.head(_append(_FLOOR, "\n\ndef _late():\n    import ci.python_retention_history\n"))
    report = _fails(repo, head, "4e", "table_path_in_closure")
    assert {failure["set"] for failure in report["failures"]} >= {"5a", "5b"}


def test_item_4e_catches_a_role_key_naming_a_table_path(repo: GeneratedRepo) -> None:
    def change(files: dict[str, bytes]) -> None:
        _remap(files, owner_extra=("tools/ci/python_retention_history.py",))

    report = _fails(repo, repo.head(change), "4e", "table_path_in_closure")
    assert {failure["set"] for failure in report["failures"]} >= {"roles.owner", "origins.owner"}


def test_item_4e_catches_a_tracked_origin_naming_a_table_path(repo: GeneratedRepo) -> None:
    table_test = "src/test/unit/python/tools/ci/python_retention_move_allowance.unit.test.py"

    def change(files: dict[str, bytes]) -> None:
        document = json.loads(files[MAP])
        document["roles"]["owner"][EVIDENCE_OWNER]["tracked_origin"] = table_test
        files[MAP] = json.dumps(document).encode()

    report = _fails(repo, repo.head(change), "4e", "table_path_in_closure")
    assert [failure["set"] for failure in report["failures"]] == ["origins.owner"]


def test_item_4e_catches_a_table_path_in_the_host_census(repo: GeneratedRepo) -> None:
    def change(files: dict[str, bytes]) -> None:
        document = json.loads(files[CENSUS])
        document["members"]["tools/ci/python_retention_inventory.py"] = "0" * 64
        files[CENSUS] = json.dumps(document).encode()

    report = _fails(repo, repo.head(change), "4e", "table_path_in_closure")
    assert [failure["set"] for failure in report["failures"]] == ["census"]


def test_item_4e_catches_a_table_path_in_an_item_7_member_map(repo: GeneratedRepo) -> None:
    report = _fails(repo, repo.head(_append(SUCCESSOR, "import ci.python_retention_cohorts\n")), "4e",
                    "table_path_in_closure")
    assert [failure["set"] for failure in report["failures"]] == ["7_own"]


def test_item_4e_runs_on_the_base_as_well(tmp_path) -> None:
    """A modified table path already in a closure at the base is reported on the base."""
    other = GeneratedRepo(tmp_path / "repo", base_extra={_W2_MEMBER: b"import ci.python_retention_cohorts\n"})
    report = _fails(other, other.head(), "4e", "table_path_in_closure")
    assert "base" in {failure["side"] for failure in report["failures"]}


def test_item_5_catches_a_changed_rank_overlay(repo: GeneratedRepo) -> None:
    def change(files: dict[str, bytes]) -> None:
        files[OVERLAY] += b"# changed\n"
        _remap(files)

    _fails(repo, repo.head(change), "5", "rank_overlay_changed")


def test_item_5_catches_a_changed_vector_batch(repo: GeneratedRepo) -> None:
    def change(files: dict[str, bytes]) -> None:
        files["tools/w5_matched_vector_batch.py"] += b"# changed\n"
        _remap(files)

    report = _fails(repo, repo.head(change), "5", "rank_view_changed")
    assert report["failures"][0]["paths"] == ["tools/w5_matched_vector_batch.py"]


def test_item_5_catches_a_treatment_key_pointed_at_another_origin(repo: GeneratedRepo) -> None:
    def change(files: dict[str, bytes]) -> None:
        document = json.loads(files[MAP])
        entry = document["roles"]["rank"]["tools/retrieval_w5_matched_exact.py"]
        donor = document["roles"]["rank"]["tools/w5_matched_vector_batch.py"]
        entry.update(tracked_origin="tools/w5_matched_vector_batch.py", sha256=donor["sha256"])
        files[MAP] = json.dumps(document).encode()

    _fails(repo, repo.head(change), "5", "rank_view_changed")


def test_item_5_catches_a_changed_treatment_member(repo: GeneratedRepo) -> None:
    def change(files: dict[str, bytes]) -> None:
        files["tools/retrieval_w5_matched_exact.py"] += b"# changed\n"
        _remap(files)

    _fails(repo, repo.head(change), "5", "host_view_changed")


def test_item_5_catches_a_rank_key_whose_digest_does_not_match_the_placed_bytes(repo: GeneratedRepo) -> None:
    def change(files: dict[str, bytes]) -> None:
        document = json.loads(files[MAP])
        document["roles"]["rank"]["tools/retrieval_w5_matched_observer.py"]["sha256"] = "0" * 64
        files[MAP] = json.dumps(document).encode()

    _fails(repo, repo.head(change), "5", "rank_view_member")


def test_item_5_catches_a_missing_installed_rank_key(repo: GeneratedRepo) -> None:
    """R8 reading (plan-review finding F6): a src/main/python member of the rank view needs its installed/ key."""
    def change(files: dict[str, bytes]) -> None:
        document = json.loads(files[MAP])
        del document["roles"]["rank"]["installed/common_lore_index/retrieval/lexical_envelopes.py"]
        files[MAP] = json.dumps(document).encode()

    report = _fails(repo, repo.head(change), "5", "rank_view_installed_member")
    assert {failure["source"] for failure in report["failures"]} == {"reading"}


@pytest.mark.parametrize("change", ["origin_bytes", "entry"])
def test_item_5_catches_a_changed_model_entry(repo: GeneratedRepo, change: str) -> None:
    def edit(files: dict[str, bytes]) -> None:
        if change == "origin_bytes":
            files["tools/retrieval_w5_matched_inputs.py"] += b"# changed\n"
        document = json.loads(files[MAP])
        document["roles"]["model"]["retrieval_w5_matched_inputs.py"]["sha256"] = "1" * 64
        files[MAP] = json.dumps(document).encode()

    _fails(repo, repo.head(edit), "5", "model_sources_changed")


@pytest.mark.parametrize("bad", [[], None, "text", 0])
def test_a_frozen_result_that_is_not_a_map_fails_explicitly(bad) -> None:
    """Closeout review F2: a non-map, non-error frozen result never lets items 3, 4(a), 4(b), 5 or 7 pass vacuously."""
    from w5_recovery_carry_forward_closures import _pair
    from w5_recovery_carry_forward_context import Item

    item = Item("3")
    assert _pair(item, {"base": {}, "head": bad}) is False
    report = item.report()
    assert not report["passed"] and codes(report) == {"frozen_result_shape"}
    assert report["failures"][0]["results"] == ["head"]
