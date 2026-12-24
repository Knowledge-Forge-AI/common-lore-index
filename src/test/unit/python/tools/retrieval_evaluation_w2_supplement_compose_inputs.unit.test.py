"""Prove W2-SUPP-3 ``compose`` input binding: the base council, the case file, the supplement pairs file, the
read back and the CLI steps.

These tests were split unchanged from ``retrieval_evaluation_w2_supplement_compose.unit.test.py``
by CLOE-RC010-W5REC-INV3 so that each module meets the 400-line file-length profile; no test, assertion
or helper was edited.
"""

from __future__ import annotations

from collections.abc import Callable
import copy
from dataclasses import replace
import json
from pathlib import Path
import stat
from typing import Any

import pytest

from common_lore_index_test_support.w2_compose_world import JUDGED_BASES, ComposeWorld
from common_lore_index_test_support.w2_council_intake_world import COUNCIL, COUNCIL_CASES, canon, refused, sha
import retrieval_evaluation_w2_council_intake as intake
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_replacement as cli
import retrieval_evaluation_w2_replacement_pool as pool
import retrieval_evaluation_w2_source_attestation as attestation
import retrieval_evaluation_w2_supplement_compose as compose
from retrieval_supplement_primitives import SupplementError

REFUSED = "retrieval_evaluation_w2_replacement refused: "


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> ComposeWorld:
    return ComposeWorld(tmp_path_factory.mktemp("compose"))


@pytest.fixture
def world(built: ComposeWorld, monkeypatch: pytest.MonkeyPatch) -> ComposeWorld:
    monkeypatch.setattr(attestation, "BODY_SCREEN_PAIRS", built.body_screen)
    edited = copy.copy(built)
    edited.supplement = copy.deepcopy(built.supplement)
    return edited


def run(world: ComposeWorld, **overrides: Any) -> compose.Composed:
    return compose.compose(world.inputs(**overrides))


# --- base council --------------------------------------------------------------------------------------------------


def test_the_base_council_is_read_by_the_intake_at_the_base_pins(world: ComposeWorld) -> None:
    refused("w2_intake:disposition_digest", lambda: run(world, expected_base_disposition_sha256="sha256:" + "0" * 64))
    refused("w2_intake:label_map_council_cases",
            lambda: run(world, expected_base_council_cases_sha256="sha256:" + "0" * 64))
    label_map = copy.deepcopy(world.base.label_map)
    label_map["entries"][0]["label"] = "N99"
    refused("w2_intake:unknown_label", lambda: run(world, base_label_map=canon(label_map)))
    refused("w2_intake:label_map_scope", lambda: run(world, base_label_map=world.label_map_raw))
    refused("w2_attestation:pending_ledger_digest", lambda: run(world, precheck=world.precheck_inputs(
        expected_base_ledger_sha256="sha256:" + "0" * 64)))


# --- new council inputs --------------------------------------------------------------------------------------------


def test_the_new_label_map_must_name_the_given_case_file(world: ComposeWorld) -> None:
    refused("w2_intake:label_map_council_cases", lambda: run(world, council_cases=world.cases_raw + b" "))


