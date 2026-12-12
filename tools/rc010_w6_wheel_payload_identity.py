"""Validate one portable CLOE wheel's payload independently of ZIP container metadata."""

import base64
import csv
import hashlib
from io import StringIO
import json
from pathlib import Path, PurePosixPath
import stat
from zipfile import ZipFile

WHEEL = "common_lore_index-0.1.0-py3-none-any.whl"
RECORD = "common_lore_index-0.1.0.dist-info/RECORD"
_MAX_ARCHIVE = 8 * 1024 * 1024
_MAX_UNCOMPRESSED = 32 * 1024 * 1024
_MAX_MEMBER = 6 * 1024 * 1024


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def payload(wheel: Path) -> dict[str, list[str | int]]:
    require(wheel.name == WHEEL and wheel.is_file() and not wheel.is_symlink()
            and wheel.stat().st_size <= _MAX_ARCHIVE, "wheel_identity:archive")
    with ZipFile(wheel) as archive:
        members = archive.infolist()
        names = {member.filename for member in members}
        require(0 < len(members) == len(names) <= 2048 and RECORD in names
                and sum(member.file_size for member in members) <= _MAX_UNCOMPRESSED,
                "wheel_identity:census")
        result: dict[str, list[str | int]] = {}
        for member in members:
            name = member.filename
            parts = PurePosixPath(name).parts
            mode = member.external_attr >> 16
            require(not member.is_dir() and member.file_size <= _MAX_MEMBER and bool(parts)
                    and parts[0] in {"common_lore_index", "common_lore_index-0.1.0.data", "common_lore_index-0.1.0.dist-info"}
                    and "\\" not in name and not {"..", "."}.intersection(parts)
                    and PurePosixPath(name).as_posix() == name and not stat.S_ISLNK(mode),
                    "wheel_identity:member")
            raw = archive.read(member)
            require(len(raw) == member.file_size, "wheel_identity:size")
            if name == RECORD:
                record = list(csv.reader(StringIO(raw.decode("utf-8"))))
            else:
                result[name] = [digest(raw), len(raw)]
        require(len(record) == len(names) and all(len(row) == 3 for row in record)
                and {row[0] for row in record} == names,
                "wheel_identity:record_census")
        for name, checksum, size in record:
            if name == RECORD:
                require(not checksum and not size, "wheel_identity:record_self")
                continue
            payload_hash, payload_size = result[name]
            encoded = base64.urlsafe_b64encode(bytes.fromhex(str(payload_hash))).rstrip(b"=").decode()
            require(checksum == "sha256=" + encoded and size == str(payload_size), "wheel_identity:record_binding")
    return result


def authenticate(wheel: Path, manifest: bytes, expected_digest: str, expected_tree: str) -> str:
    require(type(manifest) is bytes and 0 < len(manifest) <= 262144 and digest(manifest) == expected_digest,
            "wheel_identity:manifest_digest")
    checked = json.loads(manifest)
    require(canonical(checked) == manifest and set(checked) == {"schema", "tree", "members"}
            and checked["schema"] == "cloe-wheel-payload-identity-v1" and checked["tree"] == expected_tree,
            "wheel_identity:manifest_scope")
    require(checked["members"] == payload(wheel), "wheel_identity:payload_drift")
    return digest(wheel.read_bytes())
