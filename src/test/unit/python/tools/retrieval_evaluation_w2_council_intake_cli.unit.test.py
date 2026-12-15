"""Prove the W2-BUILD-2 council intake CLIs: printed commitments and counts, and bounded refusals.

These tests were split unchanged from ``retrieval_evaluation_w2_council_intake.unit.test.py``
by CLOE-RC010-W5REC-INV3 so that each module meets the 400-line file-length profile; no test, assertion
or helper was edited.
"""

from __future__ import annotations

import json
from pathlib import Path
import stat
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import (
    GENERATED_BODY_SCREEN, COUNCIL, COUNCIL_CASES, World, canon, module_set_sha256, sha)
import retrieval_evaluation_w2_council_intake as intake_module
import retrieval_evaluation_w2_bounded_cli as bounded_cli
import retrieval_evaluation_w2_source_attestation as attestation
import retrieval_evaluation_w2_source_screen as source_screen
import retrieval_supplement_primitives as primitives


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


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
