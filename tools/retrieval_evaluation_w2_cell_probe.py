"""W2 cell probe: the nonce, request substitution, observed cells and cell status over 72 routes (W2-RERUN-1).

This module carries part 4 of custody step 4b (``cells``) in ADR 0241 and the W2 rerun spec ("Step 4b"). Steps 1
and 2 (the approvals, ``open_setup`` and recomputing the destinations) and the record, attribution and exclusions
(steps 5 and 6) are assembled by W2-RERUN-3 and W2-RERUN-5. ``probe_routes`` writes and prints nothing.

**Nonce.** ``cell_nonce`` is ``w2cell`` followed by the first 24 lowercase hex characters of
``SHA-256(catalog_sha256 + "\\n" + destinations_sha256)``, where both inputs are the ``sha256:``-prefixed digest
strings, ASCII-encoded. If it occurs in any projected source file, alias or relative path, or in the catalog, the
probe refuses (``w2_cell_feasibility:nonce``) before any request is built.

**Requests.** Each route's request comes from the rank's own builder: ``project_mixed_tasks`` over the catalog
tasks, decoded with ``decode_mixed_execution_request`` (repetition 1). On a non-direct task, ``nonce_task`` first
replaces ``query``, ``graph_query`` and every ``patterns`` entry with the nonce, keeping every other plan key. A
direct-handoff task is unchanged, and its routes are probed by locator (``direct_locator``).

**Probe.** Every route runs through the witness's unwrapped live seam, ``view_probes._execute``, inside this
module's own guard: an adapter exception refuses ``w2_cell_feasibility:probe`` (never ``w2_witness:probe``). So
does a result that is not an ``(ExecutionState, QueryEnvelope)`` pair, a non-direct probe with any hit, or an
envelope that fails validation. On a direct route the hits are dropped before anything else reads the envelope.

**Cell.** ``observed_cell`` is ``upgrade_slot_to_v2`` over the one-field slot dict
``{"comparability_stratum": task.comparability_stratum}`` and the original catalog task, with ``backend`` derived
as ``matched_quality`` derives it and ``comparator_exposure`` the route's label in the approved exposure document,
cut to the nine ``CELL_FIELDS``. ``cell_status`` mirrors ``matched_quality``: a planned membership is
``not_completed`` unless its execution state is ``completed``, otherwise ``pinned_match`` or ``pinned_mismatch``
by ``cell_key``; an unplanned route is ``unplanned_floor_hit`` when its cell is any floor cell, whatever its state,
otherwise ``unplanned_clear``.

**Rows.** ``probe_routes`` returns one row per route in ``product(tasks, W3_DEFAULT_ARMS)`` order with exactly
``ROUTE_FIELDS``: identities, enumerations and the observed cell only, never a query, path or case text.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
import hashlib
from itertools import product
from typing import Any

from common_lore_index.retrieval.query_contracts import QueryEnvelope
from retrieval_evaluation_accounting import ExecutionState
from retrieval_evaluation_matched_binding import (
    _EXPOSURES, CELL_FIELDS, _allocation, _exposure, _tasks, cell_key,
)
from retrieval_evaluation_mixed_request import MixedExecutionRequest, decode_mixed_execution_request
from retrieval_evaluation_mixed_request_projection import project_mixed_tasks
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_slots_v2 import upgrade_slot_to_v2
import retrieval_evaluation_w2_seal_inputs as seal_inputs
from retrieval_evaluation_w2_setup import SetupResult
import retrieval_evaluation_w2_view_probes as probes
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, fail, require, strict_json

NONCE_PREFIX = "w2cell"
NONCE_HEX = 24
PROBE_NONCE = "nonce"
PROBE_DIRECT = "direct_locator"
PROBE_ATTEMPT = "w2-cell-probe"
CELL_STATUSES: tuple[str, ...] = (
    "pinned_match", "pinned_mismatch", "not_completed", "unplanned_clear", "unplanned_floor_hit",
)
ROUTE_FIELDS: tuple[str, ...] = (
    "task_id", "arm", "generation", "planned_floor", "probe", "execution_state", "observed_cell", "cell_status",
)
_DIRECT = "direct_handoff"
_NATIVE = "native_tools_baseline"
_PROBE = "w2_cell_feasibility:probe"
Documents = Mapping[tuple[int, str, str], bytes]


@dataclass(frozen=True)
class CellProbe:
    """The nonce digest, the digests it was derived from, and the 72 route rows."""

    catalog_sha256: str
    destinations_sha256: str
    nonce_sha256: str
    routes: tuple[dict[str, Any], ...]


def cell_nonce(catalog_sha256: str, destinations_sha256: str) -> str:
    """``w2cell`` and the first 24 hex characters of ``SHA-256(catalog_sha256 + "\\n" + destinations_sha256)``."""
    seed = f"{catalog_sha256}\n{destinations_sha256}".encode("ascii")
    return NONCE_PREFIX + hashlib.sha256(seed).hexdigest()[:NONCE_HEX]


def nonce_sha256(nonce: str) -> str:
    return digest_bytes(nonce.encode("ascii"))


def require_nonce_absent(nonce: str, documents: Documents, catalog_raw: bytes) -> None:
    """The nonce occurs in no projected source file, alias or relative path, and not in the catalog."""
    token = nonce.encode("ascii")
    require(token not in catalog_raw and all(token not in raw and nonce not in alias and nonce not in relative
                                              for (_, alias, relative), raw in documents.items()),
            "w2_cell_feasibility:nonce")


def is_direct(task: EvaluationTask) -> bool:
    return task.intended_match_surface == _DIRECT


def nonce_task(task: EvaluationTask, nonce: str) -> EvaluationTask:
    """The task with ``query``, ``graph_query`` and every ``patterns`` entry replaced by the nonce; direct tasks
    are returned unchanged."""
    if is_direct(task):
        return task
    plan = dict(task.permitted_query_plan)
    for key in ("query", "graph_query"):
        if key in plan:
            plan[key] = nonce
    if "patterns" in plan:
        plan["patterns"] = [nonce] * len(plan["patterns"])
    return EvaluationTask.from_mapping({**task.to_dict(), "permitted_query_plan": plan})


def route_requests(tasks: tuple[EvaluationTask, ...],
                   destinations: Mapping[tuple[str, int], str]) -> dict[tuple[str, str], MixedExecutionRequest]:
    """Each route's repetition-1 request, built and decoded by the rank's own request builder."""
    projection = project_mixed_tasks(tasks, expected_cases=tuple((task.task_id, task.generation) for task in tasks),
                                     attempt_id=PROBE_ATTEMPT, destination_digests=destinations)
    requests: dict[tuple[str, str], MixedExecutionRequest] = {}
    for (_, raw), destination in zip(projection.members, projection.destinations, strict=True):
        if strict_json(raw)["repetition"] == 1:
            request = decode_mixed_execution_request(raw, expected_sha256=digest_bytes(raw),
                                                     destination_sha256=destination)
            requests[request.task_id, request.arm] = request
    return requests


def matched_backend(arm: str) -> str:
    """The cell backend, derived exactly as ``matched_quality`` derives it."""
    return "native_filesystem" if arm == _NATIVE else arm.split(":")[-1]


def observe(setup: SetupResult, request: MixedExecutionRequest, *, direct: bool) -> tuple[ExecutionState, dict[str, Any]]:
    """Run one request through the live seam; a direct route's hits are dropped unread."""
    try:
        state, envelope = probes._execute(setup, request)
    except Exception:  # any adapter failure is a bounded step 4b refusal
        fail(_PROBE)
    require(isinstance(state, ExecutionState) and isinstance(envelope, QueryEnvelope), _PROBE)
    if direct:
        # A plain envelope rebuilt from every field but ``hits`` (``dataclasses.replace`` would keep a subclass).
        envelope = QueryEnvelope(**{item.name: getattr(envelope, item.name)
                                    for item in fields(QueryEnvelope) if item.name != "hits"})
    else:
        require(type(envelope.hits) is tuple and not envelope.hits, _PROBE)
    try:
        return state, envelope.to_dict()
    except (AttributeError, TypeError, ValueError):
        fail(_PROBE)


