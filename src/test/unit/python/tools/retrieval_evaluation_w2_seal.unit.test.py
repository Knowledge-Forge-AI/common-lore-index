"""Prove the W2-BUILD-5 sealer: a generated run from selection to binding v3 (W2-RERUN-4), and every seal refusal.

The world is ``common_lore_index_test_support.w2_cohort_world``. The sealed documents must pass
``authenticate_matched_study`` and carry the pinned freshness derivation, council counts and exposure parties. The
sealer must refuse a per-arm plan conflict, a gold range outside the source and a wrong generation census (through
catalog recomputation), a closure that differs from ``matched_closure``, receipts naming other commits, trees or
closures, a council pair-file digest other than the pin, and any edited step-2 document. A selected candidate with a
non-``distinct`` ``semantic`` flag cannot pass selection, so it is proved on a forged selection: both semantic
freshness counts are nonzero and authentication refuses. The CLI writes nothing on refusal and prints no path,
member name, prompter identifier or attempt identifier. The step 4b refusals, the prior chain and custody record v2's
sections are proved in ``retrieval_evaluation_w2_seal_cells.unit.test.py``.
"""

from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path
import stat
from typing import Any

import pytest

from common_lore_index_test_support.w2_cohort_world import (
    ATTEMPT,
    CLOSURE,
    COMMIT,
    OVERLAP_INDEX,
    PROMPTER,
    TREE,
    CohortWorld,
    cohort_rows,
)
from common_lore_index_test_support.w2_council_intake_world import COUNCIL, canon, refused, sha
from common_lore_index_test_support.w2_selection_world import SECRET_MARKERS
import retrieval_evaluation_matched_binding as binding
import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_mixed_request_projection import project_mixed_tasks
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_seal_records as seal_records

OUTPUTS = ("freeze", "freshness", "custody", "binding")


@pytest.fixture
def cw(tmp_path: Path, monkeypatch: Any) -> CohortWorld:
    world = CohortWorld(tmp_path.resolve())
    world.pin(monkeypatch)
    return world


def _documents(result: cohort.Sealed, inputs: dict[str, bytes]) -> dict[str, bytes]:
    return {"criteria": inputs["criteria"], "calibration": inputs["calibration"], "allocation": inputs["allocation"],
            "catalog": inputs["catalog"], "freeze": result.freeze, "freshness": result.freshness,
            "exposure": inputs["exposure"], "custody": result.custody,
            "cell_feasibility": inputs["cell_feasibility"], "cell_exclusions": inputs["cell_exclusions"]}


