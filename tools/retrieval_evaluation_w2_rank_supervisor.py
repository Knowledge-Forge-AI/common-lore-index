"""In-tree W2 rank-pipe supervisor (W2-BUILD-10).

Ported, non-mechanically, from ``supervise-rc010-w2-rank-pipe.py`` and the role half of
``draft-w2-owned-rank-launch.py``. The draft's ``Channel`` (one bounded line read under a wall-clock deadline, with a
byte ceiling) becomes ``bounded_run``. The draft's owner-label census before cleanup becomes the empty
``StudyEngine`` label census after removal. Its context helpers, setup-receipt binding and custody staging are
dropped. The out-of-tree ``verify_role`` the launch draft imports is replaced by ``verify_role`` here, which checks
the created container's inspect record against the exact ``RoleRecipe``.

``supervise_rank_role`` creates exactly one role through ``StudyEngine.create``, verifies it, starts it attached,
and reads its stdout as exactly one frame of at most ``MAX_FRAME_BYTES`` plus a newline. Stderr is hashed and never
kept or printed. It then inspects the exit state, and in every case, including a timeout, an oversized frame and an
interrupt, removes the role and requires an empty label census. In the main thread ``SIGTERM`` and ``SIGINT`` are held
from before ``create`` until after the census: while the role is verified and runs, either is raised at once as
``KeyboardInterrupt``; during ``create`` and during removal and the census, it is deferred and raised when that section
ends, so an interrupt neither loses a created role's ID nor stops its removal. Only ``SIGKILL`` can.
Refusals are bounded ``w2_rank_supervisor:<code>`` values, or the role's own bounded refusal code.
"""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
import select
import signal
import subprocess
import threading
import time
from typing import Any

from retrieval_evaluation_w2_rank_adapters import StudyEngine
from retrieval_evaluation_w2_rank_exit import MAX_FRAME_BYTES, read_role_frame
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, fail, require

TMPFS = "/tmp:rw,exec,nosuid,nodev,size=512m,mode=1777"
SECURITY = "no-new-privileges=true"
MAX_STDERR_BYTES = 4 * 1024 * 1024
MAX_DOCKER_OUTPUT = 4 * 1024 * 1024
_ENV_KEYS = ("HOME", "DOCKER_HOST", "DOCKER_CONFIG", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH")
_INTERRUPTS = (signal.SIGTERM, signal.SIGINT)


@dataclass(frozen=True, slots=True)
class RoleRecipe:
    """One rank role: same-path bind mounts, a hardened container and an exact ``python3`` command."""

    sdk_image: str
    network: str
    user: str
    mounts: tuple[tuple[str, bool], ...]
    python_path: tuple[str, ...]
    command: tuple[str, ...]

    @property
    def environment(self) -> tuple[str, ...]:
        return ("HOME=/tmp", "PYTHONPATH=" + ":".join(self.python_path))

    def argv(self) -> tuple[str, ...]:
        """The ``docker create`` arguments after the engine's own ``--pull``, ``--platform`` and ``--label``."""
        binds = [arg for path, writable in self.mounts for arg in (
            "--mount", f"type=bind,src={path},dst={path}" + ("" if writable else ",readonly"))]
        environment = [arg for value in self.environment for arg in ("--env", value)]
        return ("--network", self.network, "--user", self.user, "--cap-drop", "ALL", "--read-only",
                "--security-opt", SECURITY, "--tmpfs", TMPFS, *environment, *binds,
                "--entrypoint", "python3", self.sdk_image, *self.command)

    @property
    def sha256(self) -> str:
        return digest_bytes(canonical_bytes(list(self.argv()), ascii_only=True))


@dataclass(frozen=True, slots=True)
class RoleOutcome:
    container_id: str
    frame: Mapping[str, Any]
    exit_code: int
    oom_killed: bool
    stderr_sha256: str


def bounded_run(
    argv: tuple[str, ...], *, env: Mapping[str, str], timeout: float, max_stdout: int,
    max_stderr: int = MAX_STDERR_BYTES,
) -> tuple[int, bytes, str]:
    """Run ``argv`` to exit under one deadline; stdout is bounded, stderr is only hashed. Kills on any refusal."""
    deadline = time.monotonic() + timeout
    process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               env=dict(env), start_new_session=True)
    out, err = process.stdout, process.stderr
    if out is None or err is None:
        process.kill()
        fail("w2_rank_supervisor:pipe")
    streams = {out.fileno(): True, err.fileno(): False}
    stdout = bytearray()
    stderr = hashlib.sha256()
    stderr_size = 0
    try:
        while streams:
            remaining = deadline - time.monotonic()
            require(remaining > 0, "w2_rank_supervisor:timeout")
            for descriptor in select.select(list(streams), [], [], remaining)[0]:
                chunk = os.read(descriptor, 65536)
                if not chunk:
                    del streams[descriptor]
                elif streams[descriptor]:
                    stdout += chunk
                    require(len(stdout) <= max_stdout, "w2_rank_supervisor:frame_size")
                else:
                    stderr_size += len(chunk)
                    require(stderr_size <= max_stderr, "w2_rank_supervisor:stderr_size")
                    stderr.update(chunk)
        try:
            code = process.wait(timeout=max(deadline - time.monotonic(), 0.001))
        except subprocess.TimeoutExpired:
            fail("w2_rank_supervisor:timeout")
    except BaseException:
        process.kill()
        process.wait()
        raise
    finally:
        out.close()
        err.close()
    return code, bytes(stdout), "sha256:" + stderr.hexdigest()


