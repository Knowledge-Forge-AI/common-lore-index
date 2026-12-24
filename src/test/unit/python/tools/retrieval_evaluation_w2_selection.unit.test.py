"""Prove W2-BUILD-3 reduce and select, and the bounded selection CLI (ADR 0240 decision 6).

The world is ``common_lore_index_test_support.w2_selection_world``: pair ledger v2 comes from the real council intake
over generated inputs. The tests pin the overlap receipt and selection shapes, ADR 0239 rule 6 over all candidates
for internal ``overlap`` and ``unresolved``, the unfilled-slot hold, descriptor order with its canonical-bytes
tie-break, every pin and census refusal, and CLI output that carries only digests and counts. Source projection is
proved in ``retrieval_evaluation_w2_selection_projection.unit.test.py``.
"""

from __future__ import annotations

import ast
from itertools import combinations
import json
from pathlib import Path
import stat
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import canon, module_set_sha256, refused, sha
from common_lore_index_test_support.w2_selection_world import (
    ALLOCATION_PATH,
    REPO,
    SECRET_MARKERS,
    SelectionWorld,
    candidate_rows,
    edit_ledger,
    inventory_bytes,
)
import retrieval_evaluation_w2_bounded_cli as bounded_cli
import retrieval_evaluation_w2_council_intake as intake_module
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_source_attestation as attestation
import retrieval_evaluation_w2_source_screen as source_screen
import retrieval_supplement_primitives as primitives

CLEAR = {"semantic": "distinct", "exact": "distinct", "near_source": "distinct"}


@pytest.fixture
def sw(tmp_path: Path) -> SelectionWorld:
    return SelectionWorld(tmp_path.resolve())


def _expected(sw: SelectionWorld, eligible: set[str]) -> list[str]:
    """Independent selection: in each slot, the lowest lowercase-hex eligible commitment."""
    picks = []
    for slot in range(1, 13):
        choices = sorted(sw.commitment(index) for index in (2 * slot - 2, 2 * slot - 1))
        picks.append(next(commitment for commitment in choices if commitment in eligible))
    return picks


def _first(sw: SelectionWorld, slot: int) -> int:
    return min((2 * slot - 2, 2 * slot - 1), key=sw.commitment)


def _internal_key(sw: SelectionWorld, first: int, second: int) -> str:
    return "/".join(sorted((sw.commitment(first), sw.commitment(second))))


def test_reduce_and_select_emit_the_pinned_receipts(sw: SelectionWorld) -> None:
    ledger_raw = sw.ledger_raw()
    ledger = json.loads(ledger_raw)
    overlap_raw = sw.reduce(ledger_raw)
    overlap = json.loads(overlap_raw)
    assert overlap_raw == canon(overlap)
    assert set(overlap) == {"schema", "pair_ledger_sha256", "inventory_sha256", "history_sha256",
                            "pending_ledger_sha256", "protocol_sha256", "council_disposition_sha256",
                            "council_pairs_sha256", "source_attestation_sha256", "candidate_comparisons",
                            "internal_comparisons", "eligible"}
    assert overlap["schema"] == "cloe-w2-matched-overlap-v2" and overlap["pair_ledger_sha256"] == sha(ledger_raw)
    assert all(overlap[name] == ledger[name] for name in selection.PAIR_LEDGER_DIGESTS)
    assert overlap["inventory_sha256"] == sha(sw.inventory_raw)
    assert set(overlap["candidate_comparisons"]) == set(ledger["historic_pairs"]) == {
        sw.commitment(index) for index in range(24)}
    assert all(row == {"calibration_checked": 24, "prior_heldout_checked": 12, **CLEAR}
               for row in overlap["candidate_comparisons"].values())
    assert overlap["internal_comparisons"] == ledger["internal_pairs"]
    assert len(overlap["internal_comparisons"]) == 276
    assert overlap["eligible"] == list(intake_module.eligible_candidates(ledger)) == sorted(ledger["historic_pairs"])
    selection_raw = sw.select(overlap_raw)
    chosen = json.loads(selection_raw)
    assert selection_raw == canon(chosen)
    assert chosen == {"schema": "cloe-w2-matched-selection-v1", "inventory_sha256": sha(sw.inventory_raw),
                      "overlap_receipt_sha256": sha(overlap_raw), "allocation_sha256": sha(sw.allocation_raw),
                      "verdict": "eligible", "selected": _expected(sw, set(overlap["eligible"]))}
    assert [sw.rows[next(index for index in range(24) if sw.commitment(index) == commitment)]["slot"]
            for commitment in chosen["selected"]] == list(range(1, 13))


