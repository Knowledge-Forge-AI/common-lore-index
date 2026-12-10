"""Exercise the operational held-out caller with an in-process disposable-engine fixture; no Docker."""

import ast
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest

from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from retrieval_w5_matched_inputs import InputCommitment
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from w5_docker_role_launcher import DatabaseAttachment
from w5_native_model_runner import ModelInputPins
from w5_native_postgres_admission import LABEL, TEMPORARY_FILESYSTEMS
from w5_native_role_inspection import ROLE_MOUNTS, SHARED_RANK_GRADE_ROOTS
from w5_postgres_grade_transition import StudyDatabase
from w5_retirement_attachment_draft import Endpoint
from w5_retirement_runtime_authority_draft import endpoint_sha256
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template, role_command_template_sha256
import run_w5_heldout_primary as entry
import w5_heldout_native_owner as owner
import w5_heldout_operational_caller as caller

TOOLS = Path(caller.__file__).resolve().parent


def sha(raw):
    return sha256(raw).hexdigest()


class World:
    """One disposable owner world; the maintainer replies from a separate in-test view."""

    def __init__(self, root, *, envelope_pins=None, plan_changes=None, source=("1" * 40, "2" * 40)):
        self.root = root
        root.mkdir(mode=0o700, exist_ok=True)
        self.events, self.row, self.extra, self.ranked, self.grade_approvals = [], {}, {}, [], []
        command = ("--pull", "never", "--platform", "linux/arm64", "sha256:" + "1" * 64, "-c", "fixture")
        self.plan = replace(owner.HeldOutDatabasePlan(
            command[-3], "rc010-w5-operational-fixture", command, sha(canonical_bytes(command)), (),
            5432, 500, "sha256:" + "2" * 64, 1000, 1000,
        ), **(plan_changes or {}))
        self.database = DatabaseAttachment("a" * 64, self.plan.image, self.plan.phase, self.plan.command[-2:], ())
        self.commitment = InputCommitment("operational-fixture", *("3" * 64,) * 4)
        self.cohort = digest_json(asdict(self.commitment))
        self.source = source
        self.catalog = digest_bytes(b"operational catalog")
        self.bootstrap = b"operational role bootstrap"
        rank_source = "4" * 64
        self.template = role_command_template(
            role="rank", bootstrap=self.bootstrap, bootstrap_sha256=sha(self.bootstrap),
            source_sha256="sha256:" + rank_source, policy_sha256="5" * 64, mode="held_out", credential="fixture-pass",
        )
        self.witness = MatchedRuntimeWitness(rank_source, role_command_template_sha256(self.template),
                                             "6" * 64, "7" * 64, "8" * 64, "9" * 64, "a" * 64)
        self.split = SplitRuntimeAuthority(PostgresAuthority("b" * 64, "fixture_rank"),
                                           PostgresAuthority("c" * 64, "fixture_grade"), "d" * 64)
        self.pins = {
            "protocol": "sha256:" + "e" * 64, "input_commitment": self.cohort,
            "rank_source": "sha256:" + rank_source, "grade_source": "sha256:" + "f" * 64,
            "rank_command_shape": reviewed_command_shape_sha256(self.template, "rank"),
            "grade_command_shape": "sha256:" + "1" * 64, "release_wheel": "sha256:" + self.split.release_artifact_sha256,
            "oci_archive": "sha256:" + self.witness.runtime_archive_sha256,
            "model": "sha256:" + self.witness.artifact_profile_sha256, "model_bootstrap": "sha256:" + "2" * 64,
            "model_requirements": "sha256:" + self.witness.requirements_sha256,
            "model_source_manifest": "sha256:" + "3" * 64, "worker_closure": "sha256:" + self.witness.worker_source_sha256,
            "publication_recipe": "sha256:" + self.witness.publication_recipe_sha256,
            "owner_plan": digest_json(asdict(self.plan)),
        } | (envelope_pins or {})
        self.route = StudyDatabase("fixture", "fixture_admin", 160015)
        self.endpoint = self.live_endpoint = Endpoint(self.database.identity(), 140, 1, (1, 2, self.plan.postgres_uid, 4))
        self.ledger = self.private("ledger")
        self.mounts: dict[str, dict[str, Path]] = {}
        for role, (readable, writable) in ROLE_MOUNTS.items():
            self.mounts[role] = {}
            for target in readable | writable:
                directory = "shared" if role in ("rank", "grade") and target in SHARED_RANK_GRADE_ROOTS else role
                path = root / "roles" / directory / target.removeprefix("/")
                path.mkdir(parents=True, exist_ok=True)
                self.mounts[role][target] = path
        self.reply = {"rank_sha256": None, "retirement_sha256": None, "observation_sha256": None}
        self.on_rank_reply = None
        self.grade_reply = {}
        self.expected_grade_plan = "1" * 64  # the maintainer's own computation, never read from an observation

    def private(self, name):
        path = self.root / name
        path.mkdir(mode=0o700)
        return path

    def authorize(self, name="authorization", outbox="outbox", *, decision_changes=None, manifest_changes=None,
                  review_changes=None, extra_members=None):
        self.authorization, self.outbox = self.private(name), self.private(outbox)
        self.envelope = canonical_bytes({"schema": "cloe-w5-heldout-runtime-v1", "commit": "1" * 40, "tree": "2" * 40,
                                         "cohort_sha256": self.cohort, "pins": self.pins})
        self.review = canonical_bytes({
            "schema": "cloe-w5-heldout-runtime-review-v1", "runtime_envelope_sha256": digest_bytes(self.envelope),
            "review_result_sha256": digest_bytes(b"fixture review result"), "verdict": "pass",
        } | (review_changes or {}))
        info = self.ledger.stat()
        self.decision = canonical_bytes({
            "schema": "cloe-w5-heldout-primary-activation-v1", "runtime_envelope_sha256": digest_bytes(self.envelope),
            "review_receipt_sha256": digest_bytes(self.review), "cohort_sha256": self.cohort,
            "ledger_device": info.st_dev, "ledger_inode": info.st_ino, "max_attempts": 1,
        } | (decision_changes or {}))
        plan = asdict(self.plan)
        self.manifest = canonical_bytes({"schema": caller.LAUNCH_SCHEMA, "cohort_sha256": self.cohort,
                                         "database_plan": plan} | (manifest_changes or {}))
        members = {"runtime_envelope": self.envelope, "review_receipt": self.review,
                   "review_result": b"fixture review result", "activation_decision": self.decision,
                   "launch_manifest": self.manifest}
        for key, raw in members.items():
            (self.authorization / caller.STATIC_MEMBERS[key]).write_bytes(raw)
        for name, raw in (extra_members or {}).items():
            (self.authorization / name).write_bytes(raw)
        self.digests = {key: digest_bytes(raw) for key, raw in members.items()}
        return self

    def inputs(self, **changes):
        return caller.load_operational_inputs(**({
            "authorization": self.authorization, "ledger": self.ledger, "outbox": self.outbox,
            "digests": self.digests, "expected_cohort": self.cohort,
        } | changes))

    # Disposable engine ---------------------------------------------------------------------------------------
    def engine(self):
        plan, database, row = self.plan, self.database, self.row

        def create_database(argv):
            assert not row and argv[0] == "--name" and argv[2:4] == ("--label", f"{LABEL}={plan.phase}")
            row.update({
                "Id": database.identifier, "Image": plan.image, "Name": "/" + argv[1], "RestartCount": 0,
                "Config": {"User": "postgres", "Entrypoint": ["/bin/sh"], "Cmd": list(database.command),
                           "Env": [], "Labels": {LABEL: plan.phase}},
                "HostConfig": {
                    "NetworkMode": "none", "PortBindings": {}, "PublishAllPorts": False, "ReadonlyRootfs": True,
                    "Privileged": False, "CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges=true"],
                    "Tmpfs": {target: ",".join(sorted(options)) for target, options in TEMPORARY_FILESYSTEMS.items()},
                    "AutoRemove": False, "RestartPolicy": {"Name": "no"},
                },
                "NetworkSettings": {"Ports": {}, "Networks": {}}, "Mounts": [],
                "State": {"Status": "created", "Running": False, "Pid": 0, "ExitCode": 0, "Dead": False,
                          "Error": "", "OOMKilled": False},
            })
            self.events.append("database-created")
            return database.identifier

        def inspect(identifier):
            if identifier in self.extra:
                return deepcopy(self.extra[identifier])
            assert identifier == database.identifier and row
            return deepcopy(row)

        def state(status, running, pid, event):
            def change(identifier):
                row["State"].update(Status=status, Running=running, Pid=pid)
                self.events.append(event)
            return change

        def remove(identifier):
            row.clear()
            self.events.append("database-removed")

        return dict(create_database=create_database, inspect=inspect, start=state("running", True, 140, "database-started"),
                    stop=state("exited", False, 0, "database-stopped"), remove=remove,
                    wait=lambda identifier: 0,
                    census=lambda: ({database.identifier} if row else set()) | set(self.extra))

    def guest(self, name, labels):
        identifier = sha(name.encode())
        self.extra[identifier] = {"Id": identifier, "Name": name, "Image": self.plan.sdk_image,
                                  "Config": {"Labels": labels}, "State": {"Status": "created", "Running": False}}

    # Provisioner and maintainer --------------------------------------------------------------------------------
    def provisioner(self, *, template=None, mounts=None):
        def provision(prepared, current):
            self.events.append("rank-offer")
            rank = MatchedLaunchPlan(
                self.commitment, "held_out", prepared.activation.decision_sha256.removeprefix("sha256:"),
                self.pins["protocol"].removeprefix("sha256:"), self.witness, (1, 2), (1, 3), (1, 4), (1, 5),
                split_runtime=self.split,
            )
            self.ranked.append(rank)
            return owner.HeldOutRankOffer(self.route, mounts or self.mounts, canonical_bytes(asdict(rank)),
                                          template or self.template, self.commitment, self.witness, self.catalog)

        def bind(prepared, lease, grade_approval):
            self.events.append("bind-approved-controls")
            self.grade_approvals.append(grade_approval)
            noop = lambda *_, **__: None  # noqa: E731
            return owner.HeldOutGuestControls(sha(self.bootstrap), b"model bootstrap", ModelInputPins(*("5" * 64,) * 4),
                                              {}, self.plan.phase, noop, noop, noop, noop, "7" * 64, (1000, 1))

        return caller.OperationalProvisioner(lambda: None, lambda _database: self.events.append("database-ready"),
                                             provision, bind)

    def maintainer_pause(self, _seconds):
        """The maintainer's separate view: answer each published observation once."""
        if (self.outbox / caller.RANK_OBSERVATION).exists() and not (self.authorization / caller.RANK_PINS).exists():
            self.events.append("approve-rank")
            observation = (self.outbox / caller.RANK_OBSERVATION).read_bytes()
            rank = self.ranked[-1]
            scope = canonical_bytes({"schema": "cloe-w5-retirement-scope-v1", "launch_sha256": rank.identity(),
                                     "attachment_sha256": self.endpoint.attachment_sha256,
                                     "catalog_identity": self.catalog, **asdict(self.route)})
            retirement = canonical_bytes({"schema": "cloe-w5-retirement-runtime-v1", "scope_sha256": sha(scope),
                                          "endpoint_sha256": endpoint_sha256(self.endpoint)})
            (self.authorization / "retirement-runtime.json").write_bytes(retirement)
            (self.authorization / "retirement-scope.json").write_bytes(scope)
            reply = {"schema": "cloe-w5-heldout-rank-pins-v1", "observation_sha256": digest_bytes(observation),
                     "rank_sha256": rank.identity(), "retirement_sha256": sha(retirement)}
            reply |= {key: value for key, value in self.reply.items() if value is not None}
            (self.authorization / caller.RANK_PINS).write_bytes(canonical_bytes(reply))
            if self.on_rank_reply is not None:
                self.on_rank_reply()
        elif (self.outbox / caller.GRADE_OBSERVATION).exists() and not (self.authorization / caller.GRADE_APPROVAL).exists():
            observation = (self.outbox / caller.GRADE_OBSERVATION).read_bytes()
            reply = {"schema": "cloe-w5-heldout-grade-approval-v1", "observation_sha256": digest_bytes(observation),
                     "grade_plan_sha256": self.expected_grade_plan} | self.grade_reply
            (self.authorization / caller.GRADE_APPROVAL).write_bytes(canonical_bytes(reply))

    def run(self, inputs=None, *, provisioner=None, source=None, reply_timeout=5):
        clock = iter(range(10_000))

        def run_guests(**kwargs):
            with kwargs["owned_runtime"] as lease:
                assert lease.rank_approval_sha256 == self.ranked[-1].identity()
            self.events.append("dispatch-bound-guests")
            return b"terminal:" + self.grade_approvals[-1]("1" * 64, "2" * 64, "3" * 64).encode("ascii")

        def observe(current, *, inspect, port, postgres_uid):
            assert inspect(current.identifier)["State"]["Running"] is True
            self.events.append("observe-endpoint")
            return self.live_endpoint

        with patch.object(owner, "run_docker_native_study", run_guests), patch.object(owner, "observe_endpoint", observe):
            return caller.run_operational_primary(
                inputs or self.inputs(), source=source or self.source, provisioner=provisioner or self.provisioner(),
                engine=self.engine(), docker=Path("/fixture/docker"), socket=Path("/fixture/socket"),
                wait_timeout=1, controller_timeout=1, reply_timeout=reply_timeout,
                now=lambda: float(next(clock)), pause=self.maintainer_pause,
            )

    def spent(self):
        return {path.name: path.read_bytes() for path in self.ledger.iterdir()}

    def assert_closed_before_grade(self):
        assert not self.row and "dispatch-bound-guests" not in self.events
        assert not any(self.mounts["grade"]["/controls"].iterdir())
        assert not any(self.mounts["grade"]["/assessment"].iterdir())


