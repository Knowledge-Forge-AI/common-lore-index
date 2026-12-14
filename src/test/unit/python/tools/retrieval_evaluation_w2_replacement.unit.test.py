"""Prove the W2-SUPP-1 custodian CLI (``retrieval_evaluation_w2_replacement``) on a generated world.

The CLI runs ``lint``, ``ledger``, ``screen-inputs``, ``census``, ``council-cases`` and ``label-map`` from explicit
paths under the interpreter guard, writes outputs exclusively and prints one bounded line with no path or content.
``ledger`` re-runs ``lint`` for both sets and consumes the probe receipts before it writes (ruling R7); every pin is
read from its module at call time (R9), and the council steps refuse while the screen-inputs pin is ``None`` (R8). The
interpreter guard is replaced only where a test says so; the base ledger, allocation, pending-ledger and screen-inputs
pins are pointed at the generated world.
"""

from __future__ import annotations

import json
from pathlib import Path
import stat
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import canon, sha
from common_lore_index_test_support.w2_replacement_world import (
    ALLOCATION_V2_SHA256,
    CONTENT_MARKER,
    ECHO_CATALOG_PATH,
    ReplacementWorld,
    record_census,
)
from common_lore_index_test_support.w2_selection_world import SECRET_MARKERS
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_replacement as cli
import retrieval_evaluation_w2_replacement_pool as pool
import retrieval_evaluation_w2_replacement_receipt as receipt
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_source_attestation as attestation
from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_bytes, strict_json

REFUSED = "retrieval_evaluation_w2_replacement refused: "
LEDGER_INPUTS = ("base-pending-ledger", "base-inventory", "exclusions", "set-a", "set-b", "base-screen-inputs",
                 "allocation", "echo-catalog", "history", "catalog")


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ReplacementWorld:
    built = ReplacementWorld(tmp_path)
    monkeypatch.setattr(custody_io, "check_interpreter", lambda: None)
    monkeypatch.setattr(pool, "BASE_PENDING_LEDGER_SHA256", built.world.ledger)
    monkeypatch.setattr(selection, "APPROVED_ALLOCATION_SHA256", ALLOCATION_V2_SHA256)
    return built


def call(capsys: pytest.CaptureFixture[str], argv: list[str]) -> tuple[int, str, str]:
    status = cli.main(argv)
    out, err = capsys.readouterr()
    return status, out, err


def options(paths: dict[str, Path]) -> list[str]:
    return [word for name, path in paths.items() for word in (f"--{name}", str(path))]


def inputs(world: ReplacementWorld, receipts: list[tuple[str, bytes]] | None = None) -> dict[str, Path]:
    paths = world.write({"base-pending-ledger": world.world.pending_raw, "base-inventory": world.world.inventory_raw,
                         "exclusions": world.exclusions, "set-a": world.set_raw("A"), "set-b": world.set_raw("B"),
                         "base-screen-inputs": world.screen_raw, "history": world.world.history_raw,
                         "allocation": world.allocation_raw, "echo-catalog": world.echo_raw,
                         "catalog": world.catalog_raw, "historical-index": world.historical_index()})
    folder = world.root / "receipts"
    folder.mkdir(exist_ok=True)
    for name, raw in world.receipts() if receipts is None else receipts:
        (folder / name).write_bytes(raw)
    return paths


def ledger_argv(world: ReplacementWorld, paths: dict[str, Path], outputs: dict[str, Path]) -> list[str]:
    receipts = [word for path in sorted((world.root / "receipts").iterdir())
                for word in ("--probe-receipt", str(path))]
    return ["ledger", *options({name: paths[name] for name in LEDGER_INPUTS}), "--base-body-root",
            str(world.world.bodies), *receipts, *options(outputs)]