def test_candidate_comparisons_carry_the_worst_status_per_field(sw: SelectionWorld) -> None:
    target, hists = sw.commitment(6), sw.world.historical

    def edit(document: dict[str, Any]) -> None:
        rows = document["historic_pairs"][target]
        rows[hists[0]]["exact"] = "overlap"
        rows[hists[1]]["exact"] = "unresolved"
        rows[hists[2]]["near_source"] = "overlap"
        rows[hists[3]]["semantic"] = "overlap"

    overlap = json.loads(sw.reduce(edit_ledger(sw.ledger_raw(), edit)))
    assert overlap["candidate_comparisons"][target] == {
        "calibration_checked": 24, "prior_heldout_checked": 12, "semantic": "overlap", "exact": "unresolved",
        "near_source": "overlap"}
    assert target not in overlap["eligible"] and len(overlap["eligible"]) == 23


def test_an_internal_overlap_makes_both_candidates_ineligible(sw: SelectionWorld) -> None:
    first, second = _first(sw, 1), _first(sw, 2)
    sw.world.mark(sw.world.ipid(first, second), "overlap")
    overlap_raw = sw.reduce()
    overlap = json.loads(overlap_raw)
    assert overlap["internal_comparisons"][_internal_key(sw, first, second)]["semantic"] == "overlap"
    eligible = set(overlap["eligible"])
    assert eligible == {sw.commitment(index) for index in range(24)} - {sw.commitment(first), sw.commitment(second)}
    selected = json.loads(sw.select(overlap_raw))["selected"]
    assert selected[:2] == [sw.commitment(first ^ 1), sw.commitment(second ^ 1)]
    assert selected == _expected(sw, eligible)


@pytest.mark.parametrize("field", ["exact", "near_source"])
def test_an_internal_unresolved_makes_both_candidates_ineligible(sw: SelectionWorld, field: str) -> None:
    first, second = _first(sw, 4), _first(sw, 9)
    key = _internal_key(sw, first, second)
    overlap_raw = sw.reduce(edit_ledger(sw.ledger_raw(),
                                        lambda document: document["internal_pairs"][key].update({field: "unresolved"})))
    overlap = json.loads(overlap_raw)
    assert overlap["internal_comparisons"][key][field] == "unresolved"
    assert sw.commitment(first) not in overlap["eligible"] and sw.commitment(second) not in overlap["eligible"]
    assert len(overlap["eligible"]) == 22
    selected = json.loads(sw.select(overlap_raw))["selected"]
    assert selected[3] == sw.commitment(first ^ 1) and selected[8] == sw.commitment(second ^ 1)


def test_an_unfilled_slot_holds_the_cohort(sw: SelectionWorld) -> None:
    for index in (4, 5):
        sw.world.mark(sw.world.hpid(index, 0), "overlap")
    overlap_raw = sw.reduce()
    assert len(json.loads(overlap_raw)["eligible"]) == 22
    refused("w2_selection:unfilled_slot", lambda: sw.select(overlap_raw))


def test_fewer_than_twelve_eligible_candidates_is_refused(sw: SelectionWorld) -> None:
    hist = sw.world.historical[0]

    def edit(document: dict[str, Any]) -> None:
        for index in range(13):
            document["historic_pairs"][sw.commitment(index)][hist]["near_source"] = "unresolved"

    overlap_raw = sw.reduce(edit_ledger(sw.ledger_raw(), edit))
    assert len(json.loads(overlap_raw)["eligible"]) == 11
    refused("w2_selection:eligible_census", lambda: sw.select(overlap_raw))


def test_descriptor_order_is_lowercase_hex_then_canonical_bytes(sw: SelectionWorld, monkeypatch: Any) -> None:
    rows = list(reversed(sw.rows))
    ordered = selection.descriptor_order(rows)
    hexes = [selection.descriptor_commitment(row) for row in ordered]
    assert hexes == sorted(hexes) and all(value == value.lower() and len(value) == 64 for value in hexes)
    monkeypatch.setattr(selection, "descriptor_commitment", lambda _row: "0" * 64)
    assert selection.descriptor_order(rows) == sorted(rows, key=canon)
    assert selection.descriptor_order(rows) != rows


