"""Real SQLite Local and PostgreSQL publication and retained-attempt loaders for mixed-v1 (S2)."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from pathlib import Path

from common_lore_index.ops.config_local import (
    LocalSqliteConfig,
    load_graph_registry_config_home,
)
from common_lore_index.ops.config_records import OpsConfig, OpsGraphConfig
from common_lore_index.ops.local_refresh import (
    initialize_local_graph,
    refresh_local_graph,
)
from common_lore_index.ops.local_state_layout import attempts_namespace
from common_lore_index.ops.portable_refresh import (
    execute_portable_refresh,
    portable_attempts_parent,
)
from common_lore_index.retrieval.publication_binding import AcceptedPublicationReference
from common_lore_index.storage.main import apply_migrations
from common_lore_index.storage.publication import RunPublicationReceipt
from common_lore_index_test_support.retrieval_evaluation_fixture import (
    MIXED_V1_GRAPH_ID,
    build_mixed_v1_projection_policy,
)

from common_lore_index_test_support.retrieval_evaluation_publication_readback import PublicationObserver
# The product-side producer owns these; test support re-exports the same objects.
from w5_study_publication_reader_core import (
    PublishedCorpusState,
    _load_and_validate_retained_attempt,
)
from w5_study_publication_reader_core import read_postgres_accepted_publication as _read_postgres_accepted_publication
from w5_study_publication_reader_core import read_sqlite_accepted_publication as _read_sqlite_accepted_publication


def read_sqlite_accepted_publication(
    config: LocalSqliteConfig,
    graph_id: str = MIXED_V1_GRAPH_ID,
) -> tuple[AcceptedPublicationReference, RunPublicationReceipt]:
    """Read current accepted publication marker and full RunPublicationReceipt from SQLite Local."""
    return _read_sqlite_accepted_publication(config, graph_id)


def publish_and_load_sqlite_corpus(
    home_root: Path,
    *,
    graph_id: str = MIXED_V1_GRAPH_ID,
    selected_aliases: Sequence[str] = ("core", "companion"),
) -> PublishedCorpusState:
    """Initialize/refresh a SQLite Local mixed-v1 home and load its verified retained state."""
    config = load_graph_registry_config_home(home_root)
    if not isinstance(config, LocalSqliteConfig):
        raise TypeError("expected LocalSqliteConfig for SQLite home")
    initialize_local_graph(config, graph_id)
    refresh_local_graph(config, graph_id)
    accepted_ref, receipt = read_sqlite_accepted_publication(config, graph_id)
    token = hashlib.sha256(
        f"{receipt.attempt.job_id}\0{receipt.attempt.attempt}".encode("utf-8")
    ).hexdigest()
    attempt_root = portable_attempts_parent(config, attempts_namespace(graph_id)) / token
    store, manifest, manifest_ref, ext_receipt, receipt_ref, bundle, bundle_ref = (
        _load_and_validate_retained_attempt(attempt_root, receipt, graph_id)
    )
    policy = build_mixed_v1_projection_policy(graph_id, selected_aliases=selected_aliases)
    return PublishedCorpusState(
        backend="sqlite",
        graph_id=graph_id,
        home_root=home_root,
        attempt_root=attempt_root,
        accepted_reference=accepted_ref,
        receipt=receipt,
        extraction_receipt=ext_receipt,
        manifest=manifest,
        manifest_reference=manifest_ref,
        bundle=bundle,
        bundle_reference=bundle_ref,
        receipt_reference=receipt_ref,
        store=store,
        policy=policy,
    )


def read_postgres_accepted_publication(
    config: OpsConfig,
    graph_id: str = MIXED_V1_GRAPH_ID,
    *,
    psql_command: str = "psql",
    observer: PublicationObserver | None = None,
) -> tuple[AcceptedPublicationReference, RunPublicationReceipt]:
    """Read current matched-repository accepted publication record and generation from PostgreSQL."""
    return _read_postgres_accepted_publication(config, graph_id, psql_command=psql_command, observer=observer)


def publish_and_load_postgres_corpus(
    home_root: Path,
    *,
    graph_id: str = MIXED_V1_GRAPH_ID,
    selected_aliases: Sequence[str] = ("core", "companion"),
    psql_command: str = "psql",
) -> PublishedCorpusState:
    """Refresh a PostgreSQL mixed-v1 home via execute_portable_refresh and load its state."""
    config = load_graph_registry_config_home(home_root)
    if not isinstance(config, OpsConfig):
        raise TypeError("expected OpsConfig for PostgreSQL home")
    graph: OpsGraphConfig | None = next((c for c in config.graphs if c.id == graph_id), None)
    if graph is None:
        raise ValueError(f"unknown graph_id {graph_id!r}")
    database = graph.database or config.postgres.database
    psql_args = config.postgres.psql_args_for_database(database)
    apply_migrations(None, psql_args, psql_command=psql_command)
    execute_portable_refresh(config, graph, database, authority=None)
    accepted_ref, receipt = read_postgres_accepted_publication(
        config, graph_id, psql_command=psql_command
    )
    token = hashlib.sha256(
        f"{receipt.attempt.job_id}\0{receipt.attempt.attempt}".encode("utf-8")
    ).hexdigest()
    attempt_root = portable_attempts_parent(config, None) / token
    store, manifest, manifest_ref, ext_receipt, receipt_ref, bundle, bundle_ref = (
        _load_and_validate_retained_attempt(attempt_root, receipt, graph_id)
    )
    policy = build_mixed_v1_projection_policy(graph_id, selected_aliases=selected_aliases)
    return PublishedCorpusState(
        backend="postgresql",
        graph_id=graph_id,
        home_root=home_root,
        attempt_root=attempt_root,
        accepted_reference=accepted_ref,
        receipt=receipt,
        extraction_receipt=ext_receipt,
        manifest=manifest,
        manifest_reference=manifest_ref,
        bundle=bundle,
        bundle_reference=bundle_ref,
        receipt_reference=receipt_ref,
        store=store,
        policy=policy,
    )


__all__ = [
    "PublishedCorpusState",
    "publish_and_load_postgres_corpus",
    "publish_and_load_sqlite_corpus",
    "read_postgres_accepted_publication",
    "read_sqlite_accepted_publication",
]
