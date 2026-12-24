"""Shared checks and private writes for building W5 role, owner and publisher capsules from the candidate checkout.

The rank renderer keeps its own reviewed copies of these helpers; the grade renderer, the owner and publisher
builders and the input projection share these. Every check raises ``ValueError`` through ``require_match``.
"""

from hashlib import sha256
import os
from pathlib import Path
import re

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import strict_json
from retrieval_w5_matched_inputs import require_match
from w5_role_source_bootstrap import MEMBER_LIMIT

MAP = "tools/w5_role_sources/source-map-v1.json"
_HEX = re.compile(r"[0-9a-f]{64}")
_MAX_MAP = 1024 * 1024


def sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def bare_hex(value: object, code: str) -> str:
    """A bare lowercase sha256 hex digest, or refuse with ``code``."""
    require_match(type(value) is str and _HEX.fullmatch(value) is not None, code)
    return str(value)


def write_private(path: Path, raw: bytes) -> None:
    """Create one new file (0600) and any missing parents (0700); never replace or follow a link."""
    for parent in reversed(path.parents):
        if not parent.exists():
            parent.mkdir(mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)


def require_new_output(output: object, code: str) -> Path:
    """An absolute, not yet existing output whose parent is canonical."""
    if (isinstance(output, Path) and output.is_absolute() and not output.is_symlink()
            and not output.exists() and output.parent.resolve(strict=True) == output.parent):
        return output
    require_match(False, code)
    raise AssertionError("unreachable: require_match refuses")


def role_census(map_raw: bytes, expected_map_sha256: str, role: str, code: str) -> tuple[dict, str]:
    """The map's census rows and manifest pin for one role, from the map bytes the caller was given."""
    require_match(type(map_raw) is bytes and sha(map_raw) == bare_hex(expected_map_sha256, code), code)
    mapping = strict_json(map_raw, maximum_bytes=_MAX_MAP)
    require_match(type(mapping) is dict and type(mapping.get("roles")) is dict
                  and type(mapping.get("manifest_sha256")) is dict and type(mapping["roles"].get(role)) is dict, code)
    rows = mapping["roles"][role]
    require_match(all(type(row) is dict and type(row.get("sha256")) is str for row in rows.values()), code)
    return rows, bare_hex(mapping["manifest_sha256"].get(role), code)


def installed_members(rows: dict, installed: Path, code: str) -> dict[str, bytes]:
    """Every release-wheel ``installed/`` member of a census, read from the installed tree against its pin."""
    members = {}
    for member, row in sorted(rows.items()):
        if row.get("artifact_source") == "release_wheel":
            require_match(member.startswith("installed/"), code)
            members[member] = read_member(installed, member.removeprefix("installed/"), max_bytes=MEMBER_LIMIT,
                                          expected_sha256="sha256:" + bare_hex(row["sha256"], code))
    return members
