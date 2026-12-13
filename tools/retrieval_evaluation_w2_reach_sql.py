"""Read-only graph and FTS censuses for W2 gold reachability (W2-RERUN-2; ADR 0241 decision C).

Each census returns the locator fields of every exposure row at a set of gold ``(binding_id, path)`` pairs, and
nothing else: no node name, chunk text, document text, vector or raw observation is selected. No search, location
lookup or adapter entry point is called. The SQL here only selects; ``..._w2_reachability`` applies the arm's scope
filters, the gold identity rule and the grader's line rule to the rows.

**Graph (PostgreSQL).** One statement read through ``read_configured_graph``, the host readback path the product's
``node_locations`` uses, composed from the product's own ``postgres_repo_predicate_sql``,
``postgres_accepted_run_cte_sql`` and ``postgres_expected_publication_sql`` with context identity, so the accepted
run is pinned exactly as ``node_locations`` pins it. Each canonical node's location run is ``node_locations``' rule:
the accepted run when the node has evidence in it, otherwise the node's latest evidence run. Every evidence role is
counted. The statement reports ``has_accepted`` and ``expected_publication_matches``; either false refuses.

**Graph (SQLite Local).** The same census inside one ``read_transaction`` (query-only), after ``accepted_identity``
exists and ``sqlite_publication_matches`` holds for the route's pin (``node_location_queries``' pin).

**FTS.** ``cloe_lexical.documents`` joined to ``cloe_lexical.chunks`` for the destination's published lexical
generation, on a read-only lexical connection. Rows must come from at most one repository.

Rows are pre-filtered in SQL to the gold pairs: a graph row whose evidence metadata names the pair, or whose prefixed
graph path is ``alias/path``; an FTS row whose binding and path are in the gold sets. The Python side decides.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from common_lore_index.ops.config_local import (
    LocalSqliteConfig, load_graph_registry_config_home, local_graph_binding, sqlite_graph_database_path,
)
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_publication import lexical_connection_parameters, resolve_ops_graph
from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin
from common_lore_index.retrieval.query_contracts import QueryScope
from common_lore_index.server._ops_records import McpOpsGraphContext, checked_graph, psql_command_from_environment
from common_lore_index.server.canonical_read_store import read_configured_graph
from common_lore_index.storage.context_postgres_identity import (
    postgres_accepted_run_cte_sql, postgres_expected_publication_sql, postgres_repo_predicate_sql,
)
from common_lore_index.storage.lexical_driver import execute_fetchall, lexical_connection_scope
from common_lore_index.storage.readback_driver import execute_json_readback
from common_lore_index.storage.sql_core import sql_literal
from common_lore_index.storage.sqlite_local.connection import read_transaction
from common_lore_index.storage.sqlite_local.investigation_queries import sqlite_publication_matches
from common_lore_index.storage.sqlite_local.schema import accepted_identity
from retrieval_evaluation_graph import _graph_read_pin
from retrieval_evaluation_mixed_policy import MIXED_V1_ALIAS_BY_BINDING_ID, MIXED_V1_GRAPH_ID
from retrieval_supplement_primitives import fail, require

Pair = tuple[str, str]
GraphRow = tuple[Any, Any, Any, Any, Any]
FtsRow = tuple[Any, Any, Any, Any]
REFUSED = "w2_reachability:lookup_refused"
GRAPH_TABLES = frozenset({"canonical_nodes", "canonical_node_evidence", "canonical_evidence"})
FTS_TABLES = frozenset({"cloe_lexical.documents", "cloe_lexical.chunks"})

_PG_ROW = """json_build_object('binding_id', c.binding_id, 'source_relative_path', c.source_relative_path,
        'path', c.path, 'start_line', c.start_line, 'end_line', c.end_line)"""

FTS_SQL = """SELECT doc.repository_id, chunk.binding_id, chunk.source_relative_path, chunk.start_line, chunk.end_line
FROM cloe_lexical.documents doc
JOIN cloe_lexical.chunks chunk
  ON chunk.repository_id = doc.repository_id
 AND chunk.lexical_generation_id = doc.lexical_generation_id
 AND chunk.binding_id = doc.binding_id
 AND chunk.source_relative_path = doc.source_relative_path
WHERE doc.lexical_generation_id = %(generation)s
  AND doc.binding_id = ANY(%(bindings)s::text[])
  AND doc.source_relative_path = ANY(%(paths)s::text[])
