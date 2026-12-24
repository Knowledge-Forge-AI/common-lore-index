"""W2 stale controls over the six role routes (W2-BUILD-8; ADR 0237, ADR 0240 d. 7).

**When.** Step 6, after the admission is projected and before the rank grant is used, while the setup destinations
are live. ``run_stale_controls`` first emits the setup-cost receipt from the same inputs, so every admission,
binding, closure, schedule and member refusal passes through unchanged (``w2_setup_cost:*``), and the stale-control
receipt carries exactly that receipt's scope: the binding, the admission, the 216 ordered slot destinations and the
candidate closure.

**Own stores.** Advancing a live setup store would change its destination and role epoch, so the controls never
touch the setup stores. ``build_setup`` builds a mirror of the setup from the same projected sources under the
custodian's separate ``control_root`` and four separate, empty control databases. Before anything is created the
projection receipt must be the setup record's (``w2_stale:projection``), the control root must not equal, contain or
lie inside the setup work root or the source root (``w2_stale:control_root``), the control databases must not be
setup databases (``w2_stale:databases``), and every live role epoch must equal the setup's (``w2_stale:role_epoch``).
A mirror route must have the live route's arm, generation, store, backend and bindings, and its pin the live pin's
policy digest and snapshot vector (``w2_stale:control_role``). Its destination at generation ``g``, taken while it is
still current, is the route's stale pin.

**Control.** Per generation, one fixed generated marker file is written into the mirror's working copy under the
lexical store's first declared body alias, the three mirror stores publish again and the lexical generation is
rebuilt. The live accepted publication must then have moved past the stale pin's (``w2_stale:not_advanced``), and
its recorded generation must be an int strictly greater than the stale pin's (``w2_stale:generation_not_advanced``;
prompter ruling (b) of 2026-12-13, enforced here for the custody CLI since W2-BUILD-12). A
fixed generated ``captured_text`` request, decoded through the mixed request wire contract, goes to the product
adapter with the stale authority: the captured projection built for the stale pin with the live accepted reference,
or FTS with the stale pin's accepted reference. ``MixedStoreRoute.execute`` cannot be used, because resolving its
destination revalidates the pin and refuses before any adapter runs.

**Outcome.** Keyed on the envelope's ``capability_state``: ``stale`` is ``refused``; ``available`` or ``partial`` is
``silent_acceptance``; any other state, or a ``ValueError`` from the adapter, is ``unmeasured``. Other exceptions
propagate. ``outcome_sha256`` digests the execution state and envelope (or the error type); only the digest is kept.

**Receipt.** ``stale_controls_document`` recomputes every live role epoch against the setup-cost receipt (so the
setup cannot have moved during the controls), requires the six-route census, the outcome mapping, and stale pins
that are pairwise distinct and none of the 12 accepted destinations (``w2_stale:stale_pin_reused``). It returns
``cloe-w2-matched-stale-controls-v1`` in canonical ASCII with exactly the keys acceptance's ``_controls`` reads. It
names no path. The control root and databases are left for the custodian to retain and tear down.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import product
import os
from pathlib import Path
from typing import Any

from common_lore_index.ops.config_local import LocalSqliteConfig, load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.retrieval.publication_binding import AcceptedPublicationReference
from common_lore_index.retrieval.query_contracts import CapabilityState, QueryEnvelope
from retrieval_evaluation_fts import execute_postgres_native_fts_task
from retrieval_evaluation_mixed_policy import MIXED_V1_GRAPH_ID
from retrieval_evaluation_mixed_request import SCHEMA as REQUEST_SCHEMA
from retrieval_evaluation_mixed_request import MixedExecutionRequest, decode_mixed_execution_request
from retrieval_evaluation_mixed_store_destination import MixedStoreDestination
from retrieval_evaluation_mixed_store_route import MixedStoreRoute
from retrieval_evaluation_reference import execute_projection_reference_task
from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES, write_exclusive
from retrieval_evaluation_w2_selection import GENERATIONS
import retrieval_evaluation_w2_setup as setup
from retrieval_evaluation_w2_store_roles import ROLE_ROUTES, build_lexical, live_role_epoch, publish, route_role
from retrieval_supplement_primitives import (
    canonical_bytes, check_keys, digest_bytes, fail, is_digest, require, strict_json,
)
from w5_study_publication_reader_core import read_postgres_accepted_publication, read_sqlite_accepted_publication

STALE_SCHEMA = "cloe-w2-matched-stale-controls-v1"
OUTCOME_SCHEMA = "cloe-w2-matched-stale-outcome-v1"
OUTCOMES: dict[str, str | None] = {"refused": "stale", "silent_acceptance": "available", "unmeasured": None}
ROUTE_KEYS: tuple[tuple[str, int], ...] = tuple(product(ROLE_ROUTES, GENERATIONS))
SCOPE: tuple[str, ...] = ("binding_sha256", "admission_sha256", "destinations_sha256", "candidate_closure_digests")
COST_FIELDS: tuple[str, ...] = ("schema", *SCOPE, "measurements", "role_epochs")
ROUTE_FIELDS: tuple[str, ...] = ("arm", "generation", "outcome", "accepted_destination_sha256", "stale_pin_sha256",
                                 "role_epoch_sha256", "outcome_sha256", "expected_capability", "observed_capability")
PROBE_QUERY = "w2 stale control"
MARKER_NAME = "w2-stale-control-marker.txt"
MARKER_BYTES = b"w2 stale control marker: generated advancement, no case text\n"
_FTS = "postgres_native_fts:postgresql"
_BODY_ALIASES = ("core", "companion")


@dataclass(frozen=True, slots=True)
class StaleObservation:
    """One route's control: its stale pin and the classified, digested product outcome."""

    arm: str
    generation: int
    stale_pin_sha256: str
    outcome: str
    observed_capability: str | None
    outcome_sha256: str


