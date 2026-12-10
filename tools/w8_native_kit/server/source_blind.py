"""Verify source-blind read-only MCP locators after the disposable installed Server workload."""

from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import sysconfig
from typing import Any

import psycopg

from common_lore_index.runtime.database_roles import READ_STATUS_ROLE, RoleSecrets, render_database_role_sql
from common_lore_index.server._mcp_dispatch import MCP_PROTOCOL_VERSION
from common_lore_index_test_support.installed_environment import InstalledEnvironment
from common_lore_index_test_support.installed_mcp_session import useful_question

TABLES = ("repositories", "runs", "graph_publication_authority", "canonical_nodes", "canonical_edges")
CODE_PATH = "src/main/python/common_lore_index/retrieval/context_work.py"
DOCS_PATH = "docs/ops/compact-context.md"


def _fingerprint(connection: psycopg.Connection[Any]) -> dict[str, str]:
    rows = {}
    for table in TABLES:
        row = connection.execute(
            "SELECT encode(sha256(convert_to(coalesce(jsonb_agg(t.entry ORDER BY t.entry)::text, '[]'), 'UTF8')),"
            f" 'hex') FROM (SELECT to_jsonb(item) AS entry FROM public.{table} AS item) t",
        ).fetchone()
        assert row is not None
        rows[table] = row[0]
    return rows


def verify_mcp(venv: Path, root: Path, material: Path, config: Path, graph: str, admin_password: str) -> None:
    roles = RoleSecrets(*(secrets.token_hex(24) for _ in range(3)))
    params: dict[str, Any] = {"host": "127.0.0.1", "port": 5439, "dbname": "cloe_fixture", "connect_timeout": 3}
    with psycopg.connect(**params, user="postgres", password=admin_password) as admin:
        admin.execute(render_database_role_sql(database="cloe_fixture", owner_role="postgres",
                                               database_kind="graph", secrets=roles))
        admin.commit()
        before = _fingerprint(admin)
        admin.rollback()
    with psycopg.connect(**params, user=READ_STATUS_ROLE, password=roles.read_status) as reader:
        assert reader.execute("SELECT current_user").fetchone() == (READ_STATUS_ROLE,)
        assert reader.execute(
            "SELECT has_table_privilege(current_user, 'public.canonical_nodes', 'INSERT, UPDATE, DELETE, TRUNCATE')",
        ).fetchone() == (False,)

    mcp_home = root / "mcp-read-only"
    mcp_home.mkdir(mode=0o700)
    credential = mcp_home / "read-status.secret"
    with os.fdopen(os.open(credential, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as stream:
        stream.write(roles.read_status)
    registry = mcp_home / "registry.json"
    registry.write_text('{"projects":{}}')
    original = config.read_text()
    assert original.count('user = "postgres"') == original.count("password_file = ") == 1
    projected = "".join(f"password_file = {json.dumps(str(credential))}\n"
                        if line.startswith("password_file = ") else line
                        for line in original.splitlines(keepends=True))
    projected = projected.replace('user = "postgres"', f'user = "{READ_STATUS_ROLE}"')
    (mcp_home / config.name).write_text(projected)
    material.rename(root / "hidden-public-material")
    assert not material.exists()
    bridge = InstalledEnvironment(
        root=root, env_class="provisioned-server", prefix=venv, python=venv / "bin/python", bin=venv / "bin",
        purelib=Path(sysconfig.get_path("purelib")), data=venv, user_home=mcp_home, cwd=mcp_home,
    )
    answer = useful_question(
        bridge, (str(bridge.wrapper("cloe")), "mcp", "serve", "--cloe-home", str(mcp_home)),
        graph_id=graph, code_query="WorkLedger", code_kind="python.class", docs_query="compact context",
        protocol=MCP_PROTOCOL_VERSION, extra={"CLOE_MCP_CONFIG": str(registry)},
    )
    assert answer.complete and answer.protocol_version == MCP_PROTOCOL_VERSION, "Server MCP did not complete"
    assert answer.facts["code_path"][0] == CODE_PATH, answer.facts
    assert type(answer.facts["code_line"][0]) is int and answer.facts["code_line"][0] > 0
    assert answer.facts["docs_path"][0] == DOCS_PATH, answer.facts
    with psycopg.connect(**params, user="postgres", password=admin_password) as admin:
        assert _fingerprint(admin) == before
        assert admin.execute("SELECT count(*) FROM pg_stat_activity WHERE usename = %s",
                             (READ_STATUS_ROLE,)).fetchone() == (0,)
    print(json.dumps({
        "event": "cloe-w8-installed-server-source-blind-mcp",
        "hidden_material": True, "read_status_role": True,
        "code_path": answer.facts["code_path"][0], "code_line": answer.facts["code_line"][0],
        "document_path": answer.facts["docs_path"][0], "canonical_digest_unchanged": True,
        "reader_sessions_closed": True,
    }, sort_keys=True), flush=True)
