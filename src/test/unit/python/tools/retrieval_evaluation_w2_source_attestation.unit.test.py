"""Prove W2-BUILD-2 source attestation v2 on a generated 24 x 36 world (ADR 0240 decision 4).

The world is ``common_lore_index_test_support.w2_council_intake_world``: all 1,140 pairs, with 825 body-screen,
88 identity-screen and 227 no-source pairs. The tests pin the pair-ID and descriptor encodings, the basis census,
the ported body screen, the identity and no-source checks, and the refusal of every uncomputable or tampered status.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
import dataclasses
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import (
    GENERATED_BODY_SCREEN,
    World,
    canon,
    module_set_sha256,
    refused,
    sha,
    tampered,
    words,
)
import retrieval_evaluation_w2_bounded_cli as bounded_cli
import retrieval_evaluation_w2_source_attestation as attestation
import retrieval_evaluation_w2_source_screen as source_screen
import retrieval_supplement_primitives as primitives


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    """The generated world, attested at its own census: the module's ``BODY_SCREEN_PAIRS`` moves at P1 (W2-SUPP-4)."""
    monkeypatch.setattr(attestation, "BODY_SCREEN_PAIRS", GENERATED_BODY_SCREEN)
    return World(tmp_path)


# --- identities ----------------------------------------------------------------------------------------------


def test_pair_id_and_descriptor_known_answers_follow_the_literal_encoding() -> None:
    ledger = "sha256:" + "ab" * 32
    literal = (b'{"ledger":"sha256:' + b"ab" * 32 + b'","pair":["historical","' + b"1" * 64 + b'","'
               + b"2" * 64 + b'"]}')
    assert attestation.pair_id(ledger, "historical", "1" * 64, "2" * 64) == hashlib.sha256(literal).hexdigest()
    row = {"b": 1, "a": "é"}
    raw = b'{"a":"\\u00e9","b":1}'
    assert attestation.descriptor_commitment(row) == hashlib.sha256(len(raw).to_bytes(8, "big") + raw).hexdigest()
    refused("w2_attestation:pair_id_input", lambda: attestation.pair_id(ledger, "other", "1" * 64, "2" * 64))


def test_pair_ids_hash_prefixed_commitments_verbatim_and_stay_bare_hex() -> None:
    ledger = "sha256:" + "ab" * 32
    candidate, historical = "1" * 64, "sha256:" + "2" * 64
    literal = (b'{"ledger":"' + ledger.encode() + b'","pair":["historical","' + candidate.encode() + b'","'
               + historical.encode() + b'"]}')
    identifier = attestation.pair_id(ledger, "historical", candidate, historical)
    assert identifier == hashlib.sha256(literal).hexdigest() and attestation.is_pair_id(identifier)
    assert identifier != attestation.pair_id(ledger, "historical", candidate, "2" * 64)
    assert identifier != attestation.pair_id(ledger, "historical", "sha256:" + candidate, historical)
    assert attestation.is_commitment(historical) and not attestation.is_pair_id(historical)


@pytest.mark.parametrize("spelling", [
    "SHA256:" + "2" * 64, "sha512:" + "2" * 64, "sha256:sha256:" + "2" * 64, "sha256:" + "2" * 63,
    "sha256:" + "A" * 64, "A" * 64, "2" * 64 + "\n", "sha256:" + "2" * 64 + "\n", "sha256: " + "2" * 64, 7,
])
def test_other_commitment_spellings_are_refused(spelling: Any) -> None:
    assert not attestation.is_commitment(spelling) and not attestation.is_pair_id(spelling)
    refused("w2_attestation:pair_id_input",
             lambda: attestation.pair_id("sha256:" + "ab" * 32, "historical", "1" * 64, spelling))


def _respell_ledger(world: World, old: str, new: str) -> None:
    pending = json.loads(world.pending_raw)
    pending["historic_pairs"] = {left: {new if key == old else key: value for key, value in row.items()}
                                 for left, row in pending["historic_pairs"].items()}
    world.pending_raw = canon(pending)
    world.ledger = sha(world.pending_raw)


