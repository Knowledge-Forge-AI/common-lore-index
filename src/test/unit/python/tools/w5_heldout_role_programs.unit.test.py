"""The operational role-program stager verifies every pinned origin, stages exactly it, and re-verifies (G3).

Fabricated capsules and a tiny model profile only; no Docker. Staging targets fresh role roots owned by this user.
"""

from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import TOOLS, World
from common_lore_index_test_support.w5_heldout_role_program_origins import (
    build_role_program_origins, patched_model_profile,
)
from retrieval_supplement_primitives import canonical_bytes
from w5_generated_role_roots import allocate_generated_role_roots
from w5_heldout_operational_provisioning import load_operational_provisioning
from w5_heldout_reviewed_runtime import bind_reviewed_runtime
import w5_heldout_role_programs as programs

ATTEMPT = "rc010-w5-operational-fixture"
CLOSURE = {"worker/fixture.py": "sha256:" + "6" * 64}


def sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _private(path: Path) -> Path:
    path.mkdir(mode=0o700)
    return path


class Stage:
    """One world whose envelope pins the fabricated origins, and one bound stager."""

    def __init__(self, tmp_path: Path, **pin_changes: str):
        self.capsules = _private(tmp_path / "capsules")
        self.model = _private(tmp_path / "model")
        self.origins = build_role_program_origins(self.capsules, self.model, attempt_id=ATTEMPT,
                                                  worker_source_closure=CLOSURE, oci_archive="9" * 64,
                                                  release_wheel="d" * 64)
        self.world = World(tmp_path / "w", plan_changes={"guest_uid": os.getuid(), "guest_gid": os.getgid()},
                           envelope_pins=self.origins.pins | pin_changes)
        self.record_changes: dict[str, str] = {}
        self.roles = tmp_path / "roles"

    def bind(self):
        w = self.world.authorize()
        record = w.provisioning(artifacts=self.origins.artifacts_record(self.capsules, self.model)
                                | self.record_changes)
        provisioning = load_operational_provisioning(record, plan=w.plan, repo=TOOLS.parent,
                                                     avoid=(w.authorization, w.ledger, w.outbox)).provisioning
        reviewed = bind_reviewed_runtime(w.envelope, w.review, expected_cohort=w.cohort, source=w.source)
        return programs.bind_operational_role_stager(provisioning), reviewed

    def mounts(self):
        self.roles.mkdir(mode=0o700)
        return allocate_generated_role_roots(self.roles, guest_uid=os.getuid(), guest_gid=os.getgid())


