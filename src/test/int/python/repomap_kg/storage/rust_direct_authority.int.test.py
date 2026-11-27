"""Disposable PostgreSQL integration tests for ADR 0232 Rust direct authority."""

from __future__ import annotations

from collections.abc import Sequence
import psycopg
from psycopg.conninfo import make_conninfo
import pytest

from common_lore_index.storage import (
    GraphSchemaStatus, apply_migrations, default_rdbms_root, discover_migrations, graph_schema_readiness,
)
from common_lore_index.storage._repository_publication_lock import acquire_publication_lock
from common_lore_index.storage._schema_migrations import _migration_script
from common_lore_index.storage.authority import PublicationGenerations
from common_lore_index.storage.psql import run_psql
from common_lore_index.storage.readback_driver import _psycopg_connection_params_from_psql_args
from common_lore_index.storage.rust_direct_authority import (
    RUST_DIRECT_AUTHORITY_KIND, RUST_DIRECT_ELIGIBILITY_CTE_SQL, RustDirectAuthorityClaim,
    RustDirectAuthorityError, RustDirectEligibilityQuery, completed_run_census_sha256,
    read_rust_direct_authority_eligibility, write_rust_direct_authority,
)
from common_lore_index_test_support.postgres_harness import require_postgres_binaries, temporary_postgres

_LOCK_CLASS = 19042
_BINDING_A, _BINDING_B = "bind1:" + "a" * 64, "bind1:" + "b" * 64
_WITNESSED_1, _WITNESSED_2 = "rp1.0123456789abcdef", "rp1.fedcba9876543210"
_REPO_ID_A, _REPO_ID_B = "repo1:rust-direct-a", "repo1:rust-direct-b"


def _gens(tag: str) -> PublicationGenerations:
    return PublicationGenerations(
        "sg1:" + tag * 64, "cg1:" + tag * 64, "eg1:" + tag * 64, "kg1:" + tag * 64,
    )


def _connect(psql_args: Sequence[str]) -> psycopg.Connection[tuple[object, ...]]:
    return psycopg.connect(make_conninfo(**_psycopg_connection_params_from_psql_args(psql_args)))


def _insert_repo(conn: psycopg.Connection[tuple[object, ...]], name: str, root: str, identity: str) -> int:
    row = conn.execute(
        "INSERT INTO public.repositories(name, root_path, repository_identity) VALUES (%s, %s, %s) RETURNING id",
        (name, root, identity),
    ).fetchone()
    assert row is not None and isinstance(row[0], int)
    return row[0]


def _insert_run(
    conn: psycopg.Connection[tuple[object, ...]], repo_id: int, *, status: str = "complete",
    generations: PublicationGenerations | None = None, job_id: str | None = None,
    attempt: int | None = None, portable: bool = False,
) -> int:
    if portable:
        assert generations is not None and job_id is not None and attempt is not None
        row = conn.execute(
            "INSERT INTO public.runs(repository_id, status, finished_at, publication_job_id, "
            "publication_attempt, source_generation, config_generation, extractor_generation, "
            "canonicalizer_generation, execution_route, snapshot_manifest_id, snapshot_vector_json, "
            "extraction_receipt_id, publication_bundle_id, graph_candidate_id, resolver_identity, "
            "portable_canonicalizer_identity, semantic_contract_identity, quality_rule_identity, "
            "portable_protocol_version, worker_capability_identity, portable_stage_id, "
            "portable_execution_mode, portable_singleton_fencing_epoch, "
            "portable_graph_lease_fencing_epoch, family_receipts_json) "
            "VALUES (%s, %s, CASE WHEN %s = 'complete' THEN now() ELSE NULL END, %s, %s, %s, %s, %s, %s, "
            "'portable-worker-v1', %s, '[]', %s, %s, %s, 'resolver1:r', 'canon1:c', 'semantic1:s', "
            "'quality1:q', '1.0', 'cap1:w', 'stage-portable', 'direct', 0, 0, '{}') RETURNING id",
            (repo_id, status, status, job_id, attempt, *generations.values(),
             "snapmanifest1:" + "1" * 64, "receipt1:" + "2" * 64, "bundle1:" + "3" * 64, "cand1:" + "4" * 64),
        ).fetchone()
    elif generations is not None:
        assert job_id is not None and attempt is not None
        row = conn.execute(
            "INSERT INTO public.runs(repository_id, status, finished_at, publication_job_id, "
            "publication_attempt, source_generation, config_generation, extractor_generation, "
            "canonicalizer_generation) VALUES (%s, %s, CASE WHEN %s = 'complete' THEN now() ELSE NULL END, "
            "%s, %s, %s, %s, %s, %s) RETURNING id",
            (repo_id, status, status, job_id, attempt, *generations.values()),
        ).fetchone()
    else:
        row = conn.execute(
            "INSERT INTO public.runs(repository_id, status, finished_at) "
            "VALUES (%s, %s, CASE WHEN %s = 'complete' THEN now() ELSE NULL END) RETURNING id",
            (repo_id, status, status),
        ).fetchone()
    assert row is not None and isinstance(row[0], int)
    return row[0]


