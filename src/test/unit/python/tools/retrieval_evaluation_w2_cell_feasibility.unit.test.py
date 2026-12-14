"""W2-RERUN-3 cell feasibility record and attribution over a generated cohort, without a database.

The probe rows are synthetic ``cell_probe.CellProbe`` rows over the generated ``CohortWorld`` catalog, returnability
is stubbed at ``route_reach.reach_route`` and the query path at ``query_paths.query_path`` (W2-RERUN-4, prompter
ruling 1: ``reachability.reach`` is exposure-only and must not be called), and the native view is a generated
``MaterializedNativeView``. Exclusions
shape, stickiness, the overlay and the iteration rule are proven by
``retrieval_evaluation_w2_cell_exclusions.unit.test.py``. Every input here is generated.
"""

from __future__ import annotations

from itertools import product
import json
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.retrieval.query_contracts import MatchSurface
from common_lore_index_test_support.w2_cohort_world import CRITERIA_PATH, CohortWorld
from common_lore_index_test_support.w2_council_intake_world import refused, sha
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, SECRET_MARKERS
import retrieval_evaluation_matched_binding as binding
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_scope import W3_DEFAULT_ARMS, source_path_matches_prefix
from retrieval_evaluation_views import MaterializedNativeView
import retrieval_evaluation_w2_cell_feasibility as feasibility
import retrieval_evaluation_w2_cell_probe as cell_probe
import retrieval_evaluation_w2_cell_record as cell_record
from retrieval_evaluation_w2_closure import W2_ENTRIES
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_query_paths as query_paths
import retrieval_evaluation_w2_reachability as reachability
import retrieval_evaluation_w2_route_reach as route_reach
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
import retrieval_evaluation_w2_selection as selection

ALLOCATION_RAW = ALLOCATION_PATH.read_bytes()
CRITERIA_RAW = CRITERIA_PATH.read_bytes()
CELLS = {item["id"]: item["cell"] for item in json.loads(ALLOCATION_RAW)["targets"]}
PINNED = {floor: cell["match_surface"] for floor, cell in CELLS.items()}
NATIVE = "native_tools_baseline"
FTS = "postgres_native_fts:postgresql"
PROJECTION = "captured_projection_reference:sqlite"
GRAPH = "current_graph_baseline:sqlite"
NATIVE_05 = "QUAL-V2-NATIVE_TOOLS_BASELINE-05"
PATHS = {arm: query_paths.PATHS_BY_ARM[arm][0] for arm in W3_DEFAULT_ARMS}
CAPTURED, METADATA = MatchSurface.CAPTURED_TEXT, MatchSurface.STORED_METADATA
# The allocation's membership census (46 under allocation v2, ADR 0243).
PLANNED = sum(item["planned_distinct_positives"] for item in json.loads(ALLOCATION_RAW)["targets"])
# Slot 10 (index 9, generation 2) is the metadata_substring slot: graph-04 x2 and NATIVE-05 planned, projection and
# FTS unplanned. Under allocation v2 slot 1 is body_literal (ADR 0243).
SLOT_10 = 9


@pytest.fixture
def world(tmp_path: Path, monkeypatch: Any) -> SimpleNamespace:
    (tmp_path / "world").mkdir()
    built = CohortWorld(tmp_path.resolve() / "world")
    built.pin(monkeypatch)
    chained = cohort.chain(built.catalog_documents())
    documents = built.documents
    return SimpleNamespace(tasks=chained.tasks, catalog=chained.catalog, selection=documents["selection"],
                           inventory=documents["inventory"], rows=selection.inventory_rows(documents["inventory"]),
                           selected=json.loads(documents["selection"])["selected"])


def _probe(world: SimpleNamespace, tasks: Any, overrides: dict[tuple[int, str], dict[str, Any]]) -> Any:
    """Every planned route at its pinned cell, every unplanned route clear; ``overrides`` keyed (task index, arm)."""
    _, _, members = binding._allocation(ALLOCATION_RAW, json.loads(CRITERIA_RAW), sha(CRITERIA_RAW), tasks)
    routes = []
    for (index, task), arm in product(enumerate(tasks), W3_DEFAULT_ARMS):
        floor = members.get((task.task_id, arm))
        cell = dict(CELLS[floor]) if floor else {**dict.fromkeys(binding.CELL_FIELDS, "generated_unplanned"),
                                                 "arm_id": arm, "fallback": None}
        routes.append({"task_id": task.task_id, "arm": arm, "generation": task.generation, "planned_floor": floor,
                       "probe": "nonce", "execution_state": "completed", "observed_cell": cell,
                       "cell_status": "pinned_match" if floor else "unplanned_clear", **overrides.get((index, arm), {})})
    return cell_probe.CellProbe(sha(world.catalog), sha(b"generated destinations"), sha(b"generated nonce"),
                                tuple(routes))