@pytest.mark.parametrize(("respell", "code"), [
    (lambda world: (world.hists[0], world.hists[0].upper()), "w2_attestation:pending_ledger_census"),
    (lambda world: (world.hists[0], "sha512:" + world.hists[0][7:]), "w2_attestation:pending_ledger_census"),
    (lambda world: (world.hists[0], "sha256:" + world.cands[0]), "w2_attestation:commitment_alias"),
    (lambda world: (world.hists[1], world.hists[0].removeprefix("sha256:")), "w2_attestation:commitment_alias"),
])
def test_a_ledger_with_a_bad_or_aliased_spelling_is_refused(
        world: World, respell: Callable[[World], tuple[str, str]], code: str) -> None:
    _respell_ledger(world, *respell(world))
    refused(code, world.attest)


def test_a_bare_historical_spelling_still_attests(tmp_path: Path) -> None:
    bare = World(tmp_path, spell=lambda hexdigest: hexdigest)
    assert all(attestation.is_pair_id(value) for value in bare.historical)
    assert bare.attest().census["body_screen"] == 825 and bare.intake().eligible == 24


def _mixed_policy_tuples() -> dict[str, tuple[str, ...]]:
    """The mixed-v1 binding tuples, read from the policy module's source without importing its product closure."""
    tree = ast.parse((Path(attestation.__file__).parent / "retrieval_evaluation_mixed_policy.py").read_bytes())
    values: dict[str, tuple[str, ...]] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Tuple) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                items: list[str] = []
                for element in node.value.elts:
                    if isinstance(element, ast.Starred) and isinstance(element.value, ast.Name):
                        items.extend(values[element.value.id])
                    else:
                        items.append(ast.literal_eval(element))
                values[target.id] = tuple(items)
    return values


def test_the_binding_set_is_mixed_v1() -> None:
    policy = _mixed_policy_tuples()
    assert set(source_screen.BINDINGS) == set(policy["MIXED_V1_BINDINGS"]) and len(source_screen.BINDINGS) == 4
    assert set(source_screen.BODY_BINDINGS) == set(policy["MIXED_V1_BODY_BINDINGS"])


# --- attestation v2 ------------------------------------------------------------------------------------------


def test_the_generated_census_attests_all_1140_pairs(world: World) -> None:
    built = world.attest()
    document = json.loads(built.raw)
    assert built.raw == attestation.build_attestation(world.inputs())
    assert built.raw.isascii() and built.raw == canon(document)
    assert set(document) == {"schema", "ledger", "inventory_sha256", "history_sha256", "screen_inputs_sha256",
                             "bodies_sha256", "tool_sha256", "screen", "census", "pairs"}
    assert document["schema"] == "cloe-w2-source-overlap-attestation-v2" and document["ledger"] == world.ledger
    assert document["tool_sha256"] == module_set_sha256(attestation, source_screen, bounded_cli, primitives)
    assert document["screen"]["threshold"] == {"numerator": 4, "denominator": 5}
    assert document["census"] == {"pairs": 1140, "historical_pairs": 864, "internal_pairs": 276,
                                  "body_screen": 825, "identity_screen": 88, "no_source_records": 227}
    assert all(value.startswith("sha256:") for value in world.historical)
    assert all(attestation.is_pair_id(value) for value in world.candidates)
    assert set(document["pairs"]) == {world.pid(*pair) for pair in world.pairs()}
    assert all(set(row) == {"basis", "exact", "near_source"} for row in document["pairs"].values())
    assert {(row["exact"], row["near_source"]) for row in document["pairs"].values()} == {("distinct", "distinct")}
    pairs = document["pairs"]
    assert pairs[world.hpid(0, 0)]["basis"] == "body_screen"
    assert pairs[world.hpid(0, 27)]["basis"] == "identity_screen"
    assert pairs[world.hpid(0, 31)]["basis"] == "no_source_records"
    assert pairs[world.hpid(22, 0)]["basis"] == "no_source_records"
    assert pairs[world.ipid(0, 1)]["basis"] == "body_screen"
    assert pairs[world.ipid(0, 22)]["basis"] == "no_source_records"
    assert attestation.status_counts(built)["exact"] == {"distinct": 1140, "overlap": 0, "unresolved": 0}
    assert attestation.verify_attestation(built.raw, world.inputs()).raw == built.raw


