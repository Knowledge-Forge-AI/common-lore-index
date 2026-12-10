"""Exercise the operational provisioning record and the shared model identity check; fabricated inputs, no Docker."""

from dataclasses import replace
from typing import Any

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import TOOLS, World
from w5_heldout_model_admission import require_reviewed_model
from w5_heldout_operational_provisioning import (
    LoadedProvisioning,
    OperationalProvisioning,
    load_operational_provisioning,
    verify_reviewed_provisioning,
)
from w5_heldout_reviewed_runtime import bind_reviewed_runtime
import w5_heldout_operational_provisioner as provisioner

REPO = TOOLS.parent


def _world(tmp_path, **pins):
    return World(tmp_path / "w", envelope_pins=pins or None).authorize()


def _load(world, record=None, **changes) -> LoadedProvisioning:
    return load_operational_provisioning(
        world.provisioning(**changes) if record is None else record, plan=world.plan, repo=REPO,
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
    record = world.provisioning()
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
        verify_reviewed_provisioning(provisioning, "reviewed")  # type: ignore[arg-type]