def _assess(world: SimpleNamespace, monkeypatch: Any, *, overrides: dict[tuple[int, str], dict[str, Any]] | None = None,
            classes: dict[tuple[int, str], str] | None = None, tasks: Any = None,
            views: dict[int, MaterializedNativeView] | None = None) -> feasibility.Assessment:
    tasks = tuple(tasks or world.tasks)
    by_id = {(task.task_id, arm): cls for (index, arm), cls in (classes or {}).items() for task in [tasks[index]]}

    _stub_returnability(monkeypatch, lambda task_id, arm: by_id.get((task_id, arm), "match_overlap"))
    setup: Any = SimpleNamespace(native_stores={generation: SimpleNamespace(view=view)
                                                for generation, view in (views or {}).items()})
    return feasibility.assemble(probe=_probe(world, tasks, overrides or {}), setup=setup, tasks=tasks, rows=world.rows,
                                selected=world.selected, pinned_surfaces=PINNED, consumed_raw=EMPTY_EXCLUSIONS,
                                iteration=1, selection_sha256=sha(world.selection),
                                exposure_sha256=sha(b"generated exposure"), planned=PLANNED)


def _read(world: SimpleNamespace, raw: bytes) -> cell_record.CellRecord:
    keys, _, members = binding._allocation(ALLOCATION_RAW, json.loads(CRITERIA_RAW), sha(CRITERIA_RAW), world.tasks)
    return cell_record.read_cell_feasibility(raw, allocation_raw=ALLOCATION_RAW,
                                             planned=cell_record.planned_by_index(world.tasks, members),
                                             floor_keys=keys, tasks=world.tasks)


def _stub_returnability(monkeypatch: Any, cls: Any) -> None:
    """``reach_route`` answers ``cls(task_id, arm)`` per gold on the arm's stub path; ``reach`` must never run."""
    def query_path(setup: Any, route: query_paths.RouteDescriptor) -> str:
        assert type(route) is query_paths.RouteDescriptor
        return PATHS[route.arm]

    def reach_route(setup: Any, arm: str, path: str, golds: reachability.GoldLocatorSet) -> tuple[Any, ...]:
        assert type(golds) is reachability.GoldLocatorSet and path == PATHS[arm]
        return tuple(SimpleNamespace(reach_class=cls(golds.task_id, arm)) for _ in golds.golds)

    def reach(*_: Any) -> Any:
        raise AssertionError("reach() is exposure-only and is not an eligibility test")

    monkeypatch.setattr(query_paths, "query_path", query_path)
    monkeypatch.setattr(route_reach, "reach_route", reach_route)
    monkeypatch.setattr(reachability, "reach", reach)


def _exclusions(result: feasibility.Assessment) -> tuple[set[tuple[str, str]], set[tuple[tuple[str, ...], str]]]:
    assert result.exclusions is not None
    document = json.loads(result.exclusions)
    return ({(row["commitment"], row["reason"]) for row in document["excluded"]},
            {(tuple(row["members"]), row["reason"]) for row in document["incompatible"]})


def _path(world: SimpleNamespace, slot: int, alias: str = "companion") -> str:
    record = next(row for row in world.rows[world.selected[slot - 1]]["source_records"] if row["binding"] == alias)
    return str(record["relative_path"])


def _view(files: dict[tuple[str, str], MatchSurface]) -> MaterializedNativeView:
    paths = [f"{alias}/{relative}" for alias, relative in files]
    return MaterializedNativeView(Path("/generated-view"), tuple(paths),
                                  {f"{alias}/{relative}": (binding_id_for_alias(alias), relative)
                                   for alias, relative in files},
                                  {f"{alias}/{relative}": surface for (alias, relative), surface in files.items()}, {})


