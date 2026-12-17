"""Exercise the operational provisioner; fabricated inputs, no Docker."""

from contextlib import contextmanager
from dataclasses import replace
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import RECIPE, TOOLS, World, published_files
from retrieval_supplement_primitives import digest_bytes
from retrieval_w5_matched_inputs import InputCommitment
from w5_generated_postgres_bootstrap import BOOTSTRAP_ROUTE
from w5_heldout_operational_provisioning import load_operational_provisioning
from src.test.unit.python.tools.w5_rank_evidence_fixtures import provisioning_v5
from w5_heldout_prepare_primary import prepare_primary
from w5_heldout_reviewed_runtime import bind_reviewed_runtime
from w5_heldout_role_programs import DeferredGradeProgram, OperationalRoleStager
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_postgres_grade_transition import StudyDatabase
import w5_heldout_operational_provisioner as provisioner

ROUTE = StudyDatabase("w5_synthetic", "postgres", 160016)
FILES = published_files()
OWNERS = ObservedGuestOwnership((1, 3), (1, 4), (1, 5), (1, 6), (1, 1), (1, 2), (1, 8), (1, 7))
RETIREMENT = "4" * 64


@pytest.fixture(autouse=True)
def archive_checks(monkeypatch):
    """The archive check is proved in ``w5_heldout_release_identity``; here it is recorded (World's is fabricated)."""
    checks: list[tuple] = []
    monkeypatch.setattr(provisioner, "verify_runtime_archive", lambda *args: checks.append(args))
    return checks


class Admin:
    autocommit = True

    def __init__(self, route):
        self.route = route

    def execute(self, query, params=None):
        assert "current_database" in query
        return SimpleNamespace(fetchone=lambda: (self.route.database, self.route.supervisor, self.route.supervisor,
                                                 self.route.server_version_number, True))


class Harness:
    def __init__(self, tmp_path: Path, *, catalog_commitment=None, files=FILES):
        uid, gid = os.getuid(), os.getgid()
        self.world = World(tmp_path / "w", plan_changes={"guest_uid": uid, "guest_gid": gid}).authorize()
        self.events: list[object] = []
        self.files = files
        self.stager = OperationalRoleStager(self.verify_programs, self.stage_programs, self.grade_program)
        self.roles_root = tmp_path / "roles"
        self.roles_root.mkdir(mode=0o700)
        self.catalog_commitment = catalog_commitment or self.world.commitment
        self.provisioning = self.load()

    def load(self, **changes):
        w = self.world
        return load_operational_provisioning(
            provisioning_v5(w, roles_root=str(self.roles_root), **changes), plan=w.plan, repo=TOOLS.parent,
            avoid=(w.authorization, w.ledger, w.outbox),
        ).provisioning

    def reviewed(self):
        w = self.world
        return bind_reviewed_runtime(w.envelope, w.review, expected_cohort=w.cohort, source=w.source)

    def supervise(self, *, database, inspect, route, port, postgres_uid):
        assert (port, postgres_uid) == (self.world.plan.postgres_port, self.world.plan.postgres_uid)
        self.events.append(("supervise", route.database))

        @contextmanager
        def open_admin():
            yield Admin(route)

        return open_admin, lambda: True

    def publish(self, *, prepared, database, route, mounts, credentials, catalog_identity, guest_uid, guest_gid):
        self.events.append("publish")
        assert (guest_uid, guest_gid) == (self.world.plan.guest_uid, self.world.plan.guest_gid)
        credentials.verify()
        assert route == ROUTE and catalog_identity == self.world.catalog and database == self.world.database
        assert set(mounts) == {"rank", "grade", "model"} and all(path.is_dir() for path in mounts["rank"].values())
        self.mounts = mounts
        return provisioner.OperationalCatalog(self.catalog_commitment, {"rank": "rank-grant", "grade": "grade-grant"},
                                              self.files)

    def bind(self, **changes):
        arguments = dict(database_plan=self.world.plan, engine={"inspect": lambda _i: {}},
                         provisioning=self.provisioning, publish_catalog=self.publish,
                         measure_guest_owners=lambda *_: OWNERS, role_programs=self.stager,
                         inspect_image=lambda _image: b"[]", supervise=self.supervise) | changes
        return provisioner.bind_operational_provisioner(**arguments)

    def verify_programs(self, reviewed):
        assert reviewed.pins["owner_plan"] == self.world.pins["owner_plan"]
        self.events.append("verify-role-programs")

    def grade_program(self, *, mounts, guest_uid, guest_gid):
        self.events.append("grade-program")
        return DeferredGradeProgram(self.roles_root, lambda: self.events.append("stage-grade"))

    def stage_programs(self, *, mounts, guest_uid, guest_gid):
        assert (guest_uid, guest_gid) == (self.world.plan.guest_uid, self.world.plan.guest_gid)
        assert all(not any(path.iterdir()) for paths in mounts.values() for path in paths.values())
        self.events.append("stage-role-programs")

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
    ({"role_programs": None}, "w5_heldout_operational_role_programs_unavailable"),
    ({"role_programs": lambda **_: None}, "w5_heldout_operational_role_programs_unavailable"),
    ({"publish_catalog": None, "role_programs": None}, "w5_heldout_operational_catalog_publisher_unavailable"),
    ({"provisioning": None}, "w5_heldout_operational_provisioning_unavailable"),
    ({"measure_guest_owners": None}, "w5_heldout_operational_provisioning_unavailable"),
    ({"inspect_image": None}, "w5_heldout_operational_release_identity_unavailable"),
])
def test_unavailable_inputs_refuse_in_require_available(tmp_path, changes, code):
    harness = Harness(tmp_path)
    with pytest.raises(ValueError, match=code):
        harness.bind(**changes).require_available(harness.reviewed())
    assert not harness.events and not harness.world.spent()


