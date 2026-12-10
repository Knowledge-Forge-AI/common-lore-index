"""Install the candidate schema and create the study relations in a disposable PostgreSQL study database.

Product-side home of the W5 study catalog producer. The definitions moved verbatim from test support, where
NATIVE7 exercised them; test support re-exports the same objects. No test support and no qualification module is
imported.
"""

from __future__ import annotations

from collections.abc import Sequence
import json
import os
import re
from typing import Any, Protocol

from common_lore_index.storage.errors import StorageSchemaError
from common_lore_index.storage.psql import run_psql
from common_lore_index.storage.semantic_candidate_import import candidate_schema_sql
from retrieval_public_text_study_catalog import StudyCatalog, build_create_sql, parse_relation_state
from retrieval_public_text_study_schema import StudyNames
from retrieval_semantic_ann_sql import DEFAULT_OWNER_IDENTITY
from retrieval_semantic_experiment_contracts import ExperimentRefusal


READ_ROLE = "w5_experiment_reader"
WRITE_ROLE = "w5_experiment_enrichment"
HNSW_OWNER_ROLE = DEFAULT_OWNER_IDENTITY
_ROLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}\Z")


class PostgresHandle(Protocol):
    """Minimal disposable fixture surface; no arbitrary connection is accepted."""

    @property
    def psql_command(self) -> str: ...

    @property
    def psql_args(self) -> Sequence[str]: ...

    def psql_scalar(self, sql: str) -> str: ...


def _role_sql(role: str) -> str:
    if type(role) is not str or _ROLE.fullmatch(role) is None:
        raise ExperimentRefusal("invalid_postgres_role")
    return '"' + role + '"'


def execute_sql(postgres: PostgresHandle, sql: str, *, role: str | None = None) -> None:
    text = (f"SET ROLE {_role_sql(role)};\n" if role is not None else "") + sql
    run_psql(
        [postgres.psql_command, *postgres.psql_args, "-qAt", "-v", "ON_ERROR_STOP=1"],
        input_text=text,
    )


def install_candidate_schema(postgres: PostgresHandle) -> None:
    """Install only the already-present extension and invocation-owned schema."""
    available = postgres.psql_scalar(
        "SELECT count(*) FROM pg_available_extension_versions "
        "WHERE name = 'vector' AND version = '0.8.7'"
    )
    if available != "1":
        raise ExperimentRefusal("extension_unsupported")
    execute_sql(
        postgres,
        f"CREATE ROLE {_role_sql(READ_ROLE)} NOLOGIN; "
        f"CREATE ROLE {_role_sql(WRITE_ROLE)} NOLOGIN; "
        f"CREATE ROLE {_role_sql(HNSW_OWNER_ROLE)} NOLOGIN; "
        "CREATE SCHEMA repomap_vector; "
        "CREATE EXTENSION vector WITH SCHEMA repomap_vector VERSION '0.8.7';",
    )
    execute_sql(
        postgres,
        candidate_schema_sql(read_principal=READ_ROLE, enrichment_principal=WRITE_ROLE),
    )
    execute_sql(
        postgres,
        f"ALTER TABLE repomap_enrichment.rebuilds OWNER TO {_role_sql(HNSW_OWNER_ROLE)}; "
        f"ALTER TABLE repomap_enrichment.embeddings OWNER TO {_role_sql(HNSW_OWNER_ROLE)}; "
        f"GRANT USAGE, CREATE ON SCHEMA repomap_enrichment TO {_role_sql(HNSW_OWNER_ROLE)}; "
        f"GRANT USAGE ON SCHEMA repomap_vector TO {_role_sql(HNSW_OWNER_ROLE)}; "
        f"GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA repomap_vector TO {_role_sql(HNSW_OWNER_ROLE)}; "
        f"GRANT SELECT ON public.repositories, public.runs, public.canonical_nodes, "
        f"public.canonical_evidence, public.canonical_node_evidence TO {_role_sql(HNSW_OWNER_ROLE)};",
    )


def _env() -> dict[str, str]:
    environment = dict(os.environ)
    environment.pop("PGOPTIONS", None)
    return environment


def run_study_sql(postgres: PostgresHandle, sql: str, *, nul: bool = False) -> str:
    """One psql process; ``nul`` selects the NUL record separator for the ANN transaction."""
    command = [postgres.psql_command, *postgres.psql_args, "-X", "-qAt0" if nul else "-qAt", "-v", "ON_ERROR_STOP=1"]
    return run_psql(command, input_text=sql, env=_env()).stdout


def _as_owner(names: StudyNames, sql: str) -> str:
    return f'SET ROLE "{names.owner}";\n{sql}\n'


def _json_object(stdout: str) -> dict[str, Any]:
    try:
        value = json.loads(stdout)
    except ValueError:
        raise StorageSchemaError("study readback did not return one JSON document") from None
    if not isinstance(value, dict):
        raise StorageSchemaError("study readback did not return an object")
    return value


def create_study_relations(postgres: PostgresHandle, names: StudyNames) -> StudyCatalog:
    """Create both relations and record them with their constraint-index children; no index registered yet."""
    payload = _json_object(run_study_sql(postgres, _as_owner(names, build_create_sql(names))))
    return StudyCatalog(parse_relation_state(payload, names))


__all__ = [
    "HNSW_OWNER_ROLE", "PostgresHandle", "READ_ROLE", "WRITE_ROLE", "create_study_relations", "execute_sql",
    "install_candidate_schema", "run_study_sql",
]
