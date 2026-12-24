"""Verify the closed-world disposable database before W5 grade admission."""

from psycopg import sql

from retrieval_public_text_study_schema import SCHEMA
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_observer import _CAPTURE_RELATIONS


DATABASE_BASELINE = """
    WITH principals AS (
        SELECT oid, rolname, rolcanlogin FROM pg_catalog.pg_roles WHERE rolname IN (%s, %s, %s)
    )
    SELECT (SELECT pg_catalog.count(*) FROM principals) = 3
       AND NOT EXISTS (
           SELECT FROM pg_catalog.pg_database d
             CROSS JOIN LATERAL pg_catalog.aclexplode(
                 COALESCE(d.datacl, pg_catalog.acldefault('d', d.datdba))
             ) AS acl
            WHERE acl.grantee = 0 AND (
                (d.datallowconn AND acl.privilege_type = 'CONNECT')
                OR (d.datname = pg_catalog.current_database() AND acl.privilege_type = 'TEMPORARY')
            )
       )
       AND NOT EXISTS (
           SELECT FROM pg_catalog.pg_database d CROSS JOIN principals p
            WHERE d.datallowconn AND d.datname <> pg_catalog.current_database()
              AND pg_catalog.has_database_privilege(p.oid, d.oid, 'CONNECT')
       )
       AND NOT EXISTS (
           SELECT FROM principals p
            WHERE (p.rolname <> %s AND p.rolcanlogin)
               OR pg_catalog.has_database_privilege(p.oid, pg_catalog.current_database(), 'CREATE')
               OR (p.rolname <> %s AND pg_catalog.has_database_privilege(p.oid, pg_catalog.current_database(), 'CONNECT'))
               OR (p.rolname <> %s AND pg_catalog.has_database_privilege(p.oid, pg_catalog.current_database(), 'TEMP'))
               OR EXISTS (
                   SELECT FROM pg_catalog.pg_namespace n
                    WHERE (n.nspname <> %s OR p.rolname <> %s)
                      AND pg_catalog.has_schema_privilege(p.oid, n.oid, 'CREATE')
               )
       )
       AND NOT EXISTS (
           SELECT FROM pg_catalog.pg_auth_members m
             LEFT JOIN principals granted ON m.roleid = granted.oid
             LEFT JOIN principals member ON m.member = member.oid
            WHERE (granted.oid IS NOT NULL OR member.oid IS NOT NULL)
              AND NOT COALESCE(granted.rolname = %s AND member.rolname = %s
                               AND m.set_option AND NOT m.admin_option AND NOT m.inherit_option, FALSE)
       )
"""

CLOSED_STUDY = """
    WITH study_principals AS (
        SELECT oid FROM pg_catalog.pg_roles WHERE rolname IN (%s, %s, %s)
    ), grade AS (
        SELECT oid FROM pg_catalog.pg_roles WHERE rolname = %s
    ), study_tables AS (
        SELECT c.oid, c.relowner, c.relacl, c.relrowsecurity, c.relforcerowsecurity
          FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = %s AND c.relname IN (%s, %s) AND c.relkind = 'r'
    )
    SELECT (SELECT pg_catalog.count(*) FROM study_principals) = 3
       AND (SELECT pg_catalog.count(*) FROM study_tables) = 2
       AND NOT EXISTS (
           SELECT FROM pg_catalog.pg_roles
            WHERE rolname <> %s AND (rolcanlogin OR rolsuper OR rolcreaterole
                                      OR rolcreatedb OR rolreplication OR rolbypassrls)
       )
       AND NOT EXISTS (
           SELECT FROM pg_catalog.pg_stat_activity
            WHERE backend_type = 'client backend' AND pid <> pg_catalog.pg_backend_pid()
       )
       AND NOT EXISTS (
           SELECT FROM pg_catalog.pg_prepared_xacts WHERE database = pg_catalog.current_database()
       )
       AND NOT EXISTS (
           SELECT FROM pg_catalog.pg_auth_members m JOIN study_principals AS r
             ON m.roleid = r.oid OR m.member = r.oid
       )
       AND NOT EXISTS (
           SELECT FROM study_tables t
             CROSS JOIN LATERAL pg_catalog.aclexplode(
                 COALESCE(t.relacl, pg_catalog.acldefault('r', t.relowner))
             ) AS acl
            WHERE acl.grantee <> t.relowner OR acl.grantor <> t.relowner
       )
       AND NOT EXISTS (
           SELECT FROM study_tables t JOIN pg_catalog.pg_attribute a ON a.attrelid = t.oid
             CROSS JOIN LATERAL pg_catalog.aclexplode(a.attacl) AS acl
            WHERE a.attnum > 0 AND NOT a.attisdropped
              AND (acl.grantee <> t.relowner OR acl.grantor <> t.relowner)
       )
       AND NOT EXISTS (
           SELECT FROM pg_catalog.pg_proc routine JOIN pg_catalog.pg_namespace n ON n.oid = routine.pronamespace
            WHERE routine.proowner IN (SELECT oid FROM study_principals)
               OR (
                   routine.prosecdef AND n.nspname NOT IN ('pg_catalog', 'information_schema')
                   AND (n.nspname = ANY(%s::text[]) OR pg_catalog.has_schema_privilege(grade.oid, n.oid, 'USAGE'))
                   AND pg_catalog.has_function_privilege(grade.oid, routine.oid, 'EXECUTE')
               )
       )
       AND NOT EXISTS (
           SELECT FROM study_tables t
            WHERE t.relrowsecurity OR t.relforcerowsecurity
               OR EXISTS (SELECT FROM pg_catalog.pg_policy policy WHERE policy.polrelid = t.oid)
       )
      FROM grade
"""


