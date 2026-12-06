"""Commit publisher retirement before admitting the approved generated rank."""

from time import monotonic, sleep

from psycopg import sql

from retrieval_public_text_study_schema import SCHEMA, StudyNames
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_observer import _CAPTURE_RELATIONS
from w5_generated_postgres_bootstrap import BOOTSTRAP_ROUTE, GRADE_LOGIN, PUBLISHER_LOGIN, RANK_LOGIN, STUDY_DATABASE
from w5_postgres_grade_transition import StudyDatabase, verify_admin_route


RANK_RELATIONS = (*_CAPTURE_RELATIONS, ("cloe_lexical", "omissions"))
STUDY_RELATIONS = tuple(("public", name) for name in ("canonical_nodes", "canonical_evidence", "canonical_node_evidence"))


def verify_route(connection, route, verify_owned_database):
    require_match(route == StudyDatabase(STUDY_DATABASE, BOOTSTRAP_ROUTE.supervisor, BOOTSTRAP_ROUTE.server_version_number),
                  "w5_generated_rank_admission_route")
    verify_admin_route(connection, route, verify_owned_database)


def publisher_drained(connection, supervisor):
    state = connection.execute("""
        SELECT EXISTS (
            SELECT FROM pg_catalog.pg_authid r WHERE r.rolname = %s AND r.rolpassword IS NULL
              AND NOT (r.rolcanlogin OR r.rolsuper OR r.rolcreaterole OR r.rolcreatedb
                       OR r.rolreplication OR r.rolbypassrls)
        ) AND NOT EXISTS (
            SELECT FROM pg_catalog.pg_roles r WHERE r.rolname <> %s AND (r.rolcanlogin OR r.rolsuper)
        ), NOT EXISTS (SELECT FROM pg_catalog.pg_stat_activity WHERE usename = %s)
    """, (PUBLISHER_LOGIN, supervisor, PUBLISHER_LOGIN)).fetchone()
    require_match(type(state) is tuple and len(state) == 2 and state[0] is True and type(state[1]) is bool,
                  "w5_generated_rank_admission_publisher_role")
    return state[1]


def retire_generated_publisher(connection, *, route, verify_owned_database, now=monotonic, pause=sleep):
    """Make failed drains irreversible within this disposable database."""
    with connection.transaction():
        verify_route(connection, route, verify_owned_database)
        connection.execute(sql.SQL(
            "ALTER ROLE {} NOLOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS PASSWORD NULL"
        ).format(sql.Identifier(PUBLISHER_LOGIN)))
    deadline = now() + 15
    while True:
        with connection.transaction():
            verify_route(connection, route, verify_owned_database)
            if publisher_drained(connection, route.supervisor):
                return
        remaining = deadline - now()
        require_match(remaining > 0, "w5_generated_rank_admission_publisher_session")
        pause(min(0.2, remaining))


def verify_closed_roles(connection, names):
    roles = connection.execute("""
        SELECT pg_catalog.count(*) = 3 FROM pg_catalog.pg_roles r
         WHERE r.rolname IN (%s, %s, %s)
           AND NOT (r.rolcanlogin OR r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls)
           AND (r.rolname = %s OR NOT r.rolinherit)
           AND NOT EXISTS (SELECT FROM pg_catalog.pg_auth_members m WHERE m.member = r.oid)
    """, (RANK_LOGIN, GRADE_LOGIN, names.owner, names.owner)).fetchone()
    require_match(roles == (True,), "w5_generated_rank_admission_closed_roles")