def test_the_runtime_archive_is_checked_against_the_pin_and_plan_before_the_stager(tmp_path, archive_checks,
                                                                                  monkeypatch):
    harness = Harness(tmp_path)
    inspect = lambda _image: b"[]"
    harness.bind(inspect_image=inspect).require_available(harness.reviewed())
    assert archive_checks == [(harness.provisioning.archive_path, harness.world.pins["oci_archive"],
                               harness.world.plan, inspect)]
    assert harness.events == ["verify-role-programs"]

    def refuse(*_args):
        raise ValueError("matched_input:w5_heldout_release_archive_digest")

    monkeypatch.setattr(provisioner, "verify_runtime_archive", refuse)
    (tmp_path / "second").mkdir()
    second = Harness(tmp_path / "second")
    with pytest.raises(ValueError, match="w5_heldout_release_archive_digest"):
        second.bind().require_available(second.reviewed())
    assert not second.events and not second.world.spent()


def test_publisher_is_required_only_after_the_provisioning_matches_the_envelope(tmp_path):
    harness = Harness(tmp_path)
    harness.provisioning = replace(harness.provisioning, model_bootstrap=b"retagged model bootstrap")
    with pytest.raises(ValueError, match="w5_heldout_model_identity_inputs"):
        harness.bind(publish_catalog=None).require_available(harness.reviewed())
    with pytest.raises(ValueError, match="w5_heldout_operational_reviewed_runtime"):
        harness.bind().require_available("reviewed")
    assert not harness.events and not harness.world.spent()


def test_roles_root_and_phase_are_checked_before_any_setup(tmp_path):
    harness = Harness(tmp_path)
    (harness.roles_root / "stale").mkdir()
    with pytest.raises(ValueError, match="w5_heldout_operational_roles_root"):
        harness.bind().require_available(harness.reviewed())
    (harness.roles_root / "stale").rmdir()
    harness.roles_root.chmod(0o755)
    with pytest.raises(ValueError, match="w5_authority_root_mode"):
        harness.bind().require_available(harness.reviewed())
    harness.roles_root.chmod(0o700)
    harness.provisioning = replace(harness.provisioning, attempt_id="other-phase")
    with pytest.raises(ValueError, match="w5_heldout_operational_phase"):
        harness.bind().require_available(harness.reviewed())
    assert not harness.events


