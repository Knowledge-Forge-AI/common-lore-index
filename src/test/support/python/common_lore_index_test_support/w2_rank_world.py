"""Generated W2-BUILD-10 rank world: projected admission, persisted inputs, grants and a Docker double.

``build_world`` projects the generated matched study on the custody side with the generated routes' planned native
commands, persists the admission, and writes the routes config. ``grant_for`` issues a grant for a role spec.
``GeneratedDocker`` answers ``StudyEngine`` and the supervisor from its own table; on ``start --attach`` it runs the
shipped role ``main`` in process with the generated routes, unless a test replaces ``on_start``.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
import io
import json
from pathlib import Path
from typing import Any

from common_lore_index.retrieval.query_contracts import QueryEnvelope
from common_lore_index_test_support.retrieval_matched_fixture import ATTEMPT, GeneratedMatched, generated_matched
from common_lore_index_test_support.w2_rank_routes import generated_routes, routes_config
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_matched_binding import MatchedStudy
from retrieval_evaluation_mixed_native_delivery import native_command_sha256
from retrieval_evaluation_w2_rank_adapters import SEALED_STUDY_LABEL
from retrieval_evaluation_w2_rank_engine import RankAdmission, planned_command_sha256, project_rank_admission
from retrieval_evaluation_w2_rank_exit import rank_grant
from retrieval_evaluation_w2_rank_inputs import destinations_digest, write_rank_inputs
from retrieval_evaluation_w2_rank_launch import Checkout, RoleSpec, role_recipe
from retrieval_evaluation_w2_rank_role import main as role_main
from retrieval_evaluation_w2_seal_inputs import closure_sha256
from retrieval_supplement_primitives import digest_bytes

LABEL_KEY = "org.common-lore-index.phase"
ROOTS = ("inputs", "requests", "attempts", "ledger", "exits", "receipts", "work")
SDK = "sha256:" + "5" * 64
POSTGRES = "sha256:" + "6" * 64


@dataclass
class RankWorld:
    fixture: GeneratedMatched
    study: MatchedStudy
    roots: dict[str, Path]
    admission: RankAdmission
    checkout: Checkout
    config: Path

    def anchors(self) -> tuple[str, str, str]:
        return (self.admission.admission_sha256, self.admission.schedule_sha256,
                destinations_digest(self.admission.destinations))


def build_world(base: Path, *, python: str) -> RankWorld:
    """Every root is a fresh mode-0700 directory under ``base``; ``python`` is the native child interpreter path."""
    roots = {name: base / name for name in ROOTS}
    for path in roots.values():
        path.mkdir(mode=0o700)
    fixture = generated_matched()
    study = fixture.verify()
    modes = {task.task_id: (task.requested_mode, task.graph_id) for task in study.tasks}
    config = roots["work"] / "routes.json"
    config.write_bytes(routes_config(python=python, cwd=roots["work"], receipts=roots["receipts"], modes=modes,
                                     destinations=study.destinations))
    natives = generated_routes(config.read_bytes()).native_routes
    admission = project_rank_admission(
        study, attempt_id=ATTEMPT, candidate_sources=fixture.sources, request_root=roots["requests"],
        native_command=lambda entry: planned_command_sha256(natives[entry.generation], entry),
    )
    write_rank_inputs(roots["inputs"], admission)
    checkout = Checkout("a" * 40, "b" * 40, fixture.source_digests)
    return RankWorld(fixture, study, roots, admission, checkout, config)


def grant_for(world: RankWorld, role: RoleSpec, *, sdk: str = SDK, postgres: str = POSTGRES,
              serial: str = "generated-grant-1", **overrides: Any) -> bytes:
    recipe = role_recipe(role, sdk_image=sdk, inputs_root=world.roots["inputs"], request_root=world.roots["requests"],
                         attempts_root=world.roots["attempts"], anchors=world.anchors())
    admission, roots = world.admission, world.roots
    fields = {
        "grant_serial": serial, "binding_sha256": digest_bytes(world.fixture.binding), "attempt_id": admission.attempt_id,
        "admission_sha256": admission.admission_sha256, "schedule_sha256": admission.schedule_sha256,
        "destinations_sha256": world.anchors()[2], "commit": world.checkout.commit, "tree": world.checkout.tree,
        "closure_sha256": closure_sha256(world.checkout.closure_digests), "sdk_image": sdk, "postgres_image": postgres,
        "role_recipe_sha256": recipe.sha256, "ledger_root_identity": list(root_identity(roots["ledger"])),
        "attempts_root_identity": list(root_identity(roots["attempts"])),
    }
    return rank_grant(**(fields | overrides))


def in_process_receiver(
    argv: tuple[str, ...], cwd: Path, metadata_root: Path, *, expected_command_sha256: str, request_sha256: str,
    destination_sha256: str, timeout_seconds: float,
) -> Any:
    """What the generated child writes, checked as ``receive_native_execution`` checks it, without a process."""
    if native_command_sha256(argv, cwd) != expected_command_sha256:
        raise ValueError("mixed_native_delivery:command")
    frame, metadata = argv[5].encode("ascii") + b"\n", json.loads(argv[6])
    if not (metadata_root.is_dir() and metadata["request_sha256"] == request_sha256
            and metadata["destination_sha256"] == destination_sha256 and metadata["stdout_sha256"] == digest_bytes(frame)):
        raise ValueError("generated_receiver:metadata")
    envelope = QueryEnvelope.from_mapping(json.loads(argv[5]))
    return (ExecutionState(metadata["state"]), envelope, metadata["elapsed_ns"], ByteLayerAccounting()), frame


def _parse(args: tuple[str, ...]) -> dict[str, Any]:
    """The inspect record Docker would report for a ``StudyEngine.create`` argument list."""
    options: dict[str, list[str]] = {}
    index = 0
    while args[index] != "--entrypoint":
        if args[index] == "--read-only":
            index += 1
            continue
        options.setdefault(args[index], []).append(args[index + 1])
        index += 2
    image, command = args[index + 2], list(args[index + 3:])
    mounts = []
    for value in options.get("--mount", []):
        parts: dict[str, str] = {}
        for part in value.split(","):
            key, _, setting = part.partition("=")
            parts[key] = setting
        mounts.append({"Type": parts["type"], "Source": parts["src"], "Destination": parts["dst"],
                       "RW": "readonly" not in parts})
    tmpfs = dict(value.split(":", 1) for value in options.get("--tmpfs", []))
    return {"Image": image, "Mounts": mounts, "Config": {
        "User": options.get("--user", [""])[0], "Entrypoint": [args[index + 1]], "Cmd": command,
        "Env": ["PATH=/usr/local/bin", *options.get("--env", [])],
        "Labels": {LABEL_KEY: options["--label"][0].split("=", 1)[1]}}, "HostConfig": {
        "NetworkMode": options["--network"][0], "ReadonlyRootfs": "--read-only" in args[:index], "Privileged": False,
        "CapDrop": options.get("--cap-drop", []), "SecurityOpt": options.get("--security-opt", []), "Tmpfs": tmpfs}}


@dataclass
class GeneratedDocker:
    """A Docker double: arm64, the two generated images, and only the containers it created or was given."""

    routes: Path
    on_start: Callable[["GeneratedDocker", str, dict[str, Any]], tuple[bytes, int, bool]] | None = None
    containers: dict[str, dict[str, Any]] = field(default_factory=dict)
    calls: list[tuple[str, ...]] = field(default_factory=list)
    inspect_override: dict[str, Any] = field(default_factory=dict)

    def add(self, image: str, label: str = SEALED_STUDY_LABEL) -> str:
        container = digest_bytes(f"generated-{len(self.calls)}-{len(self.containers)}".encode()).removeprefix("sha256:")
        self.containers[container] = {"Image": image, "Mounts": [], "Config": {"Labels": {LABEL_KEY: label}},
                                      "HostConfig": {}}
        return container

    def run_role(self, container: str, row: dict[str, Any]) -> tuple[bytes, int, bool]:
        """The shipped role ``main`` on the recipe's own arguments, in process with the generated routes."""
        arguments = row["Config"]["Cmd"][4:10]
        stdout = io.BytesIO()
        code = role_main(arguments, routes=lambda _: generated_routes(self.routes.read_bytes()), stdout=stdout)
        return stdout.getvalue(), code, False

    def __call__(self, *args: str, **kwargs: Any) -> bytes:
        self.calls.append(args)
        operation = args[0]
        if operation == "info":
            return b"aarch64\n"
        if operation == "image":
            return f"{args[2]} arm64\n".encode()
        if operation == "ps":
            label = args[-1].removeprefix(f"label={LABEL_KEY}=")
            return "".join(f"{key}\n" for key, row in self.containers.items()
                           if row["Config"]["Labels"][LABEL_KEY] == label).encode()
        if operation == "create":
            container = self.add("pending")
            self.containers[container] = _parse(args[5:])
            return container.encode() + b"\n"
        if operation == "inspect":
            row = self.containers[args[1]] | {"Id": args[1]}
            return json.dumps([_merge(row, self.inspect_override)]).encode()
        if operation == "start":
            container = args[2]
            row = self.containers[container]
            stdout, code, oom = (self.on_start or GeneratedDocker.run_role)(self, container, row)
            row["State"] = {"Status": "exited", "ExitCode": code, "OOMKilled": oom}
            kwargs["stderr_sink"](digest_bytes(b""))
            return stdout
        if operation == "rm":
            self.containers.pop(args[2])
            return b""
        raise ValueError("generated_docker:operation")


def _merge(row: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(row)
    for key, value in override.items():
        merged[key] = _merge(row.get(key, {}), value) if isinstance(value, dict) else value
    return merged


__all__ = ("ATTEMPT", "POSTGRES", "SDK", "GeneratedDocker", "RankWorld", "build_world", "grant_for",
           "in_process_receiver")