SETUP = ["database-created", "database-started", "database-ready", "rank-offer", "observe-endpoint", "approve-rank"]


def test_primary_binds_maintainer_pins_after_quiet_setup_and_before_dispatch(tmp_path):
    world = World(tmp_path / "w").authorize()
    assert world.run() == b"terminal:" + b"1" * 64
    assert world.events == [*SETUP, "observe-endpoint", "bind-approved-controls", "dispatch-bound-guests",
                            "database-stopped", "database-removed"]
    slot, = world.spent()
    assert slot == caller.primary_slot(world.cohort)
    observation = json.loads((world.outbox / caller.RANK_OBSERVATION).read_bytes())
    assert observation["endpoint_sha256"] == endpoint_sha256(world.endpoint)
    assert not {"rank_sha256", "rank_plan_sha256", "retirement_sha256"} & set(observation)
    grade = json.loads((world.outbox / caller.GRADE_OBSERVATION).read_bytes())
    assert grade["rank_observation_sha256"] == digest_bytes((world.outbox / caller.RANK_OBSERVATION).read_bytes())
    assert set(grade) == {"schema", "rank_observation_sha256", "terminal_sha256", "database_sha256"}


@pytest.mark.parametrize(("change", "code"), [
    ({"source": ("3" * 40, "2" * 40)}, "w5_reviewed_runtime:source_changed"),
    ({"plan_changes": {"command": ("--pull", "never", "--platform", "linux/arm64", "sha256:" + "1" * 64, "-c", "altered")}},
     "w5_heldout_operational_owner_plan"),
    ({"envelope_pins": {"owner_plan": "sha256:" + "0" * 64}}, "w5_heldout_operational_owner_plan"),
    ({"decision": {"ledger_inode": 1}}, "w5_heldout_ledger_identity"),
    ({"decision": {"max_attempts": 2}}, "w5_activation:one_attempt"),
    ({"review": {"verdict": "fail"}}, "w5_reviewed_runtime:review_verdict"),
])
def test_stale_source_altered_command_and_decision_drift_refuse_before_setup(tmp_path, change, code):
    world = World(tmp_path / "w", plan_changes=change.get("plan_changes"), envelope_pins=change.get("envelope_pins"))
    if "plan_changes" in change:
        world.pins["owner_plan"] = digest_json(asdict(replace(world.plan, command=World(tmp_path / "x").plan.command)))
    world.authorize(decision_changes=change.get("decision"), review_changes=change.get("review"))
    with pytest.raises(ValueError, match=code):
        world.run(source=change.get("source"))
    assert not world.events and not world.spent() and not any(world.outbox.iterdir())


