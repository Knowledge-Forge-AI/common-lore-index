"""Verify a dedicated W5 capture login against the study's relation grants."""

from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from common_lore_index.ops.config_records import OpsConfig, OpsGraphConfig
from common_lore_index.ops.lexical_publication import lexical_connection_parameters, resolve_ops_graph
from common_lore_index.ops.lexical_service import _fresh_ops_config
from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from common_lore_index.retrieval.publication_binding import ProjectionInputs
from common_lore_index.storage.lexical_driver import LexicalRoleDeniedError, execute_fetchone, lexical_connection_scope
from retrieval_body_study_files import read_member
from retrieval_public_text_study_schema import SCHEMA, StudyNames
from retrieval_semantic_provenance import (
    AcceptedStoreReadback, VerifiedPublicationPin, verify_publication_provenance_from_adapter,
)
from retrieval_supplement_primitives import digest_json
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_publication_readback import read_postgres_matched_accepted_publication


_CAPTURE_RELATIONS = (
    ("public", "repositories"),
    ("public", "runs"),
    ("public", "graph_publication_authority"),
    ("cloe_lexical", "authority"),
    ("cloe_lexical", "generations"),
    ("cloe_lexical", "documents"),
    ("cloe_lexical", "chunks"),
)

_OBSERVER_SQL = """
WITH expected(schema_name, relation_name) AS (
    SELECT * FROM ROWS FROM (pg_catalog.unnest(%s::text[]), pg_catalog.unnest(%s::text[]))
), application_schemas AS (
    SELECT oid, nspname FROM pg_catalog.pg_namespace
    WHERE pg_catalog.left(nspname, 3) <> 'pg_' AND nspname <> 'information_schema'
), relations AS (
    SELECT c.oid, c.relkind, n.oid AS schema_oid, e.relation_name IS NOT NULL AS expected
    FROM pg_catalog.pg_class c JOIN application_schemas n ON n.oid = c.relnamespace
    LEFT JOIN expected e ON e.schema_name = n.nspname AND e.relation_name = c.relname
    WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
)
SELECT current_user = %s AND session_user = %s
  AND pg_catalog.current_setting('transaction_read_only') = 'on'
  AND EXISTS (
      SELECT FROM pg_catalog.pg_roles r
      WHERE r.rolname = current_user AND r.rolcanlogin
        AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls)
        AND NOT EXISTS (SELECT FROM pg_catalog.pg_auth_members m WHERE m.member = r.oid)
  )
  AND NOT pg_catalog.has_database_privilege(pg_catalog.current_database(), 'CREATE')
  AND NOT EXISTS (SELECT FROM application_schemas n WHERE pg_catalog.has_schema_privilege(n.oid, 'CREATE'))
  AND (SELECT pg_catalog.count(*) FROM relations r WHERE r.expected AND r.relkind IN ('r', 'p')
       AND pg_catalog.has_schema_privilege(r.schema_oid, 'USAGE') AND pg_catalog.has_table_privilege(r.oid, 'SELECT'))
      = (SELECT pg_catalog.count(*) FROM expected)
  AND NOT EXISTS (
      SELECT FROM relations r
      WHERE CASE WHEN r.relkind = 'S' THEN pg_catalog.has_sequence_privilege(r.oid, 'USAGE, SELECT, UPDATE')
                 ELSE pg_catalog.has_any_column_privilege(r.oid, 'INSERT, UPDATE, REFERENCES, SELECT WITH GRANT OPTION')
                      OR pg_catalog.has_table_privilege(r.oid, 'DELETE, TRUNCATE, TRIGGER')
                      OR (NOT r.expected AND pg_catalog.has_any_column_privilege(r.oid, 'SELECT'))
            END
  )
"""


_INACTIVE_STUDY_ROLES_SQL = """
SELECT (SELECT pg_catalog.count(*) FROM pg_catalog.pg_roles
        WHERE rolname IN (%s, %s) AND NOT rolcanlogin) = 2
   AND NOT EXISTS (SELECT FROM pg_catalog.pg_stat_activity WHERE usename IN (%s, %s))
   AND pg_catalog.has_database_privilege(pg_catalog.current_database(), 'CONNECT')
   AND NOT EXISTS (
       SELECT FROM pg_catalog.pg_database db
       WHERE db.datallowconn AND db.datname <> pg_catalog.current_database()
         AND pg_catalog.has_database_privilege(db.oid, 'CONNECT')
   )
   AND NOT pg_catalog.has_database_privilege(pg_catalog.current_database(), 'TEMP')
   AND NOT EXISTS (
       SELECT FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON p.pronamespace = n.oid
       WHERE p.prosecdef AND n.nspname NOT IN ('pg_catalog', 'information_schema')
         AND pg_catalog.has_schema_privilege(n.oid, 'USAGE')
         AND pg_catalog.has_function_privilege(p.oid, 'EXECUTE')
   )
"""


def config_bytes(config: OpsConfig) -> str:
    home = Path(config.config_home) if config.config_home is not None else Path(config.config_path).parent
    names = config.config_files
    require_match(home.is_absolute() and 0 < len(names) <= 8 and len(set(names)) == len(names),
                  "postgres_config_files")
    identity = [(name, sha256(read_member(home, name, max_bytes=256 * 1024)).hexdigest()) for name in names]
    return digest_json(identity)


