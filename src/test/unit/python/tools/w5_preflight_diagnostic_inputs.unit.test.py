"""W5 recovery R5b3: the controller-written closed inputs, and the P and V source capsules (spec 5.1, G.10 R1, R5).

The controller writes only values it computed: P's stage input (with its own request digests for the measure stage,
plan-review finding F7), the verifier expectations and the removal report it compares. The capsule bootstrap verifies
the manifest pin, the archive and every member before importing from the archive only.
"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from w5_preflight_diagnostic_capsule import (
    ARCHIVE_MEMBER, BOOTSTRAP, MANIFEST_MEMBER, build_capsule, capsule_command, capsule_manifest_sha256,
    capsule_members, stage_capsule,
)
from w5_preflight_diagnostic_controller import GuestOwner, guest_root
from w5_preflight_diagnostic_inputs import (
    encode_measurement_input, encode_verifier_expectations, read_measurement_input, read_verifier_expectations,
    removal_record,
)

_REPO = Path(__file__).resolve().parents[5]
SCOPE_ID = "ptscope1:" + "e" * 64


def _stage_input(**changes: Any) -> dict[str, Any]:
    return dict(
        stage="requests", plan_sha256="1" * 64, attempt_ids={"document": "w5-diag-d", "query": "w5-diag-q"},
        artifact_profile_sha256="2" * 64,
        input_commitment={"cohort": "generated-cohort", "evaluation_sha256": "3" * 64, "frame_sha256": "4" * 64,
                          "cases_sha256": "5" * 64, "grading_sha256": "6" * 64},
        authority_sha256="7" * 64,
        publication={"recipe_sha256": "8" * 64, "sqlite_config_sha256": "9" * 64, "policy_sha256": "a" * 64,
                     "sqlite_route_sha256": "b" * 64},
        private_markers=["generated-marker"], privacy_scope_id=SCOPE_ID, request_sha256=None) | changes


def test_the_requests_stage_input_carries_no_request_digest() -> None:
    raw = encode_measurement_input(**_stage_input())
    assert read_measurement_input(raw)["request_sha256"] is None
    with pytest.raises(ValueError):
        encode_measurement_input(**_stage_input(request_sha256={"document": "c" * 64, "query": "d" * 64}))


def test_the_measure_stage_input_carries_the_controllers_two_digests() -> None:
    digests = {"document": "c" * 64, "query": "d" * 64}
    raw = encode_measurement_input(**_stage_input(stage="measure", request_sha256=digests))
    assert read_measurement_input(raw)["request_sha256"] == digests
    for wrong in (None, {"document": "c" * 64}, {"document": "C" * 64, "query": "d" * 64},
                  {"document": "sha256:" + "c" * 64, "query": "d" * 64}):
        with pytest.raises(ValueError):
            encode_measurement_input(**_stage_input(stage="measure", request_sha256=wrong))


def test_the_stage_input_is_closed() -> None:
    value = json.loads(encode_measurement_input(**_stage_input()))
    missing = {name: item for name, item in value.items() if name != "privacy_scope_id"}
    for changed in (value | {"extra": 1}, value | {"stage": "rank"}, value | {"private_markers": "x"}, missing):
        with pytest.raises(ValueError):
            read_measurement_input(json.dumps(changed, sort_keys=True, separators=(",", ":")).encode())


@pytest.mark.parametrize("stage", ["requests", "measure"])
def test_both_stages_carry_the_runs_privacy_scope_id(stage: str) -> None:
    """W5REC-R13: the controller's one per-run scope id is a required, closed field of both stage inputs."""
    digests = None if stage == "requests" else {"document": "c" * 64, "query": "d" * 64}
    raw = encode_measurement_input(**_stage_input(stage=stage, request_sha256=digests))
    assert read_measurement_input(raw)["privacy_scope_id"] == SCOPE_ID
    for wrong in ("ptscope1:" + "E" * 64, "ptscope2:" + "e" * 64, "ptscope1:" + "e" * 63, "ptscope1:" + "e" * 65,
                  "e" * 64, "ptscope1:" + "e" * 63 + "\n", None, 1):
        with pytest.raises(ValueError):
            encode_measurement_input(**_stage_input(stage=stage, request_sha256=digests, privacy_scope_id=wrong))


def _expectations(**changes: Any) -> dict[str, Any]:
    return dict(mode="query", attempt_id="w5-diag-q", request_sha256="sha256:" + "1" * 64,
                controller_admission_sha256="sha256:" + "2" * 64, artifact_profile_identity="sha256:" + "3" * 64,
                source_closure={"retrieval_evaluation_attempts.py": "sha256:" + "4" * 64}) | changes