def verify_study_objects(connection, names, supervisor):
    ownership = connection.execute("""
        WITH tables AS (
            SELECT c.oid, c.reltoastrelid FROM pg_catalog.pg_class c
              JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
              JOIN pg_catalog.pg_roles r ON r.oid = c.relowner
             WHERE n.nspname = %s AND c.relname IN (%s, %s) AND c.relkind = 'r' AND r.rolname = %s
        ), storage AS (
            SELECT oid FROM tables UNION SELECT reltoastrelid FROM tables WHERE reltoastrelid <> 0
        ), allowed AS (
            SELECT oid FROM storage
            UNION SELECT i.indexrelid FROM pg_catalog.pg_index i JOIN storage s ON s.oid = i.indrelid
        )
        SELECT (SELECT pg_catalog.count(*) = 2 FROM tables)
           AND NOT EXISTS (
               SELECT FROM pg_catalog.pg_class c JOIN pg_catalog.pg_roles r ON r.oid = c.relowner
                WHERE r.rolname = %s AND c.oid NOT IN (SELECT oid FROM allowed)
           ) AND EXISTS (
               SELECT FROM pg_catalog.pg_namespace n JOIN pg_catalog.pg_roles r ON r.oid = n.nspowner
                WHERE n.nspname = %s AND r.rolname = %s
           ) AND NOT EXISTS (
               SELECT FROM pg_catalog.pg_namespace n JOIN pg_catalog.pg_roles r ON r.oid = n.nspowner
                WHERE r.rolname = %s
           )
    """, (SCHEMA, names.batch_table, names.entry_table, names.owner, names.owner, SCHEMA, supervisor, names.owner)).fetchone()
    require_match(ownership == (True,), "w5_generated_rank_admission_study_objects")


