"""W5 recovery R8: item 6, role-source closures and AST bounds (spec 8.1 item 6; section 3.1; spec 9 item 12).

The generated repository carries the real ``43d6659c`` and HEAD blobs of the four bounded modules, so the passing
case is the production allowances accepting the real change. Each failing case edits one HEAD blob.
"""

from __future__ import annotations

import json
from types import MappingProxyType as Map

import pytest

from src.test.unit.python.tools.w5_recovery_carry_forward_fixtures import MAP, clone_blob, source_map
from src.test.unit.python.tools.w5_recovery_carry_forward_repo import GeneratedRepo, codes
from w5_recovery_carry_forward_ast import Scope, compare_module

_ATTEMPT, _LAUNCH = "tools/retrieval_w5_matched_attempt.py", "tools/retrieval_w5_matched_launch.py"
_WORKER, _FLOOR = "tools/w5_native_rank_worker.py", "tools/retrieval_w5_matched_floor.py"


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> GeneratedRepo:
    return GeneratedRepo(tmp_path_factory.mktemp("w5cf-bound") / "repo")


def _edit(path: str, old: str, new: str):
    def change(files: dict[str, bytes]) -> None:
        text = files[path].decode()
        assert text.count(old) == 1, old
        files[path] = text.replace(old, new).encode()
        files[MAP] = source_map(files, head=True)
    return change


def _append(path: str):
    def change(files: dict[str, bytes]) -> None:
        files[path] += b"CHANGED = True\n"
        files[MAP] = source_map(files, head=True)
    return change


def _item_6(repo: GeneratedRepo, change) -> dict:
    return repo.check(repo.head(change), "6")["6"]


def _fails(report: dict, code: str) -> dict:
    assert not report["passed"] and code in codes(report), report["failures"]
    return report


def _rules(report: dict) -> set[str]:
    return {failure["rule"] for failure in report["failures"] if failure["code"] == "launch_allowance_rule"}


def test_the_production_allowances_accept_the_real_change(repo: GeneratedRepo) -> None:
    report = repo.check(repo.head(), "6")["6"]
    assert report["passed"], report["failures"]
    assert set(report["details"]["allowances"]) == {_ATTEMPT, _LAUNCH, _WORKER}
    assert "tools/retrieval_w5_matched_inputs.py" in report["details"]["floor_imports"]


def test_a_new_matched_attempt_method_fails(repo: GeneratedRepo) -> None:
    text = clone_blob("HEAD", _ATTEMPT).decode()
    anchor = text[text.index("class MatchedAttempt"):].split("    def __init__(", 1)[0]
    _fails(_item_6(repo, _edit(_ATTEMPT, anchor, anchor + "    def extra(self):\n        return None\n\n")),
           "ast_bound")


def test_an_init_change_outside_the_shortfall_check_fails(repo: GeneratedRepo) -> None:
    report = _item_6(repo, _edit(_ATTEMPT, "        publications.revalidate()\n",
                                 "        publications.revalidate()\n        publications.revalidate()\n"))
    assert {failure["where"] for failure in _fails(report, "ast_bound")["failures"]} == {
        f"{_ATTEMPT}.MatchedAttempt.__init__"}


def test_a_different_shortfall_rule_fails_its_pinned_text(repo: GeneratedRepo) -> None:
    report = _item_6(repo, _edit(_ATTEMPT, 'self._preflight is not Preflight.READY, "fit_shortfall"',
                                 'self._preflight is Preflight.TECHNICAL_FAILURE, "fit_shortfall"'))
    assert {failure["ast_code"] for failure in _fails(report, "ast_bound")["failures"]} == {"allowance_text"}


def test_a_launch_change_outside_the_bound_fails(repo: GeneratedRepo) -> None:
    text = clone_blob("HEAD", _LAUNCH).decode()
    _fails(_item_6(repo, _edit(_LAUNCH, text[-40:], text[-40:] + "\nEXTRA = 1\n")), "ast_bound")


