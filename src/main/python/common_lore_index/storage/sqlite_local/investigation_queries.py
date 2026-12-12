"""Search, project-summary and refresh-status reads over one SQLite Local graph.

Same transaction and parameter rules as ``storage.sqlite_local.queries``.
Node and file search use ``LIKE ... ESCAPE '\\'`` which, like PostgreSQL
``ILIKE``, folds ASCII case; non-ASCII case folding parity is not claimed.
Observation search matches the PostgreSQL ``payload_json::text`` rendering
(``storage.sqlite_local.raw_payload``), not the stored compact text, so its
literal match runs in Python over the SQL-filtered, SQL-ordered rows. Status
fields derived from stored JSON are computed in Python, so no SQLite JSON
functions are needed.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from itertools import islice
import json
import sqlite3
from typing import TYPE_CHECKING, Any

from common_lore_index.retrieval.context_identity import ContextIdentityError, normalize_accepted_publication
from common_lore_index.storage.errors import StorageSchemaError
from common_lore_index.storage.graph_readback_sql import escape_readback_like_pattern
from common_lore_index.storage.sqlite_local import raw_payload
from common_lore_index.storage.sqlite_local.queries import node_payload, require_accepted_publication
from common_lore_index.storage.sqlite_local.schema import SqliteReadConnection
from common_lore_index.storage.summary_rows_storage import (
    CanonicalStorageSummaryRecord,
    canonical_storage_summary_from_payload,
)


if TYPE_CHECKING:
    from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin


@dataclass(frozen=True, slots=True)
class SqliteContextPublicationIdentity:
    graph_id: str
    repository_id: str
    generation: int
    run_id: int
    publication_bundle_id: str
    snapshot_manifest_id: str
    extraction_receipt_id: str
    publication_job_id: str | None
    publication_attempt: int | None
    snapshot_vector: tuple[tuple[str, int, str], ...]

    def pin_fields(self) -> dict[str, int | str | None]:
        """Return the accepted marker fields consumed by the shared pin validator."""
        return {
            "accepted_run_id": self.run_id,
            "generation": self.generation,
            "publication_bundle_id": self.publication_bundle_id,
            "snapshot_manifest_id": self.snapshot_manifest_id,
            "extraction_receipt_id": self.extraction_receipt_id,
            "job_id": self.publication_job_id,
            "attempt": self.publication_attempt,
        }


def read_sqlite_context_publication(
    connection: SqliteReadConnection,
) -> SqliteContextPublicationIdentity | None:
    """Read full context publication + graph binding identity in 1 SQL statement."""
    row = connection.execute(
        "SELECT g.graph_id, g.repository_identity, a.generation, a.run_id, "
        "r.publication_bundle_id, r.snapshot_manifest_id, r.extraction_receipt_id, "
        "r.publication_job_id, r.publication_attempt, r.snapshot_vector_json "
        "FROM accepted_publication a "
        "JOIN runs r ON r.id = a.run_id "
        "JOIN graph_binding g ON g.singleton = 1"
    ).fetchone()
    if row is None:
        return None
    try:
        raw_vec = json.loads(row[9]) if isinstance(row[9], str) else row[9]
        normalized = normalize_accepted_publication(
            {
                "generation": row[2],
                "run_id": row[3],
                "publication_bundle_id": row[4],
                "snapshot_manifest_id": row[5],
                "extraction_receipt_id": row[6],
                "publication_job_id": row[7],
                "publication_attempt": row[8],
                "snapshot_vector": raw_vec,
            }
        )
    except (ContextIdentityError, TypeError, ValueError) as exc:
        raise StorageSchemaError("malformed accepted context publication") from exc
    if not isinstance(row[0], str) or not row[0].strip():
        raise StorageSchemaError("invalid graph_id in accepted context publication")
    if not isinstance(row[1], str) or not row[1].strip():
        raise StorageSchemaError("invalid repository_id in accepted context publication")
    return SqliteContextPublicationIdentity(
        graph_id=row[0],
        repository_id=row[1],
        generation=normalized["generation"],
        run_id=normalized["run_id"],
        publication_bundle_id=normalized["publication_bundle_id"],
        snapshot_manifest_id=normalized["snapshot_manifest_id"],
        extraction_receipt_id=normalized["extraction_receipt_id"],
        publication_job_id=normalized["publication_job_id"],
        publication_attempt=normalized["publication_attempt"],
        snapshot_vector=normalized["snapshot_vector"],
    )


def sqlite_publication_matches(connection: SqliteReadConnection, pin: ExpectedPublicationPin) -> bool:
    """Compare accepted identity inside the caller's candidate-read transaction."""
    ident = read_sqlite_context_publication(connection)
    return ident is not None and pin.matches_accepted(ident.pin_fields())