ORDER BY chunk.binding_id, chunk.source_relative_path, chunk.chunk_ordinal"""


def _gold_rows(pairs: Sequence[Pair]) -> list[tuple[str, str, str]]:
    """Each gold pair with its prefixed graph path (``alias/path``; an unknown binding gets no graph path)."""
    require(bool(pairs) and all(type(b) is str and type(p) is str for b, p in pairs), "w2_reachability:input")
    return [(b, p, f"{MIXED_V1_ALIAS_BY_BINDING_ID.get(b, '')}/{p}") for b, p in sorted(set(pairs))]


def postgres_graph_sql(repository_identity: str | None, pin: ExpectedPublicationPin, pairs: Sequence[Pair]) -> str:
    """The PostgreSQL census statement: accepted run pinned as ``node_locations`` pins it, locator columns only."""
    publication = postgres_expected_publication_sql(pin)
    gold = ",\n        ".join(f"({sql_literal(b)}, {sql_literal(p)}, {sql_literal(g)})" for b, p, g in _gold_rows(pairs))
    return f"""WITH matched_repo AS MATERIALIZED (
    SELECT repo.id AS repository_id
    FROM public.repositories repo
    WHERE {postgres_repo_predicate_sql(repository_identity, "", context_identity=True)}
    ORDER BY repo.id DESC
    LIMIT 1
),
{postgres_accepted_run_cte_sql(context_identity=True)},
node_runs AS MATERIALIZED (
    SELECT cn.id AS node_id, cn.repository_id,
           COALESCE(MAX(CASE WHEN e.run_id = acc.run_id THEN e.run_id END), MAX(e.run_id)) AS run_id
    FROM public.canonical_nodes cn
    JOIN matched_repo mr ON mr.repository_id = cn.repository_id
    JOIN accepted_run acc ON {publication}
    JOIN public.canonical_node_evidence link ON link.canonical_node_id = cn.id
    JOIN public.canonical_evidence e ON e.id = link.canonical_evidence_id AND e.repository_id = cn.repository_id
    WHERE cn.graph_key_version = 1 AND e.graph_key_version = 1
    GROUP BY cn.id, cn.repository_id
),
gold (binding_id, source_relative_path, graph_path) AS (
    VALUES
        {gold}
),
census AS MATERIALIZED (
    SELECT e.metadata_json ->> 'binding_id' AS binding_id,
           e.metadata_json ->> 'source_relative_path' AS source_relative_path,
           e.path, e.start_line, e.end_line
    FROM node_runs nr
    JOIN public.canonical_node_evidence link ON link.canonical_node_id = nr.node_id
    JOIN public.canonical_evidence e
      ON e.id = link.canonical_evidence_id AND e.repository_id = nr.repository_id AND e.run_id = nr.run_id
    WHERE e.graph_key_version = 1
      AND EXISTS (
          SELECT 1 FROM gold g
          WHERE (e.metadata_json ->> 'binding_id' = g.binding_id
                 AND e.metadata_json ->> 'source_relative_path' = g.source_relative_path)
             OR e.path = g.graph_path
      )
)
SELECT json_build_object(
    'has_accepted', EXISTS (SELECT 1 FROM accepted_run),
    'expected_publication_matches', EXISTS (SELECT 1 FROM accepted_run acc WHERE {publication}),
    'rows', COALESCE((SELECT json_agg({_PG_ROW}) FROM census c), '[]'::json)
)::text;"""


def sqlite_graph_sql(count: int) -> str:
    """The SQLite Local census statement for ``count`` gold pairs; parameters are the accepted run id, then each
    pair's binding, path and prefixed graph path."""
    require(type(count) is int and count > 0, "w2_reachability:input")
    values = ", ".join(["(?, ?, ?)"] * count)
    return f"""WITH node_runs AS MATERIALIZED (
    SELECT cn.id AS node_id,
           COALESCE(MAX(CASE WHEN e.run_id = ? THEN e.run_id END), MAX(e.run_id)) AS run_id
    FROM canonical_nodes cn
    JOIN canonical_node_evidence link ON link.canonical_node_id = cn.id
    JOIN canonical_evidence e ON e.id = link.canonical_evidence_id
    WHERE cn.graph_key_version = 1 AND e.graph_key_version = 1
    GROUP BY cn.id
),
gold (binding_id, source_relative_path, graph_path) AS (VALUES {values})
SELECT json_extract(e.metadata_json, '$.binding_id'), json_extract(e.metadata_json, '$.source_relative_path'),
       e.path, e.start_line, e.end_line
FROM node_runs nr
JOIN canonical_node_evidence link ON link.canonical_node_id = nr.node_id
JOIN canonical_evidence e ON e.id = link.canonical_evidence_id AND e.run_id = nr.run_id
WHERE e.graph_key_version = 1
  AND EXISTS (
      SELECT 1 FROM gold g
      WHERE (json_extract(e.metadata_json, '$.binding_id') = g.binding_id
             AND json_extract(e.metadata_json, '$.source_relative_path') = g.source_relative_path)
         OR e.path = g.graph_path
  )"""


