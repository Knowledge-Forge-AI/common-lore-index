"""W2 setup stores, their verified pins, store roles and role epochs (W2 successor build spec, W2-BUILD-6).

**Stores.** Each generation has three stores, each with its own mixed-v1 home and database:

- ``sqlite_graph``: SQLite Local, all four aliases;
- ``postgres_graph``: PostgreSQL, all four aliases;
- ``postgres_lexical``: PostgreSQL, ``core`` and ``companion`` only, with one published ``cloe_lexical`` generation
  over both. This is the calibration harness's lexical store layout.

The two graph baselines and the two captured-projection arms use the graph stores; FTS uses the lexical store;
native uses a view materialized from the ``postgres_graph`` publication over all four aliases. Every pin is verified
under ``build_mixed_v1_projection_policy()`` against the store's live accepted publication, through tools-side
readers only (no test support).

**Declared aliases.** Product capture refuses an empty binding folder, so a store declares only the aliases that
have files in its generation: a graph store at most all four, the lexical store at most ``core`` and ``companion``,
and every store at least one of those two.

**Boundary.** A pin admits exactly the store's declared aliases other than ``mailbox`` and denies exactly
``mailbox`` (private binding privacy), whether or not it is declared. A native view excludes exactly the declared
``feeds`` and ``mailbox`` bindings as bodies; it holds ``core`` and ``companion`` bodies, ``feeds`` extracted metadata
only, and no ``mailbox`` path. Anything else refuses (``w2_store_roles:boundary``,
``w2_store_roles:view_boundary``).

**Store role.** A route's read authority: arm, generation, store kind, backend, login (the configured PostgreSQL
user, or null for SQLite), database (null for SQLite), ``config_sha256`` over the home's configuration files, and
the admitted and denied aliases. It never holds a password. No new login is created here; disposable rank roles
belong to W2-BUILD-10.

**Role epoch.** ``cloe-w2-matched-store-role-epoch-v1`` is the digest of the canonical ASCII ``{schema, role,
destination_sha256}``. The destination digest covers the route's publication pin, its projection anchor and its
lexical authority, so the epoch changes when the role, the configuration or the accepted publication changes.
``live_role_epoch`` recomputes it from a live route. Role epochs exist for the three arms the stale-control census
covers (``ROLE_ROUTES``) in both generations.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
import hashlib
import os
from pathlib import Path
from typing import Any

from common_lore_index.ops.config_local import LocalSqliteConfig, load_graph_registry_config_home, local_graph_binding
from common_lore_index.ops.config_records import OpsConfig, OpsGraphConfig
from common_lore_index.ops.lexical_service import build_graph_lexical_generation
from common_lore_index.ops.local_refresh import initialize_local_graph, refresh_local_graph
from common_lore_index.ops.local_state_layout import attempts_namespace
from common_lore_index.ops.portable_refresh import execute_portable_refresh, portable_attempts_parent
from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from common_lore_index.retrieval.publication_binding import AcceptedPublicationReference, ProjectionInputs
from common_lore_index.retrieval.query_contracts import MatchSurface
from common_lore_index.storage.main import apply_migrations
from common_lore_index.storage.publication import RunPublicationReceipt
from retrieval_body_study_files import read_member
from retrieval_evaluation_mixed_native_destination import resolve_mixed_native_destination
from retrieval_evaluation_mixed_policy import (
    MIXED_V1_ALIAS_BY_BINDING_ID,
    MIXED_V1_BINDING_IDS,
    MIXED_V1_BINDINGS,
    MIXED_V1_BODY_BINDINGS,
    MIXED_V1_GRAPH_ID,
)
from retrieval_evaluation_mixed_store_route import MixedStoreRoute
from retrieval_evaluation_views import (
    MaterializedNativeView,
    build_native_materialization_witness,
    materialize_native_search_view,
)
from retrieval_semantic_provenance import (
    AcceptedStoreReadback,
    VerifiedPublicationPin,
    verify_publication_provenance_from_adapter,
)
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_value, fail, is_digest, require
from w5_study_publication_reader_core import (
    PublishedCorpusState,
    _load_and_validate_retained_attempt,
    read_postgres_accepted_publication,
    read_postgres_matched_accepted_publication,
    read_sqlite_accepted_publication,
)

ROLE_EPOCH_SCHEMA = "cloe-w2-matched-store-role-epoch-v1"
STORE_KINDS: tuple[str, ...] = ("sqlite_graph", "postgres_graph", "postgres_lexical")
STORE_ALIASES: dict[str, tuple[str, ...]] = {
    "sqlite_graph": MIXED_V1_BINDINGS, "postgres_graph": MIXED_V1_BINDINGS, "postgres_lexical": MIXED_V1_BODY_BINDINGS,
}
ROLE_ROUTES: dict[str, str] = {
    "captured_projection_reference:sqlite": "sqlite_graph",
    "captured_projection_reference:postgresql": "postgres_graph",
    "postgres_native_fts:postgresql": "postgres_lexical",
}
STORE_ARMS: dict[str, str] = {
    "current_graph_baseline:sqlite": "sqlite_graph",
    "current_graph_baseline:postgresql": "postgres_graph",
    **ROLE_ROUTES,
}
DENIED: tuple[str, ...] = ("mailbox",)
MAX_CONFIG_BYTES = 256 * 1024


def _graph(config: OpsConfig | LocalSqliteConfig) -> OpsGraphConfig:
    graphs = [graph for graph in config.graphs if graph.id == MIXED_V1_GRAPH_ID]
    require(len(graphs) == 1, "w2_store_roles:graph")
    return graphs[0]


def _config(home: Path) -> OpsConfig | LocalSqliteConfig:
    config = load_graph_registry_config_home(home)
    require(isinstance(config, (OpsConfig, LocalSqliteConfig)), "w2_store_roles:backend")
    return config


def publish(home: Path, *, psql_command: str) -> None:
    """Publish the home's mixed-v1 graph once through the maintained refresh."""
    config = _config(home)
    graph = _graph(config)
    if isinstance(config, LocalSqliteConfig):
        initialize_local_graph(config, MIXED_V1_GRAPH_ID)
        refresh_local_graph(config, MIXED_V1_GRAPH_ID)
    else:
        database = graph.database or config.postgres.database
        apply_migrations(None, config.postgres.psql_args_for_database(database), psql_command=psql_command)
        execute_portable_refresh(config, graph, database, authority=None)


