"""Exercise the operational provisioning record and the shared model identity check; fabricated inputs, no Docker."""

from dataclasses import replace
from typing import Any, cast

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import RUNTIME_V1, TOOLS, World
from w5_heldout_cohort_markers import QUALIFICATION_HOME_MARKER
from w5_heldout_model_admission import require_reviewed_model
from w5_heldout_operational_provisioning import (
    LoadedProvisioning,
    OperationalProvisioning,
    load_operational_provisioning,
    verify_reviewed_provisioning,
)
from w5_heldout_reviewed_runtime import bind_reviewed_runtime
import w5_heldout_operational_provisioner as provisioner
import w5_heldout_publication_inputs as provisioner_inputs
from src.test.unit.python.tools.w5_rank_evidence_fixtures import provisioning_v5

REPO = TOOLS.parent


def _world(tmp_path, **pins):
    return World(tmp_path / "w", envelope_pins=pins or None).authorize()


def _load(world, record=None, **changes) -> LoadedProvisioning:
    return load_operational_provisioning(
        provisioning_v5(world, **changes) if record is None else record, plan=world.plan, repo=REPO,
        avoid=(world.authorization, world.ledger, world.outbox),
    )


def _reviewed(world):
    return bind_reviewed_runtime(world.envelope, world.review, expected_cohort=world.cohort, source=world.source)


def test_record_binds_this_checkout_and_the_reviewed_envelope(tmp_path):
    world = _world(tmp_path)
    loaded = _load(world)
    provisioning = loaded.provisioning
    assert provisioner.OperationalProvisioning is OperationalProvisioning
    assert loaded.ownership_probe == (TOOLS / "w5_generated_guest_ownership_probe.py").read_bytes()
    assert provisioning.programs["rank"].bootstrap == (TOOLS / "w5_role_source_bootstrap.py").read_bytes()
    assert provisioning.programs["rank"].bootstrap is provisioning.programs["grade"].bootstrap
    assert provisioning.model_bootstrap == world.model_bootstrap and provisioning.attempt_id == world.plan.phase
    release = provisioning.release
    assert (release.worker_source_sha256, release.requirements_sha256) == (
        world.witness.worker_source_sha256, world.witness.requirements_sha256)
    verify_reviewed_provisioning(provisioning, _reviewed(world))


@pytest.mark.parametrize(("changes", "code"), [
    ({"schema": "cloe-w5-heldout-operational-provisioning-v0"}, "w5_heldout_provisioning_schema"),
    ({"attempt_id": "other-phase"}, "w5_heldout_provisioning_phase"),
    ({"catalog_identity": "0" * 64}, "w5_heldout_provisioning_catalog_identity"),
    ({"roles_root": "relative/roles"}, "w5_heldout_provisioning_roles_root"),
    ({"programs": {"bootstrap_sha256": "sha256:" + "0" * 64}}, "w5_heldout_provisioning_programs"),
    ({"ownership_probe_sha256": "sha256:" + "0" * 64}, "w5_heldout_provisioning_ownership_probe"),
    ({"worker_source_closure": {"../escape.py": "sha256:" + "6" * 64}}, "w5_heldout_provisioning_worker_closure"),
    ({"worker_source_closure": {"worker/a.py": "6" * 64}}, "w5_heldout_provisioning_worker_closure"),
    ({"worker_source_closure": {}}, "w5_heldout_provisioning_worker_closure"),
])
def test_malformed_records_refuse_while_loading(tmp_path, changes, code):
    world = _world(tmp_path)
    with pytest.raises(ValueError, match=code):
        _load(world, **changes)


def test_checkout_bytes_that_differ_from_the_record_refuse(tmp_path):
    world = _world(tmp_path)
    record = provisioning_v5(world)
    for field, code in (("programs", "w5_heldout_provisioning_role_bootstrap"),
                        ("model", "w5_heldout_provisioning_model_bootstrap")):
        changed = {**record, field: {**record[field], "bootstrap_sha256": "sha256:" + "0" * 64}}
        with pytest.raises(ValueError, match=code):
            _load(world, changed)
    with pytest.raises(ValueError, match="w5_heldout_provisioning:missing_fields"):
        _load(world, {key: value for key, value in record.items() if key != "release"})
    with pytest.raises(ValueError, match="w5_heldout_provisioning:unknown_fields"):
        _load(world, {**record, "publication": {}})