def _case_edit(world: ComposeWorld, edit: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
    document = json.loads(world.cases_raw)
    edit(document)
    raw = canon(document)
    label_map = world.relabelled_map(raw)
    world.supplement.update(council_cases_sha256=sha(raw), label_map_sha256=sha(label_map))
    return {"council_cases": raw, "label_map": label_map, "supplement_pairs": world.supplement_raw}


@pytest.mark.parametrize("case", ["schema", "extra_key", "ledger", "inventory", "history", "screen_inputs", "catalog",
                                  "historical_index"])
def test_the_case_file_binds_the_new_inputs(world: ComposeWorld, case: str) -> None:
    edits: dict[str, Callable[[dict[str, Any]], None]] = {
        "schema": lambda document: document.update(schema="other"),
        "extra_key": lambda document: document.update(extra=1),
        "ledger": lambda document: document.update(pending_ledger_sha256=world.base.ledger),
        "inventory": lambda document: document.update(inventory_sha256=world.base.ledger),
        "history": lambda document: document.update(history_sha256=world.base.ledger),
        "screen_inputs": lambda document: document.update(screen_inputs_sha256=sha(world.replacement.screen_raw)),
        "catalog": lambda document: document.update(catalog_sha256="not a digest"),
        "historical_index": lambda document: document.update(historical_index_sha256=None),
    }
    refused("w2_replacement:council_cases", lambda: run(world, **_case_edit(world, edits[case])))


def test_a_relabelled_case_file_with_its_map_still_composes(world: ComposeWorld) -> None:
    assert json.loads(run(world, **_case_edit(world, lambda document: None)).raw)["cases_sha256"] == sha(
        world.cases_raw)


@pytest.mark.parametrize("case", ["missing", "extra", "swapped", "relabelled", "reordered"])
def test_the_case_files_judged_pairs_must_be_the_rederived_list(world: ComposeWorld, case: str) -> None:
    def edit(document: dict[str, Any]) -> None:
        judged = document["judged_pairs"]
        if case == "missing":
            judged.pop()
        elif case == "extra":
            judged.append(dict(judged[0], pair_id="f" * 64))
        elif case == "swapped":
            judged[0]["a"], judged[0]["b"] = judged[0]["b"], judged[0]["a"]
        elif case == "relabelled":
            judged[0]["a"] = judged[1]["a"] if judged[1]["a"] != judged[0]["a"] else judged[2]["a"]
        else:
            judged[0], judged[1] = judged[1], judged[0]

    refused("w2_replacement:judged_pairs", lambda: run(world, **_case_edit(world, edit)))


# --- supplement pairs ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("case", ["schema", "extra_key", "missing_key", "ledger", "cases", "label_map",
                                  "instructions", "row_keys", "row_final", "row_basis", "row_kind", "row_pair_id",
                                  "unsorted", "duplicate", "rows_shape", "not_json"])
def test_a_malformed_supplement_pairs_file_refuses(world: ComposeWorld, case: str) -> None:
    supplement = world.supplement
    rows = supplement["rows"]
    edits: dict[str, Callable[[], None]] = {
        "schema": lambda: supplement.update(schema="cloe-w2-council-pairs-v1"),
        "extra_key": lambda: supplement.update(extra=1),
        "missing_key": lambda: supplement.pop("instructions_sha256"),
        "ledger": lambda: supplement.update(pending_ledger_sha256=world.base.ledger),
        "cases": lambda: supplement.update(council_cases_sha256=COUNCIL_CASES),
        "label_map": lambda: supplement.update(label_map_sha256=sha(world.base_label_map)),
        "instructions": lambda: supplement.update(instructions_sha256="instructions"),
        "row_keys": lambda: rows[0].update(note="x"),
        "row_final": lambda: rows[0].update(final="unresolved"),
        "row_basis": lambda: rows[0].update(basis="round3+council"),
        "row_kind": lambda: rows[0].update(kind="external"),
        "row_pair_id": lambda: rows[0].update(pair_id="sha256:" + rows[0]["pair_id"]),
        "unsorted": lambda: rows.insert(0, rows.pop(1)),
        "duplicate": lambda: rows.insert(1, dict(rows[0])),
        "rows_shape": lambda: supplement.update(rows={}),
    }
    raw = b"[" if case == "not_json" else None
    if raw is None:
        edits[case]()
        raw = world.supplement_raw
    refused(compose.SUPPLEMENT, lambda: run(world, supplement_pairs=raw))


@pytest.mark.parametrize("case", ["missing", "extra", "relabelled", "kind", "other_ledger_id"])
def test_supplement_rows_must_be_exactly_the_judged_pairs(world: ComposeWorld, case: str) -> None:
    rows = world.supplement["rows"]
    if case == "missing":
        rows.pop(5)
    elif case == "extra":
        rows.append(dict(rows[-1], pair_id="f" * 64))
    elif case == "relabelled":
        rows[0]["a"], rows[0]["b"] = rows[0]["b"], rows[0]["a"]
    elif case == "kind":
        rows[0]["kind"] = "internal" if rows[0]["kind"] == "historical" else "historical"
    else:
        rows[0]["pair_id"] = world.base.pid(rows[0]["kind"], *sorted(world.base.candidates)[:2])
        rows.sort(key=lambda row: row["pair_id"])
    refused("w2_replacement:judged_pairs", lambda: run(world, supplement_pairs=world.supplement_raw))


