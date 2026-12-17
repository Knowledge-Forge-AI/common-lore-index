"""W5 recovery R5b3: the diagnostic controller's closed engine call set (spec 5.1, 5.6; G.10 reading R4).

A scripted ``docker`` stands in for the CLI: one test runs a real executable script in ``tmp_path`` through
``subprocess.run``; the rest inject the runner and check every exact argv. An AST test pins that only the engine module
runs a subprocess and that only the response-volume steps name a response volume.
"""

import ast
from pathlib import Path
import subprocess
from types import SimpleNamespace
from typing import Any

import pytest

import w5_preflight_diagnostic_engine as engine_module
from w5_preflight_diagnostic_engine import (
    KINDS, OPERATIONS, bind_diagnostic_engine, call_set_sha256, check_create_arguments, reserve_database_name,
    volume_mount,
)

_REPO = Path(__file__).resolve().parents[5]
DOCKER, SOCKET = Path("/usr/local/bin/docker"), Path("/var/run/docker.sock")
PREFIX = (str(DOCKER), "--host", "unix://" + str(SOCKET))
ID = "a" * 64
VOLUME = "cloe-w5-diag-response-document-" + "0" * 32


class Script:
    """Scripted CLI responses keyed by the argv after the endpoint prefix."""

    def __init__(self, replies: dict[tuple[str, ...], bytes] | None = None, *, code: int = 0) -> None:
        self.replies, self.code = replies or {}, code
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, argv: tuple[str, ...], **options: Any) -> SimpleNamespace:
        assert argv[:3] == PREFIX and options["stdin"] is subprocess.DEVNULL and options["check"] is False
        rest = tuple(argv[3:])
        self.calls.append(rest)
        for key, reply in self.replies.items():
            if rest[:len(key)] == key:
                return SimpleNamespace(returncode=self.code, stdout=reply)
        return SimpleNamespace(returncode=self.code, stdout=(rest[-1] + "\n").encode())


def _engine(script: Script):
    return bind_diagnostic_engine(DOCKER, SOCKET, phase="w5-diagnostic-generated", wait_timeout=60, run=script)


HARDENING = ("--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges=true")


def _args(*middle: str, network: str = "none") -> tuple[str, ...]:
    return ("--pull", "never", *HARDENING, *middle, "--network", network, "sha256:" + "8" * 64, "-I", "-B")


def _init(*middle: str) -> tuple[str, ...]:
    return _args("--cap-add", "CHOWN", "--mount", volume_mount(VOLUME), *middle)


def test_the_operations_are_exactly_the_closed_set() -> None:
    assert tuple(_engine(Script())) == OPERATIONS
    assert len(call_set_sha256()) == 64


def test_create_reserves_the_name_and_returns_the_exact_id() -> None:
    script = Script({("container", "create"): (ID + "\n").encode()})
    args = _args("--mount", volume_mount(VOLUME))
    name, identifier = _engine(script)["create"]("worker-document", args)
    assert identifier == ID and name.startswith("cloe-w5-diag-worker-document-") and len(name) == 29 + 32
    assert script.calls == [("container", "create", "--name", name, *args)]