def test_retagged_image_and_substituted_decision_bytes_refuse_while_loading(tmp_path):
    world = World(tmp_path / "w").authorize(manifest_changes={"database_plan": asdict(replace(
        World(tmp_path / "x").plan, image="postgres:16"))})
    with pytest.raises(ValueError, match="w5_heldout_operational_image_reference"):
        world.inputs()
    world = World(tmp_path / "y").authorize()
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        world.inputs(digests=world.digests | {"activation_decision": digest_bytes(b"substituted decision")})
    assert not world.spent()


def test_retagged_model_pin_refuses_after_spend_without_grade_controls(tmp_path):
    world = World(tmp_path / "w", envelope_pins={"model": "sha256:" + "0" * 64}).authorize()
    spent_before = None
    with pytest.raises(ValueError, match="w5_reviewed_runtime:rank_witness_pins"):
        world.run()
    spent_before = world.spent()
    assert len(spent_before) == 1 and world.events[:len(SETUP)] == SETUP
    world.assert_closed_before_grade()


@pytest.mark.parametrize(("reply", "code"), [
    ({"rank_sha256": "0" * 64}, "rank_plan_binding"),
    ({"retirement_sha256": "0" * 64}, "member_digest_mismatch"),
    ({"observation_sha256": "sha256:" + "0" * 64}, "w5_heldout_rank_pins_observation"),
])
def test_rank_approval_substitution_refuses_with_spent_record_intact(tmp_path, reply, code):
    world = World(tmp_path / "w").authorize()
    world.reply.update(reply)
    with pytest.raises(ValueError, match=code):
        world.run()
    assert len(world.spent()) == 1
    world.assert_closed_before_grade()


