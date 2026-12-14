"""Prove W2-SUPP-1 ``ledger`` on a generated base world (ADR 0242 decision 1; W2 supplement spec).

The world is ``common_lore_index_test_support.w2_replacement_world``: the council-intake world over 24 real-contract
rows, the six slot 1, 4 and 10 rows withdrawn by a generated exclusions document, and two passing draft sets fitted to
allocation v2. The tests pin the retained-row identity, the I4 in-place inventory order (ruling R5) and its refusal, the
ledger key carry, the readback and every refusal. The lint re-run and probe-receipt consumption that precede the build
are the CLI's (``retrieval_evaluation_w2_replacement.unit.test``).
"""

from __future__ import annotations

import copy
from itertools import combinations
import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import World, canon, descriptor, refused, sha
from common_lore_index_test_support.w2_replacement_world import (
    SLOTS,
    WITHDRAWN_INDICES,
    ReplacementWorld,
    draft_set,
    exclusions_bytes,
)
from common_lore_index_test_support.w2_selection_world import source
import retrieval_evaluation_w2_replacement_pool as pool
from retrieval_evaluation_w2_selection import INVENTORY_SCHEMA, inventory_rows
import retrieval_evaluation_w2_source_attestation as attestation


@pytest.fixture
def world(tmp_path: Path) -> ReplacementWorld:
    return ReplacementWorld(tmp_path)


def build(world: ReplacementWorld, **overrides: Any) -> pool.Replacement:
    arguments: dict[str, Any] = {
        "base_ledger_raw": world.world.pending_raw, "base_inventory_raw": world.world.inventory_raw,
        "exclusions_raw": world.exclusions, "set_a_raw": world.set_raw("A"), "set_b_raw": world.set_raw("B"),
        "expected_base_sha256": world.world.ledger,
    }
    arguments.update(overrides)
    return pool.build_ledger(**arguments)


def test_the_base_pin_is_attempt_2s_ledger_literal() -> None:
    assert pool.BASE_PENDING_LEDGER_SHA256 == (
        "sha256:dcf19d0eb7a688004c303369e7ae2624b1fb4cf893c5899e4bef640484277d39")
    assert pool.REPLACED_SLOTS == (1, 4, 10) and pool.SETS == ("A", "B")


def expected_inventory(world: ReplacementWorld) -> list[dict[str, Any]]:
    """I4: base order, slot s's withdrawn positions taking A_s then B_s."""
    queues = {slot: [world.sets["A"][index], world.sets["B"][index]] for index, slot in enumerate(SLOTS)}
    return [queues[row["slot"]].pop(0) if index in WITHDRAWN_INDICES else row for index, row in enumerate(world.rows)]


def test_ledger_replaces_the_withdrawn_rows_in_place_a_before_b(world: ReplacementWorld) -> None:
    result = build(world)
    inventory = json.loads(result.inventory_raw)
    assert result.inventory_raw == canon(inventory) and inventory["schema"] == INVENTORY_SCHEMA
    rows = inventory["candidates"]
    assert rows == expected_inventory(world)
    assert [row["slot"] for row in rows] == [row["slot"] for row in world.rows]
    base = {descriptor(row): row for row in world.rows}
    retained = [row for index, row in enumerate(rows) if index not in WITHDRAWN_INDICES]
    assert all(canon(row) == canon(base[descriptor(row)]) for row in retained)
    assert sorted(map(descriptor, retained)) == world.retained() == list(result.retained)
    expected_new = [world.sets[name][index] for index in range(3) for name in "AB"]
    assert [rows[index] for index in WITHDRAWN_INDICES] == expected_new
    assert list(result.added) == [descriptor(row) for row in expected_new]
    assert result.withdrawn == frozenset(world.withdrawn) and not set(world.withdrawn) & set(map(descriptor, rows))


def test_any_other_inventory_order_is_refused(world: ReplacementWorld) -> None:
    base = pool.read_base(world.world.pending_raw, world.world.inventory_raw, expected_ledger_sha256=world.world.ledger)
    withdrawn = pool.withdrawn_commitments(base, world.exclusions)
    by_set = {name: tuple(world.sets[name]) for name in "AB"}
    rows = expected_inventory(world)
    pool.check_order(base, withdrawn, by_set, rows)
    swapped = list(rows)
    swapped[0], swapped[1] = swapped[1], swapped[0]
    moved = list(rows)
    moved[2], moved[3] = moved[3], moved[2]
    for candidate in (swapped, moved, rows[:-1], [*rows[:2], world.sets["A"][1], *rows[3:]]):
        refused("w2_replacement:inventory_order", lambda candidate=candidate: pool.check_order(
            base, withdrawn, by_set, candidate))


