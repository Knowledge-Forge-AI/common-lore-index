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

CLOE-RC010-W5REC-INV3 moved the draft feasibility classes to ``..._replacement_probe_classes`` and the
probe CLI tests to ``..._replacement_probe_cli_{rounds,receipts,teardown}`` (``.unit.test.py``), unchanged.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
from common_lore_index_test_support.w2_cohort_world import CohortWorld
from common_lore_index_test_support.w2_council_intake_world import sha
from common_lore_index_test_support.w2_replacement_world import allocation_v2_bytes, pin_allocation
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cell_record as cell_record
import retrieval_evaluation_w2_replacement_probe as probe
import retrieval_evaluation_w2_replacement_probe_inputs as probe_inputs
import retrieval_evaluation_w2_replacement_receipt as receipts
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_source_attestation import descriptor_commitment
from retrieval_supplement_primitives import SupplementError, canonical_bytes

REPO = Path(probe.__file__).resolve().parents[1]
ALLOCATION_V2 = REPO / "docs/specs/cloe-v010-w2-matched-allocation-v2.json"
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