def observed_cell(task: EvaluationTask, arm: str, label: str, envelope: Mapping[str, Any]) -> dict[str, Any]:
    """The nine cell fields of the route, from the one-field slot dict and the original catalog task."""
    try:
        upgraded = upgrade_slot_to_v2({"comparability_stratum": task.comparability_stratum}, task, arm_id=arm,
                                      backend=matched_backend(arm), comparator_exposure=label, envelope_dict=envelope)
    except ValueError:
        fail(_PROBE)
    return {field: upgraded[field] for field in CELL_FIELDS}


def cell_status(cell: Mapping[str, Any], state: ExecutionState, planned_key: bytes | None,
                floor_keys: Mapping[bytes, str]) -> str:
    """Classify one observed cell as ``matched_quality`` would count it."""
    key = cell_key(cell)
    if planned_key is None:
        return "unplanned_floor_hit" if key in floor_keys else "unplanned_clear"
    if state != ExecutionState.COMPLETED:
        return "not_completed"
    return "pinned_match" if key == planned_key else "pinned_mismatch"


def probe_route(setup: SetupResult, task: EvaluationTask, arm: str, request: MixedExecutionRequest, *, label: str,
                planned_floor: str | None, planned_key: bytes | None, floor_keys: Mapping[bytes, str]) -> dict[str, Any]:
    """One route row (``ROUTE_FIELDS``)."""
    direct = is_direct(task)
    require((request.task_id, request.arm, request.generation) == (task.task_id, arm, task.generation), _PROBE)
    state, envelope = observe(setup, request, direct=direct)
    cell = observed_cell(task, arm, label, envelope)
    return {"task_id": task.task_id, "arm": arm, "generation": task.generation, "planned_floor": planned_floor,
            "probe": PROBE_DIRECT if direct else PROBE_NONCE, "execution_state": state.value,
            "observed_cell": cell, "cell_status": cell_status(cell, state, planned_key, floor_keys)}


