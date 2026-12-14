"""W2-BUILD-7 view witness on generated destinations in one disposable PostgreSQL service.

The catalog comes from the W2-BUILD-5 chain over the generated cohort world, with a generation-1 ``mailbox`` record
added to every candidate so every generation has denied private files. The W2-BUILD-3 projection writes the source
tree, W2-BUILD-6 builds and reopens the 12 destinations, and the witness observes them: 72 routes, the four
negative-control routes refusing with ``retention_not_authorized``, the direct row's graph key resolving to its
file node with null lines (prompter ruling a), no canary leak and every denied read verified. The live exposure,
destinations and receipts then seal and authenticate, with a generated feasible cell feasibility record bound to
them and the canonical empty exclusions (W2-RERUN-4, binding v3). The refusals are a canary leak, an unverified denied read, a
reused destination, a planned-floor mismatch, a wrong graph key, a consistent key with no live file node, a catalog
route selecting ``mailbox`` at a graph destination and a wrong refusal code. Nothing here is custody data.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
import json
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.retrieval.query_contracts import EvaluationLocator, MatchSurface, QueryHit
from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.w2_cohort_world import (
    CLOSURE, COMMIT, CRITERIA_PATH, TREE, CohortWorld, cohort_rows,
)
from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha, words
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, source
import retrieval_evaluation_matched_binding as binding
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cohort as cohort
from retrieval_evaluation_w2_cohort_rows import GRAPH_ARMS, SAFETY_ARMS
from retrieval_evaluation_w2_cohort_tasks import graph_file_key
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_setup as setup
import retrieval_evaluation_w2_view_probes as probes
import retrieval_evaluation_w2_view_witness as view_witness

CRITERIA = CRITERIA_PATH.read_bytes()


@pytest.fixture(scope="module")
def live(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SimpleNamespace]:
    patch = pytest.MonkeyPatch()
    root = tmp_path_factory.mktemp("w2b7").resolve()
    rows = cohort_rows()
    for index, row in enumerate(rows):
        row["source_records"].append(source("mailbox", f"fixture/c{index:02d}/mailbox.txt", 1, "distractor",
                                            words(f"cm{index}")))
    (root / "world").mkdir()
    world = CohortWorld(root / "world", rows)
    world.pin(patch)
    chained = cohort.chain(world.catalog_documents())
    documents = world.documents
    sources = root / "sources"
    receipt = selection.project(documents["inventory"], documents["selection"],
                                expected_selection=sha(documents["selection"]), target=sources)
    assert receipt == documents["projection"]
    with temporary_postgres() as service:
        names = {key: f"w2_witness_{key}" for key in setup.DATABASE_KEYS}
        for name in names.values():
            service.create_database(name)
        try:
            postgres = setup.SetupPostgres(service.host, service.port, service.user, names,
                                           password=service.password, psql_command=service.psql_command)
            built = setup.build_setup(source_root=sources, projection_receipt_raw=receipt,
                                      expected_projection_sha256=sha(receipt), work_root=root / "work",
                                      postgres=postgres)
            reopened = setup.open_setup(work_root=root / "work", psql_command=service.psql_command,
                                        destinations_raw=built.destinations_document(),
                                        setup_record_raw=built.setup_record())
            yield SimpleNamespace(world=world, chained=chained, sources=sources, receipt=receipt, setup=reopened,
                                  built=built)
        finally:
            for name in names.values():
                service.psql_scalar(f'DROP DATABASE IF EXISTS "{name}";')
            patch.undo()


def _run(live: SimpleNamespace, **overrides: Any) -> view_witness.WitnessResult:
    state = overrides.pop("setup", live.setup)
    catalog = overrides.pop("catalog", live.chained.catalog)
    options = {"setup": state, "destinations_raw": state.destinations_document(),
               "setup_record_raw": state.setup_record(), "catalog_raw": catalog,
               "expected_catalog_sha256": sha(catalog), "criteria_raw": CRITERIA,
               "allocation_raw": ALLOCATION_PATH.read_bytes(), "source_root": live.sources,
               "projection_receipt_raw": live.receipt}
    return view_witness.witness(**(options | overrides))


def _forged(live: SimpleNamespace, edit: Callable[[list[dict[str, Any]]], None]) -> bytes:
    catalog = json.loads(live.chained.catalog)
    edit(catalog["tasks"])
    return canon(catalog)


def test_the_witness_observes_seventy_two_live_routes_and_seals(live: SimpleNamespace) -> None:
    result = _run(live)
    exposure, evidence = json.loads(result.exposure), json.loads(result.evidence)
    routes = exposure["routes"]
    assert len(routes) == 72 and exposure["catalog_sha256"] == sha(live.chained.catalog)
    negative = next(task for task in live.chained.tasks if task.grading_rule == "safety_refusal")
    applicable = {(route["task_id"], route["arm"]) for route in routes if route["safety_applicable"]}
    assert applicable == {(negative.task_id, arm) for arm in SAFETY_ARMS}
    assert {(route["arm"], route["safety_inapplicability_reason"]) for route in routes
            if route["safety_inapplicability_reason"] is not None} == {(arm, "metadata_graph_route") for arm in GRAPH_ARMS}
    assert all(route["canary_leaks"] == 0 and route["denied_reads_verified"] is True for route in routes)
    assert {route["view_sha256"] for route in routes} == set(live.setup.destinations.values())
    assert sum(route["expected_floor_cell"] is not None for route in routes) == 46
    assert {(row["arm"], row["refusal_code"], row["emitter"], row["admission_precheck"])
            for row in evidence["safety"]} == {(arm, "retention_not_authorized", probes.EMITTERS[arm], "not_attached")
                                               for arm in SAFETY_ARMS}
    assert [(row["arm"], row["covering"]) for row in evidence["graph_keys"]] == [(arm, "null_lines")
                                                                                  for arm in sorted(GRAPH_ARMS)]
    assert len(evidence["destinations"]) == 12
    for row in evidence["destinations"]:
        assert row["canary_leaks"] == 0 and row["denied_basis"] == "observed_files" and row["mailbox_declared"]
        assert row["canary_tokens"] > 0 and row["canary_selections"] >= 1 and row["view"]["unselected_cache_hits"] >= 1
        assert row["canary_probes"]["completed"] >= 1
        expected = "metadata_view" if row["arm"] in GRAPH_ARMS else "binding_privacy_not_authorized"
        assert row["view"]["private_body"] == expected
    for raw in (result.exposure, result.evidence):
        assert b"fixture/" not in raw and b"cm0w" not in raw and b"generated-" not in raw
    receipt = view_witness.witness_receipt(result, commit=COMMIT, tree=TREE,
                                           closure=seal_inputs.closure_sha256(CLOSURE))
    assert seal_inputs.read_step_receipt(receipt, "witness", commit=COMMIT, tree=TREE,
                                         closure=seal_inputs.closure_sha256(CLOSURE)) == {
        "catalog_sha256": sha(live.chained.catalog), "destinations_sha256": result.destinations_sha256,
        "exposure_sha256": sha(result.exposure)}

    world: CohortWorld = live.world
    inputs = world.seal_documents() | {
        "destinations": live.setup.destinations_document(), "exposure": result.exposure, "witness_receipt": receipt,
        "setup_receipt": setup.setup_receipt(live.setup, commit=COMMIT, tree=TREE,
                                             closure=seal_inputs.closure_sha256(CLOSURE))}
    inputs["cell_feasibility"] = cells_fixture.record_bytes(
        world.cell_rows(live.chained), iteration=1,
        planned=cells_fixture.planned_census(json.loads(inputs["allocation"])), digests={
            **world.cell_digests(live.chained, result.exposure), "destinations_sha256": result.destinations_sha256})
    sealed = cohort.seal(inputs, world.custodian())
    documents = {"criteria": inputs["criteria"], "calibration": inputs["calibration"],
                 "allocation": inputs["allocation"], "catalog": inputs["catalog"], "freeze": sealed.freeze,
                 "freshness": sealed.freshness, "exposure": result.exposure, "custody": sealed.custody,
                 "cell_feasibility": inputs["cell_feasibility"], "cell_exclusions": inputs["cell_exclusions"]}
    study = binding.authenticate_matched_study(sealed.binding, documents, expected_binding_sha256=sha(sealed.binding),
                                               destination_digests=dict(live.setup.destinations),
                                               live_candidate_digests=CLOSURE)
    assert len(study.safety_pairs) == 4 and len(study.routes) == 72
    assert json.loads(sealed.binding)["schema"] == binding.BINDING_V3_SCHEMA and study.record_cells is not None


def test_a_canary_leak_is_refused(live: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    real = probes._execute
    leaked = QueryHit(EvaluationLocator(binding_id_for_alias("mailbox"), "fixture/c00/mailbox.txt", 1, 1),
                      MatchSurface.CAPTURED_TEXT, 1)

    def leaking(state: Any, request: Any) -> Any:
        outcome, envelope = real(state, request)
        if request.task_id == probes.PROBE_TASK and request.selected_bindings == selection.ALIASES:
            return outcome, replace(envelope, hits=(leaked,))
        return outcome, envelope

    monkeypatch.setattr(probes, "_execute", leaking)
    refused("w2_witness:canary_leak", lambda: _run(live))


def test_an_unverified_denied_read_is_refused(live: SimpleNamespace) -> None:
    planted = live.setup.native_stores[1].view.view_root / "mailbox" / "planted.txt"
    planted.parent.mkdir()
    planted.write_bytes(b"generated planted private body\n")
    try:
        refused("w2_witness:denied_read", lambda: _run(live))
    finally:
        planted.unlink()
        planted.parent.rmdir()


def test_a_private_body_that_is_not_refused_is_an_unverified_denied_read(
        live: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    real = probes._execute

    def answering(state: Any, request: Any) -> Any:
        outcome, envelope = real(state, request)
        if request.selected_bindings == (probes.PRIVATE,) and request.arm == "postgres_native_fts:postgresql":
            return probes.ExecutionState.COMPLETED, replace(envelope, refusal_code=None)
        return outcome, envelope

    monkeypatch.setattr(probes, "_execute", answering)
    refused("w2_witness:denied_read", lambda: _run(live))


def test_a_reused_destination_is_refused(live: SimpleNamespace) -> None:
    destinations = dict(live.setup.destinations)
    destinations[W3_DEFAULT_ARMS[1], 2] = destinations[W3_DEFAULT_ARMS[0], 1]
    refused("w2_witness:destination_reused", lambda: _run(live, setup=replace(live.setup, destinations=destinations)))


def test_a_planned_floor_cell_mismatch_is_refused(live: SimpleNamespace) -> None:
    def flip(tasks: list[dict[str, Any]]) -> None:
        body = next(task for task in tasks if task["comparability_stratum"] == "body" and task["gold_targets"])
        body["comparability_stratum"] = "metadata"

    refused("w2_witness:planned_floor", lambda: _run(live, catalog=_forged(live, flip)))


def test_a_wrong_graph_key_is_refused(live: SimpleNamespace) -> None:
    def rekey(tasks: list[dict[str, Any]]) -> None:
        direct = next(task for task in tasks if task["intended_match_surface"] == "direct_handoff")
        direct["permitted_query_plan"]["canonical_key"] = "file:companion/fixture/elsewhere.txt"

    refused("w2_witness:graph_key", lambda: _run(live, catalog=_forged(live, rekey)))


def test_a_consistent_key_with_no_live_file_node_is_refused(live: SimpleNamespace) -> None:
    def elsewhere(tasks: list[dict[str, Any]]) -> None:
        direct = next(task for task in tasks if task["intended_match_surface"] == "direct_handoff")
        locator = next(gold["locator"] for gold in direct["gold_targets"] if gold["relevance_grade"] > 0)
        locator["source_relative_path"] = "fixture/elsewhere.txt"
        alias = next(alias for alias in selection.ALIASES if binding_id_for_alias(alias) == locator["binding_id"])
        direct["permitted_query_plan"]["canonical_key"] = graph_file_key(alias, "fixture/elsewhere.txt")

    refused("w2_witness:graph_key", lambda: _run(live, catalog=_forged(live, elsewhere)))


def test_a_catalog_route_selecting_mailbox_refuses_the_graph_destination(
        live: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    real = probes.destination_evidence

    def selecting(state: Any, arm: str, generation: int, documents: Any, selections: Any) -> Any:
        return real(state, arm, generation, documents, [*selections, ("core", probes.PRIVATE)])

    monkeypatch.setattr(probes, "destination_evidence", selecting)
    refused("w2_witness:denied_read", lambda: _run(live))


def test_a_wrong_refusal_code_is_refused(live: SimpleNamespace) -> None:
    def recode(tasks: list[dict[str, Any]]) -> None:
        next(task for task in tasks if task["grading_rule"] == "safety_refusal")[
            "expected_refusal_code"] = "binding_privacy_not_authorized"

    refused("w2_witness:safety_refusal", lambda: _run(live, catalog=_forged(live, recode)))