def test_reduce_refuses_wrong_pins_and_malformed_pair_ledgers(sw: SelectionWorld) -> None:
    ledger_raw = sw.ledger_raw()
    refused("w2_attestation:pending_ledger_digest",
            lambda: sw.reduce(ledger_raw, expected_pending_ledger=sha(b"generated other ledger")))
    refused("w2_selection:pair_ledger_disposition",
            lambda: sw.reduce(ledger_raw, expected_disposition=sha(b"generated other disposition")))
    key = _internal_key(sw, 0, 1)
    hist = sw.world.historical[0]
    edits: dict[str, Any] = {
        "w2_selection:pair_ledger_shape": lambda d: d.update(schema="cloe-w2-matched-pair-ledger-v1"),
        "w2_selection:pair_ledger:unknown_fields": lambda d: d.update(extra=1),
        "w2_selection:pair_ledger:missing_fields": lambda d: d.pop("council_pairs_sha256"),
        "w2_selection:pair_ledger_scope": lambda d: d.update(inventory_sha256=sha(b"generated inventory")),
        "w2_selection:pair_ledger_census": lambda d: d["internal_pairs"].pop(key),
        "w2_selection:pair_status": lambda d: d["internal_pairs"][key].update(semantic="unresolved"),
        "w2_selection:pair_status:unknown_fields": lambda d: d["historic_pairs"][sw.commitment(0)][hist].update(x=1),
    }
    for code, edit in edits.items():
        refused(code, lambda edit=edit: sw.reduce(edit_ledger(ledger_raw, edit)))
    refused("w2_selection:pair_status", lambda: sw.reduce(edit_ledger(
        ledger_raw, lambda d: d["historic_pairs"][sw.commitment(0)][hist].update(exact="maybe"))))
    refused("w2_selection:pair_ledger_census", lambda: sw.reduce(edit_ledger(
        ledger_raw, lambda d: d["historic_pairs"][sw.commitment(0)].pop(hist))))


def test_reduce_refuses_an_inventory_that_is_not_the_ledgers(sw: SelectionWorld) -> None:
    ledger_raw = sw.ledger_raw()
    refused("w2_selection:inventory:missing_fields",
            lambda: sw.reduce(ledger_raw, inventory_raw=canon({"candidates": sw.rows})))
    refused("w2_selection:inventory_shape",
            lambda: sw.reduce(ledger_raw, inventory_raw=inventory_bytes(sw.rows, "generated-other-schema")))
    refused("w2_selection:inventory_duplicate",
            lambda: sw.reduce(ledger_raw, inventory_raw=inventory_bytes(sw.rows[:23] + sw.rows[:1])))
    refused("w2_attestation:inventory_digest",
            lambda: sw.reduce(ledger_raw, inventory_raw=inventory_bytes(list(reversed(sw.rows)))))


def test_select_refuses_wrong_pins_inventories_and_allocations(sw: SelectionWorld) -> None:
    overlap_raw = sw.reduce()
    allocation = sw.allocation_raw
    refused("w2_selection:overlap_digest", lambda: selection.select(
        sw.inventory_raw, overlap_raw, allocation, expected_overlap=sha(b"x"), expected_allocation=sha(allocation)))
    refused("w2_selection:allocation_digest", lambda: selection.select(
        sw.inventory_raw, overlap_raw, allocation, expected_overlap=sha(overlap_raw), expected_allocation=sha(b"x")))
    refused("w2_selection:inventory_digest",
            lambda: sw.select(overlap_raw, inventory_raw=inventory_bytes(list(reversed(sw.rows)))))
    edited = json.loads(overlap_raw)
    edited["eligible"] = edited["eligible"][1:]
    refused("w2_selection:eligible_mismatch", lambda: sw.select(canon(edited)))
    edited = json.loads(overlap_raw)
    edited["internal_comparisons"].popitem()
    refused("w2_selection:overlap_census", lambda: sw.select(canon(edited)))
    edited = json.loads(overlap_raw)
    next(iter(edited["candidate_comparisons"].values()))["prior_heldout_checked"] = 11
    refused("w2_selection:comparison", lambda: sw.select(canon(edited)))
    for planned, code in ((list(range(1, 12)), "w2_selection:allocation_slots"),
                          ([*range(2, 13), 1], "w2_selection:allocation_slots"),
                          ([True, *range(2, 13)], "w2_selection:allocation_slots")):
        generated = canon({"schema": selection.ALLOCATION_SCHEMA, "planned_cases": [{"slot": s} for s in planned]})
        refused(code, lambda generated=generated: sw.select(overlap_raw, allocation_raw=generated))
    refused("w2_selection:allocation_shape",
            lambda: sw.select(overlap_raw, allocation_raw=canon({"schema": selection.ALLOCATION_SCHEMA})))