def _raw_insert_authority(
    conn: psycopg.Connection[tuple[object, ...]], repo_id: int, run_id: int,
    graph_id: str, binding_id: str, gens: PublicationGenerations,
) -> None:
    conn.execute(
        "INSERT INTO public.rust_direct_authority(repository_id, authority_kind, run_id, graph_id, "
        "binding_id, source_generation, config_generation, extractor_generation, "
        "canonicalizer_generation, witnessed_identity, completed_run_count, completed_run_census_sha256) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1, %s)",
        (repo_id, RUST_DIRECT_AUTHORITY_KIND, run_id, graph_id, binding_id,
         *gens.values(), _WITNESSED_1, completed_run_census_sha256([run_id])),
    )


def _insert_coordinator_claim(
    conn: psycopg.Connection[tuple[object, ...]], repo_id: int, gens: PublicationGenerations, job_id: str,
) -> None:
    conn.execute(
        "INSERT INTO public.graph_publication_authority(repository_id, singleton_fencing_epoch, "
        "graph_lease_fencing_epoch, job_id, attempt, coordinator_instance_id, source_generation, "
        "config_generation, extractor_generation, canonicalizer_generation, last_stage_id, last_run_id) "
        "VALUES (%s, 1, 1, %s, 1, 'coord-1', %s, %s, %s, %s, 'fence', NULL)",
        (repo_id, job_id, *gens.values()),
    )


def test_forward_migration_constraints_and_unchanged_ordinary_runs() -> None:
    require_postgres_binaries()
    migrations = discover_migrations(default_rdbms_root())
    target = "2026/11/27-001-cloe-rust-direct-authority.sql"
    indices = [idx for idx, item in enumerate(migrations) if item.relative_path == target]
    assert len(indices) == 1
    target_idx = indices[0]

    with temporary_postgres() as postgres:
        pre_sql = _migration_script(migrations[:target_idx], initialize_ledger=True)
        run_psql([postgres.psql_command, *postgres.psql_args, "-v", "ON_ERROR_STOP=1"], input_text=pre_sql)
        behind = graph_schema_readiness(default_rdbms_root(), postgres.psql_args, psql_command=postgres.psql_command)
        assert (behind.status, behind.applied_count) == (GraphSchemaStatus.BEHIND, target_idx)

        apply_migrations(default_rdbms_root(), postgres.psql_args, psql_command=postgres.psql_command)
        current = graph_schema_readiness(default_rdbms_root(), postgres.psql_args, psql_command=postgres.psql_command)
        assert current.status is GraphSchemaStatus.CURRENT

        with _connect(postgres.psql_args) as conn:
            trigger_row = conn.execute(
                "SELECT count(*) FROM pg_catalog.pg_trigger t "
                "JOIN pg_catalog.pg_class c ON c.oid = t.tgrelid "
                "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relname IN ('runs', 'rust_direct_authority') "
                "AND NOT t.tgisinternal"
            ).fetchone()
            assert trigger_row == (0,)

            repo_a = _insert_repo(conn, "repo-a", "/virtual/a", _REPO_ID_A)
            repo_b = _insert_repo(conn, "repo-b", "/virtual/b", _REPO_ID_B)
            legacy_run = _insert_run(conn, repo_a, status="complete")
            portable_run = _insert_run(
                conn, repo_a, status="complete", generations=_gens("1"),
                job_id="portable-job-1", attempt=1, portable=True,
            )
            run_b = _insert_run(conn, repo_b, status="complete", generations=_gens("2"), job_id="direct-b-1", attempt=1)
            conn.commit()
            assert legacy_run < portable_run

            with pytest.raises(psycopg.errors.ForeignKeyViolation):
                _raw_insert_authority(conn, repo_a, run_b, "rust-a", _BINDING_A, _gens("2"))
            conn.rollback()

            with pytest.raises(psycopg.errors.CheckViolation):
                _raw_insert_authority(conn, repo_b, run_b, "BAD_GRAPH", _BINDING_B, _gens("2"))
            conn.rollback()


