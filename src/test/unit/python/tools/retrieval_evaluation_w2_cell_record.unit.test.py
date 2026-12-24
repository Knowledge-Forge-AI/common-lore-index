"""Prove the light cell feasibility reader and binding v3's cross-binds with generated documents (W2-RERUN-4).

``retrieval_matched_fixture.generated_matched_v3`` is a binding v3 study over generated documents. Its feasible
record comes from ``w2_cell_record_fixture`` over the catalog's tasks, with the empty exclusions and a custody record
v2. Tests edit the record's rows and recompute its census and verdict from them, then re-pin the custody section, so
only the property under test is wrong. The reader's constants are copies; each one is pinned here to its source.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
from common_lore_index_test_support.retrieval_matched_fixture import GeneratedMatched, generated_matched_v3
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, LEGACY_ALLOCATION_PATH
import retrieval_evaluation_matched_binding as binding
import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cell_feasibility as feasibility
import retrieval_evaluation_w2_cell_probe as cell_probe
import retrieval_evaluation_w2_cell_record as cell_record
import retrieval_evaluation_w2_query_paths as query_paths
import retrieval_evaluation_w2_reachability as reachability
import retrieval_evaluation_w2_reselect as reselect
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json

TOOLS = Path(__file__).resolve().parents[5] / "tools"
Rows = list[dict[str, Any]]


def test_every_copied_constant_equals_its_source() -> None:
    assert cell_record.RECORD_SCHEMA == feasibility.RECORD_SCHEMA
    assert cell_record.EXCLUSIONS_SCHEMA == reselect.EXCLUSIONS_SCHEMA
    assert cell_record.ROUTE_FIELDS == feasibility.ROUTE_FIELDS
    assert cell_record.CENSUS_FIELDS == feasibility.CENSUS_FIELDS == custody.CELL_CENSUS_FIELDS
    assert cell_record.CELL_FIELDS == binding.CELL_FIELDS
    assert (cell_record.CLASSES, cell_record.REACHABLE) == (reachability.CLASSES, reachability.REACHABLE)
    assert set(cell_record.BASELINE_ARMS) == set(feasibility.BASELINE_ARMS)
    assert cell_record.PATHS_BY_ARM == query_paths.PATHS_BY_ARM
    assert cell_record.PROBES == (cell_probe.PROBE_NONCE, cell_probe.PROBE_DIRECT)
    assert (cell_record.EXCLUDED_REASONS, cell_record.INCOMPATIBLE_REASONS) == (
        reselect.EXCLUDED_REASONS, reselect.INCOMPATIBLE_REASONS)
    assert cell_record.REASONS == custody.EXCLUSION_REASONS
    assert cell_record.MAX_ITERATIONS == reselect.MAX_ITERATIONS
    assert cell_record.ALLOCATION_SHA256 == binding.APPROVED_ALLOCATION_SHA256
    assert custody.ARMS == W3_DEFAULT_ARMS


def test_the_reader_imports_no_step_4b_module() -> None:
    """``matched_binding`` imports this reader; step 4b's modules import the binding, so the reader must not."""
    code = (f"import json, sys; sys.path[:0] = [{str(TOOLS)!r}, {str(TOOLS.parent / 'src/main/python')!r}]; "
            "import retrieval_evaluation_w2_cell_record; "
            "print(json.dumps(sorted(name for name in sys.modules if name.startswith('retrieval_evaluation_'))))")
    loaded = json.loads(subprocess.run([sys.executable, "-I", "-c", code], check=True, capture_output=True,
                                       text=True).stdout)
    assert "retrieval_evaluation_w2_cell_record" in loaded
    assert not [name for name in loaded if name != "retrieval_evaluation_w2_cell_record"
                and name.startswith(("retrieval_evaluation_w2_", "retrieval_evaluation_matched_"))]


def _tasks(fixture: GeneratedMatched) -> tuple[EvaluationTask, ...]:
    return tuple(EvaluationTask.from_mapping(task) for task in strict_json(fixture.documents["catalog"])["tasks"])


def _reader(fixture: GeneratedMatched) -> dict[str, Any]:
    allocation = strict_json(fixture.documents["allocation"])
    tasks = _tasks(fixture)
    return {"allocation_raw": fixture.documents["allocation"], "planned": cells_fixture.planned_floors(allocation),
            "floor_keys": cells_fixture.floor_keys(allocation), "tasks": tasks}