def test_roles_root_must_be_private_separate_and_outside_a_qualification_home(tmp_path):
    from w5_heldout_qualification_owner import create_qualification_home

    world = _world(tmp_path)
    for path, code in ((world.ledger, "w5_heldout_provisioning_roles_root_overlap"),
                       (world.authorization, "w5_heldout_provisioning_roles_root_overlap")):
        with pytest.raises(ValueError, match=code):
            _load(world, roles_root=str(path))
    world.roles_root.chmod(0o755)
    with pytest.raises(ValueError, match="w5_authority_root_mode"):
        _load(world)
    home = create_qualification_home(tmp_path / "home")
    roles = home.root / "roles"
    roles.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="w5_heldout_qualification_home"):
        _load(world, roles_root=str(roles))


@pytest.mark.parametrize(("pin", "code"), [
    ("rank_source", "w5_heldout_provisioning_rank_source"),
    ("grade_source", "w5_heldout_provisioning_grade_source"),
    ("oci_archive", "w5_heldout_provisioning_oci_archive"),
    ("release_wheel", "w5_heldout_provisioning_release_wheel"),
    ("model", "w5_heldout_model_identity"),
    ("model_bootstrap", "w5_heldout_model_identity"),
    ("model_requirements", "w5_heldout_model_identity"),
    ("model_source_manifest", "w5_heldout_model_identity"),
    ("worker_closure", "w5_heldout_model_identity"),
])
def test_each_reviewed_pin_mismatch_refuses_with_its_own_code(tmp_path, pin, code):
    world = _world(tmp_path)
    provisioning = _load(world).provisioning
    world.pins[pin] = "sha256:" + "0" * 64
    world.authorize("authorization-2", "outbox-2")
    with pytest.raises(ValueError, match=code + r"\Z"):
        verify_reviewed_provisioning(provisioning, _reviewed(world))


def test_shared_model_identity_check_derives_requirements_and_binds_the_closure(tmp_path):
    world = _world(tmp_path)
    provisioning = _load(world).provisioning
    pins = _reviewed(world).pins
    arguments: dict[str, Any] = dict(model_bootstrap=provisioning.model_bootstrap, model_pins=provisioning.model_pins,
                     worker_source_closure=provisioning.worker_source_closure)
    require_reviewed_model(pins, **arguments)
    with pytest.raises(ValueError, match="w5_heldout_model_identity_inputs"):
        require_reviewed_model(pins, **arguments | {"model_bootstrap": b"retagged"})
    # A record that names other requirements than this checkout derives is refused even if the envelope agreed.
    other = replace(provisioning.model_pins, requirements="0" * 64)
    with pytest.raises(ValueError, match="w5_heldout_model_identity_inputs"):
        require_reviewed_model({**pins, "model_requirements": "sha256:" + "0" * 64}, **arguments | {"model_pins": other})
    with pytest.raises(ValueError, match=r"w5_heldout_model_identity\Z"):
        require_reviewed_model(pins, **arguments | {"worker_source_closure": {"worker/other.py": "sha256:" + "6" * 64}})
    with pytest.raises(ValueError, match="w5_heldout_model_identity_shape"):
        require_reviewed_model(pins, **arguments | {"worker_source_closure": {}})
    with pytest.raises(ValueError, match="w5_qualification_model_identity_inputs"):
        require_reviewed_model(pins, **arguments | {"model_bootstrap": b"retagged"},
                               code="w5_qualification_model_identity")


def test_release_inputs_must_follow_the_model_pins(tmp_path):
    world = _world(tmp_path)
    provisioning = _load(world).provisioning
    stale = replace(provisioning, release=replace(provisioning.release, requirements_sha256="0" * 64))
    with pytest.raises(ValueError, match="w5_heldout_provisioning_release_model"):
        verify_reviewed_provisioning(stale, _reviewed(world))
    with pytest.raises(ValueError, match="w5_heldout_provisioning_review_scope"):
        verify_reviewed_provisioning(provisioning, cast(Any, "reviewed"))


def test_v2_publisher_inputs_are_bound_before_the_spend(tmp_path):
    world = _world(tmp_path)
    provisioning = _load(world).provisioning
    assert provisioning.input_commitment == world.commitment
    assert (provisioning.cohort_inputs, provisioning.work_root) == (world.cohort_inputs, world.work_root)
    assert provisioning.cohort_inputs_identity == (world.cohort_inputs.stat().st_dev, world.cohort_inputs.stat().st_ino)
    assert (provisioning.nsenter.name, provisioning.psql.name) == ("nsenter", "psql")
    # The sealed commitment the record carries must be the reviewed envelope's input_commitment pin.
    stale = replace(provisioning, input_commitment=replace(world.commitment, cohort="substituted"))
    with pytest.raises(ValueError, match=r"w5_heldout_provisioning_input_commitment\Z"):
        verify_reviewed_provisioning(stale, _reviewed(world))


