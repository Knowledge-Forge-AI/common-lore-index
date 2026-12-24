"""W2 query paths: which read path each arm's adapter takes for a route (W2-RERUN-2A; ADR 0241 decision 3).

**Input.** ``RouteDescriptor`` holds a route's identity and scope and the four catalog descriptors the adapters
dispatch on: ``requested_mode``, ``intended_match_surface`` and whether the plan's ``workflow`` is
``direct_handoff``. It holds no question, query, pattern or other plan text. Its property names are
``EvaluationQueryRequest``'s, so the adapters' own refusal helpers take it unchanged. Only the W2 requested modes and
match surfaces are accepted (``w2_reachability:input``); ``graph_investigation`` and ``semantic_discovery`` never
reach a W2 route.

**Rule.** ``query_path`` follows each adapter's dispatch order, branch for branch:

- graph arms (``_execute_graph_baseline_task``): a body-safety refusal (``_evaluate_graph_body_safety_refusal`` on
  the route's live config) or a ``literal_captured_text`` request is ``not_applicable``; a direct handoff is
  ``graph_handoff`` (``_execute_direct_handoff``); ``ranked_discovery`` is ``graph_navigation``
  (``_execute_navigation_or_locations_mode``); ``current_literal_enumeration`` and ``exact_identity`` are
  ``graph_observations`` (the fenced current-observation reader);
- native (``execute_native_baseline_task_with_breakdown``): every selected binding unauthorized in the view while the
  surface is ``captured_text`` is ``not_applicable``; a direct handoff is ``native_handoff``; anything else is
  ``native_grep``, including a scope with no files, which completes with no hits;
- projection (``execute_projection_reference_task`` then ``query_captured_text``): a direct handoff, a feeds- or
  mailbox-only scope off ``captured_text``, or every selected binding excluded or unresolved in the projection is
  ``not_applicable``; otherwise ``projection_literal``;
- FTS (``execute_postgres_native_fts_task``): the same descriptor cases, or every selected binding excluded by
  ``_evaluate_resolved_binding`` over ``build_mixed_v1_projection_policy``, is ``not_applicable``; otherwise
  ``fts_lexical``.

The adapters are not edited; ``retrieval_evaluation_w2_query_paths.unit.test.py`` runs each adapter with its
downstream entry points stubbed and requires the path it reaches to equal ``query_path`` for every arm, mode,
surface, workflow flag and binding set.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.retrieval.query_contracts import QueryMode
from retrieval_evaluation_fts import _evaluate_resolved_binding
from retrieval_evaluation_graph import _evaluate_graph_body_safety_refusal
from retrieval_evaluation_mixed_policy import (
    MIXED_V1_BINDINGS, MIXED_V1_GRAPH_ID, binding_id_for_alias, build_mixed_v1_projection_policy,
)
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS, evaluation_path_prefix
from retrieval_evaluation_w2_cohort_rows import FTS, GRAPH_ARMS, MATCH_SURFACES, NATIVE, PROJECTION_ARMS, REQUESTED_MODES
from retrieval_evaluation_w2_selection import GENERATIONS
from retrieval_evaluation_w2_setup import SetupResult
from retrieval_supplement_primitives import fail, require

INPUT = "w2_reachability:input"
NOT_APPLICABLE = "not_applicable"
GRAPH_HANDOFF, GRAPH_NAVIGATION, GRAPH_OBSERVATIONS = "graph_handoff", "graph_navigation", "graph_observations"
NATIVE_HANDOFF, NATIVE_GREP = "native_handoff", "native_grep"
PROJECTION_LITERAL, FTS_LEXICAL = "projection_literal", "fts_lexical"
QUERY_PATHS: tuple[str, ...] = (GRAPH_HANDOFF, GRAPH_NAVIGATION, GRAPH_OBSERVATIONS, NATIVE_HANDOFF, NATIVE_GREP,
                                PROJECTION_LITERAL, FTS_LEXICAL, NOT_APPLICABLE)
PATHS_BY_ARM: dict[str, tuple[str, ...]] = {
    **dict.fromkeys(GRAPH_ARMS, (GRAPH_HANDOFF, GRAPH_NAVIGATION, GRAPH_OBSERVATIONS, NOT_APPLICABLE)),
    NATIVE: (NATIVE_HANDOFF, NATIVE_GREP, NOT_APPLICABLE),
    **dict.fromkeys(PROJECTION_ARMS, (PROJECTION_LITERAL, NOT_APPLICABLE)),
    FTS: (FTS_LEXICAL, NOT_APPLICABLE),
}
_DIRECT = "direct_handoff"
_NON_BODY = frozenset({"feeds", "mailbox"})


@dataclass(frozen=True, slots=True)
class RouteDescriptor:
    """A route's identity, scope and dispatch descriptors, and nothing else (no question, query or plan text)."""

    task_id: str
    arm: str
    generation: int
    graph_id: str
    selected_bindings: tuple[str, ...]
    source_path_prefix: str | None
    requested_mode: str
    intended_match_surface: str
    direct_workflow: bool

    def __post_init__(self) -> None:
        require(type(self.task_id) is str and bool(self.task_id.strip()), INPUT)
        require(type(self.arm) is str and self.arm in W3_DEFAULT_ARMS, INPUT)
        require(type(self.generation) is int and self.generation in GENERATIONS, INPUT)
        require(self.graph_id == MIXED_V1_GRAPH_ID, INPUT)
        require(type(self.selected_bindings) is tuple and bool(self.selected_bindings)
                and len(set(self.selected_bindings)) == len(self.selected_bindings)
                and all(type(alias) is str and alias in MIXED_V1_BINDINGS for alias in self.selected_bindings), INPUT)
        if self.source_path_prefix is not None:
            try:
                evaluation_path_prefix(self.source_path_prefix)
            except ValueError:
                fail(INPUT)
        require(type(self.requested_mode) is str and self.requested_mode in REQUESTED_MODES, INPUT)
        require(type(self.intended_match_surface) is str and self.intended_match_surface in MATCH_SURFACES, INPUT)
        require(type(self.direct_workflow) is bool, INPUT)

    @property
    def permitted_query_plan(self) -> Mapping[str, Any]:
        """The plan reduced to the one key the adapters dispatch on."""
        return {"workflow": _DIRECT} if self.direct_workflow else {}


