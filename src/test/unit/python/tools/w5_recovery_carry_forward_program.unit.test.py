"""W5 recovery R8: item 7, the publication program and ``publication_inputs`` (spec 8.1 item 7; spec 9 item 12).

The ``43d6659c`` copy of ``read_publication_program`` runs on both trees and H's own copy on H. Each failing case
applies one change to the passing head.
"""

from __future__ import annotations

import pytest

from src.test.unit.python.tools.w5_recovery_carry_forward_fixtures import SUCCESSOR, TEMPLATE, program_module
from src.test.unit.python.tools.w5_recovery_carry_forward_repo import GeneratedRepo, codes
from w5_recovery_carry_forward_profile import PUBLICATION_PROGRAM

_INPUTS = "tools/w5_heldout_publication_inputs.py"


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> GeneratedRepo:
    return GeneratedRepo(tmp_path_factory.mktemp("w5cf-program") / "repo")


def _fails(repo: GeneratedRepo, head: str, code: str) -> dict:
    report = repo.check(head, "7")["7"]
    assert not report["passed"] and code in codes(report), report["failures"]
    return report


def test_the_passing_head_lists_the_differing_and_extra_members(repo: GeneratedRepo) -> None:
    report = repo.check(repo.head(), "7")["7"]
    assert report["passed"], report["failures"]
    assert report["details"]["differing"] == [_INPUTS, "tools/w5_role_sources/source-map-v1.json"]
    assert report["details"]["extra"] == [SUCCESSOR, "tools/w5_recovery_review.py"]
    assert report["details"]["program_entries"][-1] == "run_w5_heldout_successor"


@pytest.mark.parametrize("path", [PUBLICATION_PROGRAM[0], PUBLICATION_PROGRAM[-1]])
def test_a_changed_publication_program_file_fails(repo: GeneratedRepo, path: str) -> None:
    report = _fails(repo, repo.head(lambda files: files.update({path: files[path] + b"# changed\n"})),
                    "publication_program_changed")
    assert report["failures"][0]["path"] == path


def test_a_changed_non_map_operational_data_member_fails(repo: GeneratedRepo) -> None:
    head = repo.head(lambda files: files.update({TEMPLATE: files[TEMPLATE] + b"changed\n"}))
    _fails(repo, head, "operational_data_changed")


@pytest.mark.parametrize("entries", [
    '"run_w5_heldout_primary", "w5_heldout_publisher_child"',  # the addition missing
    '"w5_heldout_publisher_child", "run_w5_heldout_primary", "run_w5_heldout_successor"',  # reordered
    '"run_w5_heldout_primary", "w5_heldout_publisher_child", "run_w5_heldout_successor", "w5_recovery_review"',
    '"run_w5_heldout_successor", "run_w5_heldout_primary", "w5_heldout_publisher_child"',  # not appended
])
def test_a_program_entries_change_other_than_the_one_addition_fails(repo: GeneratedRepo, entries: str) -> None:
    source = program_module(True).decode()
    old = 'PROGRAM_ENTRIES = ("run_w5_heldout_primary", "w5_heldout_publisher_child", "run_w5_heldout_successor")'
    assert old in source
    changed = source.replace(old, f"PROGRAM_ENTRIES = ({entries})").encode()
    _fails(repo, repo.head(lambda files: files.update({_INPUTS: changed})), "program_entries_changed")


@pytest.mark.parametrize("name", ["PROGRAM_ROOTS", "OPERATIONAL_DATA"])
def test_another_program_constant_changed_fails(repo: GeneratedRepo, name: str) -> None:
    source = program_module(True).decode()
    old = {"PROGRAM_ROOTS": 'PROGRAM_ROOTS = ("tools", "src/main/python")',
           "OPERATIONAL_DATA": 'OPERATIONAL_DATA = ("tools/w5_role_sources/source-map-v1.json", '}[name]
    new = {"PROGRAM_ROOTS": 'PROGRAM_ROOTS = ("tools", "src/main/python", "src/test/support/python")',
           "OPERATIONAL_DATA": 'OPERATIONAL_DATA = ("tools/w5_recovery_review.py", '
                               '"tools/w5_role_sources/source-map-v1.json", '}[name]
    assert old in source
    report = _fails(repo, repo.head(lambda files: files.update({_INPUTS: source.replace(old, new).encode()})),
                    "program_constant_changed")
    assert [failure["name"] for failure in report["failures"] if failure["code"] == "program_constant_changed"] == [
        name]


def test_an_extra_member_that_is_not_allowed_fails(repo: GeneratedRepo) -> None:
    def change(files: dict[str, bytes]) -> None:
        files[SUCCESSOR] += b"import other_helper\n"
        files["tools/other_helper.py"] = b"x = 1\n"

    report = _fails(repo, repo.head(change), "program_extra_not_allowed")
    assert report["failures"][0]["path"] == "tools/other_helper.py"


def test_a_differing_member_outside_the_allow_list_fails(repo: GeneratedRepo) -> None:
    """A base-copy differing member must be the map or an allowed tools/ path outside PUBLICATION_PROGRAM."""
    def change(files: dict[str, bytes]) -> None:
        files["tools/run_w5_heldout_primary.py"] += b"import retrieval_w4_helper\n"

    _fails(repo, repo.head(change), "program_member_not_allowed")


def test_an_h_program_that_drops_a_base_member_fails(repo: GeneratedRepo) -> None:
    """H's own map must be a superset of the map the 43d6659c copy computes on H."""
    source = program_module(True).decode().replace(
        "    members = static_closure(repo, PROGRAM_ROOTS, PROGRAM_ENTRIES)\n",
        "    members = static_closure(repo, PROGRAM_ROOTS, PROGRAM_ENTRIES)\n"
        "    members.pop('tools/run_w5_heldout_primary.py')\n")
    _fails(repo, repo.head(lambda files: files.update({_INPUTS: source.encode()})), "program_not_superset")