def storage_summary(
    connection: sqlite3.Connection, *, root_path: str
) -> CanonicalStorageSummaryRecord:
    """Project-summary counts; an unpublished graph has no repository row."""
    name_row = connection.execute("SELECT repository_name FROM graph_binding").fetchone()
    accepted = connection.execute("SELECT run_id FROM accepted_publication").fetchone()
    latest = None if accepted is None else int(accepted[0])

    def count(sql: str, params: tuple[object, ...] = ()) -> int:
        return int(connection.execute(sql, params).fetchone()[0])

    raw = count("SELECT count(*) FROM raw_observations")
    return canonical_storage_summary_from_payload(
        {
            "root_path": root_path,
            "repository_name": None if accepted is None or name_row is None else name_row[0],
            "latest_run_id": latest,
            "runs": count("SELECT count(*) FROM runs"),
            "files": count("SELECT count(*) FROM files"),
            "raw_observations": raw,
            "raw_observations_total": raw,
            "latest_run_raw_observations": count(
                "SELECT count(*) FROM raw_observations WHERE run_id = ?", (latest,)
            ),
            "canonical_nodes": count("SELECT count(*) FROM canonical_nodes"),
            "canonical_edges": count("SELECT count(*) FROM canonical_edges"),
            "canonical_evidence": count("SELECT count(*) FROM canonical_evidence"),
        }
    )


