"""Prove W2-SUPP-1 ``screen-inputs`` and ``census`` on a generated base world (ADR 0242 decision 3).

The world is ``common_lore_index_test_support.w2_replacement_world``; the new ledger and inventory come from the real
``ledger``. The tests pin the verbatim carry of the 54 carried cases and their body bytes, the new-case eligibility
rule, the readback, the compose precondition (every carried pair keeps its attested status), and the census against
the attestation's own census.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import stat

import pytest

from common_lore_index_test_support.w2_council_intake_world import canon, descriptor, refused, sha
from common_lore_index_test_support.w2_replacement_world import ReplacementWorld
import retrieval_evaluation_w2_replacement_pool as pool
import retrieval_evaluation_w2_replacement_screen as screen
import retrieval_evaluation_w2_source_attestation as attestation
from retrieval_evaluation_w2_source_screen import BASES, classify, read_screen_inputs, screen_text


@pytest.fixture
def world(tmp_path: Path) -> ReplacementWorld:
    return ReplacementWorld(tmp_path)


def ledger(world: ReplacementWorld) -> pool.Replacement:
    return pool.build_ledger(world.world.pending_raw, world.world.inventory_raw, world.exclusions,
                             world.set_raw("A"), world.set_raw("B"), history_raw=world.world.history_raw,
                             catalog_raw=world.catalog_raw, expected_base_sha256=world.world.ledger)


def build(world: ReplacementWorld, result: pool.Replacement, *, target: Path | None = None,
          base_screen: bytes | None = None, new_ledger: bytes | None = None) -> screen.ScreenInputs:
    return screen.build_screen_inputs(
        world.world.pending_raw, base_screen if base_screen is not None else world.screen_raw, world.world.bodies,
        new_ledger if new_ledger is not None else result.ledger_raw, result.inventory_raw,
        expected_base_sha256=world.world.ledger, target=target or world.root / "new-bodies")


def test_carried_cases_and_their_bodies_are_copied_verbatim(world: ReplacementWorld) -> None:
    result = ledger(world)
    built = build(world, result)
    document = json.loads(built.raw)
    assert built.raw == canon(document)
    assert document["schema"] == "cloe-w2-body-screen-inputs-v1"
    assert document["pending_ledger_sha256"] == sha(result.ledger_raw)
    carried = set(result.retained) | set(world.world.historical)
    assert set(document["cases"]) == carried | set(result.added) and not set(world.withdrawn) & set(document["cases"])
    target = world.root / "new-bodies"
    for commitment in carried:
        entry = document["cases"][commitment]
        assert entry == world.world.screen["cases"][commitment]
        for record in entry["records"]:
            assert (target / record["body"]).read_bytes() == (world.world.bodies / record["body"]).read_bytes()
    assert (built.carried, built.added) == (54, 6)
    assert built.bodies_written == sum(len(row["source_records"]) for rows in world.sets.values() for row in rows)
    assert stat.S_IMODE(target.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(path.stat().st_mode) == (0o700 if path.is_dir() else 0o600)
               for path in target.rglob("*"))


def test_new_cases_follow_the_inventory_eligibility_rule(world: ReplacementWorld) -> None:
    result = ledger(world)
    cases = json.loads(build(world, result).raw)["cases"]
    target = world.root / "new-bodies"
    for rows in world.sets.values():
        for row in rows:
            commitment = descriptor(row)
            entry = cases[commitment]
            expected = [(record["binding"], record["relative_path"],
                         record["binding"] in ("core", "companion") and record["binding"] in row["selected_bindings"]
                         and record["role"] == "eligible") for record in row["source_records"]]
            assert [(record["binding"], record["path"], record["eligible"]) for record in entry["records"]] == expected
            for index, (record, source) in enumerate(zip(entry["records"], row["source_records"], strict=True)):
                assert record["body"] == f"w2-replacement/{commitment}/{index}"
                assert (target / record["body"]).read_bytes() == source["content"].encode()
            assert entry["gold_locators"] == [{"binding": gold["binding"], "path": gold["relative_path"]}
                                              for gold in row["gold_targets"]]
    slot1 = cases[descriptor(world.sets["A"][0])]["records"]
    assert [record["eligible"] for record in slot1] == [True, False]
    assert not any(record["eligible"] for record in cases[descriptor(world.sets["B"][2])]["records"])


def test_a_generated_record_of_a_new_case_is_ineligible_and_bodiless(world: ReplacementWorld) -> None:
    row = dict(world.sets["A"][0])
    row["source_records"] = [*row["source_records"],
                             {**row["source_records"][0], "relative_path": "fixture/da01/generated/run.sh"}]
    (world.root / "scratch").mkdir()
    entry = screen._new_case("a" * 64, row, world.root / "scratch")
    assert entry["records"][-1] == {"binding": "core", "path": "fixture/da01/generated/run.sh", "eligible": False,
                                    "body": None}
    assert not (world.root / "scratch" / "w2-replacement" / ("a" * 64) / "2").exists()


def test_an_unreadable_base_body_stays_absent_and_unreadable(world: ReplacementWorld) -> None:
    result = ledger(world)
    historical = world.world.hists[0]
    body = world.world.screen["cases"][historical]["records"][0]["body"]
    (world.world.bodies / body).unlink()
    built = build(world, result)
    assert not (world.root / "new-bodies" / body).exists()
    new = read_screen_inputs(built.raw, ledger_sha256=sha(result.ledger_raw),
                             commitments=frozenset(json.loads(built.raw)["cases"]),
                             body_root=world.root / "new-bodies")
    assert not new[historical].readable
    assert built.bodies_copied == len({record["body"] for commitment in set(result.retained)
                                       | set(world.world.historical)
                                       for record in world.world.screen["cases"][commitment]["records"]}) - 1


def test_every_carried_pair_keeps_its_attested_status(world: ReplacementWorld) -> None:
    """The compose precondition: ``(basis, exact, near_source)`` of the 801 carried pairs is unchanged."""
    result = ledger(world)
    built = build(world, result)
    base = read_screen_inputs(world.screen_raw, ledger_sha256=world.world.ledger,
                              commitments=frozenset(world.world.cands + world.world.hists),
                              body_root=world.world.bodies)
    new = read_screen_inputs(built.raw, ledger_sha256=sha(result.ledger_raw),
                             commitments=frozenset(json.loads(built.raw)["cases"]),
                             body_root=world.root / "new-bodies")
    retained = sorted(result.retained)
    pairs = [(left, right) for left in retained for right in world.world.historical]
    pairs += [(left, right) for index, left in enumerate(retained) for right in retained[index + 1:]]
    assert len(pairs) == 801
    assert all(classify(base[left], base[right]) == classify(new[left], new[right]) for left, right in pairs)


def test_a_carried_body_under_the_reserved_component_is_refused(world: ReplacementWorld) -> None:
    result = ledger(world)
    retained = result.retained[0]
    record = world.world.screen["cases"][retained]["records"][0]
    (world.world.bodies / "w2-replacement").mkdir()
    (world.world.bodies / "w2-replacement" / "x").write_bytes((world.world.bodies / record["body"]).read_bytes())
    record["body"] = "w2-replacement/x"
    refused("w2_replacement:body_path", lambda: build(world, result))
    assert not (world.root / "new-bodies").exists()


def test_the_scope_and_output_root_are_checked(world: ReplacementWorld) -> None:
    result = ledger(world)
    refused("w2_replacement:screen_scope", lambda: build(world, result, new_ledger=world.world.pending_raw))
    (world.root / "taken").mkdir()
    refused("w2_replacement:output_root", lambda: build(world, result, target=world.root / "taken"))
    refused("w2_attestation:pending_ledger_digest", lambda: screen.build_screen_inputs(
        world.world.pending_raw, world.screen_raw, world.world.bodies, result.ledger_raw, result.inventory_raw,
        expected_base_sha256=sha(b"other"), target=world.root / "new-bodies"))


def test_a_changed_body_fails_the_candidate_body_readback(world: ReplacementWorld,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    result = ledger(world)
    original = screen._new_case

    def flipped(commitment: str, row: dict, root: Path) -> dict:
        entry = original(commitment, row, root)
        for record in entry["records"]:
            record["eligible"] = False
        return entry

    monkeypatch.setattr(screen, "_new_case", flipped)
    refused("w2_replacement:candidate_bodies", lambda: build(world, result))


# --- census --------------------------------------------------------------------------------------------------


def test_census_equals_the_attestation_census_on_the_base_world(world: ReplacementWorld) -> None:
    counts = screen.census(world.world.pending_raw, world.world.inventory_raw, world.world.history_raw,
                           world.screen_raw, world.world.bodies, expected_ledger_sha256=world.world.ledger)
    built = world.world.attest()
    assert counts == {"basis": {basis: built.census[basis] for basis in BASES},
                      "pending_ledger_sha256": world.world.ledger, "inventory_sha256": sha(world.world.inventory_raw),
                      "screen_inputs_sha256": sha(world.screen_raw)}
    assert counts["basis"] == {"body_screen": 825, "identity_screen": 88, "no_source_records": 227}


def test_census_over_the_new_ledger_counts_every_pair_without_the_825_gate(world: ReplacementWorld) -> None:
    result = ledger(world)
    built = build(world, result)
    printed = screen.census(result.ledger_raw, result.inventory_raw, world.world.history_raw, built.raw,
                            world.root / "new-bodies", expected_ledger_sha256=sha(result.ledger_raw))
    assert (printed["pending_ledger_sha256"], printed["inventory_sha256"], printed["screen_inputs_sha256"]) == (
        sha(result.ledger_raw), sha(result.inventory_raw), sha(built.raw))
    counts = printed["basis"]
    assert list(counts) == list(BASES) and sum(counts.values()) == attestation.PAIRS
    ledger_view = attestation.read_pending_ledger(result.ledger_raw, expected_sha256=sha(result.ledger_raw),
                                                  expected_protocol_sha256=attestation.APPROVED_PROTOCOL_SHA256)
    cases = read_screen_inputs(built.raw, ledger_sha256=sha(result.ledger_raw),
                               commitments=frozenset(ledger_view.candidates + ledger_view.historical),
                               body_root=world.root / "new-bodies")
    independent = Counter(classify(cases[left], cases[right]).basis for _, left, right in ledger_view.pairs())
    assert counts == {basis: independent[basis] for basis in BASES}
    # Attempt 2's census, a fixed literal: ``attestation.BODY_SCREEN_PAIRS`` moves to the new census at P1.
    assert counts["body_screen"] != 825


def test_census_is_bound_to_its_ledger_and_the_candidate_bodies(world: ReplacementWorld) -> None:
    result = ledger(world)
    built = build(world, result)
    refused("w2_attestation:pending_ledger_digest", lambda: screen.census(
        result.ledger_raw, result.inventory_raw, world.world.history_raw, built.raw, world.root / "new-bodies",
        expected_ledger_sha256=world.world.ledger))
    document = json.loads(built.raw)
    document["cases"][descriptor(world.sets["A"][0])]["records"][0]["eligible"] = False
    refused("w2_attestation:candidate_bodies", lambda: screen.census(
        result.ledger_raw, result.inventory_raw, world.world.history_raw, canon(document), world.root / "new-bodies",
        expected_ledger_sha256=sha(result.ledger_raw)))


def test_the_shared_eligibility_predicate_is_the_attestations_inventory_rule(world: ReplacementWorld) -> None:
    # Finding 4: ``body_eligible`` must agree with the inline copy in ``inventory_screen_digests``.
    rows = [*world.rows, *world.sets["A"], *world.sets["B"]]
    variants = []
    for row in rows:
        for selected in (row["selected_bindings"], ["core"], ["companion"], ["feeds"], []):
            for role in (None, "eligible", "distractor"):
                records = [{**record, "role": role or record["role"]} for record in row["source_records"]]
                variants.append({**row, "selected_bindings": selected, "source_records": records})
    assert any(screen.body_eligible(record, row["selected_bindings"])
               for row in variants for record in row["source_records"])
    assert any(not screen.body_eligible(record, row["selected_bindings"]) and record["role"] == "eligible"
               and record["binding"] in ("core", "companion") for row in variants for record in row["source_records"])
    for row in variants:
        expected = sorted(sha(record["content"].encode()) for record in row["source_records"]
                          if screen.body_eligible(record, row["selected_bindings"])
                          and screen_text(record["content"].encode()) is not None)
        assert attestation.inventory_screen_digests(row) == expected
