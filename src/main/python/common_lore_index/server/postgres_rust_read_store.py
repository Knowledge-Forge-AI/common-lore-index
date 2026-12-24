"""Read Rust syntax locations through configured PostgreSQL read authority."""

from collections.abc import Sequence

import psycopg
from psycopg.conninfo import make_conninfo

from common_lore_index.ops.rust_graph_target import (
    require_rust_postgres_credentials,
    resolve_rust_server_graph,
    rust_server_config_generation,
)
from common_lore_index.server.canonical_read_store import (
    ConfiguredPostgresConnection,
    read_storage_connection,
)
from common_lore_index.storage.lexical_driver import DEFAULT_QUERY_STATEMENT_TIMEOUT_MS
from common_lore_index.storage.postgres_rust_locations import (
    RustNodeLocations,
    _read_rust_node_locations,
    _rust_location_key,
)
from common_lore_index.storage.readback_credentials import (
    psycopg_connection_params,
    sanitized_psycopg_error,
)
from common_lore_index.storage.readback_driver import (
    _psycopg_connection_params_from_psql_args,
)
from common_lore_index.storage.rust_direct_authority import RustDirectEligibilityQuery


def read_configured_rust_locations(
    connection: ConfiguredPostgresConnection,
    canonical_key: str,
    *,
    limit: int = 10,
    expected_run_id: int | None = None,
) -> RustNodeLocations:
    """Resolve the binding from the configured graph before performing readback."""
    if type(connection) is not ConfiguredPostgresConnection:
        raise ValueError("Rust locations require a configured PostgreSQL graph")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("invalid Rust location limit")
    _rust_location_key(canonical_key)
    context = connection.context
    graph = resolve_rust_server_graph(context.config, context.graph.id)
    if context.graph != graph.source or context.psql_command not in (None, "psql"):
        raise ValueError("Rust locations require the configured native readback route")
    eligibility = RustDirectEligibilityQuery(
        graph_id=graph.graph_id,
        binding_id=graph.bindings[0].binding_id,
        repository_identity=str(graph.repository_identity),
        expected_run_id=expected_run_id,
        expected_config_generation=rust_server_config_generation(context.config, graph),
    ).validate()
    return read_storage_connection(
        connection,
        _read_rust_from_params,
        eligibility=eligibility,
        canonical_key=canonical_key,
        limit=limit,
    )


def _read_rust_from_params(
    psql_args: Sequence[str],
    *,
    psql_command: str,
    root_path: str,
    repository_identity: str,
    password: str | None = None,
    eligibility: RustDirectEligibilityQuery,
    canonical_key: str,
    limit: int,
) -> RustNodeLocations:
    if repository_identity != eligibility.repository_identity:
        raise ValueError("Rust locations repository binding changed")
    params = psycopg_connection_params(
        _psycopg_connection_params_from_psql_args(psql_args), require_rust_postgres_credentials(password)
    )
    params.setdefault("connect_timeout", "2")
    try:
        with psycopg.connect(make_conninfo(**params)) as connection:
            connection.read_only = True
            with connection.transaction():
                connection.execute(
                    "SELECT pg_catalog.set_config('statement_timeout', %s, TRUE)",
                    (str(DEFAULT_QUERY_STATEMENT_TIMEOUT_MS),),
                )
                return _read_rust_node_locations(
                    connection, eligibility, canonical_key, limit=limit
                )
    except psycopg.Error as error:
        raise sanitized_psycopg_error("Rust locations", "query", error) from None