def test_a_generated_run_seals_an_authenticated_binding(cw: CohortWorld) -> None:
    inputs = cw.seal_documents()
    result = cohort.seal(inputs, cw.custodian())
    documents = _documents(result, inputs)
    assert json.loads(result.binding) == {"schema": "cloe-w2-matched-study-binding-v3",
                                          "documents": {name: sha(raw) for name, raw in documents.items()}}
    study = binding.authenticate_matched_study(result.binding, documents, expected_binding_sha256=sha(result.binding),
                                               destination_digests=cw.destinations, live_candidate_digests=CLOSURE)
    assert [task.task_id for task in study.tasks] == [f"w2-matched-{slot:02d}" for slot in range(1, 13)]
    schedule = project_mixed_tasks(study.tasks, expected_cases=study.cases, attempt_id=ATTEMPT,
                                   destination_digests=cw.destinations).schedule
    freeze = json.loads(result.freeze)
    assert freeze["schedule_sha256"] == sha(schedule) and freeze["candidate_closure_digests"] == CLOSURE
    assert freeze["cases_sha256"] == sha(canon([[task.task_id, task.generation] for task in study.tasks]))
    freshness = json.loads(result.freshness)
    assert all(freshness[name] == 0 for name in ("exact_matches", "near_duplicate_sources", "paraphrased_intents",
                                                 "equivalent_gold_targets"))
    record = json.loads(result.custody)
    assert record["construction"]["census"] == {"candidates": 24, "historical": 36, "historical_pairs": 864,
                                                "internal_pairs": 276, "pairs": 1140, "eligible": 23, "selected": 12}
    assert {name: record["construction"][field] for name, field in (
        ("pair_ledger", "pair_ledger_sha256"), ("label_map", "label_map_sha256"),
        ("attestation", "source_attestation_sha256"), ("disposition", "council_disposition_sha256"))} == {
        name: sha(inputs[name]) for name in ("pair_ledger", "label_map", "attestation", "disposition")}
    council = record["council"]
    assert (council["round1_settled"], council["round2_settled"], council["referred"], council["overlap_pairs"]) == (
        1096, 44, 0, 2)
    assert council["members"] == {name: {"model_effort": COUNCIL[name],
                                         "journal_sha256": sha(path.read_bytes())} for name, path in cw.journals}
    assert council["prompter_review_sha256"] == sha(cw.review.read_bytes())
    parties = record["case_exposure"]["parties"]
    assert {(party["role"], party["identifier"]) for party in parties if party["kind"] == "dispatch_run"} == {
        (role, sha(path.read_bytes())) for role, path in cw.runs}
    assert {party["identifier"] for party in parties if party["role"] == "council_member"} == set(COUNCIL)
    assert [party["identifier"] for party in parties if party["role"] == "prompter"] == [PROMPTER]
    assert (record["screen"]["body_measured"], record["screen"]["identity_screened"],
            record["screen"]["no_source_records"]) == (825, 88, 227)
    assert record["screen"]["tool_sha256s"] == {"source_attestation": seal_records.attestation_tool_sha256(),
                                                "council_intake": seal_records.council_intake.tool_sha256(),
                                                "selection": seal_records.selection.tool_sha256()}
    assert result.summary["binding_sha256"] == sha(result.binding) and result.summary["parties"] == len(parties)
    assert record["schema"] == "cloe-w2-matched-custody-record-v3" and study.record_cells is not None
    cells = record["cell_feasibility"]
    assert (cells["record_sha256"], cells["exclusions_sha256"]) == (sha(inputs["cell_feasibility"]),
                                                                    sha(inputs["cell_exclusions"]))
    assert (cells["iterations"], cells["eligible_after_exclusions"]) == (1, 23)
    assert cells["census"] == json.loads(inputs["cell_feasibility"])["census"]
    assert all(set(counts.values()) == {0} for counts in cells["excluded_by_arm"].values())
    files = {name: sha(path.read_bytes()) for name, path in cw.supplement_files.items()}
    assert record["prior_attempts"] == [{
        "attempt_id": "rc010-w2-heldout-1", "binding_sha256": sha(cw.prior_binding.read_bytes()),
        "scorecard_sha256": sha(cw.prior_scorecard.read_bytes()), "disposition": "terminal_not_accepted_superseded"}, {
        "attempt_id": "rc010-w2-heldout-2", "result_sha256": files["attempt2-result"],
        "cells_record_sha256": files["attempt2-cells"], "exclusions_sha256": files["attempt2-exclusions"],
        "iterations": 2, "binding_sha256": None, "scorecard_sha256": None, "disposition": "terminal_stopped_pre_seal",
        "stop_code": "w2_selection:unfilled_slot", "stop_step": "R2.3 (select, iteration 3)"}]
    outcome = record["outcome_exposure"]
    assert outcome["attested_by"] == "custodian" and all(party["tunes_retrieval"] is False for party in outcome["parties"])
    assert outcome["repository_public"] is True
    assert {(party["role"], party["identifier"]) for party in outcome["parties"]} == {
        ("prompter", PROMPTER), *((role, sha(path.read_bytes())) for role, path in cw.outcome_runs)}
    supplement = record["supplement"]
    assert supplement["base_disposition_sha256"] == sha(inputs["base_disposition"]) == custody.BASE_DISPOSITION_SHA256
    assert supplement["base_pending_ledger_sha256"] == sha(inputs["base_pending_ledger"])
    assert supplement["added"] == sorted(cw.scenario.added) and supplement["withdrawn"] == cw.scenario.withdrawn
    assert (supplement["carried"], supplement["judged"]) == (cw.scenario.counts["carried"], cw.scenario.counts["judged"])
    assert supplement["carried"]["pairs"] + supplement["judged"]["pairs"] == 1140
    assert supplement["council_pairs_sha256"] == sha(inputs["supplement_pairs"])
    assert supplement["members"] == {name: {"journal_sha256": sha(path.read_bytes())}
                                     for name, path in cw.supplement_journals}
    assert supplement["probe_rounds"] == {"A": 1, "B": 2} and supplement["maintainer_review_sha256"] is None
    assert (supplement["brief_sha256"], supplement["probe_lines_sha256"], supplement["historical_index_sha256"],
            supplement["prompter_review_sha256"]) == (files["brief"], files["probe-lines"], files["historical-index"],
                                                      files["supplement-review"])
    assert supplement["reranked_from_attempt_1"] == 2 and sum(supplement["reranked_by_target"].values()) >= 2


