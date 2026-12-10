"""Exercise the operational provisioner and the shared held-out role provisioner; fabricated inputs, no Docker."""

from contextlib import contextmanager
from dataclasses import asdict, replace
import os
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import World
from retrieval_supplement_primitives import digest_bytes
from retrieval_w5_matched_inputs import InputCommitment
from w5_generated_postgres_bootstrap import BOOTSTRAP_ROUTE
from w5_heldout_prepare_primary import prepare_primary
from w5_heldout_role_staging import ObservedGuestOwnership, ReleaseInputs
from w5_native_control_issuer import PublicationFiles, RoleProgram
from w5_native_model_runner import ModelInputPins
from w5_postgres_grade_transition import StudyDatabase
import w5_heldout_native_owner as owner
import w5_heldout_operational_provisioner as provisioner
import w5_heldout_role_provision as role_provision

ROUTE = StudyDatabase("w5_synthetic", "postgres", 160016)
FILES = PublicationFiles(b"recipe", b"sqlite", b"profile", b"catalog", "a" * 64)
OWNERS = ObservedGuestOwnership((1, 3), (1, 4), (1, 5), (1, 6), (1, 1), (1, 2), (1, 8), (1, 7))
PROGRAMS = {"rank": RoleProgram(b"bootstrap", "1" * 64), "grade": RoleProgram(b"bootstrap", "2" * 64)}


class Admin:
    autocommit = True

    def __init__(self, route):
        self.route = route

    def execute(self, query, params=None):
        assert "current_database" in query
        return SimpleNamespace(fetchone=lambda: (self.route.database, self.route.supervisor, self.route.supervisor,
                                                 self.route.server_version_number, True))


class Harness:
    def __init__(self, tmp_path: Path, *, catalog_commitment=None):
        uid, gid = os.getuid(), os.getgid()
        self.world = World(tmp_path / "w", plan_changes={"guest_uid": uid, "guest_gid": gid}).authorize()
        self.events: list[object] = []
        self.roles_root = tmp_path / "roles"
        self.roles_root.mkdir(mode=0o700)
        self.catalog_commitment = catalog_commitment or self.world.commitment
        self.provisioning = provisioner.OperationalProvisioning(
            self.roles_root, self.world.catalog, PROGRAMS, ReleaseInputs(*("3" * 64,) * 5), b"model bootstrap",
            ModelInputPins(*("4" * 64,) * 4), {"worker.py": "5" * 64}, self.world.plan.phase,
        )

    def supervise(self, *, database, inspect, route, port, postgres_uid):
        assert (port, postgres_uid) == (self.world.plan.postgres_port, self.world.plan.postgres_uid)
        self.events.append(("supervise", route.database))

        @contextmanager
        def open_admin():
            yield Admin(route)

        return open_admin, lambda: True

    def publish(self, *, prepared, database, route, mounts, credentials, catalog_identity):
        self.events.append("publish")
        credentials.verify()
        assert route == ROUTE and catalog_identity == self.world.catalog and database == self.world.database
        assert set(mounts) == {"rank", "grade", "model"} and all(path.is_dir() for path in mounts["rank"].values())
        self.mounts = mounts
        return provisioner.OperationalCatalog(self.catalog_commitment, {"rank": "rank-grant", "grade": "grade-grant"},
                                              FILES)

    def bind(self, **changes):
        arguments = dict(database_plan=self.world.plan, engine={"inspect": lambda _i: {}},
                         provisioning=self.provisioning, publish_catalog=self.publish,
                         measure_guest_owners=lambda *_: OWNERS, supervise=self.supervise) | changes
        return provisioner.bind_operational_provisioner(**arguments)

    def prepared(self):
        w = self.world
        return prepare_primary(w.ledger, decision_raw=w.decision, expected_decision=digest_bytes(w.decision),
                               runtime_envelope=w.envelope, review_receipt=w.review, expected_cohort=w.cohort,
                               source=w.source)

    def primitives(self):
        events = self.events

        def bootstrap(connection, *, credentials, verify_owned_database):
            events.append("bootstrap")
            return ROUTE

        def retire(connection, *, route, verify_owned_database, now, pause):
            events.append("retire-publisher")

        def admit(connection, *, route, catalog_identity, verify_owned_database):
            events.append("admit-rank")

        def binders(**kwargs):
            events.append("bind-role-provisioner")

            def provision(prepared, database, world):
                events.append("stage-rank")
                self.staged = world
                return "offer"

            def bind_controls(prepared, lease, *, approve_grade, issue_admission):
                events.append("bind-controls")
                self.bound = approve_grade, issue_admission
                self.staged.publication.admit_rank()
                return "controls"

            return provision, bind_controls

        def admission(**kwargs):
            self.admission = kwargs
            return "issue-admission"

        return (patch.object(provisioner, "prepare_generated_postgres", bootstrap),
                patch.object(provisioner, "retire_generated_publisher", retire),
                patch.object(provisioner, "admit_generated_rank", admit),
                patch.object(provisioner, "bind_heldout_role_provisioner", binders),
                patch.object(provisioner, "bind_heldout_model_admission", admission))