def run_ledger(world: ReplacementWorld, capsys: pytest.CaptureFixture[str]) -> tuple[dict[str, Path], dict[str, Any]]:
    paths = inputs(world)
    outputs = {"inventory-output": world.root / "out-inventory.json", "ledger-output": world.root / "out-ledger.json"}
    status, out, err = call(capsys, ledger_argv(world, paths, outputs))
    assert (status, err) == (0, "")
    return {**paths, **outputs}, json.loads(out)


def assert_bounded(text: str, world: ReplacementWorld) -> None:
    for marker in (str(world.root), CONTENT_MARKER, "fixture/", *SECRET_MARKERS):
        assert marker not in text


def test_the_echo_catalog_pin_is_the_canonical_ascii_digest_of_the_public_catalog() -> None:
    assert cli.ECHO_CATALOG_SHA256 == "sha256:8da52c1a477a78ba5f467892690e2f59045326d18ba371d693dda157736a80a1"
    raw = ECHO_CATALOG_PATH.read_bytes()
    assert digest_bytes(canonical_bytes(strict_json(raw), ascii_only=True)) == cli.ECHO_CATALOG_SHA256
    assert digest_bytes(raw) != cli.ECHO_CATALOG_SHA256


# --- ledger --------------------------------------------------------------------------------------------------


def test_ledger_writes_both_outputs_exclusively_and_prints_digests_and_counts(
        world: ReplacementWorld, capsys: pytest.CaptureFixture[str]) -> None:
    paths, summary = run_ledger(world, capsys)
    inventory, ledger = paths["inventory-output"].read_bytes(), paths["ledger-output"].read_bytes()
    assert summary["inventory_sha256"] == sha(inventory) and summary["pending_ledger_sha256"] == sha(ledger)
    assert summary["base_pending_ledger_sha256"] == world.world.ledger
    assert summary["exclusions_sha256"] == sha(world.exclusions)
    assert (summary["history_sha256"], summary["catalog_sha256"]) == (sha(world.world.history_raw),
                                                                      sha(world.catalog_raw))
    assert (summary["retained"], summary["withdrawn"], summary["added"]) == (18, 6, 6)
    finals = {name: raw for name, raw in world.receipts() if name in {"probe-receipt-A-2.json",
                                                                       "probe-receipt-B-1.json"}}
    assert summary["probe_receipt_a_sha256"] == sha(finals["probe-receipt-A-2.json"])
    assert summary["probe_receipt_b_sha256"] == sha(finals["probe-receipt-B-1.json"])
    assert summary["probe_rounds"] == {"A": 2, "B": 1}
    assert summary["probe_tool_sha256"] == receipt.probe_tool_sha256()
    for name in ("inventory-output", "ledger-output"):
        assert stat.S_IMODE(paths[name].stat().st_mode) == 0o600
    assert_bounded(json.dumps(summary), world)
    again = ledger_argv(world, paths, {"inventory-output": world.root / "fresh.json",
                                       "ledger-output": paths["ledger-output"]})
    assert call(capsys, again) == (2, "", REFUSED + "w2_custody:output_exists\n")
    assert not (world.root / "fresh.json").exists()


def test_the_ledger_refuses_a_base_ledger_other_than_the_pin(world: ReplacementWorld,
                                                             capsys: pytest.CaptureFixture[str],
                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pool, "BASE_PENDING_LEDGER_SHA256", sha(b"other ledger"))
    outputs = {"inventory-output": world.root / "i.json", "ledger-output": world.root / "l.json"}
    argv = ledger_argv(world, inputs(world), outputs)
    assert call(capsys, argv) == (2, "", REFUSED + "w2_attestation:pending_ledger_digest\n")


@pytest.mark.parametrize("edit", ["lint_a", "lint_b", "no_b_receipt", "final_not_feasible", "record_infeasible",
                                  "record_planned", "other_tool", "other_allocation", "draft_changed_after_probe"])
