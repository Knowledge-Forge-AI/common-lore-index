"""Fixtures of the W5 preflight diagnostic orchestration tests (split from the test module in W5REC-R9).

W5 recovery R5b3: container rendering, the ``check_owned_role`` variant and the controller sequence.

Spec sections 5.1 and 5.4, R5b2 ruling S2 and open items "W_x rendering", "Response-volume ownership" and "Killed
controller". The fake engine here applies the real closed call-set check to every create, and synthesizes each
container's inspection from its exact argv in the shapes the local Docker engine produced (spec G.10 reading R7):
``HostConfig.Mounts`` rows ``{Type: volume, Source, Target, VolumeOptions: {NoCopy: true}}`` and ``Mounts`` rows
``{Type: volume, Name, Source: /var/lib/docker/volumes/<name>/_data, Destination, Driver: local, Mode: z, RW: true,
Propagation: ""}``. Guests are simulated on the host paths; every request, packet and measurement is generated.

W5REC-R9 (O2 finding B1): the guests run from ``GUEST_IMAGE``; ``DATABASE_IMAGE`` is the envelope's database pin and
never appears in a guest's create arguments.
"""

import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
from secrets import token_hex
import stat
from types import MappingProxyType
from typing import Any

import pytest

import w5_preflight_diagnostic_controller as controller
from retrieval_semantic_experiment_contracts import canonical_json_bytes
from retrieval_semantic_generator_worker_contracts import REQUEST_SCHEMA
from retrieval_w5_matched_inputs import InputCommitment
from w5_generated_recovery_ledger import generated_measurement
from w5_native_role_host import HostRuntime, role_create_arguments
from w5_native_role_inspection import measure_role_backings
from w5_preflight_diagnostic_engine import check_create_arguments
from w5_preflight_diagnostic_identities import MEMBER as IDENTITIES_MEMBER
from w5_preflight_diagnostic_identities import encode_admission_identities
from w5_preflight_diagnostic_inputs import (
    EXPECTATIONS_MEMBER, INPUT_MEMBER, MEASUREMENT_MEMBER, OUTPUT_MEMBER, REMOVAL_MEMBER, REQUEST_MEMBER,
    REQUEST_MEMBERS, VERIFIER_MEMBERS, read_measurement_input, read_verifier_expectations, removal_record,
)
from w5_preflight_diagnostic_output import canonical
from w5_preflight_diagnostic_plan import DiagnosticAuthority, DiagnosticRuntime
from w5_preflight_diagnostic_render import (
    INIT_PROGRAM, check_diagnostic_guest, check_diagnostic_worker, init_arguments, measurement_arguments,
    verifier_arguments, worker_arguments,
)

UID, GID = os.getuid(), os.getgid()
GUEST_IMAGE = "sha256:" + "8" * 64
DATABASE_IMAGE = "sha256:" + "9" * 64
PHASE = "w5-diagnostic-generated"
DATABASE = "d" * 64
COHORT = "4" * 64
PROFILE = "7" * 64
IMAGE_ENV = ["PATH=/usr/local/bin:/usr/bin:/bin", "LANG=C.UTF-8", "PYTHON_VERSION=3.13.0"]
_VALUED = {"--pull", "--platform", "--cap-drop", "--cap-add", "--ipc", "--security-opt", "--env", "--user", "--workdir",
           "--label", "--entrypoint", "--network", "--tmpfs", "--mount", "--name"}


def runtime(database: str = DATABASE) -> HostRuntime:
    return HostRuntime(GUEST_IMAGE, PHASE, UID, GID, database)


def _mount_rows(spec: str, volumes: dict[str, Path]) -> tuple[dict[str, Any], dict[str, Any]]:
    fields = dict(item.split("=", 1) if "=" in item else (item, "") for item in spec.split(","))
    if fields["type"] == "volume":
        name = fields["src"]
        assert name in volumes, "a volume the fake engine never created"
        return ({"Type": "volume", "Source": name, "Target": fields["dst"], "VolumeOptions": {"NoCopy": True}},
                {"Type": "volume", "Name": name, "Source": f"/var/lib/docker/volumes/{name}/_data",
                 "Destination": fields["dst"], "Driver": "local", "Mode": "z", "RW": True, "Propagation": ""})
    readonly = "readonly" in fields
    options = {"Propagation": fields["bind-propagation"],
               "ReadOnlyForceRecursive" if readonly else "NonRecursive": True}
    host = {"Type": "bind", "Source": fields["src"], "Target": fields["dst"], "BindOptions": options}
    if readonly:
        host["ReadOnly"] = True
    return host, {"Type": "bind", "Source": fields["src"], "Destination": fields["dst"], "Mode": "",
                  "RW": not readonly, "Propagation": fields["bind-propagation"]}


