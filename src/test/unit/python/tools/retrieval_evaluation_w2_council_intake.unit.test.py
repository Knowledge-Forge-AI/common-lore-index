"""Prove W2-BUILD-2 council intake to pair ledger v2 and both bounded CLIs (ADR 0240 decision 5).

The world is ``common_lore_index_test_support.w2_council_intake_world``. The tests pin the ledger v2 shape, the
single ``semantic`` flag, both eligibility derivations, label-order independence, the real council disposition v1
layout (W2-BUILD-2A2) and its council member map (W2-BUILD-2C) with a refusal for each mismatch, every pair-ID,
ledger-digest and label-map refusal, and CLI output that carries only commitments and counts.
"""

from __future__ import annotations

from itertools import combinations
import json
from pathlib import Path
import stat
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import (
    GENERATED_BODY_SCREEN,
    COUNCIL,
    COUNCIL_CASES,
    COUNCIL_PAIRS,
    PROTOCOL,
    World,
    canon,
    module_set_sha256,
    refused,
    sha,
    tampered,
    words,
)
import retrieval_evaluation_w2_council_intake as intake_module
import retrieval_evaluation_w2_bounded_cli as bounded_cli
import retrieval_evaluation_w2_source_attestation as attestation
import retrieval_evaluation_w2_source_screen as source_screen
import retrieval_supplement_primitives as primitives


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


# --- council intake and pair ledger v2 ------------------------------------------------------------------------


def test_intake_emits_pair_ledger_v2_with_the_single_semantic_flag(world: World) -> None:
    world.mark(world.hpid(5, 3), "overlap")
    world.mark(world.hpid(5, 4), "overlap")
    result = world.intake()
    ledger = json.loads(result.raw)
    assert result.raw == canon(ledger)
    assert set(ledger) == {"schema", "inventory_sha256", "history_sha256", "pending_ledger_sha256",
                           "protocol_sha256", "council_disposition_sha256", "council_pairs_sha256",
                           "source_attestation_sha256", "historic_pairs", "internal_pairs"}
    assert ledger["schema"] == "cloe-w2-matched-pair-ledger-v2"
    assert ledger["pending_ledger_sha256"] == world.ledger and ledger["protocol_sha256"] == PROTOCOL
    assert ledger["inventory_sha256"] == sha(world.inventory_raw)
    assert ledger["history_sha256"] == sha(world.history_raw)
    assert ledger["council_disposition_sha256"] == sha(canon(world.disposition))
    assert ledger["council_pairs_sha256"] == COUNCIL_PAIRS == world.disposition["pairs_sha256"]
    assert ledger["source_attestation_sha256"] == sha(world.attest().raw) == result.source_attestation_sha256
    assert list(ledger["historic_pairs"]) == world.candidates
    assert all(list(row) == world.historical for row in ledger["historic_pairs"].values())
    assert set(ledger["internal_pairs"]) == {f"{a}/{b}" for a, b in combinations(world.candidates, 2)}
    rows_out = [row for inner in ledger["historic_pairs"].values() for row in inner.values()]
    rows_out += list(ledger["internal_pairs"].values())
    assert len(rows_out) == 1140 and all(set(row) == {"semantic", "exact", "near_source"} for row in rows_out)
    assert ledger["historic_pairs"][world.cands[5]][world.hists[3]]["semantic"] == "overlap"
    assert sum(row["semantic"] == "overlap" for row in rows_out) == 2
    assert result.basis == {"body_screen": 825, "identity_screen": 88, "no_source_records": 227}
    assert result.eligible == result.semantic_eligible == 23
    assert intake_module.eligible_candidates(ledger) == tuple(sorted(set(world.cands) - {world.cands[5]}))


def test_an_internal_overlap_makes_both_candidates_ineligible(world: World) -> None:
    world.mark(world.ipid(2, 9), "overlap")
    assert world.disposition["eligible_count"] == 22
    result = world.intake()
    assert result.eligible == result.semantic_eligible == 22