def declared_aliases(config: OpsConfig | LocalSqliteConfig) -> tuple[str, ...]:
    """The aliases the home declares, sorted; every binding must be a mixed-v1 binding."""
    bindings = [binding.binding_id for binding in _graph(config).effective_source_bindings]
    require(len(set(bindings)) == len(bindings), "w2_store_roles:declared_bindings")
    return _aliases(bindings)


def build_lexical(home: Path) -> int:
    """Publish one lexical generation over the declared body aliases; return its aggregate input bytes."""
    config = _config(home)
    if not isinstance(config, OpsConfig):
        fail("w2_store_roles:backend")
    outcome = build_graph_lexical_generation(
        config, MIXED_V1_GRAPH_ID,
        selected_binding_ids=tuple(MIXED_V1_BINDING_IDS[alias] for alias in declared_aliases(config)),
        authorize_body=True,
    )
    require(outcome.result == "published" and type(outcome.aggregate_input_bytes) is int
            and outcome.aggregate_input_bytes >= 1, "w2_store_roles:lexical_build")
    return outcome.aggregate_input_bytes


def load_state(home: Path, *, psql_command: str, policy: BodyProjectionPolicy) -> PublishedCorpusState:
    """The home's current accepted publication and its verified retained portable attempt."""
    config = _config(home)
    accepted: AcceptedPublicationReference
    receipt: RunPublicationReceipt
    if isinstance(config, LocalSqliteConfig):
        accepted, receipt = read_sqlite_accepted_publication(config, MIXED_V1_GRAPH_ID)
        parent, backend = portable_attempts_parent(config, attempts_namespace(MIXED_V1_GRAPH_ID)), "sqlite"
    else:
        accepted, receipt = read_postgres_accepted_publication(config, MIXED_V1_GRAPH_ID, psql_command=psql_command)
        parent, backend = portable_attempts_parent(config, None), "postgresql"
    root = parent / hashlib.sha256(f"{receipt.attempt.job_id}\0{receipt.attempt.attempt}".encode()).hexdigest()
    store, manifest, manifest_ref, extraction, receipt_ref, bundle, bundle_ref = (
        _load_and_validate_retained_attempt(root, receipt, MIXED_V1_GRAPH_ID)
    )
    return PublishedCorpusState(
        backend=backend, graph_id=MIXED_V1_GRAPH_ID, home_root=home, attempt_root=root, accepted_reference=accepted,
        receipt=receipt, extraction_receipt=extraction, manifest=manifest, manifest_reference=manifest_ref,
        bundle=bundle, bundle_reference=bundle_ref, receipt_reference=receipt_ref, store=store, policy=policy,
    )


