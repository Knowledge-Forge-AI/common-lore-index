"""Generated W2-BUILD-12 custody rehearsal support. Nothing here is custody data.

- ``labelled_postgres`` starts one PostgreSQL container carrying the database label, listening on the same port it
  publishes on the loopback (``-p 127.0.0.1:P:P`` with ``postgres -p P``), so the setup's stores reach it at one
  address from the host and from a role sharing its network. It writes a mode-0600 password file and a ``psql``
  wrapper that runs the container's ``psql`` through ``docker exec`` (``-f`` becomes standard input).
- ``role_image`` returns, inside an admitted test run, the run-managed canonical dependency-only runtime image
  (``ensure_canonical_runtime_image``): Python and ``psycopg``, which the live store routes need under the default
  readback driver, but no ``git``, which the native baseline's ``git grep`` needs. It then also names the
  integration sandbox's own ``/usr/bin`` (the same Debian release) for the rehearsal to bind read-only into the
  role. Outside a test run (a host diagnostic) it returns the pinned SDK image, which has all three, when local.
- ``grade_role`` is the shipped grade role run through ``w2_grade_pin_bootstrap``, which applies the generated
  world's custody pins inside the container before calling the shipped grade role's ``main``.
- ``write_approval`` writes the custodian's approval record from one printed step output; ``anchor_hook`` writes an
  anchor-guard hook that logs its arguments and exits with a fixed status.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from typing import Any

from common_lore_index_test_support.w2_cohort_world import CohortWorld
from common_lore_index_test_support.w2_council_intake_world import canon
from offline_qualification_values import SDK_IMAGE
from retrieval_evaluation_w2_custody_approvals import APPROVAL_FIELDS, APPROVAL_SCHEMA
from retrieval_evaluation_w2_rank_adapters import SEALED_DATABASE_LABEL
from retrieval_evaluation_w2_rank_launch import RoleSpec
from retrieval_evaluation_w2_rank_supervisor import DockerCli

REPO = Path(__file__).resolve().parents[5]
BOOTSTRAP = Path(__file__).resolve().parent / "w2_grade_pin_bootstrap.py"
LABEL = f"org.common-lore-index.phase={SEALED_DATABASE_LABEL}"
USER = "postgres"


@dataclass(frozen=True)
class Database:
    """The labelled container and how the custodian reaches it."""

    container: str
    host: str
    port: int
    password_file: Path
    psql: Path

    def options(self) -> list[str]:
        return ["--pg-host", self.host, "--pg-port", str(self.port), "--pg-user", USER,
                "--pg-password-file", str(self.password_file), "--psql", str(self.psql)]

    def sql(self, statement: str, *, database: str = "postgres") -> str:
        result = subprocess.run([str(self.psql), "-X", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-h", self.host,
                                 "-p", str(self.port), "-U", USER, "-d", database, "-c", statement],
                                capture_output=True, check=True, timeout=120)
        return result.stdout.decode("utf-8")

    def names(self) -> set[str]:
        return set(self.sql("SELECT datname FROM pg_database").split())


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _wrapper(docker: str, container: str, password: str) -> str:
    environment = {key: os.environ[key] for key in ("DOCKER_HOST", "DOCKER_CONFIG", "DOCKER_CONTEXT")
                   if key in os.environ}
    return f"""#!{sys.executable}
import subprocess, sys
args, words, payload = sys.argv[1:], [], b""
index = 0
while index < len(args):
    if args[index] == "-f" and index + 1 < len(args):
        payload += open(args[index + 1], "rb").read() + b"\\n"; index += 2
    elif args[index].startswith("--file="):
        payload += open(args[index].split("=", 1)[1], "rb").read() + b"\\n"; index += 1
    else:
        words.append(args[index]); index += 1
