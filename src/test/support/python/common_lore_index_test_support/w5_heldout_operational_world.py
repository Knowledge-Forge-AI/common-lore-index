"""One disposable operational held-out owner world for the caller unit tests; no Docker, no network.

The maintainer replies from a separate in-test view. Only fabricated inputs are used.
"""

from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from retrieval_public_text_sources import closure_identity
from retrieval_semantic_generator_artifacts import derive_offline_requirements
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from retrieval_w5_matched_inputs import InputCommitment
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from w5_docker_role_launcher import DatabaseAttachment
from w5_heldout_grade_disclosure import GradeDisclosure, witness_retirement
from w5_heldout_publication_inputs import projection_limits, publication_inputs_sha256, read_publication_program
from w5_heldout_rank_disclosure import RankDisclosure, recipe_sha256
from w5_heldout_study_inputs import HELDOUT_GRAPH
from w5_retained_publication_runtime import PublicationRecipe
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_native_control_issuer import PublicationFiles
from w5_native_custody_base import ConfigurationGrant
from w5_heldout_study_scope import ScopeClosure
from w5_native_model_runner import ModelInputPins
from w5_native_postgres_admission import LABEL, TEMPORARY_FILESYSTEMS
from w5_native_role_inspection import ROLE_MOUNTS, SHARED_RANK_GRADE_ROOTS
from w5_postgres_grade_transition import StudyDatabase
from w5_retirement_attachment_draft import Endpoint
from w5_retirement_runtime_authority_draft import endpoint_sha256
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template, role_command_template_sha256
import w5_heldout_native_owner as owner
import w5_heldout_operational_caller as caller


TOOLS = Path(caller.__file__).resolve().parent
RUNTIME_V1 = "cloe-w5-heldout-runtime-v1"
RUNTIME_V2 = "cloe-w5-heldout-runtime-v2"
# A fabricated published recipe: the pinned graphs, and per-run result digests (one would name a random job id).
RECIPE = PublicationRecipe(HELDOUT_GRAPH, HELDOUT_GRAPH, "a" * 64, "b" * 64)
SETUP = ["provisioning-verified", "database-created", "database-started", "database-ready", "rank-offer", "observe-endpoint", "approve-rank"]
TEARDOWN = ["scope-closed", "database-stopped", "database-removed"]
_PROGRAM: dict[str, object] = {}


def publication_program():
    """This checkout's operational program closure, read once per test process (it hashes ~760 files)."""
    if "program" not in _PROGRAM:
        _PROGRAM["program"] = read_publication_program(TOOLS.parent)
    return _PROGRAM["program"]


def sha(raw):
    return sha256(raw).hexdigest()


def published_files(recipe=RECIPE, *, catalog=b"fixture catalog", **profile_changes):
    """Publication files that meet the pinned publication inputs: graphs and fixed projection parameters."""
    profile = {"graph_id": HELDOUT_GRAPH, "bindings": {}, **projection_limits()} | profile_changes
    return PublicationFiles(canonical_bytes(asdict(recipe)), canonical_bytes({"graphs": []}),
                            canonical_bytes(profile), catalog, "c" * 64)


