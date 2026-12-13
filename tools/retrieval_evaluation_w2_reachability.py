"""W2 gold reachability: a locator-only census of each arm's exposure (W2-RERUN-2; ADR 0241 decision C).

**Exposure only.** ``reach`` proves a gold is *represented* in the arm's exposure, not that the arm can
return it, so it is not an eligibility test. Eligibility uses ``reach_route``
(``retrieval_evaluation_w2_route_reach``, W2-RERUN-2A), which keys returnability by (arm, query path) and adds
``not_returnable``; ``reach``'s signature and classes are unchanged.

**Input.** ``GoldLocatorSet`` holds a task ID, its generation, its selected binding aliases, its path prefix and its
positive gold locators stripped to binding, path and lines, and nothing else: no question, query, plan or text.
``gold_locator_set`` builds one from a catalog task; ``reach`` refuses anything else (``w2_reachability:input``).

**Classes.** Each gold is matched against every exposure location with the grader's ``_locator_matches_gold``; the
first class that applies wins:

- ``match_null_lines``: a matching location at the gold's binding and path where either side has null lines;
- ``match_overlap``: a matching location whose span overlaps the gold span (containment is not required);
- ``path_no_overlap``: locations at the gold's binding and path exist, but none matches;
- ``path_absent``: no location at the gold's binding and path;
- ``lookup_refused``: the read failed, or a publication pin did not match.

``CLASSES`` also ends with ``not_returnable`` (W2-RERUN-2A), which only ``reach_route`` emits: the gold matches the
exposure, but no location the route's query path can return.

Null lines follow the grader: a side whose ``start_line`` is null. ``locations_at_path`` counts the scoped locations
at the gold's binding and path.

**Exposure reads.** Each applies the arm adapter's own selected-binding and prefix filters to every location:

- native: membership in the adapter's scoped set over the setup's materialized view, each file one null-lines
  location (``retrieval_evaluation_native``'s scoping, prefix by ``source_path_matches_prefix``); the adapter does not
  run;
- captured projection: each projected file's chunk line ranges, and a file with no line-bearing chunk (an empty file
  is recorded as lines 0 to 0) is one null-lines location; prefix by ``startswith``, as ``query_captured_text``
  filters;
- graph: the canonical-node evidence census of ``..._w2_reach_sql``; a row's identity is read as the graph adapter's
  direct handoff reads it (``view_probes.location_identity``: the evidence source fields, else the prefixed path), and
  lines are normalized with ``_opt_pos_int``; prefix by ``source_path_matches_prefix``;
- FTS: the published lexical generation's chunk line ranges (an empty document's 0 to 0 chunk becomes null lines);
  prefix as the lexical reader matches it, the normalized prefix itself or a descendant.

**Pins.** Before and after each read the arm's live destination is recomputed and must equal the setup's
destination; the graph censuses also pin the accepted publication in SQL. A mismatch or any read failure makes every
gold of the call ``lookup_refused`` with a zero count. Turning that into ``w2_cell_feasibility:reachability`` is the
caller's (W2-RERUN-3). No search, location lookup, ``execute`` or ``git grep`` is ever called.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from common_lore_index.retrieval.lexical_policy import normalize_lexical_path_prefix
from common_lore_index.retrieval.query_contracts import EvaluationLocator
from retrieval_evaluation_grading import _locator_matches_gold
from retrieval_evaluation_graph_records import _opt_pos_int
from retrieval_evaluation_mixed_policy import MIXED_V1_BINDINGS, MIXED_V1_GRAPH_ID, binding_id_for_alias
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS, evaluation_path_prefix, source_path_matches_prefix
from retrieval_evaluation_w2_cohort_rows import FTS, GRAPH_ARMS, NATIVE, PROJECTION_ARMS
import retrieval_evaluation_w2_reach_sql as reach_sql
from retrieval_evaluation_w2_selection import GENERATIONS
from retrieval_evaluation_w2_setup import SetupResult
from retrieval_evaluation_w2_view_probes import location_identity
from retrieval_supplement_primitives import fail, require

CLASSES: tuple[str, ...] = ("match_null_lines", "match_overlap", "path_no_overlap", "path_absent", "lookup_refused",
                            "not_returnable")
REACHABLE: tuple[str, ...] = CLASSES[:2]
INPUT = "w2_reachability:input"
Location = EvaluationLocator


@dataclass(frozen=True, slots=True)
class GoldLocatorSet:
    """A task's identity, scope and positive gold locators (binding, path, lines), and nothing else."""

    task_id: str
    generation: int
    bindings: tuple[str, ...]
    prefix: str | None
    golds: tuple[EvaluationLocator, ...]

    def __post_init__(self) -> None:
        require(type(self.task_id) is str and bool(self.task_id.strip()), INPUT)
        require(type(self.generation) is int and self.generation in GENERATIONS, INPUT)
        require(type(self.bindings) is tuple and bool(self.bindings) and len(set(self.bindings)) == len(self.bindings)
                and all(type(alias) is str and alias in MIXED_V1_BINDINGS for alias in self.bindings), INPUT)
        if self.prefix is not None:
            try:
                evaluation_path_prefix(self.prefix)
            except ValueError:
                fail(INPUT)
        require(type(self.golds) is tuple and all(type(gold) is EvaluationLocator for gold in self.golds), INPUT)
        for gold in self.golds:
            require((gold.canonical_key, gold.evidence_key, gold.link_kind) == (None, None, None), INPUT)
            try:
                gold.validate()
            except ValueError:
                fail(INPUT)


