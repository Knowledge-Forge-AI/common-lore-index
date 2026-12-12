"""Own the one-way rank-to-grade database transition in the disposable runtime."""

from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic, sleep

from psycopg import sql

from retrieval_public_text_study_schema import SCHEMA, StudyNames
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from retrieval_w5_matched_observer import _CAPTURE_RELATIONS


@dataclass(frozen=True, slots=True)
class StudyDatabase:
    database: str
    supervisor: str
    server_version_number: int


def verify_admin_route(connection, route: StudyDatabase, verify_owned_database: Callable[[], bool]) -> None:
    require_match(verify_owned_database() is True and connection.autocommit is True, "w5_transition_database_owner")
    row = connection.execute("""
        SELECT pg_catalog.current_database(), current_user, session_user,
               pg_catalog.current_setting('server_version_num')::integer,
               pg_catalog.inet_server_addr() IS NULL
    """).fetchone()
    require_match(row == (route.database, route.supervisor, route.supervisor, route.server_version_number, True),
                  "w5_transition_database_route")


def retire_rank_login(connection, role: str) -> None:
    connection.execute(sql.SQL("ALTER ROLE {} NOLOGIN PASSWORD NULL").format(sql.Identifier(role)))


def rank_sessions_cleared(connection, rank: str, owner: str) -> bool:
    return connection.execute("""
        SELECT (SELECT pg_catalog.count(*) FROM pg_catalog.pg_roles
                WHERE rolname IN (%s, %s) AND NOT rolcanlogin) = 2
           AND NOT EXISTS (SELECT FROM pg_catalog.pg_stat_activity WHERE usename IN (%s, %s))
    """, (rank, owner, rank, owner)).fetchone() == (True,)


def require_prepared_grade(connection, grade: str) -> None:
    require_match(connection.execute("""
        SELECT EXISTS (
            SELECT FROM pg_catalog.pg_roles r WHERE r.rolname = %s AND NOT r.rolcanlogin
            AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls)
            AND NOT EXISTS (SELECT FROM pg_catalog.pg_auth_members m WHERE m.member = r.oid)
        )
    """, (grade,)).fetchone() == (True,), "w5_transition_grade_prepared_role")


def open_grade_login(connection, route: StudyDatabase, grade: str, names: StudyNames) -> None:
    observer = sql.Identifier(grade)
    database = sql.Identifier(route.database)
    relations = (*_CAPTURE_RELATIONS, (SCHEMA, names.batch_table), (SCHEMA, names.entry_table))
    schemas = sql.SQL(", ").join(sql.Identifier(name) for name in dict.fromkeys(schema for schema, _ in relations))
    tables = sql.SQL(", ").join(sql.Identifier(schema, table) for schema, table in relations)
    connection.execute(sql.SQL("REVOKE CONNECT, TEMPORARY ON DATABASE {} FROM PUBLIC").format(database))
    connection.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(database, observer))
    connection.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(schemas, observer))
    connection.execute(sql.SQL("GRANT SELECT ON TABLE {} TO {}").format(tables, observer))
    connection.execute(sql.SQL("ALTER ROLE {} LOGIN").format(observer))


def authorize_read_only_observer(
    connection, *, route: StudyDatabase, plan: MatchedLaunchPlan,
    rank_exit: RankExitEvidence, independently_observed_terminal_sha256: str,
    catalog_identity: str, verify_owned_database: Callable[[], bool],
    verify_observer: Callable[[str, StudyNames, str], bool],
    writer_enrollment_raw: bytes | None = None, writer_enrollment_sha256: str | None = None,
    now: Callable[[], float] = monotonic, pause: Callable[[float], None] = sleep,
) -> None:
    """Commit rank retirement before enabling grade, then verify its effective privileges."""
    require_match(type(plan) is MatchedLaunchPlan and plan.split_runtime is not None
                  and type(rank_exit) is RankExitEvidence, "w5_transition_split_authority")
    rank_exit.verify(plan.identity(), digest_value(independently_observed_terminal_sha256))
    split = plan.split_runtime
    assert split is not None
    rank, grade = split.rank.login, split.grade.login
    names = StudyNames(catalog_identity)
    require_match(len({route.supervisor, rank, grade, names.owner}) == 4,
                  "w5_transition_role_separation")
    enrollment = None
    if plan.mode == "held_out":
        from w5_enrolled_retirement import bind_retirement
        require_match(writer_enrollment_raw is not None and writer_enrollment_sha256 is not None,
                      "w5_transition_writer_enrollment_required")
        assert writer_enrollment_raw is not None and writer_enrollment_sha256 is not None
        enrollment = bind_retirement(
            writer_enrollment_raw, writer_enrollment_sha256, route=route, plan=plan, rank_exit=rank_exit,
            terminal_sha256=independently_observed_terminal_sha256, catalog_identity=catalog_identity,
        )
    else:
        require_match(writer_enrollment_raw is None and writer_enrollment_sha256 is None,
                      "w5_transition_synthetic_enrollment")
    with connection.transaction():
        verify_admin_route(connection, route, verify_owned_database)
        if enrollment is not None:
            from w5_enrolled_retirement_checks import verify_prepared_database
            verify_prepared_database(connection, names=names, rank=rank, grade=grade)
        retire_rank_login(connection, rank)

    may_have_enabled_grade = False
    try:
        deadline = now() + 5
        while True:
            with connection.transaction():
                verify_admin_route(connection, route, verify_owned_database)
                if rank_sessions_cleared(connection, rank, names.owner):
                    if plan.mode == "synthetic":
                        from w5_generated_rank_admission import retire_generated_study_writer
                        retire_generated_study_writer(connection, route=route, names=names, rank=rank, grade=grade)
                    else:
                        from w5_enrolled_retirement_checks import retire_enrolled_study_writer
                        require_match(enrollment is not None, "w5_transition_writer_enrollment_required")
                        retire_enrolled_study_writer(connection, route=route, names=names, enrollment=enrollment)
                    require_prepared_grade(connection, grade)
                    may_have_enabled_grade = True
                    open_grade_login(connection, route, grade, names)
                    break
            remaining = deadline - now()
            require_match(remaining > 0, "w5_transition_rank_session_drain")
            pause(min(0.05, remaining))
        require_match(verify_owned_database() is True and verify_observer(grade, names, rank) is True,
                      "w5_transition_grade_effective_privileges")
    except BaseException as first:
        if not may_have_enabled_grade:
            raise
        try:
            with connection.transaction():
                verify_admin_route(connection, route, verify_owned_database)
                retire_rank_login(connection, grade)
        except BaseException as second:
            raise BaseExceptionGroup("W5 observer verification and disable both failed", [first, second]) from None
        raise