def _native_mismatch() -> dict[tuple[int, str], dict[str, Any]]:
    observed = {**CELLS[NATIVE_05], "match_surface": "captured_text", "effective_mode": "literal_captured_text"}
    return {(SLOT_10, NATIVE): {"cell_status": "pinned_mismatch", "observed_cell": observed}}


def test_a_clean_probe_is_feasible_and_writes_no_exclusions(world: SimpleNamespace, monkeypatch: Any) -> None:
    result = _assess(world, monkeypatch)
    assert result.verdict == "feasible" and result.exclusions is None
    assert result.cell_exclusions_sha256 == sha(EMPTY_EXCLUSIONS)
    assert result.census == {"routes": 72, "planned": 46, "planned_feasible": 46, "not_completed": 0,
                             "unplanned_floor_hits": 0, "baseline_unreachable_gold": 0,
                             "nonbaseline_unreachable_gold": 0, "unattributed": 0, "unplanned_unreachable": 0}
    record = json.loads(result.record)
    assert result.record == json.dumps(record, sort_keys=True, separators=(",", ":")).encode("ascii")
    assert result.cell_feasibility_sha256 == sha(result.record)
    assert set(record) == set(cell_record.RECORD_FIELDS) == {
        "schema", "iteration", "selection_sha256", "catalog_sha256", "destinations_sha256", "exposure_sha256",
        "prior_exclusions_sha256", "nonce_sha256", "routes", "census", "verdict"}
    assert _read(world, result.record).census == result.census
    assert (record["schema"], record["iteration"], record["verdict"]) == (feasibility.RECORD_SCHEMA, 1, "feasible")
    assert record["prior_exclusions_sha256"] == sha(EMPTY_EXCLUSIONS)
    assert record["selection_sha256"] == sha(world.selection) and record["catalog_sha256"] == sha(world.catalog)
    routes = record["routes"]
    assert [(row["task_id"], row["arm"]) for row in routes] == [(task.task_id, arm) for task, arm
                                                                in product(world.tasks, W3_DEFAULT_ARMS)]
    assert all(set(row) == set(feasibility.ROUTE_FIELDS) for row in routes)
    assert [row["own"] for row in routes] == [own for own in world.selected for _ in W3_DEFAULT_ARMS]
    assert all(row["gold"] is None for row in routes if row["planned_floor"] is None)
    assert all(row["query_path"] == PATHS[row["arm"]] for row in routes)
    assert all(row["attribution"] == {"excluded": [], "incompatible": []} for row in routes)
    planned = [row for row in routes if row["planned_floor"] is not None]
    assert all(row["gold"] == ["match_overlap"] for row in planned)
    by_slot = {index + 1: [row for row in routes if row["task_id"] == task.task_id]
               for index, task in enumerate(world.tasks)}
    assert all(row["contributors"] == sorted(world.selected) for row in by_slot[1])
    assert world.tasks[10].selected_bindings == ("feeds",) and world.tasks[10].generation == 1
    assert all(row["contributors"] == [world.selected[10]] for row in by_slot[11])


@pytest.mark.parametrize("captured,excluded,pairs", [
    ((10,), {(10, "pinned_mismatch")}, set()),
    ((2,), set(), {(10, 2)}),
    ((2, 3), set(), {(10, 2), (10, 3)}),
])
def test_native_surface_failures_follow_the_causal_contributors(world: SimpleNamespace, monkeypatch: Any,
                                                                 captured: tuple[int, ...],
                                                                 excluded: set[tuple[int, str]],
                                                                 pairs: set[tuple[int, int]]) -> None:
    files = {("companion", _path(world, slot)): CAPTURED if slot in captured else METADATA for slot in (10, 2, 3, 4)}
    files["core", _path(world, 5, "core")] = METADATA
    result = _assess(world, monkeypatch, overrides=_native_mismatch(), views={2: _view(files)})
    assert result.verdict == "infeasible"
    found, sets = _exclusions(result)
    assert found == {(world.selected[slot - 1], reason) for slot, reason in excluded}
    assert sets == {(tuple(sorted((world.selected[left - 1], world.selected[right - 1]))), "native_surface")
                    for left, right in pairs}
    metadata_only = {world.selected[slot - 1] for slot in (10, 2, 3, 4, 5) if slot not in captured} - {
        world.selected[SLOT_10]}
    assert not any(metadata_only & set(members) for members, _ in sets)
    # The binding's light reader accepts what the writer recorded and recomputes the same census.
    assert (_read(world, result.record).census, _read(world, result.record).verdict) == (result.census, "infeasible")


