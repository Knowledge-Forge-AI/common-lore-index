"""Run the public 39-file workload through an installed Server wheel."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
from time import monotonic, sleep
from typing import Any

from common_lore_index_test_support.resource_report_cli_files import metric
from common_lore_index_test_support.retrieval_evaluation_fixture import (
    binding_id_for_alias, write_mixed_v1_postgres_home,
)
from common_lore_index_test_support.sqlite_local_fixtures import multi_graph_toml
from w8_native_kit.server.measurements import CommandMeasurements
from w8_native_kit.server.recovery import backup, restore
from w8_native_kit.server.source_blind import verify_mcp

HARNESS = Path("/harness")
FIXTURE = Path("/fixture")
ALIASES = ("python", "go", "docs")
GRAPH = "cloe-w7-public"
SOURCE_RELATIVE = "src/main/python/common_lore_index/retrieval/context_work.py"
QUERY = "WorkLedger"
INVENTORY = ((39, 409505), (39, 409520))
GUARD = """
import os, sys, time
from pathlib import Path
from common_lore_index.storage import staged_ingestion
from common_lore_index.cli.main import main
root = Path(sys.argv[1])
def wait_while_staged(_handoff):
    (root/'writer-ready').write_text(str(os.getpid()))
    clock = time.monotonic()
    while not (root/'writer-release').is_file():
        if time.monotonic()-clock > 20:
            raise RuntimeError('staged readback did not return')
        time.sleep(.025)
staged_ingestion._run_system_test_publication_pause = wait_while_staged
raise SystemExit(main(sys.argv[2:]))
"""
GO_EVIDENCE = """
import os, psycopg
with psycopg.connect(host='localhost',port=5439,user='postgres',dbname='cloe_fixture',
                     password=open(os.environ['PASSWORD_FILE']).read().strip()) as conn:
    row = conn.execute('SELECT kind, display_name FROM canonical_nodes WHERE kind=%s AND display_name=%s',
                       ('go.source_function','ParseSource')).fetchone()
    assert row == ('go.source_function','ParseSource')
