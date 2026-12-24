"""Exercise the shared held-out role provisioner; fabricated inputs, no Docker."""

from dataclasses import asdict, replace
import os
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import TOOLS, World, published_files
from w5_heldout_operational_provisioning import load_operational_provisioning
from src.test.unit.python.tools.w5_rank_evidence_fixtures import provisioning_v5
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_native_control_issuer import RoleProgram
from w5_postgres_grade_transition import StudyDatabase
import w5_heldout_native_owner as owner
import w5_heldout_role_provision as role_provision

ROUTE = StudyDatabase("w5_synthetic", "postgres", 160016)
FILES = published_files()
OWNERS = ObservedGuestOwnership((1, 3), (1, 4), (1, 5), (1, 6), (1, 1), (1, 2), (1, 8), (1, 7))
PROGRAMS = {"rank": RoleProgram(b"bootstrap", "1" * 64), "grade": RoleProgram(b"bootstrap", "2" * 64)}


class Harness:
    """The reviewed World and its loaded operational provisioning over a private roles root."""

    def __init__(self, tmp_path: Path):
        uid, gid = os.getuid(), os.getgid()
        self.world = World(tmp_path / "w", plan_changes={"guest_uid": uid, "guest_gid": gid}).authorize()
        self.roles_root = tmp_path / "roles"
        self.roles_root.mkdir(mode=0o700)
        w = self.world
        self.provisioning = load_operational_provisioning(
            provisioning_v5(w, roles_root=str(self.roles_root)), plan=w.plan, repo=TOOLS.parent,
            avoid=(w.authorization, w.ledger, w.outbox),
        ).provisioning


def _role_world(harness, database):
    admitted: list[str] = []
    publication = role_provision.HeldOutPublication(database, ROUTE, FILES, lambda: admitted.append("admit"))
    mounts = {"rank": {"/publications": harness.roles_root}, "grade": {}, "model": {}}
    world = role_provision.HeldOutRoleWorld(mounts, harness.world.commitment, {"rank": 1, "grade": 2}, publication)
    return world, admitted


def test_role_provisioner_stages_from_the_world_and_admits_rank_only_after_the_lease(tmp_path):
    harness = Harness(tmp_path)
    database = harness.world.database
    calls: dict[str, dict] = {}
    rank = SimpleNamespace(commitment=harness.world.commitment, runtime="runtime", identity=lambda: "9" * 64)

    def stage(**kwargs):
        calls["stage"] = kwargs
        return rank, ("template",)

    def release(**kwargs):
        calls["release"] = kwargs
        return "authorize", "load-plan", "load-template"

    provision, bind_controls = role_provision.bind_heldout_role_provisioner(
        database_plan=harness.world.plan, catalog_identity=harness.world.catalog, programs=PROGRAMS,
        release=harness.provisioning.release, measure_guest_owners=lambda runtime, mounts: OWNERS,
        model_bootstrap=b"model", model_pins=harness.provisioning.model_pins, worker_source_closure={},
        attempt_id=harness.world.plan.phase, stage_rank=stage, bind_grade_release=release,
    )
    world, admitted = _role_world(harness, database)
    with patch.object(role_provision, "give_generated_publications_to_guest", lambda root, **_: None), \
            patch.object(role_provision, "asdict", lambda _rank: {"rank": "fixture"}):
        with pytest.raises(ValueError, match="w5_heldout_role_publication_database"):
            provision("prepared", replace(database, identifier="b" * 64), world)
        offer = provision("prepared", database, world)
    assert type(offer) is owner.HeldOutRankOffer and offer.database_route == ROUTE
    assert offer.catalog_identity == harness.world.catalog and offer.rank_template == ("template",)
    assert calls["stage"]["mounts"] is world.mounts and calls["stage"]["files"] == FILES
    assert calls["stage"]["prepared_primary"] == "prepared" and calls["stage"]["owners"] == OWNERS
    with pytest.raises(ValueError, match="w5_heldout_role_provision_replay"):
        provision("prepared", database, world)
    for lease in (SimpleNamespace(database=database, rank_plan=rank, rank_approval_sha256="8" * 64),
                  SimpleNamespace(database=replace(database, identifier="b" * 64), rank_plan=rank,
                                  rank_approval_sha256="9" * 64)):
        with pytest.raises(ValueError, match="w5_heldout_role_lease_binding"):
            bind_controls("prepared", lease, approve_grade=None, issue_admission=None)
    assert not admitted
    lease = SimpleNamespace(database=database, rank_plan=rank, rank_approval_sha256="9" * 64)
    controls = bind_controls("prepared", lease, approve_grade="approve", issue_admission=lambda *a: a)
    assert admitted == ["admit"] and calls["release"]["approve_grade"] == "approve"
    assert calls["release"]["rank_approval_sha256"] == "9" * 64
    assert cast(object, controls.await_grade_authorization) == "authorize"
    assert controls.issue_admission("r", "q") == (rank, "r", "q")
    with pytest.raises(ValueError, match="w5_heldout_role_controls_order"):
        bind_controls("prepared", lease, approve_grade="approve", issue_admission=None)
    assert asdict(harness.provisioning.model_pins) == asdict(controls.model_pins)
