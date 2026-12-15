"""W2-SUPP-2 replacement ``probe``: the draft feasibility classes, the receipt cohort, the authors' view and the
per-draft route ownership.

These tests were split unchanged from ``retrieval_evaluation_w2_replacement_probe.unit.test.py``
by CLOE-RC010-W5REC-INV3 so that each module meets the 400-line file-length profile; no test, assertion
or helper was edited.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cell_record as cell_record
import retrieval_evaluation_w2_replacement_probe as probe
import retrieval_evaluation_w2_replacement_probe_inputs as probe_inputs
import retrieval_evaluation_w2_replacement_receipt as receipts
import retrieval_evaluation_w2_selection as selection
from retrieval_supplement_primitives import SupplementError, canonical_bytes

REPO = Path(probe.__file__).resolve().parents[1]
ALLOCATION_V2 = REPO / "docs/specs/cloe-v010-w2-matched-allocation-v2.json"
GRAPH = "current_graph_baseline:sqlite"
PROJECTION = "captured_projection_reference:sqlite"
NATIVE = "native_tools_baseline"
FTS = "postgres_native_fts:postgresql"
PLANNED = cells_fixture.planned_census(json.loads(ALLOCATION_V2.read_bytes()))


def _canon(value: Any) -> bytes:
    return canonical_bytes(value, ascii_only=True)


def _refused(code: str, action: Any, *args: Any, **kwargs: Any) -> None:
    with pytest.raises(SupplementError) as raised:
        action(*args, **kwargs)
    assert str(raised.value) == code


# --- classes -------------------------------------------------------------------------------------------------------

D1, D4, D10, KEPT = "d1" * 32, "d4" * 32, "da" * 32, "cc" * 32


# Each slot's planned floor per arm under allocation v2, in ``W3_DEFAULT_ARMS`` order (the record's ``planned_floor``).
FLOORS = {slot: [route["planned_floor"] for route in receipts.planned_routes(json.loads(ALLOCATION_V2.read_bytes()),
                                                                             slot)]
          for slot in selection.SLOTS}
# The record's task owners in slot order: the drafts in slots 1, 4 and 10, KEPT in slot 2, generated owners elsewhere.
OWNERS = [{1: D1, 2: KEPT, 4: D4, 10: D10}.get(slot, f"{slot:02x}" * 32) for slot in selection.SLOTS]


def _route(own: str, arm: str, status: str = "pinned_match", gold: list[str] | None = None,
           path: str = "native_grep", incompatible: tuple[tuple[str, ...], ...] = (),
           floor: str | None = None) -> dict[str, Any]:
    return {"own": own, "arm": arm, "planned_floor": floor, "cell_status": status, "gold": gold, "query_path": path,
            "attribution": {"excluded": [], "incompatible": [{"members": sorted(members), "reason": "native_surface"}
                                                             for members in incompatible]}}


def _layout(owners: list[str]) -> list[dict[str, Any]]:
    """72 clear routes, six per task in arm order, task s owned by ``owners[s - 1]``, each with its planned floor."""
    return [_route(own, arm, "unplanned_clear", floor=FLOORS[slot][position])
            for slot, own in zip(selection.SLOTS, owners, strict=True)
            for position, arm in enumerate(W3_DEFAULT_ARMS)]


def _clear_routes() -> list[dict[str, Any]]:
    return _layout(OWNERS)


def _census(planned: int = PLANNED, **counts: int) -> dict[str, int]:
    """A full step 4b census: feasible over ``planned`` unless ``counts`` changes it."""
    return {**dict.fromkeys(cell_record.CENSUS_FIELDS, 0), "routes": cell_record.ROUTES, "planned": planned,
            "planned_feasible": planned, **counts}


def _record(routes: list[dict[str, Any]], planned: int = PLANNED, **counts: int) -> bytes:
    """A synthetic record; its verdict is step 4b's function of its census (``receipt.record_feasible``)."""
    census = _census(planned, **counts)
    return _canon({"census": census, "routes": routes,
                   "verdict": "feasible" if receipts.record_feasible(census) else "infeasible"})


def _classes(routes: list[dict[str, Any]]) -> list[str]:
    _, rows = probe_inputs.classify(_record(routes), (D1, D4, D10), PLANNED)
    assert [(row["slot"], row["commitment"]) for row in rows] == [(1, D1), (4, D4), (10, D10)]
    return [row["class"] for row in rows]