command = [{docker!r}, "exec", "-i", "-e", "PGPASSWORD={password}", {container!r}, "psql", *words]
environment = {{"PATH": "/usr/bin:/bin", **{environment!r}}}
result = subprocess.run(command, input=payload if payload else None, env=environment)
sys.exit(result.returncode)
"""


@contextmanager
def labelled_postgres(docker: DockerCli, docker_path: str, image: str, root: Path) -> Iterator[Database]:
    """One labelled PostgreSQL container on a same-number published port; removed on exit."""
    port, password = _free_port(), secrets.token_hex(16)
    container = docker("run", "-d", "--platform", "linux/arm64", "--label", LABEL, "-e",
                       f"POSTGRES_PASSWORD={password}", "-p", f"127.0.0.1:{port}:{port}", image, "postgres", "-p",
                       str(port), timeout=120).decode("ascii").strip()
    try:
        password_file = root / "pg-password"
        password_file.write_text(password + "\n")
        password_file.chmod(0o600)
        psql = root / "psql-wrapper"
        psql.write_text(_wrapper(docker_path, container, password))
        psql.chmod(0o700)
        database = Database(container, "127.0.0.1", port, password_file.resolve(), psql.resolve())
        deadline = time.monotonic() + 120
        while True:
            ready = docker("exec", container, "pg_isready", "-h", "127.0.0.1", "-p", str(port), "-U", USER,
                           check=False, timeout=30)
            if b"accepting connections" in ready:
                try:
                    database.names()
                    with socket.create_connection(("127.0.0.1", port), timeout=2):
                        break
                except (OSError, subprocess.CalledProcessError):
                    pass
            if time.monotonic() > deadline:
                raise RuntimeError("generated PostgreSQL container did not become ready")
            time.sleep(0.5)
        yield database
    finally:
        docker("rm", "-f", "-v", container, check=False, timeout=120)


def _local(docker: DockerCli, image: str) -> str | None:
    reported = docker("image", "inspect", image, "--format", "{{.Id}} {{.Architecture}}", check=False).split()
    return reported[0].decode("ascii") if len(reported) == 2 and reported[1] == b"arm64" else None


def role_image(docker: DockerCli) -> tuple[str, tuple[Path, ...]]:
    """The local ID of an arm64 role image and the directories the role must borrow for ``git``."""
    from common_lore_index_test_support.resource_run import active_resource_run

    run = active_resource_run()
    if run is None:
        local = _local(docker, SDK_IMAGE)
        if local is None:
            raise RuntimeError("outside an admitted test run the pinned SDK image must be local")
        return local, ()
    from common_lore_index_test_support.d12_core_image import locate_run_boundary
    from common_lore_index_test_support.resource_test_images import ensure_canonical_runtime_image

    boundary = locate_run_boundary()
    image = ensure_canonical_runtime_image(repo_root=REPO, resource_run=run, client=boundary.client,
                                           boundary=boundary)
    identifier = _local(docker, image)
    if identifier is None:
        raise RuntimeError("the canonical runtime image is not a local arm64 image")
    if not Path("/usr/bin/git").is_file():
        raise RuntimeError("the integration sandbox has no /usr/bin/git to lend the role")
    return identifier, (Path("/usr/bin"),)


def world_pins(world: CohortWorld) -> tuple[str]:
    """The generated custody pins the grade role must apply: one canonical JSON object over
    ``w2_grade_pin_bootstrap.PINS`` (W2-SUPP-4: custody v3 also reads the screen, base, supplement and census pins,
    and the census is an integer and the supplement counts an object, so the values travel as JSON)."""
    return (canon(world.custody_pins()).decode(),)


def grade_role(pins: tuple[str, ...]) -> RoleSpec:
    """The shipped grade role through the generated pin bootstrap; the checkout read-only at its own path."""
    return RoleSpec("none", BOOTSTRAP, (REPO / "tools", REPO / "src/main/python", REPO / "src/test/support/python"),
                    ((REPO, False),), tuple(pins))


def write_approval(path: Path, step: str, printed: Mapping[str, Any]) -> Path:
    """The custodian's approval of ``step``, naming exactly the digests that step's approval fields select."""
    approved = {field: printed[field] for field in APPROVAL_FIELDS[step]}
    path.write_bytes(canon({"schema": APPROVAL_SCHEMA, "step": step, "approved": approved}))
    return path


def anchor_hook(path: Path, log: Path, status: int) -> Path:
    """An anchor-guard hook that appends ``<phase> <step>`` to ``log`` and exits with ``status``."""
    path.write_text(f'#!/bin/sh\nprintf "%s %s\\n" "$1" "$2" >> "{log}"\nexit {status}\n')
    path.chmod(0o700)
    return path.resolve()


def docker_wrapper(path: Path, docker: str) -> Path:
    """A plain executable that runs ``docker``; a multi-call Docker binary refuses a resolved argv0 on some hosts."""
    path.write_text(f'#!/bin/sh\nexec "{docker}" "$@"\n')
    path.chmod(0o700)
    return path.resolve()


def printed(raw: str) -> dict[str, Any]:
    """The one canonical output line of a successful step."""
    lines = raw.splitlines()
    if len(lines) != 1:
        raise AssertionError("a step must print exactly one line")
    return dict(json.loads(lines[0]))
