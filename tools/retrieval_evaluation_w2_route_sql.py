"""Read-only route censuses for W2 returnability (W2-RERUN-2A; ADR 0241 decision 3).

Two censuses, each selecting exactly its ``*_COLUMNS`` and nothing else: no node name, canonical key, chunk text,
document text, vector or whole observation payload leaves the store. No search, location lookup or adapter entry
point is called. Both reuse ``..._w2_reach_sql``'s pins: on PostgreSQL the statement composes the product's
``postgres_accepted_run_cte_sql`` and ``postgres_expected_publication_sql`` and reports ``has_accepted`` and
``expected_publication_matches`` (either false refuses); on SQLite Local it runs in one query-only
``read_transaction`` after ``accepted_identity`` exists and ``sqlite_publication_matches`` holds.

**Graph route census.** For every canonical node with any evidence at a gold ``(binding, path)`` (evidence metadata
naming the pair, or the prefixed graph path ``alias/path``), every evidence row of that node in its location run
(``node_locations``' and navigation's run rule: the accepted run when the node has evidence in it, otherwise its
latest), with: the node and run ids; the evidence role computed in SQL by the product's own ``_EVIDENCE_ROLE_SQL``;
the row's path and lines; the five evidence-metadata keys the product's location reader keeps
(``METADATA_KEYS``), each type-preserved; and the run's ``snapshot_vector_json``, which is the input of
navigation's single-binding admission. Rows at other paths are returned because that admission may pass on any of
the node's direct rows. The location-run step only considers nodes with some evidence at a gold pair (W2-RERUN-4,
ruling 5): the filter is on the node, not the rows the run rule reads, so each kept node's run is unchanged.

**Observation census.** Every ``raw_observations`` row of the accepted run whose payload metadata names a gold pair
or whose path is the prefixed gold path, with: its path; the JSON type of its payload ``metadata``; and the seven
metadata keys the current-observation reader validates and locates by (``OBSERVATION_KEYS``), type-preserved. The
accepted snapshot vector is returned beside the rows (PostgreSQL: the product's accepted-publication JSON; SQLite:
``read_sqlite_context_publication``), because ``_validate_metadata`` checks each row against it.

Type preservation: PostgreSQL returns each key as its JSON value; SQLite returns ``json_type`` and ``json_extract``
pairs, rebuilt by ``typed``, so ``true`` stays a boolean and never becomes ``1``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import json
from typing import Any, NamedTuple

from common_lore_index.ops.config_local import (
    LocalSqliteConfig, load_graph_registry_config_home, local_graph_binding, sqlite_graph_database_path,
)
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin
from common_lore_index.server._ops_records import McpOpsGraphContext, checked_graph, psql_command_from_environment
from common_lore_index.server.canonical_read_store import read_configured_graph
from common_lore_index.server.graph_selection import select_graph
from common_lore_index.storage.context_postgres_identity import (
    format_postgres_accepted_publication, postgres_accepted_json_sql, postgres_accepted_run_cte_sql,
    postgres_expected_publication_sql, postgres_repo_predicate_sql,
)
from common_lore_index.storage.postgres_navigation_search import _compact_json_str
from common_lore_index.storage.readback_driver import execute_json_readback
from common_lore_index.storage.sql_core import sql_literal
from common_lore_index.storage.sqlite_local.connection import read_transaction
from common_lore_index.storage.sqlite_local.investigation_queries import (
    read_sqlite_context_publication, sqlite_publication_matches,
)
from common_lore_index.storage.sqlite_local.node_location_queries import _EVIDENCE_ROLE_SQL
from common_lore_index.storage.sqlite_local.schema import accepted_identity
from retrieval_evaluation_mixed_policy import MIXED_V1_GRAPH_ID
import retrieval_evaluation_w2_reach_sql as reach_sql
from retrieval_supplement_primitives import fail, require

REFUSED = reach_sql.REFUSED
Pair = reach_sql.Pair
METADATA_KEYS: tuple[str, ...] = ("binding_id", "binding_alias", "binding_revision", "snapshot_id",
                                  "source_relative_path")
OBSERVATION_KEYS: tuple[str, ...] = ("binding_id", "binding_revision", "snapshot_id", "source_relative_path",
                                     "start_line", "line", "end_line")
_PAIRS = ("type", "value")
POSTGRES_GRAPH_COLUMNS: tuple[str, ...] = ("node_id", "run_id", "evidence_role", "path", "start_line", "end_line",
                                           *METADATA_KEYS, "snapshot_vector_json")
SQLITE_GRAPH_COLUMNS: tuple[str, ...] = ("node_id", "run_id", "evidence_role", "path", "start_line", "end_line",
                                         *(f"{key}_{part}" for key in METADATA_KEYS for part in _PAIRS),
                                         "snapshot_vector_json")
POSTGRES_OBSERVATION_COLUMNS: tuple[str, ...] = ("path", "metadata_type", *OBSERVATION_KEYS)
SQLITE_OBSERVATION_COLUMNS: tuple[str, ...] = ("path", "metadata_type",
                                               *(f"{key}_{part}" for key in OBSERVATION_KEYS for part in _PAIRS))
GRAPH_TABLES = frozenset({"canonical_nodes", "canonical_node_evidence", "canonical_evidence", "runs"})
OBSERVATION_TABLES = frozenset({"raw_observations"})
NOT_OBJECT = "not_object"


class GraphRouteRow(NamedTuple):
    """One evidence row of a node touching a gold pair, reduced to its locator, role and admission inputs."""

    node_id: int
    run_id: int
    role: object
    path: object
    start_line: object
    end_line: object
    metadata: dict[str, object]
    vector: str


class ObservationRow(NamedTuple):
    """One raw observation at a gold pair, reduced to its path and validated metadata keys (or ``NOT_OBJECT``)."""

    path: object
    metadata: dict[str, object] | str


def typed(kind: object, value: object) -> tuple[bool, object]:
    """``(present, value)`` for one SQLite ``json_type``/``json_extract`` pair, with the JSON type restored."""
    if kind is None:
        return False, None
    if kind in {"object", "array"}:
        return True, json.loads(str(value))
    constants: dict[object, object] = {"true": True, "false": False, "null": None}
    if kind in constants:
        return True, constants[kind]
    require(kind in {"integer", "real", "text"}, REFUSED)
    return True, value


def _sqlite_keys(keys: Sequence[str], values: Sequence[object]) -> dict[str, object]:
    found: dict[str, object] = {}
    for index, key in enumerate(keys):
        present, value = typed(values[2 * index], values[2 * index + 1])
        if present:
            found[key] = value
    return found


def _gold_match(binding: str, relative: str, path: str) -> str:
    """A row is at a gold pair when its metadata names the pair or its graph path is the prefixed gold path."""
    return f"(({binding} = g.binding_id AND {relative} = g.source_relative_path) OR {path} = g.graph_path)"


def _pg_match(metadata: str, path: str) -> str:
    return _gold_match(f"{metadata} ->> 'binding_id'", f"{metadata} ->> 'source_relative_path'", path)


def _lite_match(column: str, root: str, path: str) -> str:
    return _gold_match(f"json_extract({column}, '{root}.binding_id')",
                       f"json_extract({column}, '{root}.source_relative_path')", path)


def _gold_values(pairs: Sequence[Pair]) -> str:
    return ",\n        ".join(f"({sql_literal(b)}, {sql_literal(p)}, {sql_literal(g)})"
                              for b, p, g in reach_sql._gold_rows(pairs))


def _head(repository_identity: str | None) -> str:
    return f"""WITH matched_repo AS MATERIALIZED (
    SELECT repo.id AS repository_id
    FROM public.repositories repo
    WHERE {postgres_repo_predicate_sql(repository_identity, "", context_identity=True)}
    ORDER BY repo.id DESC
    LIMIT 1
),
{postgres_accepted_run_cte_sql(context_identity=True)}"""


def _envelope(publication: str, extra: str = "") -> str:
    return f"""SELECT json_build_object(
    'has_accepted', EXISTS (SELECT 1 FROM accepted_run),
    'expected_publication_matches', EXISTS (SELECT 1 FROM accepted_run acc WHERE {publication}),{extra}
    'rows', COALESCE((SELECT json_agg(row_to_json(c)) FROM census c), '[]'::json)
)::text;"""


def postgres_graph_route_sql(repository_identity: str | None, pin: ExpectedPublicationPin,
                             pairs: Sequence[Pair]) -> str:
    """The PostgreSQL graph route census, pinned as ``node_locations`` pins it; ``POSTGRES_GRAPH_COLUMNS`` only."""
    publication = postgres_expected_publication_sql(pin)
    keys = ",\n           ".join(f"e.metadata_json -> {sql_literal(key)} AS {key}" for key in METADATA_KEYS)
    gold = _pg_match("e.metadata_json", "e.path")
    return f"""{_head(repository_identity)},