@dataclass(frozen=True, slots=True)
class Reach:
    """One gold's class and the number of scoped exposure locations at its binding and path."""

    reach_class: str
    locations_at_path: int


def gold_locator_set(task: EvaluationTask) -> GoldLocatorSet:
    """The locator-only view of a catalog task: its positive golds (grade above 0) in catalog order."""
    require(type(task) is EvaluationTask and task.graph_id == MIXED_V1_GRAPH_ID, INPUT)
    return GoldLocatorSet(task.task_id, task.generation, tuple(task.selected_bindings), task.source_path_prefix, tuple(
        EvaluationLocator(gold.locator.binding_id, gold.locator.source_relative_path, gold.locator.start_line,
                          gold.locator.end_line) for gold in task.gold_targets if gold.relevance_grade > 0))


def classify(locations: Sequence[Location], gold: EvaluationLocator) -> Reach:
    """The first class that applies to ``gold`` over already-scoped ``locations``."""
    at_path = [location for location in locations if location.file_identity_key() == gold.file_identity_key()]
    matched = [location for location in at_path if _locator_matches_gold(location, gold)]
    if matched and (gold.start_line is None or any(location.start_line is None for location in matched)):
        return Reach("match_null_lines", len(at_path))
    if matched:
        return Reach("match_overlap", len(at_path))
    return Reach("path_no_overlap" if at_path else "path_absent", len(at_path))


def _location(binding_id: object, path: object, start: object, end: object) -> Location | None:
    if type(binding_id) is not str or type(path) is not str or not binding_id or not path:
        return None
    low = _opt_pos_int(start)
    return EvaluationLocator(binding_id, path, low, _opt_pos_int(end) if low is not None else None)


def _pairs(golds: GoldLocatorSet) -> list[tuple[str, str]]:
    return sorted({gold.file_identity_key() for gold in golds.golds})


def _native(setup: SetupResult, arm: str, golds: GoldLocatorSet, _destination: Any) -> list[Location]:
    view = setup.native_stores[golds.generation].view
    found = [_location(*view.path_to_binding[path], None, None) for path in view.selected_relative_paths]
    return [location for location in found if location is not None]


