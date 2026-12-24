"""Owned Docker resources for the W8 native AMD64 job.

One engine wrapper with a private client config, exact pinned-image verification
(pull only on a miss, by manifest digest, for ``linux/amd64``), label-owned
containers with create-to-inspect identity and verified ``rm -fv`` removal, inert
donor projection of the pinned CPython 3.12 and PostgreSQL 16 client payloads,
inventory snapshots and secret redaction.
"""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import secrets
import selectors
import stat
import subprocess
import tarfile
from time import monotonic
from typing import Any, Callable, Iterator, Mapping, Sequence

LABEL_KEY = "org.common-lore-index.phase"
PLATFORM = "linux/amd64"
ENGINE_ARCHES = frozenset({"amd64", "x86_64"})
POSTGRES_TOOLS = ("psql", "pg_dump", "pg_restore")
PYTHON_BYTES = 250 * 1024**2
POSTGRES_BYTES = 4 * 1024**2
ELF_AMD64 = 62
LOG_LIMIT = 192 * 1024
Runner = Callable[..., subprocess.CompletedProcess[bytes]]


class ContainerError(RuntimeError):
    """A Docker resource was not exactly owned, pinned, native or removed."""


def require(condition: object, reason: str) -> None:
    if not condition:
        raise ContainerError(reason)


def redact(text: str, values: Sequence[str]) -> str:
    for value in values:
        if value:
            text = text.replace(value, "[redacted]")
    return text