gold (binding_id, source_relative_path, graph_path) AS (
    VALUES
        {_gold_values(pairs)}
),
node_runs AS MATERIALIZED (
    SELECT cn.id AS node_id, cn.repository_id,
           COALESCE(MAX(CASE WHEN e.run_id = acc.run_id THEN e.run_id END), MAX(e.run_id)) AS run_id
    FROM public.canonical_nodes cn
    JOIN matched_repo mr ON mr.repository_id = cn.repository_id
    JOIN accepted_run acc ON {publication}
    JOIN public.canonical_node_evidence link ON link.canonical_node_id = cn.id
    JOIN public.canonical_evidence e ON e.id = link.canonical_evidence_id AND e.repository_id = cn.repository_id
    WHERE cn.graph_key_version = 1 AND e.graph_key_version = 1 AND EXISTS (
        SELECT 1 FROM public.canonical_node_evidence gl
        JOIN public.canonical_evidence ge ON ge.id = gl.canonical_evidence_id AND ge.repository_id = cn.repository_id
        JOIN gold g ON {_pg_match("ge.metadata_json", "ge.path")}
        WHERE gl.canonical_node_id = cn.id AND ge.graph_key_version = 1)
    GROUP BY cn.id, cn.repository_id
),
touched AS MATERIALIZED (
    SELECT DISTINCT nr.node_id, nr.repository_id, nr.run_id
    FROM node_runs nr
    JOIN public.canonical_node_evidence link ON link.canonical_node_id = nr.node_id
    JOIN public.canonical_evidence e
      ON e.id = link.canonical_evidence_id AND e.repository_id = nr.repository_id AND e.run_id = nr.run_id
    WHERE e.graph_key_version = 1 AND EXISTS (SELECT 1 FROM gold g WHERE {gold})
),
census AS MATERIALIZED (
    SELECT subject.id AS node_id, e.run_id, ({_EVIDENCE_ROLE_SQL}) AS evidence_role,
           e.path, e.start_line, e.end_line,
           {keys},
           r.snapshot_vector_json
    FROM touched t
    JOIN public.canonical_nodes subject ON subject.id = t.node_id
    JOIN public.canonical_node_evidence link ON link.canonical_node_id = subject.id
    JOIN public.canonical_evidence e
      ON e.id = link.canonical_evidence_id AND e.repository_id = t.repository_id AND e.run_id = t.run_id
    JOIN public.runs r ON r.id = e.run_id
    WHERE e.graph_key_version = 1
)
{_envelope(publication)}"""


def sqlite_graph_route_sql(count: int) -> str:
    """The SQLite Local graph route census for ``count`` gold pairs; parameters are each pair's binding, path and
    prefixed graph path, then the accepted run id. ``SQLITE_GRAPH_COLUMNS`` only."""
    require(type(count) is int and count > 0, "w2_reachability:input")
    keys = ",\n       ".join(f"json_type(e.metadata_json, '$.{key}') AS {key}_type, "
                             f"json_extract(e.metadata_json, '$.{key}') AS {key}_value" for key in METADATA_KEYS)
    gold = _lite_match("e.metadata_json", "$", "e.path")
    return f"""WITH gold (binding_id, source_relative_path, graph_path) AS (VALUES {", ".join(["(?, ?, ?)"] * count)}),