@pytest.mark.parametrize("wrong", ["a_b_swapped", "retained_moved", "draft_twice"])
def test_the_read_back_refuses_a_wrong_inventory_that_in_place_and_check_order_both_missed(
        world: ReplacementWorld, monkeypatch: pytest.MonkeyPatch, wrong: str) -> None:
    # Finding 3: with ``in_place`` wrong and ``check_order`` disabled, only the independent read-back can refuse.
    original = pool.in_place

    def wrong_in_place(*args: Any) -> list[dict[str, Any]]:
        rows = original(*args)
        if wrong == "a_b_swapped":
            rows[0], rows[1] = rows[1], rows[0]
        elif wrong == "retained_moved":
            rows[2], rows[4] = rows[4], rows[2]
        else:
            rows[1] = rows[0]
        return rows

    monkeypatch.setattr(pool, "in_place", wrong_in_place)
    monkeypatch.setattr(pool, "check_order", lambda *args: None)
    refused("w2_replacement:inventory_order", lambda: build(world))


def test_the_read_back_accepts_exactly_the_built_order(world: ReplacementWorld) -> None:
    result = build(world)
    pool.read_back_order(world.world.inventory_raw, result.withdrawn, world.set_raw("A"), world.set_raw("B"),
                         result.inventory_raw)
    rows = json.loads(result.inventory_raw)["candidates"]
    for candidate in ([rows[1], rows[0], *rows[2:]], rows[:-1], [*rows, rows[-1]]):
        raw = canon({"schema": INVENTORY_SCHEMA, "candidates": candidate})
        refused("w2_replacement:inventory_order", lambda raw=raw: pool.read_back_order(
            world.world.inventory_raw, result.withdrawn, world.set_raw("A"), world.set_raw("B"), raw))
    refused("w2_replacement:inventory_order", lambda: pool.read_back_order(
        world.world.inventory_raw, result.withdrawn, world.set_raw("B"), world.set_raw("A"), result.inventory_raw))


def test_the_new_ledger_carries_the_base_keys_and_rebuilds_the_pair_maps(world: ReplacementWorld) -> None:
    result = build(world)
    base, new = json.loads(world.world.pending_raw), json.loads(result.ledger_raw)
    assert result.ledger_raw == canon(new)
    assert set(new) == set(pool.LEDGER_FIELDS)
    for key in ("schema", "status", "protocol_sha256", "history_sha256"):
        assert new[key] == base[key]
    assert new["inventory_sha256"] == sha(result.inventory_raw)
    candidates = sorted(world.retained() + list(result.added))
    assert new["historic_pairs"] == {left: {right: "pending" for right in world.world.historical}
                                     for left in candidates}
    assert new["internal_pairs"] == {f"{left}/{right}": "pending" for left, right in combinations(candidates, 2)}
    ledger = attestation.read_pending_ledger(result.ledger_raw, expected_sha256=sha(result.ledger_raw),
                                             expected_protocol_sha256=attestation.APPROVED_PROTOCOL_SHA256)
    assert len(ledger.pairs()) == attestation.PAIRS and ledger.historical == tuple(world.world.historical)
    assert set(attestation.read_inventory(result.inventory_raw, ledger)) == set(candidates)
    assert set(inventory_rows(result.inventory_raw)) == set(candidates)


def test_the_summary_prints_digests_and_counts_only(world: ReplacementWorld) -> None:
    result = build(world)
    summary = pool.ledger_summary(result, [("set_a", world.set_raw("A"))])
    assert summary == {"set_a_sha256": sha(world.set_raw("A")), "inventory_sha256": sha(result.inventory_raw),
                       "pending_ledger_sha256": sha(result.ledger_raw), "retained": 18, "withdrawn": 6, "added": 6}


def test_the_inventory_digest_follows_the_base_order(tmp_path: Path) -> None:
    for name in ("first", "second"):
        (tmp_path / name).mkdir()
    world = ReplacementWorld(tmp_path / "first")
    first = build(world)
    ordered = sorted(world.rows, key=descriptor)
    world.rows = ordered
    world.world = World(tmp_path / "second", rows=copy.deepcopy(ordered), inventory_schema=INVENTORY_SCHEMA)
    world.withdrawn = [descriptor(row) for row in ordered if row["slot"] in SLOTS]
    world.exclusions = exclusions_bytes(world.withdrawn)
    second = build(world)
    assert sorted(first.retained) == sorted(second.retained) and first.added == second.added
    assert first.inventory_raw != second.inventory_raw
    slots = [row["slot"] for row in json.loads(second.inventory_raw)["candidates"]]
    assert slots == [row["slot"] for row in ordered]


# --- base refusals -------------------------------------------------------------------------------------------


def test_the_base_ledger_and_inventory_are_digest_bound(world: ReplacementWorld) -> None:
    refused("w2_attestation:pending_ledger_digest", lambda: build(world, expected_base_sha256=sha(b"other")))
    tampered = canon({"schema": INVENTORY_SCHEMA,
                      "candidates": world.rows[:-1] + [dict(world.rows[-1], question="generated other question")]})
    assert tampered != world.world.inventory_raw and len(inventory_rows(tampered)) == 24
    refused("w2_attestation:inventory_digest", lambda: build(world, base_inventory_raw=tampered))


def _ledger_with(world: ReplacementWorld, edit: Any) -> bytes:
    document = json.loads(world.world.pending_raw)
    edit(document)
    return canon(document)