def verify_prepared_database(connection, *, names, rank, grade):
    """Refuse durable excess authority before disabling the rank login."""
    params = (rank, names.owner, grade, rank, rank, names.owner, SCHEMA, names.owner, names.owner, rank)
    require_match(connection.execute(DATABASE_BASELINE, params).fetchone() == (True,),
                  "w5_retirement_database_public_privileges")


def verify_study_closed(connection, route, names, rank, grade):
    """Refuse surviving principals, grants, routines and row policies."""
    grade_schemas = sorted({SCHEMA, *(name for name, _ in _CAPTURE_RELATIONS)})
    observed = connection.execute(CLOSED_STUDY, (
        rank, names.owner, grade, grade, SCHEMA, names.batch_table, names.entry_table,
        route.supervisor, grade_schemas,
    )).fetchone()
    require_match(observed == (True,), "w5_retirement_closed_disposable_scope")



RETIRED_PRIVILEGES = """
    WITH principals AS (
        SELECT oid, rolname, rolcanlogin FROM pg_catalog.pg_roles WHERE rolname IN (%s, %s, %s)
    ), study_tables AS (
        SELECT c.oid, c.reltoastrelid FROM pg_catalog.pg_class c
          JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
          JOIN pg_catalog.pg_roles r ON r.oid = c.relowner
         WHERE n.nspname = %s AND c.relname IN (%s, %s) AND c.relkind = 'r'
           AND r.rolname = %s
    ), storage AS (
        SELECT oid FROM study_tables UNION SELECT reltoastrelid FROM study_tables WHERE reltoastrelid <> 0
    ), allowed AS (
        SELECT oid FROM storage
        UNION SELECT i.indexrelid FROM pg_catalog.pg_index i JOIN storage s ON s.oid = i.indrelid
    )
    SELECT (SELECT pg_catalog.count(*) = 3 FROM principals)
       AND (SELECT pg_catalog.count(*) = 2 FROM study_tables)
       AND EXISTS (
           SELECT FROM pg_catalog.pg_namespace n JOIN pg_catalog.pg_roles r ON r.oid = n.nspowner
            WHERE n.nspname = %s AND r.rolname = %s
       )
       AND NOT EXISTS (
           SELECT FROM pg_catalog.pg_class c JOIN principals p ON p.oid = c.relowner
            WHERE p.rolname <> %s OR c.oid NOT IN (SELECT oid FROM allowed)
       )
       AND NOT EXISTS (
           SELECT FROM principals p
            WHERE p.rolcanlogin
               OR pg_catalog.has_database_privilege(p.oid, pg_catalog.current_database(), 'CONNECT, TEMP, CREATE')
               OR EXISTS (
                   SELECT FROM pg_catalog.pg_namespace n
                    WHERE pg_catalog.has_schema_privilege(p.oid, n.oid, 'CREATE')
               )
               OR EXISTS (
                   SELECT FROM pg_catalog.pg_database db WHERE db.datallowconn
                     AND pg_catalog.has_database_privilege(p.oid, db.oid, 'CONNECT')
               )
       )
"""


def retire_enrolled_study_writer(connection, *, route, names, enrollment):
    """Revoke the enrolled principals in the already verified supervisor transaction."""
    require_match((enrollment.database, enrollment.supervisor, enrollment.server_version_number)
                  == (route.database, route.supervisor, route.server_version_number)
                  and (enrollment.study_owner, enrollment.batch_table, enrollment.entry_table)
                  == (names.owner, names.batch_table, names.entry_table), "w5_enrolled_study_writer_scope")
    verify_prepared_database(connection, names=names, rank=enrollment.rank, grade=enrollment.grade)
    database, schema, owner, rank = map(sql.Identifier, (route.database, SCHEMA, names.owner, enrollment.rank))
    connection.execute(sql.SQL("REVOKE CREATE ON SCHEMA {} FROM {}").format(schema, owner))
    connection.execute(sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM {}").format(database, owner))
    connection.execute(sql.SQL("REVOKE {} FROM {}").format(owner, rank))
    connection.execute(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM {}").format(database, rank))
    verify_study_closed(connection, route, names, enrollment.rank, enrollment.grade)
    observed = connection.execute(RETIRED_PRIVILEGES, (
        enrollment.rank, names.owner, enrollment.grade, SCHEMA, names.batch_table, names.entry_table, names.owner,
        SCHEMA, route.supervisor, names.owner,
    )).fetchone()
    require_match(observed == (True,), "w5_retirement_effective_residual_grants")