def test_writer_transaction_rollback_lock_and_write_refusals() -> None:
    require_postgres_binaries()
    with temporary_postgres() as postgres:
        apply_migrations(default_rdbms_root(), postgres.psql_args, psql_command=postgres.psql_command)
        with _connect(postgres.psql_args) as writer, _connect(postgres.psql_args) as reader:
            repo_a = _insert_repo(writer, "repo-a", "/virtual/a", _REPO_ID_A)
            repo_b = _insert_repo(writer, "repo-b", "/virtual/b", _REPO_ID_B)
            writer.commit()

            # 1. Failed first publication rolls back atomically.
            acquire_publication_lock(writer, repo_a, legacy_class=_LOCK_CLASS)
            g1, g2 = _gens("1"), _gens("2")
            rolled_run = _insert_run(writer, repo_a, status="complete", generations=g1, job_id="direct-1", attempt=1)
            rec_rolled = write_rust_direct_authority(
                writer, RustDirectAuthorityClaim(repo_a, rolled_run, "rust-a", _BINDING_A, g1, _WITNESSED_1)
            )
            assert (rec_rolled.run_id, rec_rolled.completed_run_count) == (rolled_run, 1)
            writer.rollback()

            q_a = RustDirectEligibilityQuery(graph_id="rust-a", binding_id=_BINDING_A, repository_id=repo_a)
            absent = read_rust_direct_authority_eligibility(reader, q_a)
            assert (absent.eligible, absent.status, absent.authority) == (False, "authority_absent", None)

            # 2. Committed publication is eligible via id, identity, and exact pin.
            acquire_publication_lock(writer, repo_a, legacy_class=_LOCK_CLASS)
            run1 = _insert_run(writer, repo_a, status="complete", generations=g1, job_id="direct-1", attempt=1)
            claim1 = RustDirectAuthorityClaim(repo_a, run1, "rust-a", _BINDING_A, g1, _WITNESSED_1)
            rec1 = write_rust_direct_authority(writer, claim1)
            writer.commit()
            assert rec1.completed_run_census_sha256 == completed_run_census_sha256([run1])

            res_id = read_rust_direct_authority_eligibility(reader, q_a)
            res_ident = read_rust_direct_authority_eligibility(
                reader, RustDirectEligibilityQuery(graph_id="rust-a", binding_id=_BINDING_A, repository_identity=_REPO_ID_A)
            )
            res_pin = read_rust_direct_authority_eligibility(reader, rec1.pin_query(repository_identity=_REPO_ID_A))
            assert res_id.eligible and res_id.authority == rec1
            assert res_ident.eligible and res_ident.authority == rec1
            assert res_pin.eligible and res_pin.authority == rec1

            # 3. Failed second publication preserves run1 authority untouched.
            acquire_publication_lock(writer, repo_a, legacy_class=_LOCK_CLASS)
            run2_fail = _insert_run(writer, repo_a, status="complete", generations=g2, job_id="direct-2", attempt=1)
            rec2_fail = write_rust_direct_authority(
                writer, RustDirectAuthorityClaim(repo_a, run2_fail, "rust-a", _BINDING_A, g2, _WITNESSED_2)
            )
            assert (rec2_fail.run_id, rec2_fail.completed_run_count) == (run2_fail, 2)
            writer.rollback()
            preserved = read_rust_direct_authority_eligibility(reader, rec1.pin_query())
            assert preserved.eligible and preserved.authority == rec1

            # 4. Idempotent replay succeeds; conflicting metadata for same run refuses.
            acquire_publication_lock(writer, repo_a, legacy_class=_LOCK_CLASS)
            assert write_rust_direct_authority(writer, claim1) == rec1
            with pytest.raises(RustDirectAuthorityError) as conflict_err:
                write_rust_direct_authority(
                    writer, RustDirectAuthorityClaim(repo_a, run1, "rust-a", _BINDING_A, g1, _WITNESSED_2)
                )
            assert conflict_err.value.code == "authority_conflict"
            writer.rollback()

            # 5. Write refusal matrix on repo_b (unlocked refusal first, then under publication lock).
            run_running = _insert_run(writer, repo_b, status="running", generations=g1, job_id="b-run", attempt=1)
            run_failed = _insert_run(writer, repo_b, status="failed", generations=g1, job_id="b-fail", attempt=1)
            run_legacy = _insert_run(writer, repo_b, status="complete")
            repo_portable = _insert_repo(writer, "rust-portable", "graph:rust-portable", "repo1:rust-portable")
            run_portable = _insert_run(
                writer, repo_portable, status="complete", generations=g1, job_id="b-port", attempt=1, portable=True,
            )
            with_portable_history = _insert_run(
                writer, repo_portable, status="complete", generations=g1, job_id="b-direct", attempt=1,
            )
            run_b1 = _insert_run(writer, repo_b, status="complete", generations=g1, job_id="b-ok1", attempt=1)
            run_b2 = _insert_run(writer, repo_b, status="complete", generations=g2, job_id="b-ok2", attempt=1)
            writer.commit()

            with pytest.raises(RustDirectAuthorityError) as unlocked_err:
                write_rust_direct_authority(
                    writer, RustDirectAuthorityClaim(repo_b, run_b2, "rust-b", _BINDING_B, g2, _WITNESSED_2)
                )
            assert unlocked_err.value.code == "publication_lock_required"
            writer.rollback()

            acquire_publication_lock(writer, repo_b, legacy_class=_LOCK_CLASS)
            acquire_publication_lock(writer, repo_portable, legacy_class=_LOCK_CLASS)
            for bad_claim, expected_code in (
                (RustDirectAuthorityClaim(repo_b, run1, "rust-b", _BINDING_B, g1, _WITNESSED_1), "run_not_in_repository"),
                (RustDirectAuthorityClaim(repo_b, run_running, "rust-b", _BINDING_B, g1, _WITNESSED_1), "run_not_complete"),
                (RustDirectAuthorityClaim(repo_b, run_failed, "rust-b", _BINDING_B, g1, _WITNESSED_1), "run_not_complete"),
                (RustDirectAuthorityClaim(repo_b, run_legacy, "rust-b", _BINDING_B, g1, _WITNESSED_1), "run_generation_mismatch"),
                (RustDirectAuthorityClaim(repo_b, run_b2, "rust-b", _BINDING_B, g1, _WITNESSED_1), "run_generation_mismatch"),
                (RustDirectAuthorityClaim(repo_portable, run_portable, "rust-portable", _BINDING_B, g1, _WITNESSED_1), "run_has_portable_receipt"),
                (
                    RustDirectAuthorityClaim(repo_portable, with_portable_history, "rust-portable", _BINDING_B, g1, _WITNESSED_1),
                    "portable_history_retained",
                ),
                (RustDirectAuthorityClaim(repo_b, run_b1, "rust-b", _BINDING_B, g1, _WITNESSED_1), "run_not_latest"),
            ):
                with pytest.raises(RustDirectAuthorityError) as caught:
                    write_rust_direct_authority(writer, bad_claim)
                assert caught.value.code == expected_code

            _insert_coordinator_claim(writer, repo_b, g2, "coord-job")
            with pytest.raises(RustDirectAuthorityError) as coord_err:
                write_rust_direct_authority(
                    writer, RustDirectAuthorityClaim(repo_b, run_b2, "rust-b", _BINDING_B, g2, _WITNESSED_2)
                )
            assert coord_err.value.code == "coordinator_authority_retained"
            writer.rollback()

            # 6. Read-only enforcement rejects open read-write transactions (query and composed CTE).
            writer.execute("SELECT 1")
            with pytest.raises(RustDirectAuthorityError) as ro_err:
                read_rust_direct_authority_eligibility(writer, q_a)
            assert ro_err.value.code == "read_only_transaction_required"
            cte_rw_sql = (
                f"WITH {RUST_DIRECT_ELIGIBILITY_CTE_SQL} "
                "SELECT es.status, (SELECT count(*) FROM eligible_rust_authority) "
                "FROM rust_direct_eligibility_state es"
            )
            assert writer.execute(cte_rw_sql, q_a.sql_params()).fetchone() == ("read_only_transaction_required", 0)
            writer.rollback()

            reader.read_only = True
            assert read_rust_direct_authority_eligibility(reader, q_a).eligible is True