def test_a_clean_record_makes_every_draft_feasible() -> None:
    summary, rows = probe_inputs.classify(_record(_clear_routes()), (D1, D4, D10), PLANNED)
    assert summary == {"census": _census(), "verdict": "feasible"}
    assert [row["class"] for row in rows] == ["feasible"] * 3
    assert probe_inputs.authors_view(rows) == [{"slot": slot, "verdict": "pass", "class": "feasible"}
                                               for slot in (1, 4, 10)]


@pytest.mark.parametrize("status", probe_inputs.FAILURE_STATUSES)
def test_a_failing_status_on_a_drafts_own_route_is_its_class(status: str) -> None:
    routes = _clear_routes()
    routes[2] = _route(D1, routes[2]["arm"], status)
    assert _classes(routes) == [status, "feasible", "feasible"]


def test_unreachable_baseline_gold_gives_gold_reachability_with_its_query_path() -> None:
    routes = _clear_routes()
    index = _slot_10(GRAPH)
    routes[index] = _route(D10, GRAPH, gold=["match_overlap", "not_returnable"], path="graph_observations")
    assert _classes(routes) == ["feasible", "feasible", "gold_reachability:graph_observations"]
    projection = _slot_10(PROJECTION)
    routes[index] = _route(D10, PROJECTION, gold=["path_absent"], path="not_applicable")
    routes[projection] = routes[index]
    assert _classes(routes) == ["feasible"] * 3


def test_the_first_failure_in_arm_order_wins_and_a_status_beats_gold_on_one_route() -> None:
    routes = _clear_routes()
    routes[18] = _route(D4, W3_DEFAULT_ARMS[0], "not_completed", gold=["path_absent"], path="native_grep")
    routes[19] = _route(D4, W3_DEFAULT_ARMS[1], "pinned_mismatch")
    assert _classes(routes)[1] == "not_completed"
    routes[18] = _route(D4, W3_DEFAULT_ARMS[0], gold=["path_absent"], path="native_grep")
    assert _classes(routes)[1] == "gold_reachability:native_grep"


def test_an_incompatible_set_on_another_route_charges_the_draft_after_its_own_routes() -> None:
    routes = _clear_routes()
    routes[6] = _route(KEPT, W3_DEFAULT_ARMS[0], "pinned_mismatch", incompatible=((KEPT, D4),))
    assert _classes(routes) == ["feasible", "pinned_mismatch", "feasible"]
    routes[18] = _route(D4, W3_DEFAULT_ARMS[0], "unplanned_floor_hit")
    assert _classes(routes)[1] == "unplanned_floor_hit"


def test_a_failure_charged_only_to_retained_candidates_gives_no_draft_a_class() -> None:
    routes = _clear_routes()
    routes[6] = _route(KEPT, W3_DEFAULT_ARMS[0], "not_completed", gold=["path_absent"])
    routes[7] = _route(KEPT, W3_DEFAULT_ARMS[1], "unplanned_floor_hit", incompatible=((KEPT, "ee" * 32),))
    _, rows = probe_inputs.classify(_record(routes), (D1, D4, D10), PLANNED)
    assert [row["class"] for row in rows] == ["feasible"] * 3
    assert all(set(row) == {"slot", "verdict", "class"} for row in probe_inputs.authors_view(rows))


def test_a_record_with_another_planned_census_or_shape_refuses() -> None:
    _refused("w2_replacement:census", probe_inputs.classify, _record(_clear_routes(), planned=PLANNED - 1),
             (D1, D4, D10), PLANNED)
    _refused("w2_replacement:census", probe_inputs.classify, _record(_clear_routes(), planned=PLANNED + 1),
             (D1, D4, D10), PLANNED)
    _refused("w2_replacement:record", probe_inputs.classify, b'{"routes":[]}', (D1, D4, D10), PLANNED)
    broken = _clear_routes()
    del broken[0]["cell_status"]
    _refused("w2_replacement:record", probe_inputs.classify, _record(broken), (D1, D4, D10), PLANNED)


def _slot_10(arm: str) -> int:
    return 54 + W3_DEFAULT_ARMS.index(arm)


