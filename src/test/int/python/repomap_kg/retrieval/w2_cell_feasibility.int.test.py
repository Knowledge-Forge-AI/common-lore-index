"""W2-RERUN-5 generated feasibility path: step 4b on live generated setups in one disposable PostgreSQL service.

The rows are ``w2_feasible_world.feasible_rows``. Each iteration builds the W2-BUILD-5 chain, projects the selection,
builds and reopens the W2-BUILD-6 setup in its own ``w2_feas<k>_*`` databases and runs ``cell_feasibility.assess``
with a generated exposure. Iteration 1 must be infeasible only through slot 10's candidate A on the native route:
pinned ``stored_metadata``, observed captured text from co-selected ``core`` files, one ``native_surface`` pair
of A with each other selected candidate and no exclusion. Selection v2 over that document must pick candidate B for
slot 10 and nothing else changes; iteration 2 must be ``feasible`` with every planned gold reachable, including the
``feeds`` gold of slot 10 on the native and graph routes and the ``core`` Markdown heading gold of slots 4, 6 and 7 on
``graph_navigation``. Under allocation v2 (ADR 0243) slot 1 is ``body_literal``: its four -01 routes match on captured
text and its graph routes are unplanned and clear. This is the generated data the custody rehearsal runs through the
CLI. Nothing here is custody data.
"""

from __future__ import annotations

from collections.abc import Iterator
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.retrieval_matched_fixture import generated_exposure
from common_lore_index_test_support.w2_cohort_world import CRITERIA_PATH, CohortWorld
from common_lore_index_test_support.w2_council_intake_world import sha
from common_lore_index_test_support.w2_feasible_world import feasible_rows, slot_10
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH
import retrieval_evaluation_w2_cell_feasibility as feasibility
import retrieval_evaluation_w2_cohort as cohort
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS, select_v2
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_setup as setup

ALLOCATION = ALLOCATION_PATH.read_bytes()
CRITERIA = CRITERIA_PATH.read_bytes()
NATIVE = "native_tools_baseline"


def _iteration(service: Any, root: Path, documents: dict[str, bytes], iteration: int,
               consumed: bytes) -> SimpleNamespace:
    chained = cohort.chain(documents)
    sources, work = root / f"sources-{iteration}", root / f"work-{iteration}"
    receipt = selection.project(documents["inventory"], documents["selection"],
                                expected_selection=sha(documents["selection"]), target=sources)
    names = {key: f"w2_feas{iteration}_{key}" for key in setup.DATABASE_KEYS}
    for name in names.values():
        service.create_database(name)
    try:
        postgres = setup.SetupPostgres(service.host, service.port, service.user, names, password=service.password,
                                       psql_command=service.psql_command)
        built = setup.build_setup(source_root=sources, projection_receipt_raw=receipt,
                                  expected_projection_sha256=sha(receipt), work_root=work, postgres=postgres)
        reopened = setup.open_setup(work_root=work, psql_command=service.psql_command,
                                    destinations_raw=built.destinations_document(), setup_record_raw=built.setup_record())
        projected = setup.read_projected_sources(sources, receipt, expected_projection_sha256=sha(receipt))
        exposure = generated_exposure(chained.tasks, chained.catalog, dict(reopened.destinations), json.loads(ALLOCATION))
        result = feasibility.assess(setup=reopened, catalog_raw=chained.catalog, allocation_raw=ALLOCATION,
                                    criteria_raw=CRITERIA, exposure_raw=exposure, inventory_raw=documents["inventory"],
                                    selection_raw=documents["selection"], expected_selection=sha(documents["selection"]),
                                    documents=projected, consumed_raw=consumed, iteration=iteration)
    finally:
        for name in names.values():
            service.psql_scalar(f'DROP DATABASE IF EXISTS "{name}";')
    return SimpleNamespace(result=result, record=json.loads(result.record), chained=chained,
                           selected=json.loads(documents["selection"])["selected"])