def test_select_refuses_a_candidate_outside_the_allocation_slots(tmp_path: Path) -> None:
    rows = candidate_rows()
    rows[3]["slot"] = 13
    sw = SelectionWorld(tmp_path.resolve(), rows)
    refused("w2_selection:slot", lambda: sw.select(sw.reduce()))


def test_the_allocation_pin_equals_the_binding_pin_and_the_in_tree_file() -> None:
    tree = ast.parse((REPO / "tools/retrieval_evaluation_matched_binding.py").read_bytes())
    pins = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
            and [getattr(target, "id", None) for target in node.targets] == ["APPROVED_ALLOCATION_SHA256"]]
    assert pins == [selection.APPROVED_ALLOCATION_SHA256] == [sha(ALLOCATION_PATH.read_bytes())]
    # Allocation v2 (ADR 0243); allocation v1 stays only as the binding's legacy pin for attempt 1.
    assert ALLOCATION_PATH.name == "cloe-v010-w2-matched-allocation-v2.json"
    assert selection.APPROVED_PENDING_LEDGER_SHA256 == attestation.APPROVED_PENDING_LEDGER_SHA256
    assert selection.APPROVED_DISPOSITION_SHA256 == intake_module.APPROVED_DISPOSITION_SHA256


# --- CLI ------------------------------------------------------------------------------------------------------


def _argv(paths: dict[str, Path], out: Path) -> list[str]:
    argv = []
    for name in ("pending-ledger", "pair-ledger", "inventory", "history", "allocation"):
        argv += [f"--{name}", str(paths[name])]
    for name in ("overlap-output", "selection-output", "projection-output", "source-root"):
        argv += [f"--{name}", str(out / name)]
    return argv


def _pin(sw: SelectionWorld, monkeypatch: Any) -> None:
    monkeypatch.setattr(selection, "APPROVED_PENDING_LEDGER_SHA256", sw.world.ledger)
    monkeypatch.setattr(selection, "APPROVED_DISPOSITION_SHA256", sw.disposition_sha256())


def test_the_cli_writes_exclusive_outputs_and_prints_only_digests_and_counts(
        sw: SelectionWorld, tmp_path: Path, monkeypatch: Any, capsys: Any) -> None:
    root = tmp_path.resolve()
    paths = sw.files(root)
    out = root / "out"
    out.mkdir()
    _pin(sw, monkeypatch)
    argv = _argv(paths, out)
    assert selection.main(argv) == 0
    first = capsys.readouterr()
    summary = json.loads(first.out)
    assert first.err == "" and first.out.count("\n") == 1 and first.out == canon(summary).decode() + "\n"
    assert set(summary) == {"allocation_sha256", "eligible", "generation_counts", "historical_pairs",
                            "internal_pairs", "overlap_receipt_sha256", "pair_ledger_sha256", "selected",
                            "selection_sha256", "source_commitment_sha256", "source_projection_sha256", "tool_sha256"}
    documents = {name: (out / name).read_bytes() for name in ("overlap-output", "selection-output",
                                                                "projection-output")}
    receipt = json.loads(documents["projection-output"])
    assert summary["pair_ledger_sha256"] == sha(paths["pair-ledger"].read_bytes())
    assert summary["overlap_receipt_sha256"] == sha(documents["overlap-output"])
    assert summary["selection_sha256"] == sha(documents["selection-output"]) == receipt["selection_sha256"]
    assert summary["source_projection_sha256"] == sha(documents["projection-output"])
    assert summary["source_commitment_sha256"] == receipt["source_commitment_sha256"]
    assert summary["allocation_sha256"] == selection.APPROVED_ALLOCATION_SHA256
    assert (summary["eligible"], summary["selected"], summary["historical_pairs"], summary["internal_pairs"]) == (
        24, 12, 864, 276)
    assert summary["generation_counts"] == receipt["generation_counts"]
    assert summary["tool_sha256"] == module_set_sha256(selection, intake_module, attestation, source_screen,
                                                       bounded_cli, primitives)
    for name in documents:
        assert stat.S_IMODE((out / name).stat().st_mode) == 0o600
    tree = out / "source-root"
    for path in [tree, *tree.rglob("*")]:
        assert stat.S_IMODE(path.stat().st_mode) == (0o700 if path.is_dir() else 0o600)
    emitted = first.out + b"".join(documents.values()).decode()
    emitted += "".join(path.read_text() for path in tree.rglob("*") if path.is_file())
    for secret in (*SECRET_MARKERS, "fixture/", str(root), "generated-candidate"):
        assert secret not in first.out and secret not in b"".join(documents.values()).decode()
    assert not any(marker in emitted for marker in SECRET_MARKERS)
    before = {name: (out / name).read_bytes() for name in documents}
    assert selection.main(argv) == 2
    again = capsys.readouterr()
    assert again.out == "" and again.err == "retrieval_evaluation_w2_selection refused: w2_selection:output_exists\n"
    assert {name: (out / name).read_bytes() for name in documents} == before


