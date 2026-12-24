"""W2-RERUN-3 selection v2 and the projection reader's v2 acceptance (ADR 0241 decision 2; W2 rerun spec,
"Selection v2").

Inputs come from the generated ``SelectionWorld`` (24 candidates, two per slot, all eligible) and generated
exclusions documents. The existing ``retrieval_evaluation_w2_selection*.unit.test.py`` files pin v1 unchanged.
"""

from __future__ import annotations

from collections.abc import Sequence
import json
from pathlib import Path
import re
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha
from common_lore_index_test_support.w2_selection_world import (
    SelectionWorld, candidate_rows, inventory_bytes, selection_bytes,
)
from retrieval_evaluation_w2_closure import W2_ENTRIES
import retrieval_evaluation_w2_reselect as reselect
import retrieval_evaluation_w2_selection as selection

EXCLUSIONS = "w2_selection:exclusions"


@pytest.fixture
def sw(tmp_path: Path) -> SelectionWorld:
    return SelectionWorld(tmp_path.resolve())


@pytest.fixture
def overlap(sw: SelectionWorld) -> bytes:
    return sw.reduce()


def _doc(excluded: list[str], incompatible: Sequence[tuple[list[str], str]] = ()) -> bytes:
    return canon({"schema": reselect.EXCLUSIONS_SCHEMA, "previous_sha256": sha(reselect.EMPTY_EXCLUSIONS),
                  "iterations": 1,
                  "excluded": [{"commitment": name, "reason": "pinned_mismatch", "iteration": 1}
                               for name in sorted(excluded)],
                  "incompatible": [{"members": sorted(members), "reason": reason, "iteration": 1}
                                   for members, reason in sorted(incompatible, key=lambda item: sorted(item[0]))]})


def _select(sw: SelectionWorld, overlap: bytes, exclusions: bytes | None, expected: str | None = None) -> bytes:
    return reselect.select_v2(sw.inventory_raw, overlap, sw.allocation_raw, expected_overlap=sha(overlap),
                              expected_allocation=sha(sw.allocation_raw), exclusions_raw=exclusions,
                              expected_exclusions=expected if expected is not None or exclusions is None
                              else sha(exclusions))


def _other(sw: SelectionWorld, commitment: str) -> str:
    index = next(index for index in range(24) if sw.commitment(index) == commitment)
    return sw.commitment(index ^ 1)


def test_the_empty_exclusions_constant_is_the_canonical_empty_document() -> None:
    assert reselect.EMPTY_EXCLUSIONS == canon({"schema": "cloe-w2-matched-cell-exclusions-v1", "previous_sha256": None,
                                               "excluded": [], "incompatible": [], "iterations": 0})
    empty = reselect.parse_exclusions(reselect.EMPTY_EXCLUSIONS)
    assert (empty.previous_sha256, empty.excluded, empty.incompatible, empty.iterations) == (None, (), (), 0)


def test_no_or_empty_exclusions_return_the_v1_selection_bytes_exactly(sw: SelectionWorld, overlap: bytes) -> None:
    v1 = sw.select(overlap)
    assert json.loads(v1)["schema"] == selection.SELECTION_SCHEMA
    assert _select(sw, overlap, None) == v1
    assert _select(sw, overlap, reselect.EMPTY_EXCLUSIONS) == v1
    refused(EXCLUSIONS, lambda: _select(sw, overlap, None, sha(reselect.EMPTY_EXCLUSIONS)))
    refused(EXCLUSIONS, lambda: _select(sw, overlap, reselect.EMPTY_EXCLUSIONS, sha(b"generated other")))
    refused(EXCLUSIONS, lambda: _select(sw, overlap, reselect.EMPTY_EXCLUSIONS.replace(b",", b", ", 1)))


def test_an_excluded_candidate_is_replaced_by_the_next_in_descriptor_order(sw: SelectionWorld,
                                                                          overlap: bytes) -> None:
    v1 = json.loads(sw.select(overlap))
    exclusions = _doc([v1["selected"][2]])
    raw = _select(sw, overlap, exclusions)
    v2 = json.loads(raw)
    assert raw == canon(v2)
    assert v2 == {**v1, "schema": "cloe-w2-matched-selection-v2", "cell_exclusions_sha256": sha(exclusions),
                  "selected": [*v1["selected"][:2], _other(sw, v1["selected"][2]), *v1["selected"][3:]]}
    receipt = json.loads(selection.projection_receipt(sw.inventory_raw, raw, expected_selection=sha(raw)))
    assert receipt["selection_sha256"] == sha(raw) and receipt["selected_cases"] == 12


