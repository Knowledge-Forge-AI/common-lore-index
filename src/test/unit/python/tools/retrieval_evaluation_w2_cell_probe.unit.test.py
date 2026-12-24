"""W2-RERUN-1 cell probe without a database: the nonce, request substitution, the probe guard, cell statuses and
the native surface mechanism over a generated on-disk view with real ``git grep``.

The live adapters, the native mechanism on generated destinations and the nonce-versus-real-query equivalence gate
are proven by ``w2_cell_probe.int.test.py``. Every input here is generated.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.retrieval.query_contracts import (
    DEFAULT_ORDERING_POLICY_VERSION, QUERY_CONTRACT_VERSION, CapabilityState, EvaluationLocator, FallbackDisclosure,
    MatchSurface, QueryEnvelope, QueryHit, QueryMode, QueryScope,
)
from common_lore_index_test_support.retrieval_matched_fixture import generated_exposure
from common_lore_index_test_support.w2_cohort_world import CRITERIA_PATH, CohortWorld
from common_lore_index_test_support.w2_council_intake_world import refused, sha
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, SECRET_MARKERS
from retrieval_evaluation_accounting import ExecutionState
import retrieval_evaluation_matched_binding as binding
import retrieval_evaluation_matched_grade as matched_grade
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_mixed_request_projection import project_mixed_tasks
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_views import MaterializedNativeView
import retrieval_evaluation_w2_cell_probe as cell_probe
from retrieval_evaluation_w2_closure import W2_ENTRIES
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_setup import read_projected_sources
import retrieval_evaluation_w2_view_probes as probes

ALLOCATION_RAW = ALLOCATION_PATH.read_bytes()
CRITERIA_RAW = CRITERIA_PATH.read_bytes()
CELLS = {item["id"]: item["cell"] for item in json.loads(ALLOCATION_RAW)["targets"]}
NATIVE = "native_tools_baseline"
PROJECTION_SQLITE = "captured_projection_reference:sqlite"
META = "fixture/meta/"
# Slot 10 (generation 2) is the metadata_substring slot with graph-04 x2 and NATIVE-05 planned under both allocations;
# under allocation v2 slot 1 is a body_literal slot (ADR 0243).
METADATA_INDEX = 9
METADATA_TASK = "w2-matched-10"


@pytest.fixture
def world(tmp_path: Path, monkeypatch: Any) -> SimpleNamespace:
    (tmp_path / "world").mkdir()
    built = CohortWorld(tmp_path.resolve() / "world")
    built.pin(monkeypatch)
    chained = cohort.chain(built.catalog_documents())
    documents = built.documents
    sources = tmp_path.resolve() / "sources"
    receipt = selection.project(documents["inventory"], documents["selection"],
                                expected_selection=sha(documents["selection"]), target=sources)
    projected = read_projected_sources(sources, receipt, expected_projection_sha256=sha(receipt))
    return SimpleNamespace(catalog=chained.catalog, tasks=chained.tasks, destinations=dict(built.destinations),
                           documents=projected, setup=SimpleNamespace(destinations=dict(built.destinations)))


def _probe(world: SimpleNamespace, **overrides: Any) -> cell_probe.CellProbe:
    catalog = overrides.pop("catalog", world.catalog)
    tasks = binding._tasks(catalog)
    options = {"setup": world.setup, "catalog_raw": catalog, "allocation_raw": ALLOCATION_RAW,
               "criteria_raw": CRITERIA_RAW, "documents": world.documents,
               "exposure_raw": generated_exposure(tasks, catalog, world.destinations, json.loads(ALLOCATION_RAW))}
    return cell_probe.probe_routes(**(options | overrides))


def _planned(world: SimpleNamespace) -> dict[tuple[str, str], dict[str, Any]]:
    plan = json.loads(ALLOCATION_RAW)["planned_cases"]
    return {(task.task_id, CELLS[floor]["arm_id"]): CELLS[floor]
            for task, case in zip(world.tasks, plan, strict=True) for floor in case["required_floors"]}


def _envelope(request: Any, cell: dict[str, Any] | None, *, kind: type[QueryEnvelope] = QueryEnvelope,
              hits: tuple[QueryHit, ...] = ()) -> QueryEnvelope:
    """An available envelope reproducing ``cell``; without a cell, one whose style lands in no floor."""
    scope = QueryScope(graph_id=request.graph_id, backend=cell_probe.matched_backend(request.arm),
                       selected_binding_ids=tuple(sorted(binding_id_for_alias(alias)
                                                         for alias in request.selected_bindings)),
                       source_path_prefix=request.source_path_prefix)
    if cell is None:
        mode = QueryMode(request.requested_mode)
        metadata = mode in (QueryMode.CURRENT_LITERAL_ENUMERATION, QueryMode.EXACT_IDENTITY)
        cell = {"requested_mode": mode.value, "effective_mode": mode.value, "fallback": None,
                "match_surface": "stored_metadata" if metadata else "captured_text", "query_style": "generated_none"}
    fallback = cell["fallback"]
    return kind(QUERY_CONTRACT_VERSION, QueryMode(cell["requested_mode"]), QueryMode(cell["effective_mode"]),
                MatchSurface(cell["match_surface"]), scope, DEFAULT_ORDERING_POLICY_VERSION, CapabilityState.AVAILABLE,
                hits=hits, scope_complete=True, provenance={"query_style": cell["query_style"]},
                fallback=None if fallback is None else FallbackDisclosure(
                    True, QueryMode(fallback["from_mode"]), QueryMode(fallback["to_mode"]), fallback["reason_code"]))


class _Unreadable(QueryEnvelope):
    """A direct route's envelope whose hits raise on access."""

    def __getattribute__(self, name: str) -> Any:
        if name == "hits":
            raise AssertionError("a direct route's hits were read")
        return super().__getattribute__(name)