class DockerCli:
    """The ``run_docker`` callable ``StudyEngine`` takes: bounded, environment-scrubbed Docker CLI calls."""

    def __init__(self, docker: str, *, environ: Mapping[str, str] | None = None) -> None:
        require(os.path.isabs(docker), "w2_rank_supervisor:docker_path")
        source = os.environ if environ is None else environ
        self._docker = docker
        self._env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"} | {key: source[key] for key in _ENV_KEYS if key in source}

    def __call__(
        self, *args: str, timeout: float = 60.0, check: bool = True, max_stdout: int = MAX_DOCKER_OUTPUT,
        stderr_sink: Callable[[str], None] | None = None,
    ) -> bytes:
        code, stdout, stderr_sha256 = bounded_run((self._docker, *args), env=self._env, timeout=timeout,
                                                  max_stdout=max_stdout)
        if stderr_sink is not None:
            stderr_sink(stderr_sha256)
        require(code == 0 or not check, "w2_rank_supervisor:docker")
        return stdout


def _inspect(engine: StudyEngine, container: str) -> dict[str, Any]:
    try:
        row, = json.loads(engine.command("inspect", container))
    except (TypeError, ValueError):
        fail("w2_rank_supervisor:role_inspection")
    require(type(row) is dict, "w2_rank_supervisor:role_inspection")
    return row


def verify_role(row: Mapping[str, Any], recipe: RoleRecipe, container: str) -> None:
    """The created role is exactly the recipe: user, network, hardening, environment, command and bind mounts."""
    try:
        config, host, mounts = row["Config"], row["HostConfig"], row["Mounts"]
        binds = sorted((mount["Source"], mount["Destination"], mount["RW"]) for mount in mounts)
        ok = (row["Id"] == container and config["User"] == recipe.user and config["Entrypoint"] == ["python3"]
              and config["Cmd"] == list(recipe.command) and set(recipe.environment) <= set(config["Env"])
              and host["NetworkMode"] == recipe.network and host["ReadonlyRootfs"] is True
              and host["Privileged"] is False and host["CapDrop"] == ["ALL"] and host["SecurityOpt"] == [SECURITY]
              and host["Tmpfs"] == dict([TMPFS.split(":", 1)])
              and all(mount["Type"] == "bind" for mount in mounts)
              and binds == sorted((path, path, writable) for path, writable in recipe.mounts))
    except (KeyError, TypeError, ValueError):
        ok = False
    require(ok, "w2_rank_supervisor:role_inspection")


class _Interrupts:
    """``SIGTERM`` and ``SIGINT`` as ``KeyboardInterrupt``, deferred inside ``critical()`` sections."""

    def __init__(self) -> None:
        self._depth = 0
        self._pending = False

    def handle(self, _signal: int, _frame: Any) -> None:
        if self._depth:
            self._pending = True
            return
        raise KeyboardInterrupt

    @contextmanager
    def critical(self) -> Iterator[None]:
        self._depth += 1
        try:
            yield
        finally:
            self._depth -= 1
            if self._pending and not self._depth:
                self._pending = False
                raise KeyboardInterrupt  # a held interrupt outranks the section's own error


@contextmanager
def _held_interrupts() -> Iterator[_Interrupts]:
    interrupts = _Interrupts()
    if threading.current_thread() is not threading.main_thread():
        yield interrupts
        return
    previous = {number: signal.signal(number, interrupts.handle) for number in _INTERRUPTS}
    try:
        yield interrupts
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


def supervise_rank_role(
    engine: StudyEngine, recipe: RoleRecipe, *, timeout_seconds: float,
    read_frame: Callable[[bytes], Mapping[str, Any]] = read_role_frame,
) -> RoleOutcome:
    """Run one role to exit, remove it in every case, and return its verified frame and exit facts.

    ``read_frame`` reads the one frame line; the W2-BUILD-11 grade role passes its own frame reader.
    """
    require(0 < timeout_seconds <= 4 * 3600, "w2_rank_supervisor:timeout")
    stderr: list[str] = []
    container: str | None = None
    with _held_interrupts() as interrupts:
        try:
            with interrupts.critical():
                container = engine.create(*recipe.argv())
            verify_role(_inspect(engine, container), recipe, container)
            raw = engine.command("start", "--attach", container, timeout=timeout_seconds, check=False,
                                 max_stdout=MAX_FRAME_BYTES + 1, stderr_sink=stderr.append)
            state = _inspect(engine, container).get("State")
        finally:
            if container is not None:
                with interrupts.critical():
                    engine.remove(container, recipe.sdk_image)
                    require(not engine.list_study_containers(), "w2_rank_supervisor:cleanup")
    if container is None:
        fail("w2_rank_supervisor:state")
    if (not isinstance(state, dict) or state.get("Status") != "exited" or type(state.get("ExitCode")) is not int
            or type(state.get("OOMKilled")) is not bool or len(stderr) != 1):
        fail("w2_rank_supervisor:state")
    require(state["OOMKilled"] is False, "w2_rank_supervisor:oom")
    require(raw.endswith(b"\n") and raw.count(b"\n") == 1, "w2_rank_supervisor:frame")
    frame = read_frame(raw[:-1])
    require(state["ExitCode"] == 0, "w2_rank_supervisor:exit")
    return RoleOutcome(container, frame, state["ExitCode"], state["OOMKilled"], stderr[0])
