"""Prove the probe-receipt module: tool file set and digest, writer, reader and ``ledger``'s final checks (W2-SUPP-1
and W2-SUPP-2B, reconciled in W2-SUPP-12; W2 supplement spec, "Probe", Receipt and What ``ledger`` requires; rulings
R7 and F3).

Two kinds of generated receipt are used. Part one builds receipts from generated commitments (``_document``); part
two from ``ReplacementWorld.receipt`` for the world's current drafts and nine retained cohort rows, whose default
history is set A in two rounds (round 1 infeasible on one draft) and set B in one. The writer's own receipt from a
full ``probe`` run is checked in the probe's unit test. The tool digest is exercised on generated copies under
``tmp_path``. Every reader rule refuses ``w2_replacement:probe_receipt``. Each generated draft owns its slot's six
planned routes under allocation v2 (``planned_routes``); ``check_finals`` requires exactly those (prompter ruling (b),
W2-SUPP-3).

CLOE-RC010-W5REC-INV3 moved the final-receipt, ``check_finals`` and custody-root read tests, unchanged, to
``retrieval_evaluation_w2_replacement_receipt_finals.unit.test.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import shutil
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import canon, sha
from common_lore_index_test_support.w2_replacement_world import planned_routes, record_census
import retrieval_evaluation_w2_bounded_cli as bounded_cli
import retrieval_evaluation_w2_cell_record as cell_record
import retrieval_evaluation_scope as scope
import retrieval_evaluation_w2_query_paths as query_paths
import retrieval_evaluation_w2_replacement_pool as pool
import retrieval_evaluation_w2_replacement_probe_inputs as probe_inputs
import retrieval_evaluation_w2_replacement_receipt as receipts
import retrieval_evaluation_w2_selection as selection
import retrieval_supplement_primitives as primitives
from retrieval_supplement_primitives import SupplementError, canonical_bytes

CODE = "w2_replacement:probe_receipt"
KEPT = [f"{index:02x}" * 32 for index in range(1, 10)]
DRAFTS = {"A": ["a1" * 32, "a4" * 32, "aa" * 32], "B": ["b1" * 32, "b4" * 32, "ba" * 32]}
TOOL = "sha256:" + "7" * 64


def _canon(value: Any) -> bytes:
    return canonical_bytes(value, ascii_only=True)


def _refused(action: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
    with pytest.raises(SupplementError) as raised:
        action(*args, **kwargs)
    assert str(raised.value) == CODE


def _document(label: str = "A", round_number: int = 1, verdicts: tuple[str, ...] = ("feasible",) * 3,
              **override: Any) -> dict[str, Any]:
    feasible = all(verdict == "feasible" for verdict in verdicts)
    return {"schema": receipts.RECEIPT_SCHEMA, "set": label, "round": round_number, "probe_tool_sha256": TOOL,
            "allocation_sha256": selection.APPROVED_ALLOCATION_SHA256, "census": record_census(feasible=feasible),
            "verdict": "feasible" if feasible else "infeasible", "cohort": list(KEPT),
            "drafts": [{"slot": slot, "commitment": commitment, "verdict": verdict, "routes": planned_routes(slot)}
                       for slot, commitment, verdict in zip((1, 4, 10), DRAFTS[label], verdicts, strict=True)],
            **override}


def _raw(label: str = "A", round_number: int = 1, **override: Any) -> bytes:
    return _canon(_document(label, round_number, **override))


def _read(raw: bytes, label: str = "A", round_number: int = 1) -> dict[str, Any]:
    return receipts.read_receipt(receipts.receipt_name(label, round_number), raw)


@pytest.fixture
def tool(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(receipts, "probe_tool_sha256", lambda directory=receipts.TOOLS: TOOL)


# --- literal copies --------------------------------------------------------------------------------------------------


def test_the_literal_vocabularies_are_their_sources() -> None:
    assert receipts.SETS == probe_inputs.SETS == pool.SETS
    assert receipts.REPLACED_SLOTS == probe_inputs.REPLACED_SLOTS == pool.REPLACED_SLOTS
    assert receipts.COHORT_SLOTS == tuple(slot for slot in selection.SLOTS if slot not in receipts.REPLACED_SLOTS)
    assert receipts.VERDICTS == (probe_inputs.FEASIBLE, *probe_inputs.FAILURE_STATUSES)
    assert receipts.GOLD_REACHABILITY == f"{probe_inputs.GOLD_REACHABILITY}:"
    assert receipts.QUERY_PATHS == tuple(path for path in query_paths.QUERY_PATHS if path != query_paths.NOT_APPLICABLE)
    arm_paths = {path for paths in cell_record.PATHS_BY_ARM.values() for path in paths} - {query_paths.NOT_APPLICABLE}
    assert arm_paths == set(receipts.QUERY_PATHS)
    assert receipts.ARMS == scope.W3_DEFAULT_ARMS == tuple(cell_record.PATHS_BY_ARM)
    assert receipts.DRAFT_FIELDS == ("slot", "commitment", "verdict", "routes")
    assert receipts.ROUTE_FIELDS == ("index", "arm", "planned_floor")


def test_the_verdict_vocabulary_is_the_probes() -> None:
    for verdict in ("feasible", "pinned_mismatch", "not_completed", "unplanned_floor_hit",
                    "gold_reachability:graph_observations", "gold_reachability:native_grep"):
        assert receipts.is_verdict(verdict)
    refused_verdicts: tuple[object, ...] = ("gold_reachability", "gold_reachability:not_applicable",
                                            "gold_reachability:other", "FEASIBLE", "infeasible", 1, None)
    for other in refused_verdicts:
        assert not receipts.is_verdict(other)


# --- tool file set ---------------------------------------------------------------------------------------------------


def test_the_tool_files_are_every_replacement_module_and_the_two_shared_modules_sorted_by_name() -> None:
    files = receipts.probe_tool_files()
    names = [Path(path).name for path in files]
    assert names == sorted(names) and len(set(names)) == len(names)
    assert {"retrieval_evaluation_w2_replacement.py", "retrieval_evaluation_w2_replacement_lint.py",
            "retrieval_evaluation_w2_replacement_pool.py", "retrieval_evaluation_w2_replacement_council.py",
            "retrieval_evaluation_w2_replacement_probe.py", "retrieval_evaluation_w2_replacement_probe_inputs.py",
            "retrieval_evaluation_w2_replacement_receipt.py", *receipts.SHARED_TOOL_FILES} <= set(names)
    assert set(names) == {path.name for path in receipts.TOOLS.glob(receipts.TOOL_GLOB)} | set(
        receipts.SHARED_TOOL_FILES)
    assert all(Path(path).parent == receipts.TOOLS for path in files)
    # ``compose`` holds the P1 pin ``BASE_SOURCE_ATTESTATION_SHA256``; it is outside the set, so P1 cannot move the
    # probe tool digest between S2/S3 and later steps (W2-SUPP-3).
    assert "retrieval_evaluation_w2_supplement_compose.py" not in names
    assert (receipts.TOOLS / "retrieval_evaluation_w2_supplement_compose.py").is_file()
    assert Path(bounded_cli.__file__).resolve() == receipts.TOOLS / "retrieval_evaluation_w2_bounded_cli.py"
    assert Path(primitives.__file__).resolve() == receipts.TOOLS / "retrieval_supplement_primitives.py"
    assert receipts.probe_tool_sha256() == bounded_cli.source_set_sha256(*files)
    assert receipts.probe_tool_sha256() == sha(canon({Path(name).name: sha(Path(name).read_bytes()) for name in files}))


def test_the_tool_digest_changes_with_any_listed_file_and_only_with_one(tmp_path: Path) -> None:
    for path in receipts.probe_tool_files():
        shutil.copyfile(path, tmp_path / Path(path).name)
    (tmp_path / "retrieval_evaluation_w2_other.py").write_text("generated unlisted module\n")
    before = receipts.probe_tool_sha256(tmp_path)
    assert before == receipts.probe_tool_sha256()
    (tmp_path / "retrieval_evaluation_w2_other.py").write_text("generated unlisted module, changed\n")
    assert receipts.probe_tool_sha256(tmp_path) == before
    for name in ("retrieval_evaluation_w2_replacement_receipt.py", "retrieval_evaluation_w2_replacement.py",
                 "retrieval_supplement_primitives.py"):
        target = tmp_path / name
        original = target.read_bytes()
        target.write_bytes(original + b"\n# generated change\n")
        assert receipts.probe_tool_sha256(tmp_path) != before
        target.write_bytes(original)
    (tmp_path / "retrieval_evaluation_w2_replacement_generated.py").write_text("generated new replacement module\n")
    assert receipts.probe_tool_sha256(tmp_path) != before


# --- writer and reader -----------------------------------------------------------------------------------------------


def test_the_writer_emits_canonical_bytes_the_reader_accepts(tool: None) -> None:
    rows = [{"slot": slot, "commitment": commitment, "class": "feasible", "routes": planned_routes(slot)}
            for slot, commitment in zip((1, 4, 10), DRAFTS["A"], strict=True)]
    arguments: dict[str, Any] = {"label": "A", "allocation_sha256": selection.APPROVED_ALLOCATION_SHA256,
                                 "census": record_census(), "verdict": "feasible", "cohort": KEPT, "rows": rows}
    raw = receipts.receipt_bytes(round_number=2, **arguments)
    assert raw == _raw(round_number=2)
    assert receipts.receipt_name("A", 2) == "probe-receipt-A-2.json"
    _refused(receipts.receipt_bytes, round_number=4, **arguments)
    _refused(receipts.receipt_bytes, round_number=1, **{**arguments, "verdict": "infeasible"})
    failing = [{**rows[0], "class": "pinned_mismatch"}, *rows[1:]]
    _refused(receipts.receipt_bytes, round_number=1, **{**arguments, "rows": failing})
    assert _read(receipts.receipt_bytes(round_number=1, **{**arguments, "rows": failing, "verdict": "infeasible",
                                                          "census": record_census(feasible=False)}))


def test_every_class_is_a_valid_verdict() -> None:
    verdicts = ("pinned_mismatch", "gold_reachability:graph_observations", "unplanned_floor_hit")
    assert [row["verdict"] for row in _read(_raw(verdicts=verdicts))["drafts"]] == list(verdicts)
    assert _read(_raw(verdicts=("not_completed", "feasible", "gold_reachability:native_grep")))


def test_a_round_infeasible_only_on_retained_rows_reads() -> None:
    document = _read(_raw(census=record_census(feasible=False), verdict="infeasible"))
    assert document["verdict"] == "infeasible" and {row["verdict"] for row in document["drafts"]} == {"feasible"}


@pytest.mark.parametrize(("counts", "feasible"), [
    ({}, True), ({"planned_feasible": 0}, False), ({"not_completed": 1}, False),
    ({"unplanned_floor_hits": 1}, False), ({"baseline_unreachable_gold": 1}, False),
    ({"nonbaseline_unreachable_gold": 3, "unattributed": 1, "unplanned_unreachable": 2}, True),
])
def test_the_record_verdict_is_step_4bs_function_of_the_census(counts: dict[str, Any], feasible: bool) -> None:
    census = record_census(**counts)
    assert receipts.record_feasible(census) is feasible
    verdict = "feasible" if feasible else "infeasible"
    assert _read(_raw(census=census, verdict=verdict))["verdict"] == verdict
    _refused(_read, _raw(census=census, verdict="infeasible" if feasible else "feasible"))


def _edit(path: tuple[Any, ...], value: Any) -> Callable[[dict[str, Any]], None]:
    def apply(document: dict[str, Any]) -> None:
        target = document
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return apply


def _drop(*path: str | int) -> Callable[[dict[str, Any]], None]:
    def apply(document: dict[str, Any]) -> None:
        target: Any = document
        for key in path[:-1]:
            target = target[key]
        target.pop(path[-1])

    return apply


@pytest.mark.parametrize("edit", [
    _drop("cohort"), _edit(("extra",), 1), _edit(("schema",), "generated-other-schema"), _edit(("set",), "C"),
    _edit(("round",), 0), _edit(("round",), 4), _edit(("round",), True), _edit(("round",), "1"),
    _edit(("probe_tool_sha256",), "7" * 64), _edit(("allocation_sha256",), "sha256:XYZ"),
    _edit(("cohort",), KEPT[:8]), _edit(("cohort",), [*KEPT[:8], KEPT[0]]), _edit(("cohort", 0), "AB" * 32),
    _edit(("cohort", 0), "sha256:" + KEPT[0]),
    _edit(("drafts",), []), _edit(("drafts", 0, "slot"), 2), _edit(("drafts", 0, "slot"), True),
    _edit(("drafts", 1, "verdict"), "pass"), _edit(("drafts", 1, "verdict"), "gold_reachability:"),
    _edit(("drafts", 1, "verdict"), "gold_reachability:Native Grep"), _edit(("drafts", 2, "commitment"), KEPT[0]),
    _edit(("drafts", 2, "commitment"), DRAFTS["A"][0]), _edit(("drafts", 0, "extra"), 1),
    _drop("census"), _drop("verdict"), _drop("census", "unattributed"), _edit(("census", "extra"), 0),
    _edit(("census", "routes"), 71), _edit(("census", "not_completed"), -1), _edit(("census", "unattributed"), True),
    _edit(("census", "unplanned_unreachable"), 1.0), _edit(("census",), []), _edit(("verdict",), "eligible"),
    _edit(("verdict",), "infeasible"),
    _drop("drafts", 0, "routes"), _edit(("drafts", 0, "routes"), {}), _edit(("drafts", 0, "routes", 0), []),
    _drop("drafts", 0, "routes", 0, "arm"), _edit(("drafts", 0, "routes", 0, "extra"), 1),
    _edit(("drafts", 0, "routes", 0, "index"), -1), _edit(("drafts", 0, "routes", 0, "index"), 72),
    _edit(("drafts", 0, "routes", 0, "index"), True), _edit(("drafts", 0, "routes", 0, "index"), 1),
    _edit(("drafts", 0, "routes", 0, "arm"), "other_arm"), _edit(("drafts", 0, "routes", 0, "planned_floor"), ""),
    _edit(("drafts", 0, "routes", 0, "planned_floor"), 1), _edit(("drafts", 1, "routes"), planned_routes(1)),
])
def test_a_malformed_receipt_refuses(edit: Callable[[dict[str, Any]], None]) -> None:
    document = _document()
    edit(document)
    _refused(_read, _canon(document))


def _route(index: int, arm: str) -> dict[str, Any]:
    return {"index": index, "arm": arm, "planned_floor": None}


@pytest.mark.parametrize("routes", [
    [_route(6, receipts.ARMS[0])],  # slot 2's first index, owned by no other draft
    [_route(0, receipts.ARMS[1])],  # slot 1's first index under the second arm
    [_route(0, receipts.ARMS[0]), _route(1, receipts.ARMS[0])],
    [_route(71, receipts.ARMS[5])],  # slot 12's last index
])
def test_a_slot_1_draft_owns_only_its_slots_indices_and_arms(routes: list[dict[str, Any]]) -> None:
    """W2-SUPP-4 hardening: each draft of slot s owns indices in [6(s - 1), 6s) only, with arm ``ARMS[k]``."""
    document = _document(census=record_census(feasible=False), verdict="infeasible",
                         verdicts=("not_completed", "feasible", "feasible"))
    document["drafts"][0]["routes"] = routes
    _refused(_read, _canon(document))


def test_a_draft_owning_a_subset_of_its_slots_routes_reads() -> None:
    document = _document(census=record_census(feasible=False), verdict="infeasible",
                         verdicts=("not_completed", "feasible", "feasible"))
    document["drafts"][1]["routes"] = [_route(19, receipts.ARMS[1]), _route(23, receipts.ARMS[5])]
    assert _read(_canon(document))["drafts"][1]["routes"] == document["drafts"][1]["routes"]


def test_a_feasible_record_with_a_failing_draft_refuses() -> None:
    _refused(_read, _raw(verdicts=("feasible", "pinned_mismatch", "feasible"), census=record_census(),
                         verdict="feasible"))


def test_non_canonical_or_non_json_bytes_or_a_wrong_name_refuse() -> None:
    raw = _raw()
    _refused(_read, raw + b"\n")
    _refused(_read, raw.replace(b",", b", ", 1))
    _refused(_read, b"[]")
    _refused(_read, b"{")
    for name in ("receipt-A-1.json", "probe-receipt-B-1.json", "probe-receipt-A-2.json", "probe-receipt-A-1.json.x",
                 None):
        _refused(receipts.read_receipt, name, raw)