def _sqlite_mapping(accepted: AcceptedPublicationReference, receipt: RunPublicationReceipt) -> dict[str, object]:
    portable = receipt.portable
    if portable is None or accepted.accepted_generation is None:
        fail("w2_store_roles:sqlite_publication")
    return {
        "run_id": accepted.run_id, "generation": accepted.accepted_generation,
        "job_id": str(receipt.attempt.job_id), "attempt": int(receipt.attempt.attempt),
        "publication_bundle_id": portable.publication_bundle_id,
        "snapshot_manifest_id": portable.snapshot_manifest_id,
        "extraction_receipt_id": portable.extraction_receipt_id, "graph_candidate_id": portable.candidate_id,
        "snapshot_vector": [list(item) for item in portable.snapshot_vector],
        "source_generation": str(receipt.generations.source_generation),
        "config_generation": str(receipt.generations.config_generation),
        "extractor_generation": str(receipt.generations.extractor_generation),
        "canonicalizer_generation": str(receipt.generations.canonicalizer_generation),
    }


def _check_declared(config: OpsConfig | LocalSqliteConfig, policy: BodyProjectionPolicy) -> None:
    graph = _graph(config)
    declared = {binding.binding_id: binding for binding in graph.effective_source_bindings}
    require(set(declared) <= set(policy.bindings)
            and all(policy.bindings[key].resolved_binding_privacy == binding.privacy
                    for key, binding in declared.items()), "w2_store_roles:declared_bindings")


def store_pin(state: PublishedCorpusState, *, psql_command: str, policy: BodyProjectionPolicy) -> VerifiedPublicationPin:
    """A pin verified against the live store; it revalidates through a fresh store readback on every use."""
    config = _config(state.home_root)
    _check_declared(config, policy)
    repository = str(local_graph_binding(_graph(config)).repository_identity)
    sqlite = config if isinstance(config, LocalSqliteConfig) else None
    postgres = config if isinstance(config, OpsConfig) else None

    def readback() -> AcceptedStoreReadback:
        mapping: Mapping[str, object]
        if sqlite is not None:
            accepted, receipt = read_sqlite_accepted_publication(sqlite, MIXED_V1_GRAPH_ID)
            mapping = _sqlite_mapping(accepted, receipt)
        elif postgres is not None:
            accepted, receipt, mapping = read_postgres_matched_accepted_publication(
                postgres, MIXED_V1_GRAPH_ID, psql_command=psql_command)
        else:
            fail("w2_store_roles:backend")
        inputs: ProjectionInputs | None = None
        if receipt == state.receipt:
            inputs = replace(state.projection_inputs(), accepted_reference=accepted, receipt=receipt)
        return AcceptedStoreReadback(MIXED_V1_GRAPH_ID, repository, state.backend, mapping, receipt, inputs)

    return verify_publication_provenance_from_adapter(readback, policy=policy)


def _aliases(binding_ids: Iterable[str]) -> tuple[str, ...]:
    bindings = tuple(binding_ids)
    require(all(binding in MIXED_V1_ALIAS_BY_BINDING_ID for binding in bindings), "w2_store_roles:boundary")
    return tuple(sorted(MIXED_V1_ALIAS_BY_BINDING_ID[binding] for binding in bindings))


def check_boundary(store: str, pin: VerifiedPublicationPin, config: OpsConfig | LocalSqliteConfig) -> None:
    """The pin admits exactly the declared aliases other than ``mailbox`` and denies exactly ``mailbox``."""
    declared = declared_aliases(config)
    require(store in STORE_ALIASES and set(declared) <= set(STORE_ALIASES[store])
            and bool(set(declared) & set(MIXED_V1_BODY_BINDINGS))
            and _aliases(pin.admitted_public_bindings) == tuple(alias for alias in declared if alias not in DENIED)
            and _aliases(pin.denied_bindings) == DENIED, "w2_store_roles:boundary")


@dataclass(frozen=True, slots=True)
class StoreRole:
    """One route's read authority; it holds no password."""

    arm: str
    generation: int
    store: str
    backend: str
    login: str | None
    database: str | None
    config_sha256: str
    admitted_bindings: tuple[str, ...]
    denied_bindings: tuple[str, ...]

    def __post_init__(self) -> None:
        sqlite = self.backend == "sqlite"
        require(self.arm in ROLE_ROUTES and self.store == ROLE_ROUTES[self.arm]
                and self.backend == self.arm.partition(":")[2]
                and type(self.generation) is int and self.generation in (1, 2)
                and is_digest(self.config_sha256)
                and all(value is None if sqlite else type(value) is str and 0 < len(value) <= 63
                        for value in (self.login, self.database)), "w2_store_roles:role")
        admitted = set(self.admitted_bindings)
        require(self.admitted_bindings == tuple(sorted(admitted)) and admitted <= set(STORE_ALIASES[self.store])
                and bool(admitted & set(MIXED_V1_BODY_BINDINGS)) and not admitted & set(DENIED)
                and self.denied_bindings == DENIED, "w2_store_roles:boundary")

    def to_dict(self) -> dict[str, Any]:
        return {"arm": self.arm, "generation": self.generation, "store": self.store, "backend": self.backend,
                "login": self.login, "database": self.database, "config_sha256": self.config_sha256,
                "admitted_bindings": list(self.admitted_bindings), "denied_bindings": list(self.denied_bindings)}


