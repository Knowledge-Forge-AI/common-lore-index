"""Shared custody I/O for the W2 custody CLI (W2-BUILD-12): guards, options, roots, PostgreSQL, Docker and seams.

- **Interpreter.** The CLI runs only under the repository's interpreter with optimization off and bytecode writing
  off (``env -u PYTHONOPTIMIZE ... python -B``), from a working directory outside the checkout, with
  ``common_lore_index`` imported from the checkout's ``src/main/python`` (``w2_custody:{interpreter,cwd,
  import_root}``).
- **Options.** Every option is explicit; a parse error is the bounded ``usage`` refusal. Outputs must not exist and
  must be pairwise distinct and not nested before any input is read (``w2_custody:output_{exists,overlap}``). A root
  must be absolute, resolved, ASCII and free of ``,``, ``:`` and newlines (``w2_custody:roots``).
- **Iteration (W2-RERUN-5).** ``--iteration`` is a positive decimal (``w2_cell_feasibility:iteration`` otherwise); the
  consumed exclusions are ``--cell-exclusions`` when given and the canonical empty document otherwise, and the step
  then requires the iteration to follow that document (``cell_feasibility.check_iteration``).
- **PostgreSQL.** The password is read from a mode-0600 regular file, never from argv (``w2_custody:password_file``);
  ``--psql`` must be an absolute executable. The bound database census runs ``psql -XAt`` against the custodian's
  endpoint and returns the database names, so the teardown's ``absent_databases`` is observed, not asserted.
- **Docker.** ``--docker`` is an absolute executable run through the bounded ``DockerCli``. Images must be local
  arm64 images whose ``.Id`` is the given ID; the database container must carry ``SEALED_DATABASE_LABEL``, run the
  PostgreSQL image and be running (``w2_custody:{image,database_container}``).
- **Anchor guard.** A caller-supplied executable hook runs as ``[hook, before|after, rank|grade]`` with a minimal
  environment, its output discarded and a 300-second limit. A nonzero exit refuses with
  ``w2_custody:anchor_guard_before`` or ``w2_custody:anchor_guard_after``.
- **Seams.** ``live_checkout()`` and ``candidate_sources()`` read the clean checkout through
  ``retrieval_evaluation_w2_seal_inputs`` at call time; tests replace them or that module's functions.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from itertools import combinations
import os
from pathlib import Path
import stat
import subprocess
import sys
from typing import Any, NoReturn

from retrieval_evaluation_w2_bounded_cli import read_input
import retrieval_evaluation_w2_closure as w2_closure
from retrieval_evaluation_w2_rank_adapters import SEALED_DATABASE_LABEL
from retrieval_evaluation_w2_rank_launch import Checkout
from retrieval_evaluation_w2_rank_supervisor import DockerCli, bounded_run
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
import retrieval_evaluation_w2_seal_inputs as seal_inputs
from retrieval_evaluation_w2_setup import DATABASE_KEYS, SetupPostgres
from retrieval_supplement_primitives import SupplementError, digest_bytes, fail, require, strict_json

PROGRAM = "retrieval_evaluation_w2_custody_main"
REPO = Path(__file__).resolve().parents[1]
MAX_PASSWORD_BYTES = 4096
MAX_CENSUS_BYTES = 1024 * 1024
GUARD_TIMEOUT_SECONDS = 300.0
_LABEL_KEY = "org.common-lore-index.phase"
_GUARD_ENV = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}


def check_interpreter() -> None:
    """Optimization off, no bytecode writing, cwd outside the checkout, the product imported from the checkout."""
    require(sys.flags.optimize == 0 and "PYTHONOPTIMIZE" not in os.environ and sys.dont_write_bytecode,
            "w2_custody:interpreter")
    try:
        cwd = Path.cwd().resolve()
    except OSError:
        fail("w2_custody:cwd")
    require(cwd != REPO and not cwd.is_relative_to(REPO), "w2_custody:cwd")
    import common_lore_index

    origin = getattr(common_lore_index, "__file__", None)
    require(origin is not None and Path(origin).resolve().is_relative_to(REPO / "src" / "main" / "python"),
            "w2_custody:import_root")


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise SupplementError("usage")


def step_parser(*, paths: Sequence[str] = (), texts: Sequence[str] = (), many_paths: Sequence[str] = (),
                many_texts: Sequence[str] = (), optional_paths: Sequence[str] = (),
                optional_many_paths: Sequence[str] = (), optional_texts: Sequence[str] = ()) -> argparse.ArgumentParser:
    """Required single path and text options, repeatable ones, optional ones, and the repeatable ``--approval``."""
    parser = _Parser(prog=PROGRAM, add_help=False, allow_abbrev=False)
    for name in paths:
        parser.add_argument(f"--{name}", required=True, type=Path)
    for name in texts:
        parser.add_argument(f"--{name}", required=True)
    for name in many_paths:
        parser.add_argument(f"--{name}", action="append", required=True, type=Path)
    for name in many_texts:
        parser.add_argument(f"--{name}", action="append", required=True)
    for name in optional_paths:
        parser.add_argument(f"--{name}", type=Path)
    for name in optional_many_paths:
        parser.add_argument(f"--{name}", action="append", default=[], type=Path)
    for name in optional_texts:
        parser.add_argument(f"--{name}")
    parser.add_argument("--approval", action="append", default=[], type=Path)
    return parser


def iteration(text: str) -> int:
    """``--iteration``: a positive decimal; the range and the exclusions document are checked by the step."""
    require(type(text) is str and text.isascii() and text.isdigit() and not text.startswith("0") and len(text) < 4,
            "w2_cell_feasibility:iteration")
    return int(text)


def consumed_exclusions(path: Path | None) -> bytes:
    """The consumed exclusions: the ``--cell-exclusions`` bytes, or the canonical empty document when absent."""
    return EMPTY_EXCLUSIONS if path is None else read_input(path)


def outputs_absent(paths: Sequence[Path]) -> None:
    """No output exists, and outputs are pairwise distinct and not nested, before any input is read."""
    require(not any(os.path.lexists(path) for path in paths), "w2_custody:output_exists")
    resolved = [path.resolve() for path in paths]
    require(all(left != right and left not in right.parents and right not in left.parents
                for left, right in combinations(resolved, 2)), "w2_custody:output_overlap")


def plain_text(value: str) -> bool:
    return value.isascii() and not any(char in value for char in ",:\n\0")


def plain_root(path: object, *, exists: bool = True) -> Path:
    """An absolute, resolved, plain root; an existing directory unless ``exists`` is false."""
    require(isinstance(path, Path) and path.is_absolute() and os.path.realpath(path) == str(path)
            and plain_text(str(path)) and not path.is_relative_to(REPO), "w2_custody:roots")
    root = Path(str(path))
    if exists:
        require(root.is_dir() and not root.is_symlink(), "w2_custody:roots")
    return root


def empty_private(path: Path, code: str) -> Path:
    """An existing, empty mode-0700 directory."""
    try:
        status = os.lstat(path)
        require(stat.S_ISDIR(status.st_mode) and stat.S_IMODE(status.st_mode) == 0o700 and not os.listdir(path),
                code)
    except OSError:
        fail(code)
    return path


def disjoint(paths: Sequence[Path]) -> bool:
    return all(left != right and not left.is_relative_to(right) and not right.is_relative_to(left)
               for left, right in combinations(paths, 2))


def executable(path: object, code: str) -> str:
    """An absolute, resolved, executable regular file."""
    require(isinstance(path, Path) and path.is_absolute() and os.path.realpath(path) == str(path)
            and path.is_file() and os.access(path, os.X_OK), code)
    return str(path)


def read_password(path: Path) -> str:
    """The PostgreSQL password from a mode-0600 regular file; one trailing newline is dropped."""
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        fail("w2_custody:password_file")
    try:
        status = os.fstat(descriptor)
        require(stat.S_ISREG(status.st_mode) and not status.st_mode & 0o077
                and status.st_size <= MAX_PASSWORD_BYTES, "w2_custody:password_file")
        raw = os.read(descriptor, MAX_PASSWORD_BYTES + 1)
    finally:
        os.close(descriptor)
    text = raw.decode("ascii", errors="replace").removesuffix("\n")
    require(raw.isascii() and bool(text) and "\n" not in text and "\0" not in text, "w2_custody:password_file")
    return text


def _assignments(values: Sequence[str]) -> dict[str, str]:
    pairs = [value.partition("=") for value in values]
    require(all(sep == "=" for _, sep, _ in pairs) and len({key for key, _, _ in pairs}) == len(pairs), "usage")
    return {key: name for key, _, name in pairs}


def _port(arguments: Any) -> int:
    try:
        return int(arguments.pg_port)
    except ValueError:
        fail("usage")


def postgres(arguments: Any, databases: Sequence[str]) -> SetupPostgres:
    """The custodian's endpoint with four ``KEY=NAME`` databases over ``DATABASE_KEYS``."""
    names = _assignments(databases)
    require(set(names) == set(DATABASE_KEYS), "usage")
    return SetupPostgres(arguments.pg_host, _port(arguments), arguments.pg_user, names,
                         password=read_password(arguments.pg_password_file),
                         psql_command=executable(arguments.psql, "w2_custody:psql"))


