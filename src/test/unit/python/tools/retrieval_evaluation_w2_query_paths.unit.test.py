"""W2-RERUN-2A query paths: ``query_path`` agrees with each arm adapter's own dispatch, from descriptors only.

Each adapter runs for real with its downstream entry points replaced by recorders that stop the call, so the test
sees which read path the adapter itself reaches: graph navigation, direct handoff or the observation reader; native
handoff or ``git grep``; the projection's file matcher behind the real ``query_captured_text``; the lexical query.
An adapter that returns before any of them is ``not_applicable``. The matrix covers every arm, every W2 requested
mode, every W2 match surface, both workflow flags and binding sets that exercise the feeds/mailbox rules and partial
exclusions. Every input here is generated.
"""

from __future__ import annotations

from dataclasses import fields
from itertools import product
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.ops.config import OpsConfig
from common_lore_index.retrieval.projection_policy import (
    ALLOWED_BINDING_PRIVACY, ALLOWED_EVIDENCE_RETENTION, ALLOWED_GRAPH_PRIVACY,
)
import common_lore_index.retrieval.projection_query as projection_query
from common_lore_index.retrieval.query_contracts import MatchSurface
from retrieval_evaluation_accounting import ExecutionState
import retrieval_evaluation_correspondence_graph_scope as graph_scope
import retrieval_evaluation_fts as fts_adapter
import retrieval_evaluation_graph as graph_adapter
from retrieval_evaluation_mixed_policy import MIXED_V1_BINDINGS, binding_id_for_alias
import retrieval_evaluation_native as native_adapter
import retrieval_evaluation_reference as reference_adapter
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS, EvaluationQueryRequest
from retrieval_evaluation_w2_cohort_rows import FTS, GRAPH_ARMS, MATCH_SURFACES, NATIVE, PROJECTION_ARMS, REQUESTED_MODES
import retrieval_evaluation_w2_query_paths as paths
from retrieval_evaluation_w2_query_paths import RouteDescriptor
from retrieval_evaluation_w2_setup import SetupResult
from retrieval_supplement_primitives import SupplementError

IDS = {alias: binding_id_for_alias(alias) for alias in MIXED_V1_BINDINGS}
FILE = "fixture/g00/a.txt"
BINDING_SETS: tuple[tuple[str, ...], ...] = (
    ("core",), ("feeds",), ("mailbox",), ("feeds", "mailbox"), ("core", "companion"), ("core", "feeds"),
    ("companion", "mailbox"),
)


class Reached(Exception):
    """A recorder stopped the adapter at a downstream read path."""


def _stop(path: str) -> Any:
    def record(*_: Any, **__: Any) -> Any:
        raise Reached(path)
    return record


def _binding(alias: str) -> SimpleNamespace:
    non_body = alias in {"feeds", "mailbox"}
    return SimpleNamespace(alias=alias, privacy=ALLOWED_BINDING_PRIVACY, evidence_retention=ALLOWED_EVIDENCE_RETENTION,
                           source_kind="feed_archive" if alias == "feeds" else "email_archive" if non_body else "git",
                           role=alias if non_body else "code")


GRAPH_CONFIG = SimpleNamespace(graphs=(SimpleNamespace(
    id="mixed-v1", explicit_source_bindings=True, privacy=ALLOWED_GRAPH_PRIVACY,
    effective_source_bindings=tuple(_binding(alias) for alias in MIXED_V1_BINDINGS)),))


def _view(*aliases: str) -> SimpleNamespace:
    paths_in_view = {f"{alias}/{FILE}": (IDS[alias], FILE) for alias in aliases if alias in {"core", "companion"}}
    paths_in_view |= {f"{alias}/.extracted-metadata/{FILE}.meta.txt": (IDS[alias], FILE)
                      for alias in aliases if alias in {"feeds", "mailbox"}}
    return SimpleNamespace(
        view_root=Path("/nonexistent/w2-generated-view"), selected_relative_paths=tuple(sorted(paths_in_view)),
        path_to_binding=paths_in_view,
        path_to_surface={path: MatchSurface.STORED_METADATA if ".extracted-metadata" in path
                         else MatchSurface.CAPTURED_TEXT for path in paths_in_view},
        excluded_bindings={IDS["feeds"]: "feed_body_forbidden", IDS["mailbox"]: "email_body_forbidden"},
        materialization_witness=None)


def _projection() -> SimpleNamespace:
    body = tuple(IDS[alias] for alias in ("core", "companion"))
    reason = SimpleNamespace(value="feed_or_email_body_forbidden")
    return SimpleNamespace(
        policy=SimpleNamespace(selected_binding_ids=body, bindings=dict.fromkeys(body)),
        accepted_reference=SimpleNamespace(graph_id="mixed-v1"), publication_bundle_id="bundle",
        snapshot_manifest_id="manifest", projection_digest="sha256:" + "0" * 64,
        excluded_bindings=tuple(SimpleNamespace(binding_id=IDS[alias], reason=reason) for alias in ("feeds", "mailbox")),
        excluded_files=(),
        projected_files=tuple(SimpleNamespace(binding_id=binding, source_relative_path=FILE, truncated=False)
                              for binding in body))


