"""Private PostgreSQL authority writer and SQL-eligibility seam for ADR 0232.

Binds one typed Rust authority per repository to a complete run, graph, binding,
four generations, witnessed identity, and completed-run census.
- ``write_rust_direct_authority`` requires a non-autocommit transaction and the
  repository publication lock (advisory class 19042 checked via ``pg_locks`` for
  ``repository_id <= 2**31 - 1``; high-ID row locks rely on caller lock). Never
  commits/rolls back; caller must roll back after any refusal.
- ``read_rust_direct_authority_eligibility`` runs ``READ ONLY``; the exported
  ``RUST_DIRECT_ELIGIBILITY_CTE_SQL`` itself gates ``eligible_rust_authority``
  on ``transaction_read_only = 'on'`` (0 rows / ``read_only_transaction_required``).
- ``witnessed_identity`` uses ``[A-Za-z0-9][A-Za-z0-9._:-]{0,127}`` (no ``--``),
  matching ``RustPilotController`` ``rp1.<16hex>`` for release-owner binding;
  ``graph_id`` adds a 128-char cap beyond ``config_graphs``.
- Residual trust limit (ADR 0155 D3, ADR 0232): refresh-role users are inside
  the trust boundary; DB checks enforce structure, not forged-row rejection.
"""

from __future__ import annotations

from collections.abc import Iterable
import hashlib
from typing import Any

from common_lore_index.storage._rust_direct_authority_records import (
    RUST_DIRECT_AUTHORITY_KIND as RUST_DIRECT_AUTHORITY_KIND,
    CompletedRunCensus as CompletedRunCensus,
    RustDirectAuthorityClaim as RustDirectAuthorityClaim,
    RustDirectAuthorityError as RustDirectAuthorityError,
    RustDirectAuthorityRecord as RustDirectAuthorityRecord,
    RustDirectEligibilityQuery as RustDirectEligibilityQuery,
    RustDirectEligibilityResult as RustDirectEligibilityResult,
    _generations,
    _positive_bigint,
)
from common_lore_index.storage._rust_direct_authority_sql import (
    RUST_DIRECT_AUTHORITY_WRITE_SQL as RUST_DIRECT_AUTHORITY_WRITE_SQL,
    RUST_DIRECT_ELIGIBILITY_CTE_SQL as RUST_DIRECT_ELIGIBILITY_CTE_SQL,
    RUST_DIRECT_ELIGIBILITY_QUERY_SQL as RUST_DIRECT_ELIGIBILITY_QUERY_SQL,
)
from common_lore_index.storage.authority import PublicationGenerations

_WRITE_REFUSAL_MESSAGES: dict[str, str] = {
    "publication_lock_required": "caller does not hold the repository publication lock",
    "coordinator_authority_retained": "graph has retained coordinator publication authority",
    "portable_history_retained": "graph has retained portable publication history",
    "run_not_in_repository": "named run does not belong to the target repository",
    "run_not_complete": "named run is not complete",
    "run_has_portable_receipt": "named run carries a portable publication receipt",
    "run_generation_mismatch": "named run generations do not match the Rust authority claim",
    "run_not_latest": "named run is not the latest completed run for the repository",
    "authority_census_drift": "existing Rust direct authority matches the claim but the completed-run census changed",
    "authority_conflict": "existing Rust direct authority conflicts with the requested run",
}
WRITE_REFUSAL_REASONS = frozenset(_WRITE_REFUSAL_MESSAGES)
ELIGIBILITY_REFUSAL_REASONS = frozenset(
    (
        "repository_missing",
        "coordinator_authority_retained",
        "portable_history_retained",
        "authority_absent",
        "authority_kind_mismatch",
        "graph_binding_mismatch",
        "authority_run_mismatch",
        "stale_authority_run",
        "stale_completed_run_census",
        "stale_expected_pin",
    )
)


