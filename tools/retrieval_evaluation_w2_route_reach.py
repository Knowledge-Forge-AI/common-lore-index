"""W2 gold returnability per (arm, query path) (W2-RERUN-2A; ADR 0241 decision 3, amended).

``reach`` (``..._w2_reachability``) proves a gold is *represented* in an arm's exposure. ``reach_route`` proves the
stronger necessary condition the eligibility rule needs: that the arm's own query path can *return* a location
matching the gold. The caller derives the path with ``..._w2_query_paths.query_path`` from descriptors only.

**Classes, in precedence order.** ``lookup_refused`` (any read, pin or destination failure, for every gold, with a
zero count, exactly as ``reach``); ``match_null_lines`` or ``match_overlap`` against the *returnable* locations;
``not_returnable`` when the gold matches the exposure but no returnable location; otherwise the exposure's
``path_no_overlap`` or ``path_absent``. ``locations_at_path`` counts the scoped exposure. On ``not_applicable`` the
returnable set is empty, so a represented gold is ``not_returnable``; the caller records the path it passed.

**Exposure.** ``reach``'s own exposure read for the arm, plus, on ``graph_observations``, every raw observation at
the gold pairs, valid or not (so every returnable location is also exposed).

**Returnable locations,** each derived from the code the arm runs:

- ``graph_navigation``: rows whose role, computed in SQL by the product's ``_EVIDENCE_ROLE_SQL``, is ``direct``
  (navigation's evidence SQL keeps no other role), identified as ``_execute_navigation_or_locations_mode`` reads a
  location built by the product's ``_location_from_vector`` (its source ``binding_id`` and ``source_relative_path``
  only; no prefixed-path fallback). With exactly one selected binding, the node must also have a direct row that the
  product's own ``_Admission`` over ``source_scope_admission`` admits for that binding (navigation's single-binding
  source check); with several, no admission applies.
- ``graph_handoff``: direct rows of any node, identified as ``_execute_direct_handoff`` reads them
  (``view_probes.location_identity``: the source fields, else the prefixed graph path). This is kind-returnable,
  not task-returnable: the adapter reads one canonical key from the plan with ``limit=5``.
- ``graph_observations``: observations of the accepted run that pass ``_validate_metadata`` against the accepted
  snapshot vector, located by ``_locator_from_observation_row``. A row the reader would reject is
  ``not_returnable``; if a selected binding is absent from the vector (``_validate_selected_bindings``), the reader
  refuses every query and nothing is returnable.
- ``native_grep``: scoped view files whose materialization witness ``byte_length`` is above 0 (an empty file yields
  no ``git grep`` line); ``native_handoff``: those whose surface is ``captured_text`` (the handoff opens the raw
  body at ``alias/path``).
- ``projection_literal``: the chunk ranges of projected files that ``_find_file_matches`` can match (it skips a file
  with no chunks or whose first chunk is the empty-file record).
- ``fts_lexical``: chunks in bindings ``_evaluate_resolved_binding`` admits, with a positive start line. The
  empty-file chunk (lines 0 to 0) is never returned: phrase and literal styles cannot match empty text, and a ranked
  match on its path alias tokens fails ``EvaluationLocator.validate`` in the lexical envelope.

Not modelled, because they depend on query text or on fields ``GoldLocatorSet`` does not carry: scan and page
limits, admission work limits, the handoff plan's canonical key and locator, and ``git grep -I`` binary skipping.
Returnable is therefore necessary, not sufficient. No search, location lookup, ``execute`` or ``git grep`` is called.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
import json
from typing import Any

from common_lore_index.retrieval.query_contracts import EvaluationLocator, MatchSurface
from common_lore_index.server._navigation_groups import source_scope_admission
from common_lore_index.storage.navigation_search import NavigationSearchQuery
from common_lore_index.storage.sqlite_local.navigation_queries import _Admission
from common_lore_index.storage.sqlite_local.node_location_queries import _location_from_vector
from retrieval_evaluation_correspondence_observation_records import (
    CurrentObservationQuery, _snapshot_map, _validate_metadata, _validate_selected_bindings,
)
from retrieval_evaluation_fts import _evaluate_resolved_binding
from retrieval_evaluation_graph_records import _locator_from_observation_row, _opt_pos_int
from retrieval_evaluation_mixed_policy import MIXED_V1_GRAPH_ID, binding_id_for_alias, build_mixed_v1_projection_policy
from retrieval_evaluation_observation_contracts import CurrentObservationReadError
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_query_paths as paths
import retrieval_evaluation_w2_reach_sql as reach_sql
import retrieval_evaluation_w2_reachability as reachability
from retrieval_evaluation_w2_reachability import INPUT, REACHABLE, GoldLocatorSet, Location, Reach, classify
import retrieval_evaluation_w2_route_sql as route_sql
from retrieval_evaluation_w2_setup import SetupResult
from retrieval_evaluation_w2_view_probes import location_identity
from retrieval_supplement_primitives import fail, require

# Navigation's source admission reads only the binding and path scope, never the query text.
ADMISSION_QUERY = "w2-route-reach"
Found = tuple[list[Location], list[Location]]


def _kept(found: list[Location | None]) -> list[Location]:
    return [location for location in found if location is not None]


def _source(row: route_sql.GraphRouteRow) -> Mapping[str, Any]:
    """The location source the product's reader builds from the row's metadata (identity keys only)."""
    shaped = (None, "observed", row.run_id, None, None, None, None, row.path, None, None, None, None, None,
              json.dumps(row.metadata), None, None, None, None, row.vector)
    source = _location_from_vector(shaped, 0, [])["source"]
    return source if isinstance(source, Mapping) else {}


def _graph_rows(setup: SetupResult, arm: str, golds: GoldLocatorSet) -> tuple[Any, list[route_sql.GraphRouteRow]]:
    route = setup.store_routes[arm, golds.generation]
    rows = route_sql.graph_route_rows(route, reachability._pairs(golds))
    return route, [row for row in rows if row.role == "direct"]


def _navigation(setup: SetupResult, arm: str, golds: GoldLocatorSet, _destination: Any) -> Found:
    route, direct = _graph_rows(setup, arm, golds)
    admitted = {row.node_id for row in direct}
    if len(golds.bindings) == 1:
        query = NavigationSearchQuery(query=ADMISSION_QUERY, scope="all",
                                      source_binding_id=binding_id_for_alias(golds.bindings[0], MIXED_V1_GRAPH_ID))
        admission = _Admission(source_scope_admission(query, route_sql.path_markers(route)))
        admitted = {node for node in admitted if any(
            admission.matches(row.run_id, row.path if type(row.path) is str else None, json.dumps(row.metadata),
                              row.vector) for row in direct if row.node_id == node)}
    found: list[Location | None] = []
    for row in direct:
        source = _source(row)
        binding, path = str(source.get("binding_id") or ""), str(source.get("source_relative_path") or "")
        if row.node_id in admitted and binding and path:
            found.append(reachability._location(binding, path, row.start_line, row.end_line))
    return [], _kept(found)


def _handoff(setup: SetupResult, arm: str, golds: GoldLocatorSet, _destination: Any) -> Found:
    _route, direct = _graph_rows(setup, arm, golds)
    found: list[Location | None] = []
    for row in direct:
        identity = location_identity({"source": _source(row), "path": row.path})
        found.append(None if identity is None else reachability._location(*identity, row.start_line, row.end_line))
    return [], _kept(found)


def _observed(metadata: object, path: object) -> EvaluationLocator | None:
    try:
        return _locator_from_observation_row({"metadata": metadata, "path": path})
    except ValueError:
        return None


def _observations(setup: SetupResult, arm: str, golds: GoldLocatorSet, _destination: Any) -> Found:
    vector, rows = route_sql.observation_rows(setup.store_routes[arm, golds.generation], reachability._pairs(golds))
    snapshots = _snapshot_map(vector)
    selected = tuple(sorted(binding_id_for_alias(alias, MIXED_V1_GRAPH_ID) for alias in golds.bindings))
    try:
        _validate_selected_bindings(CurrentObservationQuery(ADMISSION_QUERY, selected_binding_ids=selected), snapshots)
        usable = True
    except CurrentObservationReadError:
        usable = False
    seen: list[Location | None] = []
    returned: list[Location | None] = []
    for row in rows:
        metadata = row.metadata if isinstance(row.metadata, dict) else None
        seen.append(_observed(metadata, row.path))
        if not usable or metadata is None:
            continue
        try:
            valid = _validate_metadata({"metadata": metadata}, snapshots)
        except CurrentObservationReadError:
            continue
        returned.append(_observed(dict(valid), row.path))
    # A valid row's locator is the same from its raw and its validated metadata, so it is exposed exactly once.
    return _kept(seen), _kept(returned)


def _native(setup: SetupResult, golds: GoldLocatorSet, *, body_only: bool) -> Found:
    view = setup.native_stores[golds.generation].view
    witness = view.materialization_witness
    if witness is None:
        fail(reach_sql.REFUSED)
    sizes = {item.view_relative_path: item.byte_length for item in witness.files}
    found: list[Location | None] = []
    for path in view.selected_relative_paths:
        if sizes.get(path, 0) > 0 and (not body_only or view.path_to_surface.get(path) == MatchSurface.CAPTURED_TEXT):
            found.append(reachability._location(*view.path_to_binding[path], None, None))
    return [], _kept(found)


def _native_grep(setup: SetupResult, arm: str, golds: GoldLocatorSet, _destination: Any) -> Found:
    return _native(setup, golds, body_only=False)


def _native_handoff(setup: SetupResult, arm: str, golds: GoldLocatorSet, _destination: Any) -> Found:
    return _native(setup, golds, body_only=True)


def _projection(setup: SetupResult, arm: str, golds: GoldLocatorSet, _destination: Any) -> Found:
    projection = setup.store_routes[arm, golds.generation].projection
    if projection is None:
        fail(reach_sql.REFUSED)
    found: list[Location | None] = []
    for item in projection.projected_files:
        if not item.chunks or item.chunks[0].is_empty_file_record:
            continue
        spans = [reachability._location(item.binding_id, item.source_relative_path, chunk.start_line, chunk.end_line)
                 for chunk in item.chunks]
        lined = [span for span in spans if span is not None and span.start_line is not None]
        found.extend(lined or [reachability._location(item.binding_id, item.source_relative_path, None, None)])
    return [], _kept(found)


def _fts(setup: SetupResult, arm: str, golds: GoldLocatorSet, destination: Any) -> Found:
    policy = build_mixed_v1_projection_policy(MIXED_V1_GRAPH_ID, selected_aliases=golds.bindings)
    excluded = {binding for binding, resolved in policy.bindings.items()
                if _evaluate_resolved_binding(resolved) is not None}
    rows = reach_sql.fts_rows(setup.store_routes[arm, golds.generation], destination.lexical_generation_id,
                              reachability._pairs(golds))
    return [], _kept([reachability._location(binding, path, start, end) for binding, path, start, end in rows
                      if binding not in excluded and _opt_pos_int(start) is not None])


def _nothing(setup: SetupResult, arm: str, golds: GoldLocatorSet, _destination: Any) -> Found:
    return [], []


ROUTES: dict[str, Callable[[SetupResult, str, GoldLocatorSet, Any], Found]] = {
    paths.GRAPH_NAVIGATION: _navigation, paths.GRAPH_HANDOFF: _handoff, paths.GRAPH_OBSERVATIONS: _observations,
    paths.NATIVE_GREP: _native_grep, paths.NATIVE_HANDOFF: _native_handoff, paths.PROJECTION_LITERAL: _projection,
    paths.FTS_LEXICAL: _fts, paths.NOT_APPLICABLE: _nothing,
}


def classify_route(exposure: list[Location], returnable: list[Location], gold: EvaluationLocator) -> Reach:
    """The first class that applies: a returnable match, then ``not_returnable``, then the exposure's class."""
    seen = classify(exposure, gold)
    returned = classify(returnable, gold)
    if returned.reach_class in REACHABLE:
        return Reach(returned.reach_class, seen.locations_at_path)
    if seen.reach_class in REACHABLE:
        return Reach("not_returnable", seen.locations_at_path)
    return seen


