"""PostgreSQL statements for witnessed Rust publication authority."""

_PUBLICATION_LOCK_CLASS = 19042
_INT32_MAX = 2**31 - 1

_GEN_COLS = (
    "source_generation",
    "config_generation",
    "extractor_generation",
    "canonicalizer_generation",
)
_CLAIM_COLS = (
    "authority_kind",
    "run_id",
    "graph_id",
    "binding_id",
    *_GEN_COLS,
    "witnessed_identity",
)
_NON_REPO_COLS = (*_CLAIM_COLS, "completed_run_count", "completed_run_census_sha256")
_ALL_COLS = ("repository_id", *_NON_REPO_COLS)
_AUTH_COLS_SQL = ", ".join(_ALL_COLS)
_CENSUS_SHA256_SQL = "CASE WHEN count(*) > 0 THEN 'sha256:' || pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(string_agg(r.id::text, ',' ORDER BY r.id ASC), 'UTF8')), 'hex') ELSE NULL END"


def _prefixed(alias: str, names: tuple[str, ...]) -> str:
    return ", ".join(f"{alias}.{name}" for name in names)


_UPDATE_SET_SQL = ", ".join(f"{c} = EXCLUDED.{c}" for c in _NON_REPO_COLS)
_EXACT_SAME_ROW_SQL = " AND ".join(
    f"public.rust_direct_authority.{c} = EXCLUDED.{c}" for c in _NON_REPO_COLS
)
_EXISTING_SAME_CLAIM_SQL = " AND ".join(
    f"ea.{c} = %({c})s::{'bigint' if c == 'run_id' else 'text'}" for c in _CLAIM_COLS
)
_WRITE_GEN_DIFF_SQL = " OR ".join(
    f"{c} IS DISTINCT FROM %({c})s::text" for c in _GEN_COLS
)
_RUN_GEN_DIFF_SQL = " OR ".join(
    f"pa.run_{c} IS DISTINCT FROM pa.{c}" for c in _GEN_COLS
)
_PIN_SPEC: tuple[tuple[str, str, str], ...] = (
    ("run_id", "expected_run_id", "bigint"),
    *((c, f"expected_{c}", "text") for c in _GEN_COLS),
    ("witnessed_identity", "expected_witnessed_identity", "text"),
    ("completed_run_count", "expected_completed_run_count", "bigint"),
    ("completed_run_census_sha256", "expected_completed_run_census_sha256", "text"),
)
_PIN_DIFF_SQL = " OR ".join(
    f"(%({p})s::{t} IS NOT NULL AND pa.{c} IS DISTINCT FROM %({p})s::{t})"
    for c, p, t in _PIN_SPEC
)

