"""Prove the W2-RERUN-4 seal checks over a generated cohort: step 4b's refusals, the prior chain and custody v2.

The world is ``common_lore_index_test_support.w2_cohort_world``. Its feasibility records come from
``w2_cell_record_fixture`` and are edited per test; the census and verdict are then recomputed from the edited rows.
Each record is therefore internally consistent, and only the property under test is wrong. Iteration 2 is a real
selection v2 over an exclusions document that the real writer produced (``cell_feasibility.next_exclusions``).
"""

from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
from common_lore_index_test_support.w2_cohort_world import PROMPTER, CohortWorld
from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha
import retrieval_evaluation_matched_binding as binding
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cell_feasibility as feasibility
import retrieval_evaluation_w2_cohort as cohort
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS, select_v2
import retrieval_evaluation_w2_seal_cells as seal_cells
import retrieval_evaluation_w2_selection as selection

FEASIBILITY, GOLD = "w2_seal:cell_feasibility", "w2_seal:gold_reachability"
NATIVE, GRAPH, FTS = W3_DEFAULT_ARMS[0], W3_DEFAULT_ARMS[1], W3_DEFAULT_ARMS[5]
Rows = list[dict[str, Any]]


def _planned_census(cw: CohortWorld) -> int:
    return cells_fixture.planned_census(json.loads(cw.documents["allocation"]))


@pytest.fixture
def cw(tmp_path: Path, monkeypatch: Any) -> CohortWorld:
    world = CohortWorld(tmp_path.resolve())
    world.pin(monkeypatch)
    return world


def _with_record(cw: CohortWorld, edit: Callable[[Rows], None] | None = None, *, iteration: int = 1,
                 **fields: Any) -> dict[str, bytes]:
    """The seal inputs with a regenerated record whose rows ``edit`` changed; ``fields`` override top-level keys."""
    inputs = cw.seal_documents()
    result = cohort.chain(cw.catalog_documents())
    rows = cw.cell_rows(result)
    if edit is not None:
        edit(rows)
    inputs["cell_feasibility"] = cells_fixture.record_bytes(
        rows, iteration=iteration, digests=cw.cell_digests(result, inputs["exposure"]), planned=_planned_census(cw),
        **fields)
    return inputs


def _planned(rows: Rows, arm: str) -> dict[str, Any]:
    """The first planned route on ``arm`` with positive gold."""
    return next(row for row in rows if row["arm"] == arm and row["planned_floor"] is not None and row["gold"])


def _floor_cell(cw: CohortWorld, arm: str) -> dict[str, Any]:
    return next(dict(target["cell"]) for target in json.loads(cw.documents["allocation"])["targets"]
                if target["cell"]["arm_id"] == arm)


def _fail(row: dict[str, Any], status: str, reasons: list[str], sets: list[dict[str, Any]] | None = None) -> None:
    row.update({"cell_status": status, "attribution": {"excluded": reasons, "incompatible": sets or []}})
    if status == "not_completed":
        row["execution_state"] = "failed"


def _floor_hit(cw: CohortWorld, row: dict[str, Any]) -> None:
    _fail(row, "unplanned_floor_hit", ["unplanned_floor_hit"])
    row["observed_cell"] = _floor_cell(cw, row["arm"])


def test_a_feasible_record_seals_and_reprints_its_census(cw: CohortWorld) -> None:
    def nonbaseline_miss(rows: Rows) -> None:
        row = _planned(rows, FTS)
        row["gold"] = ["not_returnable"] * len(row["gold"])

    sealed = cohort.seal(_with_record(cw, nonbaseline_miss), cw.custodian())
    cells = json.loads(sealed.custody)["cell_feasibility"]
    assert cells["census"]["nonbaseline_unreachable_gold"] >= 1 and cells["census"]["baseline_unreachable_gold"] == 0
    assert json.loads(sealed.binding)["schema"] == binding.BINDING_V3_SCHEMA


