"""Mixed-v1 fixture root and SQLite/PostgreSQL home writers (CLOE-RC010-CI175-FIXES3).

Moved verbatim from test support so tools callers never import test support;
``retrieval_evaluation_fixture`` re-exports every public name.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from retrieval_evaluation_mixed_policy import MIXED_V1_BINDINGS, MIXED_V1_GRAPH_ID, binding_id_for_alias

MIXED_V1_FIXTURE_ROOT = (
    Path(__file__).resolve().parents[1] / "src" / "test" / "fixtures" / "retrieval_evaluation" / "mixed-v1"
)


def _render_source_bindings_toml(
    working_copy_root: Path,
    graph_id: str,
    *,
    declared_aliases: Sequence[str] = MIXED_V1_BINDINGS,
) -> str:
    specs = (
        ("core", "public-dev", "full-authorized", "allow-declared", "source", ""),
        ("companion", "public-dev", "full-authorized", "allow-declared", "companion", 'exclude_paths = ["excluded_cache"]\n'),
        ("feeds", "public-dev", "metadata-only", "isolated", "feeds", ""),
        ("mailbox", "private-memory", "metadata-only", "isolated", "mailbox", ""),
    )
    allowed = set(declared_aliases)
    chunks: list[str] = []
    for alias, priv, ret, res_pol, role, extra in specs:
        if alias not in allowed:
            continue
        r_path = (working_copy_root / alias).resolve().as_posix()
        b_id = binding_id_for_alias(alias, graph_id)
        chunks.append(
            f'[[graphs.source_bindings]]\nschema_version = 1\nbinding_id = "{b_id}"\n'
            f'source_definition_id = "src1:mixed-v1-{alias}"\nalias = "{alias}"\nrevision = 1\n'
            f'kind = "folder"\nroot_path = "{r_path}"\nrepository_name = "mixed-v1-{alias}"\n'
            f'logical_root = "{alias}"\nprivacy = "{priv}"\nevidence_retention = "{ret}"\n'
            f'extractor_profile = "default"\n{extra}resolution_policy = "{res_pol}"\n'
            f'role = "{role}"\ninput_name = "{alias}"\nenabled = true\n'
        )
    return "\n".join(chunks)


def _prepare_home_dirs(home_root: Path) -> Path:
    home_root.mkdir(parents=True, exist_ok=True)
    os.chmod(home_root, 0o700)
    state_dir = home_root / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(state_dir, 0o700)
    mem_dir = home_root / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    return mem_dir


def write_mixed_v1_sqlite_home(
    home_root: Path,
    working_copy_root: Path,
    *,
    graph_id: str = MIXED_V1_GRAPH_ID,
    declared_aliases: Sequence[str] = MIXED_V1_BINDINGS,
) -> Path:
    """Write a complete SQLite Local RepoMap home for mixed-v1."""
    mem_dir = _prepare_home_dirs(home_root)
    toml_text = (
        f'schema_version = 1\n\n[storage]\nbackend = "sqlite"\n\n'
        f'[service]\nmode = "local"\nmcp_transport = "stdio"\nlog_level = "info"\n\n'
        f'[server_memory]\nenabled = false\npath = "{mem_dir.resolve().as_posix()}"\nmode = "read_only"\n\n'
        f'[[graphs]]\nid = "{graph_id}"\nname = "Mixed-v1 Retrieval Evaluation Corpus"\n'
        f'enabled = true\nmcp_visible = true\nrefresh_policy = "manual"\n\n'
        f"{_render_source_bindings_toml(working_copy_root, graph_id, declared_aliases=declared_aliases)}"
    )
    (home_root / "repomap.local.cloe.toml").write_text(toml_text, encoding="utf-8")
    return home_root


def write_mixed_v1_postgres_home(
    home_root: Path,
    working_copy_root: Path,
    *,
    graph_id: str = MIXED_V1_GRAPH_ID,
    host: str = "127.0.0.1",
    port: int = 55433,
    database: str = "repomap_mixed_v1",
    user: str = "repomap",
    password: str | None = None,
    declared_aliases: Sequence[str] = MIXED_V1_BINDINGS,
) -> Path:
    """Write a complete PostgreSQL RepoMap home for mixed-v1."""
    mem_dir = _prepare_home_dirs(home_root)
    pw_line = ""
    if password is not None:
        pw_file = home_root / "pgpass.secret"
        pw_file.write_text(password, encoding="utf-8")
        os.chmod(pw_file, 0o600)
        pw_line = f'password_file = "{pw_file.resolve().as_posix()}"\n'

    toml_text = (
        f'schema_version = 1\n\n[storage]\nbackend = "postgresql"\n\n'
        f'[service]\nmode = "local"\nmcp_transport = "stdio"\nlog_level = "info"\n\n'
        f'[postgres]\nhost = "{host}"\nport = {port}\ndatabase = "{database}"\nuser = "{user}"\n{pw_line}\n'
        f'[runtime]\ncoordinator_mode = "native"\nbind_host = "127.0.0.1"\n\n'
        f'[runtime.postgres]\ndirect_host_port_enabled = true\nhost_port = {port}\nbind_host = "{host}"\n\n'
        f'[server_memory]\nenabled = false\npath = "{mem_dir.resolve().as_posix()}"\nmode = "read_only"\n\n'
        f'[[graphs]]\nid = "{graph_id}"\nname = "Mixed-v1 Retrieval Evaluation Corpus"\n'
        f'database = "{database}"\nenabled = true\nmcp_visible = true\nrefresh_policy = "manual"\n\n'
        f"{_render_source_bindings_toml(working_copy_root, graph_id, declared_aliases=declared_aliases)}"
    )
    (home_root / "repomap.local.cloe.toml").write_text(toml_text, encoding="utf-8")
    return home_root