def test_an_unknown_ledger_key_or_mixed_pair_values_are_refused(world: ReplacementWorld) -> None:
    extra = _ledger_with(world, lambda document: document.update(created="generated"))
    refused("w2_replacement:ledger_keys", lambda: build(world, base_ledger_raw=extra, expected_base_sha256=sha(extra)))
    first = world.world.candidates[0]

    def mixed(document: dict[str, Any]) -> None:
        document["historic_pairs"][first][world.world.historical[0]] = "settled"

    raw = _ledger_with(world, mixed)
    refused("w2_replacement:ledger_values", lambda: build(world, base_ledger_raw=raw, expected_base_sha256=sha(raw)))


# --- withdrawn ---------------------------------------------------------------------------------------------


def test_the_withdrawn_set_must_be_exactly_the_slot_1_4_10_rows(world: ReplacementWorld) -> None:
    five = exclusions_bytes(world.withdrawn[:5])
    refused("w2_replacement:withdrawn", lambda: build(world, exclusions_raw=five))
    other = exclusions_bytes(world.withdrawn[:5] + [descriptor(world.rows[2])])
    refused("w2_replacement:withdrawn", lambda: build(world, exclusions_raw=other))
    stranger = exclusions_bytes([*world.withdrawn, "f" * 64])
    refused("w2_replacement:withdrawn", lambda: build(world, exclusions_raw=stranger))
    refused("w2_replacement:withdrawn", lambda: build(world, exclusions_raw=world.exclusions + b" "))


def test_incompatible_rows_withdraw_nothing_but_must_name_candidates(world: ReplacementWorld) -> None:
    within = exclusions_bytes(world.withdrawn, incompatible=[[descriptor(world.rows[2]), descriptor(world.rows[3])]])
    assert len(build(world, exclusions_raw=within).retained) == 18
    outside = exclusions_bytes(world.withdrawn, incompatible=[[descriptor(world.rows[2]), "e" * 64]])
    refused("w2_replacement:withdrawn", lambda: build(world, exclusions_raw=outside))


# --- draft sets ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("slots", [(1, 4), (1, 4, 10, 10), (1, 4, 11), (4, 4, 10), (1, 10, 4), (10, 4, 1)])
def test_a_set_needs_exactly_one_draft_per_replaced_slot_in_slot_order(world: ReplacementWorld,
                                                                        slots: tuple[int, ...]) -> None:
    rows = [dict(world.sets["A"][SLOTS.index(slot) if slot in SLOTS else 0], slot=slot) for slot in slots]
    refused("w2_replacement:drafts", lambda: build(world, set_a_raw=draft_set("A", rows)))


def test_a_set_is_the_probes_draft_set_format_under_its_own_label(world: ReplacementWorld) -> None:
    # Ruling (d): one format, ``cloe-w2-replacement-draft-set-v1``; the inventory envelope is no longer read.
    rows = world.sets["A"]
    refused("w2_replacement:drafts", lambda: build(world, set_a_raw=draft_set("A", rows, schema="other")))
    refused("w2_replacement:drafts", lambda: build(world, set_a_raw=draft_set("B", rows)))
    refused("w2_replacement:drafts", lambda: build(world, set_b_raw=draft_set("A", world.sets["B"])))
    refused("w2_replacement:drafts:unknown_fields", lambda: build(world, set_a_raw=draft_set("A", rows, extra=1)))
    refused("w2_replacement:drafts:unknown_fields",
            lambda: build(world, set_a_raw=canon({"schema": INVENTORY_SCHEMA, "candidates": rows})))
    refused("w2_replacement:drafts:missing_fields",
            lambda: build(world, set_a_raw=canon({"schema": INVENTORY_SCHEMA, "set": "A"})))


def test_each_draft_must_hold_the_row_contract_and_no_generated_path(world: ReplacementWorld) -> None:
    world.sets["B"][1]["extra"] = "generated"
    refused("w2_catalog:row:unknown_fields", lambda: build(world))
    del world.sets["B"][1]["extra"]
    world.sets["B"][1]["source_records"].append(
        source("companion", "fixture/db04/generated/out.txt", 1, "distractor", "generated build output\n"))
    refused("w2_replacement:generated", lambda: build(world))


def test_a_draft_commitment_must_be_new(world: ReplacementWorld) -> None:
    world.sets["B"][0] = copy.deepcopy(world.sets["A"][0])
    refused("w2_replacement:commitment", lambda: build(world))
    world.sets["B"][0] = copy.deepcopy(world.rows[0])
    refused("w2_replacement:commitment", lambda: build(world))


def test_a_draft_commitment_aliasing_a_historical_hex_is_refused(world: ReplacementWorld,
                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    historical = world.world.historical[0]
    assert historical.startswith("sha256:")
    original = pool.descriptor_commitment
    target = descriptor(world.sets["A"][1])
    monkeypatch.setattr(pool, "descriptor_commitment",
                        lambda row: historical.removeprefix("sha256:") if original(row) == target else original(row))
    refused("w2_replacement:commitment", lambda: build(world))
