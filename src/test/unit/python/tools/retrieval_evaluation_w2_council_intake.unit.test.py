"""Prove W2-BUILD-2 council intake to pair ledger v2 and both bounded CLIs (ADR 0240 decision 5).

The world is ``common_lore_index_test_support.w2_council_intake_world``. The tests pin the ledger v2 shape, the
single ``semantic`` flag, eligibility, label-order independence, every pair-ID, ledger-digest and label-map refusal,
and CLI output that carries only commitments and counts.
"""

from __future__ import annotations

from itertools import combinations
import json
from pathlib import Path
import stat
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import (
    COUNCIL_CASES,
    PROTOCOL,
    World,
    canon,
    module_set_sha256,
    refused,
    sha,
    tampered,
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
    rows = {row["pair_id"]: row for row in world.disposition["pairs"]}
    rows[world.hpid(5, 3)]["final"] = "overlap"
    rows[world.hpid(5, 4)]["final"] = "overlap"
    result = world.intake()
    ledger = json.loads(result.raw)
    assert result.raw == canon(ledger)
    assert set(ledger) == {"schema", "inventory_sha256", "history_sha256", "pending_ledger_sha256",
                           "protocol_sha256", "council_disposition_sha256", "source_attestation_sha256",
                           "historic_pairs", "internal_pairs"}
    assert ledger["schema"] == "cloe-w2-matched-pair-ledger-v2"
    assert ledger["pending_ledger_sha256"] == world.ledger and ledger["protocol_sha256"] == PROTOCOL
    assert ledger["inventory_sha256"] == sha(world.inventory_raw)
    assert ledger["history_sha256"] == sha(world.history_raw)
    assert ledger["council_disposition_sha256"] == sha(canon(world.disposition))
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
    assert result.eligible == 23
    assert intake_module.eligible_candidates(ledger) == tuple(sorted(set(world.cands) - {world.cands[5]}))


@pytest.mark.parametrize("final", ["overlap", "unresolved"])
def test_an_internal_non_distinct_verdict_makes_both_candidates_ineligible(world: World, final: str) -> None:
    rows = {row["pair_id"]: row for row in world.disposition["pairs"]}
    rows[world.ipid(2, 9)]["final"] = final
    assert world.intake().eligible == 22


def test_rows_may_list_their_labels_in_either_order(world: World) -> None:
    expected = json.loads(world.intake().raw)
    for row in world.disposition["pairs"]:
        row["left"], row["right"] = row["right"], row["left"]
    world.disposition["pairs"].reverse()
    reordered = json.loads(world.intake().raw)
    assert reordered.pop("council_disposition_sha256") == sha(canon(world.disposition))
    expected.pop("council_disposition_sha256")
    assert reordered == expected


def test_a_missing_extra_duplicate_or_substituted_pair_id_is_refused(world: World) -> None:
    rows = world.disposition["pairs"]
    original = [dict(row) for row in rows]
    rows.pop(7)
    refused("w2_intake:pair_id_census", world.intake)
    rows[:] = [dict(row) for row in original] + [dict(original[0], pair_id="e" * 64)]
    refused("w2_intake:pair_id_census", world.intake)
    rows[:] = [dict(row) for row in original] + [dict(original[0])]
    refused("w2_intake:duplicate_pair_id", world.intake)
    rows[:] = [dict(row) for row in original]
    rows[3]["pair_id"], rows[4]["pair_id"] = rows[4]["pair_id"], rows[3]["pair_id"]
    refused("w2_intake:pair_id_mismatch", world.intake)
    rows[:] = [dict(row) for row in original]
    rows[0]["right"] = rows[1]["right"] if rows[1]["right"] != rows[0]["right"] else rows[2]["right"]
    refused("w2_intake:pair_id_mismatch", world.intake)


def test_a_wrong_ledger_or_disposition_digest_is_refused(world: World) -> None:
    refused("w2_intake:disposition_digest", lambda: world.intake(disposition_sha256="sha256:" + "0" * 64))
    world.disposition["ledger"] = "sha256:" + "0" * 64
    refused("w2_intake:disposition_ledger", world.intake)
    world.disposition["ledger"] = world.ledger
    world.disposition["schema"] = "cloe-w2-council-overlap-disposition-v0"
    refused("w2_intake:disposition_schema", world.intake)
    world.disposition["schema"] = intake_module.DISPOSITION_SCHEMA
    world.disposition["pairs"][0]["round"] = 1
    refused("w2_intake:disposition_row:unknown_fields", world.intake)


def test_a_label_mapped_to_two_commitments_or_two_labels_to_one_is_refused(world: World) -> None:
    entries = world.label_map["entries"]
    original = [dict(entry) for entry in entries]
    entries.append({"label": original[0]["label"], "commitment": "d" * 64})
    refused("w2_intake:label_map_label_reused", world.intake)
    entries[:] = original + [{"label": "label-extra", "commitment": original[0]["commitment"]}]
    refused("w2_intake:label_map_commitment_reused", world.intake)
    entries[:] = original[:-1]
    refused("w2_intake:label_map_census", world.intake)
    entries[:] = original
    world.label_map["council_cases_sha256"] = "sha256:" + "0" * 64
    refused("w2_intake:label_map_council_cases", world.intake)


def test_unknown_labels_and_kind_mismatches_are_refused(world: World) -> None:
    rows = world.disposition["pairs"]
    rows[0]["left"] = "label-unknown"
    refused("w2_intake:unknown_label", world.intake)
    rows[0]["left"] = world.labels[world.cands[0]]
    rows[0]["right"] = world.labels[world.cands[1]]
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
                                                 "source_attestation_sha256", "tool_sha256"}
    assert result["eligible"] == 24 and result["pairs"] == 1140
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
    for secret in ("label-", "generated/", "generated-", str(tmp_path), "ce0w", "he0w", "private"):
        assert secret not in emitted


def test_cli_refusals_are_bounded_and_echo_no_path(world: World, tmp_path: Path, capsys: Any) -> None:
    paths = _files(world, tmp_path)
    names = ("pending-ledger", "inventory", "history", "screen-inputs")
    output = tmp_path / "attestation.json"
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