def search(
    connection: sqlite3.Connection,
    *,
    target: str,
    query: str,
    kind: str | None,
    path: str | None,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    """Node or file search with the PostgreSQL page contract (limit + 1 probe)."""
    require_accepted_publication(connection)
    pattern = "%" + escape_readback_like_pattern(query) + "%"
    if target == "nodes":
        filters = [
            "graph_key_version = 1",
            "(canonical_key LIKE :pattern ESCAPE '\\' OR kind LIKE :pattern ESCAPE '\\' "
            "OR display_name LIKE :pattern ESCAPE '\\')",
        ]
        if kind is not None:
            filters.append("kind = :kind")
        sql = (
            "WITH selected AS MATERIALIZED ("
            f"SELECT id, canonical_key FROM canonical_nodes WHERE {' AND '.join(filters)} "
            "ORDER BY canonical_key LIMIT :fetch OFFSET :offset) "
            "SELECT node.canonical_key, node.graph_key_version, node.kind, node.display_name, "
            "node.confidence, node.conflict, "
            "CASE WHEN (SELECT count(*) FROM selected) <> :fetch OR "
            "selected.canonical_key <> (SELECT max(canonical_key) FROM selected) "
            "THEN node.metadata_json END AS metadata_json, node.first_seen_run_id, node.last_seen_run_id "
            "FROM selected CROSS JOIN canonical_nodes node ON node.id = selected.id "
            "ORDER BY selected.canonical_key"
        )
    elif target == "files":
        filters = [
            "(path LIKE :pattern ESCAPE '\\' OR language LIKE :pattern ESCAPE '\\' "
            "OR role LIKE :pattern ESCAPE '\\')"
        ]
        if path is not None:
            filters.append("path = :path")
        sql = (
            "SELECT path, language, role, executable, generated FROM files "
            f"WHERE {' AND '.join(filters)} ORDER BY path LIMIT :fetch OFFSET :offset"
        )
    else:
        raise StorageSchemaError("search target must be nodes or files")
    with closing(connection.execute(
        sql,
        {"pattern": pattern, "kind": kind, "path": path, "fetch": limit + 1, "offset": offset},
    )) as rows:
        visible = islice(rows, limit)
        if target == "nodes":
            page = [node_payload(row) for row in visible]
        else:
            page = [
                {
                    "path": row[0],
                    "language": row[1],
                    "role": row[2],
                    "executable": bool(row[3]),
                    "generated": bool(row[4]),
                }
                for row in visible
            ]
        has_more = rows.fetchone() is not None
    return {"results": page, "total": offset + len(page), "has_more": has_more}


def observation_search_sql(*, kind: bool, path: bool) -> str:
    """The exact observation-search SQL; ``path = ?`` is served by the v2 path index."""
    filters = ["1 = 1", *(["kind = ?"] if kind else []), *(["path = ?"] if path else [])]
    return (
        "SELECT ordinal, kind, source_id, path, payload_json FROM raw_observations "
        f"WHERE {' AND '.join(filters)} ORDER BY run_id DESC, ordinal"
    )


def observation_search(
    connection: sqlite3.Connection,
    *,
    query: str,
    kind: str | None,
    path: str | None,
    limit: int,
    offset: int,
    include_raw: bool,
) -> dict[str, Any]:
    """Observation search with the PostgreSQL row shape, order and page contract.

    A row matches when the ASCII-folded query is a substring of the kind,
    source id, path or ``jsonb::text`` payload, which is the escaped
    ``%literal%`` ``ILIKE`` on a C-ctype database. ``metadata`` and the
    consented ``payload`` are the values a PostgreSQL JSON readback decodes.
    """
    require_accepted_publication(connection)
    needle = raw_payload.ascii_lower(query)
    filters = [value for value in (kind, path) if value is not None]
    sql = observation_search_sql(kind=kind is not None, path=path is not None)
    params: list[str | int] = list(filters)
    guaranteed_match = any(needle in raw_payload.ascii_lower(value) for value in filters)
    pending_offset = offset
    if guaranteed_match and 0 <= limit < 2**63 - 1 and 0 <= offset < 2**63:
        # Exact kind/path equality already proves membership for every SQL row.
        sql += " LIMIT ? OFFSET ?"
        params.extend((limit + 1, offset))
        pending_offset = 0
    rows = connection.execute(sql, params)
    skipped = 0
    page: list[dict[str, Any]] = []
    try:
        for ordinal, row_kind, source_id, row_path, text in rows:
            payload: Any = None
            header_matches = guaranteed_match or any(
                needle in raw_payload.ascii_lower(field) for field in (row_kind, source_id, row_path)
            )
            if not header_matches:
                payload = raw_payload.load(text)
                if not raw_payload.jsonb_contains_ascii_folded(payload, needle):
                    continue
            if skipped < pending_offset:
                skipped += 1
                continue
            if len(page) >= limit:
                return {"results": page, "total": offset + len(page), "has_more": True}
            # The header was sufficient to test membership. Decode only for emission.
            if header_matches:
                payload = raw_payload.load(text)
            metadata = payload.get("metadata") if isinstance(payload, dict) else None
            row: dict[str, Any] = {
                "ordinal": ordinal,
                "kind": row_kind,
                "source_id": source_id,
                "path": row_path,
                "metadata": None if metadata is None else raw_payload.jsonb_value(metadata),
            }
            if include_raw:
                row["payload"] = raw_payload.jsonb_value(payload)
            page.append(row)
    finally:
        rows.close()
    return {"results": page, "total": offset + len(page), "has_more": False}


def status_fields(connection: sqlite3.Connection) -> dict[str, Any]:
    """Refresh-status fields; publication identity comes from the accepted run."""
    accepted = connection.execute("SELECT run_id FROM accepted_publication").fetchone()
    if accepted is None:
        return {
            "repository_exists": False,
            "raw_observations": 0,
            "raw_observations_total": 0,
            "latest_run_raw_observations": 0,
            "canonical_nodes": 0,
            "canonical_edges": 0,
        }
    run = connection.execute(
        "SELECT id, status, started_at, finished_at, execution_route, "
        "portable_protocol_version, snapshot_manifest_id, extraction_receipt_id, "
        "publication_bundle_id, graph_candidate_id, snapshot_vector_json, "
        "family_receipts_json FROM runs WHERE id = ?",
        (int(accepted[0]),),
    ).fetchone()
    raw = int(connection.execute("SELECT count(*) FROM raw_observations").fetchone()[0])
    receipts = json.loads(run[11])
    return {
        "repository_exists": True,
        "latest_run_id": int(run[0]),
        "latest_run_status": run[1],
        "latest_run_started_at": run[2],
        "latest_run_finished_at": run[3],
        "raw_observations": raw,
        "raw_observations_total": raw,
        "latest_run_raw_observations": int(
            connection.execute(
                "SELECT count(*) FROM raw_observations WHERE run_id = ?", (int(run[0]),)
            ).fetchone()[0]
        ),
        "canonical_nodes": int(connection.execute("SELECT count(*) FROM canonical_nodes").fetchone()[0]),
        "canonical_edges": int(connection.execute("SELECT count(*) FROM canonical_edges").fetchone()[0]),
        "publication": {
            "execution_route": run[4],
            "protocol_version": run[5],
            "snapshot_manifest_id": run[6],
            "extraction_receipt_id": run[7],
            "publication_bundle_id": run[8],
            "graph_candidate_id": run[9],
            "source_binding_count": len(json.loads(run[10])),
            "family_counts": {family: int(item["count"]) for family, item in receipts.items()},
        },
    }


__all__ = ("observation_search", "observation_search_sql", "search", "status_fields", "storage_summary")