def fake_setup(view: SimpleNamespace | None = None) -> SetupResult:
    routes: dict[tuple[str, int], Any] = {
        (arm, generation): SimpleNamespace(home=Path("/nonexistent/w2-generated-home"),
                                           projection=_projection() if arm in PROJECTION_ARMS else None)
        for arm in W3_DEFAULT_ARMS if arm != NATIVE for generation in (1, 2)}
    natives: dict[int, Any] = {generation: SimpleNamespace(view=view or _view(*MIXED_V1_BINDINGS))
                               for generation in (1, 2)}
    return SetupResult(source_projection_sha256="s", destinations={}, measurements={}, role_epochs={},
                       store_routes=routes, native_stores=natives)


@pytest.fixture
def recorders(monkeypatch: Any) -> None:
    monkeypatch.setattr(paths, "load_graph_registry_config_home", lambda _home: GRAPH_CONFIG)
    monkeypatch.setattr(graph_adapter, "load_graph_registry_config_home", lambda _home: GRAPH_CONFIG)
    store = SimpleNamespace(navigation_search=_stop(paths.GRAPH_NAVIGATION), node_locations=_stop(paths.GRAPH_HANDOFF))
    monkeypatch.setattr(graph_adapter, "investigation_stores",
                        lambda _config: SimpleNamespace(investigation_store=lambda: store))
    monkeypatch.setattr(graph_scope, "query_fenced_current_observations", _stop(paths.GRAPH_OBSERVATIONS))
    monkeypatch.setattr(graph_adapter, "_traverse_graph_neighborhood", _stop("graph_traversal"))
    monkeypatch.setattr(native_adapter, "consumer_navigate", _stop(paths.NATIVE_HANDOFF))
    monkeypatch.setattr(native_adapter, "run_git_grep_process", _stop(paths.NATIVE_GREP))
    monkeypatch.setattr(projection_query, "_find_file_matches", _stop(paths.PROJECTION_LITERAL))
    monkeypatch.setattr(fts_adapter, "load_graph_registry_config_home", lambda _home: OpsConfig.__new__(OpsConfig))
    monkeypatch.setattr(fts_adapter, "query_graph_lexical_generation", _stop(paths.FTS_LEXICAL))


def _request(arm: str, mode: str, surface: str, direct: bool, bindings: tuple[str, ...]) -> SimpleNamespace:
    plan: dict[str, Any] = {"query": "generated", "binding_id": IDS[bindings[0]], "binding_alias": bindings[0],
                            "source_relative_path": FILE, "start_line": 1, "end_line": 1,
                            "expected_substring": "generated"}
    if direct:
        plan["workflow"] = "direct_handoff"
    return SimpleNamespace(task_id="generated-task", arm=arm, generation=1, graph_id="mixed-v1",
                           selected_bindings=bindings, source_path_prefix=None, requested_mode=mode,
                           intended_match_surface=surface, question="Generated?", permitted_query_plan=plan)


def _descriptor(request: SimpleNamespace) -> RouteDescriptor:
    return RouteDescriptor(request.task_id, request.arm, request.generation, request.graph_id,
                           request.selected_bindings, request.source_path_prefix, request.requested_mode,
                           request.intended_match_surface, "workflow" in request.permitted_query_plan)


def reached(setup: SetupResult, request: SimpleNamespace) -> str:
    """The read path the real adapter reaches, or ``not_applicable`` if it returns first."""
    route = setup.store_routes.get((request.arm, 1))
    unpublished: Any = None  # the reference adapter never reads it before the matcher
    try:
        if request.arm in GRAPH_ARMS:
            state = graph_adapter._execute_graph_baseline_task(request, Path("/nonexistent/w2-generated-home"))[0]
        elif request.arm == NATIVE:
            state = native_adapter.execute_native_baseline_task_with_breakdown(
                request, setup.native_stores[1].view, git_executable="git")[0]
        elif request.arm in PROJECTION_ARMS:
            assert route is not None and route.projection is not None
            state = reference_adapter.execute_projection_reference_task(request, route.projection,
                                                                        current_accepted=unpublished)[0]
        else:
            state = fts_adapter.execute_postgres_native_fts_task(request, Path("/nonexistent/w2-generated-home"))[0]
    except Reached as stop:
        return str(stop)
    assert state in {ExecutionState.REFUSED, ExecutionState.UNAVAILABLE}, (request, state)
    return paths.NOT_APPLICABLE


MATRIX = list(product(W3_DEFAULT_ARMS, REQUESTED_MODES, MATCH_SURFACES, (False, True), BINDING_SETS))