node_runs AS MATERIALIZED (
    SELECT cn.id AS node_id,
           COALESCE(MAX(CASE WHEN e.run_id = ? THEN e.run_id END), MAX(e.run_id)) AS run_id
    FROM canonical_nodes cn
    JOIN canonical_node_evidence link ON link.canonical_node_id = cn.id
    JOIN canonical_evidence e ON e.id = link.canonical_evidence_id
    WHERE cn.graph_key_version = 1 AND e.graph_key_version = 1 AND EXISTS (
        SELECT 1 FROM canonical_node_evidence gl
        JOIN canonical_evidence ge ON ge.id = gl.canonical_evidence_id
        JOIN gold g ON {_lite_match("ge.metadata_json", "$", "ge.path")}
        WHERE gl.canonical_node_id = cn.id AND ge.graph_key_version = 1)
    GROUP BY cn.id
),
touched AS MATERIALIZED (
    SELECT DISTINCT nr.node_id, nr.run_id
    FROM node_runs nr
    JOIN canonical_node_evidence link ON link.canonical_node_id = nr.node_id
    JOIN canonical_evidence e ON e.id = link.canonical_evidence_id AND e.run_id = nr.run_id
    WHERE e.graph_key_version = 1 AND EXISTS (SELECT 1 FROM gold g WHERE {gold})
)
SELECT subject.id AS node_id, e.run_id AS run_id, ({_EVIDENCE_ROLE_SQL}) AS evidence_role,
       e.path AS path, e.start_line AS start_line, e.end_line AS end_line,
       {keys},
       r.snapshot_vector_json AS snapshot_vector_json