@pytest.mark.parametrize(("kind", "args"), [
    ("worker-query", _args("--mount", volume_mount(VOLUME))),
    ("measurement-requests", _args("--mount", volume_mount(VOLUME), network="container:" + "d" * 64)),
    ("verifier-document", _args()),
    ("worker-document", _args("--mount", volume_mount(VOLUME), "--mount", volume_mount(VOLUME))),
    ("worker-document", _args("--mount", "type=volume,src=" + VOLUME + ",dst=/response")),
    ("database", _args("--mount", "type=bind,src=/x,dst=/response,bind-propagation=rprivate")),
    ("measurement-requests", _args(network="bridge")),
    ("measurement-requests", _args(network="host")),
    ("verifier-query", _args("--mount", volume_mount(VOLUME.replace("document", "query")), network="bridge")),
    ("init-document", _init("--privileged")),
    ("init-document", _init("--volume", "/:/host")),
    ("init-document", _init("--volumes-from", ID)),
    ("unknown", _args()),
    # F6 (R5b3 closeout): '=' forms, options outside the closed set, extra capabilities and dropped hardening.
    ("init-document", _init("--mount=type=bind,src=/,dst=/host")),
    ("init-document", _init("-v=/:/host")),
    ("verifier-document", _args("--mount", volume_mount(VOLUME), "--network=host")),
    ("verifier-document", _args("--mount", volume_mount(VOLUME), "--volume=/:/host")),
    ("verifier-document", _args("--mount", volume_mount(VOLUME), "--shm-size", "1g")),
    ("verifier-document", _args("--mount", volume_mount(VOLUME), "--cap-add", "SYS_ADMIN")),
    ("init-document", _init("--cap-add", "SYS_ADMIN")),
    ("worker-document", _args("--mount", volume_mount(VOLUME), "--cap-add", "CHOWN")),
    ("worker-document", _args("--mount", volume_mount(VOLUME), "--security-opt", "seccomp=unconfined")),
    ("worker-document", ("--pull", "never", "--read-only", "--mount", volume_mount(VOLUME), "--network", "none",
                         "sha256:" + "8" * 64, "-I", "-B")),
    ("verifier-document", ("--pull", "never", *HARDENING, "--mount", volume_mount(VOLUME), "--network")),
])
def test_creates_outside_the_closed_set_refuse_before_the_engine(kind: str, args: tuple[str, ...]) -> None:
    script = Script()
    with pytest.raises(ValueError):
        _engine(script)["create"](kind, args)
    assert script.calls == []


def test_every_kind_has_a_permitted_shape() -> None:
    for kind in KINDS:
        if kind.startswith(("init-", "worker-", "verifier-")):
            mode = kind.split("-")[1]
            capability = ("--cap-add", "CHOWN") if kind.startswith("init-") else ()
            check_create_arguments(kind, _args(*capability, "--mount", volume_mount(VOLUME.replace("document", mode))))
        elif kind.startswith("measurement-"):
            check_create_arguments(kind, _args(network="container:" + "d" * 64))
        else:
            check_create_arguments(kind, _args())


def test_exact_id_operations_and_their_argv() -> None:
    script = Script({("container", "wait"): b"0\n", ("container", "inspect"): b'[{"Id":"' + ID.encode() + b'"}]',
                     ("container", "ls", "--all", "--no-trunc", "--quiet"): (ID + "\n").encode()})
    engine = _engine(script)
    engine["start"](ID)
    engine["stop"](ID)
    engine["remove"](ID)
    assert engine["wait"](ID) == 0
    assert engine["inspect"](ID) == {"Id": ID}
    assert engine["ids"]() == {ID}
    assert script.calls == [("container", "start", ID), ("container", "stop", "--timeout", "10", ID),
                            ("container", "rm", ID), ("container", "wait", ID), ("container", "inspect", ID),
                            ("container", "ls", "--all", "--no-trunc", "--quiet")]
    for operation in ("start", "stop", "remove", "inspect", "wait"):
        with pytest.raises(ValueError):
            engine[operation]("cloe-w5-diag-worker-query-" + "0" * 32)


def test_volume_operations_name_only_diagnostic_response_volumes() -> None:
    script = Script()
    engine = _engine(script)
    name = engine["volume_create"]("query")
    assert name.startswith("cloe-w5-diag-response-query-")
    engine["volume_remove"](name)
    assert script.calls[0][:2] == ("volume", "create") and script.calls[0][-1] == name
    assert script.calls[1][:2] == ("volume", "rm") and script.calls[1][-1] == name
    for value in ("other-volume", "cloe-w5-diag-response-other-" + "0" * 32):
        with pytest.raises(ValueError):
            engine["volume_remove"](value)
    with pytest.raises(ValueError):
        engine["volume_create"]("grade")