@pytest.mark.parametrize(("field", "value", "code"), [
    ("schema", "cloe-w5-heldout-operational-provisioning-v1", "w5_heldout_provisioning_schema"),
    ("input_commitment", {"cohort": "x"}, "w5_heldout_provisioning_input_commitment"),
    ("cohort_inputs", "relative/inputs", "w5_heldout_provisioning_cohort_inputs"),
    ("work_root", "relative/work", "w5_heldout_provisioning_work_root"),
    ("publisher", {"nsenter": "/usr/bin/nsenter", "psql": "/usr/bin/sh"}, "w5_heldout_provisioning_publisher"),
    ("publisher", {"nsenter": "nsenter", "psql": "/usr/bin/psql"}, "w5_heldout_provisioning_publisher"),
])
def test_malformed_v2_publisher_inputs_refuse_while_loading(tmp_path, field, value, code):
    world = _world(tmp_path)
    with pytest.raises(ValueError, match=code):
        _load(world, **{field: value})


def test_cohort_inputs_and_work_root_are_private_separate_and_the_work_root_empty(tmp_path):
    world = _world(tmp_path)
    for field, path, code in (("cohort_inputs", world.roles_root, "w5_heldout_provisioning_cohort_inputs_overlap"),
                              ("cohort_inputs", world.authorization, "w5_heldout_provisioning_cohort_inputs_overlap"),
                              ("work_root", world.cohort_inputs, "w5_heldout_provisioning_work_root_overlap"),
                              ("work_root", world.roles_root, "w5_heldout_provisioning_work_root_overlap")):
        with pytest.raises(ValueError, match=code):
            _load(world, **{field: str(path)})
    (world.work_root / "stale").mkdir()
    with pytest.raises(ValueError, match=r"w5_heldout_provisioning_work_root\Z"):
        _load(world)
    (world.work_root / "stale").rmdir()
    world.cohort_inputs.chmod(0o750)
    with pytest.raises(ValueError, match="w5_authority_root_mode"):
        _load(world)


def test_loading_never_lists_the_cohort_inputs(tmp_path, monkeypatch):
    import os
    from types import SimpleNamespace

    import w5_heldout_operational_provisioning as provisioning_module

    world = _world(tmp_path)
    listed: list[str] = []

    def listdir(path):
        listed.append(str(path))
        return os.listdir(path)

    # Only the provisioning module's own directory listings are observed: the work root and (v5) the evidence root.
    monkeypatch.setattr(provisioning_module, "os", SimpleNamespace(listdir=listdir))
    _load(world)
    assert listed == [str(world.work_root), str(world.root / "rank-evidence")]


def test_v2_and_v3_records_and_v3_artifact_shapes_refuse_while_loading(tmp_path):
    world = _world(tmp_path)
    for schema in ("cloe-w5-heldout-operational-provisioning-v2", "cloe-w5-heldout-operational-provisioning-v3",
                   "cloe-w5-heldout-operational-provisioning-v4"):
        with pytest.raises(ValueError, match="w5_heldout_provisioning_schema"):
            _load(world, schema=schema)
    v3_release = {key: value for key, value in provisioning_v5(world)["release"].items() if not key.endswith("_path")}
    with pytest.raises(ValueError, match="w5_heldout_provisioning_release"):
        _load(world, release=v3_release)
    record = provisioning_v5(world)
    del record["artifacts"]
    with pytest.raises(ValueError, match="w5_heldout_provisioning"):
        _load(world, record)
    artifacts = provisioning_v5(world)["artifacts"]
    for changes, code in (
        ({"capsules_root": "relative/capsules"}, "w5_heldout_provisioning_capsules_root"),
        ({"model_root": str(world.capsules_root)}, "w5_heldout_provisioning_model_root_overlap"),
        ({"capsules_root": str(world.work_root)}, "w5_heldout_provisioning_capsules_root_overlap"),
        ({"rank_auxiliary_sha256": "e" * 64}, "w5_heldout_provisioning_artifacts"),
    ):
        with pytest.raises(ValueError, match=code):
            _load(world, artifacts=artifacts | changes)
    loaded = _load(world).provisioning
    assert loaded.artifacts.capsules_root == world.capsules_root and loaded.artifacts.model_root == world.model_root
    assert dict(loaded.artifacts.runtime_receipt_sha256) == {"rank": "c" * 64, "grade": "d" * 64}
    # Finding e: the program is the operational closure plus its data files, sorted; the chain is a subset.
    program = loaded.publication_program
    assert list(program) == sorted(program) and set(provisioner_inputs.PUBLICATION_PROGRAM) <= set(program)
    assert set(provisioner_inputs.OPERATIONAL_DATA) <= set(program)
    assert (loaded.archive_path, loaded.wheel_path) == (world.archive_path, world.wheel_path)