@pytest.mark.parametrize(("old", "new", "rule"), [
    ("ranking_gate = (\n", "ranking_gate = rank(None) or (\n", "inserted_calls"),
    ("technical_conditions, measurement_sha256 = launch_preflight(",
     "technical_conditions, status = launch_preflight(", "inserted_targets"),
    ("    detailed_verdict, floor_conditions, technical_conditions, measurement_sha256 = None, None, None, None\n",
     "    detailed_verdict, floor_conditions, technical_conditions, attempt.verdict = None, None, None, None\n",
     "inserted_targets"),
    ("current):\n                        pass\n", "current):\n                        attempt.run_next(rank, check_owner=current)\n",
     "run_next"),
    ("                        pass\n                current()\n",
     "                        pass\n                else:\n                    pass\n                current()\n", "gate"),
    ("            status = \"inadmissible\"\n        elif (\n",
     "            status = \"inadmissible\"\n            attempt.closed = True\n        elif (\n", "mapping_assignments"),
])
def test_inserted_launch_statements_outside_the_section_3_1_allow_list_fail(repo: GeneratedRepo, old: str, new: str,
                                                                            rule: str) -> None:
    report = _item_6(repo, _edit(_LAUNCH, old, new))
    assert not report["passed"] and rule in _rules(report), report["failures"]


@pytest.mark.parametrize(("old", "new"), [
    ("                return runtime.baselines.rank(slot)\n", "                return runtime.baselines.rank(slot) or None\n"),
    ("            pair = runtime.publications\n", "            pair = runtime.publications\n            pair = pair\n"),
])
def test_a_change_in_the_nested_rank_or_the_runtime_opening_block_fails(repo: GeneratedRepo, old: str,
                                                                        new: str) -> None:
    report = _fails(_item_6(repo, _edit(_LAUNCH, old, new)), "ast_bound")
    assert {failure["where"] for failure in report["failures"] if failure["code"] == "ast_bound"} == {
        f"{_LAUNCH}.run_matched_ranking"}


def test_a_rank_worker_change_other_than_the_predicate_fails(repo: GeneratedRepo) -> None:
    _fails(_item_6(repo, _edit(_WORKER, "        baselines = attest_baselines(pair)\n",
                               "        baselines = attest_baselines(pair, pair)\n")), "ast_bound")


@pytest.mark.parametrize(("text", "code"), [
    ("import retrieval_w5_matched_baselines\n", "floor_reaches_attempt"),
    ("\n\ndef _late():\n    import retrieval_w5_matched_attempt\n", "floor_reaches_attempt"),
    ("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from retrieval_w5_matched_postgres import X\n",
     "floor_reaches_attempt"),
    ("import w5_heldout_publication_inputs\n", "floor_import_outside_bound"),
    ("import common_lore_index.storage_extra\n", "floor_import_outside_bound"),
    ("from . import sibling\n", "floor_relative_import"),
    ("import not_a_module_anywhere\n", "floor_import_unresolved"),
    ("import retrieval_w5_matched_design.missing.deeper\n", "floor_import_unresolved_submodule"),
])
def test_a_floor_import_outside_the_bound_fails(repo: GeneratedRepo, text: str, code: str) -> None:
    def change(files: dict[str, bytes]) -> None:
        files[_FLOOR] += b"\n" + text.encode()
        files[MAP] = source_map(files, head=True)

    _fails(_item_6(repo, change), code)


def test_a_changed_grading_handoff_fails(repo: GeneratedRepo) -> None:
    path = "tools/retrieval_w5_matched_grading_handoff.py"
    report = _fails(_item_6(repo, _append(path)), "frozen_file_changed")
    assert "role_entry_changed" in codes(report)


def test_a_changed_rank_entry_outside_the_table_fails(repo: GeneratedRepo) -> None:
    _fails(_item_6(repo, _append("tools/retrieval_w5_matched_observer.py")), "role_entry_changed")


def test_a_floor_module_that_is_not_a_role_key_fails(repo: GeneratedRepo) -> None:
    def change(files: dict[str, bytes]) -> None:
        document = json.loads(files[MAP])
        for role in ("rank", "grade"):
            del document["roles"][role][_FLOOR]
        files[MAP] = json.dumps(document).encode()

    _fails(_item_6(repo, change), "bounded_key_missing")


