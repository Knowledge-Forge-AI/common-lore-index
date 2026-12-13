"""W2-BUILD-7 view witness rules without a database: canaries, denied files, graph-key coverage (prompter ruling a),
floor cells, run styles, eligible sources, the input refusals and the witness receipt.

The live probes, safety codes, graph keys and the seal over a real setup are proven by
``w2_view_witness.int.test.py``. Every input here is generated.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.w2_cohort_world import CRITERIA_PATH, CohortWorld
from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cohort as cohort
from retrieval_evaluation_w2_cohort_rows import FTS, GRAPH_ARMS, NATIVE, PROJECTION_ARMS
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_setup import SetupResult
import retrieval_evaluation_w2_view_probes as probes
import retrieval_evaluation_w2_view_witness as view_witness

ALLOCATION = json.loads(ALLOCATION_PATH.read_bytes())
GOLD = binding_id_for_alias("companion"), "fixture/c22/companion.txt"


@pytest.fixture
def world(tmp_path: Path, monkeypatch: Any) -> CohortWorld:
    built = CohortWorld(tmp_path.resolve())
    built.pin(monkeypatch)
    return built


def _backend(arm: str, generation: int) -> str:
    return "native_filesystem" if arm == NATIVE else arm.partition(":")[2]


def test_a_canary_is_the_rarest_identifier_run_with_a_lexicographic_tie_break() -> None:
    assert probes.canary(b"  -- cm10w1 cm10w0\n") == "cm10w0"
    assert probes.canary(b"<?xml version='1.0'?>") == "version"
    assert probes.canary(b"a-b-c ... !!\n") is None
    header = b"Subject: generated\nSubject: generated\nSubject: rare_body_token\n"
    assert probes.first_token(header) == "Subject" and probes.canary(header) == "rare_body_token"
    assert probes.canary(b"zeta_1 alpha_1 zeta_1 alpha_1 omega_1 mid_1") == "mid_1"
    assert probes.canary(b"From From Date Date body_word body_word") == "Date"
    assert probes.first_token(b"  -- cm10w1 cm10w0\n") == "cm10w1" and probes.first_token(b"!!") is None


def test_denied_files_join_tree_one_and_the_generation_with_the_generation_winning() -> None:
    documents = {(1, "mailbox", "m.txt"): b"one", (2, "mailbox", "m.txt"): b"two", (1, "feeds", "f.txt"): b"feed",
                 (2, "core", "c.txt"): b"body", (2, "feeds", "g.txt"): b"later"}
    assert probes.denied_files(documents, 1) == {"mailbox": {"m.txt": b"one"}, "feeds": {"f.txt": b"feed"}}
    assert probes.denied_files(documents, 2) == {"mailbox": {"m.txt": b"two"},
                                                 "feeds": {"f.txt": b"feed", "g.txt": b"later"}}
    assert probes.denied_files({(1, "core", "c.txt"): b"body"}, 1) == {"mailbox": {}, "feeds": {}}


def test_canary_aliases_keep_feeds_metadata_views_out_of_the_feed_canaries() -> None:
    assert {arm: probes.canary_aliases(arm) for arm in W3_DEFAULT_ARMS} == {
        **{arm: ("mailbox", "feeds") for arm in (*PROJECTION_ARMS, FTS)},
        **{arm: ("mailbox",) for arm in (NATIVE, *GRAPH_ARMS)}}


def _locations(*rows: dict[str, Any], status: str = "ok", has_more: bool = False) -> dict[str, Any]:
    return {"status": status, "has_more": has_more, "locations": list(rows)}


def _at(binding_id: str, path: str, start: int | None, end: int | None) -> dict[str, Any]:
    return {"source": {"binding_id": binding_id, "source_relative_path": path}, "start_line": start, "end_line": end}


def test_a_file_node_location_with_null_lines_covers_its_own_gold_span() -> None:
    assert probes.covering(_locations(_at(*GOLD, None, None)), *GOLD, 3, 4) == "null_lines"
    assert probes.covering(_locations(_at(*GOLD, 1, 9)), *GOLD, 3, 4) == "span"
    prefixed = {"path": "companion/fixture/c22/companion.txt", "start_line": None, "end_line": None}
    assert probes.location_identity(prefixed) == GOLD
    assert probes.covering(_locations(prefixed), *GOLD, 1, 1) == "null_lines"


@pytest.mark.parametrize("result", [
    _locations(_at(binding_id_for_alias("core"), GOLD[1], None, None)),
    _locations(_at(GOLD[0], "fixture/c22/other.txt", None, None)),
    _locations(_at(*GOLD, None, None), _at(GOLD[0], "fixture/importer.txt", 2, 2)),
    _locations(_at(*GOLD, 4, 9)),
    _locations(_at(*GOLD, 1, 3)),
    _locations(_at(*GOLD, None, None), has_more=True),
    _locations(_at(*GOLD, None, None), status="unavailable"),
    _locations(),
    {"status": "ok", "has_more": False, "locations": None},
])
def test_anything_else_is_refused(result: dict[str, Any]) -> None:
    refused("w2_witness:graph_key", lambda: probes.covering(result, *GOLD, 3, 4))


def test_floor_cells_follow_the_allocation_and_the_live_route(world: CohortWorld) -> None:
    tasks = cohort.chain(world.catalog_documents()).tasks
    floors = view_witness.floor_cells(tasks, ALLOCATION, _backend)
    assert len(floors) == 45
    direct = next(task for task in tasks if task.intended_match_surface == "direct_handoff")
    assert floors[direct.task_id, NATIVE]["query_style"] == "direct_handoff_recheck"
    assert view_witness.run_style(NATIVE, direct) == "direct_handoff_recheck"
    assert all(floors[key]["arm_id"] == key[1] for key in floors)


@pytest.mark.parametrize("edit", ["backend", "stratum", "mode", "style", "duplicate", "family"])
def test_a_planned_floor_mismatch_is_refused(world: CohortWorld, edit: str) -> None:
    tasks = list(cohort.chain(world.catalog_documents()).tasks)
    allocation = copy.deepcopy(ALLOCATION)
    backend = _backend
    first = allocation["planned_cases"][1]
    if edit == "backend":
        def backend(arm: str, generation: int) -> str:
            return "sqlite" if arm == "captured_projection_reference:postgresql" else _backend(arm, generation)
    elif edit == "stratum":
        tasks[1] = tasks[1].__class__.from_mapping({**tasks[1].to_dict(), "comparability_stratum": "metadata"})
    elif edit == "mode":
        tasks[1] = tasks[1].__class__.from_mapping({**tasks[1].to_dict(), "requested_mode": "ranked_discovery"})
    elif edit == "style":
        plan = {**tasks[1].permitted_query_plan, "lexical_query_style": "ranked_terms"}
        tasks[1] = tasks[1].__class__.from_mapping({**tasks[1].to_dict(), "permitted_query_plan": plan})
    elif edit == "duplicate":
        first["required_floors"].append(first["required_floors"][0])
    else:
        first["family"] = allocation["planned_cases"][0]["family"]
    refused("w2_witness:planned_floor", lambda: view_witness.floor_cells(tuple(tasks), allocation, backend))


def test_eligible_sources_are_the_sorted_distinct_digests_of_the_selected_tree(world: CohortWorld) -> None:
    task = cohort.chain(world.catalog_documents()).tasks[0]
    documents = {(task.generation, alias, f"{alias}.txt"): alias.encode() for alias in ("core", "companion", "feeds")}
    documents[task.generation, "core", "again.txt"] = b"core"
    assert view_witness.eligible_sources(documents, task) == sorted({sha(b"core"), sha(b"companion")})
    refused("w2_witness:eligible_sources", lambda: view_witness.eligible_sources({}, task))
    many = {(task.generation, "core", f"{index}.txt"): str(index).encode() for index in range(129)}
    refused("w2_witness:eligible_sources", lambda: view_witness.eligible_sources(many, task))


def _setup(destinations: dict[tuple[str, int], str], projection: str) -> SetupResult:
    measurements = {name: 1 for name in ("sqlite_projection_gen1", "sqlite_projection_gen2", "postgres_projection_gen1",
                                         "postgres_projection_gen2", "postgres_lexical_gen1", "postgres_lexical_gen2")}
    epochs = {f"{arm}/{generation}": sha(f"epoch {arm} {generation}".encode())
              for arm in W3_DEFAULT_ARMS[3:] for generation in (1, 2)}
    return SetupResult(projection, destinations, measurements, epochs, {}, {})


def test_the_inputs_are_refused_before_any_store_is_read(world: CohortWorld, tmp_path: Path) -> None:
    documents = world.documents
    chained = cohort.chain(world.catalog_documents())
    sources = tmp_path.resolve() / "sources"
    receipt = selection.project(documents["inventory"], documents["selection"],
                                expected_selection=sha(documents["selection"]), target=sources)
    destinations = {(arm, generation): sha(f"live/{arm}/{generation}".encode())
                    for arm in W3_DEFAULT_ARMS for generation in (1, 2)}
    state = _setup(destinations, sha(receipt))
    options: dict[str, Any] = {
        "setup": state, "destinations_raw": state.destinations_document(), "setup_record_raw": state.setup_record(),
        "catalog_raw": chained.catalog, "expected_catalog_sha256": sha(chained.catalog),
        "criteria_raw": CRITERIA_PATH.read_bytes(), "allocation_raw": ALLOCATION_PATH.read_bytes(),
        "source_root": sources, "projection_receipt_raw": receipt}

    def run(**overrides: Any) -> Any:
        return view_witness.witness(**(options | overrides))

    refused("w2_witness:setup", lambda: run(setup=object()))
    other = _setup(destinations | {("native_tools_baseline", 1): sha(b"other")}, sha(receipt))
    refused("w2_witness:setup", lambda: run(destinations_raw=other.destinations_document()))
    refused("w2_witness:catalog", lambda: run(expected_catalog_sha256=sha(b"another catalog")))
    forged_first = canon({"schema": "cloe-w2-matched-heldout-catalog-v1", "tasks": []})
    refused("w2_witness:catalog", lambda: run(catalog_raw=forged_first, expected_catalog_sha256=sha(forged_first),
                                              criteria_raw=b"{}"))
    refused("w2_witness:criteria", lambda: run(criteria_raw=CRITERIA_PATH.read_bytes() + b"\n"))
    refused("w2_witness:allocation", lambda: run(allocation_raw=canon(ALLOCATION)))
    forged = canon({"schema": "cloe-w2-matched-heldout-catalog-v1", "tasks": []})
    refused("w2_witness:catalog", lambda: run(catalog_raw=forged, expected_catalog_sha256=sha(forged)))
    refused("w2_setup:projection_receipt", lambda: run(projection_receipt_raw=receipt + b" "))
    reused = _setup(destinations | {("native_tools_baseline", 2): destinations["native_tools_baseline", 1]},
                    sha(receipt))
    refused("w2_witness:destination_reused", lambda: run(
        setup=reused, destinations_raw=reused.destinations_document(), setup_record_raw=reused.setup_record()))
    missing = {key: value for key, value in destinations.items() if key != ("native_tools_baseline", 2)}
    partial = _setup(missing, sha(receipt))
    refused("w2_witness:setup", lambda: run(
        setup=partial, destinations_raw=partial.destinations_document(), setup_record_raw=partial.setup_record()))


def test_the_witness_receipt_names_the_catalog_destinations_and_exposure() -> None:
    result = view_witness.WitnessResult(b"generated exposure", b"generated evidence", sha(b"catalog"),
                                        sha(b"destinations"))
    closure = seal_inputs.closure_sha256({"tools/generated.py": sha(b"generated")})
    raw = view_witness.witness_receipt(result, commit="a" * 40, tree="b" * 40, closure=closure)
    assert seal_inputs.read_step_receipt(raw, "witness", commit="a" * 40, tree="b" * 40, closure=closure) == {
        "catalog_sha256": sha(b"catalog"), "destinations_sha256": sha(b"destinations"),
        "exposure_sha256": sha(b"generated exposure")}
    not_a_result: Any = object()
    refused("w2_witness:result", lambda: view_witness.witness_receipt(
        not_a_result, commit="a" * 40, tree="b" * 40, closure=closure))


def test_refusal_codes_name_no_path_or_content() -> None:
    sources = [Path(str(module.__file__)).read_text(encoding="utf-8") for module in (probes, view_witness)]
    codes = {code for text in sources for code in re.findall(r'"(w2_witness:[^"]*)"', text)}
    assert codes and all(code.count(":") == 1 and "/" not in code for code in codes)