def bounded(raw: bytes, values: Sequence[str], limit: int = LOG_LIMIT) -> dict[str, Any]:
    text = redact(raw.decode("utf-8", errors="replace"), values)
    clipped = len(text) > limit
    return {"bytes": len(raw), "truncated": clipped,
            "text": text[: limit // 2] + "\n[...]\n" + text[-limit // 2:] if clipped else text}


class Engine:
    def __init__(self, docker: str, config_dir: Path, runner: Runner = subprocess.run) -> None:
        self.base = (docker, "--config", str(config_dir), "--host", "unix:///var/run/docker.sock")
        self.runner = runner
        self.env = {"PATH": os.defpath, "LC_ALL": "C", "HOME": str(config_dir)}

    def call(self, *args: str, timeout: float = 60, env: Mapping[str, str] | None = None,
             check: bool = True) -> subprocess.CompletedProcess[bytes]:
        result = self.runner([*self.base, *args], capture_output=True, timeout=timeout, check=False,
                             env=self.env | dict(env or {}))
        if check and result.returncode:
            raise ContainerError(f"docker {args[0]} failed ({result.returncode})")
        return result

    def text(self, *args: str, timeout: float = 60) -> str:
        return self.call(*args, timeout=timeout).stdout.decode().strip()

    def inspect(self, *args: str) -> dict[str, Any]:
        rows = json.loads(self.call(*args).stdout)
        require(isinstance(rows, list) and len(rows) == 1, "inspect_count")
        return dict(rows[0])


def engine_platform(engine: Engine) -> dict[str, str]:
    os_type, _, arch = engine.text("info", "--format", "{{.OSType}} {{.Architecture}}").partition(" ")
    require(os_type == "linux" and arch in ENGINE_ARCHES, "engine_not_native_amd64")
    return {"os": os_type, "architecture": arch}


def inventory(engine: Engine) -> dict[str, list[str]]:
    commands = {"containers": ("ps", "-aq", "--no-trunc"), "images": ("image", "ls", "-aq", "--no-trunc"),
                "volumes": ("volume", "ls", "-q"), "networks": ("network", "ls", "-q", "--no-trunc")}
    return {name: sorted(set(engine.text(*args).split())) for name, args in commands.items()}


def ensure_image(engine: Engine, repository: str, pin: Mapping[str, Any]) -> dict[str, Any]:
    """Use the exact cached image or pull its manifest digest once; verify config, platform and layers."""
    reference = f"{repository}@{pin['manifest']}"
    found = engine.call("image", "inspect", reference, check=False)
    pulled = found.returncode != 0
    if pulled:
        engine.call("image", "pull", "--platform", PLATFORM, reference, timeout=600)
    image = engine.inspect("image", "inspect", reference)
    require(image["Id"] == pin["config"], f"image_config:{repository}")
    require((image["Os"], image["Architecture"]) == ("linux", "amd64"), f"image_platform:{repository}")
    require(image["RootFS"]["Layers"] == list(pin["rootfs"]), f"image_rootfs:{repository}")
    return {"reference": reference, "manifest": pin["manifest"], "config": image["Id"],
            "rootfs": image["RootFS"]["Layers"], "architecture": image["Architecture"], "pulled": pulled}


class OwnedContainers:
    """Containers carrying one fresh run label; every exit path removes and proves absence."""

    def __init__(self, engine: Engine, scope: str) -> None:
        self.engine = engine
        self.label = f"cloe-w8-amd64-{scope}-{secrets.token_hex(12)}"
        self.created: list[str] = []

    def owned(self) -> set[str]:
        return set(self.engine.text("ps", "-aq", "--no-trunc", "--filter", f"label={LABEL_KEY}={self.label}").split())

    def create(self, *args: str, env: Mapping[str, str] | None = None) -> str:
        before = self.owned()
        identity = self.engine.call("create", "--pull", "never", "--platform", PLATFORM, "--label",
                                    f"{LABEL_KEY}={self.label}", *args, env=env).stdout.decode().strip()
        self.created.append(identity)
        require(self.owned() - before == {identity}, "create_identity")
        return identity

    def inspect(self, identity: str) -> dict[str, Any]:
        row = self.engine.inspect("container", "inspect", identity)
        require(row["Id"] == identity and row["Config"]["Labels"].get(LABEL_KEY) == self.label, "owned_identity")
        return row

    def remove_all(self) -> dict[str, tuple[bytes, bytes]]:
        logs: dict[str, tuple[bytes, bytes]] = {}
        leftover = self.owned()
        require(leftover <= set(self.created), "unattributed_owned_container")
        for identity in reversed(self.created):
            if identity not in leftover:
                continue
            self.inspect(identity)
            try:
                result = self.engine.call("logs", identity, timeout=60, check=False)
                logs[identity] = (result.stdout, result.stderr)
            finally:
                self.engine.call("rm", "-fv", identity)
        require(not self.owned(), "owned_container_remains")
        for identity in self.created:
            require(self.engine.call("container", "inspect", identity, check=False).returncode != 0,
                    "removed_container_inspectable")
        return logs


def require_elf_amd64(raw: bytes) -> None:
    require(raw[:6] == b"\x7fELF\x02\x01" and int.from_bytes(raw[18:20], "little") == ELF_AMD64, "donor_elf")


def _capture(argv: Sequence[str], destination: Path, limit: int, env: Mapping[str, str], timeout: float = 120) -> None:
    deadline = monotonic() + timeout
    with destination.open("xb") as output, selectors.DefaultSelector() as monitor:
        child = subprocess.Popen(list(argv), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=dict(env))
        assert child.stdout is not None
        monitor.register(child.stdout, selectors.EVENT_READ)
        remaining = limit
        try:
            while True:
                seconds = max(0.0, deadline - monotonic())
                require(seconds and monitor.select(seconds), "donor_copy_watchdog")
                chunk = os.read(child.stdout.fileno(), min(128 * 1024, remaining + 1))
                if not chunk:
                    break
                require(len(chunk) <= remaining, "donor_copy_bytes")
                output.write(chunk)
                remaining -= len(chunk)
            require(child.wait(timeout=max(0.0, deadline - monotonic())) == 0, "donor_copy_failed")
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
            child.stdout.close()


def _unpack(archive: Path, destination: Path, limit: int) -> None:
    with tarfile.open(archive, mode="r:") as stream:
        members = stream.getmembers()
        require(len(members) <= 40000 and sum(member.size for member in members) <= limit, "donor_archive_census")
        for member in members:
            path = PurePosixPath(member.name)
            require(not path.is_absolute() and ".." not in path.parts, "donor_archive_path")
            require(member.isfile() or member.isdir() or member.issym() or member.islnk(), "donor_archive_type")
            if member.issym() or member.islnk():
                require(not PurePosixPath(member.linkname).is_absolute(), "donor_archive_link")
        stream.extractall(destination, filter="data")


def _members(root: Path) -> dict[str, Any]:
    total, rows = 0, {}
    for path in sorted(root.rglob("*")):
        key = path.relative_to(root).as_posix()
        mode = path.lstat().st_mode
        if stat.S_ISREG(mode):
            data = path.read_bytes()
            total += len(data)
            if data.startswith(b"\x7fELF"):
                require_elf_amd64(data)
            rows[key] = {"bytes": len(data), "mode": stat.S_IMODE(mode), "sha256": _sha(data)}
        elif stat.S_ISLNK(mode):
            require(path.resolve().is_relative_to(root.resolve()), "donor_link_escape")
            rows[key] = {"symlink": str(path.readlink())}
    return {"regular_bytes": total, "members": rows, "members_sha256": _sha(json.dumps(rows, sort_keys=True).encode())}


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def project_donors(engine: Engine, images: Mapping[str, Mapping[str, Any]], owned_path: Path) -> dict[str, Any]:
    """Copy CPython 3.12 ``/usr/local`` and PostgreSQL 16 client tools out of never-started donors."""
    require(owned_path.is_dir() and not any(owned_path.iterdir()), "donor_target")
    baseline = inventory(engine)

    @contextmanager
    def donor(role: str) -> Iterator[Callable[[str, Path, int], None]]:
        owner = OwnedContainers(engine, "donor-" + role)
        try:
            container = owner.create("--network", "none", "--read-only", images[role]["reference"])
            row = owner.inspect(container)
            require(row["Image"] == images[role]["config"] and row["State"]["Status"] == "created"
                    and row["HostConfig"]["NetworkMode"] == "none" and row["HostConfig"]["ReadonlyRootfs"],
                    "donor_state")

            def extract(source: str, target: Path, limit: int) -> None:
                pending = owned_path / "pending.tar"
                try:
                    _capture([*engine.base, "cp", f"{container}:{source}", "-"], pending, limit, engine.env)
                    _unpack(pending, target, limit)
                finally:
                    pending.unlink(missing_ok=True)
            yield extract
        finally:
            owner.remove_all()

    python, postgres = owned_path / "python312", owned_path / "postgres16"
    python.mkdir(mode=0o755)
    postgres.mkdir(mode=0o755)
    with donor("python312") as extract:
        extract("/usr/local/.", python, PYTHON_BYTES)
    with donor("postgres") as extract:
        for name in POSTGRES_TOOLS:
            extract(f"/usr/lib/postgresql/16/bin/{name}", postgres, POSTGRES_BYTES)
    for path in (python / "bin/python3.12", *(postgres / name for name in POSTGRES_TOOLS)):
        require(path.is_file() and not path.is_symlink(), "donor_payload_missing")
        require_elf_amd64(path.read_bytes())
    require((python / "lib/python3.12/os.py").is_file(), "donor_python_stdlib")
    require({path.name for path in postgres.iterdir()} == set(POSTGRES_TOOLS), "donor_postgres_census")
    require(inventory(engine) == baseline, "donor_inventory_drift")
    return {"image_executions": 0, "docker_cleanup": True,
            "toolchain": {"python312": _members(python), "postgres16": _members(postgres)}}