def test_an_attested_exact_overlap_blocks_eligibility_but_not_the_council_check(world: World) -> None:
    (world.bodies / "h00-0.txt").write_bytes(words("ce0").encode())
    result = world.intake()
    assert result.semantic_eligible == 24 and result.eligible == 23


def test_rows_may_list_their_labels_in_either_order(world: World) -> None:
    world.mark(world.hpid(5, 3), "overlap")
    world.mark(world.ipid(2, 9), "overlap")
    expected = json.loads(world.intake().raw)
    for row in world.disposition["dispositions"] + world.disposition["overlap_pairs"]:
        row["a"], row["b"] = row["b"], row["a"]
    for field in ("dispositions", "overlap_pairs", "eligible", "ineligible"):
        world.disposition[field].reverse()
    reordered = json.loads(world.intake().raw)
    assert reordered.pop("council_disposition_sha256") == sha(canon(world.disposition))
    expected.pop("council_disposition_sha256")
    assert reordered == expected


def test_a_missing_extra_duplicate_or_substituted_pair_id_is_refused(world: World) -> None:
    rows = world.disposition["dispositions"]
    original = [dict(row) for row in rows]
    rows.pop(7)
    refused("w2_intake:disposition_pairs_count", world.intake)
    rows[:] = [dict(row) for row in original[:-1]] + [dict(original[-1], pair_id="e" * 64)]
    refused("w2_intake:pair_id_census", world.intake)
    rows[:] = [dict(row) for row in original[:-1]] + [dict(original[0])]
    refused("w2_intake:duplicate_pair_id", world.intake)
    rows[:] = [dict(row) for row in original]
    rows[3]["pair_id"], rows[4]["pair_id"] = rows[4]["pair_id"], rows[3]["pair_id"]
    refused("w2_intake:pair_id_mismatch", world.intake)
    rows[:] = [dict(row) for row in original]
    rows[0]["b"] = rows[1]["b"] if rows[1]["b"] != rows[0]["b"] else rows[2]["b"]
    refused("w2_intake:pair_id_mismatch", world.intake)
    rows[:] = [dict(row) for row in original]
    rows[0]["pair_id"] = ["not", "a", "pair_id"]
    refused("w2_intake:disposition_row_shape", world.intake)
    rows[0]["pair_id"] = "sha256:" + original[0]["pair_id"]
    refused("w2_intake:disposition_row_shape", world.intake)


@pytest.mark.parametrize("respell", [
    lambda left, right: (left, right.removeprefix("sha256:")),
    lambda left, right: ("sha256:" + left, right),
])
def test_a_pair_id_over_a_respelled_commitment_is_refused(world: World, respell: Any) -> None:
    kind, left, right = world.pairs()[0]
    first = world.disposition["dispositions"][0]
    assert kind == "historical" and right.startswith("sha256:") and first["pair_id"] == world.pid(kind, left, right)
    first["pair_id"] = world.pid(kind, *respell(left, right))
    assert first["pair_id"] != world.pid(kind, left, right)
    refused("w2_intake:pair_id_census", world.intake)


def test_the_label_map_and_screen_inputs_must_spell_commitments_as_the_ledger_does(world: World) -> None:
    historical = world.historical[0]
    bare = historical.removeprefix("sha256:")
    entry = next(entry for entry in world.label_map["entries"] if entry["commitment"] == historical)
    entry["commitment"] = bare
    refused("w2_intake:label_map_census", world.intake)
    entry["commitment"] = historical
    world.screen["cases"][bare] = world.screen["cases"].pop(historical)
    refused("w2_attestation:screen_inputs_census", world.intake)


def test_a_wrong_ledger_or_disposition_digest_is_refused(world: World) -> None:
    refused("w2_intake:disposition_digest", lambda: world.intake(disposition_sha256="sha256:" + "0" * 64))
    world.disposition["ledger"] = "sha256:" + "0" * 64
    refused("w2_intake:disposition_ledger", world.intake)
    world.disposition["ledger"] = world.ledger
    world.disposition["schema"] = "cloe-w2-council-overlap-disposition-v0"
    refused("w2_intake:disposition_schema", world.intake)
    world.disposition["schema"] = intake_module.DISPOSITION_SCHEMA
    world.disposition["dispositions"][0]["round"] = 1
    refused("w2_intake:disposition_row:unknown_fields", world.intake)