def export_password(endpoint: SetupPostgres) -> None:
    """``PGPASSWORD`` for this process: the product's PostgreSQL readback and ``psql`` take no password file."""
    require(bool(endpoint.password), "w2_custody:password_file")
    os.environ["PGPASSWORD"] = str(endpoint.password)


POSTGRES_PATHS = ("pg-password-file", "psql")
POSTGRES_TEXTS = ("pg-host", "pg-port", "pg-user")


def database_census(arguments: Any, *, database: str) -> Callable[[], tuple[str, ...]]:
    """The live database names on the custodian's endpoint, read with ``psql -XAt`` when called."""
    endpoint = SetupPostgres(arguments.pg_host, _port(arguments), arguments.pg_user,
                             {key: f"census_{key}" for key in DATABASE_KEYS},
                             password=read_password(arguments.pg_password_file),
                             psql_command=executable(arguments.psql, "w2_custody:psql"))
    require(type(database) is str and plain_text(database) and database.isidentifier(), "usage")
    command = (endpoint.psql_command, "-X", "-A", "-t", "-q", "-v", "ON_ERROR_STOP=1", "-h", endpoint.host,
               "-p", str(endpoint.port), "-U", endpoint.user, "-d", database, "-c", "SELECT datname FROM pg_database")
    env = {"PATH": "/usr/bin:/bin", "PGPASSWORD": endpoint.password or "", "PGCONNECT_TIMEOUT": "10"}

    def census() -> tuple[str, ...]:
        code, stdout, _ = bounded_run(command, env=env, timeout=60.0, max_stdout=MAX_CENSUS_BYTES)
        if code != 0:
            raise RuntimeError("w2_custody:census")
        names = tuple(stdout.decode("utf-8").split())
        require(bool(names), "w2_custody:census")
        return names

    return census