def test_a_cli_hold_keeps_only_the_overlap_receipt(sw: SelectionWorld, tmp_path: Path, monkeypatch: Any,
                                                   capsys: Any) -> None:
    for index in (22, 23):
        sw.world.mark(sw.world.hpid(index, 5), "overlap")
    root = tmp_path.resolve()
    paths = sw.files(root)
    out = root / "out"
    out.mkdir()
    _pin(sw, monkeypatch)
    assert selection.main(_argv(paths, out)) == 2
    held = capsys.readouterr()
    assert held.out == "" and held.err == "retrieval_evaluation_w2_selection refused: w2_selection:unfilled_slot\n"
    assert sorted(path.name for path in out.iterdir()) == ["overlap-output"]
    assert stat.S_IMODE((out / "overlap-output").stat().st_mode) == 0o600
    assert len(json.loads((out / "overlap-output").read_bytes())["eligible"]) == 22


@pytest.mark.parametrize(("option", "alias"), [("selection-output", "overlap-output"),
                                               ("projection-output", "source-root/projection"),
                                               ("source-root", "overlap-output/tree")])
def test_duplicate_or_nested_outputs_are_refused_before_any_write(
        sw: SelectionWorld, tmp_path: Path, monkeypatch: Any, capsys: Any, option: str, alias: str) -> None:
    root = tmp_path.resolve()
    paths = sw.files(root)
    out = root / "out"
    out.mkdir()
    _pin(sw, monkeypatch)
    argv = _argv(paths, out)
    argv[argv.index(f"--{option}") + 1] = str(out / alias)
    assert selection.main(argv) == 2
    refusal = capsys.readouterr()
    assert refusal.out == ""
    assert refusal.err == "retrieval_evaluation_w2_selection refused: w2_selection:output_overlap\n"
    assert list(out.iterdir()) == []


def test_cli_refusals_echo_no_path(sw: SelectionWorld, tmp_path: Path, capsys: Any) -> None:
    root = tmp_path.resolve()
    paths = sw.files(root)
    out = root / "out"
    out.mkdir()
    assert selection.main(_argv(paths, out)) == 2
    refusal = capsys.readouterr()
    assert refusal.out == ""
    assert refusal.err == "retrieval_evaluation_w2_selection refused: w2_attestation:pending_ledger_digest\n"
    assert list(out.iterdir()) == []
    assert selection.main(["--pending-ledger", str(paths["pending-ledger"])]) == 2
    refusal = capsys.readouterr()
    assert refusal.err == "retrieval_evaluation_w2_selection refused: usage\n" and str(root) not in refusal.err


def test_internal_pairs_are_keyed_in_ledger_order(sw: SelectionWorld) -> None:
    overlap = json.loads(sw.reduce())
    assert set(overlap["internal_comparisons"]) == {
        f"{left}/{right}" for left, right in combinations(sorted(sw.commitment(i) for i in range(24)), 2)}