def _set(field: str, value: Any) -> Any:
    return lambda world: world.disposition.__setitem__(field, value)


def _row_field(field: str, value: Any) -> Any:
    return lambda world: world.disposition["dispositions"][0].__setitem__(field, value)


@pytest.mark.parametrize(("edit", "code"), [
    (_set("extra", 1), "w2_intake:disposition:unknown_fields"),
    (lambda world: world.disposition.pop("council"), "w2_intake:disposition:missing_fields"),
    (_set("cases_sha256", "sha256:" + "0" * 64), "w2_intake:disposition_council_cases"),
    (_set("pairs", 1139), "w2_intake:disposition_pairs_count"),
    (_set("pairs", True), "w2_intake:disposition_pairs_count"),
    (_set("pairs_sha256", COUNCIL_PAIRS.removeprefix("sha256:")), "w2_intake:disposition_pairs_sha256"),
    (_set("pairs_sha256", COUNCIL_PAIRS.upper()), "w2_intake:disposition_pairs_sha256"),
    # The council is a member map (W2-BUILD-2C). Parsed JSON keys are always strings, so a non-string key cannot be
    # written as disposition bytes; the reachable key refusal is the empty key.
    (_set("council", list(COUNCIL.values())), "w2_intake:disposition_council"),
    (_set("council", dict(list(COUNCIL.items())[:2])), "w2_intake:disposition_council"),
    (_set("council", {**COUNCIL, "extra": "generated-model-4 high"}), "w2_intake:disposition_council"),
    (_set("council", {**dict(list(COUNCIL.items())[:2]), "": "generated-model-3 high"}),
     "w2_intake:disposition_council"),
    (_set("council", {**COUNCIL, "gemini": ""}), "w2_intake:disposition_council"),
    (_set("council", {**COUNCIL, "gemini": 1}), "w2_intake:disposition_council"),
    (_set("council", {**COUNCIL, "gemini": None}), "w2_intake:disposition_council"),
    (_set("council", {**COUNCIL, "gemini": ["generated-model-3 high"]}), "w2_intake:disposition_council"),
    (_set("council", "generated-model-1 high"), "w2_intake:disposition_council"),
    (_set("dispositions", {}), "w2_intake:disposition_shape"),
    (_set("overlap_pairs", {}), "w2_intake:overlap_pairs_shape"),
    (_row_field("kind", "external"), "w2_intake:disposition_row_shape"),
    (_row_field("basis", "round3"), "w2_intake:disposition_basis"),
    (_row_field("final", "unresolved"), "w2_intake:disposition_final"),
    (_row_field("a", ["N01"]), "w2_intake:disposition_row_shape"),
    (_row_field("a", "N99"), "w2_intake:unknown_label"),
])
def test_a_malformed_disposition_is_refused(world: World, edit: Any, code: str) -> None:
    edit(world)
    refused(code, world.intake)


def test_council_member_values_need_not_be_distinct(world: World) -> None:
    world.disposition["council"] = dict.fromkeys(COUNCIL, "generated-model-1 high")
    assert json.loads(world.intake().raw)["schema"] == "cloe-w2-matched-pair-ledger-v2"


