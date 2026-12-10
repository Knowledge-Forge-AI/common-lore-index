"""Offline W8 Local kit worker: install, first use, MCP, upgrade, recovery and rollback.

Invocation inside the owned container: ``python3 -I -B /proof/worker.py <root> <inputs> <machine>``.
It uses only the standard library and the hash-pinned wheels under ``<inputs>``.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import sys
from typing import Any
from urllib.parse import urlsplit

PYTHON = "3.12.16"
MACHINES = frozenset({"x86_64", "aarch64"})
CODE = "reconcile_ledger_totals"
CODE_FILE = "tinypkg/ledger.py"
ABSENT = ("repomap_kg", "psycopg", "onnxruntime", "tree_sitter")
Pins = dict[str, list[str]]


def run(*args: str, data: str | None = None, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(args, input=data, text=True, capture_output=True, timeout=180, env=env)
    if result.returncode:
        raise RuntimeError((Path(args[0]).name, args[1:4], result.returncode, result.stdout[-2000:],
                            result.stderr[-2000:]))
    return result.stdout


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install(inputs: Path, prefix: Path, pins: Pins, candidate_version: str) -> str:
    prefix.mkdir(mode=0o700)
    index = prefix / "simple"
    requirements = []
    for name, (version, filename, sha256) in pins.items():
        assert digest(inputs / filename) == sha256
        directory = index / name
        directory.mkdir(parents=True)
        shutil.copyfile(inputs / filename, directory / filename)
        (directory / "index.html").write_text(f'<a href="{filename}#sha256={sha256}">{filename}</a>\n')
        requirements.append(f"{name}=={version} --hash=sha256:{sha256}")
    required = prefix / "requirements.txt"
    required.write_text("\n".join(requirements) + "\n")
    venv = prefix / "venv"
    run(sys.executable, "-I", "-m", "venv", str(venv))
    python = str(venv / "bin/python")
    report = prefix / "report.json"
    run(python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check", "install", "--no-cache-dir",
        "--index-url", index.as_uri(), "--require-hashes", "-r", str(required), "--report", str(report))
    entries = json.loads(report.read_text())["install"]
    assert len(entries) == len(pins)
    assert {row["metadata"]["name"].replace("_", "-").lower() for row in entries} == set(pins)
    for row in entries:
        name = row["metadata"]["name"].replace("_", "-").lower()
        version, filename, sha256 = pins[name]
        info = row["download_info"]
        assert row["metadata"]["version"] == version
        assert urlsplit(info["url"]).scheme == "file"
        assert info["url"] == (index / name / filename).as_uri()
        assert info["archive_info"]["hashes"]["sha256"] == sha256
    run(python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check", "check")
    if pins["common-lore-index"][0] == candidate_version:
        run(python, "-I", "-c", "import importlib.util, pathlib, sys; import common_lore_index; "
            "assert pathlib.Path(common_lore_index.__file__).is_relative_to(sys.prefix); "
            f"assert all(importlib.util.find_spec(name) is None for name in {ABSENT!r}); "
            "assert not pathlib.Path(sys.prefix, 'bin/repomap-kg').exists()")
    return str(venv / "bin/cloe")


def mcp(cloe: str, option: str, home: Path, *calls: tuple[str, dict[str, Any]],
        env: dict[str, str] | None = None) -> list[dict[str, Any]]:
    protocol = "2024-11-05"
    request: list[dict[str, Any]] = [
        dict(id=1, method="initialize", params=dict(protocolVersion=protocol, capabilities={},
                                                  clientInfo=dict(name="minimum-python", version="1"))),
        dict(method="notifications/initialized"),
        *[dict(id=i, method=method, params=params) for i, (method, params) in enumerate(calls, 2)],
    ]
    encoded = "".join(json.dumps(dict(jsonrpc="2.0", **row)) + "\n" for row in request)
    output = run(cloe, "mcp", "serve", option, str(home), data=encoded, env=env)
    replies = {row["id"]: row for line in output.splitlines() if "id" in (row := json.loads(line))}
    assert set(replies) == set(range(1, len(calls) + 2)), replies
    assert replies[1]["result"]["protocolVersion"] == protocol
    return [replies[i]["result"] for i in range(2, len(calls) + 2)]


def tool(prefix: str, name: str, **arguments: str) -> tuple[str, dict[str, Any]]:
    return "tools/call", dict(name=f"{prefix}_{name}", arguments=dict(graph_id="tiny", **arguments))


def members(response: dict[str, Any]) -> list[dict[str, Any]]:
    assert not response.get("isError"), response
    return [member for group in response["structuredContent"]["results"] for member in group["members"]]


def answer(cloe: str, home: Path, expected_line: int, *, old: bool = False,
           env: dict[str, str] | None = None) -> None:
    prefix, option = ("repomap", "--repo-map-home") if old else ("cloe", "--cloe-home")
    tools, found, docs = mcp(cloe, option, home, ("tools/list", {}),
                             tool(prefix, "navigation_search", query=CODE, scope="code"),
                             tool(prefix, "navigation_search", query="Ledger reconciliation", scope="docs"), env=env)
    assert {f"{prefix}_navigation_search", f"{prefix}_node_locations"} <= {row["name"] for row in tools["tools"]}
    member = next(row for row in members(found)
                  if row["kind"] == "python.function" and row["canonical_key"].endswith(CODE))
    assert any(hint.get("source", {}).get("source_relative_path") == "guide.md"
               for row in members(docs) for hint in row.get("source_hints", []))
    located, = mcp(cloe, option, home, tool(prefix, "node_locations", canonical_key=member["canonical_key"],
                                            evidence_role="direct", detail="compact"), env=env)
    assert not located.get("isError"), located
    assert any(row.get("source_relative_path") == CODE_FILE and row.get("start_line") == expected_line
               for row in located["structuredContent"]["locations"])


def snapshot(path: Path) -> dict[str, tuple[int, str | None]]:
    result: dict[str, tuple[int, str | None]] = {}
    for item in (path, *sorted(path.rglob("*"))):
        st = item.lstat()
        assert st.st_uid == os.getuid() and (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode))
        result[item.relative_to(path).as_posix()] = (stat.S_IMODE(st.st_mode), digest(item) if item.is_file() else None)
    return result


def cli(cloe: str, home: Path, command: str, *args: str, old: bool = False) -> dict[str, Any]:
    option = "--repo-map-home" if old else "--cloe-home"
    result: dict[str, Any] = json.loads(run(cloe, "ops", command, option, str(home), "--graph", "tiny", *args,
                                            "--json"))
    return result


def make_home(inputs: Path, path: Path, legacy: bool = False) -> Path:
    path.mkdir(mode=0o700)
    config = path / ("repomap.rp.toml" if legacy else "repomap.cloe.toml")
    shutil.copyfile(inputs / "repomap.cloe.toml", config)
    config.chmod(0o600)
    if legacy:
        overlay = path / "zz-local.rpl.toml"
        overlay.write_text('schema_version = 1\n\n[storage]\nbackend = "sqlite"\n')
        overlay.chmod(0o600)
    return config


def main(root: Path, inputs: Path, machine: str) -> dict[str, Any]:
    assert platform.system() == "Linux"
    assert platform.machine() == machine and machine in MACHINES
    assert platform.python_version() == PYTHON
    root.mkdir(mode=0o700)
    pins: Pins = json.loads((inputs / "pins.json").read_text())
    prior_pin: list[str] = json.loads((inputs / "predecessor.json").read_text())
    version, prior_version = pins["common-lore-index"][0], prior_pin[0]
    previous = install(inputs, root / "preview", pins | {"common-lore-index": prior_pin}, version)
    current = install(inputs, root / "candidate", pins, version)
    assert run(previous, "--version").strip() == f"cloe {prior_version}"
    assert run(current, "--version").strip() == f"cloe {version}"
    material, hidden = root / "material", root / "hidden"
    shutil.copytree(inputs / "fixture", material)
    line = next(i for i, text in enumerate((material / "code" / CODE_FILE).read_text().splitlines(), 1)
                if text.startswith(f"def {CODE}("))
    fresh = root / "fresh"
    make_home(inputs, fresh)
    cli(current, fresh, "sqlite-init")
    assert cli(current, fresh, "refresh-graph")["accepted_generation"] == 1
    material.rename(hidden)
    fresh_snapshot = snapshot(fresh)
    answer(current, fresh, line)
    fresh_after = snapshot(fresh)
    assert {key: fresh_after[key] for key in fresh_snapshot} == fresh_snapshot
    new_entries = set(fresh_after) - set(fresh_snapshot)
    graph = "state/sqlite-local/graphs/tiny.sqlite3"
    wal, shm = graph + "-wal", graph + "-shm"
    assert graph in fresh_snapshot and new_entries <= {shm, wal}
    assert wal not in new_entries or (fresh / wal).stat().st_size == 0
    assert shm not in new_entries or (fresh / shm).stat().st_size == 32768
    hidden.rename(material)
    home, old_recovery, decoy = root / "home", root / "old-recovery", root / "decoy"
    make_home(inputs, home, legacy=True)
    make_home(inputs, old_recovery, legacy=True)
    decoy_config = make_home(inputs, decoy)
    decoy_config.write_text(decoy_config.read_text().replace('id = "tiny"', 'id = "decoy"'))
    decoy_snapshot = snapshot(decoy)
    env = os.environ.copy() | {"CLOE_HOME": str(decoy)}

    def convert(action: str) -> dict[str, Any]:
        result: dict[str, Any] = json.loads(run(current, "ops", "config-migration-" + action, "--cloe-home",
                                                str(home), "--yes", "--json"))
        return result

    cli(previous, home, "sqlite-init", old=True)
    assert cli(previous, home, "refresh-graph", old=True)["accepted_generation"] == 1
    answer(previous, home, line, old=True)
    backup = root / "backup"
    assert cli(previous, home, "sqlite-backup", "--output", str(backup), old=True)["result"] == "created"
    retained = snapshot(backup)
    assert set(retained) == {".", "graph.sqlite3", "manifest.json"}
    before = snapshot(home)
    material.rename(hidden)
    converted = convert("apply")
    assert converted["result"] == "applied" and converted["rollback_available"] is True
    after = snapshot(home)
    old_config = {name: value for name, value in before.items() if "/" not in name and name.endswith(".toml")}
    new_config = {name: value for name, value in after.items() if "/" not in name and name.endswith(".toml")}
    assert set(new_config) == {"repomap.cloe.toml", "zz-local.local.cloe.toml"}
    assert sorted(old_config.values()) == sorted(new_config.values())
    assert after[".cloe-config-migration"][0] == 0o700
    assert {name: before[name] for name in before if name not in old_config} == {
        name: after[name] for name in after
        if name not in new_config and not name.startswith(".cloe-config-migration")
    }
    answer(current, home, line, env=env)
    assert snapshot(home) == after
    recovery = root / "recovery"
    recovery.mkdir(mode=0o700)
    for name in new_config:
        shutil.copy2(home / name, recovery / name)
    assert cli(current, recovery, "sqlite-restore", "--backup", str(backup))["result"] == "restored"
    answer(current, recovery, line, env=env)
    hidden.rename(material)
    assert cli(current, recovery, "refresh-graph")["accepted_generation"] == 2
    material.rename(hidden)
    answer(current, recovery, line, env=env)
    assert convert("rollback")["result"] == "rolled-back"
    assert convert("rollback")["result"] == "nothing-to-recover"
    assert snapshot(home) == before
    answer(previous, home, line, old=True)
    assert snapshot(home) == before
    assert cli(previous, old_recovery, "sqlite-restore", "--backup", str(backup), old=True)["result"] == "restored"
    answer(previous, old_recovery, line, old=True)
    assert snapshot(backup) == retained
    assert snapshot(decoy) == decoy_snapshot
    interpreter = Path(os.path.realpath(sys.executable))
    return dict(python=platform.python_version(), os_release=platform.release(), architecture=platform.machine(),
                interpreter_sha256=digest(interpreter), interpreter_path=str(interpreter), version=version,
                fresh_generation=1, candidate_origin_verified=True, fresh_mcp_main_bytes_unchanged=True,
                fresh_mcp_empty_wal=True, fresh_mcp_created_sidecars=sorted(Path(name).suffix for name in new_entries),
                predecessor_metadata_version=prior_version, local_only=True, candidate_refresh_generation=2,
                source_blind=True, decoy_unchanged=True, original_bytes_restored=True, backup_replayed_by_both=True,
                hash_locked_name_resolution=True)


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]), sort_keys=True))