def test_the_verifier_expectations_are_closed() -> None:
    raw = encode_verifier_expectations(**_expectations())
    assert read_verifier_expectations(raw)["mode"] == "query"
    change: dict[str, Any]
    for change in ({"mode": "grade"}, {"request_sha256": "1" * 64}, {"source_closure": {}},
                   {"source_closure": {"../escape.py": "sha256:" + "4" * 64}}):
        with pytest.raises(ValueError):
            encode_verifier_expectations(**_expectations(**change))


def test_the_removal_record_names_no_path() -> None:
    raw = removal_record(mode="document", attempt_id="w5-diag-d")
    assert b"w5-diag-d" not in raw and hashlib.sha256(b"w5-diag-d").hexdigest().encode() in raw


@pytest.mark.parametrize("kind", ["measurement", "verifier"])
def test_the_capsule_is_deterministic_and_pinned(kind: str) -> None:
    first = build_capsule(kind, capsule_members(_REPO, kind))
    assert first == build_capsule(kind, capsule_members(_REPO, kind))
    assert hashlib.sha256(first[1]).hexdigest() == capsule_manifest_sha256(_REPO, kind)
    manifest = json.loads(first[1])
    assert manifest["archive_sha256"] == hashlib.sha256(first[0]).hexdigest()


def _staged(tmp_path: Path, kind: str) -> tuple[Path, str]:
    base = tmp_path.resolve()
    root = guest_root(base, "source", GuestOwner(os.getuid(), os.getgid()))
    pin = capsule_manifest_sha256(_REPO, kind)
    stage_capsule(root, repo=_REPO, kind=kind, expected_manifest_sha256=pin, guest_uid=os.getuid(),
                  guest_gid=os.getgid())
    assert sorted(path.name for path in root.iterdir()) == sorted([ARCHIVE_MEMBER, MANIFEST_MEMBER])
    return root, pin


def test_staging_refuses_a_wrong_pin_or_an_occupied_root(tmp_path: Path) -> None:
    root, pin = _staged(tmp_path, "verifier")
    with pytest.raises(ValueError):
        stage_capsule(root, repo=_REPO, kind="verifier", expected_manifest_sha256=pin, guest_uid=os.getuid(),
                      guest_gid=os.getgid())
    other = guest_root(tmp_path.resolve(), "other", GuestOwner(os.getuid(), os.getgid()))
    with pytest.raises(ValueError):
        stage_capsule(other, repo=_REPO, kind="verifier", expected_manifest_sha256="0" * 64, guest_uid=os.getuid(),
                      guest_gid=os.getgid())


def _bootstrap(root: Path, pin: str, *arguments: str) -> subprocess.CompletedProcess:
    # The container program with only its fixed ``/source`` root pointed at the staged directory.
    program = BOOTSTRAP.replace("root='/source'", f"root={str(root)!r}")
    assert program != BOOTSTRAP
    return subprocess.run([sys.executable, "-I", "-B", "-c", program, "sha256:" + pin, *arguments],
                          capture_output=True, timeout=120, check=False, cwd=root)


def test_the_bootstrap_imports_the_verifier_entry_from_the_archive(tmp_path: Path) -> None:
    root, pin = _staged(tmp_path, "verifier")
    result = _bootstrap(root, pin, "grade")
    # The entry ran from the archive and refused its argument: imports resolved inside the capsule.
    assert result.returncode != 0 and b"w5_diagnostic_verifier_mode" in result.stderr
    assert str(root / ARCHIVE_MEMBER).encode() in result.stderr


def test_the_bootstrap_refuses_a_tampered_capsule(tmp_path: Path) -> None:
    root, pin = _staged(tmp_path, "verifier")
    assert _bootstrap(root, "0" * 64, "query").returncode != 0
    archive = root / ARCHIVE_MEMBER
    raw = bytearray(archive.read_bytes())
    raw[-1] ^= 1
    archive.chmod(0o600)
    archive.write_bytes(bytes(raw))
    result = _bootstrap(root, pin, "query")
    assert result.returncode != 0 and b"AssertionError" in result.stderr
    assert b"w5_diagnostic_verifier_mode" not in result.stderr


def test_the_capsule_command_is_the_bootstrap_with_the_pin() -> None:
    assert capsule_command("1" * 64, "query") == ("-I", "-B", "-c", BOOTSTRAP, "sha256:" + "1" * 64, "query")