def test_the_ledger_reruns_lint_and_requires_the_receipts_before_writing(
        world: ReplacementWorld, capsys: pytest.CaptureFixture[str], edit: str) -> None:
    receipts = world.receipts()
    code = "w2_replacement:probe_receipt"
    if edit == "lint_a":
        world.sets["A"][1]["question"] = world.sets["A"][1]["question"] + " module.py"
        code = "w2_replacement:lint"
    elif edit == "lint_b":
        world.sets["B"][2]["selected_bindings"] = ["feeds", "mailbox"]
        code = "w2_replacement:lint"
    elif edit == "no_b_receipt":
        receipts = receipts[:2]
    elif edit == "final_not_feasible":
        receipts = [*receipts[:2], world.receipt("B", 1, verdicts=("feasible", "feasible", "not_completed"))]
    elif edit == "record_infeasible":
        # F3: every draft feasible, but the round failed on a retained row.
        receipts = [*receipts[:2], world.receipt("B", 1, census=record_census(feasible=False), verdict="infeasible")]
    elif edit == "record_planned":
        planned = record_census()["planned"] - 1
        receipts = [*receipts[:2], world.receipt("B", 1, census=record_census(planned=planned,
                                                                              planned_feasible=planned))]
    elif edit == "other_tool":
        receipts = [*receipts[:2], world.receipt("B", 1, probe_tool_sha256=sha(b"other probe tool"))]
    elif edit == "other_allocation":
        receipts = [*receipts[:2], world.receipt("B", 1, allocation_sha256=sha(b"other allocation"))]
    else:
        world.sets["B"][0]["source_records"][1]["content"] += "generated later edit\n"
    outputs = {"inventory-output": world.root / "i.json", "ledger-output": world.root / "l.json"}
    assert call(capsys, ledger_argv(world, inputs(world, receipts), outputs)) == (2, "", REFUSED + code + "\n")
    assert not any(path.exists() for path in outputs.values())


# --- screen inputs and census --------------------------------------------------------------------------------


def screen_paths(world: ReplacementWorld, paths: dict[str, Path]) -> dict[str, Path]:
    return {"base-pending-ledger": paths["base-pending-ledger"], "base-screen-inputs": paths["base-screen-inputs"],
            "base-body-root": world.world.bodies, "pending-ledger": paths["ledger-output"],
            "inventory": paths["inventory-output"], "screen-inputs-output": world.root / "out-screen.json",
            "body-root-output": world.root / "out-bodies"}


def test_screen_inputs_then_census_run_on_the_ledger_output(world: ReplacementWorld,
                                                            capsys: pytest.CaptureFixture[str]) -> None:
    paths, summary = run_ledger(world, capsys)
    status, out, err = call(capsys, ["screen-inputs", *options(screen_paths(world, paths))])
    assert (status, err) == (0, "")
    printed = json.loads(out)
    screen_sha256 = sha((world.root / "out-screen.json").read_bytes())
    assert printed["screen_inputs_sha256"] == screen_sha256
    assert printed["pending_ledger_sha256"] == summary["pending_ledger_sha256"]
    assert (printed["carried"], printed["added"]) == (54, 6)
    assert_bounded(out, world)
    census_paths = {"pending-ledger": paths["ledger-output"], "inventory": paths["inventory-output"],
                    "history": paths["history"], "screen-inputs": world.root / "out-screen.json",
                    "body-root": world.root / "out-bodies"}
    argv = ["census", *options(census_paths), "--pending-ledger-sha256", summary["pending_ledger_sha256"]]
    status, out, err = call(capsys, argv)
    assert (status, err) == (0, "")
    census = json.loads(out)
    assert sorted(census) == ["basis", "inventory_sha256", "pending_ledger_sha256", "screen_inputs_sha256"]
    assert sum(census["basis"].values()) == 1140
    assert (census["pending_ledger_sha256"], census["inventory_sha256"], census["screen_inputs_sha256"]) == (
        summary["pending_ledger_sha256"], summary["inventory_sha256"], screen_sha256)
    wrong = ["census", *options(census_paths), "--pending-ledger-sha256", world.world.ledger]
    assert call(capsys, wrong) == (2, "", REFUSED + "w2_attestation:pending_ledger_digest\n")
    malformed = ["census", *options(census_paths), "--pending-ledger-sha256", "not-a-digest"]
    assert call(capsys, malformed) == (2, "", REFUSED + "usage\n")


