"""W2 cell feasibility record, attribution and exclusions writer (W2-RERUN-3; ADR 0241 decisions 2 and 3).

This module assembles parts 5 and 6 of custody step 4b (``cells``) in the W2 rerun spec from W2-RERUN-1's
``cell_probe.probe_routes`` rows and W2-RERUN-2A's ``route_reach.reach_route``. The approvals, ``open_setup``, the live
destination recompute and the printed line (steps 1, 2 and 7) are W2-RERUN-5's CLI. Nothing here writes or prints.

**Owners.** ``owners`` maps each ``(generation, alias, path)`` of the merged projected tree to the selected candidates
whose inventory records put it there, following ``selection._documents`` exactly: identical duplicates have every
supplier as owner, and a generation-1 record is carried into generation 2 only where no generation-2 record exists.

**Contributors (prefix ruling).** A route's contributors are the owners of the records at the task's generation, in
its selected bindings, whose path passes the route arm adapter's own prefix filter: ``reachability._prefix``, the
same predicate the reachability census scopes by. The spec's ``source_path_matches_prefix`` is that filter for the
native and graph arms; the captured-projection (``startswith``) and FTS (normalized prefix or descendant) filters
admit a superset of it. Real W2 catalogs carry a null prefix, under which every filter admits every path.

**Attribution** (ADR 0241 decision 2), per route, with ``o`` its own candidate (the selection's slot for the task):

- native surface: a planned native route that is ``pinned_mismatch`` with a pinned ``stored_metadata`` surface and
  another observed surface. Its causal contributors own a file of the live native view's adapter scope whose view
  surface is not stored metadata. If ``o`` is causal it is excluded (``pinned_mismatch``); otherwise each causal
  ``c`` gives the pair ``{o, c}`` (``native_surface``). No causal contributor gives no row;
- unreachable planned gold on a baseline arm excludes ``o`` (``gold_reachability``);
- any other ``pinned_mismatch``, ``not_completed`` or ``unplanned_floor_hit``: ``o`` is excluded when the
  contributors are ``{o}`` or none. A single contributor ``c`` other than ``o`` records the pair ``{o, c}`` with
  reason ``native_surface``: the prompter's W2-RERUN-4 ruling applies decision 2's native-surface pair rule to it,
  and ``unattributed`` stays reserved for a cause the record cannot isolate. Two or more contributors are one
  ``unattributed`` set.

Each route row records what it derived as ``attribution``: its sorted excluded ``reasons`` for ``o`` and its sorted
``incompatible`` ``{members, reason}`` rows. The seal counts custody record v2's ``excluded_by_arm`` from these rows,
so the count needs no live state (native causality is not otherwise in the record).

**Gold** (W2-RERUN-2A, prompter ruling 1). Each route's query path is ``query_paths.query_path`` over its
``route_descriptor``, recorded as the row's ``query_path``; a path that cannot be derived refuses
``w2_cell_feasibility:reachability``. Its positive golds are classified by ``route_reach.reach_route`` on that path;
``reachability.reach`` (exposure only) is not called here. Only ``match_*`` is reachable, so ``not_returnable`` and
any class added later count as unreachable. ``lookup_refused`` on a planned route refuses
``w2_cell_feasibility:reachability``; on an unplanned route it counts toward ``unplanned_unreachable``. Gold counts are
per (route, positive gold).

**Exclusions.** An ``infeasible`` record yields the next document: every consumed row unchanged, plus each derived
``(commitment, reason)`` or ``(members, reason)`` row not already present, at this iteration. Nothing new refuses
``w2_cell_exclusions:no_progress``. A ``feasible`` record yields none, and ``cell_exclusions_sha256`` names the
consumed document.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from itertools import product
from typing import Any

from common_lore_index.retrieval.query_contracts import MatchSurface
import retrieval_evaluation_matched_binding as binding
from retrieval_evaluation_mixed_policy import MIXED_V1_ALIAS_BY_BINDING_ID, MIXED_V1_GRAPH_ID, binding_id_for_alias
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cell_probe as cell_probe
from retrieval_evaluation_w2_cohort_rows import GRAPH_ARMS, NATIVE
import retrieval_evaluation_w2_query_paths as query_paths
import retrieval_evaluation_w2_reachability as reachability
import retrieval_evaluation_w2_route_reach as route_reach
from retrieval_evaluation_w2_reselect import EXCLUSIONS_SCHEMA, MAX_ITERATIONS, CellExclusions, parse_exclusions
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_setup import SetupResult
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, fail, require, strict_json

RECORD_SCHEMA = "cloe-w2-matched-cell-feasibility-v1"
BASELINE_ARMS: tuple[str, ...] = (NATIVE, *GRAPH_ARMS)
CENSUS_FIELDS: tuple[str, ...] = (
    "routes", "planned", "planned_feasible", "not_completed", "unplanned_floor_hits", "baseline_unreachable_gold",
    "nonbaseline_unreachable_gold", "unattributed", "unplanned_unreachable",
)
ROUTE_FIELDS: tuple[str, ...] = (*cell_probe.ROUTE_FIELDS, "gold", "query_path", "contributors", "own", "attribution")
_FAILURES: tuple[str, ...] = ("pinned_mismatch", "not_completed", "unplanned_floor_hit")
_REFUSED = "lookup_refused"
_METADATA = MatchSurface.STORED_METADATA.value
_PROBE = "w2_cell_feasibility:probe"
Key = tuple[int, str, str]
Owners = dict[Key, frozenset[str]]
ExcludedKey = tuple[str, str]
SetKey = tuple[tuple[str, ...], str]


@dataclass(frozen=True)
class Assessment:
    """The record, the next exclusions document (``None`` when feasible) and the digests step 4b prints."""

    record: bytes
    exclusions: bytes | None
    verdict: str
    census: dict[str, int]
    cell_feasibility_sha256: str
    cell_exclusions_sha256: str


def owners(rows: Mapping[str, Mapping[str, Any]], selected: Sequence[str]) -> Owners:
    """Each merged-tree key's owning candidates, with ``selection._documents``' generation-2 overlay."""
    explicit: dict[Key, set[str]] = {}
    for commitment in selected:
        records = rows[commitment].get("source_records")
        if not isinstance(records, list):
            fail("w2_projection:candidate_order")
        for record in records:
            alias, relative, generation, _ = selection._source_entry(record)
            explicit.setdefault((generation, alias, relative.as_posix()), set()).add(commitment)
    merged: Owners = {key: frozenset(value) for key, value in explicit.items()}
    for (number, name, path), value in tuple(merged.items()):
        if number == 1:
            merged.setdefault((2, name, path), value)
    return merged


def contributors(owner_map: Owners, task: EvaluationTask, arm: str) -> tuple[str, ...]:
    """The sorted owners of the route's scope under the arm adapter's own prefix filter (the prefix ruling)."""
    keep = reachability._prefix(arm, task.source_path_prefix)
    return tuple(sorted({owner for (generation, alias, path), names in owner_map.items()
                         if generation == task.generation and alias in task.selected_bindings and keep(path)
                         for owner in names}))


def native_causal(setup: SetupResult, owner_map: Owners, task: EvaluationTask) -> frozenset[str]:
    """Owners of the live native view's scoped files whose surface is not stored metadata."""
    view = setup.native_stores[task.generation].view
    selected = {binding_id_for_alias(alias, MIXED_V1_GRAPH_ID) for alias in task.selected_bindings}
    keep = reachability._prefix(NATIVE, task.source_path_prefix)
    causal: set[str] = set()
    for path in view.selected_relative_paths:
        binding_id, relative = view.path_to_binding[path]
        alias = MIXED_V1_ALIAS_BY_BINDING_ID.get(binding_id)
        if (alias is not None and binding_id in selected and keep(relative)
                and view.path_to_surface.get(path) != MatchSurface.STORED_METADATA):
            causal.update(owner_map.get((task.generation, alias, relative), frozenset()))
    return frozenset(causal)