FROM touched t
JOIN canonical_nodes subject ON subject.id = t.node_id
JOIN canonical_node_evidence link ON link.canonical_node_id = subject.id
JOIN canonical_evidence e ON e.id = link.canonical_evidence_id AND e.run_id = t.run_id
JOIN runs r ON r.id = e.run_id
WHERE e.graph_key_version = 1
ORDER BY subject.id, e.id"""


def postgres_observation_sql(repository_identity: str | None, pin: ExpectedPublicationPin,
                             pairs: Sequence[Pair]) -> str:
    """The PostgreSQL observation census over the accepted run; ``POSTGRES_OBSERVATION_COLUMNS`` per row, and the
    accepted publication (with its snapshot vector) beside the rows."""
    publication = postgres_expected_publication_sql(pin)
    metadata = "ro.payload_json -> 'metadata'"
    keys = ",\n           ".join(f"{metadata} -> {sql_literal(key)} AS {key}" for key in OBSERVATION_KEYS)
    accepted = f"\n    'accepted', (SELECT {postgres_accepted_json_sql(context_identity=True)} FROM accepted_run acc),"
    return f"""{_head(repository_identity)},
gold (binding_id, source_relative_path, graph_path) AS (
    VALUES
        {_gold_values(pairs)}
),
census AS MATERIALIZED (
    SELECT ro.path, jsonb_typeof({metadata}) AS metadata_type,
           {keys}
    FROM public.raw_observations ro
    JOIN accepted_run acc ON acc.repository_id = ro.repository_id AND acc.run_id = ro.run_id AND {publication}
    WHERE EXISTS (SELECT 1 FROM gold g WHERE {_pg_match(metadata, "ro.path")})
)
{_envelope(publication, accepted)}"""


def sqlite_observation_sql(count: int) -> str:
    """The SQLite Local observation census for ``count`` gold pairs; parameters are each pair's binding, path and
    prefixed graph path, then the accepted run id. ``SQLITE_OBSERVATION_COLUMNS`` only."""
    require(type(count) is int and count > 0, "w2_reachability:input")
    keys = ",\n       ".join(f"json_type(ro.payload_json, '$.metadata.{key}') AS {key}_type, "
                             f"json_extract(ro.payload_json, '$.metadata.{key}') AS {key}_value"
                             for key in OBSERVATION_KEYS)
    return f"""WITH gold (binding_id, source_relative_path, graph_path) AS (VALUES {", ".join(["(?, ?, ?)"] * count)})
SELECT ro.path AS path, json_type(ro.payload_json, '$.metadata') AS metadata_type,
       {keys}
FROM raw_observations ro
WHERE ro.run_id = ?
  AND EXISTS (SELECT 1 FROM gold g WHERE {_lite_match("ro.payload_json", "$.metadata", "ro.path")})