class World:
    """One disposable owner world; the maintainer replies from a separate in-test view."""

    def __init__(self, root, *, envelope_pins=None, plan_changes=None, source=("1" * 40, "2" * 40),
                 envelope_schema=RUNTIME_V2, recipe=RECIPE, worker_closure=None):
        self.root = root
        self.envelope_schema = envelope_schema
        self.recipe = recipe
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
        # The model and worker pins are the real checkout's, so a provisioning record can bind to this envelope.
        self.model_bootstrap = (TOOLS / "w5_model_worker_preimport.py").read_bytes()
        self.worker_closure = dict(worker_closure or {"worker/fixture.py": "sha256:" + "6" * 64})
        self.witness = MatchedRuntimeWitness(
            source_sha256=rank_source, command_sha256=role_command_template_sha256(self.template),
            worker_source_sha256=closure_identity("worker", self.worker_closure).removeprefix("sha256:"),
            artifact_profile_sha256="7" * 64,
            requirements_sha256=sha(derive_offline_requirements().encode()),
            runtime_archive_sha256="9" * 64, publication_recipe_sha256=recipe_sha256(recipe),
        )
        self.configuration_members = (("body.cloe.toml", "b" * 64),)
        self.split = SplitRuntimeAuthority(
            PostgresAuthority(digest_json(self.configuration_members).removeprefix("sha256:"), "fixture_rank"),
            PostgresAuthority("c" * 64, "fixture_grade"), "d" * 64)
        self.pins = {
            "protocol": "sha256:" + "e" * 64, "input_commitment": self.cohort,
            "rank_source": "sha256:" + rank_source, "grade_source": "sha256:" + "f" * 64,
            "rank_command_shape": reviewed_command_shape_sha256(self.template, "rank"),
            "grade_command_shape": "sha256:" + "1" * 64, "release_wheel": "sha256:" + self.split.release_artifact_sha256,
            "oci_archive": "sha256:" + self.witness.runtime_archive_sha256,
            "model": "sha256:" + self.witness.artifact_profile_sha256,
            "model_bootstrap": "sha256:" + sha(self.model_bootstrap),
            "model_requirements": "sha256:" + self.witness.requirements_sha256,
            "model_source_manifest": "sha256:" + "3" * 64, "worker_closure": "sha256:" + self.witness.worker_source_sha256,
            "owner_plan": digest_json(asdict(self.plan)),
        }
        if envelope_schema == RUNTIME_V1:
            self.pins["publication_recipe"] = "sha256:" + self.witness.publication_recipe_sha256
        else:
            # D1: the v2 envelope pins the publication inputs: commitment and this checkout's publication program.
            self.pins["publication_inputs"] = publication_inputs_sha256(self.commitment, publication_program())
        self.pins |= envelope_pins or {}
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
        self.closure = ScopeClosure(True, True, True, True)
        self.owners = ObservedGuestOwnership(*((1, inode) for inode in range(11, 19)))
        self.roles_root = self.private("provision-roles")
        self.cohort_inputs = self.private("cohort-inputs")
        self.work_root = self.private("publisher-work")
        self.capsules_root = self.private("role-capsules")
        self.model_root = self.private("model-origin")
        # Fabricated release files: the loader checks their shape; their bytes meet no pin unless a test pins them.
        release = self.private("release")
        self.archive_path, self.wheel_path = release / "postgres.tar", release / "release.whl"
        self.archive_path.write_bytes(b"fixture archive")
        self.wheel_path.write_bytes(b"fixture wheel")
        self.provisioning_record = self.provisioning()
        # Fabricated v4 disclosure, consistent with this world's split runtime and measured owners.
        self.disclosure = RankDisclosure(
            self.commitment, (recipe_sha256(recipe), "1" * 64, "2" * 64, "3" * 64, "4" * 64),
            ConfigurationGrant(self.owners.rank_configuration, self.configuration_members, "pgpass.secret", "5" * 64),
            self.split.rank, self.split.grade, recipe,
        )
        # Fabricated v3 grade disclosure for the terminal and database ``run`` reports.
        self.grade_disclosure = GradeDisclosure(
            "2" * 64, "3" * 64, "6" * 64, "7" * 64,
            ConfigurationGrant(self.owners.grade_configuration, (("body.cloe.toml", "8" * 64),), "pgpass.secret",
                               "9" * 64),
            witness_retirement(retirement_sha256="4" * 64, terminal_sha256="2" * 64, rank_login="fixture_rank",
                               login_disabled=True, sessions_exhausted=True))

    def provisioning(self, **changes):
        """A record that binds to this checkout and, unchanged, to this world's reviewed envelope."""
        bare = {name: value.removeprefix("sha256:") for name, value in self.pins.items()}
        return {
            "schema": "cloe-w5-heldout-operational-provisioning-v4", "attempt_id": self.plan.phase,
            "catalog_identity": self.catalog, "roles_root": str(self.roles_root),
            "programs": {"bootstrap_sha256": "sha256:" + sha((TOOLS / "w5_role_source_bootstrap.py").read_bytes()),
                         "rank_source_manifest_sha256": self.pins["rank_source"],
                         "grade_source_manifest_sha256": self.pins["grade_source"]},
            "release": {"archive_sha256": self.pins["oci_archive"], "wheel_sha256": self.pins["release_wheel"],
                        "archive_path": str(self.archive_path), "wheel_path": str(self.wheel_path)},
            "model": {"bootstrap_sha256": "sha256:" + bare["model_bootstrap"],
                      "source_manifest_sha256": self.pins["model_source_manifest"],
                      "requirements_sha256": self.pins["model_requirements"],
                      "artifact_profile_sha256": self.pins["model"]},
            "worker_source_closure": dict(self.worker_closure),
            "ownership_probe_sha256": "sha256:" + sha((TOOLS / "w5_generated_guest_ownership_probe.py").read_bytes()),
            "input_commitment": asdict(self.commitment), "cohort_inputs": str(self.cohort_inputs),
            "work_root": str(self.work_root), "publisher": {"nsenter": "/usr/bin/nsenter", "psql": "/usr/bin/psql"},
            "artifacts": {"capsules_root": str(self.capsules_root), "model_root": str(self.model_root),
                          "rank_runtime_receipt_sha256": "sha256:" + "c" * 64,
                          "grade_runtime_receipt_sha256": "sha256:" + "d" * 64,
                          "rank_auxiliary_sha256": "sha256:" + "e" * 64},
        } | changes

    def private(self, name):
        path = self.root / name
        path.mkdir(mode=0o700)
        return path

    def authorize(self, name="authorization", outbox="outbox", *, decision_changes=None, manifest_changes=None,
                  review_changes=None, extra_members=None):
        self.authorization, self.outbox = self.private(name), self.private(outbox)
        self.envelope = canonical_bytes({"schema": self.envelope_schema, "commit": "1" * 40, "tree": "2" * 40,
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
                                         "database_plan": plan, "provisioning": self.provisioning_record}
                                        | (manifest_changes or {}))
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

        def bind(prepared, lease, grade_approval, retirement_sha256):
            self.events.append("bind-approved-controls")
            self.grade_approvals.append(grade_approval)
            noop = lambda *_, **__: None  # noqa: E731
            return owner.HeldOutGuestControls(sha(self.bootstrap), b"model bootstrap", ModelInputPins(*("5" * 64,) * 4),
                                              {}, self.plan.phase, noop, noop, noop, noop, "7" * 64, (1000, 1))

        def close_scope(current):
            assert current == self.database and self.row["State"]["Running"] is True
            self.events.append("scope-closed")
            return self.closure

        def require_available(reviewed):
            assert reviewed.pins["owner_plan"] == self.pins["owner_plan"]
            self.events.append("provisioning-verified")

        return caller.OperationalProvisioner(require_available, lambda _database: self.events.append("database-ready"),
                                             provision, bind, close_scope, lambda: self.owners,
                                             lambda: self.disclosure, lambda: self.grade_disclosure)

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
        assert not self.row and "dispatch-bound-guests" not in self.events and "scope-closed" in self.events
        assert not any(self.mounts["grade"]["/controls"].iterdir())
        assert not any(self.mounts["grade"]["/assessment"].iterdir())