@pytest.mark.parametrize(("changes", "code"), [
    ({"publish_catalog": None}, "w5_heldout_operational_catalog_publisher_unavailable"),
    ({"provisioning": None}, "w5_heldout_operational_provisioning_unavailable"),
    ({"measure_guest_owners": None}, "w5_heldout_operational_provisioning_unavailable"),
])
def test_unavailable_inputs_refuse_in_require_available(tmp_path, changes, code):
    harness = Harness(tmp_path)
    with pytest.raises(ValueError, match=code):
        harness.bind(**changes).require_available()
    assert not harness.events and not harness.world.spent()


def test_roles_root_and_phase_are_checked_before_any_setup(tmp_path):
    harness = Harness(tmp_path)
    (harness.roles_root / "stale").mkdir()
    with pytest.raises(ValueError, match="w5_heldout_operational_roles_root"):
        harness.bind().require_available()
    (harness.roles_root / "stale").rmdir()
    harness.roles_root.chmod(0o755)
    with pytest.raises(ValueError, match="w5_authority_root_mode"):
        harness.bind().require_available()
    harness.roles_root.chmod(0o700)
    harness.provisioning = replace(harness.provisioning, attempt_id="other-phase")
    with pytest.raises(ValueError, match="w5_heldout_operational_phase"):
        harness.bind().require_available()
    assert not harness.events


def test_provision_bootstraps_allocates_publishes_and_retires_before_the_offer(tmp_path):
    harness = Harness(tmp_path)
    bound = harness.bind()
    patches = harness.primitives()
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        bound.require_available()
        prepared = harness.prepared()
        with pytest.raises(ValueError, match="w5_heldout_operational_provision_order"):
            bound.bind_guest_controls(prepared, None, None)
        assert bound.provision_rank(prepared, harness.world.database) == "offer"
        assert harness.events == ["bind-role-provisioner", ("supervise", "postgres"), "bootstrap",
                                  ("supervise", "w5_synthetic"), "publish", "retire-publisher", "stage-rank"]
        world = harness.staged
        assert world.mounts == harness.mounts and world.commitment == harness.world.commitment
        assert world.publication.route == ROUTE and world.publication.files == FILES
        assert {path.parent for paths in world.mounts.values() for path in paths.values()} == {harness.roles_root}
        with pytest.raises(ValueError, match="w5_heldout_operational_provision_order"):
            bound.provision_rank(prepared, harness.world.database)
        lease = SimpleNamespace(rank_approval_sha256="9" * 64)
        grade_approval = object()
        assert bound.bind_guest_controls(prepared, lease, grade_approval) == "controls"
    assert harness.events[-2:] == ["bind-controls", "admit-rank"]
    assert harness.bound == (grade_approval, "issue-admission")
    # No model approval on this wire: the hook only re-checks the lease's rank pin and ignores the request.
    # The ``"8" * 64`` case is unreachable through ``bind_controls``; it pins the guard itself.
    confirm = harness.admission["confirm_model_authorization"]
    assert confirm("9" * 64, "request") is True and confirm("9" * 64, "other") is True
    assert confirm("8" * 64, "request") is False
    harness.admission["verify_commitment"](harness.world.commitment)
    with pytest.raises(ValueError, match="w5_heldout_operational_commitment"):
        harness.admission["verify_commitment"](replace(harness.world.commitment, cohort="other"))


def test_substituted_catalog_commitment_refuses_before_retirement_or_rank_offer(tmp_path):
    harness = Harness(tmp_path, catalog_commitment=InputCommitment("substituted", *("6" * 64,) * 4))
    bound = harness.bind()
    patches = harness.primitives()
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        bound.require_available()
        with pytest.raises(ValueError, match="w5_heldout_operational_catalog"):
            bound.provision_rank(harness.prepared(), harness.world.database)
    assert "retire-publisher" not in harness.events and "stage-rank" not in harness.events


def test_database_readiness_and_scope_closure_use_the_owned_bootstrap_route(tmp_path):
    harness = Harness(tmp_path)
    bound = harness.bind()
    bound.await_database_ready(harness.world.database)
    assert harness.events == [("supervise", BOOTSTRAP_ROUTE.database)]
    assert isinstance(bound.close_scope, provisioner.StudyScopeCloser)
    assert (bound.close_scope.port, bound.close_scope.postgres_uid) == (harness.world.plan.postgres_port,
                                                                       harness.world.plan.postgres_uid)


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