@pytest.mark.parametrize("files", [
    {("companion", "fixture/c00/companion.txt"): METADATA},
    {("feeds", "fixture/c00/feeds.txt"): CAPTURED},
    {},
])
def test_a_native_surface_failure_without_a_causal_contributor_makes_no_progress(
        world: SimpleNamespace, monkeypatch: Any, files: dict[tuple[str, str], MatchSurface]) -> None:
    # Only metadata in scope, a captured file outside the task's bindings, or an empty scope: no causal contributor,
    # so the literal rule records no pair, and an infeasible record that adds nothing refuses.
    refused("w2_cell_exclusions:no_progress",
            lambda: _assess(world, monkeypatch, overrides=_native_mismatch(), views={2: _view(files)}))


def test_other_failures_with_several_contributors_record_one_unattributed_set(world: SimpleNamespace,
                                                                             monkeypatch: Any) -> None:
    overrides = {(1, PROJECTION): {"cell_status": "pinned_mismatch"}, (2, NATIVE): {"cell_status": "not_completed",
                                                                                     "execution_state": "failed"},
                 (SLOT_10, FTS): {"cell_status": "unplanned_floor_hit"}}
    result = _assess(world, monkeypatch, overrides=overrides,
                     classes={(3, GRAPH): "path_absent", (4, PROJECTION): "path_no_overlap"})
    assert result.verdict == "infeasible"
    assert result.census == {"routes": 72, "planned": 46, "planned_feasible": 44, "not_completed": 1,
                             "unplanned_floor_hits": 1, "baseline_unreachable_gold": 1,
                             "nonbaseline_unreachable_gold": 1, "unattributed": 1, "unplanned_unreachable": 0}
    found, sets = _exclusions(result)
    assert found == {(world.selected[3], "gold_reachability")}
    assert sets == {(tuple(sorted(world.selected)), "unattributed")}
    # Each route records what it derived, so the seal can count ``excluded_by_arm`` exactly.
    derived = {(row["task_id"], row["arm"]): row["attribution"] for row in json.loads(result.record)["routes"]
               if row["attribution"] != {"excluded": [], "incompatible": []}}
    unattributed = {"excluded": [], "incompatible": [{"members": sorted(world.selected), "reason": "unattributed"}]}
    assert derived == {(world.tasks[1].task_id, PROJECTION): unattributed, (world.tasks[2].task_id, NATIVE): unattributed,
                       (world.tasks[SLOT_10].task_id, FTS): unattributed,
                       (world.tasks[3].task_id, GRAPH): {"excluded": ["gold_reachability"], "incompatible": []}}
    document = json.loads(result.exclusions or b"")
    assert document["iterations"] == 1 and document["previous_sha256"] == sha(EMPTY_EXCLUSIONS)
    assert result.cell_exclusions_sha256 == sha(result.exclusions or b"")
    for raw in (result.record, result.exclusions or b""):
        assert b"fixture/" not in raw and b"Generated" not in raw and b"generated-candidate" not in raw
        assert not any(marker.encode() in raw for marker in SECRET_MARKERS)
        assert re.search(rb"c[cdefg]\d+w\d", raw) is None and b"w2cell" not in raw


def _rescoped(world: SimpleNamespace, index: int, prefix: str) -> tuple[Any, ...]:
    tasks = list(world.tasks)
    tasks[index] = tasks[index].__class__.from_mapping({**tasks[index].to_dict(), "source_path_prefix": prefix})
    return tuple(tasks)


def test_a_sole_or_absent_contributor_excludes_the_own_candidate(world: SimpleNamespace, monkeypatch: Any) -> None:
    found, sets = _exclusions(_assess(world, monkeypatch, overrides={(10, FTS): {"cell_status": "unplanned_floor_hit"}}))
    assert (found, sets) == ({(world.selected[10], "unplanned_floor_hit")}, set())
    own = _path(world, 2).rsplit("/", 1)[0] + "/"
    failed = {(1, PROJECTION): {"cell_status": "not_completed", "execution_state": "failed"}}
    result = _assess(world, monkeypatch, overrides=failed, tasks=_rescoped(world, 1, own))
    row = next(row for row in json.loads(result.record)["routes"] if row["task_id"] == world.tasks[1].task_id)
    assert row["contributors"] == [world.selected[1]]
    assert _exclusions(result) == ({(world.selected[1], "not_completed")}, set())
    result = _assess(world, monkeypatch, overrides=failed, tasks=_rescoped(world, 1, "fixture/absent/"))
    assert _exclusions(result) == ({(world.selected[1], "not_completed")}, set())
    assert _read(world, result.record).verdict == "infeasible"