def _hit(surface: MatchSurface) -> QueryHit:
    return QueryHit(EvaluationLocator(binding_id_for_alias("companion"), "fixture/c00/companion.txt", 1, 1), surface, 1)


def _stub(world: SimpleNamespace, monkeypatch: Any, **special: Any) -> None:
    """Every planned route reproduces its pinned cell, unplanned routes land in no floor, direct routes return a hit
    that raises when read; ``special`` maps ``task_id/arm`` to a replacement result or exception."""
    planned = _planned(world)
    direct = {task.task_id for task in world.tasks if task.intended_match_surface == "direct_handoff"}

    def execute(state: Any, request: Any) -> Any:
        result = special.get(f"{request.task_id}/{request.arm}")
        if isinstance(result, Exception):
            raise result
        if callable(result):
            return result(request)
        cell = planned.get((request.task_id, request.arm))
        if request.task_id in direct:
            envelope = _envelope(request, cell, kind=_Unreadable,
                                 hits=(_hit(MatchSurface(cell["match_surface"])),) if cell else ())
            return ExecutionState.COMPLETED, envelope
        return ExecutionState.COMPLETED, _envelope(request, cell)

    monkeypatch.setattr(probes, "_execute", execute)


def _statuses(result: cell_probe.CellProbe) -> dict[str, str]:
    return {f"{row['task_id']}/{row['arm']}": row["cell_status"] for row in result.routes}


def test_the_nonce_is_the_prefixed_digest_of_the_catalog_and_destinations() -> None:
    catalog, destinations = sha(b"generated catalog"), sha(b"generated destinations")
    nonce = cell_probe.cell_nonce(catalog, destinations)
    expected = hashlib.sha256(f"{catalog}\n{destinations}".encode("ascii")).hexdigest()[:24]
    assert nonce == "w2cell" + expected and re.fullmatch(r"w2cell[0-9a-f]{24}", nonce)
    assert cell_probe.nonce_sha256(nonce) == sha(nonce.encode("ascii"))
    assert cell_probe.cell_nonce(catalog, sha(b"other")) != nonce