@pytest.mark.parametrize(("edit", "measured"), [("drop_body", 803), ("add_body", 847)])
def test_a_body_screen_census_other_than_825_is_refused(world: World, edit: str, measured: int) -> None:
    if edit == "drop_body":
        world.case(world.hists[0])["records"][0]["eligible"] = False
    else:
        (world.bodies / "h27-0.txt").write_bytes(words("he27").encode())
    assert measured != 825
    refused("w2_attestation:body_screen_census", world.attest)


def test_the_body_screen_flags_exact_and_trigram_matches(world: World) -> None:
    (world.bodies / "h00-0.txt").write_bytes(words("ce0").encode())
    (world.bodies / "h01-0.txt").write_bytes(words("ce1", 11).encode() + b" changed\n")
    pairs = world.statuses()
    assert pairs[world.hpid(0, 0)] == {"basis": "body_screen", "exact": "overlap", "near_source": "overlap"}
    assert pairs[world.hpid(1, 1)] == {"basis": "body_screen", "exact": "distinct", "near_source": "overlap"}
    assert pairs[world.hpid(2, 1)] == {"basis": "body_screen", "exact": "distinct", "near_source": "distinct"}


def test_the_identity_screen_applies_trigram_over_every_available_body(world: World) -> None:
    (world.bodies / "h27-1.txt").write_bytes(words("ce0", 11).encode() + b" changed\n")
    pairs = world.statuses()
    assert pairs[world.hpid(0, 27)] == {"basis": "identity_screen", "exact": "distinct", "near_source": "overlap"}
    assert pairs[world.hpid(1, 27)]["near_source"] == "distinct"


@pytest.mark.parametrize("check", ["exact_digest", "normalized_digest", "binding_path", "gold_locator"])
def test_a_no_source_pair_with_a_match_is_never_distinct(world: World, check: str) -> None:
    candidate = world.case(world.cands[22])
    historical = world.case(world.hists[0])
    if check == "exact_digest":
        (world.bodies / "c22-0.txt").write_bytes((world.bodies / "h00-0.txt").read_bytes())
    elif check == "normalized_digest":
        (world.bodies / "c22-0.txt").write_bytes(b"  " + words("he0").upper().replace(" ", "\t ").encode())
    elif check == "binding_path":
        candidate["records"][0]["path"] = historical["records"][1]["path"]
    else:
        candidate["gold_locators"] = [{"binding": "core", "path": "fixture/c00/gold.txt"},
                                      dict(historical["gold_locators"][0])]
    field = "exact" if check.endswith("digest") else "near_source"
    pair = world.hpid(22, 0)
    built = world.attest()
    row = json.loads(built.raw)["pairs"][pair]
    assert row["basis"] == "no_source_records" and row[field] == "overlap"
    refused("w2_attestation:mismatch",
             lambda: attestation.verify_attestation(tampered(built.raw, pair, field, "distinct"), world.inputs()))


@pytest.mark.parametrize("fault", ["missing_file", "null_body", "linked_file", "near_generated_name"])
def test_an_unreadable_record_makes_every_applicable_pair_unresolved(world: World, fault: str) -> None:
    record = world.case(world.cands[22])["records"][0]
    if fault == "missing_file":
        record["body"] = "absent.txt"
    elif fault in ("null_body", "near_generated_name"):
        record["body"] = None
        if fault == "near_generated_name":
            record["path"] = "generatedx/c22/0.txt"
    else:
        (world.bodies / "linked.txt").symlink_to(world.bodies / "c22-0.txt")
        record["body"] = "linked.txt"
    built = world.attest()
    pairs = json.loads(built.raw)["pairs"]
    involved = [world.hpid(22, index) for index in range(36)]
    involved += [world.ipid(22, index) for index in range(24) if index != 22]
    assert {(pairs[key]["exact"], pairs[key]["near_source"]) for key in involved} == {("unresolved", "unresolved")}
    assert pairs[world.ipid(0, 1)]["exact"] == "distinct"
    refused("w2_attestation:mismatch",
             lambda: attestation.verify_attestation(tampered(built.raw, involved[0], "exact", "distinct"),
                                                    world.inputs()))
    # Every candidate shares an unresolved internal pair with candidate 22, so none stays eligible.
    assert world.intake(attestation_raw=built.raw).eligible == 0