def test_a_single_contributor_other_than_the_own_candidate_records_the_pair(world: SimpleNamespace,
                                                                           monkeypatch: Any) -> None:
    # Prompter ruling 2 (W2-RERUN-4): decision 2's native-surface pair rule, so the pair {own, culprit} with reason
    # native_surface; no one is excluded and nothing is unattributed.
    other = _path(world, 3).rsplit("/", 1)[0] + "/"
    result = _assess(world, monkeypatch, overrides={(1, PROJECTION): {"cell_status": "pinned_mismatch"}},
                     tasks=_rescoped(world, 1, other))
    pair = tuple(sorted((world.selected[1], world.selected[2])))
    assert _exclusions(result) == (set(), {(pair, "native_surface")})
    assert result.census["unattributed"] == 0
    row = next(row for row in json.loads(result.record)["routes"]
               if (row["task_id"], row["arm"]) == (world.tasks[1].task_id, PROJECTION))
    assert row["contributors"] == [world.selected[2]] and row["own"] == world.selected[1]
    assert row["attribution"] == {"excluded": [], "incompatible": [{"members": list(pair), "reason": "native_surface"}]}


def test_a_query_path_that_cannot_be_derived_refuses_and_is_never_counted(world: SimpleNamespace,
                                                                          monkeypatch: Any) -> None:
    _stub_returnability(monkeypatch, lambda task_id, arm: "match_overlap")

    def failing(setup: Any, route: query_paths.RouteDescriptor) -> str:
        if route.arm == FTS:
            raise ValueError("w2_reachability:input")
        return PATHS[route.arm]

    monkeypatch.setattr(query_paths, "query_path", failing)
    setup: Any = SimpleNamespace(native_stores={})
    refused("w2_cell_feasibility:reachability", lambda: feasibility.assemble(
        probe=_probe(world, world.tasks, {}), setup=setup, tasks=world.tasks, rows=world.rows, selected=world.selected,
        pinned_surfaces=PINNED, consumed_raw=EMPTY_EXCLUSIONS, iteration=1, selection_sha256=sha(world.selection),
        exposure_sha256=sha(b"generated exposure"), planned=PLANNED))


def test_unreachable_gold_excludes_only_on_a_baseline_arm(world: SimpleNamespace, monkeypatch: Any) -> None:
    result = _assess(world, monkeypatch, classes={(SLOT_10, GRAPH): "path_absent"})
    assert result.verdict == "infeasible" and result.census["baseline_unreachable_gold"] == 1
    assert _exclusions(result) == ({(world.selected[SLOT_10], "gold_reachability")}, set())
    result = _assess(world, monkeypatch, classes={(1, PROJECTION): "path_absent", (1, FTS): "path_no_overlap"})
    assert result.verdict == "feasible" and result.exclusions is None
    assert result.census["nonbaseline_unreachable_gold"] == 2 and result.census["baseline_unreachable_gold"] == 0
    # A class W2-RERUN-2A may add, or any other non-match class, is unreachable.
    result = _assess(world, monkeypatch, classes={(0, NATIVE): "not_returnable"})
    assert _exclusions(result) == ({(world.selected[0], "gold_reachability")}, set())
    assert _read(world, result.record).verdict == "infeasible"


def test_lookup_refused_refuses_on_a_planned_route_and_is_counted_on_an_unplanned_one(world: SimpleNamespace,
                                                                                      monkeypatch: Any) -> None:
    refused("w2_cell_feasibility:reachability",
            lambda: _assess(world, monkeypatch, classes={(SLOT_10, GRAPH): "lookup_refused"}))
    result = _assess(world, monkeypatch, classes={(SLOT_10, FTS): "lookup_refused",
                                                  (SLOT_10, PROJECTION): "path_absent"})
    assert result.verdict == "feasible" and result.census["unplanned_unreachable"] == 2
    assert next(row for row in json.loads(result.record)["routes"]
                if (row["task_id"], row["arm"]) == (world.tasks[SLOT_10].task_id, FTS))["gold"] is None