# --- lint ----------------------------------------------------------------------------------------------------


def lint_argv(world: ReplacementWorld, paths: dict[str, Path], name: str = "A") -> list[str]:
    other = "b" if name == "A" else "a"
    return ["lint", "--set", name, *options({
        "drafts": paths[f"set-{name.lower()}"], "other-drafts": paths[f"set-{other}"],
        "base-pending-ledger": paths["base-pending-ledger"], "base-inventory": paths["base-inventory"],
        "exclusions": paths["exclusions"], "base-screen-inputs": paths["base-screen-inputs"],
        "base-body-root": world.world.bodies, "allocation": paths["allocation"],
        "echo-catalog": paths["echo-catalog"], "history": paths["history"], "catalog": paths["catalog"]})]


def test_lint_prints_a_passing_result_and_refuses_a_failing_one(world: ReplacementWorld,
                                                               capsys: pytest.CaptureFixture[str]) -> None:
    status, out, err = call(capsys, lint_argv(world, inputs(world), "B"))
    assert (status, err) == (0, "")
    assert json.loads(out) == {"set": "B", "drafts": {"B1": [], "B4": [], "B10": []}, "verdict": "pass"}
    world.sets["A"][0]["question"] += " run.sh"
    paths = inputs(world)
    status, out, err = call(capsys, lint_argv(world, paths))
    assert (status, err) == (2, REFUSED + "w2_replacement:lint\n")
    assert json.loads(out) == {"set": "A", "drafts": {"A1": ["echo:gold_path"], "A4": [], "A10": []},
                               "verdict": "fail"}
    assert_bounded(out, world)
    argv = lint_argv(world, paths)
    assert call(capsys, [*argv[:2], "C", *argv[3:]]) == (2, "", REFUSED + "usage\n")