def _forged_freshness(cw: CohortWorld, result: cohort.Sealed, inputs: dict[str, bytes]) -> bytes:
    selected = json.loads(inputs["selection"])["selected"]
    overlap_candidate = cw.sw.commitment(OVERLAP_INDEX)
    assert overlap_candidate not in selected
    forged = [overlap_candidate if commitment == cw.sw.commitment(OVERLAP_INDEX - 1) else commitment
              for commitment in selected]
    assert overlap_candidate in forged
    fresh = json.loads(result.freshness)
    return seal_records.freshness_record(json.loads(inputs["pair_ledger"]), json.loads(inputs["overlap"]), forged,
                                         catalog_sha256=fresh["catalog_sha256"],
                                         prior_catalog_sha256=fresh["prior_catalog_sha256"],
                                         cases_sha256=fresh["cases_sha256"])


def test_a_forged_selection_with_a_semantic_overlap_fails_freshness(cw: CohortWorld) -> None:
    inputs = cw.seal_documents()
    result = cohort.seal(inputs, cw.custodian())
    forged = _forged_freshness(cw, result, inputs)
    counts = json.loads(forged)
    assert (counts["paraphrased_intents"], counts["equivalent_gold_targets"]) == (2, 2)
    assert (counts["exact_matches"], counts["near_duplicate_sources"]) == (0, 0)
    documents = _documents(result, inputs) | {"freshness": forged}
    raw = canon({"schema": binding.BINDING_V3_SCHEMA,
                 "documents": {name: sha(value) for name, value in documents.items()}})
    refused("matched_study:freshness", lambda: binding.authenticate_matched_study(
        raw, documents, expected_binding_sha256=sha(raw), destination_digests=cw.destinations,
        live_candidate_digests=CLOSURE))
    selection = json.loads(inputs["selection"])
    selection["selected"][selection["selected"].index(cw.sw.commitment(OVERLAP_INDEX - 1))] = cw.sw.commitment(
        OVERLAP_INDEX)
    refused("w2_cohort:selection_mismatch", lambda: cohort.seal(inputs | {"selection": canon(selection)},
                                                                cw.custodian()))


def _rows_world(tmp_path: Path, monkeypatch: Any,
                edit: Callable[[dict[str, Any]], None]) -> tuple[CohortWorld, dict[str, bytes]]:
    """A world whose slot-1 rows are edited; documents the seal reads after the catalog are placeholders."""
    rows = cohort_rows()
    for row in rows[:2]:
        edit(row)
    root = tmp_path.resolve() / "edited"
    root.mkdir()
    world = CohortWorld(root, rows)
    world.pin(monkeypatch)
    placeholders = {name: b"{}" for name in cohort.SEAL_FIELDS if name not in world.documents}
    return world, world.documents | placeholders


def _plan_conflict(row: dict[str, Any]) -> None:
    row["query_plan"]["captured_projection_reference:sqlite"]["query"] += "-other"


def _gold_range(row: dict[str, Any]) -> None:
    row["gold_targets"][0]["end_line"] = 2


def _generation(row: dict[str, Any]) -> None:
    row["generation"] = 3 - row["generation"]


@pytest.mark.parametrize(("edit", "code"), [(_plan_conflict, "w2_catalog:plan_conflict"),
                                            (_gold_range, "w2_catalog:gold_range"),
                                            (_generation, "w2_catalog:generation_census")])
def test_the_seal_recomputes_the_catalog_and_refuses_its_defects(tmp_path: Path, monkeypatch: Any, edit: Any,
                                                                 code: str) -> None:
    world, documents = _rows_world(tmp_path, monkeypatch, edit)
    refused(code, lambda: cohort.seal(documents, world.custodian()))