def route_descriptor(task: EvaluationTask, arm: str) -> RouteDescriptor:
    """The descriptor-only view of one catalog route; the plan contributes only its ``workflow`` flag."""
    require(type(task) is EvaluationTask, INPUT)
    workflow = task.permitted_query_plan.get("workflow") if isinstance(task.permitted_query_plan, Mapping) else None
    return RouteDescriptor(task.task_id, arm, task.generation, task.graph_id, tuple(task.selected_bindings),
                           task.source_path_prefix, task.requested_mode, task.intended_match_surface,
                           str(workflow or "") == _DIRECT)


def _selected_ids(route: RouteDescriptor) -> tuple[str, ...]:
    return tuple(sorted(binding_id_for_alias(alias, route.graph_id) for alias in route.selected_bindings))


def _graph(setup: SetupResult, route: RouteDescriptor, mode: QueryMode, direct: bool) -> str:
    config = load_graph_registry_config_home(setup.store_routes[route.arm, route.generation].home)
    if _evaluate_graph_body_safety_refusal(config, route, mode) is not None:
        return NOT_APPLICABLE
    if mode in {QueryMode.LITERAL_CAPTURED_TEXT, QueryMode.SEMANTIC_DISCOVERY}:
        return NOT_APPLICABLE
    if direct:
        return GRAPH_HANDOFF
    if mode == QueryMode.RANKED_DISCOVERY:
        return GRAPH_NAVIGATION
    require(mode in {QueryMode.CURRENT_LITERAL_ENUMERATION, QueryMode.EXACT_IDENTITY}, INPUT)
    return GRAPH_OBSERVATIONS


def _native(setup: SetupResult, route: RouteDescriptor, direct: bool) -> str:
    view = setup.native_stores[route.generation].view
    selected = _selected_ids(route)
    unauthorized = [binding for binding in selected
                    if binding in view.excluded_bindings and view.excluded_bindings[binding] != "binding_not_selected"]
    if selected and len(unauthorized) == len(selected) and route.intended_match_surface == "captured_text":
        return NOT_APPLICABLE
    return NATIVE_HANDOFF if direct else NATIVE_GREP


def _body(setup: SetupResult, route: RouteDescriptor, mode: QueryMode, direct: bool) -> str:
    if direct or mode in {QueryMode.GRAPH_INVESTIGATION, QueryMode.SEMANTIC_DISCOVERY}:
        return NOT_APPLICABLE
    if set(route.selected_bindings) <= _NON_BODY and route.intended_match_surface != "captured_text":
        return NOT_APPLICABLE
    selected = _selected_ids(route)
    if route.arm == FTS:
        policy = build_mixed_v1_projection_policy(route.graph_id, selected_aliases=route.selected_bindings)
        excluded = [binding for binding in selected
                    if binding in policy.bindings and _evaluate_resolved_binding(policy.bindings[binding]) is not None]
        return NOT_APPLICABLE if len(excluded) == len(selected) else FTS_LEXICAL
    projection = setup.store_routes[route.arm, route.generation].projection
    if projection is None:
        fail(INPUT)
    excluded_ids = {item.binding_id for item in projection.excluded_bindings}
    refused = [binding for binding in selected
               if binding in excluded_ids or binding not in projection.policy.bindings]
    return NOT_APPLICABLE if len(refused) == len(selected) else PROJECTION_LITERAL


def query_path(setup: SetupResult, route: RouteDescriptor) -> str:
    """The read path the route's arm adapter takes, decided from descriptors only, in the adapter's own order."""
    require(type(route) is RouteDescriptor, INPUT)
    require(type(setup) is SetupResult, INPUT)
    mode = QueryMode(route.requested_mode)
    direct = route.direct_workflow or route.intended_match_surface == _DIRECT
    if route.arm in GRAPH_ARMS:
        return _graph(setup, route, mode, direct)
    if route.arm == NATIVE:
        return _native(setup, route, direct)
    return _body(setup, route, mode, direct)
