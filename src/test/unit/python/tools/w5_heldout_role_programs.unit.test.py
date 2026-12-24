"""The operational role-program stager verifies every pinned origin, stages exactly it, and re-verifies (G3).

Fabricated capsules and a tiny model profile only; no Docker. Staging targets fresh role roots owned by this user.
The rank origin is the real operational render over a synthetic checkout; the release wheel is fabricated.
CALLER6 adds the rank render, command shape and direct wheel checks, and the grade partial-staging cleanup.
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
from src.test.unit.python.tools.w5_rank_evidence_fixtures import provisioning_v5
from w5_heldout_reviewed_runtime import bind_reviewed_runtime
import w5_generated_capsule_staging
import w5_heldout_role_programs as programs

ATTEMPT = "rc010-w5-operational-fixture"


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
        self.origins = build_role_program_origins(self.capsules, self.model, attempt_id=ATTEMPT, oci_archive="9" * 64,
                                                  work_root=tmp_path / "origin-work")
        self.world = World(tmp_path / "w", plan_changes={"guest_uid": os.getuid(), "guest_gid": os.getgid()},
                           envelope_pins=self.origins.pins | pin_changes,
                           worker_closure=self.origins.worker_source_closure)
        self.record_changes: dict[str, str] = {}
        self.rank_source = self.origins.rank_source()
        self.roles = tmp_path / "roles"

    def bind(self):
        w = self.world.authorize()
        record = provisioning_v5(w, artifacts=self.origins.artifacts_record(self.capsules, self.model)
                                | self.record_changes, release=self.origins.release_record(w.archive_path))
        provisioning = load_operational_provisioning(record, plan=w.plan, repo=TOOLS.parent,
                                                     avoid=(w.authorization, w.ledger, w.outbox)).provisioning
        reviewed = bind_reviewed_runtime(w.envelope, w.review, expected_cohort=w.cohort, source=w.source)
        return programs.bind_operational_role_stager(provisioning, rank_source=self.rank_source), reviewed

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
    elif case == "rank_tracked_drift":
        (stage.origins.checkout / "tools" / "rank_helper.py").write_bytes(b"ROLE = 'drifted'\n")
    elif case == "rank_bootstrap_drift":
        path = stage.origins.checkout / "tools" / "w5_role_source_bootstrap.py"
        path.write_bytes(path.read_bytes() + b"\n")
    elif case == "rank_template_drift":
        path = stage.origins.checkout / "tools" / "w5_role_templates" / "rank-entry.template"
        path.write_bytes(path.read_bytes() + b"# drift\n")
    elif case == "rank_map_digest":
        stage.rank_source = programs.RankSourceInputs(stage.origins.checkout, stage.origins.map_raw, "0" * 64)
    elif case == "rank_map_rows":
        # A self-consistent map whose rank census pins other helper bytes than the checkout holds.
        mapping = json.loads(stage.origins.map_raw)
        rows = mapping["roles"]["rank"]
        rows["tools/rank_helper.py"]["sha256"] = sha(b"ROLE = 'other'\n")
        mapping["manifest_sha256"]["rank"] = sha(canonical_bytes({m: "sha256:" + r["sha256"] for m, r in rows.items()}))
        changed = json.dumps(mapping, indent=2, sort_keys=True).encode() + b"\n"
        stage.rank_source = programs.RankSourceInputs(stage.origins.checkout, changed, sha(changed))
    elif case == "rank_command_shape":
        stage.world.pins["rank_command_shape"] = "sha256:" + "0" * 64
    elif case == "rank_qualification_capsule":
        # A capsule hand-made with the right digests but not the operational render: an extra tracked member.
        stage.world.pins["rank_source"] = _rewrite_capsule(stage, "rank", {"tools/extra.py": b"EXTRA = 1\n"})
    elif case == "wheel_bytes":
        stage.origins.wheel_path.write_bytes(stage.origins.wheel_path.read_bytes() + b"\0")
    elif case == "wheel_foreign_installed":
        stage.world.pins["grade_source"] = _rewrite_capsule(stage, "grade", {"installed/foreign.py": b"X = 1\n"})
    elif case == "wheel_drifted_installed":
        stage.world.pins["grade_source"] = _rewrite_capsule(
            stage, "grade", {"installed/common_lore_index/__init__.py": b"FIXTURE_PACKAGE = 2\n"})


@pytest.mark.parametrize(("case", "code"), [
    ("rank_source", "w5_heldout_role_programs_rank_source"),
    ("grade_tree", "w5_heldout_role_programs_grade_tree"),
    ("receipt_digest", "w5_heldout_role_programs_receipt"),
    ("receipt_archive", "w5_heldout_role_programs_receipt"),
    ("receipt_model", "w5_heldout_role_programs_receipt"),
    ("auxiliary_attempt", "w5_heldout_role_programs_auxiliary"),
    ("rank_entry", "w5_heldout_role_programs_rank_render"),
    ("model_source", "w5_heldout_role_programs_model_source"),
    ("model_artifacts", "w5_heldout_role_programs_model_artifacts"),
    ("model_pin", "w5_heldout_role_programs_model_source"),
    ("rank_tracked_drift", "w5_heldout_role_programs_rank_render"),
    ("rank_bootstrap_drift", "w5_heldout_role_programs_rank_render"),
    ("rank_template_drift", "w5_heldout_role_programs_rank_render"),
    ("rank_map_digest", "w5_heldout_role_programs_rank_render"),
    ("rank_map_rows", "w5_heldout_role_programs_rank_render"),
    ("rank_command_shape", "w5_heldout_role_programs_rank_command_shape"),
    ("rank_qualification_capsule", "w5_heldout_role_programs_rank_render"),
    ("wheel_bytes", "w5_heldout_release_wheel_digest"),
    ("wheel_foreign_installed", "w5_heldout_release_wheel_installed"),
    ("wheel_drifted_installed", "w5_heldout_release_wheel_installed"),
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


def _grade_ready(stage: Stage):
    """Verified, rank and model staged, and the deferred grade program bound to fresh grade roots."""
    stager, reviewed = stage.bind()
    stager.verify(reviewed)
    mounts = stage.mounts()
    stager.stage_rank_and_model(mounts=mounts, guest_uid=os.getuid(), guest_gid=os.getgid())
    return mounts, stager.grade_program(mounts=mounts, guest_uid=os.getuid(), guest_gid=os.getgid())


def _grade_roots_empty(mounts) -> bool:
    return not any(mounts["grade"]["/source"].iterdir()) and not any(mounts["grade"]["/controls"].iterdir())


@pytest.mark.parametrize("after", [1, 3])
def test_the_real_stager_failing_mid_source_leaves_no_grade_program(tmp_path, monkeypatch, after):
    """Finding b: the real staging writes some grade source members, then fails; nothing usable remains."""
    stage = Stage(tmp_path)
    real = w5_generated_capsule_staging.read_member
    calls = {"source": 0}

    def failing(root, name, **kwargs):
        if root.name == "source" and root.parent.name == "grade":
            calls["source"] += 1
            if calls["source"] > after:
                raise OSError("fixture: origin read failed mid-staging")
        return real(root, name, **kwargs)

    with patched_model_profile(stage.origins.document):
        mounts, deferred = _grade_ready(stage)
        monkeypatch.setattr(w5_generated_capsule_staging, "read_member", failing)
        with pytest.raises(ValueError, match="w5_heldout_role_programs_grade_staging"):
            deferred.stage()
    assert calls["source"] == after + 1
    assert _grade_roots_empty(mounts)
    assert mounts["grade"]["/source"].is_dir() and mounts["grade"]["/controls"].is_dir()
    with pytest.raises(ValueError, match="w5_heldout_role_programs_order"):
        deferred.stage()


def test_a_tampered_staged_grade_control_leaves_no_grade_program(tmp_path, monkeypatch):
    """The capsule and its controls were fully written, then the re-verification fails: both roots are emptied."""
    stage = Stage(tmp_path)
    real = programs.stage_generated_role_capsule

    def tamper(origin, *, role, mounts, **kwargs):
        count = real(origin, role=role, mounts=mounts, **kwargs)
        if role == "grade":
            (mounts["/controls"] / "role-runtime.json").chmod(0o600)
            (mounts["/controls"] / "role-runtime.json").write_bytes(b"{}")
        return count

    with patched_model_profile(stage.origins.document):
        mounts, deferred = _grade_ready(stage)
        monkeypatch.setattr(programs, "stage_generated_role_capsule", tamper)
        with pytest.raises(ValueError, match="w5_heldout_role_programs_grade_staged"):
            deferred.stage()
    assert _grade_roots_empty(mounts)


def test_occupied_grade_roots_refuse_untouched(tmp_path):
    """Content this stage did not write is never removed: occupied roots refuse before staging."""
    stage = Stage(tmp_path)
    with patched_model_profile(stage.origins.document):
        mounts, deferred = _grade_ready(stage)
        foreign = mounts["grade"]["/source"] / "foreign.py"
        foreign.write_bytes(b"FOREIGN = 1\n")
        with pytest.raises(ValueError, match="w5_heldout_role_programs_grade_occupied"):
            deferred.stage()
    assert foreign.read_bytes() == b"FOREIGN = 1\n" and not any(mounts["grade"]["/controls"].iterdir())


def test_a_failed_cleanup_refuses_as_residue(tmp_path, monkeypatch):
    stage = Stage(tmp_path)
    real = programs.stage_generated_role_capsule

    def fail_after(origin, *, role, mounts, **kwargs):
        real(origin, role=role, mounts=mounts, **kwargs)
        raise ValueError("matched_input:fixture_after_staging")

    def no_cleanup(root):
        raise PermissionError("fixture: guest-owned member")

    with patched_model_profile(stage.origins.document):
        mounts, deferred = _grade_ready(stage)
        monkeypatch.setattr(programs, "stage_generated_role_capsule", fail_after)
        monkeypatch.setattr(programs, "clear_root", no_cleanup)
        with pytest.raises(ValueError, match="w5_heldout_role_programs_grade_residue") as raised:
            deferred.stage()
    assert any("original refusal" in note for note in raised.value.__notes__)


def test_clear_root_never_follows_a_link(tmp_path):
    root, outside = tmp_path / "root", tmp_path / "outside"
    (root / "nested").mkdir(parents=True)
    outside.mkdir()
    (outside / "kept.txt").write_bytes(b"kept")
    (root / "nested" / "member.txt").write_bytes(b"x")
    (root / "link").symlink_to(outside, target_is_directory=True)
    programs.clear_root(root)
    assert root.is_dir() and not any(root.iterdir()) and (outside / "kept.txt").read_bytes() == b"kept"
