"""Exercise genuine PostgreSQL rank retirement and observer grants."""

from collections.abc import Iterator
from dataclasses import replace
from secrets import token_hex

import psycopg
from psycopg import sql
import pytest

from common_lore_index.storage.lexical_driver import LexicalRoleDeniedError
from common_lore_index_test_support.postgres_container import PostgresContainerDatabase
from common_lore_index_test_support.postgres_harness import temporary_postgres
from retrieval_public_text_study_schema import SCHEMA, StudyNames
from retrieval_w5_matched_observer import verify_catalog_observer

ROLE = "w5_fixture_grade"
RANK = "w5_fixture_rank"
DATABASE = "w5_authority_fixture"
OTHER_DATABASE = "w5_other_fixture"


@pytest.fixture
def split_database() -> Iterator[tuple[PostgresContainerDatabase, StudyNames, str]]:
    names = StudyNames("sha256:" + "a" * 64)
    relations = (
        "public.repositories", "public.runs", "public.graph_publication_authority",
        "cloe_lexical.authority", "cloe_lexical.generations", "cloe_lexical.documents", "cloe_lexical.chunks",
        f"{SCHEMA}.{names.batch_table}", f"{SCHEMA}.{names.entry_table}",
    )
    with temporary_postgres() as cluster:
        cluster.psql_scalar(f"CREATE DATABASE {DATABASE}")
        cluster.psql_scalar(f"CREATE DATABASE {OTHER_DATABASE}")
        owned = replace(cluster, database=DATABASE)
        password = token_hex(24)
        with connect(owned, owned.user, owned.password) as admin:
            public_databases = tuple(row[0] for row in admin.execute(
                "SELECT d.datname FROM pg_catalog.pg_database d "
                "CROSS JOIN LATERAL pg_catalog.aclexplode("
                "coalesce(d.datacl, pg_catalog.acldefault('d', d.datdba))) acl "
                "WHERE d.datallowconn AND d.datname <> current_database() "
                "AND acl.grantee = 0 AND acl.privilege_type = 'CONNECT'"
            ))
        try:
            for name in public_databases:
                owned.psql_scalar(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC")
                                  .format(sql.Identifier(name)).as_string())
            tables = ";".join(f"CREATE TABLE {relation} (value bigint)" for relation in relations)
            owned.psql_scalar(f"""
                CREATE ROLE {ROLE} LOGIN PASSWORD '{password}';
                CREATE ROLE {RANK} LOGIN PASSWORD '{password}';
                CREATE ROLE {names.owner} NOLOGIN PASSWORD '{password}';
                CREATE SCHEMA cloe_lexical;
                CREATE SCHEMA {SCHEMA};
                {tables};
                REVOKE TEMPORARY ON DATABASE {DATABASE} FROM PUBLIC;
                GRANT USAGE ON SCHEMA cloe_lexical, {SCHEMA} TO {ROLE};
                GRANT SELECT ON {','.join(relations)} TO {ROLE};
            """)
            yield owned, names, password
        finally:
            for name in public_databases:
                owned.psql_scalar(sql.SQL("GRANT CONNECT ON DATABASE {} TO PUBLIC")
                                  .format(sql.Identifier(name)).as_string())
            cluster.psql_scalar(f"DROP DATABASE {OTHER_DATABASE}")
            cluster.psql_scalar(f"DROP DATABASE {DATABASE}")
            cluster.psql_scalar(f"DROP ROLE IF EXISTS {ROLE}, {RANK}, {names.owner}")


def connect(cluster: PostgresContainerDatabase, user: str, password: str | None) -> psycopg.Connection:
    return psycopg.connect(host=cluster.host, port=cluster.port, dbname=cluster.database,
                           user=user, password=password, options="-c default_transaction_read_only=on")


