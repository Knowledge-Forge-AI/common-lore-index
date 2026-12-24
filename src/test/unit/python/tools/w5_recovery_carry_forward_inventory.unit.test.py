"""W5 recovery R8: the retention inventory rule of 4(c) on generated repositories (spec 8.1; Appendix D, B2; ADR 0245).

Every case edits the passing head's ``tools/ci/python_retention_inventory.json`` once; the passing head already adds a
cohort record between existing ones, in sorted id order.
"""

from __future__ import annotations

from collections.abc import Callable
import json

import pytest

from src.test.unit.python.tools.w5_recovery_carry_forward_fixtures import INVENTORY, cohort, file_entry, inventory
from src.test.unit.python.tools.w5_recovery_carry_forward_repo import GeneratedRepo, codes
from w5_recovery_carry_forward_profile import INV_COHORTS, INVENTORY_FIELDS, RECORDED_COHORT, table_added


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> GeneratedRepo:
    return GeneratedRepo(tmp_path_factory.mktemp("w5cf-inventory") / "repo")


def _edited(repo: GeneratedRepo, edit: Callable[[dict], None], extra: dict[str, bytes] | None = None) -> dict:
    def change(files: dict[str, bytes]) -> None:
        document = json.loads(files[INVENTORY])
        edit(document)
        files[INVENTORY] = inventory(document)
        files.update(extra or {})

    return repo.check(repo.head(change), "4c")["4c"]


def _record(document: dict, identifier: str) -> dict:
    return next(record for record in document["cohorts"] if record["id"] == identifier)


def _fails(report: dict, code: str, source: str = "spec") -> None:
    assert not report["passed"] and code in codes(report), report["failures"]
    assert {failure["source"] for failure in report["failures"] if failure["code"] == code} == {source}


def test_the_passing_head_adds_records_between_existing_ones(repo: GeneratedRepo) -> None:
    ids = [record["id"] for record in json.loads(repo.head_tree[INVENTORY])["cohorts"]]
    assert ids == sorted(ids) and ids.index("m-generated.r_phase.test_owners") == 1
    assert ids[-1].startswith("zzzzzzzzzzzz.") and repo.check(repo.head(), "4c")["4c"]["passed"]


def test_an_existing_files_entry_changed_fails(repo: GeneratedRepo) -> None:
    _fails(_edited(repo, lambda document: document["files"][0].update(rationale="changed")),
           "inv_files_entry_changed")


def test_an_existing_files_entry_removed_fails(repo: GeneratedRepo) -> None:
    _fails(_edited(repo, lambda document: document["files"].pop(0)), "inv_files_entry_removed")


def test_existing_files_entries_reordered_fail_under_the_r8_reading(repo: GeneratedRepo) -> None:
    def swap(document: dict) -> None:
        document["files"][0], document["files"][-6] = document["files"][-6], document["files"][0]

    _fails(_edited(repo, swap), "inv_files_order", "reading")


def test_a_repeated_files_path_fails_under_the_r8_reading(repo: GeneratedRepo) -> None:
    _fails(_edited(repo, lambda document: document["files"].append(dict(document["files"][-1]))),
           "inv_files_duplicate", "reading")


def test_an_added_files_entry_outside_the_allow_list_fails(repo: GeneratedRepo) -> None:
    report = _edited(repo, lambda document: document["files"].append(file_entry("tools/other_helper.py")),
                     {"tools/other_helper.py": b"x = 1\n"})
    _fails(report, "inv_files_added_not_allowed")


def test_an_added_files_entry_whose_path_is_not_new_fails(repo: GeneratedRepo) -> None:
    report = _edited(repo, lambda document: document["files"].append(file_entry("tools/retrieval_w5_matched_design.py")))
    _fails(report, "inv_files_added_not_new")


@pytest.mark.parametrize("change", ["changed", "removed", "reordered"])
def test_an_existing_cohort_record_changed_removed_or_reordered_fails(repo: GeneratedRepo, change: str) -> None:
    def edit(document: dict) -> None:
        cohorts = document["cohorts"]
        if change == "changed":
            _record(document, "adr0223.generated")["rationale"] = "changed"
        elif change == "removed":
            cohorts.remove(_record(document, "zz.generated.last"))
        else:
            first = _record(document, "adr0223.generated")
            cohorts.remove(first)
            cohorts.insert(cohorts.index(_record(document, "zz.generated.last")) + 1, first)

    code = {"changed": "inv_cohort_changed", "removed": "inv_cohort_removed", "reordered": "inv_cohort_reordered"}
    _fails(_edited(repo, edit), code[change])