def role_epoch(role: StoreRole, destination_sha256: str) -> str:
    """The role epoch: the digest of the canonical ASCII ``{schema, role, destination_sha256}``."""
    require(type(role) is StoreRole, "w2_store_roles:role")
    return digest_bytes(canonical_bytes({
        "schema": ROLE_EPOCH_SCHEMA, "role": role.to_dict(),
        "destination_sha256": digest_value(destination_sha256, "w2_store_roles_destination"),
    }, ascii_only=True))


def config_sha256(config: OpsConfig | LocalSqliteConfig) -> str:
    """The digest of the home's configuration file names and contents."""
    names = config.config_files
    require(config.config_home is not None and 0 < len(names) <= 8 and len(set(names)) == len(names),
            "w2_store_roles:config")
    home = Path(str(config.config_home))
    return digest_bytes(canonical_bytes([[name, digest_bytes(read_member(home, name, max_bytes=MAX_CONFIG_BYTES))]
                                         for name in sorted(names)], ascii_only=True))


def route_role(route: MixedStoreRoute, generation: int) -> StoreRole:
    """The live store role of one role route, read from its home and pin."""
    require(type(route) is MixedStoreRoute and route.arm in ROLE_ROUTES, "w2_store_roles:route")
    config = _config(route.home)
    login = database = None
    if isinstance(config, OpsConfig):
        login, database = config.postgres.user, _graph(config).database or config.postgres.database
    require(route.pin.backend == route.arm.partition(":")[2] and route.pin.generation == generation,
            "w2_store_roles:route")
    check_boundary(ROLE_ROUTES[route.arm], route.pin, config)
    return StoreRole(route.arm, generation, ROLE_ROUTES[route.arm], route.pin.backend, login, database,
                     config_sha256(config), _aliases(route.pin.admitted_public_bindings),
                     _aliases(route.pin.denied_bindings))


def live_role_epoch(route: MixedStoreRoute, generation: int) -> str:
    """Recompute a route's role epoch from its live home, pin and destination (W2-BUILD-8 compares it)."""
    role = route_role(route, generation)
    return role_epoch(role, route.destination(generation).sha256)


@dataclass(frozen=True, slots=True)
class NativeStore:
    """The native arm's verified publication and materialized view; W2-BUILD-9 adds the launcher."""

    pin: VerifiedPublicationPin = field(repr=False)
    view: MaterializedNativeView = field(repr=False)
    inputs: ProjectionInputs = field(repr=False)
    policy: BodyProjectionPolicy = field(repr=False)
    aliases: tuple[str, ...] = MIXED_V1_BINDINGS

    def destination(self, generation: int) -> str:
        return resolve_mixed_native_destination(generation, self.pin, self.view, inputs=self.inputs,
                                                policy=self.policy, selected_aliases=self.aliases)


def native_view(state: PublishedCorpusState, root: Path, *, policy: BodyProjectionPolicy,
                create: bool) -> MaterializedNativeView:
    """Materialize the native view at ``root``, or describe an existing one from its recomputed witness."""
    if create:
        require(not os.path.lexists(root), "w2_store_roles:native_root")
        view = materialize_native_search_view(root, manifest=state.manifest, bundle=state.bundle, store=state.store,
                                              policy=policy, selected_aliases=MIXED_V1_BINDINGS)
    else:
        witness = build_native_materialization_witness(manifest=state.manifest, bundle=state.bundle,
                                                       store=state.store, policy=policy,
                                                       selected_aliases=MIXED_V1_BINDINGS)
        view = MaterializedNativeView(
            root, tuple(item.view_relative_path for item in witness.files),
            {item.view_relative_path: (item.binding_id, item.source_relative_path) for item in witness.files},
            {item.view_relative_path: MatchSurface(item.match_surface) for item in witness.files},
            dict(witness.excluded_bindings), witness,
        )
    declared = {binding.binding_id for binding in state.manifest.bindings}
    metadata_only = {MIXED_V1_BINDING_IDS[alias] for alias in ("feeds", *DENIED)}
    require(set(view.excluded_bindings) == declared & metadata_only
            and all(path.split("/", 1)[0] in MIXED_V1_BODY_BINDINGS or path.startswith("feeds/.extracted-metadata/")
                    for path in view.selected_relative_paths), "w2_store_roles:view_boundary")
    return view