RUST_DIRECT_AUTHORITY_WRITE_SQL = (
    f"WITH publication_lock AS (SELECT CASE WHEN %(repository_id)s::bigint > {_INT32_MAX} THEN TRUE ELSE EXISTS ("
    "SELECT 1 FROM pg_catalog.pg_locks l WHERE l.locktype = 'advisory' AND l.pid = pg_catalog.pg_backend_pid() "
    "AND l.database = (SELECT d.oid FROM pg_catalog.pg_database d WHERE d.datname = pg_catalog.current_database()) "
    f"AND l.classid = {_PUBLICATION_LOCK_CLASS}::oid AND l.objid::bigint = %(repository_id)s::bigint "
    "AND l.objsubid = 2 AND l.granted AND l.mode = 'ExclusiveLock') END AS lock_held), "
    f"target_run AS (SELECT r.id, r.repository_id, r.status, r.execution_route, {_prefixed('r', _GEN_COLS)} "
    "FROM public.runs r WHERE r.id = %(run_id)s::bigint AND r.repository_id = %(repository_id)s::bigint), "
    "coordinator_authority AS (SELECT EXISTS (SELECT 1 FROM public.graph_publication_authority gpa "
    "WHERE gpa.repository_id = %(repository_id)s::bigint) AS has_coordinator_authority), "
    f"completed_census AS (SELECT count(*)::bigint AS completed_run_count, max(r.id) AS max_completed_run_id, {_CENSUS_SHA256_SQL} AS completed_run_census_sha256 "
    "FROM public.runs r WHERE r.repository_id = %(repository_id)s::bigint AND r.status = 'complete'), "
    f"existing_authority AS (SELECT {_AUTH_COLS_SQL} FROM public.rust_direct_authority WHERE repository_id = %(repository_id)s::bigint), "
    "gate AS (SELECT CASE "
    "WHEN NOT (SELECT lock_held FROM publication_lock) THEN 'publication_lock_required' "
    "WHEN (SELECT has_coordinator_authority FROM coordinator_authority) THEN 'coordinator_authority_retained' "
    "WHEN NOT EXISTS (SELECT 1 FROM target_run) THEN 'run_not_in_repository' "
    "WHEN EXISTS (SELECT 1 FROM target_run WHERE status <> 'complete') THEN 'run_not_complete' "
    "WHEN EXISTS (SELECT 1 FROM target_run WHERE execution_route IS NOT NULL) THEN 'run_has_portable_receipt' "
    "WHEN EXISTS (SELECT 1 FROM public.runs r WHERE r.repository_id = %(repository_id)s::bigint "
    "AND r.execution_route IS NOT NULL) THEN 'portable_history_retained' "
    f"WHEN EXISTS (SELECT 1 FROM target_run WHERE {_WRITE_GEN_DIFF_SQL}) THEN 'run_generation_mismatch' "
    "WHEN (SELECT max_completed_run_id FROM completed_census) IS DISTINCT FROM %(run_id)s::bigint THEN 'run_not_latest' "
    f"WHEN EXISTS (SELECT 1 FROM existing_authority ea CROSS JOIN completed_census cc WHERE {_EXISTING_SAME_CLAIM_SQL} "
    "AND (ea.completed_run_count IS DISTINCT FROM cc.completed_run_count OR ea.completed_run_census_sha256 IS DISTINCT FROM cc.completed_run_census_sha256)) THEN 'authority_census_drift' "
    "ELSE 'ok' END AS gate_status, "
    "(SELECT completed_run_count FROM completed_census) AS completed_run_count, "
    "(SELECT completed_run_census_sha256 FROM completed_census) AS completed_run_census_sha256), "
    f"upserted AS (INSERT INTO public.rust_direct_authority ({_AUTH_COLS_SQL}, updated_at) "
    "SELECT %(repository_id)s::bigint, %(authority_kind)s::text, %(run_id)s::bigint, %(graph_id)s::text, %(binding_id)s::text, "
    "%(source_generation)s::text, %(config_generation)s::text, %(extractor_generation)s::text, %(canonicalizer_generation)s::text, "
    "%(witnessed_identity)s::text, g.completed_run_count, g.completed_run_census_sha256, now() "
    "FROM gate g WHERE g.gate_status = 'ok' "
    f"ON CONFLICT (repository_id) DO UPDATE SET {_UPDATE_SET_SQL}, updated_at = now() "
    f"WHERE public.rust_direct_authority.run_id < EXCLUDED.run_id OR ({_EXACT_SAME_ROW_SQL}) "
    f"RETURNING {_AUTH_COLS_SQL}) "
    f"SELECT g.gate_status, {_prefixed('u', _ALL_COLS)} FROM gate g LEFT JOIN upserted u ON TRUE"
)