def _rerecord(fixture: GeneratedMatched, edit: Callable[[Rows], None] | None = None, *,
              section: Callable[[dict[str, Any]], None] | None = None, **fields: Any) -> GeneratedMatched:
    """The fixture with its record's rows edited (census and verdict recomputed) and the custody section re-pinned."""
    record = strict_json(fixture.documents["cell_feasibility"])
    rows = record["routes"]
    if edit is not None:
        edit(rows)
    digests = {name: record[name] for name in cell_record.RECORD_FIELDS
               if name.endswith("_sha256") and name != "nonce_sha256"}
    raw = cells_fixture.record_bytes(rows, iteration=fields.pop("iteration", record["iteration"]), digests=digests,
                                     planned=cells_fixture.planned_census(strict_json(fixture.documents["allocation"])),
                                     **fields)
    stored = strict_json(fixture.documents["custody"])
    cells = stored["cell_feasibility"]
    cells.update(record_sha256=digest_bytes(raw), census=strict_json(raw)["census"])
    if section is not None:
        section(cells)
    documents = {**fixture.documents, "cell_feasibility": raw,
                 "custody": canonical_bytes(stored, ascii_only=True)}
    return replace(fixture, documents=documents)


def test_binding_v3_pins_ten_documents_and_returns_the_planned_cells() -> None:
    fixture = generated_matched_v3()
    pins = strict_json(fixture.binding)["documents"]
    assert strict_json(fixture.binding)["schema"] == binding.BINDING_V3_SCHEMA
    assert set(pins) == {*binding._DOCUMENTS, "cell_feasibility", "cell_exclusions"} and len(pins) == 10
    study = fixture.verify()
    assert study.record_cells is not None and len(study.record_cells) == 46
    assert set(study.record_cells) == set(study.memberships)
    record = cell_record.read_cell_feasibility(fixture.documents["cell_feasibility"], **_reader(fixture))
    assert (record.verdict, record.iteration, record.census["planned_feasible"]) == ("feasible", 1, 46)
    nine = {name: value for name, value in pins.items() if name != "cell_exclusions"}
    raw = canonical_bytes({"schema": binding.BINDING_V3_SCHEMA, "documents": nine}, ascii_only=True)
    with pytest.raises(ValueError, match="matched_documents:missing_fields"):
        binding.matched_document_pins(raw, digest_bytes(raw))


def _planned(rows: Rows) -> dict[str, Any]:
    return next(row for row in rows if row["planned_floor"] is not None and row["gold"])


def _set(field: str, value: object) -> Callable[[Rows], None]:
    return lambda rows: _planned(rows).update({field: value})


def _shared_owner(rows: Rows) -> None:
    for row in rows[6:12]:
        row["own"] = rows[0]["own"]


READER_DEFECTS: dict[str, Callable[[Rows], None]] = {
    "route_order": lambda rows: rows.insert(0, rows.pop(1)),
    "status": _set("cell_status", "pinned_mismatch"),
    "lookup_refused": lambda rows: _planned(rows).update(gold=["lookup_refused"] * len(_planned(rows)["gold"])),
    "gold_count": lambda rows: _planned(rows).update(gold=[*_planned(rows)["gold"], "match_overlap"]),
    "query_path": lambda rows: rows[0].update(query_path="fts_lexical"),
    "own_per_task": lambda rows: rows[1].update(own="generated-other-candidate"),
    "own_across_tasks": _shared_owner,
    "probe": _set("probe", "generated_probe"),
    "unknown_reason": lambda rows: rows[0].update(attribution={"excluded": ["generated"], "incompatible": []}),
    "three_member_native": lambda rows: rows[0].update(attribution={"excluded": [], "incompatible": [
        {"members": ["a", "b", "c"], "reason": "native_surface"}]}),
    "unsorted_members": lambda rows: rows[0].update(attribution={"excluded": [], "incompatible": [
        {"members": ["b", "a"], "reason": "unattributed"}]}),
}


@pytest.mark.parametrize(("path", "census"), [(LEGACY_ALLOCATION_PATH, 45), (ALLOCATION_PATH, 46)])
def test_each_pinned_allocation_states_the_census_its_planned_cases_hold(path: Path, census: int) -> None:
    """The targets' ``planned_distinct_positives`` (the reader's census) equal the ``planned_cases`` memberships."""
    allocation = strict_json(path.read_bytes())
    assert sum(target["planned_distinct_positives"] for target in allocation["targets"]) == census
    assert cells_fixture.planned_census(allocation) == census