def test_a_nonce_in_a_projected_source_or_the_catalog_is_refused(world: SimpleNamespace, monkeypatch: Any) -> None:
    nonce = cell_probe.cell_nonce(sha(world.catalog), seal_inputs.destinations_sha256(world.destinations))
    cell_probe.require_nonce_absent(nonce, world.documents, world.catalog)
    refused("w2_cell_feasibility:nonce",
            lambda: cell_probe.require_nonce_absent(nonce, world.documents, world.catalog + nonce.encode()))
    planted = dict(world.documents)
    key = next(iter(sorted(planted)))
    planted[key] = planted[key] + f"generated {nonce} planted\n".encode()
    refused("w2_cell_feasibility:nonce", lambda: _probe(world, documents=planted))
    named = dict(world.documents)
    generation, alias, relative = key
    named[generation, alias, f"{nonce}/{relative}"] = named.pop(key)
    refused("w2_cell_feasibility:nonce", lambda: cell_probe.require_nonce_absent(nonce, named, world.catalog))
    _stub(world, monkeypatch)
    assert len(_probe(world).routes) == 72


def test_the_nonce_replaces_only_the_query_texts_of_the_rank_request(world: SimpleNamespace) -> None:
    nonce = "w2cell" + "0" * 24
    swapped = tuple(cell_probe.nonce_task(task, nonce) for task in world.tasks)
    real = cell_probe.route_requests(world.tasks, world.destinations)
    probed = cell_probe.route_requests(swapped, world.destinations)
    assert len(real) == len(probed) == 72
    for key, request in probed.items():
        original = real[key]
        plan, before = dict(request.permitted_query_plan), dict(original.permitted_query_plan)
        if next(task for task in world.tasks if task.task_id == key[0]).intended_match_surface == "direct_handoff":
            assert plan == before
        else:
            assert plan["query"] == nonce and plan.get("graph_query", nonce) == nonce
            patterns, kept = plan.get("patterns", ()), before.get("patterns", ())
            assert isinstance(patterns, tuple) and isinstance(kept, tuple) and len(patterns) == len(kept)
            assert all(pattern == nonce for pattern in patterns)
            assert {name: value for name, value in plan.items() if name not in {"query", "graph_query", "patterns"}} \
                == {name: value for name, value in before.items() if name not in {"query", "graph_query", "patterns"}}
        assert (request.task_id, request.arm, request.generation, request.selected_bindings,
                request.source_path_prefix, request.requested_mode, request.intended_match_surface, request.question,
                request.destination_sha256, request.repetition) == (
            original.task_id, original.arm, original.generation, original.selected_bindings,
            original.source_path_prefix, original.requested_mode, original.intended_match_surface, original.question,
            original.destination_sha256, 1)
    cases = tuple((task.task_id, task.generation) for task in world.tasks)
    members = {name: raw for name, raw in project_mixed_tasks(
        world.tasks, expected_cases=cases, attempt_id="generated-real", destination_digests=world.destinations).members}
    nonce_members = dict(project_mixed_tasks(swapped, expected_cases=cases, attempt_id="generated-nonce",
                                             destination_digests=world.destinations).members)
    direct = [name for name, raw in members.items() if json.loads(raw)["intended_match_surface"] == "direct_handoff"]
    assert len(direct) == 18 and all(nonce_members[name] == members[name] for name in direct)


def test_pinned_cells_match_and_unplanned_routes_are_clear(world: SimpleNamespace, monkeypatch: Any) -> None:
    _stub(world, monkeypatch)
    result = _probe(world)
    rows = result.routes
    assert [(row["task_id"], row["arm"]) for row in rows] == [(task.task_id, arm) for task in world.tasks
                                                              for arm in W3_DEFAULT_ARMS]
    assert all(tuple(row) == cell_probe.ROUTE_FIELDS and tuple(row["observed_cell"]) == binding.CELL_FIELDS
               for row in rows)
    planned = [row for row in rows if row["planned_floor"] is not None]
    assert len(planned) == 46 and all(row["cell_status"] == "pinned_match" for row in planned)
    assert all(row["cell_status"] == "unplanned_clear" for row in rows if row["planned_floor"] is None)
    assert {row["probe"] for row in rows if row["task_id"] == "w2-matched-12"} == {"direct_locator"}
    assert {row["probe"] for row in rows if row["task_id"] != "w2-matched-12"} == {"nonce"}
    assert result.nonce_sha256 == cell_probe.nonce_sha256(
        cell_probe.cell_nonce(sha(world.catalog), seal_inputs.destinations_sha256(world.destinations)))
    raw = json.dumps(rows, sort_keys=True).encode()
    assert b"fixture/" not in raw and b"Generated" not in raw and b"w2cell" not in raw
    assert not any(marker.encode() in raw for marker in SECRET_MARKERS)