def synthesize(identifier: str, name: str, args: tuple[str, ...], volumes: dict[str, Path]) -> dict[str, Any]:
    """Docker's inspection of a created container, from its exact create argv."""
    flags: dict[str, list[str]] = {}
    position, readonly = 0, False
    while args[position].startswith("--"):
        if args[position] == "--read-only":
            readonly, position = True, position + 1
            continue
        assert args[position] in _VALUED, args[position]
        flags.setdefault(args[position], []).append(args[position + 1])
        position += 2
    image, command = args[position], list(args[position + 1:])
    rows = [_mount_rows(spec, volumes) for spec in flags.get("--mount", [])]
    tmpfs = dict(value.split(":", 1) for value in flags.get("--tmpfs", []))
    return {
        "Id": identifier, "Name": "/" + name, "Image": image, "RestartCount": 0, "AppArmorProfile": "",
        "State": {"Status": "created", "Running": False, "Dead": False, "Error": "", "Pid": 0, "ExitCode": 0,
                  "OOMKilled": False},
        "Config": {"User": flags["--user"][0], "Tty": False, "WorkingDir": flags["--workdir"][0],
                   "Entrypoint": flags["--entrypoint"], "Cmd": command,
                   "Env": [*flags.get("--env", []), *IMAGE_ENV],
                   "Labels": dict(value.split("=", 1) for value in flags.get("--label", []))},
        "HostConfig": {"ReadonlyRootfs": readonly, "Privileged": False, "CapDrop": flags["--cap-drop"],
                       "CapAdd": ["CAP_" + value for value in flags.get("--cap-add", [])] or None,
                       "SecurityOpt": flags["--security-opt"], "IpcMode": flags["--ipc"][0],
                       "NetworkMode": flags["--network"][0], "Tmpfs": tmpfs or None, "PidMode": "", "UTSMode": "",
                       "UsernsMode": "", "AutoRemove": False, "RestartPolicy": {"Name": "no"},
                       "Mounts": [host for host, _row in rows]},
        "Mounts": [row for _host, row in rows],
    }


class FakeEngine:
    """The closed call set over in-memory containers and host-directory volumes; ``programs`` simulate guests."""

    def __init__(self, base: Path, programs: dict[str, Any]) -> None:
        self.base, self.programs = base, programs
        self.containers: dict[str, dict[str, Any]] = {}
        self.volumes: dict[str, Path] = {}
        self.created: list[tuple[str, tuple[str, ...]]] = []
        self.attachments: dict[str, list[str]] = {}
        self.calls: list[str] = []
        self.leak = False

    def create(self, kind: str, args: tuple[str, ...]) -> tuple[str, str]:
        self.calls.append("create:" + kind)
        check_create_arguments(kind, args)
        name, identifier = f"cloe-w5-diag-{kind}-{token_hex(16)}", token_hex(32)
        self.containers[identifier] = {"kind": kind, "name": name,
                                       "row": synthesize(identifier, name, args, self.volumes)}
        self.created.append((kind, args))
        for row in self.containers[identifier]["row"]["Mounts"]:
            if row["Type"] == "volume":
                self.attachments.setdefault(row["Name"], []).append(kind)
        return name, identifier

    def inspect(self, identifier: str) -> dict[str, Any]:
        return copy.deepcopy(self.containers[identifier]["row"])

    def start(self, identifier: str) -> None:
        container = self.containers[identifier]
        row = container["row"]
        row["State"] |= {"Status": "running", "Running": True}
        paths = {mount["Destination"]: (self.volumes[mount["Name"]] if mount["Type"] == "volume"
                                        else Path(mount["Source"])) for mount in row["Mounts"]}
        program = self.programs.get(container["kind"], self.programs.get(container["kind"].split("-")[0]))
        code = program(paths, row["Config"]["Cmd"]) if program else 0
        row["State"] |= {"Status": "exited", "Running": False, "ExitCode": code or 0}

    def wait(self, identifier: str) -> int:
        return self.containers[identifier]["row"]["State"]["ExitCode"]

    def stop(self, identifier: str) -> None:
        self.containers[identifier]["row"]["State"] |= {"Status": "exited", "Running": False}

    def remove(self, identifier: str) -> None:
        del self.containers[identifier]

    def ids(self) -> set[str]:
        return set(self.containers)

    def volume_create(self, mode: str) -> str:
        name = f"cloe-w5-diag-response-{mode}-{token_hex(16)}"
        path = self.base / "volumes" / name
        path.mkdir(parents=True)
        path.chmod(0o755)
        self.volumes[name] = path
        return name

    def volume_remove(self, name: str) -> None:
        if not self.leak:
            shutil.rmtree(self.volumes.pop(name))

    def census(self) -> tuple[frozenset[str], frozenset[str]]:
        return (frozenset(value["name"] for value in self.containers.values()), frozenset(self.volumes))

    def callbacks(self) -> MappingProxyType:
        return MappingProxyType({name: getattr(self, name) for name in (
            "create", "start", "wait", "stop", "inspect", "remove", "ids", "volume_create", "volume_remove",
            "census")})


