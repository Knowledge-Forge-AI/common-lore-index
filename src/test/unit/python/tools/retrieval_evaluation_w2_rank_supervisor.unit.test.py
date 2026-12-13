"""Prove the in-tree W2 rank-pipe supervisor (W2-BUILD-10): bounded pipe, exit facts and cleanup in every case.

``bounded_run`` and ``DockerCli`` run real generated child processes. ``supervise_rank_role`` runs against the
generated Docker double, whose ``start`` returns a generated frame, exit code and OOM flag, or raises.
"""

import os
from pathlib import Path
import signal
import sys
import time
from typing import Any

import pytest

from common_lore_index_test_support.w2_rank_world import POSTGRES, SDK, GeneratedDocker
import retrieval_evaluation_w2_rank_supervisor as supervisor
from retrieval_evaluation_w2_rank_adapters import StudyEngine
from retrieval_evaluation_w2_rank_exit import ROLE_RESULT_SCHEMA, role_refusal_frame
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

RECIPE = supervisor.RoleRecipe(
    SDK, "none", "501:20", (("/generated/inputs", False), ("/generated/attempts", True)), ("/generated/tools",),
    ("-B", "-s", "-P", "/generated/tools/role.py", "generated-argument"))
FRAME = canonical_bytes({
    "schema": ROLE_RESULT_SCHEMA, "attempt_id": "generated-attempt", "admission_sha256": digest_bytes(b"a"),
    "terminal_sha256": digest_bytes(b"t"), "journal_sha256": digest_bytes(b"j"),
    "native_stdout_sha256": digest_bytes(b"s"), "observation_count": 216, "delivered_frames": 36,
}, ascii_only=True)


def _python(code: str) -> tuple[str, ...]:
    return (sys.executable, "-I", "-c", code)


def test_bounded_run_returns_stdout_and_only_a_stderr_digest() -> None:
    code, stdout, stderr = supervisor.bounded_run(
        _python("import sys; sys.stdout.write('frame\\n'); sys.stderr.write('generated'); sys.exit(4)"),
        env={}, timeout=30, max_stdout=64)
    assert (code, stdout, stderr) == (4, b"frame\n", digest_bytes(b"generated"))


@pytest.mark.parametrize(("program", "limits", "code"), [
    ("import sys; sys.stdout.write('x' * 4096)", {"max_stdout": 64}, "w2_rank_supervisor:frame_size"),
    ("import sys; sys.stderr.write('x' * 4096)", {"max_stdout": 64, "max_stderr": 64},
     "w2_rank_supervisor:stderr_size"),
    ("import time; time.sleep(30)", {"max_stdout": 64, "timeout": 0.5}, "w2_rank_supervisor:timeout"),
    ("import os, time; os.close(1); os.close(2); time.sleep(30)", {"max_stdout": 64, "timeout": 0.5},
     "w2_rank_supervisor:timeout"),
])
def test_bounded_run_kills_on_every_bound(program: str, limits: dict[str, Any], code: str) -> None:
    started = time.monotonic()
    with pytest.raises(ValueError, match=f"^{code}$"):
        supervisor.bounded_run(_python(program), env={}, **({"timeout": 30} | limits))
    assert time.monotonic() - started < 10


def test_the_docker_cli_scrubs_the_environment_and_checks_the_exit() -> None:
    cli = supervisor.DockerCli(sys.executable, environ={
        "HOME": "/generated-home", "SECRET": "generated", "DOCKER_HOST": "tcp://generated:2376",
        "DOCKER_TLS_VERIFY": "1", "DOCKER_CERT_PATH": "/generated-certs"})
    listing = cli("-I", "-c", "import os, json; print(json.dumps(sorted(os.environ)))")
    assert b"SECRET" not in listing and all(key in listing for key in (
        b'"DOCKER_HOST"', b'"DOCKER_TLS_VERIFY"', b'"DOCKER_CERT_PATH"', b'"HOME"', b'"PATH"'))
    sink: list[str] = []
    assert cli("-I", "-c", "import sys; sys.stderr.write('e'); sys.exit(2)", check=False, stderr_sink=sink.append) == b""
    assert sink == [digest_bytes(b"e")]
    with pytest.raises(ValueError, match="^w2_rank_supervisor:docker$"):
        cli("-I", "-c", "raise SystemExit(2)")
    with pytest.raises(ValueError, match="^w2_rank_supervisor:docker_path$"):
        supervisor.DockerCli("docker")