def _edits(cw: CohortWorld) -> dict[str, Callable[[Rows], None]]:
    def mismatch(rows: Rows) -> None:
        row = _planned(rows, GRAPH)
        row["observed_cell"]["query_style"] = "generated_mismatch"
        _fail(row, "pinned_mismatch", ["pinned_mismatch"])

    def floor_hit(rows: Rows) -> None:
        _floor_hit(cw, next(row for row in rows if row["arm"] == FTS and row["planned_floor"] is None))

    return {"not_completed": lambda rows: _fail(_planned(rows, GRAPH), "not_completed", ["not_completed"]),
            "pinned_mismatch": mismatch, "floor_hit": floor_hit}


@pytest.mark.parametrize("case", ["not_completed", "pinned_mismatch", "floor_hit", "census_claim", "selection",
                                  "catalog", "destinations", "exposure", "prior_exclusions", "iteration", "malformed"])
def test_step_4b_refusals_at_seal(cw: CohortWorld, case: str) -> None:
    digest = sha(f"generated other {case}".encode())
    edits = _edits(cw)
    fields: dict[str, Any] = {
        "census_claim": {"census": {**cells_fixture.census(cw.cell_rows(cohort.chain(cw.catalog_documents()))),
                                    "planned_feasible": 44}},
        "selection": {"selection_sha256": digest}, "catalog": {"catalog_sha256": digest},
        "destinations": {"destinations_sha256": digest}, "exposure": {"exposure_sha256": digest},
        "prior_exclusions": {"prior_exclusions_sha256": digest},
    }
    if case == "malformed":
        inputs = {**cw.seal_documents(), "cell_feasibility": b"{}"}
    elif case == "iteration":
        inputs = _with_record(cw, iteration=2)
    else:
        inputs = _with_record(cw, edits.get(case), **fields.get(case, {}))
    if case in edits:
        assert json.loads(inputs["cell_feasibility"])["verdict"] == "infeasible"
    refused(FEASIBILITY, lambda: cohort.seal(inputs, cw.custodian()))


def test_unreachable_baseline_gold_refuses_before_the_verdict(cw: CohortWorld) -> None:
    def baseline_miss(rows: Rows) -> None:
        row = _planned(rows, NATIVE)
        row["gold"] = ["path_absent"] * len(row["gold"])
        row["attribution"] = {"excluded": ["gold_reachability"], "incompatible": []}

    inputs = _with_record(cw, baseline_miss)
    assert json.loads(inputs["cell_feasibility"])["verdict"] == "infeasible"
    refused(GOLD, lambda: cohort.seal(inputs, cw.custodian()))


@pytest.mark.parametrize("schema", [binding.BINDING_SCHEMA, binding.LEGACY_BINDING_SCHEMA])
def test_new_seals_refuse_binding_v1_and_v2_before_any_read(cw: CohortWorld, monkeypatch: Any, schema: str) -> None:
    monkeypatch.setattr(cohort, "SEAL_BINDING_SCHEMA", schema)
    refused("w2_seal:binding_version", lambda: cohort.seal({}, cw.custodian()))


def test_outcome_parties_name_every_design_dispatch_role(cw: CohortWorld) -> None:
    inputs = cw.seal_documents()
    runs = list(cw.outcome_runs)
    precomputed = cw.files / "precomputed-run"
    precomputed.write_text(sha(b"generated run") + "\n")
    for bad in (runs[:-1], [*runs, ("design-auditor", runs[0][1])], [*runs[:-1], (runs[-1][0], str(runs[-1][1]))],
                [*runs[:-1], (runs[-1][0], precomputed)], [*runs, runs[0]]):
        refused("w2_seal:outcome_parties", lambda: cohort.seal(inputs, cw.custodian(outcome_runs=bad)))
    parties = seal_cells.outcome_parties(runs, PROMPTER)
    assert [(party["role"], party["identifier"]) for party in parties if party["kind"] == "custodian"] == [
        ("prompter", PROMPTER)]
    assert {party["role"] for party in parties} == {"prompter", *cells_fixture.DESIGN_ROLES}
    assert parties == sorted(parties, key=canon)
    outcome = json.loads(cohort.seal(inputs, cw.custodian()).custody)["outcome_exposure"]
    assert outcome == {"parties": parties, "attested_by": "custodian", "repository_public": True}
    authors = [(role, path) for role, path in cw.runs if role == "supplement-author"]
    refused("w2_seal:outcome_authors",
            lambda: cohort.seal(inputs, cw.custodian(outcome_runs=[*runs[:-1], (runs[-1][0], authors[0][1])])))