def test_the_census_binds_to_the_pinned_allocation_not_to_the_record() -> None:
    """Only allocation v2's bytes are read, and ``planned`` must hold exactly their census (ADR 0243)."""
    fixture = generated_matched_v3()
    reader = _reader(fixture)
    raw = fixture.documents["cell_feasibility"]
    assert cell_record.allocation_census(ALLOCATION_PATH.read_bytes()) == 46
    legacy = LEGACY_ALLOCATION_PATH.read_bytes()
    with pytest.raises(ValueError, match="^w2_cell_record:other$"):
        cell_record.allocation_census(legacy, "w2_cell_record:other")
    # Allocation v1 with its own consistent planned floors (45) is refused by digest; so are unpinned bytes.
    legacy_planned = cells_fixture.planned_floors(strict_json(legacy))
    assert sum(map(len, legacy_planned)) == 45
    unpinned = ALLOCATION_PATH.read_bytes() + b"\n"
    for allocation_raw, planned in ((legacy, legacy_planned), (unpinned, reader["planned"])):
        with pytest.raises(ValueError, match="^w2_seal:cell_feasibility$"):
            cell_record.read_cell_feasibility(raw, **{**reader, "allocation_raw": allocation_raw, "planned": planned},
                                              code="w2_seal:cell_feasibility")
    # A planned list one membership short of the allocation's census is refused before any row is read.
    short = [dict(item) for item in reader["planned"]]
    short[next(index for index, item in enumerate(short) if item)].popitem()
    with pytest.raises(ValueError, match="^w2_cell_record$"):
        cell_record.read_cell_feasibility(raw, **{**reader, "planned": short})


@pytest.mark.parametrize("defect", sorted(READER_DEFECTS))
def test_the_reader_refuses_rows_inconsistent_with_their_own_record(defect: str) -> None:
    fixture = generated_matched_v3()
    raw = _rerecord(fixture, READER_DEFECTS[defect]).documents["cell_feasibility"]
    with pytest.raises(ValueError, match="^w2_cell_record$"):
        cell_record.read_cell_feasibility(raw, **_reader(fixture))


@pytest.mark.parametrize("fields", [
    {"census": {**dict.fromkeys(cell_record.CENSUS_FIELDS, 0), "routes": 72, "planned": 46, "planned_feasible": 46}},
    {"verdict": "infeasible"}, {"iteration": 5}, {"schema": "cloe-w2-matched-cell-feasibility-v2"},
    {"selection_sha256": "sha256:generated"},
])
def test_the_reader_refuses_a_claimed_census_verdict_or_header_it_cannot_recompute(fields: dict[str, Any]) -> None:
    fixture = generated_matched_v3()
    stored = strict_json(fixture.documents["cell_feasibility"])
    if "census" in fields:
        fields = {"census": {**fields["census"], "unplanned_unreachable": 0,
                             "unattributed": stored["census"]["unattributed"] + 1}}
    raw = canonical_bytes({**stored, **fields}, ascii_only=True)
    with pytest.raises(ValueError, match="^w2_cell_record$"):
        cell_record.read_cell_feasibility(raw, **_reader(fixture))
    with pytest.raises(ValueError, match="^w2_cell_record$"):
        cell_record.read_cell_feasibility(fixture.documents["cell_feasibility"] + b"\n", **_reader(fixture))


def test_a_feasible_record_carries_no_attribution() -> None:
    fixture = generated_matched_v3()
    edit = READER_DEFECTS["unsorted_members"]

    def attributed(rows: Rows) -> None:
        edit(rows)
        rows[0]["attribution"]["incompatible"][0]["members"] = ["a", "b"]

    raw = _rerecord(fixture, attributed).documents["cell_feasibility"]
    assert strict_json(raw)["verdict"] == "feasible"
    with pytest.raises(ValueError, match="^w2_cell_record$"):
        cell_record.read_cell_feasibility(raw, **_reader(fixture))


def _infeasible(rows: Rows) -> None:
    row = _planned(rows)
    row.update(cell_status="not_completed", execution_state="failed",
               attribution={"excluded": ["not_completed"], "incompatible": []})


def _attributed(excluded: list[str], sets: list[tuple[list[str], str]], *, contributors: list[str] | None = None,
                row: Callable[[Rows], dict[str, Any]] = _planned) -> Callable[[Rows], None]:
    """An infeasible record (``_infeasible``) whose ``row`` carries the given attribution; ``"own"`` names its own."""
    def edit(rows: Rows) -> None:
        _infeasible(rows)
        target = row(rows)
        own = target["own"]

        def names(values: list[str]) -> list[str]:
            return sorted(own if value == "own" else value for value in values)

        target["contributors"] = names(contributors or ["own"])
        target["attribution"] = {"excluded": excluded, "incompatible": [
            {"members": names(members), "reason": reason} for members, reason in sorted(sets)]}
    return edit