def test_contributors_follow_each_arm_adapters_prefix_filter(world: SimpleNamespace) -> None:
    owner_map = feasibility.owners(world.rows, world.selected)
    task = _rescoped(world, 1, "fixture/c0")[1]
    near = sorted(own for own in world.selected if "/c0" in _path(world, world.selected.index(own) + 1))
    assert near and len(near) < 12
    found = {arm: list(feasibility.contributors(owner_map, task, arm)) for arm in W3_DEFAULT_ARMS}
    assert found == {arm: near if arm.startswith("captured_projection_reference:") else [] for arm in W3_DEFAULT_ARMS}
    plain = world.tasks[1]
    assert {tuple(feasibility.contributors(owner_map, plain, arm)) for arm in W3_DEFAULT_ARMS} == {
        tuple(sorted(world.selected))}


@pytest.mark.parametrize("prefix", [None, "fixture/c0", "fixture/c00", "fixture/c00/", "fixture"])
def test_the_adapter_prefix_filters_are_pinned(prefix: str | None) -> None:
    # The ruling imports ``reachability._prefix``; this pins its behaviour so a drift fails here, not only at import.
    paths = ("fixture/c00/companion.txt", "fixture/c01/core.txt", "fixture/c00", "fixture/c0x.txt", "other/c00.txt")
    for arm in W3_DEFAULT_ARMS:
        keep = reachability._prefix(arm, prefix)
        for path in paths:
            if prefix is None:
                expected = True
            elif arm.startswith("captured_projection_reference:"):
                expected = path.startswith(prefix)
            elif arm == FTS:
                expected = path == prefix.rstrip("/") or path.startswith(prefix.rstrip("/") + "/")
            else:
                expected = source_path_matches_prefix(path, prefix)
            assert keep(path) is expected, (arm, prefix, path)
            # Ruling reason 2: every adapter filter admits a superset of ``source_path_matches_prefix``.
            assert keep(path) or not source_path_matches_prefix(path, prefix)


def test_assess_checks_the_iteration_and_selection_before_probing(world: SimpleNamespace, monkeypatch: Any) -> None:
    calls: list[Any] = []
    probe = _probe(world, world.tasks, {})

    def probe_routes(**options: Any) -> Any:
        calls.append(options)
        return probe

    monkeypatch.setattr(cell_probe, "probe_routes", probe_routes)
    _stub_returnability(monkeypatch, lambda task_id, arm: "match_null_lines")
    setup: Any = SimpleNamespace(native_stores={})
    options: dict[str, Any] = {
        "setup": setup, "catalog_raw": world.catalog, "allocation_raw": ALLOCATION_RAW, "criteria_raw": CRITERIA_RAW,
        "exposure_raw": b"generated exposure", "inventory_raw": world.inventory, "selection_raw": world.selection,
        "expected_selection": sha(world.selection), "documents": {}, "consumed_raw": EMPTY_EXCLUSIONS, "iteration": 1}
    refused("w2_cell_feasibility:iteration", lambda: feasibility.assess(**(options | {"iteration": 2})))
    refused("w2_projection:selection_digest",
            lambda: feasibility.assess(**(options | {"expected_selection": sha(b"generated other")})))
    assert not calls
    result = feasibility.assess(**options)
    assert result.verdict == "feasible" and len(calls) == 1 and calls[0]["documents"] == {}
    assert json.loads(result.record)["exposure_sha256"] == sha(b"generated exposure")


def test_the_module_is_a_registered_w2_entry_with_bounded_refusal_codes() -> None:
    assert "retrieval_evaluation_w2_cell_feasibility" in W2_ENTRIES
    assert set(feasibility.BASELINE_ARMS) == {arm for arm in W3_DEFAULT_ARMS if "_baseline" in arm}
    assert len(feasibility.BASELINE_ARMS) == 3
    text = Path(str(feasibility.__file__)).read_text(encoding="utf-8")
    assert set(re.findall(r'"(w2_[a-z_]+:[^"]*)"', text)) == {
        "w2_cell_feasibility:iteration", "w2_cell_feasibility:probe", "w2_cell_feasibility:reachability",
        "w2_cell_exclusions:no_progress", "w2_cell_exclusions:not_sticky", "w2_projection:candidate_order"}