def test_prior_attempt_files_are_hashed_not_parsed(cw: CohortWorld) -> None:
    inputs = cw.seal_documents()
    refused("w2_seal:prior_attempt", lambda: cohort.seal(inputs, cw.custodian(prior_binding=None)))
    refused("w2_seal:prior_attempt", lambda: cohort.seal(inputs, cw.custodian(prior_scorecard=cw.prior_binding)))
    assert not cw.prior_binding.read_bytes().startswith(b"{")
    for name in ("attempt2_result", "attempt2_cells", "attempt2_exclusions"):
        refused("w2_seal:prior_attempt", lambda: cohort.seal(inputs, cw.custodian(**{name: None})))
        refused("w2_seal:prior_attempt", lambda: cohort.seal(inputs, cw.custodian(**{name: cw.prior_binding})))
    refused("w2_seal:prior_attempt", lambda: cohort.seal(inputs, cw.custodian(
        attempt2_cells=cw.supplement_files["attempt2-result"])))
    rows = json.loads(cohort.seal(inputs, cw.custodian()).custody)["prior_attempts"]
    files = {name: sha(path.read_bytes()) for name, path in cw.supplement_files.items()}
    assert rows == [{"attempt_id": "rc010-w2-heldout-1", "binding_sha256": sha(cw.prior_binding.read_bytes()),
                     "scorecard_sha256": sha(cw.prior_scorecard.read_bytes()),
                     "disposition": "terminal_not_accepted_superseded"},
                    {"attempt_id": "rc010-w2-heldout-2", "result_sha256": files["attempt2-result"],
                     "cells_record_sha256": files["attempt2-cells"], "exclusions_sha256": files["attempt2-exclusions"],
                     "iterations": 2, "binding_sha256": None, "scorecard_sha256": None,
                     "disposition": "terminal_stopped_pre_seal", "stop_code": "w2_selection:unfilled_slot",
                     "stop_step": "R2.3 (select, iteration 3)"}]


def test_a_first_iteration_takes_no_prior_record(cw: CohortWorld) -> None:
    path = cw.files / "prior-cells-1"
    path.write_bytes(cw.seal_documents()["cell_feasibility"])
    refused(FEASIBILITY, lambda: cohort.seal(cw.seal_documents(), cw.custodian(prior_cells=[path])))


