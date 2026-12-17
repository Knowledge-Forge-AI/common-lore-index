"""Reproduce the NATIVE8 attempt-1 path in process: activation approved, then the owner probe, up to rank approval.

FAILPOINT-DIAG1. Real here: ``run_failure_point_qualification``, ``run_heldout_qualification`` and its qualification
home, ``run_generated_native_qualification``, the study-scope closer, the native qualification provisioner and the
shared role provisioner (``HostRuntime``, the publication ownership hand-off, the owner probe binder and its Docker
engine binding), and ``_run_custodied_guests`` up to the rank approval request. Faked: the Docker CLI (it emulates
the reviewed ownership probe from the bind-mount sources), the owned database, the publication, the SQLite
snapshot lease, the reviewed-runtime check, the primary reservation, the rank stager and the endpoint. The fake
startup approval refuses at rank approval, so the reached stage and cause are read from the refusal reason.
"""

import ast
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import inspect
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

import pytest

from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from w5_docker_role_launcher import DatabaseAttachment
from w5_generated_role_roots import allocate_generated_role_roots
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_native_owner import HeldOutDatabasePlan, HeldOutRankObservation
from w5_heldout_reviewed_runtime import RUNTIME_SCHEMA_V1
from w5_heldout_role_provision import HeldOutPublication
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_heldout_study_scope import ScopeClosure, StudyScopeCloser
from w5_native_control_issuer import PublicationFiles, RoleProgram
from w5_native_qualification_authority import native_qualification_commitment
from w5_native_qualification_owner import QualificationApproval
from w5_native_role_host import HostRuntime
import w5_docker_role_engine as role_engine
import w5_generated_guest_ownership as ownership
import w5_heldout_native_owner as native_owner
import w5_heldout_qualification_owner as qualification
import w5_heldout_study_scope as study_scope
import w5_native_qualification_owner as owner
import w5_native_qualification_provision as provision

TOOLS = Path(__file__).resolve().parents[5] / "tools"
PHASE = "rc010-w5-native-qualification1"
IMAGE = "sha256:" + "5" * 64
PROBE = (TOOLS / "w5_generated_guest_ownership_probe.py").read_bytes()
DATABASE = DatabaseAttachment("d" * 64, "sha256:" + "4" * 64, PHASE, ("-c", "fixture"), ())
STOP = "matched_input:w5_composed_rank_request"


