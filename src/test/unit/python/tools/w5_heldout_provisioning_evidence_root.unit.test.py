"""Prove the v5 provisioning record's ``evidence_root`` (W5 recovery R3a, ADR 0244, spec section 3.3).

The record names the fresh, empty, private directory the sequential supervisor persists the rank journal into. It
must be absolute, 0700 and owned by the caller, empty, outside every other root and any qualification home. A v4
record, which has no such field, refuses. Fabricated inputs only, no Docker.
"""

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import TOOLS, World
from src.test.unit.python.tools.w5_rank_evidence_fixtures import private, provisioning_v5, write_private
from w5_heldout_cohort_markers import QUALIFICATION_HOME_MARKER
from w5_heldout_operational_provisioning import PROVISIONING_SCHEMA, load_operational_provisioning

REPO = TOOLS.parent
V4 = "cloe-w5-heldout-operational-provisioning-v4"


def _world(tmp_path):
    return World(tmp_path / "w").authorize()


def _load(world, record):
    return load_operational_provisioning(record, plan=world.plan, repo=REPO,
                                         avoid=(world.authorization, world.ledger, world.outbox))


def test_a_v5_record_binds_its_fresh_private_evidence_root(tmp_path):
    world = _world(tmp_path)
    record = provisioning_v5(world)
    assert PROVISIONING_SCHEMA.endswith("-v5") and record["schema"] == PROVISIONING_SCHEMA
    assert _load(world, record).provisioning.evidence_root == world.root / "rank-evidence"


def test_a_v4_record_or_a_record_without_the_field_refuses(tmp_path):
    world = _world(tmp_path)
    with pytest.raises(ValueError, match="w5_heldout_provisioning_schema"):
        _load(world, provisioning_v5(world, schema=V4))
    record = provisioning_v5(world)
    del record["evidence_root"]
    with pytest.raises(ValueError, match="w5_heldout_provisioning"):
        _load(world, record)
    with pytest.raises(ValueError, match="w5_heldout_provisioning"):
        _load(world, world.provisioning())


def test_the_evidence_root_must_be_an_absolute_private_empty_directory(tmp_path):
    world = _world(tmp_path)
    evidence = world.root / "rank-evidence"
    with pytest.raises(ValueError, match="w5_heldout_provisioning_evidence_root$"):
        _load(world, provisioning_v5(world, evidence_root="relative/rank-evidence"))
    with pytest.raises(ValueError, match="w5_heldout_provisioning_evidence_root$"):
        _load(world, provisioning_v5(world, evidence_root=None))
    with pytest.raises(FileNotFoundError):
        _load(world, provisioning_v5(world, evidence_root=str(world.root / "missing")))
    evidence.chmod(0o755)
    with pytest.raises(ValueError, match="w5_authority_root_mode"):
        _load(world, provisioning_v5(world))
    evidence.chmod(0o700)
    write_private(evidence / "litter", b"")
    with pytest.raises(ValueError, match="w5_heldout_provisioning_evidence_root$"):
        _load(world, provisioning_v5(world))


@pytest.mark.parametrize("other", (
    "authorization", "ledger", "outbox", "roles_root", "cohort_inputs", "work_root", "capsules_root", "model_root"))
def test_the_evidence_root_shares_no_backing_with_another_root(tmp_path, other):
    world = _world(tmp_path)
    record = provisioning_v5(world)
    if other in ("authorization", "ledger", "outbox"):
        path = getattr(world, other)
    elif other in ("capsules_root", "model_root"):
        path = record["artifacts"][other]
    else:
        path = record[other]
    with pytest.raises(ValueError, match="w5_heldout_provisioning_evidence_root_overlap"):
        _load(world, provisioning_v5(world, evidence_root=str(path)))


def test_an_evidence_root_nested_in_another_root_refuses(tmp_path):
    world = _world(tmp_path)
    inner = private(world.outbox / "rank-evidence")
    with pytest.raises(ValueError, match="w5_heldout_provisioning_evidence_root_overlap"):
        _load(world, provisioning_v5(world, evidence_root=str(inner)))


def test_an_evidence_root_in_a_qualification_home_refuses(tmp_path):
    world = _world(tmp_path)
    home = private(world.root / "home")
    evidence = private(home / "rank-evidence")
    (home / QUALIFICATION_HOME_MARKER).write_bytes(b"")
    with pytest.raises(ValueError, match="w5_heldout_qualification_home"):
        _load(world, provisioning_v5(world, evidence_root=str(evidence)))
