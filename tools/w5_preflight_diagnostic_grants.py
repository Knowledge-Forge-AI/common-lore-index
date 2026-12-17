"""P's PostgreSQL login for the W5 preflight diagnostic (ADR 0244; recovery spec 5.1, G.10 reading R2).

P reads the publications only: the canonical accepted publication and rank text, and the lexical capture readback.
Its login is fresh for each diagnostic and is never the rank login. It has ``LOGIN`` and no other role attribute, no
role membership (so no ``SET ROLE`` to the catalog owner), ``CONNECT`` on the study database, ``USAGE`` on the
``public`` and ``cloe_lexical`` schemas and ``SELECT`` on their tables, and nothing else: no write, ``TEMPORARY``,
``CREATE`` or study-catalog privilege. ``GRANTS`` is the exact statement list the envelope pins by digest, and
``verify_measurement_login`` is one read-only query over the system catalogs that proves the resulting authority.

``prepare_measurement_configuration`` renders P's configuration from the publisher home's template with the frozen
renderer, exactly as the rank role's configuration is rendered, and publishes it with the guest-owned publisher.
"""

from hashlib import sha256
import json
from pathlib import Path
import re
import tomllib

from psycopg import sql

from retrieval_supplement_primitives import digest_json
from retrieval_w5_matched_authority import PostgresAuthority
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_generated_postgres_bootstrap import GRADE_LOGIN, PUBLISHER_LOGIN, RANK_LOGIN, STUDY_DATABASE
from w5_generated_role_config import CONFIG_LIMIT, CONFIG_MEMBER, CREDENTIAL_MEMBER, RoleConfiguration, _render
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_preflight_diagnostic_inputs import MEASUREMENT_LOGIN
SCHEMAS = ("public", "cloe_lexical")
GRANTS = (
    "CREATE ROLE {login} LOGIN NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS NOINHERIT PASSWORD {secret}",
    "GRANT CONNECT ON DATABASE {database} TO {login}",
    "GRANT USAGE ON SCHEMA public, cloe_lexical TO {login}",
    "GRANT SELECT ON ALL TABLES IN SCHEMA public, cloe_lexical TO {login}",
)
_VERIFY_SQL = """
SELECT r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls
                              OR r.rolinherit)
   AND NOT EXISTS (SELECT FROM pg_catalog.pg_auth_members m WHERE m.member = r.oid OR m.roleid = r.oid)
   AND pg_catalog.has_database_privilege(r.oid, %(database)s, 'CONNECT')
   AND NOT pg_catalog.has_database_privilege(r.oid, %(database)s, 'CREATE')
   AND NOT pg_catalog.has_database_privilege(r.oid, %(database)s, 'TEMPORARY')
   AND NOT EXISTS (
       SELECT FROM pg_catalog.pg_namespace n
        WHERE pg_catalog.left(n.nspname, 3) <> 'pg_' AND n.nspname <> 'information_schema'
          AND (pg_catalog.has_schema_privilege(r.oid, n.oid, 'CREATE')
               OR (pg_catalog.has_schema_privilege(r.oid, n.oid, 'USAGE') AND n.nspname <> ALL(%(schemas)s))))
   AND NOT EXISTS (
       SELECT FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE pg_catalog.left(n.nspname, 3) <> 'pg_' AND n.nspname <> 'information_schema'
          AND c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
          AND CASE WHEN c.relkind = 'S' THEN pg_catalog.has_sequence_privilege(r.oid, c.oid, 'USAGE, SELECT, UPDATE')
                   ELSE pg_catalog.has_any_column_privilege(r.oid, c.oid, 'INSERT, UPDATE, REFERENCES')
                        OR pg_catalog.has_table_privilege(r.oid, c.oid, 'DELETE, TRUNCATE, TRIGGER')
                        OR (n.nspname <> ALL(%(schemas)s) AND pg_catalog.has_any_column_privilege(r.oid, c.oid, 'SELECT'))
              END)
   AND NOT EXISTS (SELECT FROM pg_catalog.pg_roles o WHERE o.rolname = ANY(%(others)s) AND o.oid = r.oid)
  FROM pg_catalog.pg_roles r WHERE r.rolname = %(login)s
"""


def grants_sha256() -> str:
    """The envelope's ``grants_sha256``: the statement templates, schemas and login name."""
    return sha256(json.dumps({"login": MEASUREMENT_LOGIN, "schemas": list(SCHEMAS), "grants": list(GRANTS)},
                             sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def verify_measurement_login(connection) -> None:
    row = connection.execute(_VERIFY_SQL, {"database": STUDY_DATABASE, "schemas": list(SCHEMAS),
                                           "login": MEASUREMENT_LOGIN,
                                           "others": [PUBLISHER_LOGIN, RANK_LOGIN, GRADE_LOGIN]}).fetchall()
    require_match(row == [(True,)], "w5_diagnostic_measurement_grants")


def grant_measurement_login(connection, *, secret: str) -> None:
    """Create P's login and its read grants in one transaction on the study database, then verify them."""
    require_match(type(secret) is str and re.fullmatch(r"[0-9a-f]{48}", secret) is not None,
                  "w5_diagnostic_measurement_secret")
    names = {"login": sql.Identifier(MEASUREMENT_LOGIN), "secret": sql.Literal(secret),
             "database": sql.Identifier(STUDY_DATABASE)}
    with connection.transaction():
        absent = connection.execute("SELECT NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = %s)",
                                    (MEASUREMENT_LOGIN,)).fetchone()
        require_match(absent == (True,), "w5_diagnostic_measurement_login_exists")
        for statement in GRANTS:
            connection.execute(sql.SQL(statement).format(**{key: value for key, value in names.items()
                                                             if "{" + key + "}" in statement}))
        verify_measurement_login(connection)


def prepare_measurement_configuration(
    template: bytes, *, template_sha256: str, root: Path, secret: str, guest_uid: int, guest_gid: int,
) -> RoleConfiguration:
    """P's ``body.cloe.toml`` and ``pgpass.secret``, rendered from the publisher home's template."""
    require_match(type(template) is bytes and 0 < len(template) <= CONFIG_LIMIT
                  and sha256(template).hexdigest() == digest_value(template_sha256)
                  and type(secret) is str and re.fullmatch(r"[0-9a-f]{48}", secret) is not None,
                  "w5_diagnostic_measurement_config")
    text = template.decode("utf-8")
    data = tomllib.loads(text)
    postgres = data.get("postgres")
    require_match(data.get("storage") == {"backend": "postgresql"} and type(postgres) is dict
                  and postgres.get("user") == PUBLISHER_LOGIN and postgres.get("database") == STUDY_DATABASE
                  and not any(root.iterdir()), "w5_diagnostic_measurement_config")
    config = _render(text, data, MEASUREMENT_LOGIN)
    publish = bind_guest_member_publisher(root, guest_uid=guest_uid, guest_gid=guest_gid, maximum=CONFIG_LIMIT)
    credential_pin = publish(CREDENTIAL_MEMBER, secret.encode("ascii"))
    config_pin = publish(CONFIG_MEMBER, config)
    digest = digest_json(((CONFIG_MEMBER, config_pin),)).removeprefix("sha256:")
    return RoleConfiguration(PostgresAuthority(digest, MEASUREMENT_LOGIN), config_pin, credential_pin)