@pytest.mark.parametrize("fault", ["null_list", "null_entry"])
def test_a_missing_gold_locator_makes_its_non_body_screen_pairs_unresolved(world: World, fault: str) -> None:
    case = world.case(world.cands[0])
    case["gold_locators"] = None if fault == "null_list" else [case["gold_locators"][0], None]
    built = world.attest()
    pairs = json.loads(built.raw)["pairs"]
    assert pairs[world.hpid(0, 0)] == {"basis": "body_screen", "exact": "distinct", "near_source": "distinct"}
    for key in (world.hpid(0, 27), world.hpid(0, 31), world.ipid(0, 22)):
        assert (pairs[key]["exact"], pairs[key]["near_source"]) == ("unresolved", "unresolved")
    refused("w2_attestation:mismatch",
             lambda: attestation.verify_attestation(
                 tampered(built.raw, world.hpid(0, 31), "near_source", "distinct"), world.inputs()))
    assert world.intake(attestation_raw=built.raw).eligible == 21


def test_an_overlap_survives_an_uncomputable_check(world: World) -> None:
    candidate = world.case(world.cands[22])
    candidate["records"][0]["path"] = world.case(world.hists[0])["records"][1]["path"]
    candidate["gold_locators"] = None
    row = world.statuses()[world.hpid(22, 0)]
    assert (row["exact"], row["near_source"]) == ("unresolved", "overlap")


def test_inputs_must_bind_to_the_pending_ledger(world: World, tmp_path: Path) -> None:
    refused("w2_attestation:pending_ledger_digest",
             lambda: attestation.attest(world.inputs(expected_ledger="sha256:" + "0" * 64)))
    good = world.inventory_raw
    world.inventory_raw = good + b" "
    refused("w2_attestation:inventory_digest", world.attest)
    world.inventory_raw = good
    world.history_raw += b" "
    refused("w2_attestation:history_digest", world.attest)
    (tmp_path / "other").mkdir()
    other = World(tmp_path / "other", history_extra="f" * 64)
    refused("w2_attestation:history_ledger", other.attest)


def test_screen_inputs_must_match_the_ledger_and_the_inventory(world: World) -> None:
    world.screen["pending_ledger_sha256"] = "sha256:" + "0" * 64
    refused("w2_attestation:screen_inputs_scope", world.attest)
    world.screen["pending_ledger_sha256"] = world.ledger
    removed = world.screen["cases"].pop(world.hists[5])
    refused("w2_attestation:screen_inputs_census", world.attest)
    world.screen["cases"][world.hists[5]] = removed
    (world.bodies / "c03-0.txt").write_bytes(words("other3").encode())
    refused("w2_attestation:candidate_bodies", world.attest)


def test_screen_inputs_must_be_the_pinned_bytes(world: World) -> None:
    """W2-SUPP-1 (R8): the screen inputs are digest-bound like the ledger; the CLI pin is ``None`` until P1."""
    other = dataclasses.replace(world.inputs(), expected_screen_inputs_sha256="sha256:" + "0" * 64)
    refused("w2_attestation:screen_inputs_digest", lambda: attestation.attest(other))
    pretty = dataclasses.replace(world.inputs(), screen_inputs=json.dumps(world.screen, indent=1).encode())
    refused("w2_attestation:screen_inputs_digest", lambda: attestation.attest(pretty))