def test_a_floor_hit_a_mismatch_and_an_uncompleted_route_are_classified(world: SimpleNamespace,
                                                                        monkeypatch: Any) -> None:
    metadata = CELLS["QUAL-V2-CAPTURED_PROJECTION_REFERENCE-SQLITE-07"]
    scanned = {**CELLS["QUAL-V2-NATIVE_TOOLS_BASELINE-07"], "requested_mode": "current_literal_enumeration",
               "fallback": {"from_mode": "current_literal_enumeration", "to_mode": "literal_captured_text",
                            "reason_code": "native_git_grep_fixed_string_scan"}}

    def failed(request: Any) -> Any:
        envelope = QueryEnvelope(QUERY_CONTRACT_VERSION, QueryMode(request.requested_mode),
                                 QueryMode(request.requested_mode), MatchSurface.NONE,
                                 _envelope(request, None).scope, DEFAULT_ORDERING_POLICY_VERSION,
                                 CapabilityState.FAILED, provenance={"failure_reason": "failed_timeout"})
        return ExecutionState.FAILED, envelope

    _stub(world, monkeypatch, **{
        f"{METADATA_TASK}/{PROJECTION_SQLITE}": lambda request: (ExecutionState.COMPLETED, _envelope(request, metadata)),
        f"{METADATA_TASK}/{NATIVE}": lambda request: (ExecutionState.COMPLETED, _envelope(request, scanned)),
        f"w2-matched-02/{NATIVE}": failed})
    statuses = _statuses(_probe(world))
    assert statuses[f"{METADATA_TASK}/{PROJECTION_SQLITE}"] == "unplanned_floor_hit"
    assert statuses[f"{METADATA_TASK}/{NATIVE}"] == "pinned_mismatch"
    assert statuses[f"w2-matched-02/{NATIVE}"] == "not_completed"
    assert sum(status == "pinned_match" for status in statuses.values()) == 44
    assert sum(status == "unplanned_floor_hit" for status in statuses.values()) == 1


@pytest.mark.parametrize("special", [
    RuntimeError("generated adapter failure"),
    lambda request: (ExecutionState.COMPLETED, _envelope(request, None, hits=(_hit(MatchSurface.CAPTURED_TEXT),))),
    lambda request: (ExecutionState.COMPLETED, {"hits": []}),
    lambda request: ("completed", _envelope(request, None)),
])
def test_a_raising_adapter_a_hit_or_a_malformed_result_refuses_the_probe(world: SimpleNamespace, monkeypatch: Any,
                                                                         special: Any) -> None:
    _stub(world, monkeypatch, **{f"w2-matched-02/{PROJECTION_SQLITE}": special})
    refused("w2_cell_feasibility:probe", lambda: _probe(world))


def test_a_direct_route_is_classified_without_reading_its_hits(world: SimpleNamespace, monkeypatch: Any) -> None:
    _stub(world, monkeypatch)
    request = cell_probe.route_requests(world.tasks, world.destinations)["w2-matched-12", NATIVE]
    unreadable = _envelope(request, CELLS["QUAL-V2-NATIVE_TOOLS_BASELINE-03"], kind=_Unreadable,
                           hits=(_hit(MatchSurface.DIRECT_HANDOFF),))
    with pytest.raises(AssertionError):
        _ = unreadable.hits
    unused: Any = SimpleNamespace()
    state, envelope = cell_probe.observe(unused, request, direct=True)
    assert state == ExecutionState.COMPLETED and envelope["hits"] == [] and envelope["match_surface"] == "direct_handoff"


def _rescoped(world: SimpleNamespace) -> tuple[Any, ...]:
    tasks = list(world.tasks)
    task = tasks[METADATA_INDEX]
    tasks[METADATA_INDEX] = task.__class__.from_mapping({**task.to_dict(), "selected_bindings": ["companion", "feeds"],
                                                         "source_path_prefix": META})
    return tuple(tasks)