def graph_payload_rows(payload: object) -> list[GraphRow]:
    """The PostgreSQL census rows, refusing unless the accepted run exists and matches the expected publication."""
    if not isinstance(payload, Mapping):
        fail(REFUSED)
    found = payload.get("rows")
    if not isinstance(found, list):
        fail(REFUSED)
    require(payload.get("has_accepted") is True and payload.get("expected_publication_matches") is True, REFUSED)
    rows: list[GraphRow] = []
    for row in found:
        require(isinstance(row, Mapping), REFUSED)
        rows.append((row.get("binding_id"), row.get("source_relative_path"), row.get("path"), row.get("start_line"),
                     row.get("end_line")))
    return rows


def _pin(config: Any, route: Any) -> ExpectedPublicationPin:
    pin = _graph_read_pin(config, QueryScope(graph_id=MIXED_V1_GRAPH_ID, backend=route.pin.backend), route.pin)
    if pin is None:
        fail(REFUSED)
    return pin


def postgres_graph_rows(route: Any, pairs: Sequence[Pair]) -> list[GraphRow]:
    """The live PostgreSQL graph census for one store route, as the host readback authority."""
    config = load_graph_registry_config_home(route.home)
    if not isinstance(config, OpsConfig):
        fail(REFUSED)
    pin = _pin(config, route)
    context = McpOpsGraphContext(config=config, graph=checked_graph(config, MIXED_V1_GRAPH_ID),
                                 psql_command=psql_command_from_environment())

    def census(psql_args: Sequence[str], *, psql_command: str, root_path: str, repository_identity: str | None,
               password: str | None = None) -> object:
        return execute_json_readback(postgres_graph_sql(repository_identity, pin, pairs), psql_args=psql_args,
                                     psql_command=psql_command, label="w2 reachability census",
                                     expected_shape="object", password=password)

    return graph_payload_rows(read_configured_graph(context, census, root_path=context.root_path))


def sqlite_graph_rows(route: Any, pairs: Sequence[Pair]) -> list[GraphRow]:
    """The live SQLite Local graph census for one store route, inside one query-only read transaction."""
    config = load_graph_registry_config_home(route.home)
    if not isinstance(config, LocalSqliteConfig):
        fail(REFUSED)
    pin = _pin(config, route)
    graph = checked_graph(config, MIXED_V1_GRAPH_ID)
    gold = _gold_rows(pairs)
    with read_transaction(sqlite_graph_database_path(config, graph), local_graph_binding(graph)) as connection:
        accepted = accepted_identity(connection)
        if accepted is None or not sqlite_publication_matches(connection, pin):
            fail(REFUSED)
        parameters = [accepted.run_id, *(value for row in gold for value in row)]
        return [tuple(row) for row in connection.execute(sqlite_graph_sql(len(gold)), parameters).fetchall()]


def fts_rows(route: Any, lexical_generation_id: str, pairs: Sequence[Pair]) -> list[FtsRow]:
    """The live FTS census: chunk line ranges of the published lexical generation's documents at the gold pairs."""
    require(type(lexical_generation_id) is str and lexical_generation_id.startswith("lexgen1:"), REFUSED)
    config = load_graph_registry_config_home(route.home)
    if not isinstance(config, OpsConfig):
        fail(REFUSED)
    graph = resolve_ops_graph(config, MIXED_V1_GRAPH_ID)
    require(local_graph_binding(graph).repository_identity == route.pin.repository_identity, REFUSED)
    gold = _gold_rows(pairs)
    parameters = {"generation": lexical_generation_id, "bindings": sorted({b for b, _, _ in gold}),
                  "paths": sorted({p for _, p, _ in gold})}
    with lexical_connection_scope(lexical_connection_parameters(config, graph, read_only=True),
                                  read_only=True) as connection:
        rows = execute_fetchall(connection, FTS_SQL, parameters, operation="read_w2_reachability_census")
        connection.rollback()
    require(len({row[0] for row in rows}) <= 1, REFUSED)
    return [(row[1], row[2], row[3], row[4]) for row in rows]