def test_observer_drift_and_altered_rank_template_refuse_before_grade_controls(tmp_path):
    world = World(tmp_path / "w").authorize()

    def drift():
        world.live_endpoint = replace(world.endpoint, process_start=2)

    world.on_rank_reply = drift
    with pytest.raises(ValueError, match="w5_retirement_attachment_drift"):
        world.run()
    world.assert_closed_before_grade()
    world = World(tmp_path / "t").authorize()
    altered = (*world.template[:-1], world.template[-1] + "-altered")
    with pytest.raises(ValueError, match="w5_heldout_lease_rank_template"):
        world.run(provisioner=world.provisioner(template=altered))
    world.assert_closed_before_grade()


def test_repeated_reservation_across_distinct_roots_refuses_before_setup(tmp_path):
    world = World(tmp_path / "w").authorize()
    world.run()
    spent = world.spent()
    world.events.clear()
    world.mounts = {role: {target: path.with_name(path.name + "-second") for target, path in paths.items()}
                    for role, paths in world.mounts.items()}
    for paths in world.mounts.values():
        for path in paths.values():
            path.mkdir(exist_ok=True)
    world.pins["grade_command_shape"] = "sha256:" + "4" * 64  # a distinct decision for the same cohort
    world.authorize("authorization-second", "outbox-second")
    with pytest.raises(ValueError, match="w5_heldout_primary_slot_exists"):
        world.run()
    assert not world.events and world.spent() == spent
    replaced = world.ledger.with_name("ledger-original")
    world.ledger.rename(replaced)
    world.ledger.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="w5_heldout_ledger_identity"):
        world.run()
    assert not world.events and not world.spent()
    assert {path.name: path.read_bytes() for path in replaced.iterdir()} == spent