def classify(envelope: QueryEnvelope | None) -> tuple[str, str | None]:
    """The outcome and observed capability of one control, keyed on the envelope's capability state."""
    state = None if envelope is None else envelope.capability_state
    if state == CapabilityState.STALE:
        return "refused", "stale"
    if state in (CapabilityState.AVAILABLE, CapabilityState.PARTIAL):
        return "silent_acceptance", "available"
    return "unmeasured", None


def outcome_sha256(arm: str, generation: int, stale_pin_sha256: str, execution_state: str | None,
                   observed: Mapping[str, Any]) -> str:
    """The digest of one control's canonical ASCII outcome; the outcome itself is not retained."""
    return digest_bytes(canonical_bytes({
        "schema": OUTCOME_SCHEMA, "arm": arm, "generation": generation, "stale_pin_sha256": stale_pin_sha256,
        "execution_state": execution_state, "envelope": dict(observed),
    }, ascii_only=True))


def probe_request(arm: str, generation: int, alias: str, destination_sha256: str) -> MixedExecutionRequest:
    """The fixed generated control request, decoded through the mixed request wire contract; it holds no case text."""
    raw = canonical_bytes({
        "schema": REQUEST_SCHEMA, "task_id": f"w2-stale-control-{generation}", "arm": arm, "repetition": 1,
        "graph_id": MIXED_V1_GRAPH_ID, "generation": generation, "selected_bindings": [alias],
        "source_path_prefix": None, "requested_mode": "literal_captured_text",
        "intended_match_surface": "captured_text", "question": "W2 stale control probe",
        "query_plan": {"query": PROBE_QUERY, "limit": 10}, "destination": {"publication_sha256": destination_sha256},
    })
    return decode_mixed_execution_request(raw, expected_sha256=digest_bytes(raw), destination_sha256=destination_sha256)


def read_setup_cost(raw: bytes) -> dict[str, Any]:
    """The setup-cost receipt's fields: exact keys, schema and canonical ASCII."""
    cost = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES), COST_FIELDS, "w2_stale:setup_cost")
    require(cost["schema"] == setup.SETUP_COST_SCHEMA and raw == canonical_bytes(cost, ascii_only=True)
            and type(cost["role_epochs"]) is dict, "w2_stale:setup_cost")
    return cost


def check_role_epochs(reopened: setup.SetupResult, epochs: Mapping[str, object]) -> None:
    """Every live role epoch, recomputed from the live setup route, equals the setup's."""
    for arm, generation in ROUTE_KEYS:
        try:
            live = live_role_epoch(reopened.store_routes[arm, generation], generation)
        except (KeyError, ValueError):
            fail("w2_stale:role_epoch")
        require(is_digest(live) and live == epochs.get(f"{arm}/{generation}"), "w2_stale:role_epoch")


