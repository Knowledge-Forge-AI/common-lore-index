"""Unit tests for ADR 0232 Rust direct authority persistence and SQL eligibility."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.storage import default_rdbms_root, discover_migrations
from common_lore_index.storage.authority import PublicationGenerations
from common_lore_index.storage.rust_direct_authority import (
    CompletedRunCensus,
    ELIGIBILITY_REFUSAL_REASONS,
    RUST_DIRECT_AUTHORITY_KIND,
    RUST_DIRECT_AUTHORITY_WRITE_SQL,
    RUST_DIRECT_ELIGIBILITY_CTE_SQL,
    RUST_DIRECT_ELIGIBILITY_QUERY_SQL,
    RustDirectAuthorityClaim,
    RustDirectAuthorityError,
    RustDirectAuthorityRecord,
    RustDirectEligibilityQuery,
    WRITE_REFUSAL_REASONS,
    completed_run_census_sha256,
    read_rust_direct_authority_eligibility,
    write_rust_direct_authority,
)

_BINDING = "bind1:" + "a" * 64
_REPO_IDENTITY = "repo1:rust-isolated-demo"
_WITNESSED = "rp1.0123456789abcdef"


def _gens(tag: str = "1") -> PublicationGenerations:
    return PublicationGenerations(
        source_generation="sg1:" + tag * 64,
        config_generation="cg1:" + tag * 64,
        extractor_generation="eg1:" + tag * 64,
        canonicalizer_generation="kg1:" + tag * 64,
    )


def _claim(**overrides: Any) -> RustDirectAuthorityClaim:
    base = RustDirectAuthorityClaim(
        repository_id=7,
        run_id=12,
        graph_id="rust-demo",
        binding_id=_BINDING,
        generations=_gens("1"),
        witnessed_identity=_WITNESSED,
    )
    return replace(base, **overrides)


def _query(**overrides: Any) -> RustDirectEligibilityQuery:
    base = RustDirectEligibilityQuery(
        graph_id="rust-demo",
        binding_id=_BINDING,
        repository_id=7,
    )
    return replace(base, **overrides)


class _Cursor:
    def __init__(self, row: Any) -> None:
        self._row = row

    def fetchone(self) -> Any:
        return self._row


class _FakeConnection:
    def __init__(
        self,
        row: Any = None,
        *,
        error: Exception | None = None,
        autocommit: bool = False,
        tx_status: int | None = None,
    ) -> None:
        self._row = row
        self._error = error
        self.autocommit = autocommit
        self.info = None if tx_status is None else SimpleNamespace(transaction_status=tx_status)
        self.calls: list[tuple[str, Any]] = []
        self.tx_entered = 0
        self.tx_exited = 0

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.tx_entered += 1
        try:
            yield
        finally:
            self.tx_exited += 1

    def execute(self, sql: str, params: Any = None) -> _Cursor:
        self.calls.append((sql, params))
        if self._error is not None:
            raise self._error
        return _Cursor(self._row)

    def commit(self) -> None:
        raise AssertionError("storage seam must never commit caller transaction")

    def rollback(self) -> None:
        raise AssertionError("storage seam must never rollback caller transaction")


def test_migration_is_discovered_forward_only_additive_and_trigger_free() -> None:
    migrations = discover_migrations(default_rdbms_root())
    matches = [
        migration
        for migration in migrations
        if migration.relative_path == "2026/11/27-001-cloe-rust-direct-authority.sql"
    ]
    assert len(matches) == 1
    migration = matches[0]
    assert migration.changeset_id == "slair:2026_11_27-001-cloe-rust-direct-authority"
    sql = migration.path.read_text(encoding="utf-8")
    lower = sql.lower()
    assert "--rollback" not in lower
    assert "create trigger" not in lower
    assert "execute function" not in lower
    assert "execute procedure" not in lower
    assert "portable_stage_id" not in lower
    assert "execution_route" not in lower
    for token in (
        "runs_repository_id_id_key UNIQUE (repository_id, id)",
        "CREATE TABLE public.rust_direct_authority",
        "rust_direct_authority_run_fk",
        "FOREIGN KEY (repository_id, run_id)",
        "REFERENCES public.runs(repository_id, id)",
        "authority_kind = 'rust-direct-v1'",
        "completed_run_count BIGINT NOT NULL",
        "completed_run_census_sha256 TEXT NOT NULL",
    ):
        assert token in sql


@pytest.mark.parametrize("bad_id", [True, False, 0, -1, 2**63, "7", None])
def test_claim_rejects_invalid_bigint_ids_before_sql(bad_id: Any) -> None:
    conn = _FakeConnection()
    with pytest.raises(RustDirectAuthorityError) as repo_err:
        write_rust_direct_authority(conn, _claim(repository_id=bad_id))
    assert repo_err.value.code == "invalid_authority_claim"
    with pytest.raises(RustDirectAuthorityError) as run_err:
        write_rust_direct_authority(conn, _claim(run_id=bad_id))
    assert run_err.value.code == "invalid_authority_claim"
    assert conn.calls == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("graph_id", ""),
        ("graph_id", "Upper"),
        ("graph_id", "-leading"),
        ("graph_id", "rust-demo\n"),
        ("graph_id", "a" * 129),
        ("binding_id", "bind1:" + "A" * 64),
        ("binding_id", "bind2:" + "a" * 64),
        ("binding_id", "bind1:" + "a" * 63),
        ("binding_id", _BINDING + "\n"),
        ("witnessed_identity", ""),
        ("witnessed_identity", "rp1--inject"),
        ("witnessed_identity", "bad space"),
        ("witnessed_identity", "rp1.1234\n"),
        ("witnessed_identity", "w" * 129),
        ("authority_kind", "portable-worker-v1"),
        ("generations", "not-generations"),
        ("generations", PublicationGenerations("bad", "cg1:1", "eg1:1", "kg1:1")),
    ],
)
def test_claim_rejects_invalid_identifiers_and_generations_before_sql(field: str, value: Any) -> None:
    conn = _FakeConnection()
    with pytest.raises(RustDirectAuthorityError) as caught:
        write_rust_direct_authority(conn, _claim(**{field: value}))
    assert caught.value.code == "invalid_authority_claim"
    assert conn.calls == []


def test_completed_run_census_sha256_is_canonical_and_rejects_invalid_inputs() -> None:
    d1 = completed_run_census_sha256([5, 2, 5, 1])
    d2 = completed_run_census_sha256([1, 2, 5])
    assert d1 == d2
    assert d1.startswith("sha256:") and len(d1) == 71
    assert d1 != completed_run_census_sha256([1, 5])
    with pytest.raises(RustDirectAuthorityError) as empty_err:
        completed_run_census_sha256([])
    assert empty_err.value.code == "invalid_completed_run_census"
    with pytest.raises(RustDirectAuthorityError) as bool_err:
        completed_run_census_sha256([True])
    assert bool_err.value.code == "invalid_completed_run_census"


def test_writer_uses_caller_transaction_and_returns_validated_record() -> None:
    census_digest = completed_run_census_sha256([4, 12])
    g = _gens("1")
    row = (
        "ok", 7, RUST_DIRECT_AUTHORITY_KIND, 12, "rust-demo", _BINDING,
        g.source_generation, g.config_generation, g.extractor_generation,
        g.canonicalizer_generation, _WITNESSED, 2, census_digest,
    )
    conn = _FakeConnection(row=row)
    record = write_rust_direct_authority(conn, _claim())
    assert record == RustDirectAuthorityRecord(
        repository_id=7, authority_kind=RUST_DIRECT_AUTHORITY_KIND, run_id=12,
        graph_id="rust-demo", binding_id=_BINDING, generations=g,
        witnessed_identity=_WITNESSED, completed_run_count=2,
        completed_run_census_sha256=census_digest,
    )
    assert len(conn.calls) == 1
    assert conn.calls[0][0] == RUST_DIRECT_AUTHORITY_WRITE_SQL
    assert conn.calls[0][1] == _claim().sql_params()
    assert conn.tx_entered == 0
    assert {"publication_lock_required", "authority_census_drift"} <= WRITE_REFUSAL_REASONS
    for token in (
        "pg_catalog.pg_locks",
        "19042::oid",
        "publication_lock_required",
        "existing_authority",
        "authority_census_drift",
    ):
        assert token in RUST_DIRECT_AUTHORITY_WRITE_SQL


def test_writer_refuses_autocommit_and_invalid_claim_type_before_sql() -> None:
    conn = _FakeConnection(autocommit=True)
    with pytest.raises(RustDirectAuthorityError) as auto_err:
        write_rust_direct_authority(conn, _claim())
    assert auto_err.value.code == "caller_transaction_required"
    bad_claim: Any = "not-a-claim"
    with pytest.raises(RustDirectAuthorityError) as type_err:
        write_rust_direct_authority(conn, bad_claim)
    assert type_err.value.code == "invalid_authority_claim"
    bad_query: Any = "not-a-query"
    with pytest.raises(RustDirectAuthorityError) as qtype_err:
        read_rust_direct_authority_eligibility(conn, bad_query)
    assert qtype_err.value.code == "invalid_eligibility_query"
    assert conn.calls == []


@pytest.mark.parametrize("reason", sorted(WRITE_REFUSAL_REASONS - {"authority_conflict"}))
def test_writer_maps_every_sql_gate_refusal_and_conflict(reason: str) -> None:
    conn = _FakeConnection(row=(reason,) + (None,) * 12)
    with pytest.raises(RustDirectAuthorityError) as caught:
        write_rust_direct_authority(conn, _claim())
    assert caught.value.code == reason

    conflict_conn = _FakeConnection(row=("ok",) + (None,) * 12)
    with pytest.raises(RustDirectAuthorityError) as conflict_err:
        write_rust_direct_authority(conflict_conn, _claim())
    assert conflict_err.value.code == "authority_conflict"


def test_writer_rejects_malformed_rows_and_preserves_driver_errors() -> None:
    for bad_row in (None, ("ok",), ("unexpected_code",) + (None,) * 12):
        with pytest.raises(RustDirectAuthorityError) as caught:
            write_rust_direct_authority(_FakeConnection(row=bad_row), _claim())
        assert caught.value.code == "malformed_authority_row"

    class _DriverFailure(RuntimeError):
        sqlstate = "40001"

    driver_err = _DriverFailure("serialization failure")
    with pytest.raises(_DriverFailure) as caught_driver:
        write_rust_direct_authority(_FakeConnection(error=driver_err), _claim())
    assert caught_driver.value is driver_err


@pytest.mark.parametrize(
    "bad_query",
    [
        RustDirectEligibilityQuery(graph_id="rust-demo", binding_id=_BINDING),
        _query(repository_identity="not-a-repo-id"),
        _query(repository_identity=_REPO_IDENTITY + "\n"),
        _query(graph_id="BadGraph"),
        _query(binding_id="bind1:short"),
        _query(expected_run_id=0),
        _query(expected_witnessed_identity="bad--id"),
        _query(expected_completed_run_count=0),
        _query(expected_completed_run_census_sha256="sha256:short"),
    ],
)
def test_eligibility_query_validation_rejects_invalid_inputs_before_sql(
    bad_query: RustDirectEligibilityQuery,
) -> None:
    conn = _FakeConnection()
    with pytest.raises(RustDirectAuthorityError) as caught:
        read_rust_direct_authority_eligibility(conn, bad_query)
    assert caught.value.code == "invalid_eligibility_query"
    assert conn.calls == []


def test_eligibility_read_uses_read_only_transaction_for_idle_connection_and_checks_single_statement() -> None:
    digest = completed_run_census_sha256([12])
    g = _gens("2")
    row = (
        "on", "eligible", 7, 1, 12, digest,
        RUST_DIRECT_AUTHORITY_KIND, 12, "rust-demo", _BINDING,
        g.source_generation, g.config_generation, g.extractor_generation,
        g.canonicalizer_generation, _WITNESSED, 1, digest,
    )
    conn = _FakeConnection(row=row, tx_status=0)
    query = _query(repository_identity=_REPO_IDENTITY, expected_run_id=12, expected_generations=g)
    result = read_rust_direct_authority_eligibility(conn, query)
    assert result.eligible is True
    assert result.status == "eligible"
    assert result.current_census == CompletedRunCensus(1, 12, digest)
    assert result.authority is not None
    assert result.authority.pin_query(repository_identity=_REPO_IDENTITY).expected_run_id == 12
    assert (conn.tx_entered, conn.tx_exited) == (1, 1)
    assert [sql for sql, _ in conn.calls] == ["SET TRANSACTION READ ONLY", RUST_DIRECT_ELIGIBILITY_QUERY_SQL]
    assert conn.calls[1][1] == query.sql_params()
    for cte in (
        "matched_repo",
        "coordinator_authority",
        "completed_census",
        "persisted_authority",
        "eligible_rust_authority",
        "transaction_read_only",
        "read_only_transaction_required",
    ):
        assert cte in RUST_DIRECT_ELIGIBILITY_CTE_SQL


def test_eligibility_read_requires_read_only_transaction_when_already_in_transaction() -> None:
    conn = _FakeConnection(row=("off", "authority_absent", 7, 0, None, None) + (None,) * 11, tx_status=2)
    with pytest.raises(RustDirectAuthorityError) as caught:
        read_rust_direct_authority_eligibility(conn, _query())
    assert caught.value.code == "read_only_transaction_required"
    assert conn.tx_entered == 0
    assert len(conn.calls) == 1


@pytest.mark.parametrize("reason", sorted(ELIGIBILITY_REFUSAL_REASONS))
def test_eligibility_read_maps_every_refusal_status(reason: str) -> None:
    digest = completed_run_census_sha256([5, 12])
    row = ("on", reason, None if reason == "repository_missing" else 7, 2, 12, digest) + (None,) * 11
    result = read_rust_direct_authority_eligibility(_FakeConnection(row=row), _query())
    assert result.eligible is False
    assert result.status == reason
    assert result.authority is None
    assert result.current_census == CompletedRunCensus(2, 12, digest)


def test_eligibility_read_fails_closed_on_invariant_or_shape_drift() -> None:
    digest = completed_run_census_sha256([12])
    g = _gens("3")
    # Row claims eligible, but graph_id disagrees with query.
    bad_eligible = (
        "on", "eligible", 7, 1, 12, digest,
        RUST_DIRECT_AUTHORITY_KIND, 12, "other-graph", _BINDING,
        g.source_generation, g.config_generation, g.extractor_generation,
        g.canonicalizer_generation, _WITNESSED, 1, digest,
    )
    with pytest.raises(RustDirectAuthorityError) as mismatch_err:
        read_rust_direct_authority_eligibility(_FakeConnection(row=bad_eligible), _query())
    assert mismatch_err.value.code == "malformed_eligibility_row"

    # Ineligible row illegally carries authority data.
    bad_ineligible = ("on", "stale_authority_run", 7, 1, 12, digest, RUST_DIRECT_AUTHORITY_KIND) + (None,) * 10
    with pytest.raises(RustDirectAuthorityError) as leak_err:
        read_rust_direct_authority_eligibility(_FakeConnection(row=bad_ineligible), _query())
    assert leak_err.value.code == "malformed_eligibility_row"