def _clean(rows: Rows) -> dict[str, Any]:
    return next(row for row in rows if row["cell_status"] == "pinned_match")


def _nonbaseline_miss(rows: Rows) -> dict[str, Any]:
    row = next(row for row in rows if row["planned_floor"] is not None and row["gold"]
               and row["arm"] not in cell_record.BASELINE_ARMS and row["cell_status"] == "pinned_match")
    row["gold"] = ["not_returnable"] * len(row["gold"])
    return row


def _baseline_miss(rows: Rows) -> dict[str, Any]:
    row = next(row for row in rows if row["planned_floor"] is not None and row["gold"]
               and row["arm"] in cell_record.BASELINE_ARMS and row["cell_status"] == "pinned_match")
    row["gold"] = ["path_absent"] * len(row["gold"])
    return row


MISATTRIBUTIONS: dict[str, Callable[[Rows], None]] = {
    "reason_is_not_the_status": _attributed(["pinned_mismatch"], []),
    "gold_without_a_miss": _attributed(["gold_reachability"], [], row=_clean),
    "gold_on_a_nonbaseline_arm": _attributed(["gold_reachability"], [], row=_nonbaseline_miss),
    "set_on_a_clean_route": _attributed([], [(["generated-a", "generated-b"], "unattributed")],
                                        contributors=["generated-a", "generated-b"], row=_clean),
    "set_beside_its_own_exclusion": _attributed(["not_completed"], [(["own", "generated-c"], "native_surface")],
                                                contributors=["own", "generated-c"]),
    "pair_without_own": _attributed([], [(["generated-c", "generated-d"], "native_surface")],
                                    contributors=["generated-c", "generated-d"]),
    "pair_outside_the_contributors": _attributed([], [(["own", "generated-c"], "native_surface")]),
    "unattributed_short_of_the_contributors": _attributed(
        [], [(["generated-c", "generated-d"], "unattributed")],
        contributors=["own", "generated-c", "generated-d"]),
}


@pytest.mark.parametrize("case", sorted(MISATTRIBUTIONS))
def test_the_reader_refuses_attribution_its_route_cannot_derive(case: str) -> None:
    """A prior record's attribution decides ``excluded_by_arm``, so it must follow from the route that carries it."""
    fixture = generated_matched_v3()
    raw = _rerecord(fixture, MISATTRIBUTIONS[case]).documents["cell_feasibility"]
    assert strict_json(raw)["verdict"] == "infeasible"
    with pytest.raises(ValueError, match="^w2_cell_record$"):
        cell_record.read_cell_feasibility(raw, **_reader(fixture))


@pytest.mark.parametrize("edit", [
    _attributed(["not_completed"], []),
    _attributed([], [(["own", "generated-c"], "native_surface")], contributors=["generated-c"]),
    _attributed([], [(["generated-c", "generated-d", "own"], "unattributed")],
                contributors=["own", "generated-c", "generated-d"]),
    _attributed(["gold_reachability"], [], row=_baseline_miss),
], ids=["own_failure", "single_contributor_pair", "unattributed_whole_set", "baseline_gold"])
def test_the_reader_accepts_attribution_decision_2_derives(edit: Callable[[Rows], None]) -> None:
    fixture = generated_matched_v3()
    raw = _rerecord(fixture, edit).documents["cell_feasibility"]
    assert cell_record.read_cell_feasibility(raw, **_reader(fixture)).verdict == "infeasible"


def _by_arm(reason: str, *arms: str) -> Callable[[dict[str, Any]], None]:
    def section(cells: dict[str, Any]) -> None:
        for arm in arms:
            cells["excluded_by_arm"][arm][reason] = 1
    return section