@pytest.mark.parametrize("council", [
    {"fable": "generated-model-1 high", "codex": "generated-model-2 high"},
    {**COUNCIL, "fable": "generated-model-9 high"},
    {**{key: value for key, value in COUNCIL.items() if key != "gemini"}, "other": COUNCIL["gemini"]},
    [],
])
def test_different_members_refuse(world: ComposeWorld, council: Any) -> None:
    world.supplement["council"] = council
    refused("w2_replacement:members", lambda: run(world, supplement_pairs=world.supplement_raw))


def test_every_judged_basis_is_accepted_and_carried_through(world: ComposeWorld) -> None:
    for basis in JUDGED_BASES:
        for row in world.supplement["rows"]:
            row["basis"] = basis
        result = run(world, supplement_pairs=world.supplement_raw)
        assert result.counts["judged"]["by_basis"][basis] == 339


def test_the_read_back_refuses_a_disposition_whose_carried_rows_changed(world: ComposeWorld,
                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    real = compose.read_disposition
    calls: list[int] = []

    def altered(raw: bytes, *args: Any, **kwargs: Any) -> intake.Disposition:
        read = real(raw, *args, **kwargs)
        calls.append(1)
        if len(calls) < 2:
            return read
        bases = dict(read.bases)
        pair = next(pair for pair, basis in bases.items() if basis == "round2+prompter" and pair[2] not in set(
            world.result.added) and pair[1] not in set(world.result.added))
        bases[pair] = "round1_unanimous_ge_0.95"
        return replace(read, bases=bases)

    monkeypatch.setattr(compose, "read_disposition", altered)
    refused("w2_replacement:compose_readback", lambda: run(world))


# --- CLI -----------------------------------------------------------------------------------------------------------


@pytest.fixture
def pinned(world: ComposeWorld, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    monkeypatch.setattr(custody_io, "check_interpreter", lambda: None)
    monkeypatch.setattr(pool, "BASE_PENDING_LEDGER_SHA256", world.base.ledger)
    monkeypatch.setattr(attestation, "APPROVED_PENDING_LEDGER_SHA256", world.ledger_sha256)
    monkeypatch.setattr(attestation, "APPROVED_SCREEN_INPUTS_SHA256", sha(world.screen_raw))
    monkeypatch.setattr(compose, "BASE_SOURCE_ATTESTATION_SHA256", sha(world.base_attestation))
    monkeypatch.setattr(compose, "BASE_DISPOSITION_SHA256", sha(world.base_disposition))
    monkeypatch.setattr(compose, "BASE_COUNCIL_CASES_SHA256", COUNCIL_CASES)
    root = world.replacement.root / "cli"
    root.mkdir(exist_ok=True)
    documents = {"pending-ledger": world.result.ledger_raw, "inventory": world.result.inventory_raw,
                 "history": world.base.history_raw, "screen-inputs": world.screen_raw,
                 "attestation": world.attestation, "base-pending-ledger": world.base.pending_raw,
                 "base-attestation": world.base_attestation, "base-disposition": world.base_disposition,
                 "base-label-map": world.base_label_map, "council-cases": world.cases_raw,
                 "label-map": world.label_map_raw, "supplement-pairs": world.supplement_raw}
    paths = {name: root / f"{name}.json" for name in documents}
    for name, raw in documents.items():
        if not paths[name].exists():
            paths[name].write_bytes(raw)
    return {**paths, "body-root": world.bodies}


def _options(paths: dict[str, Path], names: tuple[str, ...]) -> list[str]:
    return [word for name in names for word in (f"--{name}", str(paths[name]))]


def call(capsys: pytest.CaptureFixture[str], argv: list[str]) -> tuple[int, str, str]:
    status = cli.main(argv)
    out, err = capsys.readouterr()
    return status, out, err


def test_the_precheck_step_prints_the_carried_count_and_digests(world: ComposeWorld, pinned: dict[str, Path],
                                                                capsys: pytest.CaptureFixture[str]) -> None:
    status, out, err = call(capsys, ["precheck", *_options(pinned, cli.PRECHECK_PATHS)])
    assert (status, err) == (0, "")
    assert json.loads(out) == {"carried": 801, "added": 6, "base_pending_ledger_sha256": world.base.ledger,
                               "pending_ledger_sha256": world.ledger_sha256,
                               "base_source_attestation_sha256": sha(world.base_attestation),
                               "source_attestation_sha256": sha(world.attestation)}
    assert str(world.replacement.root) not in out
    # S4 runs before the council: precheck takes no council input.
    assert call(capsys, ["precheck", *_options(pinned, cli.COMPOSE_PATHS)])[2] == REFUSED + "usage\n"


def test_the_compose_step_writes_both_outputs_exclusively(world: ComposeWorld, pinned: dict[str, Path],
                                                          capsys: pytest.CaptureFixture[str]) -> None:
    outputs = {"disposition-output": world.replacement.root / "cli" / "disposition.json",
               "pairs-index-output": world.replacement.root / "cli" / "pairs-index.json"}
    argv = ["compose", *_options(pinned, cli.COMPOSE_PATHS), *_options(outputs, tuple(outputs))]
    status, out, err = call(capsys, argv)
    assert (status, err) == (0, "")
    disposition, index = (outputs[name].read_bytes() for name in outputs)
    expected = run(world)
    assert (disposition, index) == (expected.raw, expected.index_raw)
    for path in outputs.values():
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    printed = json.loads(out)
    assert printed == {**expected.digests, **expected.counts, "pairs": 1140,
                       "semantic_eligible": expected.semantic_eligible}
    assert str(world.replacement.root) not in out and "N0" not in out
    assert call(capsys, argv) == (2, "", REFUSED + "w2_custody:output_exists\n")


@pytest.mark.parametrize("step", ["precheck", "compose"])
def test_the_steps_refuse_unpinned_before_reading_any_input(world: ComposeWorld, pinned: dict[str, Path],
                                                            capsys: pytest.CaptureFixture[str],
                                                            monkeypatch: pytest.MonkeyPatch, step: str) -> None:
    def unread(_path: Path) -> bytes:
        raise AssertionError("an input was read")

    names = cli.PRECHECK_PATHS if step == "precheck" else cli.COMPOSE_PATHS
    outputs = {"disposition-output": world.replacement.root / "cli" / "unpinned-disposition.json",
               "pairs-index-output": world.replacement.root / "cli" / "unpinned-index.json"}
    argv = [step, *_options(pinned, names), *(_options(outputs, tuple(outputs)) if step == "compose" else [])]
    monkeypatch.setattr(cli, "read_input", unread)
    monkeypatch.setattr(attestation, "read_input", unread)
    monkeypatch.setattr(compose, "BASE_SOURCE_ATTESTATION_SHA256", None)
    assert call(capsys, argv) == (2, "", REFUSED + "w2_replacement:base_attestation_unpinned\n")
    monkeypatch.setattr(compose, "BASE_SOURCE_ATTESTATION_SHA256", sha(world.base_attestation))
    monkeypatch.setattr(attestation, "APPROVED_SCREEN_INPUTS_SHA256", None)
    assert call(capsys, argv) == (2, "", REFUSED + "w2_replacement:screen_inputs_unpinned\n")
    assert not any(path.exists() for path in outputs.values())


def test_the_compose_step_reads_its_pins_at_call_time(world: ComposeWorld, pinned: dict[str, Path],
                                                      capsys: pytest.CaptureFixture[str],
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    outputs = {"disposition-output": world.replacement.root / "cli" / "late-disposition.json",
               "pairs-index-output": world.replacement.root / "cli" / "late-index.json"}
    argv = ["compose", *_options(pinned, cli.COMPOSE_PATHS), *_options(outputs, tuple(outputs))]
    monkeypatch.setattr(compose, "BASE_DISPOSITION_SHA256", "sha256:" + "0" * 64)
    assert call(capsys, argv) == (2, "", REFUSED + "w2_intake:disposition_digest\n")
    monkeypatch.setattr(compose, "BASE_DISPOSITION_SHA256", sha(world.base_disposition))
    monkeypatch.setattr(compose, "BASE_SOURCE_ATTESTATION_SHA256", "sha256:" + "0" * 64)
    assert call(capsys, argv) == (2, "", REFUSED + "w2_replacement:base_attestation\n")
    monkeypatch.setattr(compose, "BASE_SOURCE_ATTESTATION_SHA256", sha(world.base_attestation))
    monkeypatch.setattr(pool, "BASE_PENDING_LEDGER_SHA256", "sha256:" + "0" * 64)
    assert call(capsys, argv) == (2, "", REFUSED + "w2_attestation:pending_ledger_digest\n")
    assert not any(path.exists() for path in outputs.values())


def test_a_refusal_is_a_supplement_error(world: ComposeWorld) -> None:
    with pytest.raises(SupplementError):
        run(world, supplement_pairs=b"{}")