def stale_controls_document(*, setup_cost_raw: bytes, reopened: setup.SetupResult,
                            observations: Sequence[StaleObservation]) -> bytes:
    """``cloe-w2-matched-stale-controls-v1`` for the six observed controls, scoped by the setup-cost receipt."""
    cost = read_setup_cost(setup_cost_raw)
    check_role_epochs(reopened, cost["role_epochs"])
    require(all(type(item) is StaleObservation for item in observations)
            and len(observations) == len(ROUTE_KEYS)
            and {(item.arm, item.generation) for item in observations} == set(ROUTE_KEYS), "w2_stale:census")
    by_key = {(item.arm, item.generation): item for item in observations}
    accepted = set(reopened.destinations.values())
    pins = [item.stale_pin_sha256 for item in observations]
    require(all(is_digest(pin) for pin in pins) and len(set(pins)) == len(pins) and not set(pins) & accepted,
            "w2_stale:stale_pin_reused")
    routes = []
    for arm, generation in ROUTE_KEYS:
        item = by_key[arm, generation]
        require(item.outcome in OUTCOMES and item.observed_capability == OUTCOMES[item.outcome]
                and is_digest(item.outcome_sha256), "w2_stale:outcome")
        routes.append({
            "arm": arm, "generation": generation, "outcome": item.outcome,
            "accepted_destination_sha256": reopened.destinations[arm, generation],
            "stale_pin_sha256": item.stale_pin_sha256,
            "role_epoch_sha256": cost["role_epochs"][f"{arm}/{generation}"],
            "outcome_sha256": item.outcome_sha256, "expected_capability": "stale",
            "observed_capability": item.observed_capability,
        })
    return canonical_bytes({"schema": STALE_SCHEMA, **{name: cost[name] for name in SCOPE}, "routes": routes},
                           ascii_only=True)


def _overlaps(first: Path, second: Path) -> bool:
    return first == second or first.is_relative_to(second) or second.is_relative_to(first)


def _setup_root(reopened: setup.SetupResult) -> Path:
    roots = {Path(route.home).parent.parent for route in reopened.store_routes.values()}
    require(len(roots) == 1, "w2_stale:control_root")
    return roots.pop()


def _prechecks(*, reopened: setup.SetupResult, record: Mapping[str, Any], cost: Mapping[str, Any],
               source_root: Path, projection_receipt_raw: bytes, control_root: Path,
               control_postgres: setup.SetupPostgres) -> None:
    require(type(projection_receipt_raw) is bytes
            and digest_bytes(projection_receipt_raw) == record["source_projection_sha256"], "w2_stale:projection")
    require(isinstance(control_root, Path) and control_root.is_absolute()
            and os.path.realpath(control_root) == str(control_root) and isinstance(source_root, Path)
            and not _overlaps(control_root, _setup_root(reopened)) and not _overlaps(control_root, source_root),
            "w2_stale:control_root")
    require(type(control_postgres) is setup.SetupPostgres, "w2_stale:databases")
    try:
        used = {route_role(reopened.store_routes[key], key[1]).database for key in ROUTE_KEYS}
    except (KeyError, ValueError):
        fail("w2_stale:databases")
    require(not used & set(control_postgres.databases.values()), "w2_stale:databases")
    check_role_epochs(reopened, cost["role_epochs"])


def _check_mirror(live: MixedStoreRoute, own: MixedStoreRoute, generation: int) -> None:
    expected, actual = route_role(live, generation), route_role(own, generation)
    require((actual.arm, actual.generation, actual.store, actual.backend, actual.admitted_bindings,
             actual.denied_bindings) == (expected.arm, expected.generation, expected.store, expected.backend,
                                         expected.admitted_bindings, expected.denied_bindings)
            and own.pin.policy_digest == live.pin.policy_digest
            and own.pin.snapshot_vector == live.pin.snapshot_vector, "w2_stale:control_role")


def _live_reference(route: MixedStoreRoute) -> AcceptedPublicationReference:
    config = load_graph_registry_config_home(route.home)
    if isinstance(config, LocalSqliteConfig):
        return read_sqlite_accepted_publication(config, MIXED_V1_GRAPH_ID)[0]
    if not isinstance(config, OpsConfig):
        fail("w2_stale:backend")
    return read_postgres_accepted_publication(config, MIXED_V1_GRAPH_ID, psql_command=route.psql_command)[0]