def test_an_edited_catalog_is_refused(cw: CohortWorld) -> None:
    inputs = cw.seal_documents()
    catalog = json.loads(inputs["catalog"])
    catalog["tasks"][0]["question"] = "Find another generated marker."
    refused("w2_seal:catalog_mismatch", lambda: cohort.seal(inputs | {"catalog": canon(catalog)}, cw.custodian()))


def test_a_closure_mismatch_with_matched_closure_is_refused(cw: CohortWorld, monkeypatch: Any) -> None:
    inputs = cw.seal_documents()
    cw.pin(monkeypatch, closure=CLOSURE | {"tools/generated_drift.py": sha(b"generated drift")})
    refused("w2_seal:receipt_closure", lambda: cohort.seal(inputs, cw.custodian()))


@pytest.mark.parametrize("receipt", ["catalog_receipt", "setup_receipt", "witness_receipt"])
@pytest.mark.parametrize(("field", "value", "code"), [("commit", "3" * 40, "w2_seal:receipt_checkout"),
                                                      ("tree", "4" * 40, "w2_seal:receipt_checkout"),
                                                      ("closure_sha256", sha(b"other"), "w2_seal:receipt_closure")])
def test_a_prior_receipt_naming_another_checkout_is_refused(cw: CohortWorld, receipt: str, field: str, value: str,
                                                            code: str) -> None:
    inputs = cw.seal_documents()
    document = json.loads(inputs[receipt])
    document[field] = value
    refused(code, lambda: cohort.seal(inputs | {receipt: canon(document)}, cw.custodian()))


@pytest.mark.parametrize("receipt", ["catalog_receipt", "setup_receipt", "witness_receipt"])
def test_a_receipt_naming_other_outputs_is_refused(cw: CohortWorld, receipt: str) -> None:
    inputs = cw.seal_documents()
    document = json.loads(inputs[receipt])
    field = sorted(document["outputs"])[0]
    document["outputs"][field] = sha(b"generated other output")
    refused("w2_seal:receipt_outputs", lambda: cohort.seal(inputs | {receipt: canon(document)}, cw.custodian()))


def test_the_pairs_pin_and_every_rebuilt_document_are_checked(cw: CohortWorld, monkeypatch: Any) -> None:
    inputs = cw.seal_documents()
    ledger = json.loads(inputs["pair_ledger"])
    first = next(iter(ledger["internal_pairs"]))
    ledger["internal_pairs"][first]["exact"] = "overlap"
    refused("w2_seal:pair_ledger_mismatch", lambda: cohort.seal(inputs | {"pair_ledger": canon(ledger)},
                                                                cw.custodian()))
    monkeypatch.setattr(seal_records, "attestation_tool_sha256", lambda: sha(b"generated other tool"))
    refused("w2_seal:attestation_tool", lambda: cohort.seal(inputs, cw.custodian()))
    monkeypatch.setattr(custody, "APPROVED_COUNCIL_PAIRS_SHA256", sha(b"generated other pair file"))
    refused("w2_cohort:council_pairs_pin", lambda: cohort.seal(inputs, cw.custodian()))


def test_custodian_files_are_hashed_by_the_sealer(cw: CohortWorld) -> None:
    inputs = cw.seal_documents()
    refused("w2_seal:author_parties", lambda: cohort.seal(inputs, cw.custodian(dispatch_runs=cw.runs[:1])))
    refused("w2_seal:dispatch_run_input", lambda: cohort.seal(inputs, cw.custodian(
        dispatch_runs=[(role, sha(path.read_bytes())) for role, path in cw.runs])))
    refused("w2_seal:member_journals", lambda: cohort.seal(inputs, cw.custodian(member_journals=cw.journals[:2])))
    refused("matched_custody:name", lambda: cohort.seal(inputs, cw.custodian(prompter="")))
    refused("mixed_projection_attempt:invalid_id", lambda: cohort.seal(inputs, cw.custodian(attempt_id="bad id")))


# --- CLI ------------------------------------------------------------------------------------------------------


