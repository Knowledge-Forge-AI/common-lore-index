"""Verify and load the two pinned ARM64 archives in the rehearsal daemon."""

from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import stat
import subprocess


SOCKET = Path("/run/w5-supervisor/docker.sock")
DATA_ROOT = "/var/lib/docker"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class ArchivePin:
    path: Path
    size: int
    archive_digest: str
    image_id: str
    layers: tuple[str, ...]

    def validate(self):
        if (not self.path.is_absolute() or type(self.size) is not int or self.size <= 0
                or not DIGEST.fullmatch(self.archive_digest) or not DIGEST.fullmatch(self.image_id)
                or not self.layers or any(not DIGEST.fullmatch(layer) for layer in self.layers)):
            raise ValueError("invalid runtime archive pin")


def open_verified_archive(stack, pin, *, readonly):
    """Bind validation and engine input to the same open file."""
    descriptor = os.open(pin.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    stream = stack.enter_context(os.fdopen(descriptor, "rb"))
    info = os.fstat(stream.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_size != pin.size:
        raise ValueError("runtime archive size or type mismatch")
    if readonly and not os.fstatvfs(stream.fileno()).f_flag & os.ST_RDONLY:
        raise ValueError("runtime archive mount is writable")
    if "sha256:" + file_digest(stream, "sha256").hexdigest() != pin.archive_digest:
        raise ValueError("runtime archive digest mismatch")
    stream.seek(0)
    return stream


def image_census(invoke):
    rows = invoke("image", "ls", "--all", "--quiet", "--no-trunc").decode("ascii").splitlines()
    if any(not DIGEST.fullmatch(row) for row in rows):
        raise ValueError("unrecognized rehearsal image inventory")
    return set(rows)


def verify_loaded_image(invoke, pin):
    rows = json.loads(invoke("image", "inspect", pin.image_id))
    if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
        raise ValueError("unexpected rehearsal image inspection")
    image = rows[0]
    if (image.get("Id") != pin.image_id or image.get("Os") != "linux"
            or image.get("Architecture") != "arm64"
            or image.get("RootFS", {}).get("Layers") != list(pin.layers)):
        raise ValueError("rehearsal image identity mismatch")


def load_verified_pair(invoke, *, sdk: ArchivePin, postgres: ArchivePin, readonly=True):
    """Refuse before any load if either archive or the starting census fails."""
    pins = sdk, postgres
    for pin in pins:
        pin.validate()
    if sdk.path == postgres.path or sdk.image_id == postgres.image_id:
        raise ValueError("rehearsal archives must be distinct")
    if (invoke("info", "--format", "{{.DockerRootDir}}").strip() != DATA_ROOT.encode()
            or image_census(invoke)):
        raise ValueError("rehearsal daemon root or initial inventory mismatch")
    with ExitStack() as stack:
        streams = [open_verified_archive(stack, pin, readonly=readonly) for pin in pins]
        for pin, stream in zip(pins, streams, strict=True):
            invoke("image", "load", "--quiet", "--platform", "linux/arm64", stdin=stream, timeout=300)
            verify_loaded_image(invoke, pin)
    if image_census(invoke) != {pin.image_id for pin in pins}:
        raise ValueError("rehearsal daemon final inventory mismatch")
    for pin in pins:
        verify_loaded_image(invoke, pin)
    return {role: pin.image_id for role, pin in zip(("sdk", "postgres"), pins, strict=True)}


def load_native_pair(*, docker: Path, sdk: ArchivePin, postgres: ArchivePin):
    """Use only the inner daemon inside the already-owned supervisor."""
    if (not docker.is_absolute() or not stat.S_ISSOCK(SOCKET.lstat().st_mode)
            or os.path.lexists("/var/run/docker.sock")):
        raise ValueError("rehearsal engine socket boundary mismatch")

    def invoke(*args, stdin=None, timeout=20):
        return subprocess.run(
            (docker, "--host", f"unix://{SOCKET}", *args), stdin=stdin, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, check=True, timeout=timeout,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/var/empty"},
        ).stdout

    return load_verified_pair(invoke, sdk=sdk, postgres=postgres)