def _tree(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def test_verified_origins_are_staged_byte_for_byte_and_grade_waits_for_its_release(tmp_path):
    stage = Stage(tmp_path)
    stager, reviewed = stage.bind()
    with patched_model_profile(stage.origins.document):
        stager.verify(reviewed)
        mounts = stage.mounts()
        stager.stage_rank_and_model(mounts=mounts, guest_uid=os.getuid(), guest_gid=os.getgid())
        rank, grade, model = mounts["rank"], mounts["grade"], mounts["model"]
        assert _tree(rank["/source"]) == _tree(stage.capsules / "rank" / "source")
        assert _tree(rank["/controls"]) == _tree(stage.capsules / "rank" / "controls")
        assert _tree(model["/source"]) == _tree(stage.model / "source")
        assert _tree(model["/model"]) == _tree(stage.model / "artifacts")
        assert (model["/control"] / "worker-source-manifest.json").read_bytes() == (
            stage.model / "worker-source-manifest.json").read_bytes()
        # The grade roots stay empty until the deferred grade program runs after the grade approval.
        assert not any(grade["/source"].iterdir()) and not any(grade["/controls"].iterdir())
        deferred = stager.grade_program(mounts=mounts, guest_uid=os.getuid(), guest_gid=os.getgid())
        assert deferred.issue_root == stage.capsules / "grade" / "controls"
        assert not any(grade["/source"].iterdir())
        deferred.stage()
        assert _tree(grade["/source"]) == _tree(stage.capsules / "grade" / "source")
        assert _tree(grade["/controls"]) == _tree(stage.capsules / "grade" / "controls")
        with pytest.raises(ValueError, match="w5_heldout_role_programs_order"):
            deferred.stage()


def test_staging_requires_verification_first_and_runs_once(tmp_path):
    stage = Stage(tmp_path)
    stager, reviewed = stage.bind()
    mounts = stage.mounts()
    with pytest.raises(ValueError, match="w5_heldout_role_programs_order"):
        stager.stage_rank_and_model(mounts=mounts, guest_uid=os.getuid(), guest_gid=os.getgid())
    with pytest.raises(ValueError, match="w5_heldout_role_programs_order"):
        stager.grade_program(mounts=mounts, guest_uid=os.getuid(), guest_gid=os.getgid())
    with patched_model_profile(stage.origins.document):
        stager.verify(reviewed)
        with pytest.raises(ValueError, match="w5_heldout_role_programs_order"):
            stager.verify(reviewed)
    assert all(not any(path.iterdir()) for paths in mounts.values() for path in paths.values())


def _rewrite_capsule(stage: Stage, role: str, changes: dict[str, bytes]) -> str:
    """Rewrite source members and the manifest; return the new ``sha256:`` source pin."""
    origin = stage.capsules / role
    for name, raw in changes.items():
        (origin / "source" / name).write_bytes(raw)
    members = {path.relative_to(origin / "source").as_posix(): "sha256:" + sha(path.read_bytes())
               for path in (origin / "source").rglob("*") if path.is_file()}
    manifest = json.dumps(members, sort_keys=True, separators=(",", ":")).encode()
    (origin / "controls" / "role-source-manifest.json").write_bytes(manifest)
    return "sha256:" + sha(manifest)


def _receipt(stage: Stage, role: str, **changes) -> None:
    path = stage.capsules / role / "controls" / "role-runtime.json"
    raw = canonical_bytes(json.loads(path.read_bytes()) | changes)
    path.write_bytes(raw)
    stage.record_changes[f"{role}_runtime_receipt_sha256"] = "sha256:" + sha(raw)


def _mutate(stage: Stage, case: str):
    if case == "rank_source":
        stage.world.pins["rank_source"] = "sha256:" + "0" * 64
    elif case == "grade_tree":
        (stage.capsules / "grade" / "source" / "tools" / "extra.py").write_bytes(b"EXTRA = 1\n")
    elif case == "receipt_digest":
        stage.record_changes["rank_runtime_receipt_sha256"] = "sha256:" + "0" * 64
    elif case == "receipt_archive":
        _receipt(stage, "rank", runtime_archive_sha256="0" * 64)
    elif case == "receipt_model":
        _receipt(stage, "grade", artifact_profile_sha256=stage.origins.pins["model"].removeprefix("sha256:"))
    elif case == "auxiliary_attempt":
        path = stage.capsules / "rank" / "controls" / "rank-auxiliary.json"
        raw = canonical_bytes(json.loads(path.read_bytes()) | {"attempt_id": "rc010-w5-other-attempt"})
        path.write_bytes(raw)
        stage.record_changes["rank_auxiliary_sha256"] = "sha256:" + sha(raw)
    elif case == "rank_entry":
        stage.world.pins["rank_source"] = _rewrite_capsule(stage, "rank", {"entry/rank.py": b"RECEIPT = 'none'\n"})
    elif case == "model_source":
        (stage.model / "source" / "worker_helper.py").write_bytes(b"HELPER = 2\n")
    elif case == "model_artifacts":
        next((stage.model / "artifacts").rglob("*.whl")).write_bytes(b"tiny wheel fixture!")
    elif case == "model_pin":
        stage.world.pins["model_source_manifest"] = "sha256:" + "0" * 64


@pytest.mark.parametrize(("case", "code"), [
    ("rank_source", "w5_heldout_role_programs_rank_source"),
    ("grade_tree", "w5_heldout_role_programs_grade_tree"),
    ("receipt_digest", "w5_heldout_role_programs_receipt"),
    ("receipt_archive", "w5_heldout_role_programs_receipt"),
    ("receipt_model", "w5_heldout_role_programs_receipt"),
    ("auxiliary_attempt", "w5_heldout_role_programs_auxiliary"),
    ("rank_entry", "w5_heldout_role_programs_rank_entry"),
    ("model_source", "w5_heldout_role_programs_model_source"),
    ("model_artifacts", "w5_heldout_role_programs_model_artifacts"),
    ("model_pin", "w5_heldout_role_programs_model_source"),
])
def test_each_origin_mismatch_refuses_in_verify_before_anything_is_staged(tmp_path, case, code):
    stage = Stage(tmp_path)
    _mutate(stage, case)
    stager, reviewed = stage.bind()
    with patched_model_profile(stage.origins.document), pytest.raises(ValueError, match=code):
        stager.verify(reviewed)


def test_an_origin_changed_after_verification_refuses_at_staging(tmp_path):
    stage = Stage(tmp_path)
    stager, reviewed = stage.bind()
    with patched_model_profile(stage.origins.document):
        stager.verify(reviewed)
        (stage.capsules / "rank" / "source" / "tools" / "rank_helper.py").write_bytes(b"ROLE = 'swapped'\n")
        mounts = stage.mounts()
        with pytest.raises(ValueError, match="w5_heldout_role_programs_rank_tree"):
            stager.stage_rank_and_model(mounts=mounts, guest_uid=os.getuid(), guest_gid=os.getgid())
    assert not any(mounts["rank"]["/source"].iterdir()) and not any(mounts["model"]["/model"].iterdir())


def test_a_staged_member_changed_during_staging_refuses_after_staging(tmp_path, monkeypatch):
    stage = Stage(tmp_path)
    stager, reviewed = stage.bind()
    real = programs.stage_generated_role_capsule

    def tamper(origin, *, mounts, **kwargs):
        count = real(origin, mounts=mounts, **kwargs)
        (mounts["/controls"] / "role-runtime.json").chmod(0o600)
        (mounts["/controls"] / "role-runtime.json").write_bytes(b"{}")
        return count

    monkeypatch.setattr(programs, "stage_generated_role_capsule", tamper)
    with patched_model_profile(stage.origins.document):
        stager.verify(reviewed)
        with pytest.raises(ValueError, match="w5_heldout_role_programs_rank_staged"):
            stager.stage_rank_and_model(mounts=stage.mounts(), guest_uid=os.getuid(), guest_gid=os.getgid())


def test_the_deferred_grade_program_reverifies_its_origin(tmp_path):
    stage = Stage(tmp_path)
    stager, reviewed = stage.bind()
    with patched_model_profile(stage.origins.document):
        stager.verify(reviewed)
        mounts = stage.mounts()
        stager.stage_rank_and_model(mounts=mounts, guest_uid=os.getuid(), guest_gid=os.getgid())
        deferred = stager.grade_program(mounts=mounts, guest_uid=os.getuid(), guest_gid=os.getgid())
        (stage.capsules / "grade" / "source" / "tools" / "grade_helper.py").write_bytes(b"ROLE = 'swapped'\n")
        with pytest.raises(ValueError, match="w5_heldout_role_programs_grade_tree"):
            deferred.stage()
    assert not any(mounts["grade"]["/source"].iterdir()) and not any(mounts["grade"]["/controls"].iterdir())