def _request(mode: str, attempt: str) -> bytes:
    records = [{"record_id": f"{mode}:generated-{index}", "text": f"generated {mode} text {index}", "mode": mode}
               for index in range(3)]
    return canonical_json_bytes({
        "schema": REQUEST_SCHEMA, "attempt_id": attempt,
        "input_identity": "sha256:" + hashlib.sha256(json.dumps(records).encode()).hexdigest(),
        "representation_report_identity": "sha256:" + "1" * 64, "publication_identity": "sha256:" + "2" * 64,
        "artifact_profile_identity": "sha256:" + PROFILE, "records": records,
    })


def _write(root: Path, name: str, raw: bytes) -> None:
    (root / name).write_bytes(raw)


class Guests:
    """Simulated P, init, W_x and V_x programs; ``fail`` names a kind that exits nonzero, ``change`` edits outputs."""

    def __init__(self, *, fail: str | None = None, change: dict[str, Any] | None = None) -> None:
        self.fail, self.change = fail, change or {}
        self.seen: dict[str, Any] = {}

    def programs(self) -> dict[str, Any]:
        return {"measurement-requests": self.requests, "measurement-measure": self.measure, "init": self.init,
                "worker": self.worker, "verifier": self.verifier}

    def requests(self, paths: dict[str, Path], command: list[str]) -> int:
        if self.fail == "measurement-requests":
            return 3
        stage = read_measurement_input((paths["/input"] / INPUT_MEMBER).read_bytes())
        self.seen["requests"] = stage
        requests = {mode: _request(mode, stage["attempt_ids"][mode]) for mode in ("document", "query")}
        identities = encode_admission_identities(document=requests["document"], query=requests["query"],
                                                 artifact_profile_sha256=PROFILE)
        identities = self.change.get("identities", lambda raw: raw)(identities)
        for mode, raw in requests.items():
            _write(paths["/output"], REQUEST_MEMBERS[mode], raw)
        _write(paths["/output"], IDENTITIES_MEMBER, identities)
        self.seen["request_sha256"] = {mode: hashlib.sha256(raw).hexdigest() for mode, raw in requests.items()}
        return 0

    def init(self, paths: dict[str, Path], command: list[str]) -> int:
        assert command[:4] == ["-I", "-B", "-c", INIT_PROGRAM] and command[4:] == [str(UID), str(GID)]
        response = paths["/response"]
        assert not any(response.iterdir())
        response.chmod(0o700)
        return 0

    def worker(self, paths: dict[str, Path], command: list[str]) -> int:
        if self.fail and self.fail.startswith("worker"):
            return 1
        admission = (paths["/admission"] / "admission.json").read_bytes()
        attempt = json.loads((paths["/request"] / "request.json").read_bytes())["attempt_id"]
        self.seen.setdefault("packets", []).append(json.loads(admission))
        assert command[-2] == "sha256:" + hashlib.sha256(admission).hexdigest()
        assert stat.S_IMODE(paths["/response"].stat().st_mode) == 0o700
        (paths["/response"] / attempt).mkdir()
        _write(paths["/response"] / attempt, "terminal.json", b"{}")
        return 0

    def verifier(self, paths: dict[str, Path], command: list[str]) -> int:
        if self.fail and self.fail.startswith("verifier"):
            return 1
        expectations = read_verifier_expectations((paths["/request"] / EXPECTATIONS_MEMBER).read_bytes())
        request = (paths["/request"] / REQUEST_MEMBER).read_bytes()
        assert expectations["request_sha256"] == "sha256:" + hashlib.sha256(request).hexdigest()
        mode, attempt = expectations["mode"], expectations["attempt_id"]
        shutil.rmtree(paths["/response"] / attempt)
        _write(paths["/output"], OUTPUT_MEMBER, canonical({"mode": mode, "opaque": "generated"}))
        removal = removal_record(mode=mode, attempt_id=attempt)
        _write(paths["/output"], REMOVAL_MEMBER, self.change.get("removal", lambda raw: raw)(removal))
        return 0

    def measure(self, paths: dict[str, Path], command: list[str]) -> int:
        if self.fail == "measurement-measure":
            return 2
        stage = read_measurement_input((paths["/input"] / INPUT_MEMBER).read_bytes())
        self.seen["measure"] = stage
        self.seen["relayed"] = sorted(path.name for path in paths["/input"].iterdir())
        assert stage["request_sha256"] == self.seen["request_sha256"]
        measurement = canonical(generated_measurement("sha256:" + COHORT))
        _write(paths["/output"], MEASUREMENT_MEMBER, self.change.get("measurement", lambda raw: raw)(measurement))
        return 0