def attribute(route: Mapping[str, Any], *, pinned_surface: str | None,
              causal: Callable[[], frozenset[str]]) -> tuple[set[ExcludedKey], set[SetKey]]:
    """The exclusions and incompatible sets one route's failures derive (ADR 0241 decision 2)."""
    own, members, status = route["own"], set(route["contributors"]), route["cell_status"]
    excluded: set[ExcludedKey] = set()
    sets: set[SetKey] = set()
    if route["arm"] in BASELINE_ARMS and any(item not in reachability.REACHABLE for item in route["gold"] or ()):
        excluded.add((own, "gold_reachability"))
    if (status == "pinned_mismatch" and route["arm"] == NATIVE and pinned_surface == _METADATA
            and route["observed_cell"]["match_surface"] != _METADATA):
        culprits = causal()
        if own in culprits:
            excluded.add((own, status))
        else:
            sets.update((tuple(sorted((own, culprit))), "native_surface") for culprit in culprits)
    elif status in _FAILURES:
        if members <= {own}:
            excluded.add((own, status))
        elif len(members) == 1:
            sets.add((tuple(sorted(members | {own})), "native_surface"))
        else:
            sets.add((tuple(sorted(members)), "unattributed"))
    return excluded, sets


def attribution_row(found: tuple[set[ExcludedKey], set[SetKey]]) -> dict[str, list[Any]]:
    """The row's ``attribution``: the sorted reasons excluding ``o`` and the sorted incompatible rows it derived."""
    excluded, sets = found
    return {"excluded": sorted({reason for _, reason in excluded}),
            "incompatible": [{"members": list(members), "reason": reason} for members, reason in sorted(sets)]}