"""


def _materialize(census: dict[str, Any], material: Path, generation: int) -> None:
    row = census[f"generation-{generation}"]
    assert (row["files"], row["bytes"]) == INVENTORY[generation - 1]
    for entry in row["members"]:
        path = Path(entry["path"])
        raw = (FIXTURE / path).read_bytes()
        assert sha256(raw).hexdigest() == entry["sha256"]
        target = material / Path(*path.parts[1:])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    assert sum(p.stat().st_size for p in material.rglob("*") if p.is_file()) == row["bytes"]


def _server_config(home: Path, material: Path, password: str) -> Path:
    write_mixed_v1_postgres_home(home, material, host="127.0.0.1", port=5439, database="cloe_fixture",
                                 user="postgres", password=password, declared_aliases=("core",))
    config = home / "repomap.local.cloe.toml"
    runtime = config.read_text().split("[[graphs]]", 1)[0]
    spec = multi_graph_toml(GRAPH, [(a, material / a) for a in ALIASES])
    label = f'name = "{GRAPH}"\n'
    spec = spec.replace(label, label + 'database = "cloe_fixture"\n')
    assert spec.count('evidence_retention = "inherit"') == len(ALIASES)
    config.write_text(runtime + spec.replace('evidence_retention = "inherit"',
                                             'evidence_retention = "full-authorized"', 1))
    return config


def run_workflow(venv: Path, root: Path, env: dict[str, str], password: str) -> None:
    declaration = json.loads((HARNESS / "input_receipt.json").read_text())
    plan = (HARNESS / "public-fixture.json").read_bytes()
    assert sha256(plan).hexdigest() == declaration["public_fixture_sha256"]
    helper = Path(env["CLOE_GO_HELPER"])
    assert sha256(helper.read_bytes()).hexdigest() == declaration["helper_sha256_by_machine"][platform.machine()]
    census = json.loads(plan)["generation_receipts"]
    material = root / "material"
    home = root / "server-home"
    cli = venv / "bin/cloe"
    python = venv / "bin/python"
    criteria = json.loads((HARNESS / "measurement-criteria.json").read_bytes())
    measurements = CommandMeasurements(root, criteria)
    env = env | {"CLOE_GO_HELPER": str(helper)}
    _materialize(census, material, 1)
    config = _server_config(home, material, password)
    args = ["--config", str(config), "--graph", GRAPH]
    bindings = [binding_id_for_alias(a, GRAPH) for a in ALIASES]
    scope = [arg for binding in bindings for arg in ("--binding", binding)]

    def invoke(label: str, command: str, *options: str, allowed: tuple[int, ...] = (0,),
               deadline: float = 3) -> tuple[dict[str, Any], int | None]:
        child = measurements.start(label, [cli, "ops", command, *args, *options], env)
        stdout, _ = child.collect(deadline)
        if child.exit not in allowed:
            body = json.loads(stdout) if stdout.startswith(b"{") else {}
            raise AssertionError((label, child.exit, body.get("result"), body.get("reason"),
                                  [(row.get("error_category"), row.get("publication_state"))
                                   for row in body.get("graphs", [])]))
        return json.loads(stdout), child.exit

    def select(label: str, generation: int) -> tuple[Path, Any]:
        path = root / f"{label}.json"
        payload, _ = invoke(label, "context-select", *scope, "--pin-publication", "--output", str(path))
        assert payload["expected_publication"]["generation"] == generation
        return path, payload["expected_publication"]

    def pack(label: str, path: Path, *, stale: bool = False) -> dict[str, Any]:
        payload, _ = invoke(label, "context-pack", "--selection", str(path), "--mode", "ranked_discovery",
                            "--query", QUERY, "--intent", "definition", "--budget-bytes", "16384",
                            "--max-items", "10", allowed=(1,) if stale else (0, 3))
        if stale:
            assert (payload["status"], payload["reason"]) == ("stale", "selection_publication_advanced")
        else:
            assert any(loc["source_relative_path"] == SOURCE_RELATIVE and loc["source_binding_id"] == bindings[0]
                       for item in payload["items"] for loc in item["locations"])
        return payload

    def build(label: str) -> None:
        payload, _ = invoke(label, "lexical-build", "--authorize-body", "--binding", bindings[0], "--json",
                            deadline=12)
        assert payload["status"] == "ready"

    def lexical(label: str, style: str, value: str, *, expected: str = "available") -> None:
        payload, code = invoke(label, "lexical-query", "--authorize-body", "--binding-id", bindings[0],
                               "--query-style", style, "--query", value, "--json", allowed=(0, 1))
        if expected == "available":
            assert code == 0 and any(row["locator"]["source_relative_path"] == SOURCE_RELATIVE
                                     for row in payload["envelope"]["hits"])
        else:
            assert code == 1 and payload["status"] == expected and payload["hit_count"] == 0

    def refresh_options(name: str) -> list[str]:
        return ["--json", "--resource-report", str(root / f"{name}.resource.json"), "--resource-report-schema", "3"]

    refreshed, _ = invoke("first-refresh", "refresh-graph", *refresh_options("first"), deadline=20)
    assert refreshed["result"] == "success"
    pin1, identity1 = select("first-pin", 1)
    packet1 = pack("first-context", pin1)
    build("first-build")
    lexical("ranked", "ranked_terms", QUERY)
    lexical("phrase", "normalized_phrase", "class WorkLedger")
    lexical("literal", "literal_captured_text", "class WorkLedger:")
    _materialize(census, material, 2)

    writer = measurements.start("second-refresh-with-reads", [python, "-I", "-c", GUARD, str(root),
                                "ops", "refresh-graph", *args, *refresh_options("second")], env)
    try:
        deadline = monotonic() + 12
        while not (root / "writer-ready").is_file():
            assert writer.poll() is None and monotonic() < deadline, "writer did not reach publication barrier"
            sleep(.025)
        assert int((root / "writer-ready").read_text()) == writer.pid
        assert pack("staged-context", pin1)["publication"] == packet1["publication"]
        lexical("staged-lexical", "ranked_terms", QUERY)
    finally:
        (root / "writer-release").touch()
        stdout, _stderr = writer.collect(20)
    assert writer.exit == 0 and json.loads(stdout)["result"] == "success", writer.exit
    pack("old-pin", pin1, stale=True)
    pin2, identity2 = select("second-pin", 2)
    assert identity2 != identity1 and pack("fresh-context", pin2)["publication"]["generation"] == 2

    subprocess.run([str(python), "-I", "-c", GO_EVIDENCE], cwd=root,
                   env=env | {"PASSWORD_FILE": str(home / "pgpass.secret")}, check=True, timeout=4)

    budget, _ = invoke("planned-refusal", "refresh-graph", "--sealing-max-read-bytes", str(4 * 409520),
                       "--json", allowed=(1,), deadline=6)
    assert budget["result"] == "failed"
    row, = budget["graphs"]
    assert (row["error_category"], row["publication_state"]) == ("resource_budget_exceeded", "not_started")
    assert select("retained-pin", 2)[1] == identity2
    build("second-build")
    retained = backup(home, root, password)
    revoked, _ = invoke("revoke", "lexical-revoke", "--yes", "--reason", "operator_revoked", "--json")
    assert revoked["status"] == "revoked" and revoked["authority_removed"]
    lexical("post-revoke", "ranked_terms", QUERY, expected="unavailable")
    _shared_counters(cli, root, env)
    print(json.dumps({"event": "cloe-w7-installed-server-resources", "inventory": [list(i) for i in INVENTORY],
                      "generations": [1, 2], "old_read_during_stage": True, "old_pin_stale": True,
                      "budget_refused": True, "post_revoke_refused": True, "observed_go_function": True,
                      "resource_reports_complete": 2,
                      "wall_seconds": {key: row["elapsed_seconds"] for key, row in measurements.commands.items()}},
                     sort_keys=True), flush=True)
    restore(home, password, retained)
    print(json.dumps(measurements.finish(), sort_keys=True), flush=True)
    verify_mcp(venv, root, material, config, GRAPH, password)


def _shared_counters(cli: Path, root: Path, env: dict[str, str]) -> None:
    counters = {}
    for name in ("first", "second"):
        path = root / f"{name}.resource.json"
        subprocess.run([str(cli), "ops", "resource-report", "check", "--input", str(path)],
                       env=env, cwd=root, capture_output=True, timeout=5, check=True)
        report = json.loads(path.read_bytes())
        assert report["schema"] == "cloe-resource-view-v3"
        rows = {}
        for key in ("staging_wal_position_delta", "staging_database_temporary_bytes_delta"):
            row = metric(report, key)
            assert row["availability"] == "measured" and isinstance(row["value"], int)
            assert row["value"] >= 0 and row["basis"] == "shared_sample_delta"
            rows[key] = row["value"]
        assert rows["staging_wal_position_delta"] > 0
        counters[name] = {"observed_bytes": rows, "sha256": sha256(path.read_bytes()).hexdigest()}
    print(json.dumps({"event": "cloe-w7-v010-server-shared-counters", "schema": 3,
                      "scope": "staged-writer bracket; shared counters", "reports": counters},
                     sort_keys=True), flush=True)