def authority() -> DiagnosticAuthority:
    # The generated measurement's commitment is the plan's evaluation digest.
    evaluation = generated_measurement("sha256:" + COHORT)["commitment_sha256"]
    commitment = InputCommitment("generated-cohort", evaluation, *(hashlib.sha256(label.encode()).hexdigest()
                                                                   for label in ("frame", "cases", "grading")))
    pins = MappingProxyType({name: "sha256:" + hashlib.sha256(name.encode()).hexdigest() for name in (
        "protocol", "input_commitment", "release_wheel", "oci_archive", "model_bootstrap", "model_requirements",
        "model_source_manifest", "worker_closure")} | {"model": "sha256:" + PROFILE})
    return DiagnosticAuthority(
        1, COHORT, commitment, "a" * 40, "b" * 40, "1" * 64, "2" * 64, "3" * 64, "5" * 64, "6" * 64, pins, "9" * 64,
        MappingProxyType({}), DiagnosticRuntime(DATABASE_IMAGE, GUEST_IMAGE, "classic", PHASE, UID, GID, 999, 5432, "0" * 64), "a" * 64,
        MappingProxyType({"measurement": "b" * 64, "verifier": "c" * 64}), "d" * 64, "e" * 64, "f" * 64,
        "w5-diag-document-1", "w5-diag-query-1", "sha256:" + "0" * 64, "1" * 64, "2" * 64)


def _private(parent: Path, name: str) -> Path:
    return controller.guest_root(parent, name, controller.GuestOwner(UID, GID))


class FakeHost:
    def __init__(self, *, fail: str | None = None) -> None:
        self.fail = fail
        self.calls: list[str] = []

    def own_database(self, body) -> bytes:
        self.calls.append("own_database")
        if self.fail == "own_database":
            raise ValueError("matched_input:w5_database_owner_argument_pin")
        result = body(DATABASE)
        if self.fail == "database_removal":
            raise RuntimeError("w5_role_lifecycle_cleanup_unverified")
        return result

    def publish(self, database: str, root: Path) -> controller.Publication:
        self.calls.append("publish")
        if self.fail == "publish":
            raise ValueError("matched_input:w5_heldout_study_input_roots")
        parent = root / "publication"
        parent.mkdir(mode=0o700)
        roots = {name: _private(parent, name) for name in ("evaluator", "publications", "controls", "config")}
        return controller.Publication(roots["evaluator"], roots["publications"], roots["controls"],
                                      MappingProxyType({"recipe_sha256": "1" * 64, "sqlite_config_sha256": "2" * 64,
                                                        "policy_sha256": "3" * 64, "sqlite_route_sha256": "4" * 64}),
                                      roots["config"], "5" * 64)

    def stage_worker(self, root: Path) -> controller.Worker:
        self.calls.append("stage_worker")
        parent = root / "worker"
        parent.mkdir(mode=0o700)
        mounts = {name: _private(parent, name[1:]) for name in ("/source", "/control", "/model")}
        return controller.Worker(MappingProxyType(mounts), b"print('generated worker bootstrap')\n", "6" * 64,
                                 "7" * 64, MappingProxyType({"retrieval_evaluation_attempts.py": "sha256:" + "8" * 64}))

    def stage_capsule(self, root: Path, kind: str) -> None:
        self.calls.append("capsule:" + kind)
        (root / "capsule-manifest.json").write_bytes(kind.encode())

    def host(self) -> controller.DiagnosticHost:
        return controller.DiagnosticHost(self.own_database, self.publish, self.stage_worker, self.stage_capsule,
                                         ("generated-private-marker",))


def _run(tmp_path: Path, *, guests: Guests | None = None, host: FakeHost | None = None,
         engine: FakeEngine | None = None) -> tuple[dict[str, Any], FakeEngine, Guests, Path]:
    guests = guests or Guests()
    engine = engine or FakeEngine(tmp_path, guests.programs())
    root = tmp_path / "run"
    root.mkdir(mode=0o700)
    record = controller.run_diagnostic(authority(), engine=engine.callbacks(), host=(host or FakeHost()).host(),
                                       root=root)
    return record, engine, guests, root