def test_the_four_council_bases_are_accepted_and_carried_on_the_disposition(world: World) -> None:
    # W2-SUPP-3: the supplement council's maintainer and referral bases are appended, so earlier indices keep their
    # meaning; the reader returns each pair's basis and the member map for ``compose``.
    assert intake_module.COUNCIL_BASES == ("round1_unanimous_ge_0.95", "round2+prompter", "round2+maintainer",
                                           "referred+maintainer")
    marked = {world.hpid(0, 0): "round2+prompter", world.hpid(1, 2): "round2+maintainer",
              world.ipid(3, 4): "referred+maintainer"}
    for pair, basis in marked.items():
        world.mark(pair, "overlap" if basis == "referred+maintainer" else "distinct", basis)
    assert json.loads(world.intake().raw)["schema"] == "cloe-w2-matched-pair-ledger-v2"
    ledger = attestation.read_pending_ledger(world.pending_raw, expected_sha256=world.ledger,
                                             expected_protocol_sha256=PROTOCOL)
    labels = {label: commitment for commitment, label in world.labels.items()}
    raw = canon(world.disposition)
    read = intake_module.read_disposition(raw, ledger, labels, expected_sha256=sha(raw),
                                          expected_council_cases_sha256=COUNCIL_CASES)
    by_id = {attestation.pair_id(world.ledger, *pair): basis for pair, basis in read.bases.items()}
    assert len(by_id) == 1140 and read.council == COUNCIL
    assert {pair: by_id[pair] for pair in marked} == marked
    assert sum(basis == "round1_unanimous_ge_0.95" for basis in by_id.values()) == 1137
    assert set(read.verdicts) == set(read.bases)
    world.mark(world.hpid(0, 0), "distinct", "maintainer")
    refused("w2_intake:disposition_basis", world.intake)


def _overlap(world: World, mutate: Any) -> None:
    world.mark(world.hpid(1, 1), "overlap")
    world.mark(world.ipid(3, 4), "overlap")
    mutate(world.disposition["overlap_pairs"], world)


@pytest.mark.parametrize(("mutate", "code"), [
    (lambda rows, world: rows.pop(), "w2_intake:overlap_pairs_mismatch"),
    (lambda rows, world: rows.append(dict(world.row(world.hpid(0, 0)))), "w2_intake:overlap_pairs_mismatch"),
    (lambda rows, world: rows[0].update(basis="round1_unanimous_ge_0.95"), "w2_intake:overlap_pairs_mismatch"),
    (lambda rows, world: rows.append(dict(rows[0])), "w2_intake:overlap_pairs_duplicate"),
    (lambda rows, world: rows[0].update(pair_id=7), "w2_intake:disposition_row_shape"),
    (lambda rows, world: rows[0].update(pair_id="sha256:" + rows[0]["pair_id"]), "w2_intake:disposition_row_shape"),
    (lambda rows, world: rows[0].pop("basis"), "w2_intake:overlap_row:missing_fields"),
])
def test_overlap_pairs_must_equal_the_overlap_dispositions(world: World, mutate: Any, code: str) -> None:
    _overlap(world, mutate)
    refused(code, world.intake)


def test_overlap_pairs_are_compared_without_regard_to_order(world: World) -> None:
    _overlap(world, lambda rows, world: rows.reverse())
    assert world.intake().semantic_eligible == 21


@pytest.mark.parametrize(("edit", "code"), [
    (lambda d: d["ineligible"].append(d["eligible"].pop()), "w2_intake:disposition_eligible"),
    (lambda d: d["ineligible"].append(d["eligible"][0]), "w2_intake:disposition_ineligible"),
    (lambda d: d.update(eligible_count=d["eligible_count"] - 1), "w2_intake:disposition_eligible_count"),
    (lambda d: d.update(eligible_count=float(d["eligible_count"])), "w2_intake:disposition_eligible_count"),
    (lambda d: d.update(eligible_count=True), "w2_intake:disposition_eligible_count"),
    (lambda d: d.update(eligible={}), "w2_intake:disposition_eligible"),
    (lambda d: d["eligible"].append(d["eligible"][0]), "w2_intake:disposition_eligible"),
    (lambda d: d["eligible"].append(["N01"]), "w2_intake:disposition_eligible"),
    (lambda d: d.update(ineligible={}), "w2_intake:disposition_ineligible"),
])
def test_the_council_eligible_set_must_match_the_semantic_derivation(world: World, edit: Any, code: str) -> None:
    world.mark(world.hpid(6, 2), "overlap")
    edit(world.disposition)
    refused(code, world.intake)