def _iteration_two(cw: CohortWorld) -> tuple[dict[str, bytes], bytes, dict[str, str]]:
    """Iteration 1 is infeasible. One candidate's routes hit a floor on the native and FTS arms. Another task's graph
    route fails with that candidate as its single contributor, so it records the pair (prompter ruling 2). Iteration 2
    reselects without the first candidate and is feasible."""
    first_inputs = cw.seal_documents()
    first = cohort.chain(cw.catalog_documents())
    rows = cw.cell_rows(first)
    tasks = [rows[index:index + 6] for index in range(0, 72, 6)]
    hit = next(index for index, routes in enumerate(tasks)
               if routes[0]["planned_floor"] is None and routes[5]["planned_floor"] is None)
    other = next(index for index in range(12) if index != hit)
    owners = {"excluded": first.selected[hit], "pair": first.selected[other]}
    _floor_hit(cw, tasks[hit][0])
    _floor_hit(cw, tasks[hit][5])
    row = tasks[other][1]
    pair = [{"members": sorted(owners.values()), "reason": "native_surface"}]
    if row["planned_floor"] is None:
        row["observed_cell"] = _floor_cell(cw, GRAPH)
        _fail(row, "unplanned_floor_hit", [], pair)
    else:
        row["observed_cell"]["query_style"] = "generated_mismatch"
        _fail(row, "pinned_mismatch", [], pair)
    row["contributors"] = [owners["excluded"]]
    record = cells_fixture.record_bytes(rows, iteration=1, digests=cw.cell_digests(first, first_inputs["exposure"]),
                                        planned=_planned_census(cw))
    exclusions = feasibility.next_exclusions(EMPTY_EXCLUSIONS, {(owners["excluded"], "unplanned_floor_hit")},
                                             {(tuple(pair[0]["members"]), "native_surface")}, 1)
    documents = cw.documents
    chosen = select_v2(documents["inventory"], documents["overlap"], documents["allocation"],
                       expected_overlap=sha(documents["overlap"]), expected_allocation=sha(documents["allocation"]),
                       exclusions_raw=exclusions, expected_exclusions=sha(exclusions))
    documents.update(selection=chosen, cell_exclusions=exclusions, projection=selection.projection_receipt(
        documents["inventory"], chosen, expected_selection=sha(chosen)))
    return _with_record(cw, iteration=2), record, owners


def test_iteration_two_counts_excluded_by_arm_from_the_prior_record(cw: CohortWorld) -> None:
    inputs, prior, owners = _iteration_two(cw)
    path = cw.files / "prior-cells-1"
    path.write_bytes(prior)
    assert owners["excluded"] not in json.loads(inputs["selection"])["selected"]
    sealed = cohort.seal(inputs, cw.custodian(prior_cells=[path]))
    cells = json.loads(sealed.custody)["cell_feasibility"]
    assert (cells["iterations"], cells["eligible_after_exclusions"]) == (2, 22)
    assert cells["exclusions_sha256"] == sha(inputs["cell_exclusions"])
    counted = {(arm, reason): count for arm, counts in cells["excluded_by_arm"].items()
               for reason, count in counts.items() if count}
    # The exclusion was derived on two arms and counts once on each; the ruling-2 pair counts on its own arm.
    assert counted == {(NATIVE, "unplanned_floor_hit"): 1, (FTS, "unplanned_floor_hit"): 1,
                       (GRAPH, "native_surface"): 1}
    assert json.loads(sealed.binding)["documents"]["cell_exclusions"] == sha(inputs["cell_exclusions"])
    refused(FEASIBILITY, lambda: cohort.seal(inputs, cw.custodian()))


def test_the_prior_chain_refuses_misnumbered_misbound_or_unexplained_records(cw: CohortWorld) -> None:
    inputs, prior, _ = _iteration_two(cw)
    path = cw.files / "prior-cells-1"
    record = json.loads(prior)
    unexplained = [{**row, "attribution": {"excluded": [], "incompatible": []}} for row in record["routes"]]
    # The FTS floor hit's exclusion credited to the same task's clean graph route instead: the derived rows are
    # unchanged (the native route still derives it), so only the route-level check refuses the wrong arm's count.
    misattributed = [dict(row) for row in record["routes"]]
    fts = next(index for index, row in enumerate(misattributed)
               if row["arm"] == FTS and row["attribution"]["excluded"])
    misattributed[fts - 4]["attribution"] = misattributed[fts]["attribution"]
    misattributed[fts]["attribution"] = {"excluded": [], "incompatible": []}
    assert misattributed[fts - 4]["arm"] == GRAPH and misattributed[fts - 4]["cell_status"] != "unplanned_floor_hit"
    for document in ({**record, "iteration": 2}, {**record, "prior_exclusions_sha256": sha(b"generated other")},
                     {**record, "routes": unexplained}, {**record, "routes": misattributed}):
        path.write_bytes(canon(document))
        refused(FEASIBILITY, lambda: cohort.seal(inputs, cw.custodian(prior_cells=[path])))