def _argv(cw: CohortWorld, paths: dict[str, Path], out: Path) -> list[str]:
    argv = ["seal"]
    for name in cohort.SEAL_FIELDS:
        argv += [f"--{name.replace('_', '-')}", str(paths[name])]
    for name, path in cw.journals:
        argv += ["--member-journal", name, str(path)]
    for role, path in cw.runs:
        argv += ["--dispatch-run", role, str(path)]
    argv += ["--prompter-review", str(cw.review), "--prompter", PROMPTER, "--attempt-id", ATTEMPT,
             "--prior-binding", str(cw.prior_binding), "--prior-scorecard", str(cw.prior_scorecard)]
    for role, path in cw.outcome_runs:
        argv += ["--outcome-run", role, str(path)]
    argv += cw.supplement_argv()
    return argv + [item for name in OUTPUTS for item in (f"--{name}-output", str(out / f"{name}.json"))]


def test_the_seal_cli_writes_authenticated_outputs_and_prints_only_digests(cw: CohortWorld, tmp_path: Path,
                                                                           capsys: Any) -> None:
    paths = cw.write_inputs(cw.seal_documents())
    out = tmp_path.resolve() / "out"
    out.mkdir()
    assert cohort.main(_argv(cw, paths, out)) == 0
    printed = capsys.readouterr()
    summary = json.loads(printed.out)
    assert printed.err == "" and printed.out == canon(summary).decode() + "\n"
    written = {name: (out / f"{name}.json").read_bytes() for name in OUTPUTS}
    assert summary["binding_sha256"] == sha(written["binding"]) and summary["custody_sha256"] == sha(written["custody"])
    assert (summary["commit"], summary["tree"], summary["closure_sha256"]) == (COMMIT, TREE, sha(canon(CLOSURE)))
    assert set(summary) == {"binding_sha256", "cases_sha256", "catalog_sha256", "cell_exclusions_sha256",
                            "cell_feasibility_sha256", "closure_sha256", "commit", "custody_sha256", "destinations_sha256", "exposure_sha256", "freeze_sha256",
                            "freshness_sha256", "parties", "schedule_sha256", "tasks", "tree"}
    for name in OUTPUTS:
        assert stat.S_IMODE((out / f"{name}.json").stat().st_mode) == 0o600
    for secret in (*SECRET_MARKERS, *COUNCIL, PROMPTER, ATTEMPT, str(tmp_path), "fixture/", "GeneratedMarker",
                   "rc010-w2-heldout-1"):
        assert secret not in printed.out
    assert cohort.main(_argv(cw, paths, out)) == 2
    assert capsys.readouterr().err == "retrieval_evaluation_w2_cohort refused: w2_cohort:output_exists\n"
    assert {name: (out / f"{name}.json").read_bytes() for name in OUTPUTS} == written


@pytest.mark.parametrize("extra", [["--dispatch-run-identifier", "cohort-author", sha(b"x")], ["--repo", "."],
                                   ["--dispatch-run", "cohort-author"]])
def test_the_seal_cli_takes_no_identifier_or_repository(cw: CohortWorld, tmp_path: Path, capsys: Any,
                                                        extra: list[str]) -> None:
    paths = cw.write_inputs(cw.seal_documents())
    out = tmp_path.resolve() / "out"
    out.mkdir()
    assert cohort.main([*_argv(cw, paths, out), *extra]) == 2
    assert capsys.readouterr().err == "retrieval_evaluation_w2_cohort refused: usage\n"
    assert list(out.iterdir()) == []


def test_a_seal_refusal_writes_nothing_and_echoes_nothing(cw: CohortWorld, tmp_path: Path, monkeypatch: Any,
                                                          capsys: Any) -> None:
    paths = cw.write_inputs(cw.seal_documents())
    out = tmp_path.resolve() / "out"
    out.mkdir()
    monkeypatch.setattr(custody, "APPROVED_COUNCIL_PAIRS_SHA256", sha(b"generated other pair file"))
    assert cohort.main(_argv(cw, paths, out)) == 2
    refusal = capsys.readouterr()
    assert refusal.out == "" and refusal.err == "retrieval_evaluation_w2_cohort refused: w2_cohort:council_pairs_pin\n"
    assert list(out.iterdir()) == []
    monkeypatch.undo()
    cw.pin(monkeypatch, commit="5" * 40)
    assert cohort.main(_argv(cw, paths, out)) == 2
    assert capsys.readouterr().err == "retrieval_evaluation_w2_cohort refused: w2_seal:receipt_checkout\n"
    assert list(out.iterdir()) == []
