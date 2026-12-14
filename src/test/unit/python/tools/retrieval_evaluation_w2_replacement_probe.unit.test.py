"""W2-SUPP-2 replacement ``probe``: inputs, draft classes, teardown, receipts and CLI.

Every input is generated. The base cohort is the generated ``CohortWorld`` over the in-tree allocation v2, which the
binding, selection and cell-record pins already name; the drafts are copies of its selected slot 1, 4 and 10 rows
with a changed question, so they carry new commitments and project identically. No database is used: the live step
functions, the database census and the SQL runner are replaced by recording fakes, while the allocation checks, the
projection, the catalog, the projected-source read and the receipt run for real on a temporary directory.

The allocation shape checks and the static call identity with the custody CLI live in
``retrieval_evaluation_w2_replacement_probe_static.unit.test.py`` (split in W2-SUPP-3 to keep this file within the
file-length profile). The planned census is always derived from the allocation (``cells_fixture.planned_census``);
no test fixes it.
"""

from __future__ import annotations

import copy
from itertools import product
import json
import os
from pathlib import Path
import stat
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
from common_lore_index_test_support.w2_cohort_world import CRITERIA_PATH, CohortWorld
from common_lore_index_test_support.w2_council_intake_world import sha
from common_lore_index_test_support.w2_replacement_world import allocation_v2_bytes, pin_allocation
import retrieval_evaluation_matched_binding as binding
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cell_feasibility as cell_feasibility
import retrieval_evaluation_w2_cell_record as cell_record
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_custody_cells as custody_cells
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_replacement_probe as probe
import retrieval_evaluation_w2_replacement_probe_inputs as probe_inputs
import retrieval_evaluation_w2_replacement_receipt as receipts
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_source_attestation import descriptor_commitment
import retrieval_evaluation_w2_setup as setup
from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_bytes

REPO = Path(probe.__file__).resolve().parents[1]
ALLOCATION_V2 = REPO / "docs/specs/cloe-v010-w2-matched-allocation-v2.json"
PREFIX = "retrieval_evaluation_w2_replacement_probe refused: "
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


# --- allocation ---------------------------------------------------------------------------------------------------


def test_the_census_is_the_bound_allocations_and_the_record_must_carry_it(monkeypatch: pytest.MonkeyPatch) -> None:
    def lower(document: dict[str, Any]) -> None:
        document["targets"][0]["planned_distinct_positives"] -= 1

    raw = allocation_v2_bytes(lower)
    pin_allocation(monkeypatch, raw)
    bound = probe_inputs.require_allocation(raw)
    assert bound.census == sum(target["planned_distinct_positives"] for target in json.loads(raw)["targets"])
    assert bound.census == PLANNED - 1
    _refused("w2_replacement:census", probe_inputs.classify, _record(_clear_routes()), (D1, D4, D10), bound.census)
    summary, _ = probe_inputs.classify(_record(_clear_routes(), planned=bound.census), (D1, D4, D10), bound.census)
    assert summary["census"]["planned"] == PLANNED - 1


# --- world, drafts and cohort --------------------------------------------------------------------------------------


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CohortWorld:
    (tmp_path / "world").mkdir()
    result = CohortWorld(tmp_path / "world")
    result.pin(monkeypatch)
    return result


def _selected(world: CohortWorld) -> list[str]:
    return list(json.loads(world.documents["selection"])["selected"])


def _draft_rows(world: CohortWorld, label: str = "A") -> list[dict[str, Any]]:
    rows = selection.inventory_rows(world.documents["inventory"])
    chosen = _selected(world)
    drafts = []
    for slot in probe_inputs.REPLACED_SLOTS:
        row = copy.deepcopy(rows[chosen[slot - 1]])
        row["question"] = f"{row['question']} Generated draft {label}{slot}."
        drafts.append(row)
    return drafts


def _draft_set(rows: list[dict[str, Any]], label: str = "A", **override: Any) -> bytes:
    return _canon({"schema": probe_inputs.DRAFT_SET_SCHEMA, "set": label, "drafts": rows, **override})


def test_the_draft_set_reads_three_rows_in_slot_order(world: CohortWorld) -> None:
    rows = _draft_rows(world)
    drafts = probe_inputs.read_draft_set(_draft_set(rows), "A")
    assert drafts.label == "A" and [row["slot"] for row in drafts.rows] == [1, 4, 10]
    assert drafts.commitments == tuple(descriptor_commitment(row) for row in rows)