def test_guest_container_before_binding_refuses_and_unrelated_containers_do_not(tmp_path):
    world = World(tmp_path / "w").authorize()
    world.guest("/unrelated-service", {})
    world.run()
    world = World(tmp_path / "g").authorize()
    world.guest("/cloe-w5-rank-" + "0" * 32, {LABEL: world.plan.phase})
    with pytest.raises(ValueError, match="w5_heldout_guest_started_before_binding"):
        world.run()
    assert world.events == ["database-created", "database-started", "database-ready",
                            "database-stopped", "database-removed"]
    world = World(tmp_path / "late").authorize()
    world.on_rank_reply = lambda: world.guest("/other", {LABEL: world.plan.phase})
    with pytest.raises(ValueError, match="w5_heldout_guest_started_before_binding"):
        world.run()
    assert "bind-approved-controls" not in world.events
    world.assert_closed_before_grade()


@pytest.mark.parametrize(("arguments", "code"), [
    ({"manifest_changes": {"fixture_control": {}}}, "w5_heldout_non_operational_launch_manifest"),
    ({"manifest_changes": {"interrupt_after_reservation": True}}, "w5_heldout_non_operational_launch_manifest"),
    ({"manifest_changes": {"schema": "cloe-w5-native-qualification-launch-v1"}}, "w5_heldout_non_operational"),
    ({"decision_changes": {"attempt_binding_sha256": "sha256:" + "0" * 64}}, "w5_heldout_non_operational"),
    ({"decision_changes": {"predecessor_sha256": "sha256:" + "0" * 64}}, "w5_heldout_successor_unsupported"),
    ({"extra_members": {"grant-review-draft.json": b"{}"}}, "w5_heldout_authorization_members"),
    ({"extra_members": {"rank-pins.json": b"{}"}}, "w5_heldout_authorization_members"),
])
def test_qualification_records_generated_grants_and_successors_are_refused(tmp_path, arguments, code):
    world = World(tmp_path / "w").authorize(**arguments)
    with pytest.raises(ValueError, match=code):
        world.run()
    assert not world.events and not world.spent()