ORDER BY ro.ordinal"""


def payload_rows(payload: object, *, accepted: bool = False) -> list[Mapping[str, Any]]:
    """A PostgreSQL census's rows, refusing unless the accepted run exists and matches the expected publication."""
    if not isinstance(payload, Mapping):
        fail(REFUSED)
    rows = payload.get("rows")
    if not isinstance(rows, list):
        fail(REFUSED)
    require(payload.get("has_accepted") is True and payload.get("expected_publication_matches") is True, REFUSED)
    require(not accepted or isinstance(payload.get("accepted"), Mapping), REFUSED)
    found: list[Mapping[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            fail(REFUSED)
        found.append(row)
    return found


def graph_row(row: Mapping[str, Any]) -> GraphRouteRow:
    """One PostgreSQL graph route row; the vector is compacted as the product's navigation reader compacts it."""
    node_id, run_id = row.get("node_id"), row.get("run_id")
    if type(node_id) is not int or type(run_id) is not int:
        fail(REFUSED)
    return GraphRouteRow(node_id, run_id, row.get("evidence_role"), row.get("path"), row.get("start_line"),
                         row.get("end_line"), {key: row.get(key) for key in METADATA_KEYS if key in row},
                         _compact_json_str(row.get("snapshot_vector_json"), default="[]"))


def observation_row(path: object, kind: object, metadata: dict[str, object]) -> ObservationRow:
    """One observation row; a payload whose ``metadata`` is not a JSON object keeps no keys."""
    return ObservationRow(path, metadata if kind == "object" else NOT_OBJECT)


def _postgres(route: Any, build: Callable[[str | None, ExpectedPublicationPin], str]) -> object:
    config = load_graph_registry_config_home(route.home)
    if not isinstance(config, OpsConfig):
        fail(REFUSED)
    pin = reach_sql._pin(config, route)
    context = McpOpsGraphContext(config=config, graph=checked_graph(config, MIXED_V1_GRAPH_ID),
                                 psql_command=psql_command_from_environment())

    def census(psql_args: Sequence[str], *, psql_command: str, root_path: str, repository_identity: str | None,
               password: str | None = None) -> object:
        return execute_json_readback(build(repository_identity, pin), psql_args=psql_args, psql_command=psql_command,
                                     label="w2 route census", expected_shape="object", password=password)

    return read_configured_graph(context, census, root_path=context.root_path)


def _sqlite(route: Any, statement: str, gold: Sequence[tuple[str, str, str]]) -> tuple[list[tuple[Any, ...]], Any]:
    """Run ``statement`` on the accepted SQLite Local run; it binds the gold rows first, then the run id."""
    config = load_graph_registry_config_home(route.home)
    if not isinstance(config, LocalSqliteConfig):
        fail(REFUSED)
    pin = reach_sql._pin(config, route)
    graph = checked_graph(config, MIXED_V1_GRAPH_ID)
    with read_transaction(sqlite_graph_database_path(config, graph), local_graph_binding(graph)) as connection:
        accepted = accepted_identity(connection)
        if accepted is None or not sqlite_publication_matches(connection, pin):
            fail(REFUSED)
        identity = read_sqlite_context_publication(connection)
        if identity is None or identity.run_id != accepted.run_id:
            fail(REFUSED)
        parameters = [*(value for row in gold for value in row), accepted.run_id]
        rows = [tuple(row) for row in connection.execute(statement, parameters).fetchall()]
    return rows, identity.snapshot_vector


def graph_route_rows(route: Any, pairs: Sequence[Pair]) -> list[GraphRouteRow]:
    """The live graph route census for one store route (PostgreSQL or SQLite Local)."""
    if route.pin.backend != "sqlite":
        payload = _postgres(route, lambda identity, pin: postgres_graph_route_sql(identity, pin, pairs))
        return [graph_row(row) for row in payload_rows(payload)]
    gold = reach_sql._gold_rows(pairs)
    rows, _vector = _sqlite(route, sqlite_graph_route_sql(len(gold)), gold)
    width = len(METADATA_KEYS) * 2
    found: list[GraphRouteRow] = []
    for row in rows:
        node_id, run_id = row[0], row[1]
        if type(node_id) is not int or type(run_id) is not int or type(row[-1]) is not str:
            fail(REFUSED)
        found.append(GraphRouteRow(node_id, run_id, row[2], row[3], row[4], row[5],
                                   _sqlite_keys(METADATA_KEYS, row[6:6 + width]), row[-1]))
    return found


def observation_rows(route: Any, pairs: Sequence[Pair]) -> tuple[Any, list[ObservationRow]]:
    """The live observation census: the accepted snapshot vector and the rows at the gold pairs."""
    if route.pin.backend != "sqlite":
        payload = _postgres(route, lambda identity, pin: postgres_observation_sql(identity, pin, pairs))
        rows = payload_rows(payload, accepted=True)
        if not isinstance(payload, Mapping):
            fail(REFUSED)
        vector = format_postgres_accepted_publication(payload["accepted"], context_identity=True)["snapshot_vector"]
        return vector, [observation_row(row.get("path"), row.get("metadata_type"),
                                        {key: row.get(key) for key in OBSERVATION_KEYS if row.get(key) is not None})
                        for row in rows]
    gold = reach_sql._gold_rows(pairs)
    found, vector = _sqlite(route, sqlite_observation_sql(len(gold)), gold)
    return vector, [observation_row(row[0], row[1], _sqlite_keys(OBSERVATION_KEYS, row[2:])) for row in found]


def path_markers(route: Any) -> tuple[str, ...]:
    """The graph's private path markers, which navigation's source admission redacts with."""
    return tuple(select_graph(load_graph_registry_config_home(route.home), MIXED_V1_GRAPH_ID).path_markers)