def test_an_unnamed_owner_key_change_fails_under_the_r8_reading(repo: GeneratedRepo) -> None:
    def change(files: dict[str, bytes]) -> None:
        files[MAP] = source_map(files, head=True, owner_extra=("tools/w5_recovery_review.py",))

    report = _fails(_item_6(repo, change), "owner_key_not_named")
    assert {failure["source"] for failure in report["failures"]} == {"reading"}
    assert {"path": "tools/w5_recovery_review.py", "status": "A"} in report["details"]["owner_diff"]


@pytest.mark.parametrize(("edit", "code"), [
    (lambda document: document["manifest_sha256"].update(model="0" * 64), "map_manifest_pin_changed"),
    (lambda document: document.update(schema="other"), "map_top_level_changed"),
    (lambda document: document.update(extra=1), "map_shape_changed"),
])
def test_a_map_top_level_change_outside_the_pins_fails(repo: GeneratedRepo, edit, code: str) -> None:
    def change(files: dict[str, bytes]) -> None:
        document = json.loads(files[MAP])
        edit(document)
        files[MAP] = json.dumps(document).encode()

    _fails(_item_6(repo, change), code)


def _compare(old: str, new: str, scope: Scope) -> set[str]:
    return {failure["code"] for failure in compare_module(old, new, scope, "m").failures}


def test_an_allowance_naming_a_nested_definition_stays_unused() -> None:
    old = "def f():\n    def g():\n        return 1\n    return g\n"
    new = "def f():\n    def g():\n        return 2\n    return g\n"
    scope = Scope(opened=Map({"f": Scope(replaced=Map({(0, "body", 0): ((0, "body", 0), None)}))}))
    assert _compare(old, new, scope) == {"statement_changed", "allowance_unused"}
    assert _compare(old, new, Scope(opened=Map({"f": Scope()}))) == {"statement_changed"}


def test_the_comparator_refuses_header_changes_depth_and_unused_entries() -> None:
    old, new = "def f(a):\n    return a\n", "def f(a, b=1):\n    return a\n"
    assert _compare(old, new, Scope(opened=Map({"f": Scope()}))) == {"definition_header_changed"}
    assert "allowance_path_depth" in _compare(old, old, Scope(inserted=Map({(0, "body", 0): None})))
    assert _compare(old, old, Scope(opened=Map({"g": Scope()}))) == {"allowance_unused"}
    pinned = Scope(opened=Map({"f": Scope(inserted=Map({(0,): "x = 2"}))}))
    assert _compare(old, "def f(a):\n    x = 1\n    return a\n", pinned) == {"allowance_text"}
    removed = Scope(opened=Map({"f": Scope(removed=frozenset({(0,)}), inserted=Map({(0,): "return 0"}))}))
    assert _compare(old, "def f(a):\n    return 0\n", removed) == set()


@pytest.mark.parametrize("role", ["rank", "grade"])
@pytest.mark.parametrize("path", [_LAUNCH, _ATTEMPT, _FLOOR])
def test_a_bounded_entry_whose_digest_is_not_the_head_bytes_fails(repo: GeneratedRepo, role: str, path: str) -> None:
    """Closeout review F3: a bounded entry's ``sha256`` must equal the SHA-256 of H's bytes at that path."""
    def change(files: dict[str, bytes]) -> None:
        document = json.loads(files[MAP])
        document["roles"][role][path]["sha256"] = "0" * 64
        files[MAP] = json.dumps(document).encode()

    report = _fails(_item_6(repo, change), "bounded_entry_digest")
    found = [failure for failure in report["failures"] if failure["code"] == "bounded_entry_digest"]
    assert found == [{"code": "bounded_entry_digest", "source": "reading", "role": role, "path": path}]


def test_a_rank_worker_entry_whose_digest_is_not_the_head_bytes_fails(repo: GeneratedRepo) -> None:
    def change(files: dict[str, bytes]) -> None:
        document = json.loads(files[MAP])
        document["roles"]["rank"][_WORKER]["sha256"] = "0" * 64
        files[MAP] = json.dumps(document).encode()

    _fails(_item_6(repo, change), "bounded_entry_digest")