@pytest.fixture(scope="module")
def iterations(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SimpleNamespace]:
    patch = pytest.MonkeyPatch()
    root = tmp_path_factory.mktemp("w2r5").resolve()
    (root / "world").mkdir()
    rows = feasible_rows()
    world = CohortWorld(root / "world", rows)
    world.pin(patch)
    try:
        with temporary_postgres() as service:
            first_documents = world.catalog_documents()
            first = _iteration(service, root, first_documents, 1, EMPTY_EXCLUSIONS)
            consumed = first.result.exclusions
            assert consumed is not None
            documents = dict(first_documents, cell_exclusions=consumed)
            documents["selection"] = select_v2(documents["inventory"], documents["overlap"], ALLOCATION,
                                               expected_overlap=sha(documents["overlap"]),
                                               expected_allocation=sha(ALLOCATION), exclusions_raw=consumed,
                                               expected_exclusions=sha(consumed))
            documents["projection"] = selection.projection_receipt(documents["inventory"], documents["selection"],
                                                                   expected_selection=sha(documents["selection"]))
            second = _iteration(service, root, documents, 2, consumed)
            yield SimpleNamespace(first=first, second=second, consumed=consumed, slot_10=slot_10(rows))
    finally:
        patch.undo()


def _slot(run: SimpleNamespace, task_id: str) -> int:
    return [task.task_id for task in run.chained.tasks].index(task_id) + 1


def test_iteration_one_fails_only_on_candidate_a_by_co_selected_captured_text(iterations: SimpleNamespace) -> None:
    first, (candidate_a, candidate_b) = iterations.first, iterations.slot_10
    assert first.result.verdict == "infeasible" and first.selected[9] == candidate_a
    census = first.record["census"]
    assert (census["planned"], census["planned_feasible"], census["not_completed"], census["unplanned_floor_hits"],
            census["baseline_unreachable_gold"], census["unattributed"]) == (46, 45, 0, 0, 0, 0)
    failing = [route for route in first.record["routes"] if route["cell_status"] not in ("pinned_match",
                                                                                         "unplanned_clear")]
    assert [(_slot(first, route["task_id"]), route["arm"], route["cell_status"]) for route in failing] == [
        (10, NATIVE, "pinned_mismatch")]
    route = failing[0]
    assert route["own"] == candidate_a and route["observed_cell"]["match_surface"] == "captured_text"
    others = sorted(set(first.selected) - {candidate_a})
    assert route["attribution"] == {"excluded": [], "incompatible": [
        {"members": sorted([candidate_a, other]), "reason": "native_surface"} for other in others]}
    consumed = json.loads(iterations.consumed)
    assert consumed["excluded"] == [] and consumed["iterations"] == 1 and len(consumed["incompatible"]) == 11
    assert candidate_b not in iterations.consumed.decode()


def test_selection_v2_swaps_only_slot_ten_and_iteration_two_is_feasible(iterations: SimpleNamespace) -> None:
    first, second, (_, candidate_b) = iterations.first, iterations.second, iterations.slot_10
    assert second.selected[9] == candidate_b
    assert [name for index, name in enumerate(second.selected) if index != 9] == [
        name for index, name in enumerate(first.selected) if index != 9]
    assert second.result.verdict == "feasible" and second.result.exclusions is None
    assert second.result.cell_exclusions_sha256 == sha(iterations.consumed)
    census = second.record["census"]
    assert (census["planned_feasible"], census["baseline_unreachable_gold"], census["nonbaseline_unreachable_gold"]) \
        == (46, 0, 0)
    assert all(route["attribution"] == {"excluded": [], "incompatible": []} for route in second.record["routes"])
    planned = [route for route in second.record["routes"] if route["planned_floor"] is not None]
    assert all(gold.startswith("match_") for route in planned for gold in route["gold"])
    by_slot = {(_slot(second, route["task_id"]), route["arm"]): route for route in planned}
    native = by_slot[10, NATIVE]
    assert native["observed_cell"]["match_surface"] == "stored_metadata"
    assert native["query_path"] == "native_grep"
    assert {by_slot[10, arm]["query_path"] for arm in (
        "current_graph_baseline:sqlite", "current_graph_baseline:postgresql")} == {"graph_observations"}
    first_slot = {route["arm"]: route for route in second.record["routes"] if _slot(second, route["task_id"]) == 1}
    assert {arm: (route["planned_floor"] is not None, route["cell_status"]) for arm, route in first_slot.items()} == {
        arm: (False, "unplanned_clear") if arm.startswith("current_graph_baseline:") else (True, "pinned_match")
        for arm in first_slot} and len(first_slot) == 6
    assert all(route["observed_cell"]["match_surface"] == "captured_text"
               for route in first_slot.values() if route["planned_floor"] is not None)
    for slot in (4, 6, 7):
        assert by_slot[slot, "current_graph_baseline:sqlite"]["query_path"] == "graph_navigation"