def test_release_files_must_be_private_regular_files_outside_a_qualification_home(tmp_path):
    """Finding c: v4 names the archive and wheel files; their shape is checked at load, their bytes before the spend."""
    world = _world(tmp_path)
    release = provisioning_v5(world)["release"]
    link = world.root / "release" / "link.tar"
    link.symlink_to(world.archive_path)
    for changes, code in (
        ({"archive_path": "relative/postgres.tar"}, "w5_heldout_provisioning_release_archive"),
        ({"archive_path": str(link)}, "w5_heldout_provisioning_release_archive"),
        ({"wheel_path": str(world.root / "release" / "missing.whl")}, "w5_heldout_provisioning_release_wheel"),
        ({"wheel_path": str(world.root / "release")}, "w5_heldout_provisioning_release_wheel"),
    ):
        with pytest.raises(ValueError, match=code):
            _load(world, release=release | changes)
    world.wheel_path.chmod(0o664)
    with pytest.raises(ValueError, match="w5_heldout_provisioning_release_wheel"):
        _load(world)
    world.wheel_path.chmod(0o600)
    (world.root / "release" / QUALIFICATION_HOME_MARKER).write_bytes(b"")
    with pytest.raises(ValueError, match="w5_heldout_qualification_home"):
        _load(world)


@pytest.mark.parametrize("change", ["program", "commitment", "pin"])
def test_a_changed_publication_input_refuses_before_the_spend(tmp_path, change):
    """D1: the envelope pins the recipe's inputs; any changed input refuses in verify_reviewed_provisioning."""
    world = _world(tmp_path, **({"publication_inputs": "sha256:" + "0" * 64} if change == "pin" else {}))
    provisioning = _load(world).provisioning
    if change == "program":
        program = dict(provisioning.publication_program)
        program["tools/w5_heldout_study_inputs.py"] = "0" * 64
        provisioning = replace(provisioning, publication_program=program)
    elif change == "commitment":
        provisioning = replace(provisioning, input_commitment=replace(world.commitment, cohort="other-cohort"))
    code = ("w5_heldout_provisioning_input_commitment" if change == "commitment"
            else "w5_heldout_provisioning_publication_inputs")
    with pytest.raises(ValueError, match=code):
        verify_reviewed_provisioning(provisioning, _reviewed(world))


def test_a_v1_envelope_refuses_the_operational_provisioning(tmp_path):
    world = World(tmp_path / "w", envelope_schema=RUNTIME_V1).authorize()
    with pytest.raises(ValueError, match="w5_heldout_provisioning_runtime_schema"):
        verify_reviewed_provisioning(_load(world).provisioning, _reviewed(world))


def test_the_publication_program_is_the_operational_closure_and_a_transitive_change_moves_the_pin(tmp_path):
    """Finding e: transitive modules and the read-as-bytes data files are covered by ``publication_inputs``."""
    import shutil

    from common_lore_index_test_support.w5_heldout_operational_world import publication_program

    program = publication_program()
    # Transitive members the chain's own eleven modules never named, from both import roots.
    for member in ("tools/w5_static_import_closure.py", "tools/w5_rank_entry_render.py",
                   "tools/w5_heldout_release_identity.py", "tools/w5_heldout_checkout_identity.py",
                   "tools/w5_generated_capsule_staging.py"):
        assert member in program
    assert any(member.startswith("src/main/python/common_lore_index/") for member in program)
    assert not any("test" in member.split("/")[1] for member in program if member.startswith("src/"))
    checkout = tmp_path / "checkout"
    shutil.copytree(TOOLS, checkout / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(TOOLS.parent / "src/main/python", checkout / "src/main/python",
                    ignore=shutil.ignore_patterns("__pycache__"))
    commitment = World(tmp_path / "w").commitment
    assert dict(provisioner_inputs.read_publication_program(checkout)) == dict(program)
    before = provisioner_inputs.publication_inputs_sha256(commitment, program)
    for member in ("tools/w5_static_import_closure.py", provisioner_inputs.ROLE_SOURCE_MAP):
        target = checkout / member
        original = target.read_bytes()
        target.write_bytes(original + b"\n")
        changed = provisioner_inputs.read_publication_program(checkout)
        assert provisioner_inputs.publication_inputs_sha256(commitment, changed) != before
        target.write_bytes(original)
    (checkout / "tools/w5_heldout_study_inputs.py").unlink()
    with pytest.raises(ValueError, match="w5_heldout_publication_program"):
        provisioner_inputs.read_publication_program(checkout)
    record = provisioner_inputs.publication_inputs_record(commitment, program)
    assert record["schema"] == "cloe-w5-heldout-publication-inputs-v2" and record["program"] == dict(program)
    unsorted = dict(reversed(list(program.items())))
    with pytest.raises(ValueError, match="w5_heldout_publication_inputs"):
        provisioner_inputs.publication_inputs_record(commitment, unsorted)