def docker_cli(path: Path) -> DockerCli:
    return DockerCli(executable(path, "w2_custody:docker"))


def local_image(docker: Callable[..., bytes], image: str) -> str:
    """A local arm64 image whose ``.Id`` is ``image``."""
    require(type(image) is str and image.startswith("sha256:") and len(image) == 71, "w2_custody:image")
    reported = docker("image", "inspect", image, "--format", "{{.Id}} {{.Architecture}}", check=False).split()
    require(reported == [image.encode("ascii"), b"arm64"], "w2_custody:image")
    return image


def database_container(docker: Callable[..., bytes], container: str, postgres_image: str) -> str:
    """A running container of the PostgreSQL image carrying the database label; returns ``container:<id>``."""
    require(type(container) is str and len(container) == 64 and all(c in "0123456789abcdef" for c in container),
            "w2_custody:database_container")
    try:
        row, = strict_json(docker("inspect", container, check=False), maximum_bytes=4 * 1024 * 1024)
        labels = row["Config"]["Labels"] or {}
        ok = (row["Id"] == container and row["Image"] == postgres_image and row["State"]["Running"] is True
              and labels.get(_LABEL_KEY) == SEALED_DATABASE_LABEL)
    except (KeyError, TypeError, ValueError):
        ok = False
    require(ok, "w2_custody:database_container")
    return f"container:{container}"


def anchor_guard(hook: Path, phase: str, step: str) -> None:
    """Run the caller's anchor guard; anything but a zero exit refuses."""
    command = (executable(hook, "w2_custody:anchor_guard"), phase, step)
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env=dict(_GUARD_ENV), timeout=GUARD_TIMEOUT_SECONDS,
                                check=False)
        passed = result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        passed = False
    require(passed, f"w2_custody:anchor_guard_{phase}")


def live_checkout() -> Checkout:
    """The clean checkout's commit, tree and live ``matched_closure`` digests."""
    commit, tree = seal_inputs.checkout_identity(seal_inputs.REPO)
    return Checkout(commit, tree, seal_inputs.closure_digests(seal_inputs.REPO))


def candidate_sources(checkout: Checkout) -> dict[str, bytes]:
    """The live closure's bytes; their digests must be the checkout's closure digests."""
    sources = dict(w2_closure.matched_closure(seal_inputs.REPO))
    require({name: digest_bytes(raw) for name, raw in sources.items()} == dict(checkout.closure_digests),
            "w2_custody:candidate_sources")
    return sources