def test_the_census_is_names_only_and_rechecks_the_prefix() -> None:
    script = Script({("container", "ls"): b"/cloe-w5-diag-worker-query-" + b"0" * 32 + b"\n/other-cloe-w5-diag-x\n",
                     ("volume", "ls"): b"cloe-w5-diag-response-query-" + b"1" * 32 + b"\nxcloe-w5-diag-\n"})
    containers, volumes = _engine(script)["census"]()
    assert containers == {"cloe-w5-diag-worker-query-" + "0" * 32}
    assert volumes == {"cloe-w5-diag-response-query-" + "1" * 32}
    assert script.calls == [
        ("container", "ls", "--all", "--no-trunc", "--filter", "name=cloe-w5-diag-", "--format", "{{.Names}}"),
        ("volume", "ls", "--quiet", "--filter", "name=cloe-w5-diag-")]


def test_a_failed_command_refuses() -> None:
    with pytest.raises(RuntimeError, match="w5_diagnostic_engine_start_failed"):
        _engine(Script(code=1))["start"](ID)


def test_a_real_scripted_docker_executable(tmp_path: Path) -> None:
    """The transport end to end: a script stands in for ``docker`` and logs its argv."""
    log = tmp_path / "argv.log"
    docker = tmp_path / "docker"
    docker.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{log}"\nprintf "{ID}\\n"\n')
    docker.chmod(0o755)
    engine = bind_diagnostic_engine(docker, SOCKET, phase="w5-diagnostic-generated", wait_timeout=60)
    engine["start"](ID)
    assert log.read_text() == f"--host unix://{SOCKET} container start {ID}\n"


def test_the_database_name_is_a_diagnostic_name() -> None:
    assert reserve_database_name().startswith("cloe-w5-diag-database-")


def _calls(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Call):
            target = node.func
            names.add(target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", ""))
    return names


def test_only_the_engine_module_runs_a_subprocess() -> None:
    for path in sorted((_REPO / "tools").glob("w5_preflight_diagnostic_*.py")) + [
            _REPO / "tools/run_w5_heldout_preflight_diagnostic.py"]:
        text = path.read_text()
        imports = {alias.name for node in ast.walk(ast.parse(text)) if isinstance(node, (ast.Import, ast.ImportFrom))
                   for alias in node.names} | {node.module for node in ast.walk(ast.parse(text))
                                              if isinstance(node, ast.ImportFrom) and node.module}
        if path.name == "w5_preflight_diagnostic_engine.py":
            assert "subprocess" in imports
            continue
        assert not {"subprocess", "docker", "os.system", "pty"} & imports, path.name
        assert not {"system", "popen", "Popen", "check_output", "execv", "execve", "spawnv"} & _calls(path), path.name


def test_only_the_response_steps_name_a_volume_in_the_controller() -> None:
    tree = ast.parse((_REPO / "tools/w5_preflight_diagnostic_controller.py").read_text())
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and isinstance(node.value, (ast.Name, ast.Attribute)) \
                and isinstance(node.slice, ast.Constant) and node.slice.value in OPERATIONS:
            used.add(node.slice.value)
    assert used <= set(OPERATIONS) and {"volume_create", "volume_remove", "census"} <= used
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    # ``volume`` reaches only the init, worker and verifier renderers and checks, and volume_remove.
    calls_with_volume = {
        (node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", ""))
        for node in ast.walk(tree) if isinstance(node, ast.Call)
        and any(isinstance(keyword.value, ast.Name) and keyword.value.id == "volume" for keyword in node.keywords)}
    assert calls_with_volume == {"init_arguments", "worker_arguments", "verifier_arguments", "check_diagnostic_guest",
                                 "check_diagnostic_worker"}
    assert "volume" in names


def test_engine_module_exposes_no_volume_content_operation() -> None:
    source = (_REPO / "tools/w5_preflight_diagnostic_engine.py").read_text()
    for forbidden in ('"cp"', '"export"', '"volume", "inspect"', '"commit"', '"exec"', '"logs"'):
        assert forbidden not in source
    assert engine_module.VOLUME_KINDS.keys() == {kind for kind in KINDS if kind.startswith(("init-", "worker-",
                                                                                            "verifier-"))}
