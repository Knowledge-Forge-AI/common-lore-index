"""Negative witness for the closed verified guest execution retention recipe (ADR 0066, CI175-FIXES3)."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Callable

import pytest

from ci.python_retention_dependencies import build_dependency_graph
from ci.python_retention_dynamic import apply_dynamic_boundaries
from ci.python_retention_dynamic_history import SCHEMA
from ci.python_retention_dynamic_recipes import fingerprint
from ci.python_retention_dynamic_verified_guest import ARTIFACTS, RECIPE

REPO = Path(__file__).resolve().parents[6]
SUPERVISOR = "tools/w5_generated_supervisor_startup.py"
STARTUP = "tools/w5_native_qualification_startup.py"
ROLE = "tools/w5_role_source_bootstrap.py"
WORKER = "tools/w5_model_worker_preimport.py"
OWNERS = (SUPERVISOR, STARTUP, ROLE, WORKER)
TEST = "src/test/unit/python/tools/w5_guest_execution_witness.unit.test.py"
PATHS = [*OWNERS, TEST, str(ARTIFACTS["artifacts_source_path"]), str(ARTIFACTS["kernel_source_path"])]
Records = list[dict[str, Any]]


def _digest(root: Path, path: str) -> str:
    return hashlib.sha256((root / path).read_bytes()).hexdigest()


def _declared() -> Records:
    document = json.loads((REPO / "tools/ci/python_retention_inventory.json").read_bytes())
    return [record for record in document["dynamic_boundaries"] if record["recipe"] == RECIPE]


def _fixture(tmp_path: Path) -> Records:
    for relative in PATHS:
        destination = tmp_path / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((REPO / relative).read_bytes())
    return copy.deepcopy(_declared())


def _rewrite(root: Path, owner: str, old: str, new: str, records: Records) -> None:
    """Edit owner bytes, then resynchronise identity and line so only the intended fault remains."""
    path = root / owner
    source = path.read_text()
    assert source.count(old) == 1
    path.write_text(source.replace(old, new))
    lines = {fingerprint(node): node.lineno for node in ast.walk(ast.parse(path.read_bytes()))
             if isinstance(node, ast.Call)}
    for record in records:
        if record["owner"] == owner:
            record["owner_sha256"] = _digest(root, owner)
            record["parameters"]["line"] = lines.get(record["fingerprint"], record["parameters"]["line"])


def _apply(root: Path, records: Records) -> dict[str, Any]:
    path = root / "tools/ci/python_retention_inventory.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"dynamic_schema": SCHEMA, "dynamic_boundaries": records}))
    return apply_dynamic_boundaries(root, PATHS, build_dependency_graph(root, PATHS))


def test_declared_guest_sites_close_without_project_edges(tmp_path: Path) -> None:
    records = _fixture(tmp_path)
    assert len(records) == 10
    graph = _apply(tmp_path, records)
    assert graph["resolved_dynamic_dependencies"] == {record["id"]: [] for record in records}
    assert not set(OWNERS) & set(graph["dynamic_uncertainty"])
    assert not set(OWNERS) & set(graph["errors"])


def _drop(owner: str, kind: str, operand: str | None = None) -> Callable[[Path, Records], Records]:
    def fault(_root: Path, records: Records) -> Records:
        return [r for r in records if not (r["owner"] == owner and r["kind"] == kind
                                           and operand in (None, r["parameters"]["operand"]))]
    return fault


def _edit(owner: str, *pairs: str) -> Callable[[Path, Records], Records]:
    def fault(root: Path, records: Records) -> Records:
        for old, new in zip(pairs[::2], pairs[1::2]):
            _rewrite(root, owner, old, new, records)
        return records
    return fault


def _set(identifier: str, change: Callable[[dict[str, Any]], None]) -> Callable[[Path, Records], Records]:
    def fault(_root: Path, records: Records) -> Records:
        change(next(r for r in records if r["id"].endswith(identifier)))
        return records
    return fault


GUARD = '    verified(verifier, bundle["owner_verifier_sha256"], 64 * 1024)\n'
CALL = '    run_path(str(verifier))["verify_publisher_source"](root, owner / "source-manifest.json", ' \
       'bundle["owner_source_sha256"])\n'
FAULTS: dict[str, tuple[str, Callable[[Path, Records], Records]]] = {
    "wrong-line": (SUPERVISOR, _set("generated-supervisor.verifier",
                                    lambda r: r["parameters"].update(line=r["parameters"]["line"] + 1))),
    "missing-guard": (SUPERVISOR, _edit(SUPERVISOR, GUARD, "    pass\n")),
    "guard-after-call": (STARTUP, _edit(STARTUP, GUARD, "", CALL, CALL + GUARD)),
    "guard-extra-keyword": (SUPERVISOR, _edit(SUPERVISOR, GUARD, GUARD.replace("1024)", "1024, digest_only=True)"))),
    "different-selector": (SUPERVISOR, _edit(SUPERVISOR, '["verify_publisher_source"]', '["other_entry"]')),
    "second-same-shape-call": (SUPERVISOR, _edit(SUPERVISOR, "\n\ndef main():", "\n\ndef _extra(verifier):\n"
                                                 "    return run_path(str(verifier))[\"verify_publisher_source\"]\n"
                                                 "\n\ndef main():")),
    "duplicate-call-same-function": (SUPERVISOR, _edit(SUPERVISOR, CALL, CALL + CALL)),
    "digest-key": (STARTUP, _set("native-startup.deliver-pin", lambda r: r["parameters"]["guard"]["digest"].update(
        key="owner_verifier_sha256"))),
    "exec-without-compile": (ROLE, _drop(ROLE, "compile")),
    "operand-rebound": (ROLE, _edit(ROLE, "    filename = str(source / entry)\n",
                                    "    filename = str(source / entry)\n    program = bytes(program)\n")),
    "operand-deleted": (WORKER, _edit(WORKER, "    program = str(root / ENTRY)\n",
                                      "    program = str(root / ENTRY)\n    del worker\n    worker = b''\n")),
    "partial-locked-imports": (WORKER, _drop(WORKER, "import_module", "tokenizers")),
    "locked-site-not-on-path": (WORKER, _edit(WORKER, "sys.path.insert(1, str(site))",
                                              "sys.path.insert(1, str(directory))")),
    "locked-site-after-interpreter-paths": (WORKER, _edit(WORKER, "sys.path.insert(1, str(site))",
                                                          "sys.path.insert(5, str(site))")),
    "locked-artifact-drift": (WORKER, _set("model-worker.locked-numpy", lambda r: r["parameters"]["artifacts"].update(
        kernel_source_sha256="0" * 64))),
    "non-empty-targets": (ROLE, _set("role-source.exec", lambda r: r.update(targets=[
        {"module": "w5_role_source_bootstrap", "symbol": "", "path": ROLE, "sha256": r["owner_sha256"]}]))),
    "unknown-parameter": (ROLE, _set("role-source.exec", lambda r: r["parameters"].update(extra=True))),
}


@pytest.mark.parametrize("name", sorted(FAULTS))
def test_verified_guest_recipe_refuses_each_weakening(tmp_path: Path, name: str) -> None:
    owner, fault = FAULTS[name]
    records = fault(tmp_path, _fixture(tmp_path))
    graph = _apply(tmp_path, records)
    assert owner in graph["dynamic_uncertainty"]
    others = [path for path in OWNERS if path != owner]
    assert not set(others) & set(graph["dynamic_uncertainty"])


def test_verified_guest_recipe_refuses_an_owner_outside_the_w5_tools(tmp_path: Path) -> None:
    records = _fixture(tmp_path)
    foreign = "tools/role_source_bootstrap_copy.py"
    (tmp_path / foreign).write_bytes((tmp_path / ROLE).read_bytes())
    test = tmp_path / TEST
    test.write_bytes(test.read_bytes() + b"\nimport role_source_bootstrap_copy\n")
    for record in records:
        record["test_sha256"] = _digest(tmp_path, TEST)
        if record["owner"] == ROLE:
            record.update(owner=foreign, owner_sha256=_digest(tmp_path, foreign))
    PATHS.append(foreign)
    try:
        graph = _apply(tmp_path, records)
    finally:
        PATHS.remove(foreign)
    assert "verified guest: owner, test or targets outside the recipe" in graph["errors"][foreign]
    assert foreign in graph["dynamic_uncertainty"]