def _supervise(tmp_path: Path, on_start: Any, **override: Any) -> tuple[GeneratedDocker, Any]:
    docker = GeneratedDocker(tmp_path / "unused-routes.json", on_start=on_start, inspect_override=override)
    engine = StudyEngine(docker, sdk=SDK, postgres=POSTGRES)
    return docker, lambda: supervisor.supervise_rank_role(engine, RECIPE, timeout_seconds=60)


def _removed(docker: GeneratedDocker) -> None:
    created = [call for call in docker.calls if call[0] == "create"]
    removed = [call for call in docker.calls if call[0] == "rm"]
    assert len(created) == len(removed) == 1


def test_a_clean_role_returns_its_frame_and_exit_facts(tmp_path: Path) -> None:
    docker, supervise = _supervise(tmp_path, lambda *_: (FRAME + b"\n", 0, False))
    outcome = supervise()
    assert outcome.frame["terminal_sha256"] == digest_bytes(b"t") and outcome.exit_code == 0
    assert outcome.oom_killed is False and outcome.stderr_sha256 == digest_bytes(b"")
    assert docker.containers == {} and ("rm", "-fv", outcome.container_id) in docker.calls
    _removed(docker)


def _raise(error: BaseException) -> Any:
    def start(*_: Any) -> Any:
        raise error
    return start


def _sigterm(*_: Any) -> Any:
    os.kill(os.getpid(), signal.SIGTERM)
    time.sleep(5)
    raise AssertionError("SIGTERM was not raised as an interrupt")


class _SignalDuring:
    """The generated double, which signals this process once while it serves ``operation``."""

    def __init__(self, docker: GeneratedDocker, operation: str, number: int) -> None:
        self.docker, self.operation, self.number, self.sent = docker, operation, number, False

    def __call__(self, *args: str, **kwargs: Any) -> bytes:
        if args[0] == self.operation and not self.sent:
            self.sent = True
            os.kill(os.getpid(), self.number)
            time.sleep(0.05)
        return self.docker(*args, **kwargs)


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGINT])
@pytest.mark.parametrize("operation", ["create", "rm"])
def test_an_interrupt_during_create_or_removal_is_held_until_the_role_is_gone(
    tmp_path: Path, operation: str, number: int,
) -> None:
    previous = {item: signal.getsignal(item) for item in (signal.SIGTERM, signal.SIGINT)}
    docker = GeneratedDocker(tmp_path / "unused-routes.json", on_start=lambda *_: (FRAME + b"\n", 0, False))
    signalling = _SignalDuring(docker, operation, number)
    engine = StudyEngine(signalling, sdk=SDK, postgres=POSTGRES)
    with pytest.raises(KeyboardInterrupt):
        supervisor.supervise_rank_role(engine, RECIPE, timeout_seconds=60)
    assert signalling.sent and docker.containers == {}
    assert [call[0] for call in docker.calls[-3:]] == ["rm", "ps", "ps"]
    assert any(call[0] == "start" for call in docker.calls) is (operation == "rm")
    assert {item: signal.getsignal(item) for item in previous} == previous
    _removed(docker)


