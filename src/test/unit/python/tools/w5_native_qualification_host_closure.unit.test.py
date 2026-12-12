"""Prove the reviewed host import census pins every module the host entry points load, and refuses drift.

The census covers the runner, supervisor, mailbox helper and runtime offer, resolved in runtime ``sys.path`` order.
A real import of the four entries, with ``tools/`` as ``sys.path[0]`` as when the runner or mailbox helper runs as a
script, must load only census members; an unpinned or altered loaded module is refused.
"""

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import w5_native_qualification_host_closure as census
import w5_native_qualification_pin as pinned_module
from w5_native_qualification_attempt import (
    HOST_CLOSURE, LOADED_SOURCE_ROOTS, enc, parse_host_closure, read_host_closure, sha, verify_loaded_sources,
)

REPO = Path(census.__file__).resolve().parents[1]


def _committed() -> dict:
    return json.loads((REPO / HOST_CLOSURE).read_bytes())


def test_the_committed_census_is_the_current_working_tree_closure() -> None:
    raw = (REPO / HOST_CLOSURE).read_bytes()
    assert raw == census.render_host_closure(REPO)
    members = parse_host_closure(raw)
    assert all(sha((REPO / name).read_bytes()) == pin for name, pin in members.items())
    assert {"tools/run_w5_generated_qualification.py", "tools/w5_native_qualification_attempt.py",
            "tools/w5_native_qualification_mailbox.py", "tools/w5_native_qualification_runtime_offer.py",
            "tools/w5_native_qualification_supervisor.py"} <= set(members)
    assert census.main(["--check"]) == 0


def test_a_drifted_census_is_refused_by_check(tmp_path: Path, monkeypatch) -> None:
    repo = tmp_path.resolve()
    (repo / "tools").mkdir()
    monkeypatch.setattr(census, "SOURCE", repo)
    monkeypatch.setattr(census, "render_host_closure", lambda root: b"{}\n" if root == repo else pytest.fail("repo"))
    assert census.main(["--write"]) == 0 and (repo / HOST_CLOSURE).read_bytes() == b"{}\n"
    assert census.main(["--check"]) == 0
    (repo / HOST_CLOSURE).write_bytes(b"[]\n")
    with pytest.raises(ValueError, match="w5_host_closure_drift$"):
        census.main(["--check"])
    with pytest.raises(ValueError, match="w5_host_closure_exists$"):
        census.main(["--write"])
    assert (repo / HOST_CLOSURE).read_bytes() == b"[]\n"


def test_importing_the_entries_as_the_host_does_loads_only_census_members(tmp_path: Path) -> None:
    program = (
        "import json, sys\n"
        f"sys.path[0] = {str(REPO / 'tools')!r}\n"
        f"for name in {census.HOST_ENTRIES!r}:\n"
        "    __import__(name)\n"
        "print(json.dumps(sorted({m.__file__ for m in list(sys.modules.values())"
        " if isinstance(getattr(m, '__file__', None), str)})))\n"
    )
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONOPTIMIZE"} | {
        "PYTHONPATH": os.pathsep.join(str(REPO / root) for root in LOADED_SOURCE_ROOTS[1:]),
        "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPYCACHEPREFIX": str(tmp_path)}
    result = subprocess.run([sys.executable, "-B", "-c", program], env=environment, cwd=tmp_path,
                            capture_output=True, check=True, timeout=120)
    loaded = {Path(name).resolve() for name in json.loads(result.stdout)}
    repository = {path.relative_to(REPO).as_posix() for path in loaded if path.is_relative_to(REPO)}
    assert "tools/run_w5_generated_qualification.py" in repository and len(repository) > 100
    assert repository <= set(_committed()["members"])


def test_an_unpinned_or_altered_transitive_import_is_refused() -> None:
    name = Path(pinned_module.__file__).resolve().relative_to(REPO).as_posix()
    members = parse_host_closure((REPO / HOST_CLOSURE).read_bytes())
    modules = {"w5_native_qualification_pin": pinned_module}
    arguments = dict(modules=modules, dont_write_bytecode=True, blobs={}, prefixes=set())
    with pytest.raises(ValueError, match="loaded_source_unpinned:" + name + "$"):
        verify_loaded_sources(REPO, pins={key: pin for key, pin in members.items() if key != name}, **arguments)
    with pytest.raises(ValueError, match="loaded_source_pin:" + name + "$"):
        verify_loaded_sources(REPO, pins=members | {name: "0" * 64}, **arguments)


def _value(**changes) -> dict:
    return {"schema": "cloe-w5-native-qualification-host-closure-v1", "entries": ["a"],
            "roots": list(LOADED_SOURCE_ROOTS), "members": {"tools/a.py": "0" * 64}} | changes


@pytest.mark.parametrize("raw", (
    enc(_value(schema="other")), enc(_value(roots=["tools"])), enc(_value(members={})),
    enc(_value(members={"tools/a.json": "0" * 64})), enc(_value(members={"docs/a.py": "0" * 64})),
    enc(_value(members={"tools/a.py": "sha256:" + "0" * 64})), enc(_value(extra=1)),
    json.dumps(_value()).encode(), b"{",
))
def test_a_malformed_census_is_refused(raw: bytes) -> None:
    assert parse_host_closure(enc(_value())) == {"tools/a.py": "0" * 64}
    with pytest.raises(ValueError, match="w5_qualification_host_host_closure$"):
        parse_host_closure(raw)


def test_the_census_must_be_the_head_blob(tmp_path: Path) -> None:
    repo = tmp_path.resolve()
    (repo / "tools").mkdir()
    (repo / HOST_CLOSURE).write_bytes(enc(_value()))
    for command in (("init", "-q"), ("add", "-A"), ("-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                                    "commit", "-q", "-m", "census")):
        subprocess.run(["git", *command], cwd=repo, check=True, capture_output=True)
    assert read_host_closure(repo) == {"tools/a.py": "0" * 64}
    (repo / HOST_CLOSURE).write_bytes(enc(_value(members={"tools/b.py": "0" * 64})))
    with pytest.raises(ValueError, match="w5_qualification_host_host_closure_head$"):
        read_host_closure(repo)


def test_the_census_tool_contains_no_assert_statement() -> None:
    tree = ast.parse(Path(census.__file__).read_bytes())
    assert not [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assert)]