def test_a_label_mapped_to_two_commitments_or_two_labels_to_one_is_refused(world: World) -> None:
    entries = world.label_map["entries"]
    original = [dict(entry) for entry in entries]
    entries.append({"label": original[0]["label"], "commitment": "d" * 64})
    refused("w2_intake:label_map_label_reused", world.intake)
    entries[:] = original + [{"label": "N99", "commitment": original[0]["commitment"]}]
    refused("w2_intake:label_map_commitment_reused", world.intake)
    entries[:] = original[:-1]
    refused("w2_intake:label_map_census", world.intake)
    entries[:] = original
    world.label_map["council_cases_sha256"] = "sha256:" + "0" * 64
    refused("w2_intake:label_map_council_cases", world.intake)


def _swap_labels(world: World, candidate: str, historical: str) -> None:
    for entry in world.label_map["entries"]:
        if entry["commitment"] in (candidate, historical):
            entry["commitment"] = historical if entry["commitment"] == candidate else candidate


def test_label_classes_must_match_the_pair_kind(world: World) -> None:
    first = world.disposition["dispositions"][0]
    assert first["kind"] == "historical"
    first["b"] = world.labels[world.candidates[1]]
    refused("w2_intake:pair_kind_label", world.intake)
    first["b"] = world.labels[world.historical[0]]
    internal = next(row for row in world.disposition["dispositions"] if row["kind"] == "internal")
    internal["b"] = world.labels[world.historical[0]]
    refused("w2_intake:pair_kind_label", world.intake)


def test_a_label_map_that_crosses_candidate_and_historical_labels_is_refused(world: World) -> None:
    _swap_labels(world, world.candidates[0], world.historical[0])
    refused("w2_intake:pair_kind_label", world.intake)
    _swap_labels(world, world.candidates[0], world.historical[0])
    _swap_labels(world, world.candidates[0], world.historical[1])
    refused("w2_intake:pair_kind", world.intake)


def test_intake_refuses_an_edited_attestation(world: World) -> None:
    raw = world.attest().raw
    refused("w2_attestation:mismatch",
             lambda: world.intake(attestation_raw=tampered(raw, world.hpid(0, 0), "exact", "overlap")))


# --- CLI ------------------------------------------------------------------------------------------------------


def _files(world: World, root: Path) -> dict[str, Path]:
    inputs = root / "inputs"
    inputs.mkdir()
    documents = {"pending-ledger": world.pending_raw, "inventory": world.inventory_raw,
                 "history": world.history_raw, "screen-inputs": canon(world.screen),
                 "disposition": canon(world.disposition), "label-map": canon(world.label_map)}
    paths = {name: inputs / f"{name}.json" for name in documents}
    for name, raw in documents.items():
        paths[name].write_bytes(raw)
    return paths


def _argv(paths: dict[str, Path], names: tuple[str, ...], **extra: Path) -> list[str]:
    argv = []
    for name in names:
        argv += [f"--{name}", str(paths[name])]
    for name, path in extra.items():
        argv += [f"--{name.replace('_', '-')}", str(path)]
    return argv