class FakeDocker:
    """The Docker CLI surface the probe binder and its engine use; each probe reports its real mount owners."""

    def __init__(self):
        self.rows: dict[str, dict[str, Any]] = {}
        self.output: dict[str, bytes] = {}
        self.names: list[str] = []

    def __call__(self, argv, **_kwargs):
        assert argv[1:3] == ("--host", "unix:///fixture/socket") and argv[3] == "container"
        operation, rest = argv[4], tuple(argv[5:])
        out = getattr(self, operation)(*rest)
        return subprocess.CompletedProcess(argv, 0, out, b"")

    def create(self, *args):
        options: dict[str, list[str]] = {}
        index = 0
        while args[index].startswith("--"):
            if args[index] == "--read-only":
                index += 1
                continue
            options.setdefault(args[index], []).append(args[index + 1])
            index += 2
        image, command = args[index], args[index + 1:]
        name = options["--name"][0]
        identifier = sha256(name.encode()).hexdigest()
        mounts = [dict(part.partition("=")[::2] for part in value.split(",") if "=" in part)
                  for value in options["--mount"]]
        target, _, tmpfs = options["--tmpfs"][0].partition(":")
        label, _, phase = options["--label"][0].partition("=")
        self.names.append(name)
        self.rows[identifier] = {
            "Id": identifier, "Name": "/" + name, "Image": image, "RestartCount": 0,
            "Config": {"Labels": {label: phase}, "User": options["--user"][0], "Cmd": list(command),
                       "Entrypoint": options["--entrypoint"]},
            "HostConfig": {"AutoRemove": False, "RestartPolicy": {"Name": "no"}, "NetworkMode": "none",
                           "ReadonlyRootfs": True, "Privileged": False, "CapDrop": ["ALL"], "IpcMode": "none",
                           "LogConfig": {"Type": "json-file"}, "Tmpfs": {target: tmpfs},
                           "SecurityOpt": options["--security-opt"]},
            "Mounts": [{"Type": "bind", "RW": False, "Propagation": "rprivate", "Destination": mount["dst"],
                        "Source": mount["src"]} for mount in mounts],
            "State": {"Status": "created", "Running": False},
        }
        return (identifier + "\n").encode()

    def inspect(self, identifier):
        return json.dumps([self.rows[identifier]]).encode()

    def start(self, identifier):
        row = self.rows[identifier]
        role, uid, gid = row["Config"]["Cmd"][4:7]
        owners = {mount["Destination"]: [os.stat(mount["Source"]).st_dev, os.stat(mount["Source"]).st_ino]
                  for mount in row["Mounts"]}
        self.output[identifier] = canonical_bytes({"schema": "cloe-w5-generated-guest-owners-v1", "role": role,
                                                 "uid": int(uid), "gid": int(gid), "owners": owners}) + b"\n"
        row["State"] = {"Status": "running", "Running": True, "Pid": 9}
        return (identifier + "\n").encode()

    def wait(self, identifier):
        self.rows[identifier]["State"] = {"Status": "exited", "Running": False, "Dead": False, "Error": "",
                                          "Pid": 0, "ExitCode": 0, "OOMKilled": False}
        return b"0\n"

    def logs(self, *args):
        assert args[:2] == ("--tail", "2")
        return self.output[args[2]]

    def stop(self, *args):
        return (args[-1] + "\n").encode()

    def rm(self, identifier):
        del self.rows[identifier]
        return (identifier + "\n").encode()

    def ls(self, *args):
        assert args == ("--all", "--no-trunc", "--quiet")
        return "".join(identifier + "\n" for identifier in self.rows).encode()


def _roots(tmp_path):
    roles = tmp_path / "roles"
    roles.mkdir(mode=0o700)
    mounts = allocate_generated_role_roots(roles, guest_uid=os.getuid(), guest_gid=os.getgid())
    for name in ("sqlite-local", "sqlite-attempts", "postgres-attempts"):
        (mounts["rank"]["/publications"] / name).mkdir(mode=0o700)
    return mounts


def _measure(docker):
    return ownership.bind_generated_guest_owner_probe(
        docker=Path("/fixture/docker"), socket=Path("/fixture/socket"), probe=PROBE,
        probe_sha256=sha256(PROBE).hexdigest(), run=docker)


def test_the_owner_probe_measures_through_an_engine_that_admits_only_probe_names(tmp_path):
    """Fails before the fix: the probe's own engine refused its ``cloe-w5-owner-probe-`` name at create."""
    mounts, docker = _roots(tmp_path), FakeDocker()
    runtime = HostRuntime(IMAGE, PHASE, os.getuid(), os.getgid(), "d" * 64)
    owners = _measure(docker)(runtime, mounts)
    assert type(owners) is ObservedGuestOwnership
    assert owners.attempt == (os.stat(mounts["rank"]["/attempt"]).st_dev, os.stat(mounts["rank"]["/attempt"]).st_ino)
    assert len(docker.names) == 2 and all(role_engine.OWNER_PROBE_NAME.fullmatch(name) for name in docker.names)
    assert not docker.rows


def test_the_study_engine_and_the_probe_engine_never_admit_each_others_names():
    guest, probe = "cloe-w5-rank-" + "0" * 32, "cloe-w5-owner-probe-rank-" + "0" * 32
    for owner_probe, refused in ((False, probe), (True, guest), (True, "cloe-w5-owner-probe-model-" + "0" * 32)):
        engine = role_engine.bind_role_engine(Path("/fixture/docker"), Path("/fixture/socket"),
                                              verify_database=None, wait_timeout=1, owner_probe=owner_probe,
                                              run=lambda *_a, **_k: pytest.fail("created"))
        with pytest.raises(ValueError, match="w5_engine_create_arguments"):
            engine["create"](("--name", refused, "--pull", "never"))
    with pytest.raises(ValueError, match="w5_engine_scope"):
        role_engine.bind_role_engine(Path("/fixture/docker"), Path("/fixture/socket"), verify_database=None,
                                     wait_timeout=1, owner_probe=True, database_owner=True)