@pytest.mark.parametrize(("case", "error"), [
    ("infeasible", "w2_cell_record:verdict"),
    ("other_catalog", "w2_cell_record:binding"),
    ("other_selection", "w2_cell_record:binding"),
    ("other_destinations", "w2_cell_record:binding"),
    ("record_iteration", "w2_cell_record:binding"),
    ("custody_iterations", "w2_cell_record:binding"),
    ("custody_census", "w2_cell_record:census"),
    ("by_arm_without_rows", "w2_cell_record:excluded_by_arm"),
    ("record_pin", "matched_custody:cell_pins"),
    ("eligible_after", "matched_custody:eligible_after_exclusions:out_of_range"),
])
def test_binding_v3_refuses_a_record_not_bound_to_the_study(case: str, error: str) -> None:
    fixture = generated_matched_v3()
    other = digest_bytes(f"generated other {case}".encode())
    census = strict_json(fixture.documents["cell_feasibility"])["census"]
    variant = {
        "infeasible": lambda: _rerecord(fixture, _infeasible),
        "other_catalog": lambda: _rerecord(fixture, catalog_sha256=other),
        "other_selection": lambda: _rerecord(fixture, selection_sha256=other),
        "other_destinations": lambda: _rerecord(fixture, destinations_sha256=other),
        "record_iteration": lambda: _rerecord(fixture, iteration=2),
        "custody_iterations": lambda: _rerecord(fixture, section=lambda cells: cells.update(iterations=2)),
        "custody_census": lambda: _rerecord(fixture, section=lambda cells: cells.update(
            census={**census, "unplanned_unreachable": 1})),
        "by_arm_without_rows": lambda: _rerecord(fixture, section=_by_arm("pinned_mismatch", W3_DEFAULT_ARMS[0])),
        "record_pin": lambda: _rerecord(fixture, section=lambda cells: cells.update(record_sha256=other)),
        "eligible_after": lambda: _rerecord(fixture, section=lambda cells: cells.update(eligible_after_exclusions=11)),
    }[case]()
    with pytest.raises(ValueError, match=f"^{error}$"):
        variant.verify()


def test_the_excluded_by_arm_bounds_follow_the_bound_exclusions_rows() -> None:
    """Each arm's count is at most the rows with that reason, and the sum over arms is at least that."""
    rows = [{"commitment": "generated-a", "reason": "pinned_mismatch", "iteration": 1},
            {"commitment": "generated-b", "reason": "pinned_mismatch", "iteration": 1}]
    raw = canonical_bytes({"schema": cell_record.EXCLUSIONS_SCHEMA, "previous_sha256": digest_bytes(
        reselect.EMPTY_EXCLUSIONS), "iterations": 1, "excluded": rows, "incompatible": []}, ascii_only=True)
    assert cell_record.exclusion_reasons(raw) == (1, {"pinned_mismatch": 2})
    four = canonical_bytes({**strict_json(raw), "iterations": 4}, ascii_only=True)
    with pytest.raises(ValueError, match="^w2_cell_record:exclusions$"):
        cell_record.exclusion_reasons(four)
    fixture = generated_matched_v3()
    allocation = strict_json(fixture.documents["allocation"])
    record = strict_json(fixture.documents["cell_feasibility"])
    stored = strict_json(fixture.documents["custody"])
    tasks = _tasks(fixture)
    members = {(task.task_id, arm): floor for task, planned in zip(tasks, cells_fixture.planned_floors(allocation),
                                                                   strict=True) for arm, floor in planned.items()}
    record_digests = {**{name: record[name] for name in ("selection_sha256", "catalog_sha256", "destinations_sha256",
                                                         "exposure_sha256")}, "prior_exclusions_sha256": digest_bytes(raw)}
    record_raw = cells_fixture.record_bytes(record["routes"], iteration=2, digests=record_digests,
                                            planned=cells_fixture.planned_census(allocation))
    pins = {"catalog": record["catalog_sha256"], "exposure": record["exposure_sha256"],
            "cell_exclusions": digest_bytes(raw)}
    for counts, accepted in (((1, 1), True), ((2, 0), True), ((1, 0), False), ((3, 0), False), ((2, 1), True)):
        stored["cell_feasibility"].update(iterations=2, excluded_by_arm={
            **cells_fixture.empty_by_arm(),
            W3_DEFAULT_ARMS[0]: {**dict.fromkeys(cell_record.REASONS, 0), "pinned_mismatch": counts[0]},
            W3_DEFAULT_ARMS[1]: {**dict.fromkeys(cell_record.REASONS, 0), "pinned_mismatch": counts[1]}})

        def bind() -> cell_record.CellRecord:
            return cell_record.bind_record(
                record_raw, raw, allocation_raw=fixture.documents["allocation"], tasks=tasks, memberships=members,
                floor_keys=cells_fixture.floor_keys(allocation), pins=pins, destinations_sha256=record["destinations_sha256"], custody=stored)

        if accepted:
            assert bind().iteration == 2
        else:
            with pytest.raises(ValueError, match="^w2_cell_record:excluded_by_arm$"):
                bind()