def test_no_incompatible_set_is_completed(sw: SelectionWorld, overlap: bytes) -> None:
    chosen = json.loads(sw.select(overlap))["selected"]
    exclusions = _doc([], [([chosen[0], chosen[4]], "native_surface"),
                           ([chosen[1], chosen[6], chosen[9]], "unattributed"),
                           ([chosen[2], _other(sw, chosen[3])], "unattributed")])
    selected = json.loads(_select(sw, overlap, exclusions))["selected"]
    expected = list(chosen)
    expected[4], expected[9] = _other(sw, chosen[4]), _other(sw, chosen[9])
    assert selected == expected


def test_an_unfilled_slot_or_a_short_eligible_census_is_refused(sw: SelectionWorld, overlap: bytes) -> None:
    chosen = json.loads(sw.select(overlap))["selected"]
    refused("w2_selection:unfilled_slot", lambda: _select(sw, overlap, _doc([chosen[5], _other(sw, chosen[5])])))
    blocked = _doc([_other(sw, chosen[7])], [([chosen[0], chosen[7]], "unattributed")])
    refused("w2_selection:unfilled_slot", lambda: _select(sw, overlap, blocked))
    many = [sw.commitment(index) for index in range(13)]
    refused("w2_selection:eligible_census", lambda: _select(sw, overlap, _doc(many)))


def test_an_unapproved_unknown_or_malformed_document_is_refused(sw: SelectionWorld, overlap: bytes) -> None:
    chosen = json.loads(sw.select(overlap))["selected"]
    exclusions = _doc([chosen[0]])
    refused(EXCLUSIONS, lambda: _select(sw, overlap, exclusions, sha(b"generated other")))
    refused(EXCLUSIONS, lambda: _select(sw, overlap, _doc(["e" * 64])))
    refused(EXCLUSIONS, lambda: _select(sw, overlap, _doc([], [(["e" * 64, chosen[0]], "unattributed")])))
    refused(EXCLUSIONS, lambda: _select(sw, overlap, _doc([], [([chosen[0]], "unattributed")])))
    refused(EXCLUSIONS, lambda: _select(sw, overlap, exclusions + b"\n"))
    refused(EXCLUSIONS, lambda: _select(sw, overlap, b"not json"))


def _v2(raw: bytes, **changes: Any) -> bytes:
    document = {**json.loads(raw), "schema": selection.SELECTION_V2_SCHEMA,
                "cell_exclusions_sha256": sha(b"generated exclusions"), **changes}
    return canon({key: value for key, value in document.items() if value is not None})


def _tree(target: Path) -> dict[str, bytes]:
    return {path.relative_to(target).as_posix(): path.read_bytes() for path in sorted(target.rglob("*"))
            if path.is_file()}


def test_the_projection_reader_accepts_v2_and_keeps_v1_unchanged(tmp_path: Path) -> None:
    rows = candidate_rows()
    inventory = inventory_bytes(rows)
    v1 = selection_bytes(rows, inventory)
    v2 = _v2(v1)
    first = selection.projection_receipt(inventory, v1, expected_selection=sha(v1))
    second = selection.projection_receipt(inventory, v2, expected_selection=sha(v2))
    assert json.loads(second) == {**json.loads(first), "selection_sha256": sha(v2)}
    assert selection.project(inventory, v1, expected_selection=sha(v1), target=tmp_path.resolve() / "v1") == first
    assert selection.project(inventory, v2, expected_selection=sha(v2), target=tmp_path.resolve() / "v2") == second
    assert _tree(tmp_path / "v1") == _tree(tmp_path / "v2")
    cases = {"w2_projection:selection:missing_fields": [_v2(v1, cell_exclusions_sha256=None)],
             "w2_projection:selection": [_v2(v1, cell_exclusions_sha256="generated"),
                                         _v2(v1, cell_exclusions_sha256=7), _v2(v1, verdict="generated")],
             "w2_projection:selection:unknown_fields": [
                 _v2(v1, schema=selection.SELECTION_SCHEMA), _v2(v1, generated="generated")]}
    for code, documents in cases.items():
        for raw in documents:
            refused(code, lambda raw=raw: selection.projection_receipt(inventory, raw, expected_selection=sha(raw)))
            target = tmp_path.resolve() / f"refused-{sha(raw)[7:15]}"
            refused(code, lambda raw=raw, target=target: selection.project(inventory, raw,
                                                                            expected_selection=sha(raw), target=target))
            assert not target.exists()


def test_the_module_is_a_registered_w2_entry_with_bounded_refusal_codes() -> None:
    assert "retrieval_evaluation_w2_reselect" in W2_ENTRIES
    text = Path(str(reselect.__file__)).read_text(encoding="utf-8")
    assert set(re.findall(r'"(w2_[a-z_]+:[^"]*)"', text)) == {
        "w2_selection:exclusions", "w2_selection:inventory_digest", "w2_selection:slot",
        "w2_selection:eligible_census", "w2_selection:unfilled_slot", "w2_cell_exclusions:shape"}