def verify_rank_privileges(connection, names, *, writer_open):
    for role in (RANK_LOGIN, names.owner):
        study_owner = role == names.owner
        writer_enabled = study_owner and writer_open
        captures = RANK_RELATIONS + STUDY_RELATIONS if study_owner else RANK_RELATIONS
        allowed = connection.execute("""
            WITH expected(schema_name, relation_name) AS (
                SELECT * FROM ROWS FROM (pg_catalog.unnest(%s::text[]), pg_catalog.unnest(%s::text[]))
            ), application_schemas AS (
                SELECT oid, nspname FROM pg_catalog.pg_namespace
                 WHERE pg_catalog.left(nspname, 3) <> 'pg_' AND nspname <> 'information_schema'
            ), relations AS (
                SELECT c.oid, c.relkind, n.oid AS schema_oid, c.reltype,
                       e.relation_name IS NOT NULL AS capture,
                       %s AND n.nspname = %s AND c.relname IN (%s, %s) AS study_writer
                  FROM pg_catalog.pg_class c JOIN application_schemas n ON n.oid = c.relnamespace
                  LEFT JOIN expected e ON e.schema_name = n.nspname AND e.relation_name = c.relname
                 WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
            ), study_types AS (
                SELECT t.oid, t.typarray FROM pg_catalog.pg_type t
                  JOIN relations r ON r.reltype = t.oid AND r.study_writer
            ), current_store AS (
                SELECT oid FROM pg_catalog.pg_database WHERE datname = pg_catalog.current_database()
            ), principal AS (
                SELECT oid FROM pg_catalog.pg_roles WHERE rolname = %s
            )
            SELECT (SELECT pg_catalog.count(*) FROM relations r
                     WHERE r.capture AND r.relkind IN ('r', 'p')
                       AND pg_catalog.has_schema_privilege(%s, r.schema_oid, 'USAGE')
                       AND pg_catalog.has_table_privilege(%s, r.oid, 'SELECT'))
                       = (SELECT pg_catalog.count(*) FROM expected)
               AND NOT pg_catalog.has_database_privilege(%s, pg_catalog.current_database(), 'CREATE')
               AND pg_catalog.has_database_privilege(%s, pg_catalog.current_database(), 'TEMP') = %s
               AND pg_catalog.has_database_privilege(%s, pg_catalog.current_database(), 'CONNECT') = %s
               AND NOT EXISTS (
                   SELECT FROM pg_catalog.pg_database db WHERE db.datallowconn
                     AND db.datname <> pg_catalog.current_database()
                     AND pg_catalog.has_database_privilege(%s, db.oid, 'CONNECT')
               ) AND NOT EXISTS (
                   SELECT FROM application_schemas n
                    WHERE pg_catalog.has_schema_privilege(%s, n.oid, 'CREATE')
                          <> (%s AND n.nspname = %s)
               ) AND (NOT %s OR (
                   pg_catalog.has_schema_privilege(%s, %s, 'USAGE')
                   AND pg_catalog.has_schema_privilege(%s, 'repomap_vector', 'USAGE')
                   AND (SELECT pg_catalog.count(*) FROM relations r WHERE r.study_writer
                        AND pg_catalog.has_table_privilege(%s, r.oid, 'SELECT')
                        AND pg_catalog.has_table_privilege(%s, r.oid, 'INSERT')) = 2
               )) AND NOT EXISTS (
                   SELECT FROM relations r WHERE NOT r.study_writer
                     AND CASE WHEN r.relkind = 'S'
                         THEN pg_catalog.has_sequence_privilege(%s, r.oid, 'USAGE, SELECT, UPDATE')
                         ELSE pg_catalog.has_any_column_privilege(%s, r.oid,
                                  'INSERT, UPDATE, REFERENCES, SELECT WITH GRANT OPTION')
                              OR pg_catalog.has_table_privilege(%s, r.oid, 'DELETE, TRUNCATE, TRIGGER')
                              OR (NOT r.capture AND pg_catalog.has_any_column_privilege(%s, r.oid, 'SELECT'))
                         END
               ) AND NOT EXISTS (
                   SELECT FROM pg_catalog.pg_proc p JOIN application_schemas n ON p.pronamespace = n.oid
                    WHERE p.prosecdef AND pg_catalog.has_schema_privilege(%s, n.oid, 'USAGE')
                      AND pg_catalog.has_function_privilege(%s, p.oid, 'EXECUTE')
               ) AND NOT EXISTS (
                   SELECT FROM pg_catalog.pg_shdepend d JOIN principal r ON r.oid = d.refobjid
                    WHERE d.refclassid = 'pg_catalog.pg_authid'::pg_catalog.regclass AND d.deptype = 'o'
                      AND NOT (%s AND d.dbid = (SELECT oid FROM current_store) AND (
                          d.classid = 'pg_catalog.pg_class'::pg_catalog.regclass
                          OR (d.classid = 'pg_catalog.pg_type'::pg_catalog.regclass
                              AND d.objid IN (SELECT oid FROM study_types UNION SELECT typarray FROM study_types))
                      ))
               )
        """, ([namespace for namespace, _ in captures], [name for _, name in captures],
              study_owner, SCHEMA, names.batch_table, names.entry_table, role, role, role,
              role, role, writer_enabled, role, writer_open and not study_owner, role, role, writer_enabled, SCHEMA, study_owner,
              role, SCHEMA, role, role, role, role, role, role, role, role, role, study_owner)).fetchone()
        require_match(allowed == (True,), "w5_generated_rank_admission_effective_privileges")


