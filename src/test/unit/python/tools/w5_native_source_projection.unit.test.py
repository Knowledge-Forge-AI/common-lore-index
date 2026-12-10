"""Prove the W5 role-source map reader accepts only exact pinned census bytes."""

import json
from hashlib import sha256
from pathlib import Path

import pytest

from retrieval_supplement_primitives import canonical_bytes
from w5_native_source_projection import artifact_source, project_role_source, safe_member, tracked_origins

_ROLES = ("grade", "model", "owner", "rank")
_RUNTIME = b"RUNTIME = 'generated rank runtime'\n"
_SUPPORT = b"SUPPORT = 'generated owner support'\n"


def _row(origin: str, raw: bytes) -> dict[str, str]:
    return {"sha256": sha256(raw).hexdigest(), "tracked_origin": origin}


def _manifest(role: str, entries: dict[str, dict[str, str]]) -> bytes:
    prefix = "" if role == "owner" else "sha256:"
    return canonical_bytes({member: prefix + row["sha256"] for member, row in entries.items()})


def _census(root: Path) -> dict[str, dict[str, dict[str, str]]]:
    (root / "tools").mkdir()
    (root / "tools/generated_runtime.py").write_bytes(_RUNTIME)
    support = root / "src/test/support/python/generated_support"
    support.mkdir(parents=True)
    (support / "owned.py").write_bytes(_SUPPORT)
    runtime = _row("tools/generated_runtime.py", _RUNTIME)
    installed = {"artifact_source": "release_wheel", "sha256": "1" * 64}
    return {
        "rank": {"entry/rank.py": {"artifact_source": "rendered_entry", "sha256": "2" * 64},
                 "installed/generated.py": installed, "tools/generated_runtime.py": runtime},
        "grade": {"entry/grade.py": {"artifact_source": "rendered_entry", "sha256": "3" * 64},
                  "tools/generated_runtime.py": runtime},
        "owner": {"installed/generated.py": installed, "tools/generated_runtime.py": runtime,
                  "support/generated_support/owned.py": _row("src/test/support/python/generated_support/owned.py", _SUPPORT)},
        "model": {"generated_runtime.py": runtime},
    }


def _map(roles: dict[str, dict[str, dict[str, str]]]) -> bytes:
    pins = {role: sha256(_manifest(role, roles[role])).hexdigest() for role in roles}
    value = {"base_head": "0" * 40, "manifest_sha256": pins, "roles": roles, "schema": "cloe-w5-role-source-map-v1"}
    return json.dumps(value, indent=2, sort_keys=True).encode() + b"\n"


def _project(root: Path, mapping: bytes, role: str, manifest: bytes | None = None) -> dict[str, bytes]:
    roles = json.loads(mapping)["roles"]
    manifest = _manifest(role, roles[role]) if manifest is None else manifest
    return project_role_source(
        root, mapping, expected_map_sha256=sha256(mapping).hexdigest(), role=role,
        manifest_bytes=manifest, expected_manifest_sha256=sha256(manifest).hexdigest(),
    )


@pytest.mark.parametrize("role", _ROLES)
def test_every_role_reads_exactly_its_pinned_tracked_members(tmp_path: Path, role: str) -> None:
    roles = _census(tmp_path)
    result = _project(tmp_path, _map(roles), role)
    expected = {member for member, row in roles[role].items() if "tracked_origin" in row}
    assert set(result) == expected
    assert all(raw in (_RUNTIME, _SUPPORT) for raw in result.values())


@pytest.mark.parametrize("role", ("rank", "owner"))
def test_drifted_member_bytes_refuse_with_a_member_digest_mismatch(tmp_path: Path, role: str) -> None:
    mapping = _map(_census(tmp_path))
    (tmp_path / "tools/generated_runtime.py").write_bytes(_RUNTIME + b"# drift\n")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        _project(tmp_path, mapping, role)


def test_manifest_census_and_identity_must_match_the_map(tmp_path: Path) -> None:
    roles = _census(tmp_path)
    mapping = _map(roles)
    fewer = canonical_bytes({"entry/rank.py": "sha256:" + "2" * 64})
    with pytest.raises(ValueError, match="w5_source_projection_census"):
        _project(tmp_path, mapping, "rank", fewer)
    with pytest.raises(ValueError, match="w5_source_projection_input_identity"):
        project_role_source(tmp_path, mapping, expected_map_sha256="0" * 64, role="rank",
                            manifest_bytes=_manifest("rank", roles["rank"]),
                            expected_manifest_sha256=json.loads(mapping)["manifest_sha256"]["rank"])
    with pytest.raises(ValueError, match="w5_source_projection_role"):
        _project(tmp_path, mapping, "supervisor", _manifest("rank", roles["rank"]))


def test_member_census_must_equal_the_supplied_manifest(tmp_path: Path) -> None:
    roles = _census(tmp_path)
    extra = dict(roles["grade"]) | {"tools/unlisted.py": _row("tools/unlisted.py", b"")}
    manifest = _manifest("grade", extra)
    roles["grade"] = extra
    mapping = _map(roles)
    del roles["grade"]["tools/unlisted.py"]
    altered = json.loads(mapping)
    altered["roles"]["grade"] = roles["grade"]
    raw = json.dumps(altered, indent=2, sort_keys=True).encode() + b"\n"
    with pytest.raises(ValueError, match="w5_source_projection_member_census"):
        _project(tmp_path, raw, "grade", manifest)


@pytest.mark.parametrize("fault", ("foreign_origin", "artifact_for_tracked", "foreign_artifact"))
def test_origins_and_artifact_sources_are_role_scoped(tmp_path: Path, fault: str) -> None:
    roles = _census(tmp_path)
    code = "w5_source_projection_role_origin"
    if fault == "foreign_origin":
        roles["grade"]["tools/generated_runtime.py"] = _row("tools/w5_role_sources/rank/generated_runtime.py", _RUNTIME)
    elif fault == "artifact_for_tracked":
        roles["grade"]["tools/generated_runtime.py"] = {"artifact_source": "release_wheel", "sha256": "4" * 64}
    else:
        roles["grade"]["entry/grade.py"] = {"artifact_source": "release_wheel", "sha256": "3" * 64}
        code = "w5_source_projection_artifact"
    with pytest.raises(ValueError, match=code):
        _project(tmp_path, _map(roles), "grade")


def test_origin_and_artifact_policies_are_closed() -> None:
    assert tracked_origins("model", "generated.py") == {"tools/generated.py"}
    assert tracked_origins("model", "nested/generated.py") == set()
    assert tracked_origins("owner", "support/package/module.py") == {"src/test/support/python/package/module.py"}
    assert tracked_origins("owner", "support/../escape.py") == set()
    assert tracked_origins("owner", "resources/rdbms/changelog.yaml") == set()
    assert tracked_origins("grade", "tools/generated.py") == {
        "tools/generated.py", "tools/w5_role_sources/grade/generated.py", "tools/w5_role_sources/guest/generated.py",
    }
    assert tracked_origins("owner", "tools/generated.py") == {"tools/generated.py", "tools/w5_role_sources/owner/generated.py"}
    assert artifact_source("rank", "entry/rank.py") == "rendered_entry"
    assert artifact_source("owner", "entry/rank.py") is None
    assert artifact_source("model", "installed/generated.py") is None
    assert not safe_member("tools/../generated.py") and not safe_member("tools\\generated.py")