def test_inventory_content_is_read_only_for_selected_eligible_body_records() -> None:
    records: list[dict[str, object]] = [
        {"binding": "core", "role": "eligible", "content": "alpha beta gamma"},
        {"binding": "feeds", "role": "eligible", "content": None},
        {"binding": "companion", "role": "eligible", "content": 7},
        {"binding": "core", "role": "context", "content": None},
    ]
    row = {"selected_bindings": ["core"], "source_records": records}
    expected = "sha256:" + hashlib.sha256(b"alpha beta gamma").hexdigest()
    assert attestation.inventory_screen_digests(row) == [expected]
    records.append({"binding": "core", "role": "eligible", "content": None})
    refused("w2_attestation:inventory_row", lambda: attestation.inventory_screen_digests(row))


def test_ineligible_bindings_and_escaping_paths_are_refused(world: World) -> None:
    record = world.case(world.hists[0])["records"][1]
    record["eligible"] = True
    refused("w2_attestation:record_shape", world.attest)
    record["eligible"] = False
    record["body"] = "../outside.txt"
    refused("path:traversal", world.attest)


# --- generated source records (ADR 0240 amendment of 2026-12-13) -------------------------------------------------


@pytest.mark.parametrize(("path", "generated"), [
    ("generated/a.txt", True), ("src/generated/a.txt", True), ("a/generated", True), ("generatedx/a.txt", False),
    ("src/generated.txt", False), ("Generated/a.txt", False), ("src/xgenerated/a.txt", False),
])
def test_only_an_exact_generated_component_marks_a_generated_record(path: str, generated: bool) -> None:
    assert source_screen.is_generated_path(path) is generated


@pytest.mark.parametrize(("index", "path", "eligible", "body"), [
    (0, "generated/h00/0.txt", True, "h00-0.txt"),
    (0, "generated/h00/0.txt", True, None),
    (0, "generated/h00/0.txt", False, "h00-0.txt"),
    (1, "src/generated/h00/1.txt", False, "h00-1.txt"),
])
def test_a_generated_record_with_a_body_or_eligible_is_refused(world: World, index: int, path: str, eligible: bool,
                                                                body: str | None) -> None:
    record = world.case(world.hists[0])["records"][index]
    assert record["binding"] in (("core",) if index == 0 else ("feeds",))
    record.update(path=path, eligible=eligible, body=body)
    refused("w2_attestation:generated_record", world.attest)


def _generated(world: World, commitment: str, path: str, binding: str = "companion") -> None:
    world.case(commitment)["records"].append({"binding": binding, "path": path, "eligible": False, "body": None})


def test_a_generated_record_is_neither_unreadable_nor_compared(world: World) -> None:
    for index in (0, 27, 31):
        _generated(world, world.hists[index], f"build/generated/h{index:02d}/gold.json")
    built = world.attest()
    assert built.census == {"pairs": 1140, "historical_pairs": 864, "internal_pairs": 276,
                            "body_screen": 825, "identity_screen": 88, "no_source_records": 227}
    assert {(row["exact"], row["near_source"]) for row in json.loads(built.raw)["pairs"].values()} == {
        ("distinct", "distinct")}
    assert json.loads(built.raw)["screen"]["generated_component"] == "generated"
    assert world.intake(attestation_raw=built.raw).eligible == 24


@pytest.mark.parametrize(("candidate", "historical", "basis"), [
    (22, 31, "no_source_records"), (0, 27, "identity_screen"), (0, 0, "body_screen"),
])
def test_a_shared_generated_binding_path_is_a_near_source_overlap(world: World, candidate: int, historical: int,
                                                                  basis: str) -> None:
    _generated(world, world.cands[candidate], "generated/shared/out.json", "core")
    _generated(world, world.hists[historical], "generated/shared/out.json", "core")
    row = world.statuses()[world.hpid(candidate, historical)]
    # Path identity applies only off the body screen (ADR 0240 decision 4), so a body-screen pair stays distinct.
    near = "distinct" if basis == "body_screen" else "overlap"
    assert row == {"basis": basis, "exact": "distinct", "near_source": near}


def test_a_shared_generated_gold_locator_is_a_near_source_overlap(world: World) -> None:
    for commitment in (world.cands[22], world.hists[31]):
        world.case(commitment)["gold_locators"] = [{"binding": "core", "path": "generated/shared/gold.json"}]
    assert world.statuses()[world.hpid(22, 31)]["near_source"] == "overlap"