def _projection(setup: SetupResult, arm: str, golds: GoldLocatorSet, _destination: Any) -> list[Location]:
    projection = setup.store_routes[arm, golds.generation].projection
    if projection is None:
        fail(reach_sql.REFUSED)
    found: list[Location | None] = []
    for item in projection.projected_files:
        spans = [_location(item.binding_id, item.source_relative_path, chunk.start_line, chunk.end_line)
                 for chunk in item.chunks]
        lined = [span for span in spans if span is not None and span.start_line is not None]
        found.extend(lined or [_location(item.binding_id, item.source_relative_path, None, None)])
    return [location for location in found if location is not None]


def _graph(setup: SetupResult, arm: str, golds: GoldLocatorSet, _destination: Any) -> list[Location]:
    route = setup.store_routes[arm, golds.generation]
    read = reach_sql.sqlite_graph_rows if route.pin.backend == "sqlite" else reach_sql.postgres_graph_rows
    found = []
    for binding_id, source_path, path, start, end in read(route, _pairs(golds)):
        source = {key: value for key, value in (("binding_id", binding_id), ("source_relative_path", source_path))
                  if type(value) is str and value}
        identity = location_identity({"source": source, "path": path if type(path) is str else ""})
        found.append(None if identity is None else _location(*identity, start, end))
    return [location for location in found if location is not None]


def _fts(setup: SetupResult, arm: str, golds: GoldLocatorSet, destination: Any) -> list[Location]:
    route = setup.store_routes[arm, golds.generation]
    rows = reach_sql.fts_rows(route, destination.lexical_generation_id, _pairs(golds))
    found = [_location(*row) for row in rows]
    require(all(location is not None for location in found), reach_sql.REFUSED)
    return [location for location in found if location is not None]


def _prefix(arm: str, prefix: str | None) -> Callable[[str], bool]:
    """The arm adapter's own prefix filter."""
    if prefix is None:
        return lambda _path: True
    if arm in PROJECTION_ARMS:
        return lambda path: path.startswith(prefix)
    if arm == FTS:
        canonical = normalize_lexical_path_prefix(prefix)
        return lambda path: path == canonical or path.startswith(canonical + "/")
    return lambda path: source_path_matches_prefix(path, prefix)


_READERS: dict[str, Callable[[SetupResult, str, GoldLocatorSet, Any], list[Location]]] = {
    NATIVE: _native, FTS: _fts, **dict.fromkeys(PROJECTION_ARMS, _projection), **dict.fromkeys(GRAPH_ARMS, _graph)}


def _live(setup: SetupResult, arm: str, generation: int) -> tuple[str, Any]:
    if arm == NATIVE:
        return setup.native_stores[generation].destination(generation), None
    destination = setup.store_routes[arm, generation].destination(generation)
    return destination.sha256, destination


def reach(setup: SetupResult, arm: str, golds: GoldLocatorSet) -> tuple[Reach, ...]:
    """Each positive gold's reachability class on one arm, in ``golds`` order; locator reads only."""
    require(type(golds) is GoldLocatorSet, INPUT)
    require(type(setup) is SetupResult and type(arm) is str and arm in W3_DEFAULT_ARMS, INPUT)
    if not golds.golds:
        return ()
    expected = setup.destinations.get((arm, golds.generation))
    try:
        before, destination = _live(setup, arm, golds.generation)
        require(before == expected, reach_sql.REFUSED)
        found = _READERS[arm](setup, arm, golds, destination)
        require(_live(setup, arm, golds.generation)[0] == expected, reach_sql.REFUSED)
        selected = {binding_id_for_alias(alias, MIXED_V1_GRAPH_ID) for alias in golds.bindings}
        matches_prefix = _prefix(arm, golds.prefix)
        scoped = [location for location in found
                  if location.binding_id in selected and matches_prefix(location.source_relative_path)]
    except Exception:
        # Any read or pin failure is a bounded lookup_refused, never an exclusion.
        return tuple(Reach("lookup_refused", 0) for _ in golds.golds)
    return tuple(classify(scoped, gold) for gold in golds.golds)
