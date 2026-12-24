"""Run the W8 Server kit: owned PostgreSQL 16.15 plus the canonical SDK app in its network namespace.

The database container has no network, no published port, tmpfs data and SCRAM
authentication with a run-generated password passed only through the process
environment and redacted from every retained log. The app runs as the SDK's
unprivileged ``postgres`` user with a read-only root, read-only mounts of the
exact candidate workspace, kit directories and verified donor payloads, with
every capability dropped and no privilege escalation. The database keeps the
image's default capabilities because its entrypoint initialises and drops to
``postgres`` itself; it has no network, port or persistent mount.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
import secrets
import tarfile
import time
from typing import Any, Mapping

from ci import w8_native_amd64_containers as docker
from ci.w8_native_amd64 import identity, load_prepared, reason_of, require, verified_kit, write_json, _engine
from ci.w8_native_kit_inputs import git, sha256
from ci.w8_native_kits import SERVER_KIT

SCHEMA = "cloe-w8-native-amd64-server-receipt-v1"
PORT = "5439"
WRAPPER = (b'#!/bin/sh\ncase "${0##*/}" in\n  pg_dump|pg_restore) exec "/usr/lib/postgresql/16/bin/${0##*/}" "$@" ;;\n'
           b"  *) exit 64 ;;\nesac\n")
MARKER = b"disposable managed recovery qualification\n"
KIT_MOUNTS = ("harness", "version", "artifacts", "fixture", "helpers")
REQUIRED_EVENTS = ("cloe-w8-python-floor", "cloe-w8-installed-server-file-index", "cloe-w8-installed-server-readback",
                   "cloe-pg16-managed-backup", "cloe-w7-v010-server-shared-counters",
                   "cloe-w7-installed-server-resources", "cloe-pg16-managed-restore",
                   "cloe-w7-installed-server-command-accounting", "cloe-w8-installed-server-source-blind-mcp")


def workspace(repo: Path, commit: str, target: Path) -> str:
    """The exact candidate ``tools`` and test-support trees, without fixtures, readable by any UID."""
    raw = git(repo, "archive", "--format=tar", commit, "--", "tools", "src/test/support/python", timeout=300)
    target.mkdir(mode=0o755)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as stream:
        require(all(member.isfile() or member.isdir() for member in stream.getmembers()), "workspace_member_type")
        stream.extractall(target, filter="data")
    require(not (target / "src/test/fixtures").exists(), "workspace_fixtures")
    for path in (target, *target.rglob("*")):
        path.chmod(0o755 if path.is_dir() else (0o755 if path.stat().st_mode & 0o100 else 0o644))
    return sha256(raw)


def events(stdout: bytes) -> list[dict[str, Any]]:
    found = []
    for line in stdout.splitlines():
        if line.startswith(b"{"):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and ("event" in row or "attestation" in row):
                found.append(row)
    return found


def owned_inputs(state: Path) -> dict[str, Path]:
    owned = state / "server-owned"
    owned.mkdir(mode=0o755)
    wrapper, marker = owned / "pg_wrapper", owned / "marker"
    wrapper.write_bytes(WRAPPER)
    wrapper.chmod(0o555)
    marker.write_bytes(MARKER)
    marker.chmod(0o444)
    return {"wrapper": wrapper, "marker": marker, "python312": state / "donors/python312",
            "postgres16": state / "donors/postgres16"}


def _wait_ready(engine: docker.Engine, db: str, deadline_seconds: float = 60) -> None:
    deadline = time.monotonic() + deadline_seconds
    while engine.call("exec", db, "pg_isready", "-q", "-h", "127.0.0.1", "-p", PORT, "-U", "postgres", "-d",
                      "cloe_fixture", timeout=10, check=False).returncode:
        require(time.monotonic() < deadline, "database_not_ready")
        time.sleep(0.5)


def server(repo: Path, state: Path, evidence: Path, env: Mapping[str, str]) -> dict[str, Any]:
    prepared = load_prepared(state)
    engine = _engine(state)
    secret = secrets.token_hex(32)
    receipt: dict[str, Any] = {"schema": SCHEMA, "identity": identity(env), "status": "refused", "exit_status": None,
                               "engine": docker.engine_platform(engine), "sdk": prepared["sdk"],
                               "images": prepared["images"], "phase": "kit"}
    owner = docker.OwnedContainers(engine, "server")
    secret_env = {"POSTGRES_PASSWORD": secret, "CLOE_PROBE_PASSWORD": secret}
    try:
        kit, manifest, receipt["kit_sha256"] = verified_kit(evidence, state, SERVER_KIT, "server-kit")
        receipt["input_digests"] = {name: row["sha256"] for name, row in manifest["members"].items()}
        receipt["kit_manifest_sha256"] = sha256((kit / "manifest.json").read_bytes())
        receipt["workspace_archive_sha256"] = workspace(repo, manifest["candidate"], state / "server-workspace")
        native = owned_inputs(state)
        receipt["donor_payloads"] = {role: row["members_sha256"] for role, row in prepared["donors"]["toolchain"].items()}
        receipt["wrapper_sha256"], receipt["marker_sha256"] = sha256(WRAPPER), sha256(MARKER)
        postgres, sdk = prepared["images"]["postgres"]["config"], prepared["sdk"]["image_id"]
        try:
            receipt["phase"] = "database"
            db = owner.create(
                "--network", "none", "--tmpfs", "/var/lib/postgresql/data:rw,nosuid,nodev,size=1g",
                "--env", "POSTGRES_HOST_AUTH_METHOD=scram-sha-256", "--env", "POSTGRES_PASSWORD",
                "--env", "POSTGRES_INITDB_ARGS=--encoding=UTF8 --auth-host=scram-sha-256",
                "--env", "POSTGRES_DB=cloe_fixture", postgres, "-c", "listen_addresses=127.0.0.1", "-p", PORT,
                env=secret_env)
            row = owner.inspect(db)
            require(row["Image"] == postgres and row["HostConfig"]["NetworkMode"] == "none"
                    and not row["HostConfig"]["PortBindings"]
                    and all(mount["Type"] == "tmpfs" for mount in row["Mounts"]), "database_hardening")
            engine.call("start", db)
            _wait_ready(engine, db)
            receipt["phase"] = "application"
            bindings = [(state / "server-workspace", "/workspace"),
                        *((kit / name, "/" + name) for name in KIT_MOUNTS),
                        (native["postgres16"], "/usr/lib/postgresql/16/bin"),
                        (native["wrapper"], "/usr/share/postgresql-common/pg_wrapper"),
                        (native["marker"], "/etc/repomap-release-container"), (native["python312"], "/usr/local")]
            mounts = [item for path, target in bindings
                      for item in ("--mount", f"type=bind,src={path},dst={target},readonly")]
            app = owner.create(
                "--network", f"container:{db}", "--user", "postgres", "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--tmpfs",
                "/tmp:rw,exec,nosuid,nodev,mode=1777,size=2g", "--env", "PYTHONDONTWRITEBYTECODE=1",
                "--env", "CLOE_PROBE_PASSWORD", "--entrypoint", "/usr/local/bin/python3.12", *mounts, sdk,
                "/harness/w8_native_kit/server/run.py", "x86_64", env=secret_env)
            row = owner.inspect(app)
            host = row["HostConfig"]
            require(row["Image"] == sdk and host["NetworkMode"] == f"container:{db}" and host["ReadonlyRootfs"]
                    and host["CapDrop"] == ["ALL"] and "no-new-privileges" in host["SecurityOpt"]
                    and row["Config"]["User"] == "postgres"
                    and {m["Destination"] for m in row["Mounts"] if m["Type"] == "bind"} == {t for _, t in bindings}
                    and not any(m["RW"] for m in row["Mounts"] if m["Type"] == "bind"), "application_hardening")
            receipt["container_ids"] = {"database": db, "application": app}
            engine.call("start", app)
            receipt["exit_status"] = int(engine.text("wait", app, timeout=1800))
        finally:
            logs = owner.remove_all()
            receipt["containers_removed"] = True
            receipt["inventory_matches_baseline"] = docker.inventory(engine) == prepared["inventory_baseline"]
            receipt["logs"] = {role: {"stdout": docker.bounded(logs.get(cid, (b"", b""))[0], (secret,)),
                                      "stderr": docker.bounded(logs.get(cid, (b"", b""))[1], (secret,))}
                               for role, cid in receipt.get("container_ids", {}).items()}
            app_stdout = logs.get(receipt.get("container_ids", {}).get("application", ""), (b"", b""))[0]
            receipt["events"] = events(app_stdout.replace(secret.encode(), b"[redacted]"))
        require(receipt["inventory_matches_baseline"], "server_inventory_drift")
        require(receipt["exit_status"] == 0, "server_application_exit")
        names = [row.get("event") for row in receipt["events"]]
        require(all(name in names for name in REQUIRED_EVENTS), "server_events_incomplete")
        floor = next(row for row in receipt["events"] if row.get("event") == "cloe-w8-python-floor")
        mcp = next(row for row in receipt["events"] if row.get("event") == "cloe-w8-installed-server-source-blind-mcp")
        require(floor["version"] == "3.12.16" and floor.get("machine") == "x86_64" and all(mcp[key] for key in (
            "hidden_material", "read_status_role", "canonical_digest_unchanged", "reader_sessions_closed")),
            "server_assertions")
        receipt["native_architecture"] = floor["machine"]
        receipt["status"] = "passed"
    except Exception as error:  # every failure, including a wait timeout, is recorded before it propagates
        receipt["reason"] = reason_of(error)
        raise
    finally:
        write_json(evidence, "server-receipt.json", receipt)
    return receipt