def test_lint_reads_the_allocation_and_echo_pins_at_call_time(
        world: ReplacementWorld, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    paths = inputs(world)
    monkeypatch.setattr(cli, "ECHO_CATALOG_SHA256", sha(b"another catalog"))
    assert call(capsys, lint_argv(world, paths)) == (2, "", REFUSED + "w2_replacement:echo_calibration\n")
    monkeypatch.setattr(selection, "APPROVED_ALLOCATION_SHA256", sha(b"another allocation"))
    assert call(capsys, lint_argv(world, paths)) == (2, "", REFUSED + "w2_selection:allocation_digest\n")


def test_lint_and_ledger_refuse_a_catalog_the_history_does_not_name(
        world: ReplacementWorld, capsys: pytest.CaptureFixture[str]) -> None:
    # W2-SUPP-6: ``--catalog`` is bound through the base ledger's history; here the history names the generated
    # catalog, so the public mixed-v1 catalog given as ``--catalog`` is not the history's.
    paths = {**inputs(world), "catalog": ECHO_CATALOG_PATH}
    assert call(capsys, lint_argv(world, paths)) == (2, "", REFUSED + "w2_replacement:ledger_catalog\n")
    outputs = {"inventory-output": world.root / "i.json", "ledger-output": world.root / "l.json"}
    assert call(capsys, ledger_argv(world, paths, outputs)) == (2, "", REFUSED + "w2_replacement:ledger_catalog\n")
    assert not any(path.exists() for path in outputs.values())


# --- council cases and label map -----------------------------------------------------------------------------


def council_paths(world: ReplacementWorld, paths: dict[str, Path]) -> dict[str, Path]:
    return {"pending-ledger": paths["ledger-output"], "base-pending-ledger": paths["base-pending-ledger"],
            "inventory": paths["inventory-output"], "history": paths["history"],
            "screen-inputs": world.root / "out-screen.json", "catalog": paths["catalog"],
            "historical-index": paths["historical-index"], "body-root": world.root / "out-bodies"}


def test_council_cases_then_label_map_run_on_the_screen_inputs(world: ReplacementWorld,
                                                               capsys: pytest.CaptureFixture[str],
                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    paths, summary = run_ledger(world, capsys)
    assert call(capsys, ["screen-inputs", *options(screen_paths(world, paths))])[0] == 0
    common = council_paths(world, paths)
    outputs = {"council-cases-output": world.root / "cases.json", "label-map-output": world.root / "labels.json"}
    monkeypatch.setattr(attestation, "APPROVED_SCREEN_INPUTS_SHA256", None)  # unpinned, as until W2-SUPP-P1
    assert call(capsys, ["council-cases", *options(common), *options(outputs)]) == (
        2, "", REFUSED + "w2_replacement:screen_inputs_unpinned\n")
    monkeypatch.setattr(attestation, "APPROVED_SCREEN_INPUTS_SHA256", sha(common["screen-inputs"].read_bytes()))
    assert call(capsys, ["council-cases", *options(common), *options(outputs)]) == (
        2, "", REFUSED + "w2_attestation:pending_ledger_digest\n")
    monkeypatch.setattr(attestation, "APPROVED_PENDING_LEDGER_SHA256", summary["pending_ledger_sha256"])
    status, out, err = call(capsys, ["council-cases", *options(common), *options(outputs)])
    assert (status, err) == (0, "")
    cases, labels = outputs["council-cases-output"].read_bytes(), outputs["label-map-output"].read_bytes()
    assert json.loads(out) == {"council_cases_sha256": sha(cases), "label_map_sha256": sha(labels),
                               "candidates": 24, "historical": 36, "judged_pairs": 339}
    for path in outputs.values():
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert call(capsys, ["council-cases", *options(common), *options(outputs)]) == (
        2, "", REFUSED + "w2_custody:output_exists\n")
    verify = ["label-map", *options(common), *options({"council-cases": outputs["council-cases-output"],
                                                       "label-map": outputs["label-map-output"]})]
    status, out, err = call(capsys, verify)
    assert (status, err) == (0, "")
    assert json.loads(out) == {"council_cases_sha256": sha(cases), "label_map_sha256": sha(labels)}
    document = json.loads(cases)
    document["judged_pairs"] = document["judged_pairs"][1:]
    tampered = world.root / "tampered.json"
    tampered.write_bytes(canon(document))
    verify[verify.index(str(outputs["council-cases-output"]))] = str(tampered)
    assert call(capsys, verify) == (2, "", REFUSED + "w2_replacement:label_map_mismatch\n")


# --- dispatch ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("argv, code", [([], "usage"), (["probe"], "usage"), (["compose"], "usage"),
                                        (["precheck"], "usage"),
                                        (["council-cases"], "usage"), (["label-map", "--anything", "x"], "usage"),
                                        (["ledger", "--unknown", "x"], "usage")])
def test_unknown_and_malformed_subcommands_are_refused(world: ReplacementWorld, capsys: pytest.CaptureFixture[str],
                                                       argv: list[str], code: str) -> None:
    assert call(capsys, argv) == (2, "", REFUSED + code + "\n")
    assert set(cli.STEPS) == {"lint", "ledger", "screen-inputs", "census", "council-cases", "label-map", "precheck",
                              "compose"}


def test_the_interpreter_guard_runs_before_anything_is_read(world: ReplacementWorld,
                                                            capsys: pytest.CaptureFixture[str],
                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    def guard() -> None:
        raise SupplementError("w2_custody:interpreter")

    def unread(_path: Path) -> bytes:
        raise AssertionError("an input was read")

    monkeypatch.setattr(custody_io, "check_interpreter", guard)
    monkeypatch.setattr(cli, "read_input", unread)
    paths = inputs(world)
    for argv in (lint_argv(world, paths), ["council-cases"], []):
        assert call(capsys, argv) == (2, "", REFUSED + "w2_custody:interpreter\n")
