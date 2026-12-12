"""Rehearse the installed managed archive functions inside the owned W8 Server stack."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import psycopg

from common_lore_index.runtime._lexical_restore import RESTORED_INVALIDATION_REASON
from common_lore_index.runtime.backup import dump_database, init_database_from_dump, inspect_backup
from common_lore_index.runtime.backup_records import LocalDbBackupError
from common_lore_index.runtime.database_role_contract import ensure_role_secrets
from common_lore_index.runtime.local import build_local_runtime_plan

DATABASE = "cloe_fixture"
PORT = 5439
Retained = tuple[Path, str, dict[str, tuple[int, str]]]


def connect(database: str, password: str) -> psycopg.Connection[Any]:
    return psycopg.connect(host="127.0.0.1", port=PORT, user="postgres",
                           dbname=database, password=password, autocommit=True)


def _one(connection: psycopg.Connection[Any], query: str, params: tuple[Any, ...] = ()) -> Any:
    row = connection.execute(query, params).fetchone()
    assert row is not None
    return row[0]


def census(connection: psycopg.Connection[Any]) -> dict[str, tuple[int, str]]:
    digests = {}
    for table in ("canonical_nodes", "canonical_edges", "runs"):
        rows = connection.execute(
            f"SELECT to_jsonb(row)::text FROM public.{table} AS row ORDER BY 1"
        ).fetchall()
        assert rows
        digests[table] = (len(rows), hashlib.sha256(json.dumps(rows).encode()).hexdigest())
    return digests


def lexical_counts(connection: psycopg.Connection[Any]) -> tuple[int, ...]:
    return tuple(_one(connection, f"SELECT count(*) FROM cloe_lexical.{table}")
                 for table in ("authority", "documents", "chunks", "omissions"))


def backup(home: Path, root: Path, password: str) -> Retained:
    del root
    plan = build_local_runtime_plan(home)
    assert plan.graph_databases == (DATABASE,)
    assert plan.config is not None
    assert plan.config.postgres.host == "127.0.0.1" and plan.config.postgres.port == PORT
    plan.env_file.parent.mkdir(parents=True, exist_ok=True)
    with open(plan.env_file, "x", opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
        stream.write(f"POSTGRES_PASSWORD={password}\n")
        stream.write(f"REPOMAP_RUNTIME_HOME_HASH={plan.identity.home_hash}\n")
    ensure_role_secrets(plan.env_file)
    os.environ["REPOMAP_RUNTIME_HOME_HASH"] = plan.identity.home_hash
    os.environ["REPOMAP_CONTAINER_INTERNAL"] = "1"
    with connect(DATABASE, password) as database:
        canonical = census(database)
        active = lexical_counts(database)
        assert all(active[:3])
    result = dump_database(home, database=DATABASE, reason="isolated installed recovery rehearsal")
    assert result.dump_executed and result.restore_supported
    archive = result.plan.backup_path
    original = archive / "dump.pgcustom"
    manifest_bytes = (archive / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    digest = hashlib.sha256(original.read_bytes()).hexdigest()
    assert original.read_bytes().startswith(b"PGDMP")
    assert digest == manifest["dump_files"][0]["sha256"]
    assert original.stat().st_mode & 0o777 == 0o600
    assert manifest["backup_format_version"] == 2
    verified = inspect_backup(home, archive)
    assert verified.checksum_verified and verified.dump_summaries[0].dump_contents_read
    try:
        init_database_from_dump(home, database=DATABASE, backup=archive, dry_run=True)
    except LocalDbBackupError as error:
        assert any(d.code == "database-already-exists" for d in error.diagnostics)
    else:
        raise AssertionError("existing graph database was not refused")
    print(json.dumps({"event": "cloe-pg16-managed-backup", "format": manifest["backup_format_version"],
                      "archive_sha256": digest, "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                      "bytes": original.stat().st_size, "overwrite_refused": True,
                      "core_counts": {table: row[0] for table, row in canonical.items()},
                      "lexical_counts": active}, sort_keys=True), flush=True)
    return (archive, digest, canonical)


def restore(home: Path, password: str, retained: Retained) -> None:
    archive, digest, canonical = retained
    with connect(DATABASE, password) as database:
        assert census(database) == canonical
    with connect("postgres", password) as admin:
        assert admin.execute("SHOW server_version_num").fetchone() == ("160015",)
        assert admin.execute("SELECT current_database(), inet_server_port()").fetchone() == ("postgres", PORT)
        admin.execute("DROP DATABASE cloe_fixture")
    preflight = init_database_from_dump(home, database=DATABASE, backup=archive, dry_run=True)
    assert preflight.checksum_verified and not preflight.target_existed
    restored = init_database_from_dump(home, database=DATABASE, backup=archive)
    assert restored.dump_restored and restored.schema_ready and restored.checksum_verified
    with connect(DATABASE, password) as database:
        assert census(database) == canonical and lexical_counts(database) == (0, 0, 0, 0)
        invalidated = _one(
            database,
            "SELECT count(*) FROM cloe_lexical.generations WHERE state='revoked' AND revocation_reason=%s",
            (RESTORED_INVALIDATION_REASON,),
        )
        assert invalidated > 0
        public_acl = _one(
            database,
            "SELECT count(*) FROM pg_namespace, LATERAL aclexplode(nspacl) "
            "WHERE nspname = 'cloe_lexical' AND grantee=0",
        )
        assert public_acl == 0
    assert hashlib.sha256((archive / "dump.pgcustom").read_bytes()).hexdigest() == digest
    print(json.dumps({"event": "cloe-pg16-managed-restore", "canonical_content_equal": True,
                      "archive_unchanged": True, "derived_rows_removed": True,
                      "restored_revocations": invalidated, "public_acl_removed": True},
                     sort_keys=True), flush=True)