def completed_run_census_sha256(completed_run_ids: Iterable[int]) -> str:
    validated = sorted(
        {
            _positive_bigint(r, "run_id", "invalid_completed_run_census")
            for r in completed_run_ids
        }
    )
    if not validated:
        raise RustDirectAuthorityError(
            "invalid_completed_run_census",
            "completed run census requires at least one run",
        )
    return (
        "sha256:"
        + hashlib.sha256(
            ",".join(str(v) for v in validated).encode("utf-8")
        ).hexdigest()
    )


def write_rust_direct_authority(
    connection: Any, claim: RustDirectAuthorityClaim
) -> RustDirectAuthorityRecord:
    """Persist one Rust authority inside caller's locked tx; caller must roll back on refusal."""
    raw_claim: object = claim
    if not isinstance(raw_claim, RustDirectAuthorityClaim):
        raise RustDirectAuthorityError(
            "invalid_authority_claim", "claim must be a RustDirectAuthorityClaim"
        )
    params = raw_claim.sql_params()
    if getattr(connection, "autocommit", False) is True:
        raise RustDirectAuthorityError(
            "caller_transaction_required",
            "caller-managed non-autocommit transaction required",
        )
    row = connection.execute(RUST_DIRECT_AUTHORITY_WRITE_SQL, params).fetchone()
    if not isinstance(row, tuple) or len(row) != 13:
        raise RustDirectAuthorityError(
            "malformed_authority_row", "unexpected Rust authority write result"
        )
    if row[0] != "ok":
        if isinstance(row[0], str) and row[0] in _WRITE_REFUSAL_MESSAGES:
            raise RustDirectAuthorityError(row[0], _WRITE_REFUSAL_MESSAGES[row[0]])
        raise RustDirectAuthorityError(
            "malformed_authority_row", "unknown Rust authority write gate status"
        )
    if row[1] is None:
        raise RustDirectAuthorityError(
            "authority_conflict", _WRITE_REFUSAL_MESSAGES["authority_conflict"]
        )
    return _record_from_columns(row[1:])


def read_rust_direct_authority_eligibility(
    connection: Any, query: RustDirectEligibilityQuery
) -> RustDirectEligibilityResult:
    """Evaluate persisted binding, highest completed run, and census in one query."""
    raw_query: object = query
    if not isinstance(raw_query, RustDirectEligibilityQuery):
        raise RustDirectAuthorityError(
            "invalid_eligibility_query", "query must be a RustDirectEligibilityQuery"
        )
    row = _execute_read_only_fetchone(
        connection, RUST_DIRECT_ELIGIBILITY_QUERY_SQL, raw_query.sql_params()
    )
    if not isinstance(row, tuple) or len(row) != 17:
        raise RustDirectAuthorityError(
            "malformed_eligibility_row", "unexpected Rust eligibility query result"
        )
    if row[0] != "on":
        raise RustDirectAuthorityError(
            "read_only_transaction_required",
            "eligibility readback requires a read-only transaction",
        )
    status = row[1]
    if status != "eligible" and status not in ELIGIBILITY_REFUSAL_REASONS:
        raise RustDirectAuthorityError(
            "malformed_eligibility_row", "unknown Rust eligibility status"
        )
    repo_id = (
        None
        if row[2] is None
        else _positive_bigint(row[2], "repository_id", "malformed_eligibility_row")
    )
    census = _parse_census(row[3], row[4], row[5])
    if status != "eligible":
        if any(v is not None for v in row[6:]):
            raise RustDirectAuthorityError(
                "malformed_eligibility_row",
                "ineligible result carried authority fields",
            )
        return RustDirectEligibilityResult(False, status, repo_id, None, census)
    if repo_id is None or census is None or any(v is None for v in row[6:]):
        raise RustDirectAuthorityError(
            "malformed_eligibility_row", "eligible result is missing authority fields"
        )
    record = _record_from_columns((repo_id, *row[6:]))
    if not _record_matches_query_and_census(record, query, repo_id, census):
        raise RustDirectAuthorityError(
            "malformed_eligibility_row",
            "eligible row violated Rust authority invariants",
        )
    return RustDirectEligibilityResult(
        True, "eligible", repository_id=repo_id, authority=record, current_census=census
    )