def reach_route(setup: SetupResult, arm: str, query_path: str, golds: GoldLocatorSet) -> tuple[Reach, ...]:
    """Each positive gold's returnability class on one (arm, query path), in ``golds`` order; locator reads only."""
    require(type(golds) is GoldLocatorSet, INPUT)
    require(type(setup) is SetupResult and type(arm) is str and arm in W3_DEFAULT_ARMS, INPUT)
    require(type(query_path) is str and query_path in paths.PATHS_BY_ARM[arm], INPUT)
    if not golds.golds:
        return ()
    expected = setup.destinations.get((arm, golds.generation))
    try:
        before, destination = reachability._live(setup, arm, golds.generation)
        require(before == expected, reach_sql.REFUSED)
        exposure = reachability._READERS[arm](setup, arm, golds, destination)
        extra, returnable = ROUTES[query_path](setup, arm, golds, destination)
        require(reachability._live(setup, arm, golds.generation)[0] == expected, reach_sql.REFUSED)
        selected = {binding_id_for_alias(alias, MIXED_V1_GRAPH_ID) for alias in golds.bindings}
        matches_prefix = reachability._prefix(arm, golds.prefix)

        def scoped(found: list[Location]) -> list[Location]:
            return [item for item in found
                    if item.binding_id in selected and matches_prefix(item.source_relative_path)]

        seen, returned = scoped([*exposure, *extra]), scoped(returnable)
    except Exception:
        # Any read, pin or destination failure is a bounded lookup_refused for every gold, never an exclusion.
        return tuple(Reach("lookup_refused", 0) for _ in golds.golds)
    return tuple(classify_route(seen, returned, gold) for gold in golds.golds)