def admit_generated_rank(connection, *, route, catalog_identity, verify_owned_database):
    """Enable rank only after committed retirement and restricted object checks."""
    names = StudyNames(catalog_identity)
    rank, owner, supervisor = map(sql.Identifier, (RANK_LOGIN, names.owner, route.supervisor))
    schema = sql.Identifier(SCHEMA)
    relations = sql.SQL(", ").join(sql.Identifier(namespace, name) for namespace, name in RANK_RELATIONS)
    study_relations = sql.SQL(", ").join(sql.Identifier(namespace, name) for namespace, name in STUDY_RELATIONS)
    schemas = sql.SQL(", ").join(sql.Identifier(name) for name in sorted({namespace for namespace, _ in RANK_RELATIONS}))
    with connection.transaction():
        verify_route(connection, route, verify_owned_database)
        require_match(publisher_drained(connection, route.supervisor), "w5_generated_rank_admission_publisher_session")
        verify_closed_roles(connection, names)
        connection.execute(sql.SQL("ALTER SCHEMA {} OWNER TO {}").format(schema, supervisor))
        connection.execute(sql.SQL("REVOKE CREATE ON SCHEMA {} FROM {}, PUBLIC").format(schema, owner))
        for legacy in ("rebuilds", "embeddings"):
            relation = sql.Identifier(SCHEMA, legacy)
            connection.execute(sql.SQL("ALTER TABLE {} OWNER TO {}").format(relation, supervisor))
            connection.execute(sql.SQL("REVOKE ALL ON TABLE {} FROM {}, {}, PUBLIC").format(relation, rank, owner))
        verify_study_objects(connection, names, route.supervisor)
        connection.execute(sql.SQL("GRANT SELECT ON TABLE {} TO {}, {}").format(relations, rank, owner))
        connection.execute(sql.SQL("GRANT SELECT ON TABLE {} TO {}").format(study_relations, owner))
        connection.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}, {}").format(schemas, rank, owner))
        # PostgreSQL 16 checks CREATE on the table namespace when the owner builds its HNSW index.
        connection.execute(sql.SQL("GRANT USAGE, CREATE ON SCHEMA {} TO {}").format(schema, owner))
        connection.execute(sql.SQL("GRANT USAGE ON SCHEMA repomap_vector TO {}").format(owner))
        connection.execute(sql.SQL("GRANT TEMPORARY ON DATABASE {} TO {}").format(sql.Identifier(STUDY_DATABASE), owner))
        connection.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(STUDY_DATABASE), rank))
        connection.execute(sql.SQL("GRANT {} TO {} WITH SET TRUE").format(owner, rank))
        membership = connection.execute("""
            SELECT pg_catalog.count(*) = 1 AND coalesce(pg_catalog.bool_and(
                g.rolname = %s AND m.set_option AND NOT (m.inherit_option OR m.admin_option)
            ), false)
              FROM pg_catalog.pg_auth_members m
              JOIN pg_catalog.pg_roles r ON r.oid = m.member
              JOIN pg_catalog.pg_roles g ON g.oid = m.roleid
             WHERE r.rolname = %s
        """, (names.owner, RANK_LOGIN)).fetchone()
        require_match(membership == (True,), "w5_generated_rank_admission_membership")
        verify_rank_privileges(connection, names, writer_open=True)
        connection.execute(sql.SQL("ALTER ROLE {} LOGIN").format(rank))
    require_match(verify_owned_database() is True, "w5_generated_rank_admission_route")


def retire_generated_study_writer(connection, *, route, names, rank, grade):
    """Remove the generated owner's only DDL grants before opening grade."""
    require_match((rank, grade) == (RANK_LOGIN, GRADE_LOGIN) and route.database == STUDY_DATABASE,
                  "w5_generated_study_writer_scope")
    database, schema, owner, rank_role = map(sql.Identifier, (route.database, SCHEMA, names.owner, rank))
    connection.execute(sql.SQL("REVOKE CREATE ON SCHEMA {} FROM {}").format(schema, owner))
    connection.execute(sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM {}").format(database, owner))
    connection.execute(sql.SQL("REVOKE {} FROM {}").format(owner, rank_role))
    connection.execute(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM {}").format(database, rank_role))
    verify_closed_roles(connection, names)
    verify_study_objects(connection, names, route.supervisor)
    observed = connection.execute("""
        SELECT NOT EXISTS (
            SELECT FROM pg_catalog.pg_namespace n
             WHERE pg_catalog.has_schema_privilege(%s, n.oid, 'CREATE')
                OR pg_catalog.has_schema_privilege(%s, n.oid, 'CREATE')
        ) AND NOT pg_catalog.has_database_privilege(%s, pg_catalog.current_database(), 'TEMP')
          AND NOT pg_catalog.has_database_privilege(%s, pg_catalog.current_database(), 'CONNECT, TEMP')
    """, (rank, names.owner, names.owner, rank)).fetchone()
    require_match(observed == (True,), "w5_generated_study_writer_grants")
    verify_rank_privileges(connection, names, writer_open=False)