def test_slot_10_probe_checks_surface_as_classes_on_its_own_routes() -> None:
    # R6: extraction and graph-04 returnability are probe checks. These records are synthetic, so they show the
    # mapping from a failure to its class, not that a real extraction failure reaches the native route.
    routes = _clear_routes()
    routes[_slot_10(NATIVE)] = _route(D10, NATIVE, gold=["path_absent"], path="native_grep")
    assert _classes(routes) == ["feasible", "feasible", "gold_reachability:native_grep"]
    routes[_slot_10(NATIVE)] = _route(D10, NATIVE, "pinned_mismatch")
    assert _classes(routes) == ["feasible", "feasible", "pinned_mismatch"]
    routes = _clear_routes()
    routes[_slot_10(GRAPH)] = _route(D10, GRAPH, gold=["not_returnable"], path="graph_observations")
    assert _classes(routes) == ["feasible", "feasible", "gold_reachability:graph_observations"]


@pytest.mark.parametrize("arm", [PROJECTION, "captured_projection_reference:postgresql", FTS])
def test_a_floor_hit_on_slot_10s_unplanned_routes_is_its_class(arm: str) -> None:
    routes = _clear_routes()
    routes[_slot_10(arm)] = _route(D10, arm, "unplanned_floor_hit")
    assert _classes(routes) == ["feasible", "feasible", "unplanned_floor_hit"]


def test_the_receipt_cohort_is_the_nine_kept_commitments_in_slot_order() -> None:
    selected = [f"{slot:064x}" for slot in selection.SLOTS]
    assert probe_inputs.cohort_commitments(selected) == tuple(
        selected[slot - 1] for slot in selection.SLOTS if slot not in probe_inputs.REPLACED_SLOTS)
    duplicate = list(selected)
    duplicate[1] = duplicate[2]
    _refused("w2_replacement:base_selection", probe_inputs.cohort_commitments, duplicate)
    _refused("w2_replacement:base_selection", probe_inputs.cohort_commitments, selected[:11])


def test_the_authors_view_carries_slot_verdict_and_class_only() -> None:
    routes = _clear_routes()
    routes[0] = _route(D1, W3_DEFAULT_ARMS[0], "pinned_mismatch")
    _, rows = probe_inputs.classify(_record(routes), (D1, D4, D10), PLANNED)
    assert probe_inputs.authors_view(rows) == [
        {"slot": 1, "verdict": "fail", "class": "pinned_mismatch"},
        {"slot": 4, "verdict": "pass", "class": "feasible"}, {"slot": 10, "verdict": "pass", "class": "feasible"}]


def _planned(slot: int) -> list[dict[str, Any]]:
    return receipts.planned_routes(json.loads(ALLOCATION_V2.read_bytes()), slot)


def test_each_row_lists_the_routes_its_draft_owns_with_their_planned_floors() -> None:
    # Ruling (b): the draft of slot s owns the six routes of task s; the receipt carries them.
    _, rows = probe_inputs.classify(_record(_clear_routes()), (D1, D4, D10), PLANNED)
    assert [row["routes"] for row in rows] == [_planned(1), _planned(4), _planned(10)]
    assert [route["index"] for route in rows[2]["routes"]] == list(range(54, 60))
    assert [route["planned_floor"] for route in rows[0]["routes"]] == FLOORS[1]
    assert sum(route["planned_floor"] is not None for route in rows[0]["routes"]) == 4
    assert all(set(row) == {"slot", "verdict", "class"} for row in probe_inputs.authors_view(rows))


@pytest.mark.parametrize("case", ["unowned", "other_slot", "extra", "missing", "swapped"])
def test_a_draft_that_does_not_own_exactly_its_slots_six_routes_refuses(case: str) -> None:
    owners = list(OWNERS)
    routes = _clear_routes()
    if case == "unowned":
        owners[3] = "dd" * 32
        routes = _layout(owners)
    elif case == "other_slot":
        owners[0], owners[1] = owners[1], owners[0]
        routes = _layout(owners)
    elif case == "extra":
        routes[6] = {**routes[6], "own": D1}
    elif case == "missing":
        routes[5] = {**routes[5], "own": KEPT}
    else:
        owners[3], owners[9] = owners[9], owners[3]
        routes = _layout(owners)
    _refused("w2_replacement:record", probe_inputs.classify, _record(routes), (D1, D4, D10), PLANNED)


def test_a_route_without_a_planned_floor_field_refuses() -> None:
    routes = _clear_routes()
    del routes[0]["planned_floor"]
    _refused("w2_replacement:record", probe_inputs.classify, _record(routes), (D1, D4, D10), PLANNED)
