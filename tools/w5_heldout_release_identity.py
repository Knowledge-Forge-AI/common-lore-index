"""Verify the PostgreSQL runtime archive and the release wheel directly against the envelope (CALLER6, finding c).

Before this, ``oci_archive`` and ``release_wheel`` reached the run only through the role runtime receipts. Now:

- ``verify_runtime_archive`` (run by the operational provisioner before the primary slot is spent) stream-hashes
  the record's ``archive_path`` and requires the envelope's ``oci_archive`` pin. ``oci_archive`` is the PostgreSQL
  runtime archive (a ``docker save`` tar). Its ``manifest.json`` config must hash to the owner plan's ``image``
  (the image ID the disposable database container is created from and later inspected against), be linux/arm64,
  and carry the image's ``diff_ids``; the account and environment ``archive_process_identity`` derives from it must
  equal the plan's ``postgres_uid`` and ``environment``; and ``docker image inspect`` of the plan's image must
  report that ID, platform and exactly those layers (``verify_loaded_image``). The existing container check
  (``Image`` equal to the plan's image) then ties the running database to these archive bytes.
- ``read_release_wheel`` reads the record's ``wheel_path`` once (bounded), requires the envelope's
  ``release_wheel`` pin and the wheel's own RECORD binding (as ``rc010_w6_wheel_payload_identity`` checks it), and
  maps each payload member to its installed path: ``<name>.data/data/X`` to ``installed/X``, every other member
  to ``installed/<member>``; any other ``.data`` scheme refuses.
- ``require_installed_members`` requires every ``installed/`` member of a role source manifest to be a wheel
  payload member with an equal digest. The one exception is the installed ``dist-info/RECORD``, which installers
  may rewrite: it must equal the wheel's RECORD, or be row-consistent: every row naming a manifest member (after
  stripping leading ``../`` segments) carries that member's wheel digest and size, and every other ``installed/``
  member of the manifest is named. Rows for paths outside the capsule are ignored.

Every refusal raises ``ValueError`` through ``require_match`` with its own ``w5_heldout_release_*`` code.
Cohort-neutral: no test support and no qualification module is imported.
"""

import base64
from collections.abc import Callable, Mapping
import csv
from dataclasses import dataclass
from hashlib import file_digest, sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
import tarfile
from types import MappingProxyType
from zipfile import BadZipFile, ZipFile

from retrieval_supplement_primitives import strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_generated_runtime_archive_load import ArchivePin, verify_loaded_image
from w5_heldout_native_owner import HeldOutDatabasePlan
from w5_postgres_archive_identity import archive_process_identity

DISTRIBUTION = "common_lore_index-0.1.0"
DIST_INFO = DISTRIBUTION + ".dist-info"
DATA = DISTRIBUTION + ".data"
WHEEL_RECORD = DIST_INFO + "/RECORD"
INSTALLED_RECORD = "installed/" + WHEEL_RECORD
_TOP = frozenset({"common_lore_index", DATA, DIST_INFO})
_MAX_WHEEL = 8 * 1024 * 1024
_MAX_UNCOMPRESSED = 32 * 1024 * 1024
_MAX_MEMBER = 6 * 1024 * 1024
_MAX_MANIFEST = 1024 * 1024
_MAX_METADATA = 1024 * 1024


def _bare(pin: str, code: str) -> str:
    require_match(type(pin) is str, code)
    try:
        return digest_value(pin.removeprefix("sha256:"))
    except ValueError:
        require_match(False, code)
        raise AssertionError("unreachable") from None


def open_release_file(path: Path, code: str):
    """An absolute regular file, opened without following a link, writable by its owner only."""
    require_match(isinstance(path, Path) and path.is_absolute(), code)
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        require_match(False, code)
        raise AssertionError("unreachable") from None
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022:
        os.close(descriptor)
        require_match(False, code)
    return os.fdopen(descriptor, "rb")


# PostgreSQL runtime archive ------------------------------------------------------------------------------------

def _tar_member(archive: tarfile.TarFile, name: str) -> bytes:
    item = archive.getmember(name)
    require_match(item.isfile() and 0 < item.size <= _MAX_METADATA, "w5_heldout_release_archive_config")
    source = archive.extractfile(item)
    require_match(source is not None, "w5_heldout_release_archive_config")
    assert source is not None
    with source:
        return source.read(_MAX_METADATA + 1)