def test_eligibility_out_of_order_old_id_completion_and_stale_conditions() -> None:
    require_postgres_binaries()
    with temporary_postgres() as postgres:
        apply_migrations(default_rdbms_root(), postgres.psql_args, psql_command=postgres.psql_command)
        with _connect(postgres.psql_args) as writer, _connect(postgres.psql_args) as reader:
            reader.read_only = True
            repo_id = _insert_repo(writer, "repo-order", "/virtual/order", _REPO_ID_A)
            old_run = _insert_run(writer, repo_id, status="running")
            g1, g2, g3 = _gens("1"), _gens("2"), _gens("3")
            acquire_publication_lock(writer, repo_id, legacy_class=_LOCK_CLASS)
            rust_run_1 = _insert_run(writer, repo_id, status="complete", generations=g1, job_id="rust-1", attempt=1)
            assert old_run < rust_run_1
            claim1 = RustDirectAuthorityClaim(repo_id, rust_run_1, "rust-order", _BINDING_A, g1, _WITNESSED_1)
            rec1 = write_rust_direct_authority(writer, claim1)
            writer.commit()

            q_base = RustDirectEligibilityQuery(graph_id="rust-order", binding_id=_BINDING_A, repository_id=repo_id)
            assert read_rust_direct_authority_eligibility(reader, q_base).eligible is True
            assert read_rust_direct_authority_eligibility(reader, rec1.pin_query()).eligible is True
            composed_sql = f"WITH {RUST_DIRECT_ELIGIBILITY_CTE_SQL} SELECT count(*) FROM eligible_rust_authority"
            with reader.transaction():
                assert reader.execute(composed_sql, q_base.sql_params()).fetchone() == (1,)

            # Complete the OLDER run ID later: max(id) stays rust_run_1, but census invalidates the pin.
            writer.execute("UPDATE public.runs SET status = 'complete', finished_at = now() WHERE id = %s", (old_run,))
            writer.commit()
            assert writer.execute(
                "SELECT max(id) FROM public.runs WHERE repository_id = %s AND status = 'complete'", (repo_id,)
            ).fetchone() == (rust_run_1,)

            stale_old = read_rust_direct_authority_eligibility(reader, q_base)
            stale_old_pin = read_rust_direct_authority_eligibility(reader, rec1.pin_query())
            assert (stale_old.eligible, stale_old.status, stale_old.authority) == (False, "stale_completed_run_census", None)
            assert stale_old.current_census is not None
            assert (stale_old.current_census.completed_run_count, stale_old.current_census.max_completed_run_id) == (2, rust_run_1)
            assert (stale_old_pin.eligible, stale_old_pin.status) == (False, "stale_completed_run_census")
            with reader.transaction():
                assert reader.execute(composed_sql, q_base.sql_params()).fetchone() == (0,)

            # Replaying the identical claim after census moved reports authority_census_drift, not authority_conflict.
            acquire_publication_lock(writer, repo_id, legacy_class=_LOCK_CLASS)
            with pytest.raises(RustDirectAuthorityError) as drift_err:
                write_rust_direct_authority(writer, claim1)
            assert drift_err.value.code == "authority_census_drift"
            writer.rollback()
            assert read_rust_direct_authority_eligibility(reader, q_base).status == "stale_completed_run_census"

            # Same-count, same-max completed-run set substitution is caught by the census digest.
            pending_mid = _insert_run(writer, repo_id, status="running")
            acquire_publication_lock(writer, repo_id, legacy_class=_LOCK_CLASS)
            rust_run_2 = _insert_run(writer, repo_id, status="complete", generations=g2, job_id="rust-2", attempt=1)
            rec2 = write_rust_direct_authority(
                writer, RustDirectAuthorityClaim(repo_id, rust_run_2, "rust-order", _BINDING_A, g2, _WITNESSED_2)
            )
            writer.commit()
            assert rec2.completed_run_count == 3 and read_rust_direct_authority_eligibility(reader, rec2.pin_query()).eligible

            writer.execute("DELETE FROM public.runs WHERE id = %s", (old_run,))
            writer.execute("UPDATE public.runs SET status = 'complete', finished_at = now() WHERE id = %s", (pending_mid,))
            writer.commit()
            sub_res = read_rust_direct_authority_eligibility(reader, q_base)
            assert (sub_res.eligible, sub_res.status) == (False, "stale_completed_run_census")
            assert sub_res.current_census is not None
            assert (sub_res.current_census.completed_run_count, sub_res.current_census.max_completed_run_id) == (3, rust_run_2)

            # Fresh publication, then cross-graph/binding, pin mismatch, coordinator takeover, and newer run.
            acquire_publication_lock(writer, repo_id, legacy_class=_LOCK_CLASS)
            rust_run_3 = _insert_run(writer, repo_id, status="complete", generations=g3, job_id="rust-3", attempt=1)
            rec3 = write_rust_direct_authority(
                writer, RustDirectAuthorityClaim(repo_id, rust_run_3, "rust-order", _BINDING_A, g3, _WITNESSED_1)
            )
            writer.commit()
            assert read_rust_direct_authority_eligibility(reader, rec3.pin_query()).eligible is True

            assert read_rust_direct_authority_eligibility(
                reader, RustDirectEligibilityQuery(graph_id="other-graph", binding_id=_BINDING_A, repository_id=repo_id)
            ).status == "graph_binding_mismatch"
            assert read_rust_direct_authority_eligibility(
                reader, RustDirectEligibilityQuery(graph_id="rust-order", binding_id=_BINDING_B, repository_id=repo_id)
            ).status == "graph_binding_mismatch"
            assert read_rust_direct_authority_eligibility(
                reader, RustDirectEligibilityQuery(graph_id="rust-order", binding_id=_BINDING_A, repository_id=repo_id, expected_witnessed_identity=_WITNESSED_2)
            ).status == "stale_expected_pin"
            assert read_rust_direct_authority_eligibility(
                reader, RustDirectEligibilityQuery(graph_id="rust-order", binding_id=_BINDING_A, repository_identity="repo1:absent")
            ).status == "repository_missing"

            _insert_coordinator_claim(writer, repo_id, g3, "coord-takeover")
            writer.commit()
            assert read_rust_direct_authority_eligibility(reader, q_base).status == "coordinator_authority_retained"

            writer.execute("DELETE FROM public.graph_publication_authority WHERE repository_id = %s", (repo_id,))
            _insert_run(writer, repo_id, status="complete")
            writer.commit()
            assert read_rust_direct_authority_eligibility(reader, q_base).status == "stale_authority_run"