def check_iteration(consumed: CellExclusions, iteration: object) -> int:
    """The iteration is 1 to 4 and follows the consumed document (``w2_cell_feasibility:iteration``)."""
    if not (type(iteration) is int and 1 <= iteration <= MAX_ITERATIONS and iteration == consumed.iterations + 1):
        fail("w2_cell_feasibility:iteration")
    return iteration


def require_sticky(previous_raw: bytes, next_raw: bytes) -> None:
    """The next document chains to the previous digest, counts one more iteration and keeps every previous row."""
    previous, following = parse_exclusions(previous_raw), parse_exclusions(next_raw)
    require(following.previous_sha256 == previous.sha256 and following.iterations == previous.iterations + 1
            and set(previous.excluded) <= set(following.excluded)
            and set(previous.incompatible) <= set(following.incompatible), "w2_cell_exclusions:not_sticky")


def next_exclusions(consumed_raw: bytes, excluded: set[ExcludedKey], sets: set[SetKey], iteration: int) -> bytes:
    """The cumulative next document: every consumed row unchanged plus the new rows at ``iteration``."""
    previous = parse_exclusions(consumed_raw)
    check_iteration(previous, iteration)
    new_excluded = excluded - {(commitment, reason) for commitment, reason, _ in previous.excluded}
    new_sets = sets - {(members, reason) for members, reason, _ in previous.incompatible}
    require(bool(new_excluded or new_sets), "w2_cell_exclusions:no_progress")
    excluded_rows = sorted([*previous.excluded, *((name, reason, iteration) for name, reason in new_excluded)])
    set_rows = sorted([*previous.incompatible, *((members, reason, iteration) for members, reason in new_sets)])
    raw = canonical_bytes({
        "schema": EXCLUSIONS_SCHEMA, "previous_sha256": previous.sha256, "iterations": iteration,
        "excluded": [{"commitment": commitment, "reason": reason, "iteration": number}
                     for commitment, reason, number in excluded_rows],
        "incompatible": [{"members": list(members), "reason": reason, "iteration": number}
                         for members, reason, number in set_rows],
    }, ascii_only=True)
    parse_exclusions(raw)
    require_sticky(consumed_raw, raw)
    return raw


def route_gold(setup: SetupResult, task: EvaluationTask, arm: str, *,
               planned: bool) -> tuple[list[str] | None, int, str]:
    """A route's query path with a planned route's gold classes (refusing ``lookup_refused``), or an unplanned
    route's unreachable count, from ``reach_route`` on that path (prompter ruling 1)."""
    try:
        path = query_paths.query_path(setup, query_paths.route_descriptor(task, arm))
    except Exception:
        # No path means a catalog or setup defect; it is never counted as unreachable gold.
        fail("w2_cell_feasibility:reachability")
    classes = [item.reach_class for item in route_reach.reach_route(setup, arm, path, reachability.gold_locator_set(task))]
    if planned:
        require(_REFUSED not in classes, "w2_cell_feasibility:reachability")
        return classes, 0, path
    return None, sum(item not in reachability.REACHABLE for item in classes), path