def test_provision_bootstraps_allocates_publishes_and_retires_before_the_offer(tmp_path):
    harness = Harness(tmp_path)
    bound = harness.bind()
    patches = harness.primitives()
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        with pytest.raises(ValueError, match="w5_heldout_operational_owner_order"):
            bound.observed_owners()
        bound.require_available(harness.reviewed())
        with pytest.raises(ValueError, match="w5_heldout_operational_reviewed_runtime"):
            bound.require_available(harness.reviewed())
        prepared = harness.prepared()
        with pytest.raises(ValueError, match="w5_heldout_operational_provision_order"):
            bound.bind_guest_controls(prepared, None, None, RETIREMENT)
        assert bound.provision_rank(prepared, harness.world.database) == "offer"
        assert harness.events == ["verify-role-programs", "bind-role-provisioner", ("supervise", "postgres"),
                                  "bootstrap",
                                  "stage-role-programs", ("supervise", "w5_synthetic"), "publish",
                                  "retire-publisher", "stage-rank"]
        world = harness.staged
        assert world.mounts == harness.mounts and world.commitment == harness.world.commitment
        assert world.publication.route == ROUTE and world.publication.files == harness.files
        assert {path.parent for paths in world.mounts.values() for path in paths.values()} == {harness.roles_root}
        with pytest.raises(ValueError, match="w5_heldout_operational_provision_order"):
            bound.provision_rank(prepared, harness.world.database)
        lease = SimpleNamespace(rank_approval_sha256="9" * 64)
        grade_approval = object()
        assert bound.bind_guest_controls(prepared, lease, grade_approval, RETIREMENT) == "controls"
        with pytest.raises(ValueError, match="w5_heldout_operational_provision_order"):
            bound.bind_guest_controls(prepared, lease, grade_approval, RETIREMENT)
    assert harness.events[-2:] == ["bind-controls", "admit-rank"]
    assert harness.bound == (grade_approval, "issue-admission")
    # No per-request maintainer reply: the hook requires the lease's rank pin and a well-formed request digest.
    # The ``"8" * 64`` case is unreachable through ``bind_controls``; it pins the guard itself.
    confirm = harness.admission["confirm_model_authorization"]
    request = "sha256:" + "6" * 64
    assert confirm("9" * 64, request) is True and confirm("9" * 64, "request") is False
    assert confirm("8" * 64, request) is False
    harness.admission["verify_commitment"](harness.world.commitment)
    with pytest.raises(ValueError, match="w5_heldout_operational_commitment"):
        harness.admission["verify_commitment"](replace(harness.world.commitment, cohort="other"))


def test_substituted_catalog_commitment_refuses_before_retirement_or_rank_offer(tmp_path):
    harness = Harness(tmp_path, catalog_commitment=InputCommitment("substituted", *("6" * 64,) * 4))
    bound = harness.bind()
    patches = harness.primitives()
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        bound.require_available(harness.reviewed())
        with pytest.raises(ValueError, match="w5_heldout_operational_catalog"):
            bound.provision_rank(harness.prepared(), harness.world.database)
    assert "retire-publisher" not in harness.events and "stage-rank" not in harness.events


