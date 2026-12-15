"""W2-SUPP-2 replacement ``probe``: the allocation check. Allocation v2 passes under its pins, read at call
time, and allocation v1 or an altered v2 refuses even under its own digest (all three pins set to it,
``w2_replacement_world.pin_allocation``), so every shape check runs. The planned census is derived from
the allocation (``cells_fixture.planned_census``); no test fixes it.

These tests were split unchanged from ``retrieval_evaluation_w2_replacement_probe_static.unit.test.py``
by CLOE-RC010-W5REC-INV3 so that each module meets the 400-line file-length profile; no test, assertion
or helper was edited.
"""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest

from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
from common_lore_index_test_support.w2_council_intake_world import sha
from common_lore_index_test_support.w2_replacement_world import (
    ALLOCATION_PINS, ALLOCATION_V2_PATH as ALLOCATION_V2, allocation_v2_bytes, pin_allocation)
import retrieval_evaluation_w2_replacement_probe_inputs as probe_inputs
from retrieval_supplement_primitives import SupplementError

ALLOCATION_V1 = ALLOCATION_V2.parent / "cloe-v010-w2-matched-allocation-v1.json"
PLANNED = cells_fixture.planned_census(json.loads(ALLOCATION_V2.read_bytes()))


def _refused(code: str, action: Any, *args: Any, **kwargs: Any) -> None:
    with pytest.raises(SupplementError) as raised:
        action(*args, **kwargs)
    assert str(raised.value) == code


# --- allocation ---------------------------------------------------------------------------------------------------


def _case(document: dict[str, Any], slot: int) -> dict[str, Any]:
    return next(case for case in document["planned_cases"] if case["slot"] == slot)


def test_allocation_v2_passes_under_both_pins_read_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = ALLOCATION_V2.read_bytes()
    bound = probe_inputs.require_allocation(raw)
    assert (bound.sha256, bound.census, bound.document) == (sha(raw), PLANNED, json.loads(raw))
    assert PLANNED == 46
    for module, name in ALLOCATION_PINS[:2]:
        with monkeypatch.context() as patched:
            patched.setattr(module, name, sha(b"generated other pin"))
            _refused("w2_replacement:allocation", probe_inputs.require_allocation, raw)


def test_allocation_v1_refuses_even_under_its_own_pins(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = ALLOCATION_V1.read_bytes()
    pin_allocation(monkeypatch, raw)
    _refused("w2_replacement:allocation", probe_inputs.require_allocation, raw)


def _graph_floor(document: dict[str, Any]) -> None:
    _case(document, 1)["required_floors"].append("QUAL-V2-CURRENT_GRAPH_BASELINE-SQLITE-05")


def _drop_floor(document: dict[str, Any]) -> None:
    _case(document, 1)["required_floors"].pop()


def _family(document: dict[str, Any]) -> None:
    _case(document, 1)["family"] = "exact_symbol_and_partial_name"


def _profile(document: dict[str, Any]) -> None:
    _case(document, 1)["public_route_profile"] = "metadata_navigation"


def _generation(document: dict[str, Any]) -> None:
    _case(document, 1)["generation"] = 2


def _no_targets(document: dict[str, Any]) -> None:
    del document["targets"]


def _slot_10_projection_floor(document: dict[str, Any]) -> None:
    _case(document, 10)["required_floors"].append("QUAL-V2-CAPTURED_PROJECTION_REFERENCE-SQLITE-07")


def _slot_10_fts_floor(document: dict[str, Any]) -> None:
    _case(document, 10)["required_floors"].append("QUAL-V2-POSTGRES_NATIVE_FTS-POSTGRESQL-08")


def _slot_10_no_graph_04(document: dict[str, Any]) -> None:
    _case(document, 10)["required_floors"].remove("QUAL-V2-CURRENT_GRAPH_BASELINE-SQLITE-04")


def _slot_10_native(document: dict[str, Any]) -> None:
    floors = _case(document, 10)["required_floors"]
    floors[floors.index("QUAL-V2-NATIVE_TOOLS_BASELINE-05")] = "QUAL-V2-NATIVE_TOOLS_BASELINE-07"


def _slot_10_family(document: dict[str, Any]) -> None:
    _case(document, 10)["family"] = "cross_source_shell_nix_investigation"


def _slot_10_generation(document: dict[str, Any]) -> None:
    _case(document, 10)["generation"] = 1


def _slot_10_profile(document: dict[str, Any]) -> None:
    _case(document, 10)["public_route_profile"] = "metadata_navigation"


def _slot_10_twice(document: dict[str, Any]) -> None:
    document["planned_cases"].append(copy.deepcopy(_case(document, 10)))


def _no_slot_1(document: dict[str, Any]) -> None:
    document["planned_cases"].remove(_case(document, 1))


@pytest.mark.parametrize("edit", [
    _graph_floor, _drop_floor, _family, _profile, _generation, _no_targets, _slot_10_projection_floor,
    _slot_10_fts_floor, _slot_10_no_graph_04, _slot_10_native, _slot_10_family, _slot_10_generation, _slot_10_profile,
    _slot_10_twice, _no_slot_1,
])
def test_an_altered_allocation_refuses_under_its_own_pins(monkeypatch: pytest.MonkeyPatch, edit: Any) -> None:
    raw = allocation_v2_bytes(edit)
    pin_allocation(monkeypatch, raw)
    _refused("w2_replacement:allocation", probe_inputs.require_allocation, raw)