def _view(root: Path, files: dict[tuple[str, str], tuple[bytes, MatchSurface]]) -> MaterializedNativeView:
    paths, bindings, surfaces = [], {}, {}
    for (alias, relative), (raw, surface) in files.items():
        view_path = (f"{alias}/.extracted-metadata/{relative}.meta.txt" if surface == MatchSurface.STORED_METADATA
                     else f"{alias}/{relative}")
        target = root / view_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        paths.append(view_path)
        bindings[view_path] = (binding_id_for_alias(alias), relative)
        surfaces[view_path] = surface
    return MaterializedNativeView(root, tuple(paths), bindings, surfaces, {})


def test_a_co_selected_captured_text_file_moves_the_native_metadata_cell(world: SimpleNamespace,
                                                                         tmp_path: Path) -> None:
    tasks = _rescoped(world)
    task = tasks[METADATA_INDEX]
    assert (task.task_id, task.generation) == (METADATA_TASK, 2)
    assert (task.comparability_stratum, task.requested_mode) == ("metadata", "current_literal_enumeration")
    keys, _, members = binding._allocation(ALLOCATION_RAW, json.loads(CRITERIA_RAW), sha(CRITERIA_RAW), tasks)
    floor = members[task.task_id, NATIVE]
    assert floor == "QUAL-V2-NATIVE_TOOLS_BASELINE-05"
    planned = {identifier: key for key, identifier in keys.items()}[floor]
    nonce = "w2cell" + "1" * 24
    request = cell_probe.route_requests(tuple(cell_probe.nonce_task(item, nonce) for item in tasks),
                                        world.destinations)[task.task_id, NATIVE]
    own = {("feeds", f"{META}c00-feeds.txt"): (b'file generated {"source_relative_path":"c00-feeds.txt"}\n',
                                              MatchSurface.STORED_METADATA)}
    shared = {**own, ("companion", f"{META}c01-extra.txt"): (b"cc1w0 cc1w1 cc1w2\n", MatchSurface.CAPTURED_TEXT)}
    rows = {}
    for name, files in (("own", own), ("shared", shared)):
        setup: Any = SimpleNamespace(native_stores={2: SimpleNamespace(view=_view(tmp_path / name, files))})
        rows[name] = cell_probe.probe_route(setup, task, NATIVE, request, label=binding._EXPOSURES[NATIVE],
                                            planned_floor=floor, planned_key=planned, floor_keys=keys)
    assert rows["own"]["cell_status"] == "pinned_match" and rows["own"]["execution_state"] == "completed"
    assert rows["own"]["observed_cell"] == CELLS[floor]
    assert rows["shared"]["cell_status"] == "pinned_mismatch"
    assert rows["shared"]["observed_cell"]["match_surface"] == "captured_text"
    assert rows["shared"]["observed_cell"]["effective_mode"] == "literal_captured_text"


def test_the_backend_is_derived_as_matched_quality_derives_it() -> None:
    source = Path(str(matched_grade.__file__)).read_text(encoding="utf-8")
    assert 'backend = "native_filesystem" if arm == "native_tools_baseline" else arm.split(":")[-1]' in source
    assert {arm: cell_probe.matched_backend(arm) for arm in W3_DEFAULT_ARMS} == {
        arm: "native_filesystem" if arm == NATIVE else arm.split(":")[-1] for arm in W3_DEFAULT_ARMS}
    assert {CELLS[floor]["backend"] for floor in CELLS} <= {cell_probe.matched_backend(arm) for arm in W3_DEFAULT_ARMS}
    assert all(CELLS[floor]["backend"] == cell_probe.matched_backend(CELLS[floor]["arm_id"]) for floor in CELLS)


def test_the_cell_probe_is_a_registered_w2_entry_with_bounded_refusal_codes() -> None:
    assert "retrieval_evaluation_w2_cell_probe" in W2_ENTRIES
    text = Path(str(cell_probe.__file__)).read_text(encoding="utf-8")
    assert set(re.findall(r'"(w2_[a-z_]+:[^"]*)"', text)) == {"w2_cell_feasibility:nonce",
                                                               "w2_cell_feasibility:probe"}
