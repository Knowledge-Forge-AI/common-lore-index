"""Verify one raw hosted supply artifact before any runner provisioning."""

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
import stat
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
import zlib

MAX_KIT_BYTES = 16 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_ARCHIVE_BYTES = MAX_KIT_BYTES + MAX_MANIFEST_BYTES + 128 * 1024
MEMBERS = {"server-kit.tar.gz": MAX_KIT_BYTES, "wheel-payload.json": MAX_MANIFEST_BYTES}
ID = re.compile("[1-9][0-9]{0,19}")
REPOSITORY = re.compile("[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+")
DIGEST = re.compile("[a-f0-9]{64}")


@dataclass(frozen=True, slots=True)
class SupplyArtifact:
    repository: str
    run_id: str
    artifact_id: str
    archive_sha256: str
    kit_sha256: str
    payload_sha256: str


@dataclass(frozen=True, slots=True)
class ObservedArtifact:
    """Metadata from the trusted caller's GitHub repository artifact lookup."""

    repository: str
    run_id: str
    artifact_id: str
    archive_digest: str
    expired: bool


def _verify(approved: SupplyArtifact, observed: ObservedArtifact, raw: bytes) -> dict[str, bytes]:
    if (not REPOSITORY.fullmatch(approved.repository) or not ID.fullmatch(approved.run_id)
            or not ID.fullmatch(approved.artifact_id) or not all(DIGEST.fullmatch(value) for value in (
                approved.archive_sha256, approved.kit_sha256, approved.payload_sha256,
            ))):
        raise ValueError("installed_supply_authority")
    if (observed.repository, observed.run_id, observed.artifact_id, observed.archive_digest) != (
        approved.repository, approved.run_id, approved.artifact_id, f"sha256:{approved.archive_sha256}",
    ) or observed.expired is not False:
        raise ValueError("installed_supply_origin")
    if not 0 < len(raw) <= MAX_ARCHIVE_BYTES or sha256(raw).hexdigest() != approved.archive_sha256:
        raise ValueError("installed_supply_archive_digest")
    selected = {}
    try:
        with ZipFile(BytesIO(raw)) as archive:
            files = archive.infolist()
            if len(files) != len(MEMBERS) or {member.filename for member in files} != MEMBERS.keys():
                raise ValueError("installed_supply_member_census")
            for member in files:
                kind = stat.S_IFMT(member.external_attr >> 16)
                if (member.is_dir() or member.flag_bits & 1 or kind not in (0, stat.S_IFREG)
                        or member.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                        or not 0 < member.file_size <= MEMBERS[member.filename]):
                    raise ValueError("installed_supply_member_shape")
                with archive.open(member) as source:
                    data = source.read(member.file_size + 1)
                if len(data) != member.file_size:
                    raise ValueError("installed_supply_member_size")
                selected[member.filename] = data
    except (BadZipFile, RuntimeError, OSError, NotImplementedError, zlib.error):
        raise ValueError("installed_supply_archive_invalid") from None
    if (sha256(selected["server-kit.tar.gz"]).hexdigest() != approved.kit_sha256
            or sha256(selected["wheel-payload.json"]).hexdigest() != approved.payload_sha256):
        raise ValueError("installed_supply_content_digest")
    return selected


def stage_supply(
    approved: SupplyArtifact, observed: ObservedArtifact, archive: Path, destination: Path,
) -> None:
    """Write the two admitted files only after validating the complete ZIP."""
    if (not all(path.is_absolute() and path.resolve() == path for path in (archive, destination))
            or not archive.is_file() or not destination.parent.is_dir()):
        raise ValueError("installed_supply_path")
    with archive.open("rb") as source:
        content = source.read(MAX_ARCHIVE_BYTES + 1)
    selected = _verify(approved, observed, content)
    destination.mkdir(mode=0o700, exist_ok=False)
    for name, data in selected.items():
        descriptor = os.open(destination / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
