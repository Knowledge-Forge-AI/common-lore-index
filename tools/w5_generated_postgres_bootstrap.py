"""Prepare the fresh disposable PostgreSQL cluster for generated W5 inputs."""

from dataclasses import dataclass, field
import re

from psycopg import sql

from retrieval_w5_matched_inputs import require_match
from w5_postgres_grade_transition import StudyDatabase, verify_admin_route


BOOTSTRAP_ROUTE = StudyDatabase("postgres", "postgres", 160016)
STUDY_DATABASE = "w5_synthetic"
PUBLISHER_LOGIN = "w5_fixture_publisher"
RANK_LOGIN = "w5_fixture_rank"
GRADE_LOGIN = "w5_fixture_grade"


@dataclass(frozen=True, slots=True)
class GeneratedCredentials:
    publisher: str = field(repr=False)
    rank: str = field(repr=False)
    grade: str = field(repr=False)

    def verify(self):
        values = (self.publisher, self.rank, self.grade)
        require_match(all(type(value) is str and re.fullmatch(r"[0-9a-f]{48}", value) for value in values)
                      and len(set(values)) == 3,
                      "w5_generated_bootstrap_credentials")


def prepare_generated_postgres(connection, *, credentials, verify_owned_database):
    """Create the sole study database and the independent rank and grade logins."""
    require_match(type(credentials) is GeneratedCredentials, "w5_generated_bootstrap_credentials")
    credentials.verify()
    verify_admin_route(connection, BOOTSTRAP_ROUTE, verify_owned_database)
    databases = connection.execute("""
        SELECT datname, datallowconn FROM pg_catalog.pg_database ORDER BY datname
    """).fetchall()
    require_match(databases == [("postgres", True), ("template0", False), ("template1", True)],
                  "w5_generated_bootstrap_cluster_not_fresh")
    absent = connection.execute("""
        SELECT NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname IN (%s, %s, %s))
    """, (PUBLISHER_LOGIN, RANK_LOGIN, GRADE_LOGIN)).fetchone()
    require_match(absent == (True,), "w5_generated_bootstrap_role_exists")
    verify_admin_route(connection, BOOTSTRAP_ROUTE, verify_owned_database)
    connection.execute(sql.SQL("CREATE DATABASE {} OWNER postgres TEMPLATE template0").format(sql.Identifier(STUDY_DATABASE)))
    with connection.transaction():
        verify_admin_route(connection, BOOTSTRAP_ROUTE, verify_owned_database)
        for database in ("postgres", "template1", STUDY_DATABASE):
            connection.execute(sql.SQL("REVOKE CONNECT, TEMPORARY ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database)))
        # Only setup receives a publisher credential for this disposable cluster.
        connection.execute(sql.SQL("CREATE ROLE {} LOGIN SUPERUSER PASSWORD {}").format(
            sql.Identifier(PUBLISHER_LOGIN), sql.Literal(credentials.publisher),
        ))
        for name, secret in ((RANK_LOGIN, credentials.rank), (GRADE_LOGIN, credentials.grade)):
            connection.execute(sql.SQL("CREATE ROLE {} NOLOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB "
                                       "NOREPLICATION NOBYPASSRLS NOINHERIT PASSWORD {}").format(
                sql.Identifier(name), sql.Literal(secret),
            ))
        closed = connection.execute("""
            SELECT pg_catalog.count(*) = 2 FROM pg_catalog.pg_roles
             WHERE rolname IN (%s, %s)
               AND NOT (rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls OR rolinherit)
               AND NOT pg_catalog.has_database_privilege(rolname, %s, 'CONNECT')
        """, (RANK_LOGIN, GRADE_LOGIN, STUDY_DATABASE)).fetchone()
        require_match(closed == (True,), "w5_generated_bootstrap_study_logins_closed")
    verify_admin_route(connection, BOOTSTRAP_ROUTE, verify_owned_database)
    return StudyDatabase(STUDY_DATABASE, BOOTSTRAP_ROUTE.supervisor, BOOTSTRAP_ROUTE.server_version_number)