def observe_postgres_authority(config: OpsConfig, graph_id: str) -> PostgresAuthority:
    """Verify the authenticated role on the effective route under the bound config."""
    before = config_bytes(config)
    require_match(_fresh_ops_config(config) == config, "postgres_config_drift")
    graph = resolve_ops_graph(config, graph_id)
    params = lexical_connection_parameters(config, graph, read_only=True)
    with lexical_connection_scope(params, read_only=True) as connection:
        observed = execute_fetchone(
            connection, "SELECT current_user = %s AND session_user = %s", (params.user, params.user),
            operation="read_matched_rank_authority",
        )
        connection.rollback()
    require_match(observed == (True,) and config_bytes(config) == before, "postgres_rank_authority")
    return PostgresAuthority(before.removeprefix("sha256:"), params.user)


def verify_catalog_observer(connection: Any, role: str, names: StudyNames, *, retired_rank: str | None = None) -> None:
    """Refuse role memberships, excess relation privileges, and missing reads."""
    relations = (*_CAPTURE_RELATIONS, (SCHEMA, names.batch_table), (SCHEMA, names.entry_table))
    schemas, tables = zip(*relations, strict=True)
    observed = execute_fetchone(
        connection, _OBSERVER_SQL, (list(schemas), list(tables), role, role),
        operation="read_matched_observer_authority",
    )
    if observed != (True,):
        raise LexicalRoleDeniedError("Catalog observer identity or privileges differ from the bound role")
    if retired_rank is not None:
        inactive = execute_fetchone(
            connection, _INACTIVE_STUDY_ROLES_SQL, (retired_rank, names.owner, retired_rank, names.owner),
            operation="read_matched_study_roles",
        )
        if inactive != (True,):
            raise LexicalRoleDeniedError(
                "Rank retirement, catalog owner inactivity or observer privileges differ from the bound authority"
            )


@dataclass(frozen=True, slots=True)
class CatalogObserver:
    """Read a publication through the same restricted route as its capture."""

    role: str = field(repr=False)
    names: StudyNames
    retired_rank: str | None = field(default=None, repr=False)
    expected_config_sha256: str | None = None

    def __post_init__(self) -> None:
        require_match((self.retired_rank is None) == (self.expected_config_sha256 is None),
                      "observer_split_configuration_required")
        if self.expected_config_sha256 is not None:
            require_match(self.retired_rank != self.role, "postgres_observer_rank_retirement")
            digest_value(self.expected_config_sha256)

    def _require_configuration(self, config: OpsConfig) -> None:
        if self.expected_config_sha256 is not None:
            expected = "sha256:" + self.expected_config_sha256
            require_match(config_bytes(config) == expected and _fresh_ops_config(config) == config
                          and config_bytes(config) == expected, "observer_publication_configuration")

    def read_publication(self, config: OpsConfig, graph: OpsGraphConfig, sql: str) -> object:
        self._require_configuration(config)
        params = lexical_connection_parameters(config, graph, read_only=True)
        if params.user != self.role:
            raise LexicalRoleDeniedError("Publication observer differs from the bound role")
        with lexical_connection_scope(params, read_only=True) as connection:
            verify_catalog_observer(connection, self.role, self.names, retired_rank=self.retired_rank)
            row = execute_fetchone(connection, sql, operation="read_matched_observer_publication")
            connection.rollback()
        self._require_configuration(config)
        if row is None or len(row) != 1 or type(row[0]) is not str:
            raise ValueError("PostgreSQL observer publication readback is malformed")
        return json.loads(row[0])


@dataclass(frozen=True, slots=True)
class _GradePublicationReadback:
    config: OpsConfig = field(repr=False)
    graph_id: str
    observer: CatalogObserver
    projection_inputs: ProjectionInputs = field(repr=False)

    def __post_init__(self) -> None:
        require_match(type(self.config) is OpsConfig and type(self.observer) is CatalogObserver
                      and self.observer.expected_config_sha256 is not None, "grade_publication_authority")
        require_match(type(self.projection_inputs) is ProjectionInputs, "grade_publication_projection")

    def __call__(self) -> AcceptedStoreReadback:
        accepted, receipt, mapping = read_postgres_matched_accepted_publication(
            self.config, self.graph_id, observer=self.observer,
        )
        return AcceptedStoreReadback(
            self.graph_id, str(accepted.repository_id), "postgresql", mapping, receipt, self.projection_inputs,
        )


def bind_grade_publication(
    config: OpsConfig, graph_id: str, *, names: StudyNames, authority: SplitRuntimeAuthority,
    policy: BodyProjectionPolicy, projection_inputs: ProjectionInputs,
) -> VerifiedPublicationPin:
    """Issue the grader pin exclusively through its bound read-only observer."""
    require_match(type(authority) is SplitRuntimeAuthority, "grade_publication_authority")
    observer = CatalogObserver(
        authority.grade.login, names, authority.rank.login, authority.grade.configuration_sha256,
    )
    adapter = _GradePublicationReadback(config, graph_id, observer, projection_inputs)
    return verify_publication_provenance_from_adapter(adapter, policy=policy)


def require_grade_publication_readback(
    pin: VerifiedPublicationPin, config: OpsConfig, *, observer: CatalogObserver,
) -> None:
    """Refuse a valid pin backed by a different publication reader or configuration."""
    require_match(
        type(pin) is VerifiedPublicationPin and pin.is_factory_issued() and pin.backend == "postgresql",
        "grade_publication_observer_binding",
    )
    adapter = pin._readback_adapter
    require_match(
        type(config) is OpsConfig and type(observer) is CatalogObserver and observer.expected_config_sha256 is not None
        and type(adapter) is _GradePublicationReadback and adapter.config == config
        and adapter.graph_id == pin.graph_id and adapter.observer == observer,
        "grade_publication_observer_binding",
    )