def _execute_read_only_fetchone(
    connection: Any, sql: str, params: dict[str, object]
) -> Any:
    if getattr(connection, "autocommit", False) is not True and callable(
        getattr(connection, "transaction", None)
    ):
        status: Any = getattr(
            getattr(connection, "info", None), "transaction_status", None
        )
        if status is not None and (
            status == 0 or getattr(status, "name", None) == "IDLE"
        ):
            with connection.transaction():
                connection.execute("SET TRANSACTION READ ONLY")
                return connection.execute(sql, params).fetchone()
    return connection.execute(sql, params).fetchone()


def _record_matches_query_and_census(
    rec: RustDirectAuthorityRecord,
    q: RustDirectEligibilityQuery,
    repo_id: int,
    census: CompletedRunCensus,
) -> bool:
    return (
        rec.repository_id == repo_id
        and (q.repository_id is None or repo_id == q.repository_id)
        and rec.authority_kind == q.authority_kind
        and rec.graph_id == q.graph_id
        and rec.binding_id == q.binding_id
        and rec.run_id == census.max_completed_run_id
        and rec.completed_run_count == census.completed_run_count
        and rec.completed_run_census_sha256 == census.completed_run_census_sha256
        and (q.expected_run_id is None or rec.run_id == q.expected_run_id)
        and (
            q.expected_config_generation is None
            or rec.generations.config_generation == q.expected_config_generation
        )
        and (
            q.expected_generations is None or rec.generations == q.expected_generations
        )
        and (
            q.expected_witnessed_identity is None
            or rec.witnessed_identity == q.expected_witnessed_identity
        )
        and (
            q.expected_completed_run_count is None
            or rec.completed_run_count == q.expected_completed_run_count
        )
        and (
            q.expected_completed_run_census_sha256 is None
            or rec.completed_run_census_sha256 == q.expected_completed_run_census_sha256
        )
    )


def _record_from_columns(columns: tuple[Any, ...]) -> RustDirectAuthorityRecord:
    if len(columns) != 12 or any(v is None for v in columns):
        raise RustDirectAuthorityError(
            "malformed_authority_row", "incomplete Rust authority row"
        )
    generations = _generations(
        PublicationGenerations(columns[5], columns[6], columns[7], columns[8]),
        "malformed_authority_row",
    )
    return RustDirectAuthorityRecord(
        columns[0],
        columns[1],
        columns[2],
        columns[3],
        columns[4],
        generations,
        columns[9],
        columns[10],
        columns[11],
    ).validate()


def _parse_census(count: Any, max_id: Any, digest: Any) -> CompletedRunCensus | None:
    if (
        (
            count is None
            or (isinstance(count, int) and not isinstance(count, bool) and count == 0)
        )
        and max_id is None
        and digest is None
    ):
        return None
    try:
        return CompletedRunCensus(count, max_id, digest).validate()
    except RustDirectAuthorityError:
        raise RustDirectAuthorityError(
            "malformed_eligibility_row", "invalid completed run census row"
        ) from None


__all__ = (
    "CompletedRunCensus",
    "ELIGIBILITY_REFUSAL_REASONS",
    "RUST_DIRECT_AUTHORITY_KIND",
    "RUST_DIRECT_AUTHORITY_WRITE_SQL",
    "RUST_DIRECT_ELIGIBILITY_CTE_SQL",
    "RUST_DIRECT_ELIGIBILITY_QUERY_SQL",
    "RustDirectAuthorityClaim",
    "RustDirectAuthorityError",
    "RustDirectAuthorityRecord",
    "RustDirectEligibilityQuery",
    "RustDirectEligibilityResult",
    "WRITE_REFUSAL_REASONS",
    "completed_run_census_sha256",
    "read_rust_direct_authority_eligibility",
    "write_rust_direct_authority",
)
