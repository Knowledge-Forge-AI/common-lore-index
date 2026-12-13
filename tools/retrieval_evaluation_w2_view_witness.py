"""W2 view witness: the live ``cloe-w2-matched-exposure-v1`` over 72 routes (W2-BUILD-7; ADR 0240).

**Inputs.** ``witness`` takes the ``open_setup`` result and, as bytes, the destinations document and setup record it
must equal (``w2_witness:setup``), the catalog and its expected digest (``w2_witness:catalog``), the pinned criteria
and allocation (``w2_witness:criteria``, ``w2_witness:allocation``), and the projected source tree with its receipt,
read by ``read_projected_sources`` against the setup record's ``source_projection_sha256``. It writes nothing.

**Order.** The setup must hold exactly the 12 (arm, generation) destinations (``w2_witness:setup``), and their
digests must be distinct (``w2_witness:destination_reused``). The native views are
walked on disk for denied files (``w2_witness:denied_read``) before any destination is recomputed, because a
recompute refuses a changed view for its own reason. Every destination is then recomputed from the live store
(``w2_witness:destination_changed``), and ``..._w2_view_probes`` runs the denied-read and canary probes on each one,
the negative-control safety codes and the direct rows' graph keys.

**Routes.** Routes follow ``product(tasks, W3_DEFAULT_ARMS)``, each with the 18 keys the binding's reader takes:

- identity fields from the task, ``view_sha256`` from the live destination, and ``comparator_exposure``,
  ``view_kind`` and ``visible_field_families`` from the binding's fixed mapping;
- ``eligible_source_sha256s``: the sorted, distinct content digests of the source tree's files at the task's
  generation in its selected bindings, 1 to 128 (``w2_witness:eligible_sources``);
- ``denied_routes``: ``private_body`` and ``unselected_cache`` on every route, and ``feed_body`` on the four body
  views;
- ``expected_floor_cell``: the allocation cell for the route, which must agree with the live route and the task on
  arm, backend, comparator exposure, requested mode, stratum and the query style the route's plan runs
  (``w2_witness:planned_floor``);
- ``safety_applicable`` true on exactly the negative-control case's four ``SAFETY_ARMS`` routes; its two graph
  routes carry ``safety_inapplicability_reason`` ``metadata_graph_route`` (the W2-BUILD-5A constraint);
- ``access_evidence_sha256``: the digest of the route's canonical ASCII evidence (its destination's evidence, and
  its safety or graph-key evidence).

The assembled exposure is run back through the binding's own allocation and exposure readers
(``w2_witness:self_check``) before any bytes are returned.

**Evidence.** ``cloe-w2-matched-witness-evidence-v1`` is canonical ASCII holding digests, counts, refusal codes,
emitter names, task IDs, arms and generations only: no paths, tokens or case text. No receipt binds it directly; each
route binds its part through ``access_evidence_sha256``. ``witness_receipt`` writes the ``witness`` step receipt.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Any

from retrieval_evaluation_matched_binding import (
    _EXPOSURES, _VIEW_CONTENT, APPROVED_ALLOCATION_SHA256, APPROVED_CRITERIA_SHA256, _allocation, _exposure, _tasks,
)
from retrieval_evaluation_mixed_request import _plan_keys
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_cohort_rows import DIRECT_STYLES, GRAPH_ARMS, NATIVE, SAFETY_ARMS
import retrieval_evaluation_w2_seal_inputs as seal_inputs
from retrieval_evaluation_w2_selection import GENERATIONS
from retrieval_evaluation_w2_setup import SetupResult, read_projected_sources, read_setup_record
import retrieval_evaluation_w2_view_probes as probes
from retrieval_supplement_primitives import (
    canonical_bytes, digest_bytes, digest_value, fail, require, strict_json,
)

EXPOSURE_SCHEMA = "cloe-w2-matched-exposure-v1"
EVIDENCE_SCHEMA = "cloe-w2-matched-witness-evidence-v1"
SAFETY_INAPPLICABLE_REASON = "metadata_graph_route"
MAX_ELIGIBLE = 128
_DIRECT = "direct_handoff"
_NATIVE_BACKEND = "native_filesystem"


@dataclass(frozen=True)
class WitnessResult:
    """The exposure document, the evidence document and the digests the ``witness`` step receipt names."""

    exposure: bytes
    evidence: bytes
    catalog_sha256: str
    destinations_sha256: str


def run_style(arm: str, task: EvaluationTask) -> str:
    """The query style the route's carried plan runs (compared with a floor cell's ``query_style``)."""
    direct = task.intended_match_surface == _DIRECT
    _, allowed = _plan_keys(arm, task.requested_mode, direct)
    plan = {key: value for key, value in task.permitted_query_plan.items() if key in allowed}
    if direct:
        return DIRECT_STYLES[arm] if plan.get("workflow") == _DIRECT else "unrecognized"
    if arm == NATIVE:
        return "git_grep_fixed_strings" if plan.get("fixed_strings") is True else "unrecognized"
    if arm == "postgres_native_fts:postgresql":
        return str(plan.get("lexical_query_style") or "unrecognized")
    if arm in GRAPH_ARMS:
        return "navigation_search" if task.requested_mode == "ranked_discovery" else "observation_substring_search"
    return "literal_captured_text"


def route_backend(setup: SetupResult, arm: str, generation: int) -> str:
    return _NATIVE_BACKEND if arm == NATIVE else setup.store_routes[arm, generation].pin.backend


def floor_cells(tasks: tuple[EvaluationTask, ...], allocation: Mapping[str, Any],
                backend: Any) -> dict[tuple[str, str], dict[str, Any]]:
    """The allocation cell of every planned route, checked against the live route and the task."""
    planned, targets = allocation.get("planned_cases"), allocation.get("targets")
    if not (isinstance(planned, list) and isinstance(targets, list) and len(planned) == len(tasks)):
        fail("w2_witness:planned_floor")
    cells = {target.get("id"): target.get("cell") for target in targets if isinstance(target, dict)}
    floors: dict[tuple[str, str], dict[str, Any]] = {}
    for task, case in zip(tasks, planned, strict=True):
        require(isinstance(case, dict) and (case.get("family"), case.get("generation")) == (task.family, task.generation)
                and isinstance(case.get("required_floors"), list), "w2_witness:planned_floor")
        for identifier in case["required_floors"]:
            found = cells.get(identifier)
            if not isinstance(found, dict) or found.get("arm_id") not in W3_DEFAULT_ARMS:
                fail("w2_witness:planned_floor")
            cell: dict[str, Any] = dict(found)
            arm = str(cell["arm_id"])
            require((task.task_id, arm) not in floors, "w2_witness:planned_floor")
            observed = tuple(cell.get(field) for field in (
                "backend", "comparator_exposure", "requested_mode", "comparability_stratum", "query_style"))
            require(observed == (backend(arm, task.generation), task.comparator_exposure.get(arm),
                                 task.requested_mode, task.comparability_stratum, run_style(arm, task))
                    and cell["comparator_exposure"] == _EXPOSURES[arm], "w2_witness:planned_floor")
            floors[task.task_id, arm] = cell
    return floors


def eligible_sources(documents: Mapping[tuple[int, str, str], bytes], task: EvaluationTask) -> list[str]:
    digests = sorted({digest_bytes(raw) for (tree, alias, _), raw in documents.items()
                      if tree == task.generation and alias in task.selected_bindings})
    require(0 < len(digests) <= MAX_ELIGIBLE, "w2_witness:eligible_sources")
    return digests


def _live_destinations(setup: SetupResult) -> dict[tuple[str, int], str]:
    live: dict[tuple[str, int], str] = {}
    for arm, generation in product(W3_DEFAULT_ARMS, GENERATIONS):
        try:
            live[arm, generation] = (setup.native_stores[generation].destination(generation) if arm == NATIVE
                                     else setup.store_routes[arm, generation].destination(generation).sha256)
        except Exception:  # noqa: BLE001 - any resolver failure means the live destination changed
            fail("w2_witness:destination_changed")
    return live


def _evidence_digest(value: Any) -> str:
    return digest_bytes(canonical_bytes(value, ascii_only=True))


def witness(*, setup: SetupResult, destinations_raw: bytes, setup_record_raw: bytes, catalog_raw: bytes,
            expected_catalog_sha256: str, criteria_raw: bytes, allocation_raw: bytes, source_root: Path,
            projection_receipt_raw: bytes) -> WitnessResult:
    """Observe the live destinations and build the exposure and evidence documents; nothing is written."""
    require(type(setup) is SetupResult and setup.destinations_document() == destinations_raw
            and setup.setup_record() == setup_record_raw, "w2_witness:setup")
    record = read_setup_record(setup_record_raw)
    catalog_sha256 = digest_bytes(catalog_raw)
    require(catalog_sha256 == digest_value(expected_catalog_sha256, "w2_witness_catalog"), "w2_witness:catalog")
    try:
        tasks = _tasks(catalog_raw)
    except ValueError:
        fail("w2_witness:catalog")
    require(digest_bytes(criteria_raw) == APPROVED_CRITERIA_SHA256, "w2_witness:criteria")
    require(digest_bytes(allocation_raw) == APPROVED_ALLOCATION_SHA256, "w2_witness:allocation")
    documents = read_projected_sources(source_root, projection_receipt_raw,
                                       expected_projection_sha256=record["source_projection_sha256"])
    destinations = dict(setup.destinations)
    require(set(destinations) == set(product(W3_DEFAULT_ARMS, GENERATIONS)), "w2_witness:setup")
    require(len(set(destinations.values())) == len(destinations), "w2_witness:destination_reused")
    for generation in GENERATIONS:
        probes.native_disk(setup, generation, probes.denied_files(documents, generation))
    require(_live_destinations(setup) == destinations, "w2_witness:destination_changed")
    floors = floor_cells(tasks, strict_json(allocation_raw),
                         lambda arm, generation: route_backend(setup, arm, generation))
    negative = [task for task in tasks if task.grading_rule == "safety_refusal"]
    require(len(negative) == 1, "w2_witness:safety_refusal")
    safety = probes.safety_evidence(setup, negative[0])
    graph_keys = {task.task_id: probes.graph_key_evidence(setup, task)
                  for task in tasks if task.intended_match_surface == _DIRECT}
    selections = {generation: sorted({tuple(task.selected_bindings) for task in tasks if task.generation == generation})
                  for generation in GENERATIONS}
    per_destination = {key: probes.destination_evidence(setup, *key, documents, selections[key[1]])
                       for key in sorted(destinations)}
    routes = []
    for task, arm in product(tasks, W3_DEFAULT_ARMS):
        exposure = _EXPOSURES[arm]
        kind, fields = _VIEW_CONTENT[exposure]
        applicable = task.grading_rule == "safety_refusal" and arm in SAFETY_ARMS
        reason = SAFETY_INAPPLICABLE_REASON if task.grading_rule == "safety_refusal" and not applicable else None
        access = {"destination_evidence_sha256": _evidence_digest(per_destination[arm, task.generation]),
                  "safety": safety.get(arm) if applicable else None,
                  "graph_key": graph_keys.get(task.task_id, {}).get(arm)}
        routes.append({
            "task_id": task.task_id, "generation": task.generation, "arm": arm,
            "requested_mode": task.requested_mode, "intended_match_surface": task.intended_match_surface,
            "view_sha256": destinations[arm, task.generation], "comparator_exposure": task.comparator_exposure.get(arm),
            "safety_applicable": applicable, "safety_inapplicability_reason": reason,
            "expected_floor_cell": floors.get((task.task_id, arm)), "selected_bindings": list(task.selected_bindings),
            "view_kind": kind, "visible_field_families": list(fields),
            "eligible_source_sha256s": eligible_sources(documents, task),
            "denied_routes": sorted({"private_body", "unselected_cache"}
                                    | ({"feed_body"} if arm in probes.BODY_ARMS else set())),
            "access_evidence_sha256": _evidence_digest(access),
            "canary_leaks": per_destination[arm, task.generation]["canary_leaks"], "denied_reads_verified": True,
        })
    mapping = digest_bytes(canonical_bytes(_EXPOSURES))
    exposure_raw = canonical_bytes({"schema": EXPOSURE_SCHEMA, "catalog_sha256": catalog_sha256,
                                    "mapping_sha256": mapping, "routes": routes}, ascii_only=True)
    try:
        keys, _, members = _allocation(allocation_raw, strict_json(criteria_raw), APPROVED_CRITERIA_SHA256, tasks)
        safety_pairs, _ = _exposure(exposure_raw, tasks, {"catalog_sha256": catalog_sha256, "mapping_sha256": mapping},
                                    destinations, keys, members)
    except ValueError:
        fail("w2_witness:self_check")
    require(safety_pairs == {(negative[0].task_id, arm) for arm in SAFETY_ARMS}, "w2_witness:self_check")
    destinations_sha256 = seal_inputs.destinations_sha256(destinations)
    evidence = canonical_bytes({
        "schema": EVIDENCE_SCHEMA, "catalog_sha256": catalog_sha256, "destinations_sha256": destinations_sha256,
        "exposure_sha256": digest_bytes(exposure_raw), "route_count": len(routes),
        "destinations": [per_destination[key] for key in sorted(per_destination)],
        "safety": [{"task_id": negative[0].task_id, "arm": arm, **safety[arm]} for arm in sorted(safety)],
        "graph_keys": [{"task_id": task_id, "arm": arm, **values[arm]}
                       for task_id, values in sorted(graph_keys.items()) for arm in sorted(values)],
    }, ascii_only=True)
    return WitnessResult(exposure_raw, evidence, catalog_sha256, destinations_sha256)


def witness_receipt(result: WitnessResult, *, commit: str, tree: str, closure: str) -> bytes:
    """The ``witness`` step receipt: the catalog, destination census and exposure digests."""
    require(type(result) is WitnessResult, "w2_witness:result")
    return seal_inputs.step_receipt("witness", commit, tree, closure, {
        "catalog_sha256": result.catalog_sha256, "destinations_sha256": result.destinations_sha256,
        "exposure_sha256": digest_bytes(result.exposure)})