def test_qualification_home_and_cohort_and_custody_drift_are_refused(tmp_path):
    from w5_heldout_qualification_owner import create_qualification_home

    home = create_qualification_home(tmp_path / "home")
    world = World(home.root / "w").authorize()
    with pytest.raises(ValueError, match="w5_heldout_qualification_home"):
        world.inputs()
    world = World(tmp_path / "w").authorize()
    with pytest.raises(ValueError, match="w5_heldout_non_operational_cohort"):
        world.inputs(expected_cohort=caller.NATIVE_QUALIFICATION_COHORT)
    with pytest.raises(ValueError, match="w5_heldout_operational_root_overlap"):
        world.inputs(outbox=world.ledger)
    (world.outbox / "stale.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="w5_heldout_outbox_not_empty"):
        world.inputs()
    (world.outbox / "stale.json").unlink()
    world.authorization.chmod(0o755)
    with pytest.raises(ValueError, match="w5_authority_root_mode"):
        world.inputs()
    world.authorization.chmod(0o700)
    inputs = world.inputs()
    world.authorization.chmod(0o750)
    with pytest.raises(ValueError, match="w5_authority_root_mode"):
        world.run(inputs)
    assert not world.events and not world.spent()


def test_outbox_inside_a_guest_root_refuses_before_rank_observation(tmp_path):
    world = World(tmp_path / "w").authorize()
    world.mounts["model"]["/response"] = world.outbox
    with pytest.raises(ValueError, match="w5_heldout_outbox_guest_overlap"):
        world.run()
    assert not any(world.outbox.iterdir()) and len(world.spent()) == 1
    world.assert_closed_before_grade()


def test_grade_approval_binds_the_exact_plan_observation_and_deadline(tmp_path):
    world = World(tmp_path / "w").authorize()
    inputs = world.inputs()
    clock = iter(range(100))
    channel = caller.AuthorizationChannel(inputs.authorization, inputs.authorization_identity, inputs.outbox,
                                          inputs.outbox_identity, 3, lambda: float(next(clock)), lambda _s: None)
    with pytest.raises(TimeoutError, match="w5_heldout_reply_timeout"):
        caller.approve_grade(channel, "sha256:" + "9" * 64, "1" * 64, "2" * 64, "3" * 64)
    (world.outbox / caller.GRADE_OBSERVATION).unlink()
    world.grade_reply = {"grade_plan_sha256": "0" * 64}
    channel = replace(channel, pause=world.maintainer_pause)
    with pytest.raises(ValueError, match="w5_heldout_grade_approval_plan"):
        caller.approve_grade(channel, "sha256:" + "9" * 64, "1" * 64, "2" * 64, "3" * 64)
    for path in (world.outbox / caller.GRADE_OBSERVATION, world.authorization / caller.GRADE_APPROVAL):
        path.unlink()
    world.grade_reply = {"observation_sha256": "sha256:" + "0" * 64}
    with pytest.raises(ValueError, match="w5_heldout_grade_approval_observation"):
        caller.approve_grade(channel, "sha256:" + "9" * 64, "1" * 64, "2" * 64, "3" * 64)


def test_entrypoint_has_no_interruption_switch_and_refuses_before_spending(tmp_path, capsys):
    options = {option for action in entry.build_parser()._actions for option in action.option_strings}
    assert options == {
        "-h", "--help", "--authorization-dir", "--ledger", "--observation-outbox", "--runtime-envelope-sha256",
        "--review-receipt-sha256", "--review-result-sha256", "--activation-decision-sha256",
        "--launch-manifest-sha256", "--cohort-sha256", "--docker", "--docker-socket", "--wait-timeout",
        "--controller-timeout", "--reply-timeout",
    }
    world = World(tmp_path / "w").authorize()
    argv = ["--authorization-dir", str(world.authorization), "--ledger", str(world.ledger),
            "--observation-outbox", str(world.outbox), "--cohort-sha256", world.cohort,
            "--docker", "/fixture/docker", "--docker-socket", "/fixture/socket", "--wait-timeout", "1",
            "--controller-timeout", "1", "--reply-timeout", "1"]
    for key, value in world.digests.items():
        argv += ["--" + key.replace("_", "-") + "-sha256", value]
    with pytest.raises(SystemExit):
        entry.main([*argv, "--interrupt-after-reservation"])
    capsys.readouterr()
    with patch.object(entry, "checkout_source", lambda: world.source):
        assert entry.main(argv) == 1
    assert capsys.readouterr().err.strip() == "matched_input:w5_heldout_operational_publication_unavailable"
    assert not world.spent() and not any(world.outbox.iterdir())
    assert entry.refusal_code(ValueError(f"opened {tmp_path}")) == "w5_heldout_operational_diagnostic_valueerror"


def test_operational_modules_never_load_test_support_or_qualification_owners():
    for name in ("w5_heldout_operational_caller.py", "run_w5_heldout_primary.py"):
        tree = ast.parse((TOOLS / name).read_text(encoding="utf-8"))
        imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        imported |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        assert not any(module and ("test_support" in module or "qualification" in module) for module in imported)
    probe = ("import sys, run_w5_heldout_primary; "
             "print(sorted(m for m in sys.modules if 'test_support' in m or 'native_qualification' in m "
             "or 'heldout_qualification' in m))")
    paths = [str(TOOLS), str(TOOLS.parent / "src" / "main" / "python")]
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True,
                            env={**os.environ, "PYTHONPATH": os.pathsep.join(paths)}, cwd=TOOLS.parent)
    assert result.stdout.strip() == "[]"


def test_pinned_native_qualification_cohort_is_current():
    from w5_native_qualification_authority import native_qualification_commitment

    assert caller.NATIVE_QUALIFICATION_COHORT == digest_json(asdict(native_qualification_commitment()))
