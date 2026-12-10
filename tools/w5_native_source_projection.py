"""Read the reviewed repository files for exactly one W5 runtime role."""

from hashlib import sha256
from pathlib import Path
import re

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import strict_json
from retrieval_w5_matched_inputs import digest_value, require_match

_PYTHON = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\.py")
_ROLE_NAMES = {"rank", "grade", "owner", "model"}
_MODEL_PIN_FILE = "tools/retrieval_semantic_generator_pins.json"
_RDBMS = "src/main/resources/rdbms/"
_RDBMS_SUFFIXES = (".sql", ".yaml")
_MAX_MODULE = 1024 * 1024
_MAX_CENSUS = 1024 * 1024


def tracked_origins(role: str, member: str) -> set[str]:
    if role == "model":
        return {"tools/" + member} if _PYTHON.fullmatch(member) or "tools/" + member == _MODEL_PIN_FILE else set()
    if role == "owner" and member.startswith("support/"):
        relative = member.removeprefix("support/")
        return {"src/test/support/python/" + relative} if safe_member(relative) and relative.endswith(".py") else set()
    if role == "owner" and member.startswith("resources/rdbms/"):
        # The owner capsule carries the Liquibase changelog tree; its bytes are the tracked resource files.
        relative = member.removeprefix("resources/rdbms/")
        return {_RDBMS + relative} if safe_member(relative) and relative.endswith(_RDBMS_SUFFIXES) else set()
    if member == _MODEL_PIN_FILE and role in {"rank", "owner"}:
        return {member}
    if not member.startswith("tools/") or not _PYTHON.fullmatch(member.removeprefix("tools/")):
        return set()
    filename = member.removeprefix("tools/")
    allowed = {member, f"tools/w5_role_sources/{role}/{filename}"}
    if role in {"rank", "grade"}:
        allowed.add(f"tools/w5_role_sources/guest/{filename}")
    return allowed


def safe_member(member: str) -> bool:
    return type(member) is str and not any(part in {"", ".", ".."} for part in member.split("/")) and not any(
        ord(c) < 32 or c in r"\:" for c in member
    )


def artifact_source(role: str, member: str) -> str | None:
    if role == "model":
        return None
    if member.startswith("installed/"):
        return "release_wheel"
    if role in {"rank", "grade"} and member == f"entry/{role}.py":
        return "rendered_entry"
    return None


def project_role_source(
    root: Path,
    mapping_bytes: bytes,
    *,
    expected_map_sha256: str,
    role: str,
    manifest_bytes: bytes,
    expected_manifest_sha256: str,
) -> dict[str, bytes]:
    """Verify the complete role census and read its pinned tracked input bytes."""
    require_match(type(role) is str and role in _ROLE_NAMES, "w5_source_projection_role")
    manifest_digest = digest_value(expected_manifest_sha256)
    require_match(sha256(mapping_bytes).hexdigest() == digest_value(expected_map_sha256)
                  and sha256(manifest_bytes).hexdigest() == manifest_digest, "w5_source_projection_input_identity")
    mapping = strict_json(mapping_bytes, maximum_bytes=_MAX_CENSUS)
    manifest = strict_json(manifest_bytes, maximum_bytes=_MAX_CENSUS)
    require_match(type(mapping) is dict and type(manifest) is dict
                  and set(mapping) == {"schema", "base_head", "roles", "manifest_sha256"}
                  and mapping.get("schema") == "cloe-w5-role-source-map-v1", "w5_source_projection_map")
    roles, manifest_pins = mapping["roles"], mapping["manifest_sha256"]
    require_match(type(roles) is dict and type(manifest_pins) is dict and set(roles) == set(manifest_pins) == _ROLE_NAMES
                  and manifest_pins[role] == manifest_digest and type(roles[role]) is dict,
                  "w5_source_projection_census")
    entries = roles[role]
    require_match(set(entries) == set(manifest) and bool(entries), "w5_source_projection_member_census")
    result = {}
    for member, row in sorted(entries.items()):
        require_match(safe_member(member) and type(row) is dict and "sha256" in row, "w5_source_projection_entry")
        pin = digest_value(row["sha256"])
        require_match(manifest[member] in (pin, "sha256:" + pin), "w5_source_projection_member_identity")
        origins = tracked_origins(role, member)
        if origins:
            require_match(set(row) == {"tracked_origin", "sha256"} and type(row["tracked_origin"]) is str
                          and row["tracked_origin"] in origins, "w5_source_projection_role_origin")
            result[member] = read_member(root, row["tracked_origin"], max_bytes=_MAX_MODULE, expected_sha256="sha256:" + pin)
        else:
            artifact = artifact_source(role, member)
            require_match(artifact is not None and set(row) == {"artifact_source", "sha256"}
                          and row["artifact_source"] == artifact, "w5_source_projection_artifact")
    require_match(bool(result), "w5_source_projection_empty")
    return result