RUST_DIRECT_ELIGIBILITY_CTE_SQL = (
    "matched_repo AS MATERIALIZED (SELECT repo.id AS repository_id FROM public.repositories repo "
    "WHERE (%(repository_id)s::bigint IS NULL OR repo.id = %(repository_id)s::bigint) "
    "AND (%(repository_identity)s::text IS NULL OR repo.repository_identity = %(repository_identity)s::text) "
    "AND (%(repository_id)s::bigint IS NOT NULL OR %(repository_identity)s::text IS NOT NULL) "
    "ORDER BY repo.id DESC LIMIT 1), "
    "coordinator_authority AS MATERIALIZED (SELECT EXISTS (SELECT 1 FROM public.graph_publication_authority gpa "
    "JOIN matched_repo mr ON mr.repository_id = gpa.repository_id) AS has_coordinator_authority), "
    f"completed_census AS MATERIALIZED (SELECT count(*)::bigint AS completed_run_count, max(r.id) AS max_completed_run_id, {_CENSUS_SHA256_SQL} AS completed_run_census_sha256 "
    "FROM public.runs r JOIN matched_repo mr ON mr.repository_id = r.repository_id WHERE r.status = 'complete'), "
    f"persisted_authority AS MATERIALIZED (SELECT {_prefixed('auth', _ALL_COLS)}, r.status AS run_status, r.execution_route AS run_execution_route, "
    f"{', '.join(f'r.{c} AS run_{c}' for c in _GEN_COLS)} "
    "FROM public.rust_direct_authority auth JOIN matched_repo mr ON mr.repository_id = auth.repository_id "
    "JOIN public.runs r ON r.repository_id = auth.repository_id AND r.id = auth.run_id), "
    "rust_direct_eligibility_state AS MATERIALIZED (SELECT CASE "
    "WHEN pg_catalog.current_setting('transaction_read_only') <> 'on' THEN 'read_only_transaction_required' "
    "WHEN NOT EXISTS (SELECT 1 FROM matched_repo) THEN 'repository_missing' "
    "WHEN (SELECT has_coordinator_authority FROM coordinator_authority) THEN 'coordinator_authority_retained' "
    "WHEN NOT EXISTS (SELECT 1 FROM persisted_authority) THEN 'authority_absent' "
    "WHEN EXISTS (SELECT 1 FROM persisted_authority pa WHERE pa.authority_kind <> %(authority_kind)s::text) THEN 'authority_kind_mismatch' "
    "WHEN EXISTS (SELECT 1 FROM persisted_authority pa WHERE pa.graph_id <> %(graph_id)s::text OR pa.binding_id <> %(binding_id)s::text) THEN 'graph_binding_mismatch' "
    f"WHEN EXISTS (SELECT 1 FROM persisted_authority pa WHERE pa.run_status <> 'complete' OR pa.run_execution_route IS NOT NULL OR {_RUN_GEN_DIFF_SQL}) THEN 'authority_run_mismatch' "
    "WHEN EXISTS (SELECT 1 FROM public.runs r JOIN matched_repo mr ON mr.repository_id = r.repository_id "
    "WHERE r.execution_route IS NOT NULL) THEN 'portable_history_retained' "
    "WHEN EXISTS (SELECT 1 FROM persisted_authority pa CROSS JOIN completed_census cc WHERE cc.max_completed_run_id IS DISTINCT FROM pa.run_id) THEN 'stale_authority_run' "
    "WHEN EXISTS (SELECT 1 FROM persisted_authority pa CROSS JOIN completed_census cc WHERE cc.completed_run_count IS DISTINCT FROM pa.completed_run_count OR cc.completed_run_census_sha256 IS DISTINCT FROM pa.completed_run_census_sha256) THEN 'stale_completed_run_census' "
    f"WHEN EXISTS (SELECT 1 FROM persisted_authority pa WHERE {_PIN_DIFF_SQL}) THEN 'stale_expected_pin' "
    "ELSE 'eligible' END AS status, "
    "(SELECT repository_id FROM matched_repo LIMIT 1) AS repository_id, "
    "(SELECT completed_run_count FROM completed_census) AS current_completed_run_count, "
    "(SELECT max_completed_run_id FROM completed_census) AS current_max_completed_run_id, "
    "(SELECT completed_run_census_sha256 FROM completed_census) AS current_completed_run_census_sha256), "
    f"eligible_rust_authority AS MATERIALIZED (SELECT {_prefixed('pa', _ALL_COLS)} "
    "FROM persisted_authority pa JOIN rust_direct_eligibility_state es ON es.status = 'eligible')"
)

RUST_DIRECT_ELIGIBILITY_QUERY_SQL = (
    f"WITH {RUST_DIRECT_ELIGIBILITY_CTE_SQL}\n"
    "SELECT pg_catalog.current_setting('transaction_read_only'), es.status, es.repository_id, "
    "es.current_completed_run_count, es.current_max_completed_run_id, "
    f"es.current_completed_run_census_sha256, {_prefixed('era', _NON_REPO_COLS)} "
    "FROM rust_direct_eligibility_state es LEFT JOIN eligible_rust_authority era ON TRUE"
)