def test_an_added_cohort_record_with_a_reused_id_fails(repo: GeneratedRepo) -> None:
    def edit(document: dict) -> None:
        reused = _record(document, "zzzzzzzzzzzz.generated_r.tools")
        document["cohorts"].insert(1, cohort("adr0223.generated", reused["members"][:1]))

    _fails(_edited(repo, edit), "inv_cohort_reused_id")


@pytest.mark.parametrize("member", ["pyproject.toml", "tools/retrieval_w5_matched_design.py"])
def test_an_added_cohort_member_that_is_not_an_added_files_entry_fails(repo: GeneratedRepo, member: str) -> None:
    """``pyproject.toml`` has a ``43d6659c`` files entry; the design module has none and is not added."""
    def edit(document: dict) -> None:
        record = _record(document, "zzzzzzzzzzzz.generated_r.tools")
        record["members"] = sorted([*record["members"], member])

    _fails(_edited(repo, edit), "inv_cohort_member_not_added_file")


@pytest.mark.parametrize("field", INVENTORY_FIELDS)
def test_a_change_to_any_other_top_level_field_fails(repo: GeneratedRepo, field: str) -> None:
    _fails(_edited(repo, lambda document: document.update({field: {"changed": field}})), "inv_other_field_changed")


def test_an_added_top_level_field_fails(repo: GeneratedRepo) -> None:
    _fails(_edited(repo, lambda document: document.update(extra=1)), "inv_top_level_keys")


def test_a_second_member_in_the_recorded_cohort_fails(repo: GeneratedRepo) -> None:
    def edit(document: dict) -> None:
        record = _record(document, RECORDED_COHORT)
        record["members"] = sorted([*record["members"], "tools/ci/python_retention_extra.py"])

    report = _edited(repo, edit, {"tools/ci/python_retention_extra.py": b"x = 1\n"})
    _fails(report, "inv_recorded_members")
    assert "inv_inv4_cohort" in codes(report)


def test_the_recorded_member_out_of_sorted_position_fails(repo: GeneratedRepo) -> None:
    def edit(document: dict) -> None:
        record = _record(document, RECORDED_COHORT)
        record["members"] = sorted(record["members"], reverse=True)

    _fails(_edited(repo, edit), "inv_recorded_members")


@pytest.mark.parametrize("field", ["admission", "governing_profile", "rationale", "root"])
def test_any_other_field_of_the_recorded_cohort_changed_fails(repo: GeneratedRepo, field: str) -> None:
    _fails(_edited(repo, lambda document: _record(document, RECORDED_COHORT).update({field: "changed"})),
           "inv_recorded_fields")


@pytest.mark.parametrize("identifier", INV_COHORTS)
def test_a_member_added_to_an_inv_cohort_record_fails(repo: GeneratedRepo, identifier: str) -> None:
    def edit(document: dict) -> None:
        record = _record(document, identifier)
        record["members"] = sorted([*record["members"], "tools/w5_recovery_review.py"])

    _fails(_edited(repo, edit), "inv_inv4_cohort")


def test_a_field_changed_in_an_inv_cohort_record_fails(repo: GeneratedRepo) -> None:
    _fails(_edited(repo, lambda document: _record(document, INV_COHORTS[-1]).update(rationale="later")),
           "inv_inv4_cohort")


@pytest.mark.parametrize("path", [table_added()[0], table_added()[-1]])
def test_an_inv_files_entry_changed_fails(repo: GeneratedRepo, path: str) -> None:
    def edit(document: dict) -> None:
        next(entry for entry in document["files"] if entry["path"] == path)["rationale"] = "later"

    _fails(_edited(repo, edit), "inv_inv4_files_entry")


def test_cohort_ids_out_of_sorted_order_fail_under_the_r8_reading(repo: GeneratedRepo) -> None:
    def edit(document: dict) -> None:
        added = _record(document, "zzzzzzzzzzzz.generated_r.tools")
        document["cohorts"].remove(added)
        document["cohorts"].insert(0, added)

    _fails(_edited(repo, edit), "inv_cohort_ids_unsorted", "reading")