def _advance(mirror: setup.SetupResult, generation: int, alias: str, psql_command: str) -> None:
    lexical = mirror.store_routes[_FTS, generation]
    write_exclusive(Path(lexical.home).parent / "source" / alias / MARKER_NAME, MARKER_BYTES)
    for arm in ROLE_ROUTES:
        publish(mirror.store_routes[arm, generation].home, psql_command=psql_command)
    build_lexical(lexical.home)


def _probe(route: MixedStoreRoute, stale: MixedStoreDestination, request: MixedExecutionRequest,
           live: AcceptedPublicationReference) -> tuple[QueryEnvelope | None, str]:
    """Give the request to the product adapter with the stale authority; return the envelope and outcome digest."""
    pin, projection = stale.sha256, route.projection
    if (projection is None) != (route.arm == _FTS):
        fail("w2_stale:projection_route")
    try:
        if projection is None:
            state, envelope, _, _ = execute_postgres_native_fts_task(
                request, route.home, expected_publication=stale.accepted_reference, expected_lexical_generation_id=None)
        else:
            state, envelope, _, _ = execute_projection_reference_task(request, projection, current_accepted=live)
    except ValueError as error:
        return None, outcome_sha256(route.arm, request.generation, pin, None, {"error": type(error).__name__})
    return envelope, outcome_sha256(route.arm, request.generation, pin, state.value, envelope.to_dict())


def run_stale_controls(*, reopened: setup.SetupResult, setup_record_raw: bytes, destinations_raw: bytes,
                       binding_sha256: str, admission_sha256: object, declaration_raw: bytes, schedule_raw: bytes,
                       members: Sequence[tuple[str, bytes]], source_root: Path, projection_receipt_raw: bytes,
                       control_root: Path, control_postgres: setup.SetupPostgres) -> bytes:
    """Run the six stale controls on stores of this step's own and return the stale-control receipt."""
    cost_raw = setup.setup_cost_receipt(
        reopened=reopened, setup_record_raw=setup_record_raw, destinations_raw=destinations_raw,
        binding_sha256=binding_sha256, admission_sha256=admission_sha256, declaration_raw=declaration_raw,
        schedule_raw=schedule_raw, members=members)
    cost = read_setup_cost(cost_raw)
    record = setup.read_setup_record(setup_record_raw)
    _prechecks(reopened=reopened, record=record, cost=cost, source_root=source_root,
               projection_receipt_raw=projection_receipt_raw, control_root=control_root,
               control_postgres=control_postgres)
    mirror = setup.build_setup(source_root=source_root, projection_receipt_raw=projection_receipt_raw,
                               expected_projection_sha256=record["source_projection_sha256"], work_root=control_root,
                               postgres=control_postgres)
    stale: dict[tuple[str, int], MixedStoreDestination] = {}
    for arm, generation in ROUTE_KEYS:
        own = mirror.store_routes[arm, generation]
        _check_mirror(reopened.store_routes[arm, generation], own, generation)
        stale[arm, generation] = own.destination(generation)
        require(stale[arm, generation].sha256 == mirror.destinations[arm, generation], "w2_stale:control_role")
    observations = []
    for generation in GENERATIONS:
        admitted = route_role(mirror.store_routes[_FTS, generation], generation).admitted_bindings
        alias = next(name for name in _BODY_ALIASES if name in admitted)
        _advance(mirror, generation, alias, control_postgres.psql_command)
        for arm in ROLE_ROUTES:
            route, pin = mirror.store_routes[arm, generation], stale[arm, generation]
            live = _live_reference(route)
            require(not pin.accepted_reference.matches_current(live), "w2_stale:not_advanced")
            before, after = pin.accepted_reference.accepted_generation, live.accepted_generation
            require(type(before) is int and type(after) is int and after > before, "w2_stale:generation_not_advanced")
            envelope, digest = _probe(route, pin, probe_request(arm, generation, alias, pin.sha256), live)
            outcome, observed = classify(envelope)
            observations.append(StaleObservation(arm, generation, pin.sha256, outcome, observed, digest))
    return stale_controls_document(setup_cost_raw=cost_raw, reopened=reopened, observations=observations)