def probe_routes(*, setup: SetupResult, catalog_raw: bytes, allocation_raw: bytes, criteria_raw: bytes,
                 exposure_raw: bytes, documents: Documents) -> CellProbe:
    """Probe every route with the nonce and classify its observed cell; nothing is written."""
    catalog_sha256 = digest_bytes(catalog_raw)
    destinations = dict(setup.destinations)
    destinations_sha256 = seal_inputs.destinations_sha256(destinations)
    nonce = cell_nonce(catalog_sha256, destinations_sha256)
    require_nonce_absent(nonce, documents, catalog_raw)
    tasks = _tasks(catalog_raw)
    keys, _, members = _allocation(allocation_raw, strict_json(criteria_raw), digest_bytes(criteria_raw), tasks)
    _, labels = _exposure(exposure_raw, tasks, {"catalog_sha256": catalog_sha256,
                                                "mapping_sha256": digest_bytes(canonical_bytes(_EXPOSURES))},
                          destinations, keys, members)
    planned = {identifier: key for key, identifier in keys.items()}
    requests = route_requests(tuple(nonce_task(task, nonce) for task in tasks), destinations)
    rows = []
    for task, arm in product(tasks, W3_DEFAULT_ARMS):
        floor = members.get((task.task_id, arm))
        rows.append(probe_route(setup, task, arm, requests[task.task_id, arm], label=labels[task.task_id, arm].label,
                                planned_floor=floor, planned_key=None if floor is None else planned[floor],
                                floor_keys=keys))
    require(len(rows) == 72 and sum(row["planned_floor"] is not None for row in rows) == len(members),
            _PROBE)
    return CellProbe(catalog_sha256, destinations_sha256, nonce_sha256(nonce), tuple(rows))