def assemble(*, probe: cell_probe.CellProbe, setup: SetupResult, tasks: Sequence[EvaluationTask],
             rows: Mapping[str, Mapping[str, Any]], selected: Sequence[str], pinned_surfaces: Mapping[str, str],
             consumed_raw: bytes, iteration: int, selection_sha256: str, exposure_sha256: str,
             planned: int) -> Assessment:
    """The feasibility record over the probe rows, with gold, contributors and attribution; the next exclusions.

    ``planned`` is the bound allocation's membership census (ADR 0243).
    """
    consumed = parse_exclusions(consumed_raw)
    check_iteration(consumed, iteration)
    require(len(tasks) == len(selected) == len(selection.SLOTS)
            and [(route["task_id"], route["arm"]) for route in probe.routes]
            == [(task.task_id, arm) for task, arm in product(tasks, W3_DEFAULT_ARMS)], _PROBE)
    owner_map = owners(rows, selected)
    by_task = {task.task_id: (task, own) for task, own in zip(tasks, selected, strict=True)}
    census = dict.fromkeys(CENSUS_FIELDS, 0)
    excluded: set[ExcludedKey] = set()
    sets: set[SetKey] = set()
    routes = []
    for route in probe.routes:
        task, own = by_task[route["task_id"]]
        arm, floor, status = route["arm"], route["planned_floor"], route["cell_status"]
        gold, unplanned_unreachable, path = route_gold(setup, task, arm, planned=floor is not None)
        row = {**route, "gold": gold, "query_path": path, "contributors": list(contributors(owner_map, task, arm)),
               "own": own}
        unreachable = sum(item not in reachability.REACHABLE for item in gold or ())
        census["baseline_unreachable_gold" if arm in BASELINE_ARMS else "nonbaseline_unreachable_gold"] += unreachable
        census["unplanned_unreachable"] += unplanned_unreachable
        census["planned"] += floor is not None
        census["planned_feasible"] += status == "pinned_match"
        census["not_completed"] += status == "not_completed"
        census["unplanned_floor_hits"] += status == "unplanned_floor_hit"
        found = attribute(row, pinned_surface=None if floor is None else pinned_surfaces[floor],
                          causal=partial(native_causal, setup, owner_map, task))
        excluded |= found[0]
        sets |= found[1]
        routes.append({**row, "attribution": attribution_row(found)})
    census["routes"] = len(routes)
    census["unattributed"] = sum(reason == "unattributed" for _, reason in sets)
    feasible = (census["planned_feasible"] == census["planned"] == planned and census["not_completed"] == 0
                and census["unplanned_floor_hits"] == 0 and census["baseline_unreachable_gold"] == 0)
    verdict = "feasible" if feasible else "infeasible"
    record = canonical_bytes({
        "schema": RECORD_SCHEMA, "iteration": iteration, "selection_sha256": selection_sha256,
        "catalog_sha256": probe.catalog_sha256, "destinations_sha256": probe.destinations_sha256,
        "exposure_sha256": exposure_sha256, "prior_exclusions_sha256": consumed.sha256,
        "nonce_sha256": probe.nonce_sha256, "routes": routes, "census": census, "verdict": verdict,
    }, ascii_only=True)
    exclusions = None if feasible else next_exclusions(consumed_raw, excluded, sets, iteration)
    return Assessment(record, exclusions, verdict, census, digest_bytes(record),
                      consumed.sha256 if exclusions is None else digest_bytes(exclusions))


def assess(*, setup: SetupResult, catalog_raw: bytes, allocation_raw: bytes, criteria_raw: bytes, exposure_raw: bytes,
           inventory_raw: bytes, selection_raw: bytes, expected_selection: str,
           documents: cell_probe.Documents, consumed_raw: bytes, iteration: int) -> Assessment:
    """Steps 3 to 6 of step 4b over already approved inputs: the iteration, the selection, the probe and the record.

    ``documents`` are the projected sources as ``setup.read_projected_sources`` returns them (string paths).
    """
    check_iteration(parse_exclusions(consumed_raw), iteration)
    selection._selected_documents(inventory_raw, selection_raw, expected_selection)
    probe = cell_probe.probe_routes(setup=setup, catalog_raw=catalog_raw, allocation_raw=allocation_raw,
                                    criteria_raw=criteria_raw, exposure_raw=exposure_raw, documents=documents)
    tasks = binding._tasks(catalog_raw)
    keys, _, members = binding._allocation(allocation_raw, strict_json(criteria_raw), digest_bytes(criteria_raw), tasks)
    pinned = {floor: str(strict_json(key)["match_surface"]) for key, floor in keys.items()}
    return assemble(probe=probe, setup=setup, tasks=tasks, rows=selection.inventory_rows(inventory_raw),
                    selected=strict_json(selection_raw)["selected"], pinned_surfaces=pinned,
                    consumed_raw=consumed_raw, iteration=iteration, selection_sha256=expected_selection,
                    exposure_sha256=digest_bytes(exposure_raw), planned=len(members))