def test_the_inner_qualification_keywords_are_exactly_the_native_owner_parameters():
    """The inner startup passes one dict to all three callees; a renamed or missing key would refuse natively."""
    tree = ast.parse((TOOLS / "w5_native_qualification_inner.py").read_text())
    call = next(node.value for node in ast.walk(tree) if isinstance(node, ast.Assign)
                and getattr(node.targets[0], "id", None) == "qualification")
    assert isinstance(call, ast.Call)
    passed = {keyword.arg for keyword in call.keywords}
    assert passed == set(inspect.signature(owner.run_generated_native_qualification).parameters)
    failure_point = set(inspect.signature(qualification.run_failure_point_qualification).parameters)
    assert {"fixture", "engine", "docker", "socket", "close_scope", "approve_runtime"} <= failure_point & passed


@dataclass(frozen=True)
class _Rank:
    commitment: str
    runtime: str
    mode: str = "held_out"


class Composed:
    def __init__(self, tmp_path: Path):
        self.home = qualification.create_qualification_home(tmp_path / "home")
        self.mounts = _roots(tmp_path)
        self.docker = FakeDocker()
        self.plan = HeldOutDatabasePlan("sha256:" + "4" * 64, PHASE, ("-c", "fixture"), "e" * 64, (), 5439, 70,
                                        IMAGE, os.getuid(), os.getgid())
        self.files = PublicationFiles(b"recipe", b"sqlite", b"profile", b"catalog", "f" * 64)
        # W5REC-R7: the owner digests the fixture's own commitment for its scope, so the fake carries a real one.
        commitment = native_qualification_commitment()
        self.fixture = SimpleNamespace(mounts=self.mounts, inputs=SimpleNamespace(commitment=commitment),
                                       database_roles={}, sqlite_database=tmp_path, sqlite_run=1, sqlite_generation=1)
        self.observed: list[Any] = []
        self.staged: list[Any] = []

        @contextmanager
        def open_admin():
            yield object()

        self.closer = StudyScopeCloser(lambda _identifier: {}, 5439, 70, supervise=lambda **_: (open_admin, lambda: True))

    def approval(self, observation):
        """The startup's approval after activation; its rank stage refuses once the request is observed."""
        self.observed.append(observation)

        def rank(rank_observation):
            assert type(rank_observation) is HeldOutRankObservation
            raise ValueError(STOP)

        return QualificationApproval(b"decision", "sha256:" + "0" * 64, b"envelope", b"review", b"result",
                                     self.home.ledger, self.home.approvals, rank, lambda *_: True,
                                     lambda plan, *_: plan)

    def prepare(self, **arguments):
        assert arguments["ledger"] == self.home.ledger and arguments["approval_root"] == self.home.approvals
        (self.home.ledger / ("primary-" + "c" * 64 + ".json")).write_bytes(b"{}")
        activation = SimpleNamespace(ledger_identity=private_authority_backing(self.home.ledger).identity)
        return SimpleNamespace(activation=activation), private_authority_backing(self.home.approvals)

    def stage(self, *, fixture, files, program, owners, release, prepared_primary, guest_uid, guest_gid):
        assert fixture is self.fixture and files is self.files and type(owners) is ObservedGuestOwnership
        self.staged.append(owners)
        (self.mounts["rank"]["/controls"] / "rank-plan.json").write_bytes(b"{}")
        return _Rank("commitment", "runtime"), ("template",)

    def run(self, *, pre_fix_engine=False):
        recipe = digest_bytes(self.files.recipe)
        bind_engine = role_engine.bind_role_engine
        if pre_fix_engine:
            # The probe binder as committed on d35ce46b: its engine admitted only study guest names.
            bind_engine = lambda *args, owner_probe=False, **kwargs: role_engine.bind_role_engine(*args, **kwargs)

        @contextmanager
        def snapshot(*_args, **_kwargs):
            yield lambda: True

        patches = (
            patch.object(owner, "require_native_qualification_commitment", lambda _c: None),
            patch.object(provision, "require_native_qualification_commitment", lambda _c: None),
            patch.object(owner, "load_graph_registry_config_home", lambda _home: SimpleNamespace(graphs=("graph",))),
            patch.object(owner, "local_graph_binding", lambda graph: graph),
            patch.object(owner, "run_owned_database", lambda **kwargs: kwargs["run_rehearsal"](DATABASE)),
            patch.object(owner, "prepare_qualification_publication", lambda **kwargs: HeldOutPublication(
                kwargs["database"], cast(Any, "route"), self.files, lambda: None)),
            patch.object(owner, "hold_generated_sqlite_snapshot", snapshot),
            patch.object(owner, "observe_endpoint", lambda *_a, **_k: "endpoint"),
            patch.object(native_owner, "observe_endpoint", lambda *_a, **_k: "endpoint"),
            patch.object(owner, "bind_reviewed_runtime", lambda *_a, **_k: SimpleNamespace(
                schema=RUNTIME_SCHEMA_V1, pins={"publication_recipe": recipe})),
            patch.object(owner, "_prepare_custodied_primary", self.prepare),
            patch.object(provision, "stage_native_qualification_rank", self.stage),
            patch.object(ownership, "bind_role_engine", bind_engine),
            patch.object(study_scope, "close_study_scope", lambda *_a, **_k: ScopeClosure(True, True, False, True)),
        )
        programs = {"rank": RoleProgram(b"bootstrap", "a" * 64), "grade": RoleProgram(b"bootstrap", "b" * 64)}
        qualification_arguments: dict[str, Any] = dict(
            approve_runtime=self.approval, fixture=self.fixture, root=self.home.root.parent, source=("1" * 40, "2" * 40),
            confirm_preparation=lambda _scope: True, database_plan=self.plan, engine={"census": set, "inspect": dict},
            publisher=None, catalog_identity="catalog", programs=programs, release=None,
            measure_guest_owners=None, model_bootstrap=b"", model_pins=None, worker_source_closure={},
            attempt_id=PHASE, docker=Path("/fixture/docker"), socket=Path("/fixture/socket"), wait_timeout=1,
            controller_timeout=1, close_scope=self.closer,
        )
        with pytest.raises(ValueError) as refused:
            for item in patches:
                item.start()
            try:
                qualification_arguments["measure_guest_owners"] = _measure(self.docker)
                qualification.run_failure_point_qualification(
                    "before_observer", home=self.home, image=IMAGE, phase=PHASE, **qualification_arguments)
            finally:
                patch.stopall()
        return str(refused.value)


def test_the_attempt_one_path_reproduces_its_refusal_with_the_pre_fix_probe_engine(tmp_path):
    """Attempt 1: publication and activation approved, the primary reserved, then the probe's create refused."""
    run = Composed(tmp_path)
    reason = run.run(pre_fix_engine=True)
    assert reason == qualification.FAILURE_SCOPE + "__at_reserved__engine_create_arguments"
    assert len(run.observed) == 1 and not run.staged and not run.docker.rows and run.closer.closure is not None


def test_the_fixed_path_reaches_the_rank_approval_request(tmp_path):
    """Fails before the fix (it refuses at the probe, stage ``reserved``); now staging and the rank request run."""
    run = Composed(tmp_path)
    reason = run.run()
    assert reason == qualification.FAILURE_SCOPE + "__at_rankreq__composed_rank_request"
    assert len(run.staged) == 1 and len(run.docker.names) == 2 and not run.docker.rows
    assert run.closer.closure == ScopeClosure(True, True, False, True)