@pytest.mark.parametrize(("arm", "mode", "surface", "direct", "bindings"), MATRIX)
def test_the_query_path_is_the_path_the_adapter_itself_reaches(recorders: None, arm: str, mode: str, surface: str,
                                                               direct: bool, bindings: tuple[str, ...]) -> None:
    setup = fake_setup()
    request = _request(arm, mode, surface, direct, bindings)
    expected = paths.query_path(setup, _descriptor(request))
    assert expected in paths.PATHS_BY_ARM[arm]
    assert reached(setup, request) == expected


def test_the_matrix_reaches_every_path_of_every_arm(recorders: None) -> None:
    setup = fake_setup()
    seen: dict[str, set[str]] = {arm: set() for arm in W3_DEFAULT_ARMS}
    for arm, mode, surface, direct, bindings in MATRIX:
        seen[arm].add(paths.query_path(setup, _descriptor(_request(arm, mode, surface, direct, bindings))))
    assert seen == {arm: set(paths.PATHS_BY_ARM[arm]) for arm in W3_DEFAULT_ARMS}
    assert set(paths.QUERY_PATHS) == {path for arm_paths in paths.PATHS_BY_ARM.values() for path in arm_paths}


def test_a_native_scope_with_no_files_keeps_the_grep_path_with_nothing_to_return(recorders: None) -> None:
    # The adapter completes with no hits before ``git grep`` (it has no file to scan); the path stays
    # ``native_grep``, whose returnable set over an empty scope is empty.
    setup = fake_setup(_view("core"))
    request = _request(NATIVE, "literal_captured_text", "captured_text", False, ("companion",))
    assert paths.query_path(setup, _descriptor(request)) == paths.NATIVE_GREP
    state, envelope = native_adapter.execute_native_baseline_task_with_breakdown(
        request, setup.native_stores[1].view, git_executable="git")[:2]
    assert state == ExecutionState.COMPLETED and envelope.hits == ()


def test_the_descriptor_holds_no_text_and_names_the_request_properties(recorders: None) -> None:
    names = [field.name for field in fields(RouteDescriptor)]
    assert names == ["task_id", "arm", "generation", "graph_id", "selected_bindings", "source_path_prefix",
                     "requested_mode", "intended_match_surface", "direct_workflow"]
    assert not {"question", "query", "graph_query", "patterns", "text"} & set(names)
    protocol = {name for name in vars(EvaluationQueryRequest) if not name.startswith("_")}
    assert protocol and all(hasattr(RouteDescriptor, name) for name in protocol)
    task = EvaluationTask(
        task_id="generated-task", family="exact_identity", split="heldout", question="Generated sentinel question?",
        permitted_query_plan={"query": "generated sentinel query", "workflow": "direct_handoff",
                              "patterns": ("generated sentinel pattern",)},
        graph_id="mixed-v1", generation=2, selected_bindings=("core",), source_path_prefix="fixture/",
        requested_mode="exact_identity", intended_match_surface="direct_handoff", comparability_stratum="body",
        comparator_exposure={}, gold_targets=(), expected_capability_state="available", expected_refusal_code=None,
        grading_rule="ranked_relevance")
    built = paths.route_descriptor(task, GRAPH_ARMS[0])
    assert built.direct_workflow is True and built.permitted_query_plan == {"workflow": "direct_handoff"}
    assert "sentinel" not in repr(built) and "sentinel" not in repr(built.permitted_query_plan)
    assert paths.query_path(fake_setup(), built) == paths.GRAPH_HANDOFF
    plain = paths.route_descriptor(EvaluationTask(**{**vars(task), "permitted_query_plan": {"query": "x"}}), FTS)
    assert plain.direct_workflow is False and plain.permitted_query_plan == {}


def test_inputs_outside_the_w2_descriptors_are_refused() -> None:
    good: dict[str, Any] = {"task_id": "generated-task", "arm": FTS, "generation": 1, "graph_id": "mixed-v1",
                            "selected_bindings": ("core",), "source_path_prefix": None,
                            "requested_mode": "ranked_discovery", "intended_match_surface": "captured_text",
                            "direct_workflow": False}
    RouteDescriptor(**good)
    for broken in ({"requested_mode": "graph_investigation"}, {"requested_mode": "semantic_discovery"},
                   {"intended_match_surface": "extracted_metadata"}, {"arm": "native"}, {"generation": 3},
                   {"graph_id": "other"}, {"selected_bindings": ()}, {"selected_bindings": ["core"]},
                   {"selected_bindings": ("other",)}, {"source_path_prefix": "../x"}, {"direct_workflow": 1},
                   {"task_id": " "}):
        with pytest.raises(SupplementError, match=re.escape(paths.INPUT)):
            RouteDescriptor(**(good | broken))
    wrong: Any = SimpleNamespace(**good)
    with pytest.raises(SupplementError, match=re.escape(paths.INPUT)):
        paths.query_path(fake_setup(), wrong)
    with pytest.raises(SupplementError, match=re.escape(paths.INPUT)):
        paths.route_descriptor(wrong, FTS)