def test_split_observer_refuses_active_writer_and_excess_privileges(
    split_database: tuple[PostgresContainerDatabase, StudyNames, str],
) -> None:
    cluster, names, password = split_database
    with connect(cluster, ROLE, password) as observer:
        def verify() -> None:
            verify_catalog_observer(observer, ROLE, names, retired_rank=RANK)

        def refuse() -> None:
            with pytest.raises(LexicalRoleDeniedError, match="retirement, catalog owner inactivity or observer privileges"):
                verify()

        refuse()
        observer.rollback()
        with connect(cluster, RANK, password) as rank_connection:
            # A pre-existing authenticated session survives ALTER ROLE NOLOGIN.
            assert rank_connection.execute("SELECT current_user").fetchone() == (RANK,)
            cluster.psql_scalar(f"ALTER ROLE {RANK} NOLOGIN")
            refuse()
        observer.rollback()
        verify()
        observer.rollback()
        cluster.psql_scalar(f"GRANT TEMPORARY ON DATABASE {DATABASE} TO PUBLIC")
        refuse()
        observer.rollback()
        cluster.psql_scalar(f"REVOKE TEMPORARY ON DATABASE {DATABASE} FROM PUBLIC")
        cluster.psql_scalar("CREATE FUNCTION public.fixture_definer() RETURNS integer "
                            "LANGUAGE SQL SECURITY DEFINER AS 'SELECT 1'")
        refuse()
        observer.rollback()
        cluster.psql_scalar("DROP FUNCTION public.fixture_definer()")
        verify()

def test_split_observer_requires_inactive_catalog_owner(
    split_database: tuple[PostgresContainerDatabase, StudyNames, str],
) -> None:
    cluster, names, password = split_database
    cluster.psql_scalar(f"ALTER ROLE {RANK} NOLOGIN")
    with connect(cluster, ROLE, password) as observer:
        verify_catalog_observer(observer, ROLE, names, retired_rank=RANK)
        observer.rollback()
        cluster.psql_scalar(f"ALTER ROLE {names.owner} LOGIN")
        with pytest.raises(LexicalRoleDeniedError, match="retirement, catalog owner inactivity or observer privileges"):
            verify_catalog_observer(observer, ROLE, names, retired_rank=RANK)
        observer.rollback()
        with connect(cluster, names.owner, password) as catalog_owner:
            assert catalog_owner.execute("SELECT current_user").fetchone() == (names.owner,)
            cluster.psql_scalar(f"ALTER ROLE {names.owner} NOLOGIN")
            with pytest.raises(LexicalRoleDeniedError, match="retirement, catalog owner inactivity or observer privileges"):
                verify_catalog_observer(observer, ROLE, names, retired_rank=RANK)
        observer.rollback()
        verify_catalog_observer(observer, ROLE, names, retired_rank=RANK)


def test_split_observer_requires_connect_only_to_study_database(
    split_database: tuple[PostgresContainerDatabase, StudyNames, str],
) -> None:
    cluster, names, password = split_database
    cluster.psql_scalar(f"ALTER ROLE {RANK} NOLOGIN")
    with connect(cluster, ROLE, password) as observer:
        verify_catalog_observer(observer, ROLE, names, retired_rank=RANK)
        observer.rollback()
        for grantee in (ROLE, "PUBLIC"):
            cluster.psql_scalar(f"GRANT CONNECT ON DATABASE {OTHER_DATABASE} TO {grantee}")
            with pytest.raises(LexicalRoleDeniedError, match="observer privileges"):
                verify_catalog_observer(observer, ROLE, names, retired_rank=RANK)
            observer.rollback()
            cluster.psql_scalar(f"REVOKE CONNECT ON DATABASE {OTHER_DATABASE} FROM {grantee}")
        verify_catalog_observer(observer, ROLE, names, retired_rank=RANK)
        observer.rollback()
        cluster.psql_scalar(f"REVOKE CONNECT ON DATABASE {DATABASE} FROM PUBLIC")
        with pytest.raises(LexicalRoleDeniedError, match="observer privileges"):
            verify_catalog_observer(observer, ROLE, names, retired_rank=RANK)
        observer.rollback()
        cluster.psql_scalar(f"GRANT CONNECT ON DATABASE {DATABASE} TO {ROLE}")
        verify_catalog_observer(observer, ROLE, names, retired_rank=RANK)