@pytest.mark.parametrize("files", [
    published_files(replace(RECIPE, postgres_graph="other-graph")),
    published_files(max_projected_files=1),
    published_files(graph_id="other-graph"),
    replace(FILES, recipe=FILES.recipe + b" "),
])
def test_publication_off_the_reviewed_inputs_refuses_after_publication_before_retirement(tmp_path, files):
    """D1: the published recipe and profile must carry the pinned graphs and fixed parameters."""
    harness = Harness(tmp_path, files=files)
    bound = harness.bind()
    patches = harness.primitives()
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        bound.require_available(harness.reviewed())
        with pytest.raises(ValueError, match="w5_heldout_operational_publication_inputs"):
            bound.provision_rank(harness.prepared(), harness.world.database)
    assert "publish" in harness.events and "retire-publisher" not in harness.events
    assert "stage-rank" not in harness.events


def test_a_different_random_job_id_is_not_refused(tmp_path):
    """D1: a per-run result digest is reported and bound by the rank plan, never compared with a pin."""
    harness = Harness(tmp_path, files=published_files(replace(RECIPE, postgres_result_sha256="0" * 64)))
    bound = harness.bind()
    patches = harness.primitives()
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        bound.require_available(harness.reviewed())
        assert bound.provision_rank(harness.prepared(), harness.world.database) == "offer"
    assert harness.events[-2:] == ["retire-publisher", "stage-rank"]


def test_role_program_verification_refuses_before_the_spend(tmp_path):
    harness = Harness(tmp_path)

    def refuse(reviewed):
        raise ValueError("matched_input:w5_heldout_role_programs_rank_source")

    harness.stager = replace(harness.stager, verify=refuse)
    with pytest.raises(ValueError, match="w5_heldout_role_programs_rank_source"):
        harness.bind().require_available(harness.reviewed())
    assert not harness.events and not harness.world.spent()


def test_reservation_must_rebind_the_verified_envelope_and_owners_are_measured_once(tmp_path):
    harness = Harness(tmp_path)
    bound = harness.bind()
    patches = harness.primitives()
    with patches[0], patches[1], patches[2], patches[3], patches[4]:
        bound.require_available(harness.reviewed())
        prepared = harness.prepared()
        with pytest.raises(ValueError, match="w5_heldout_operational_reviewed_runtime"):
            bound.provision_rank(replace(prepared, runtime=replace(prepared.runtime, commit="9" * 40)),
                                 harness.world.database)
        assert harness.events == ["verify-role-programs", "bind-role-provisioner"]
    calls = []

    def measure(runtime, mounts):
        calls.append(runtime)
        return OWNERS

    captured = {}

    def binders(**kwargs):
        captured.update(kwargs)
        return (lambda prepared, database, world: "offer"), None

    (tmp_path / "second").mkdir()
    harness = Harness(tmp_path / "second")
    bound = harness.bind(measure_guest_owners=measure)
    patches = harness.primitives()
    with patches[0], patches[1], patches[2], patch.object(provisioner, "bind_heldout_role_provisioner", binders):
        bound.require_available(harness.reviewed())
        wrapped = captured["measure_guest_owners"]
        runtime = SimpleNamespace(database=harness.world.database.identifier)
        with pytest.raises(ValueError, match="w5_heldout_operational_owner_order"):
            wrapped(runtime, {})
        assert bound.provision_rank(harness.prepared(), harness.world.database) == "offer"
        with pytest.raises(ValueError, match="w5_heldout_operational_owner_order"):
            wrapped(SimpleNamespace(database="b" * 64), {})
        assert wrapped(runtime, {}) == OWNERS and bound.observed_owners() == OWNERS
        with pytest.raises(ValueError, match="w5_heldout_operational_owner_order"):
            wrapped(runtime, {})
    assert calls == [runtime]


def test_database_readiness_and_scope_closure_use_the_owned_bootstrap_route(tmp_path):
    harness = Harness(tmp_path)
    bound = harness.bind()
    bound.await_database_ready(harness.world.database)
    assert harness.events == [("supervise", BOOTSTRAP_ROUTE.database)]
    assert isinstance(bound.close_scope, provisioner.StudyScopeCloser)
    assert (bound.close_scope.port, bound.close_scope.postgres_uid) == (harness.world.plan.postgres_port,
                                                                       harness.world.plan.postgres_uid)
