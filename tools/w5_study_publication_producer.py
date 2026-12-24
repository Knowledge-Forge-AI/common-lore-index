"""Write one isolated body home and publish it through the maintained refresh and readbacks.

Product-side home of the W5 study publication producer. ``write_body_home`` and ``publish_body_fixture`` moved
verbatim from test support, where NATIVE7 exercised them; only ``write_body_home``'s PostgreSQL annotation is now
the structural ``PostgresEndpoint`` instead of the test-support container record. Test support re-exports both.
No test support and no qualification module is imported.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Protocol

from common_lore_index.ops.config_local import LocalSqliteConfig, load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.local_refresh import initialize_local_graph, refresh_local_graph
from common_lore_index.ops.local_state_layout import attempts_namespace
from common_lore_index.ops.portable_refresh import execute_portable_refresh, portable_attempts_parent
from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from common_lore_index.storage.main import apply_migrations
from retrieval_body_values import BodyIdentity, require
from retrieval_supplement_files import publish_member
from w5_study_publication_readers import (
    PublishedCorpusState, _load_and_validate_retained_attempt,
    read_postgres_accepted_publication, read_sqlite_accepted_publication,
)


class PostgresEndpoint(Protocol):
    """The PostgreSQL route fields a body home names; the password is written to a private member."""

    @property
    def host(self) -> str: ...

    @property
    def port(self) -> int: ...

    @property
    def database(self) -> str: ...

    @property
    def user(self) -> str: ...

    @property
    def password(self) -> str | None: ...


def _quoted(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def write_body_home(
    home: Path, working_copy: Path, *, identity: BodyIdentity,
    bindings: dict[str, str], policy: BodyProjectionPolicy,
    postgres: PostgresEndpoint | None = None,
) -> Path:
    """Write an isolated config using the body identity without legacy casting."""
    require(type(identity) is BodyIdentity and not identity.reserved, "body.fixture:identity")
    policy.validate()
    require(policy.graph_id == identity.graph_id and set(bindings.values()) == set(policy.bindings),
            "body.fixture:policy_scope")
    require(not home.exists() and not home.is_symlink(), "body.fixture:home_exists")
    require(working_copy.is_dir() and not working_copy.is_symlink(), "body.fixture:source_root")
    for alias, binding_id in bindings.items():
        resolved = policy.bindings[binding_id]
        require(resolved.alias == alias and resolved.source_kind == "folder", "body.fixture:source_kind")
        require((working_copy / alias).is_dir(), "body.fixture:alias_root")
    home.mkdir(mode=0o700)
    (home / "state").mkdir(mode=0o700)
    (home / "memory").mkdir(mode=0o700)
    backend = "sqlite" if postgres is None else "postgresql"
    sections = [
        f'schema_version = 1\n[storage]\nbackend = "{backend}"\n',
        '[service]\nmode = "local"\nmcp_transport = "stdio"\nlog_level = "info"\n',
        f'[server_memory]\nenabled = false\npath = {_quoted(str((home / "memory").resolve()))}\nmode = "read_only"\n',
    ]
    if postgres is not None:
        password_line = ""
        if postgres.password is not None:
            publish_member(home, "pgpass.secret", postgres.password.encode("utf-8"))
            (home / "pgpass.secret").chmod(0o600)
            password_line = f'password_file = {_quoted(str((home / "pgpass.secret").resolve()))}\n'
        sections.extend([
            '[postgres]\n' + f'host = {_quoted(postgres.host)}\nport = {postgres.port}\n'
            + f'database = {_quoted(postgres.database)}\nuser = {_quoted(postgres.user)}\n'
            + password_line,
            '[runtime]\ncoordinator_mode = "native"\nbind_host = "127.0.0.1"\n'
            + f'[runtime.postgres]\ndirect_host_port_enabled = true\nhost_port = {postgres.port}\n'
            + f'bind_host = {_quoted(postgres.host)}\n',
        ])
    sections.append('[[graphs]]\n' + f'id = {_quoted(identity.graph_id)}\nname = "Body functional fixture"\n'
                    + (f'database = {_quoted(postgres.database)}\n' if postgres is not None else '')
                    + 'enabled = true\nmcp_visible = true\nrefresh_policy = "manual"\n')
    for alias, binding_id in sorted(bindings.items()):
        resolved = policy.bindings[binding_id]
        sections.append(
            '[[graphs.source_bindings]]\nschema_version = 1\n'
            + f'binding_id = {_quoted(binding_id)}\nsource_definition_id = {_quoted("src1:unit-body-" + alias)}\n'
            + f'alias = {_quoted(alias)}\nrevision = 1\nkind = "folder"\n'
            + f'root_path = {_quoted(str((working_copy / alias).resolve()))}\n'
            + f'repository_name = {_quoted("unit-body-" + alias)}\nlogical_root = {_quoted(alias)}\n'
            + f'privacy = {_quoted(resolved.resolved_binding_privacy)}\n'
            + f'evidence_retention = {_quoted(resolved.resolved_evidence_retention)}\n'
            + 'extractor_profile = "default"\nresolution_policy = "isolated"\n'
            + f'role = {_quoted(resolved.role)}\ninput_name = {_quoted(alias)}\nenabled = true\n'
        )
    publish_member(home, "body.cloe.toml", "\n".join(sections).encode("utf-8"))
    return home


def publish_body_fixture(
    home: Path, *, identity: BodyIdentity, policy: BodyProjectionPolicy,
    psql_command: str = "psql",
) -> PublishedCorpusState:
    """Refresh and load one accepted publication through maintained readbacks."""
    require(type(identity) is BodyIdentity and not identity.reserved, "body.fixture:identity")
    config = load_graph_registry_config_home(home)
    graph = next(graph for graph in config.graphs if graph.id == identity.graph_id)
    namespace: str | None
    if isinstance(config, LocalSqliteConfig):
        initialize_local_graph(config, identity.graph_id)
        refresh_local_graph(config, identity.graph_id)
        accepted, receipt = read_sqlite_accepted_publication(config, identity.graph_id)
        namespace = attempts_namespace(identity.graph_id)
        backend = "sqlite"
    elif isinstance(config, OpsConfig):
        database = graph.database or config.postgres.database
        apply_migrations(None, config.postgres.psql_args_for_database(database), psql_command=psql_command)
        execute_portable_refresh(config, graph, database, authority=None)
        accepted, receipt = read_postgres_accepted_publication(config, identity.graph_id, psql_command=psql_command)
        namespace = None
        backend = "postgresql"
    else:
        raise ValueError("body.fixture:backend")
    attempt = hashlib.sha256(f"{receipt.attempt.job_id}\0{receipt.attempt.attempt}".encode()).hexdigest()
    root = portable_attempts_parent(config, namespace) / attempt
    store, manifest, manifest_ref, extraction, receipt_ref, bundle, bundle_ref = (
        _load_and_validate_retained_attempt(root, receipt, identity.graph_id)
    )
    return PublishedCorpusState(
        backend=backend, graph_id=identity.graph_id, home_root=home, attempt_root=root,
        accepted_reference=accepted, receipt=receipt, extraction_receipt=extraction,
        manifest=manifest, manifest_reference=manifest_ref, bundle=bundle, bundle_reference=bundle_ref,
        receipt_reference=receipt_ref, store=store, policy=policy,
    )


__all__ = ["PostgresEndpoint", "publish_body_fixture", "write_body_home"]