def test_the_clis_print_only_commitments_and_counts(world: World, tmp_path: Path, monkeypatch: Any,
                                                    capsys: Any) -> None:
    paths = _files(world, tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(attestation, "APPROVED_PENDING_LEDGER_SHA256", world.ledger)
    monkeypatch.setattr(attestation, "APPROVED_SCREEN_INPUTS_SHA256", sha(paths["screen-inputs"].read_bytes()))
    monkeypatch.setattr(attestation, "BODY_SCREEN_PAIRS", GENERATED_BODY_SCREEN)
    monkeypatch.setattr(intake_module, "APPROVED_DISPOSITION_SHA256", sha(paths["disposition"].read_bytes()))
    monkeypatch.setattr(intake_module, "APPROVED_COUNCIL_CASES_SHA256", COUNCIL_CASES)
    names = ("pending-ledger", "inventory", "history", "screen-inputs")
    attestation_path = out / "attestation.json"
    assert attestation.main(_argv(paths, names, body_root=world.bodies, output=attestation_path)) == 0
    first = capsys.readouterr()
    summary = json.loads(first.out)
    assert first.err == "" and first.out.count("\n") == 1
    assert set(summary) == {"attestation_sha256", "tool_sha256", "basis", "exact", "near_source", "pairs"}
    assert summary["attestation_sha256"] == sha(attestation_path.read_bytes())
    assert summary["basis"] == {"body_screen": 825, "identity_screen": 88, "no_source_records": 227}
    assert stat.S_IMODE(attestation_path.stat().st_mode) == 0o600
    ledger_path = out / "pair-ledger.json"
    argv = _argv(paths, names + ("disposition", "label-map"), body_root=world.bodies, attestation=attestation_path,
                 output=ledger_path)
    assert intake_module.main(argv) == 0
    second = capsys.readouterr()
    result = json.loads(second.out)
    assert second.err == "" and set(result) == {"attestation_tool_sha256", "basis", "eligible", "label_map_sha256",
                                                 "pair_ledger_sha256", "pairs", "screen_inputs_sha256",
                                                 "semantic_eligible", "source_attestation_sha256", "tool_sha256"}
    assert result["eligible"] == result["semantic_eligible"] == 24 and result["pairs"] == 1140
    assert result["label_map_sha256"] == sha(paths["label-map"].read_bytes())
    assert result["screen_inputs_sha256"] == sha(paths["screen-inputs"].read_bytes())
    assert result["pair_ledger_sha256"] == sha(ledger_path.read_bytes())
    assert result["tool_sha256"] == module_set_sha256(intake_module, attestation, source_screen, bounded_cli,
                                                      primitives)
    assert result["attestation_tool_sha256"] == summary["tool_sha256"]
    assert stat.S_IMODE(ledger_path.stat().st_mode) == 0o600
    before = ledger_path.read_bytes()
    assert intake_module.main(argv) == 2
    third = capsys.readouterr()
    assert third.out == "" and third.err == "retrieval_evaluation_w2_council_intake refused: held:FileExistsError\n"
    assert ledger_path.read_bytes() == before
    emitted = first.out + first.err + second.out + second.err + third.err
    for secret in (*world.labels.values(), *COUNCIL, *COUNCIL.values(), "generated/", "generated-", "fixture/",
                   str(tmp_path), "ce0w", "he0w", "private"):
        assert secret not in emitted


def test_cli_refusals_are_bounded_and_echo_no_path(world: World, tmp_path: Path, monkeypatch: Any,
                                                   capsys: Any) -> None:
    paths = _files(world, tmp_path)
    names = ("pending-ledger", "inventory", "history", "screen-inputs")
    output = tmp_path / "attestation.json"
    monkeypatch.setattr(attestation, "APPROVED_SCREEN_INPUTS_SHA256", None)  # unpinned, as until W2-SUPP-P1
    assert attestation.main(_argv(paths, names, body_root=world.bodies, output=output)) == 2
    refused = capsys.readouterr()
    assert (refused.out, refused.err) == (
        "", "retrieval_evaluation_w2_source_attestation refused: w2_attestation:screen_inputs_unpinned\n")
    monkeypatch.setattr(attestation, "APPROVED_SCREEN_INPUTS_SHA256", sha(paths["screen-inputs"].read_bytes()))
    assert attestation.main(_argv(paths, names, body_root=world.bodies, output=output)) == 2
    refused = capsys.readouterr()
    assert refused.out == ""
    assert refused.err == "retrieval_evaluation_w2_source_attestation refused: w2_attestation:pending_ledger_digest\n"
    assert not output.exists()
    missing = tmp_path / "generated-missing-input.json"
    paths["inventory"] = missing
    assert attestation.main(_argv(paths, names, body_root=world.bodies, output=output)) == 2
    refused = capsys.readouterr()
    assert refused.err == "retrieval_evaluation_w2_source_attestation refused: held:FileNotFoundError\n"
    assert attestation.main(["--pending-ledger", str(missing), "--unexpected", str(missing)]) == 2
    refused = capsys.readouterr()
    assert refused.err == "retrieval_evaluation_w2_source_attestation refused: usage\n"
    assert str(missing) not in refused.err and "generated-missing" not in refused.err