def test_a_malformed_draft_set_refuses(world: CohortWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    rows = _draft_rows(world)
    code = "w2_replacement:drafts"
    _refused(code, probe_inputs.read_draft_set, _draft_set(rows), "B")
    _refused(code, probe_inputs.read_draft_set, _draft_set(rows, "B"), "B" + "B")
    _refused(code, probe_inputs.read_draft_set, _draft_set(rows, schema="generated-other-schema"), "A")
    _refused(code, probe_inputs.read_draft_set, _draft_set(rows[:2]), "A")
    _refused(code, probe_inputs.read_draft_set, _draft_set([rows[1], rows[0], rows[2]]), "A")
    _refused(code, probe_inputs.read_draft_set, _draft_set([rows[0], rows[1], rows[2], rows[2]]), "A")
    _refused(f"{code}:missing_fields", probe_inputs.read_draft_set,
             _canon({"schema": probe_inputs.DRAFT_SET_SCHEMA, "set": "A"}), "A")
    broken = copy.deepcopy(rows)
    del broken[0]["question"]
    with pytest.raises(SupplementError, match="^w2_catalog:"):
        probe_inputs.read_draft_set(_draft_set(broken), "A")
    # The commitment covers the slot, so three rows in slot order never collide; force a collision to reach the
    # distinct-commitment check itself.
    monkeypatch.setattr(probe_inputs, "descriptor_commitment", lambda row: "0" * 64)
    _refused(code, probe_inputs.read_draft_set, _draft_set(rows), "A")


def _cohort(world: CohortWorld, rows: list[dict[str, Any]] | None = None,
            base_selection: bytes | None = None) -> probe_inputs.ProbeCohort:
    raw = _draft_set(rows if rows is not None else _draft_rows(world))
    return probe_inputs.probe_cohort(
        base_inventory=world.documents["inventory"],
        base_selection=world.documents["selection"] if base_selection is None else base_selection,
        drafts=probe_inputs.read_draft_set(raw, "A"), drafts_sha256=sha(raw),
        allocation_sha256=sha(world.documents["allocation"]))


def test_the_cohort_keeps_nine_slots_and_replaces_the_three_selected_rows_in_place(world: CohortWorld) -> None:
    rows = _draft_rows(world)
    result = _cohort(world, rows)
    chosen = _selected(world)
    drafts = [descriptor_commitment(row) for row in rows]
    expected = [drafts[probe_inputs.REPLACED_SLOTS.index(slot)] if slot in probe_inputs.REPLACED_SLOTS
                else chosen[slot - 1] for slot in selection.SLOTS]
    assert list(result.selected) == expected
    base = json.loads(world.documents["inventory"])["candidates"]
    probe_rows = json.loads(result.inventory)["candidates"]
    assert len(probe_rows) == len(base) == 24
    replaced = {chosen[slot - 1] for slot in probe_inputs.REPLACED_SLOTS}
    for before, after in zip(base, probe_rows, strict=True):
        if descriptor_commitment(before) in replaced:
            assert after == rows[probe_inputs.REPLACED_SLOTS.index(before["slot"])]
        else:
            assert after == before
    document = json.loads(result.selection)
    assert result.selection == _canon(document)
    assert document == {"schema": selection.SELECTION_SCHEMA, "inventory_sha256": sha(result.inventory),
                        "overlap_receipt_sha256": result.description_sha256,
                        "allocation_sha256": sha(world.documents["allocation"]), "verdict": "eligible",
                        "selected": expected}
    assert selection.inventory_rows(result.inventory).keys() >= set(expected)


def test_a_v2_base_selection_is_accepted_and_the_description_names_it(world: CohortWorld) -> None:
    v2 = _canon({**json.loads(world.documents["selection"]), "schema": selection.SELECTION_V2_SCHEMA,
                 "cell_exclusions_sha256": sha(b"generated attempt-2 exclusions")})
    first, second = _cohort(world), _cohort(world, base_selection=v2)
    assert first.selected == second.selected and first.inventory == second.inventory
    assert first.description_sha256 != second.description_sha256


def test_cohort_refusals(world: CohortWorld) -> None:
    rows = _draft_rows(world)
    base_rows = selection.inventory_rows(world.documents["inventory"])
    original = copy.deepcopy(base_rows[_selected(world)[3]])
    _refused("w2_replacement:drafts", _cohort, world, [rows[0], original, rows[2]])
    document = json.loads(world.documents["selection"])
    other = _canon({**document, "inventory_sha256": sha(b"generated other inventory")})
    _refused("w2_replacement:base_selection", _cohort, world, rows, other)
    swapped = list(document["selected"])
    swapped[1], swapped[2] = swapped[2], swapped[1]
    _refused("w2_replacement:base_selection", _cohort, world, rows, _canon({**document, "selected": swapped}))
    _refused("w2_replacement:base_selection", _cohort, world, rows, _canon({**document, "verdict": "refused"}))
    _refused("w2_replacement:base_selection", _cohort, world, rows,
             _canon({**document, "selected": document["selected"][:11]}))
    _refused("w2_replacement:base_selection", _cohort, world, rows,
             _canon({**document, "selected": [*document["selected"][:11], "0" * 64]}))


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


# --- the live chain with recording fakes ---------------------------------------------------------------------------


def _fake_setup(projection: bytes) -> setup.SetupResult:
    return setup.SetupResult(
        sha(projection), {key: sha(f"{key[0]}/{key[1]}".encode()) for key in product(W3_DEFAULT_ARMS, (1, 2))},
        dict.fromkeys(setup.MEASUREMENTS, 1), {key: sha(key.encode()) for key in setup.ROLE_KEYS}, {}, {})


class Cluster:
    """A fake PostgreSQL cluster: the census lists names, the runner applies CREATE and DROP statements."""

    def __init__(self, calls: list[str], existing: tuple[str, ...] = ()) -> None:
        self.names = {"postgres", *existing}
        self.calls = calls
        self.fail_drop = False

    def census(self) -> tuple[str, ...]:
        self.calls.append("census")
        return tuple(sorted(self.names))

    def run(self, statement: str) -> None:
        words = statement.split()
        self.calls.append(f"{words[0].lower()}:{words[-1] if words[0] == 'CREATE' else words[4]}")
        if words[0] == "CREATE":
            assert words[2] not in self.names
            self.names.add(words[2])
        else:
            assert words[:4] == ["DROP", "DATABASE", "IF", "EXISTS"] and words[5:] == ["WITH", "(FORCE)"]
            if self.fail_drop:
                raise RuntimeError("generated drop failure")
            self.names.discard(words[4])


def _write(path: Path, raw: bytes, mode: int = 0o600) -> Path:
    path.write_bytes(raw)
    path.chmod(mode)
    return path


@pytest.fixture
def cli(tmp_path: Path, world: CohortWorld, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> SimpleNamespace:
    root = tmp_path.resolve()
    (root / "in").mkdir()
    probe_root = root / "probe"
    probe_root.mkdir(mode=0o700)
    probe_root.chmod(0o700)
    rows = _draft_rows(world)
    drafts = [descriptor_commitment(row) for row in rows]
    paths = {
        "drafts": _write(root / "in/drafts.json", _draft_set(rows)),
        "base-inventory": _write(root / "in/inventory.json", world.documents["inventory"]),
        "base-selection": _write(root / "in/selection.json", world.documents["selection"]),
        "allocation": _write(root / "in/allocation.json", world.documents["allocation"]),
        "criteria": _write(root / "in/criteria.json", CRITERIA_PATH.read_bytes()),
        "pg-password-file": _write(root / "in/password", b"generated-password\n"),
        "psql": _write(root / "psql", b"#!/bin/sh\nexit 1\n", 0o755),
    }
    calls: list[str] = []
    cluster = Cluster(calls)
    seen: dict[str, Any] = {}
    fake: dict[str, setup.SetupResult] = {}
    exposure = b'{"generated":"exposure"}\n'

    def spy(module: Any, name: str, label: str | None = None) -> None:
        original = getattr(module, name)

        def wrapper(*args: Any, **kwargs: Any) -> Any:
            calls.append(label or name)
            result = original(*args, **kwargs)
            seen[label or name] = result
            return result

        monkeypatch.setattr(module, name, wrapper)

    for module, name in ((probe_inputs, "require_allocation"), (selection, "projection_receipt"),
                         (cohort, "consumed_exclusions"),
                         (probe, "catalog_bytes"), (binding, "_tasks"), (binding, "_allocation"),
                         (selection, "project"), (probe, "read_projected_sources"), (cohort, "live_checkout")):
        spy(module, name)

    def build_setup(**kwargs: Any) -> setup.SetupResult:
        calls.append("build_setup")
        seen["build_setup"] = kwargs
        kwargs["work_root"].mkdir(mode=0o700)
        (kwargs["work_root"] / "generated-store").write_text("generated")
        fake["setup"] = _fake_setup(kwargs["projection_receipt_raw"])
        return fake["setup"]

    def open_setup(**kwargs: Any) -> setup.SetupResult:
        calls.append("open_setup")
        return fake["setup"]

    def witness(**kwargs: Any) -> SimpleNamespace:
        calls.append("witness")
        seen["witness"] = kwargs
        return SimpleNamespace(exposure=exposure, evidence=b"generated evidence")

    def record_routes(selected: list[str]) -> list[dict[str, Any]]:
        routes = _layout(selected)
        graph = 18 + W3_DEFAULT_ARMS.index(GRAPH)
        routes[graph] = _route(selected[3], GRAPH, gold=["path_absent"], path="graph_observations",
                               floor=routes[graph]["planned_floor"])
        return routes

    def assess(**kwargs: Any) -> SimpleNamespace:
        calls.append("assess")
        seen["assess"] = kwargs
        # Slot 4's unreachable baseline gold makes the record infeasible (ruling F3).
        record = _record(record_routes(json.loads(kwargs["selection_raw"])["selected"]), baseline_unreachable_gold=1)
        return SimpleNamespace(record=record)

    monkeypatch.setattr(probe, "database_census", lambda arguments: cluster.census)
    monkeypatch.setattr(probe, "sql_runner", lambda arguments: cluster.run)
    monkeypatch.setattr(probe, "build_setup", build_setup)
    monkeypatch.setattr(probe, "open_setup", open_setup)
    monkeypatch.setattr(custody_cells, "open_setup", open_setup)
    monkeypatch.setattr(probe, "export_store_password", lambda reopened: calls.append("export_store_password"))
    monkeypatch.setattr(custody_io, "export_password", lambda endpoint: calls.append("export_password"))
    monkeypatch.setattr(probe, "witness", witness)
    monkeypatch.setattr(cell_feasibility, "assess", assess)
    monkeypatch.setattr(custody_io, "check_interpreter", lambda: None)

    def words(*extra: str, skip: tuple[str, ...] = (), **override: str) -> list[str]:
        options = {**{name: str(path) for name, path in paths.items()}, "probe-root": str(probe_root),
                   "custody-root": str(root / "custody"), "set": "A", "round": "1",
                   "maintenance-database": "postgres", "pg-host": "127.0.0.1", "pg-port": "5432",
                   "pg-user": "generated_user", **override}
        result = ["probe", *extra]
        for name, value in options.items():
            if name not in skip:
                result += [f"--{name}", value]
        return result

    def run(argv: list[str]) -> tuple[int, Any, str]:
        code = probe.main(argv)
        captured = capsys.readouterr()
        return code, json.loads(captured.out) if code == 0 else None, captured.out + captured.err

    return SimpleNamespace(root=root, probe_root=probe_root, paths=paths, calls=calls, cluster=cluster, seen=seen,
                           words=words, run=run, drafts=drafts, world=world, exposure=exposure)


def test_the_probe_runs_the_chain_in_the_custody_order_and_tears_everything_down(cli: SimpleNamespace) -> None:
    code, line, text = cli.run(cli.words())
    assert code == 0, text
    creates = [f"create:{name}" for name in probe.PROBE_DATABASES.values()]
    drops = [f"drop:{name}" for name in probe.PROBE_DATABASES.values()]
    assert cli.calls == [
        "require_allocation", "live_checkout", "consumed_exclusions", "projection_receipt", "catalog_bytes", "_tasks",
        "_allocation", "census", "project", *creates, "export_password", "build_setup", "open_setup",
        "export_store_password", "witness", "open_setup", "export_store_password", "read_projected_sources",
        "assess", *drops, "census"]
    assert cli.cluster.names == {"postgres"} and os.listdir(cli.probe_root) == ["probe-receipt-A-1.json"]
    assert set(line) == {"set", "round", "drafts_sha256", "commit", "tree", "closure_sha256", "drafts", "census",
                         "verdict", "cell_feasibility_sha256", "teardown", "receipt_sha256", "authors"}
    assert (line["set"], line["round"], line["teardown"]) == ("A", 1, {"databases": 0, "roots": 0})
    assert line["census"] == _census(baseline_unreachable_gold=1) and line["verdict"] == "infeasible"
    assert line["drafts"] == [
        {"slot": 1, "commitment": cli.drafts[0], "class": "feasible", "routes": _planned(1)},
        {"slot": 4, "commitment": cli.drafts[1], "class": "gold_reachability:graph_observations",
         "routes": _planned(4)},
        {"slot": 10, "commitment": cli.drafts[2], "class": "feasible", "routes": _planned(10)}]
    assert line["authors"] == [{"slot": 1, "verdict": "pass", "class": "feasible"},
                               {"slot": 4, "verdict": "fail", "class": "gold_reachability:graph_observations"},
                               {"slot": 10, "verdict": "pass", "class": "feasible"}]
    assert str(cli.root) not in text and "Generated draft" not in text and "generated-password" not in text


def _receipt(cli: SimpleNamespace, label: str = "A", round_number: int = 1) -> Path:
    return cli.probe_root / receipts.receipt_name(label, round_number)


def _kept(cli: SimpleNamespace) -> list[str]:
    chosen = _selected(cli.world)
    return [chosen[slot - 1] for slot in selection.SLOTS if slot not in probe_inputs.REPLACED_SLOTS]


def _check_finals(cli: SimpleNamespace, final: dict[str, Any]) -> None:
    """``ledger``'s check with ``final`` as both sets' final receipt, over the probe's own drafts and cohort."""
    retained = {commitment: {"slot": slot} for commitment, slot in zip(_kept(cli), receipts.COHORT_SLOTS, strict=True)}
    receipts.check_finals(final, {**final, "set": "B"}, drafts_a=cli.drafts, drafts_b=cli.drafts, retained=retained,
                          allocation_raw=ALLOCATION_V2.read_bytes(),
                          expected_allocation_sha256=selection.APPROVED_ALLOCATION_SHA256)


def test_a_successful_round_writes_its_receipt_exclusively_and_keeps_it(cli: SimpleNamespace) -> None:
    code, line, text = cli.run(cli.words())
    assert code == 0, text
    path = _receipt(cli)
    raw = path.read_bytes()
    assert stat.S_IMODE(os.lstat(path).st_mode) == 0o600 and stat.S_ISREG(os.lstat(path).st_mode)
    assert digest_bytes(raw) == line["receipt_sha256"]
    expected = {"schema": receipts.RECEIPT_SCHEMA, "set": "A", "round": 1,
                "probe_tool_sha256": receipts.probe_tool_sha256(), "allocation_sha256": sha(ALLOCATION_V2.read_bytes()),
                "census": line["census"], "verdict": line["verdict"], "cohort": _kept(cli),
                "drafts": [{"slot": row["slot"], "commitment": row["commitment"], "verdict": row["class"],
                            "routes": _planned(row["slot"])} for row in line["drafts"]]}
    assert raw == _canon(expected)
    assert expected["allocation_sha256"] == selection.APPROVED_ALLOCATION_SHA256
    named = (path.name, raw)
    assert receipts.read_receipt(*named) == expected and receipts.final_receipt([named], "A") == expected
    # The record charges slot 4, so ledger's final-receipt check refuses this round.
    _refused(receipts.RECEIPT, _check_finals, cli, expected)


def test_a_round_failing_only_on_retained_rows_is_infeasible_and_cannot_be_final(
        cli: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    def assess(**kwargs: Any) -> SimpleNamespace:
        selected = json.loads(kwargs["selection_raw"])["selected"]
        routes = _layout(selected)
        routes[6] = _route(selected[1], W3_DEFAULT_ARMS[0], "not_completed", floor=routes[6]["planned_floor"])
        return SimpleNamespace(record=_record(routes, planned_feasible=PLANNED - 1, not_completed=1))

    monkeypatch.setattr(cell_feasibility, "assess", assess)
    code, line, text = cli.run(cli.words())
    assert code == 0, text
    assert [row["class"] for row in line["drafts"]] == ["feasible"] * 3 and line["verdict"] == "infeasible"
    final = receipts.final_receipt([(_receipt(cli).name, _receipt(cli).read_bytes())], "A")
    assert final["verdict"] == "infeasible" and {row["verdict"] for row in final["drafts"]} == {"feasible"}
    _refused(receipts.RECEIPT, _check_finals, cli, final)
    _check_finals(cli, {**final, "census": _census(), "verdict": "feasible"})


def test_the_next_round_keeps_the_earlier_receipt_and_writes_after_it(cli: SimpleNamespace) -> None:
    assert cli.run(cli.words())[0] == 0
    first = _receipt(cli).read_bytes()
    code, line, text = cli.run(cli.words(round="2"))
    assert code == 0, text
    assert sorted(os.listdir(cli.probe_root)) == ["probe-receipt-A-1.json", "probe-receipt-A-2.json"]
    assert _receipt(cli).read_bytes() == first and line["teardown"] == {"databases": 0, "roots": 0}
    second = _receipt(cli, round_number=2).read_bytes()
    named = [(receipts.receipt_name("A", 2), second), (receipts.receipt_name("A", 1), first)]
    assert receipts.final_receipt(named, "A")["round"] == 2


@pytest.mark.parametrize(("present", "round_number"), [((), "2"), ((1,), "1"), ((1,), "3"), ((1, 2), "2"),
                                                       ((2,), "3"), ((1, 2, 3), "3")])
def test_a_rerun_round_or_a_gap_refuses_receipt_round_before_the_census(
        cli: SimpleNamespace, present: tuple[int, ...], round_number: str) -> None:
    for number in present:
        _write(_receipt(cli, round_number=number), b"generated receipt")
    code, _, text = cli.run(cli.words(round=round_number))
    assert (code, text) == (2, PREFIX + "w2_replacement:receipt_round\n")
    assert "census" not in cli.calls
    assert sorted(os.listdir(cli.probe_root)) == sorted(receipts.receipt_name("A", number) for number in present)


def test_another_sets_receipt_or_a_non_regular_receipt_entry_refuses_roots(cli: SimpleNamespace) -> None:
    roots = PREFIX + "w2_custody:roots\n"
    other = _write(_receipt(cli, "B"), b"generated receipt")
    assert cli.run(cli.words())[2] == roots
    other.unlink()
    _receipt(cli).mkdir()
    assert cli.run(cli.words(round="2"))[2] == roots
    _receipt(cli).rmdir()
    _receipt(cli).symlink_to(cli.paths["drafts"])
    assert cli.run(cli.words(round="2"))[2] == roots
    assert "census" not in cli.calls


@pytest.mark.parametrize("damage", ["truncated", "other_round", "other_set"])
def test_an_unreadable_or_misnamed_earlier_receipt_refuses_probe_receipt_before_the_census(
        cli: SimpleNamespace, damage: str) -> None:
    assert cli.run(cli.words())[0] == 0
    path = _receipt(cli)
    raw = path.read_bytes()
    document = json.loads(raw)
    damaged = {"truncated": raw[:-7], "other_round": _canon({**document, "round": 2}),
               "other_set": _canon({**document, "set": "B"})}[damage]
    path.write_bytes(damaged)
    cli.calls.clear()
    code, _, text = cli.run(cli.words(round="2"))
    assert (code, text) == (2, PREFIX + "w2_replacement:probe_receipt\n")
    assert "census" not in cli.calls and os.listdir(cli.probe_root) == ["probe-receipt-A-1.json"]


def test_the_receipt_name_never_holds_partial_bytes_and_no_partial_name_is_left(
        cli: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_link(*args: Any, **kwargs: Any) -> None:
        assert sorted(os.listdir(cli.probe_root)) == [".probe-receipt-A-1.json.partial"]
        raise OSError("generated link failure")

    monkeypatch.setattr(probe.os, "link", no_link)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "held:OSError\n")
    assert os.listdir(cli.probe_root) == []


def test_an_existing_receipt_name_is_never_replaced(cli: SimpleNamespace) -> None:
    target = _write(cli.probe_root / "generated", b"generated receipt")
    with pytest.raises(FileExistsError):
        probe.write_receipt(cli.probe_root, "generated", b"other bytes")
    assert target.read_bytes() == b"generated receipt" and os.listdir(cli.probe_root) == ["generated"]


@pytest.mark.parametrize("failure", ["chain", "teardown", "census"])
def test_a_refused_run_writes_no_receipt(cli: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    if failure == "chain":
        monkeypatch.setattr(probe, "witness", lambda **kwargs: (_ for _ in ()).throw(SupplementError("w2_witness:probe")))
    elif failure == "teardown":
        cli.cluster.fail_drop = True
    else:
        monkeypatch.setattr(cell_feasibility, "assess", lambda **kwargs: SimpleNamespace(
            record=_record(_clear_routes(), planned=PLANNED + 1)))
    code, _, text = cli.run(cli.words())
    assert code == 2, text
    assert os.listdir(cli.probe_root) == []


def test_a_kept_receipt_lost_during_the_chain_refuses_teardown(cli: SimpleNamespace,
                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    assert cli.run(cli.words())[0] == 0
    original = cell_feasibility.assess

    def lose(**kwargs: Any) -> Any:
        _receipt(cli).unlink()
        return original(**kwargs)

    monkeypatch.setattr(cell_feasibility, "assess", lose)
    code, _, text = cli.run(cli.words(round="2"))
    assert (code, text) == (2, PREFIX + "w2_replacement:teardown\n")
    assert os.listdir(cli.probe_root) == []


def test_the_chain_carries_the_catalog_receipt_exposure_sources_and_probe_selection(cli: SimpleNamespace) -> None:
    code, _, text = cli.run(cli.words())
    assert code == 0, text
    seen = cli.seen
    projected = seen["project"]
    assert projected == seen["projection_receipt"]
    assert seen["build_setup"]["projection_receipt_raw"] == projected
    assert seen["build_setup"]["work_root"] == cli.probe_root / probe.WORK
    assert seen["build_setup"]["postgres"].databases == probe.PROBE_DATABASES
    witnessed = seen["witness"]
    assert witnessed["catalog_raw"] == seen["catalog_bytes"] and witnessed["projection_receipt_raw"] == projected
    assert witnessed["source_root"] == cli.probe_root / probe.SOURCES
    assessed = seen["assess"]
    assert assessed["exposure_raw"] == cli.exposure and assessed["documents"] == seen["read_projected_sources"]
    assert assessed["catalog_raw"] == seen["catalog_bytes"]
    assert (assessed["consumed_raw"], assessed["iteration"]) == (EMPTY_EXCLUSIONS, 1)
    chosen = json.loads(assessed["selection_raw"])
    assert chosen["schema"] == selection.SELECTION_SCHEMA and assessed["expected_selection"] == sha(
        assessed["selection_raw"])
    assert [chosen["selected"][slot - 1] for slot in probe_inputs.REPLACED_SLOTS] == cli.drafts
    kept = [slot for slot in selection.SLOTS if slot not in probe_inputs.REPLACED_SLOTS]
    base = _selected(cli.world)
    assert [chosen["selected"][slot - 1] for slot in kept] == [base[slot - 1] for slot in kept]
    assert chosen["inventory_sha256"] == sha(assessed["inventory_raw"])
    assert seen["read_projected_sources"].keys() == cohort_projection_keys(cli.world)


def cohort_projection_keys(world: CohortWorld) -> set[tuple[int, str, str]]:
    """The drafts copy the replaced rows' records, so the probe projects exactly the world's merged tree."""
    documents = selection._selected_documents(world.documents["inventory"], world.documents["selection"],
                                              sha(world.documents["selection"]))
    return {(generation, alias, path.as_posix()) for generation, alias, path in documents}


def test_a_leftover_probe_database_refuses_before_anything_is_created(cli: SimpleNamespace) -> None:
    cli.cluster.names.add("w2probe_graph_gen1")
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:databases\n")
    assert not any(call.startswith(("create:", "drop:")) for call in cli.calls) and "project" not in cli.calls
    assert os.listdir(cli.probe_root) == []


def test_an_unreadable_census_refuses_endpoint_before_anything_is_created(cli: SimpleNamespace,
                                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    def down() -> tuple[str, ...]:
        cli.calls.append("census")
        raise OSError("generated unreachable endpoint")

    monkeypatch.setattr(probe, "database_census", lambda arguments: down)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + probe.ENDPOINT + "\n")
    assert not any(call.startswith(("create:", "drop:")) for call in cli.calls) and "project" not in cli.calls
    assert os.listdir(cli.probe_root) == []


def test_a_failed_statement_refuses_psql(monkeypatch: pytest.MonkeyPatch) -> None:
    endpoint = SimpleNamespace(psql_command="/generated/psql", host="127.0.0.1", port=5432, user="generated_user",
                               password="generated-password")
    monkeypatch.setattr(custody_io, "postgres", lambda arguments, databases: endpoint)
    monkeypatch.setattr(probe, "bounded_run", lambda command, **kwargs: (1, b"", b""))
    run = probe.sql_runner(SimpleNamespace(maintenance_database="postgres"))
    _refused("w2_replacement:psql", run, "CREATE DATABASE w2probe_generated")


def test_a_failed_create_keeps_the_psql_code_and_still_tears_down(cli: SimpleNamespace,
                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    def refusing(statement: str) -> None:
        if statement.startswith("CREATE"):
            cli.calls.append("create:refused")
            raise SupplementError("w2_replacement:psql")
        cli.cluster.run(statement)

    monkeypatch.setattr(probe, "sql_runner", lambda arguments: refusing)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:psql\n")
    assert cli.calls[-5:] == [*(f"drop:{name}" for name in probe.PROBE_DATABASES.values()), "census"]
    assert cli.cluster.names == {"postgres"} and os.listdir(cli.probe_root) == []


def test_a_static_refusal_precedes_the_census_and_every_write(cli: SimpleNamespace) -> None:
    cli.paths["drafts"].write_bytes(_draft_set(_draft_rows(cli.world)[:2]))
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:drafts\n")
    assert "census" not in cli.calls and os.listdir(cli.probe_root) == []


def test_a_refusal_inside_the_chain_still_tears_down_and_keeps_its_own_code(cli: SimpleNamespace,
                                                                           monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(**kwargs: Any) -> Any:
        cli.calls.append("witness")
        raise SupplementError("w2_witness:probe")

    monkeypatch.setattr(probe, "witness", refuse)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_witness:probe\n")
    assert cli.calls[-5:] == [*(f"drop:{name}" for name in probe.PROBE_DATABASES.values()), "census"]
    assert cli.cluster.names == {"postgres"} and os.listdir(cli.probe_root) == []


def test_an_interrupt_inside_the_chain_still_tears_down(cli: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupt(**kwargs: Any) -> Any:
        raise KeyboardInterrupt

    monkeypatch.setattr(cell_feasibility, "assess", interrupt)
    with pytest.raises(KeyboardInterrupt):
        probe.probe_step(cli.words()[1:])
    assert cli.cluster.names == {"postgres"} and os.listdir(cli.probe_root) == []


def test_a_failed_drop_refuses_teardown_and_replaces_the_chain_refusal(cli: SimpleNamespace,
                                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    cli.cluster.fail_drop = True
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:teardown\n")
    monkeypatch.setattr(probe, "witness", lambda **kwargs: (_ for _ in ()).throw(SupplementError("w2_witness:probe")))
    cli.cluster.names = {"postgres"}
    cli.cluster.fail_drop = True
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:teardown\n")


def test_a_leftover_root_or_unremovable_database_refuses_teardown(cli: SimpleNamespace,
                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    original = cell_feasibility.assess

    def stray(**kwargs: Any) -> Any:
        (cli.probe_root / "generated-stray").write_text("stray")
        return original(**kwargs)

    monkeypatch.setattr(cell_feasibility, "assess", stray)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:teardown\n")
    (cli.probe_root / "generated-stray").unlink()
    monkeypatch.setattr(cell_feasibility, "assess", original)
    cli.cluster.names = {"postgres"}
    census = cli.cluster.census
    states = iter((False, True))

    def sticky() -> tuple[str, ...]:
        return (*census(), "w2probe_lexical_gen2") if next(states) else census()

    monkeypatch.setattr(probe, "database_census", lambda arguments: sticky)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:teardown\n")


@pytest.mark.parametrize(("extra", "override", "code"), [
    (("--approval", "/generated/approval.json"), {}, "usage"),
    ((), {"round": "0"}, "usage"),
    ((), {"round": "4"}, "usage"),
    ((), {"set": "C"}, "usage"),
    ((), {"set": "B"}, "w2_replacement:drafts"),
])
def test_cli_refusals_before_any_write(cli: SimpleNamespace, extra: tuple[str, ...], override: dict[str, str],
                                       code: str) -> None:
    status, _, text = cli.run(cli.words(*extra, **override))
    assert (status, text) == (2, PREFIX + code + "\n")
    assert "census" not in cli.calls and os.listdir(cli.probe_root) == []


def test_the_probe_root_must_be_private_hold_only_receipts_and_be_disjoint(cli: SimpleNamespace) -> None:
    roots = "w2_custody:roots"
    for override in ({"custody-root": str(cli.probe_root)}, {"custody-root": str(cli.probe_root / "custody")},
                     {"custody-root": str(cli.root)}):
        assert cli.run(cli.words(**override))[2] == PREFIX + roots + "\n"
    (cli.probe_root / "generated-entry").write_text("entry")
    assert cli.run(cli.words())[2] == PREFIX + roots + "\n"
    (cli.probe_root / "generated-entry").unlink()
    cli.probe_root.chmod(0o755)
    assert cli.run(cli.words())[2] == PREFIX + roots + "\n"
    assert "census" not in cli.calls


def test_the_step_is_exported_for_a_shared_supplement_cli() -> None:
    assert dict(probe.STEPS) == {"probe": probe.probe_step}
    assert probe.PROBE_DATABASES == {key: f"w2probe_{key}" for key in setup.DATABASE_KEYS}