def _image_config(stream, image: str) -> tuple[str, ...]:
    """The archive's image config must be the plan's image ID, linux/arm64; return its ``diff_ids``."""
    try:
        with tarfile.open(fileobj=stream, mode="r:") as archive:
            manifest = json.loads(_tar_member(archive, "manifest.json"))
            require_match(type(manifest) is list and len(manifest) == 1 and type(manifest[0]) is dict,
                          "w5_heldout_release_archive_config")
            raw = _tar_member(archive, manifest[0]["Config"])
            layers = manifest[0]["Layers"]
    except (KeyError, TypeError, OSError, tarfile.TarError, json.JSONDecodeError, UnicodeDecodeError):
        require_match(False, "w5_heldout_release_archive_config")
        raise AssertionError("unreachable") from None
    require_match("sha256:" + sha256(raw).hexdigest() == image, "w5_heldout_release_archive_config")
    try:
        config = json.loads(raw)
        platform = (config["os"], config["architecture"])
        diff_ids = config["rootfs"]["diff_ids"]
    except (KeyError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        require_match(False, "w5_heldout_release_archive_config")
        raise AssertionError("unreachable") from None
    require_match(platform == ("linux", "arm64") and type(diff_ids) is list and bool(diff_ids)
                  and type(layers) is list and len(layers) == len(diff_ids)
                  and all(type(layer) is str for layer in diff_ids), "w5_heldout_release_archive_config")
    return tuple(diff_ids)


def verify_runtime_archive(path: Path, oci_archive: str, plan: HeldOutDatabasePlan,
                           inspect_image: Callable[[str], bytes]) -> None:
    """The archive in use is the pinned one: bytes, image config, process identity and the loaded image."""
    require_match(type(plan) is HeldOutDatabasePlan and callable(inspect_image), "w5_heldout_release_archive_scope")
    pin = _bare(oci_archive, "w5_heldout_release_archive_digest")
    with open_release_file(path, "w5_heldout_release_archive_path") as stream:
        require_match(file_digest(stream, "sha256").hexdigest() == pin, "w5_heldout_release_archive_digest")
        stream.seek(0)
        layers = _image_config(stream, plan.image)
        stream.seek(0)
        try:
            uid, environment = archive_process_identity(stream, config_sha256=plan.image, layers=layers)
        except (KeyError, TypeError, ValueError, OSError, tarfile.TarError):
            require_match(False, "w5_heldout_release_archive_process")
            raise AssertionError("unreachable") from None
        size = os.fstat(stream.fileno()).st_size
    require_match((uid, environment) == (plan.postgres_uid, tuple(plan.environment)),
                  "w5_heldout_release_archive_process")

    def invoke(*args: str) -> bytes:
        require_match(args[:2] == ("image", "inspect") and len(args) == 3, "w5_heldout_release_archive_loaded")
        return inspect_image(args[2])

    try:
        verify_loaded_image(invoke, ArchivePin(path, size, "sha256:" + pin, plan.image, layers))
    except (ValueError, TypeError, json.JSONDecodeError, subprocess.SubprocessError):
        require_match(False, "w5_heldout_release_archive_loaded")


def bind_image_inspection(docker: Path, socket: Path, *, run=subprocess.run, timeout: int = 35
                          ) -> Callable[[str], bytes]:
    """``docker image inspect <id>`` on the given daemon socket, bounded; returns stdout bytes."""
    require_match(isinstance(docker, Path) and docker.is_absolute() and isinstance(socket, Path)
                  and socket.is_absolute(), "w5_heldout_release_archive_scope")

    def inspect(image: str) -> bytes:
        require_match(type(image) is str and image.startswith("sha256:")
                      and digest_value(image.removeprefix("sha256:")) == image.removeprefix("sha256:"),
                      "w5_heldout_release_archive_loaded")
        result = run((str(docker), "--host", f"unix://{socket}", "image", "inspect", image),
                     stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=False,
                     env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/var/empty"})
        require_match(result.returncode == 0 and len(result.stdout) <= _MAX_METADATA,
                      "w5_heldout_release_archive_loaded")
        return result.stdout

    return inspect


# Release wheel -------------------------------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class WheelPayload:
    """Installed path to ``(sha256, size)`` for every wheel payload member, and the wheel's own RECORD digest."""

    installed: Mapping[str, tuple[str, int]]
    record_sha256: str


def _installed_path(name: str) -> str:
    parts = PurePosixPath(name).parts
    if parts[0] != DATA:
        return "installed/" + name
    require_match(len(parts) > 2 and parts[1] == "data", "w5_heldout_release_wheel_scheme")
    return "installed/" + PurePosixPath(*parts[2:]).as_posix()


def read_release_wheel(path: Path, release_wheel: str) -> WheelPayload:
    """Read the wheel once, require its pin and its RECORD binding, and map its payload to installed paths."""
    pin = _bare(release_wheel, "w5_heldout_release_wheel_digest")
    with open_release_file(path, "w5_heldout_release_wheel_path") as stream:
        raw = stream.read(_MAX_WHEEL + 1)
    require_match(len(raw) <= _MAX_WHEEL and sha256(raw).hexdigest() == pin, "w5_heldout_release_wheel_digest")
    payload: dict[str, tuple[str, int]] = {}
    try:
        with ZipFile(BytesIO(raw)) as archive:
            members = archive.infolist()
            names = {member.filename for member in members}
            require_match(0 < len(members) == len(names) <= 4096 and WHEEL_RECORD in names
                          and sum(member.file_size for member in members) <= _MAX_UNCOMPRESSED,
                          "w5_heldout_release_wheel_census")
            record_raw = b""
            for member in members:
                name, parts = member.filename, PurePosixPath(member.filename).parts
                require_match(not member.is_dir() and member.file_size <= _MAX_MEMBER and bool(parts)
                              and parts[0] in _TOP and "\\" not in name and not {"..", "."} & set(parts)
                              and PurePosixPath(name).as_posix() == name
                              and not stat.S_ISLNK(member.external_attr >> 16), "w5_heldout_release_wheel_member")
                data = archive.read(member)
                require_match(len(data) == member.file_size, "w5_heldout_release_wheel_member")
                if name == WHEEL_RECORD:
                    record_raw = data
                else:
                    payload[name] = (sha256(data).hexdigest(), len(data))
    except (BadZipFile, OSError, KeyError, RuntimeError, EOFError):
        require_match(False, "w5_heldout_release_wheel_census")
        raise AssertionError("unreachable") from None
    rows = _record_rows(record_raw, "w5_heldout_release_wheel_record")
    require_match({row[0] for row in rows} == names and len(rows) == len(names), "w5_heldout_release_wheel_record")
    for name, checksum, size in rows:
        if name == WHEEL_RECORD:
            require_match(not checksum and not size, "w5_heldout_release_wheel_record")
            continue
        digest, length = payload[name]
        require_match(checksum == _record_hash(digest) and size == str(length), "w5_heldout_release_wheel_record")
    installed: dict[str, tuple[str, int]] = {}
    for name, value in payload.items():
        target = _installed_path(name)
        require_match(target not in installed, "w5_heldout_release_wheel_scheme")
        installed[target] = value
    installed[INSTALLED_RECORD] = (sha256(record_raw).hexdigest(), len(record_raw))
    return WheelPayload(MappingProxyType(installed), sha256(record_raw).hexdigest())


def _record_hash(digest: str) -> str:
    return "sha256=" + base64.urlsafe_b64encode(bytes.fromhex(digest)).rstrip(b"=").decode("ascii")


def _record_rows(raw: bytes, code: str) -> list[list[str]]:
    try:
        rows = list(csv.reader(StringIO(raw.decode("utf-8"))))
    except (UnicodeDecodeError, csv.Error):
        require_match(False, code)
        raise AssertionError("unreachable") from None
    require_match(bool(rows) and all(len(row) == 3 for row in rows), code)
    return rows


def _record_consistent(raw: bytes, installed: Mapping[str, str], wheel: WheelPayload) -> None:
    """An installed RECORD that differs from the wheel's must still bind every installed member to its wheel bytes."""
    if sha256(raw).hexdigest() == wheel.record_sha256:
        return
    named = set()
    for path, checksum, size in _record_rows(raw, "w5_heldout_release_wheel_installed_record"):
        parts = list(PurePosixPath(path).parts)
        while parts[:1] == [".."]:
            parts.pop(0)
        member = "installed/" + PurePosixPath(*parts).as_posix() if parts else ""
        if member in installed and member != INSTALLED_RECORD:
            digest, length = wheel.installed[member]
            require_match(checksum == _record_hash(digest) and size == str(length),
                          "w5_heldout_release_wheel_installed_record")
            named.add(member)
    require_match(named == set(installed) - {INSTALLED_RECORD}, "w5_heldout_release_wheel_installed_record")


def require_installed_members(manifest: bytes, wheel: WheelPayload, read_installed: Callable[[str], bytes]) -> int:
    """Every ``installed/`` member of a role source manifest is the wheel's; return how many were checked."""
    require_match(type(wheel) is WheelPayload, "w5_heldout_release_wheel_installed")
    members = strict_json(manifest, maximum_bytes=_MAX_MANIFEST)
    require_match(type(members) is dict and all(type(value) is str for value in members.values()),
                  "w5_heldout_release_wheel_installed")
    installed = {name: str(value).removeprefix("sha256:") for name, value in members.items()
                 if name.startswith("installed/")}
    for name, digest in installed.items():
        require_match(name in wheel.installed, "w5_heldout_release_wheel_installed")
        if name != INSTALLED_RECORD:
            require_match(wheel.installed[name][0] == digest, "w5_heldout_release_wheel_installed")
    if INSTALLED_RECORD in installed:
        _record_consistent(read_installed(INSTALLED_RECORD), installed, wheel)
    return len(installed)