@pytest.mark.parametrize(("case", "on_start", "code"), [
    ("two_frames", lambda *_: (FRAME + b"\n" + FRAME + b"\n", 0, False), "w2_rank_supervisor:frame"),
    ("no_newline", lambda *_: (FRAME, 0, False), "w2_rank_supervisor:frame"),
    ("empty", lambda *_: (b"", 1, False), "w2_rank_supervisor:frame"),
    ("malformed", lambda *_: (b"generated\n", 0, False), "w2_rank_frame:encoding"),
    ("nonzero_exit", lambda *_: (FRAME + b"\n", 1, False), "w2_rank_supervisor:exit"),
    ("oom", lambda *_: (FRAME + b"\n", 137, True), "w2_rank_supervisor:oom"),
    ("refusal", lambda *_: (role_refusal_frame("w2_rank:request") + b"\n", 3, False), "w2_rank:request"),
    ("timeout", _raise(ValueError("w2_rank_supervisor:timeout")), "w2_rank_supervisor:timeout"),
    ("oversized", _raise(ValueError("w2_rank_supervisor:frame_size")), "w2_rank_supervisor:frame_size"),
])
def test_every_role_failure_is_refused_after_the_role_is_removed(tmp_path: Path, case: str, on_start: Any,
                                                                 code: str) -> None:
    docker, supervise = _supervise(tmp_path, on_start)
    with pytest.raises(ValueError, match=f"^{code}$"):
        supervise()
    assert docker.containers == {}
    _removed(docker)


@pytest.mark.parametrize("on_start", [_raise(KeyboardInterrupt()), _sigterm])
def test_an_interrupt_still_removes_the_role(tmp_path: Path, on_start: Any) -> None:
    previous = {item: signal.getsignal(item) for item in (signal.SIGTERM, signal.SIGINT)}
    docker, supervise = _supervise(tmp_path, on_start)
    with pytest.raises(KeyboardInterrupt):
        supervise()
    assert docker.containers == {} and {item: signal.getsignal(item) for item in previous} == previous
    _removed(docker)


@pytest.mark.parametrize("override", [
    {"HostConfig": {"ReadonlyRootfs": False}}, {"HostConfig": {"Privileged": True}},
    {"HostConfig": {"NetworkMode": "host"}}, {"HostConfig": {"CapDrop": []}}, {"Config": {"User": "0:0"}},
    {"Config": {"Cmd": ["-c", "generated"]}}, {"Config": {"Env": []}}, {"Mounts": []},
    {"Mounts": [{"Type": "bind", "Source": "/generated/inputs", "Destination": "/generated/inputs", "RW": True},
                {"Type": "bind", "Source": "/generated/attempts", "Destination": "/generated/attempts", "RW": True}]},
])
def test_a_role_that_differs_from_its_recipe_never_starts(tmp_path: Path, override: dict[str, Any]) -> None:
    docker, supervise = _supervise(tmp_path, _raise(AssertionError("started")), **override)
    with pytest.raises(ValueError, match="^w2_rank_supervisor:role_inspection$"):
        supervise()
    assert docker.containers == {} and not any(call[0] == "start" for call in docker.calls)
    _removed(docker)


def test_a_leftover_study_container_fails_the_cleanup_census(tmp_path: Path) -> None:
    def start(docker: GeneratedDocker, *_: Any) -> tuple[bytes, int, bool]:
        docker.add(SDK)
        return FRAME + b"\n", 0, False

    docker, supervise = _supervise(tmp_path, start)
    with pytest.raises(ValueError, match="^w2_rank_supervisor:cleanup$"):
        supervise()
    _removed(docker)
    assert len(docker.containers) == 1


def test_the_recipe_digest_covers_every_argument() -> None:
    argv = RECIPE.argv()
    assert argv[-8:] == ("--entrypoint", "python3", SDK, *RECIPE.command)
    assert "type=bind,src=/generated/inputs,dst=/generated/inputs,readonly" in argv
    assert "type=bind,src=/generated/attempts,dst=/generated/attempts" in argv
    assert RECIPE.sha256 == digest_bytes(canonical_bytes(list(argv), ascii_only=True))
    assert supervisor.RoleRecipe(SDK, "none", "501:21", RECIPE.mounts, RECIPE.python_path,
                                 RECIPE.command).sha256 != RECIPE.sha256
