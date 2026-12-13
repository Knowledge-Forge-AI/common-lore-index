"""Generated rank routes for the W2-BUILD-10 rank role, safe to import inside a disposable role container.

The routes are generated doubles: store routes return an unavailable envelope in process, and the native route plans
one real child per slot (``python -I -c``) that writes the planned metadata and frame. The plan depends only on the
JSON routes config, so the custody side (projection) and the role compute the same command digests, provided the
interpreter path and the working directory are the same on both sides (same-path mounts). Imports only the standard
library, the product query contracts and tools modules.
"""

from collections.abc import Mapping
from dataclasses import dataclass
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from common_lore_index.retrieval.query_contracts import QueryMode, QueryScope, unavailable_envelope
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_mixed_ranking import NativeLaunch
from retrieval_evaluation_mixed_request import MixedExecutionRequest
from retrieval_evaluation_mixed_schedule import ScheduledMixedRequest
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_rank_engine import NATIVE_ARM, RankAdmission
from retrieval_evaluation_w2_rank_role import RankRoutes
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

CHILD = (
    "import os, sys\n"
    "root, frame, metadata = sys.argv[1:4]\n"
    "handle = os.open(os.path.join(root, 'metadata.json'), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)\n"
    "os.write(handle, metadata.encode('ascii'))\n"
    "os.close(handle)\n"
    "sys.stdout.buffer.write(frame.encode('ascii') + b'\\n')\n"
)


def envelope(request_mode: str, graph_id: str, backend: str) -> Any:
    return unavailable_envelope(requested_mode=QueryMode(request_mode), scope=QueryScope(graph_id=graph_id, backend=backend))


@dataclass(frozen=True)
class GeneratedLaunch:
    python: str
    cwd: Path
    receipts: Path
    target: str
    modes: dict[str, tuple[str, str]]

    def plan(self, entry: ScheduledMixedRequest) -> NativeLaunch:
        mode, graph_id = self.modes[entry.task_id]
        frame = canonical_bytes(envelope(mode, graph_id, "native_filesystem").to_dict(), ascii_only=True)
        metadata = canonical_bytes({
            "request_sha256": entry.request_sha256, "destination_sha256": self.target,
            "stdout_sha256": digest_bytes(frame + b"\n"), "state": "unavailable", "elapsed_ns": 1,
            "byte_accounting": ByteLayerAccounting().to_dict(),
        })
        root = self.receipts / f"slot-{entry.ordinal:03d}"
        return NativeLaunch((self.python, "-I", "-c", CHILD, str(root), frame.decode("ascii"),
                             metadata.decode("ascii")), self.cwd, root, 30)

    def __call__(self, entry: ScheduledMixedRequest, raw: bytes) -> NativeLaunch:
        launch = self.plan(entry)
        launch.metadata_root.mkdir(mode=0o700)
        return launch


@dataclass(frozen=True)
class GeneratedNativeRoute:
    pin: Any
    launch: Any
    target: str

    def destination(self, generation: int) -> str:
        return self.target


@dataclass(frozen=True)
class GeneratedStoreRoute:
    arm: str
    pin: Any
    target: str

    def destination(self, generation: int) -> Any:
        return SimpleNamespace(sha256=self.target)

    def execute(self, request: MixedExecutionRequest) -> Any:
        result = envelope(request.requested_mode, request.graph_id, request.arm.split(":")[-1])
        return ExecutionState.UNAVAILABLE, result, 10, ByteLayerAccounting()


def routes_config(*, python: str, cwd: Path, receipts: Path, modes: dict[str, tuple[str, str]],
                  destinations: Mapping[tuple[str, int], str]) -> bytes:
    return canonical_bytes({
        "python": python, "cwd": str(cwd), "receipts": str(receipts),
        "modes": {task: list(value) for task, value in sorted(modes.items())},
        "destinations": [[arm, generation, value] for (arm, generation), value in sorted(destinations.items())],
    }, ascii_only=True)


def generated_routes(raw: bytes) -> RankRoutes:
    config = json.loads(raw)
    destinations = {(arm, generation): value for arm, generation, value in config["destinations"]}
    modes = {task: (mode, graph) for task, (mode, graph) in config["modes"].items()}
    stores = {(arm, generation): GeneratedStoreRoute(arm, SimpleNamespace(generation=generation),
                                                     destinations[arm, generation])
              for arm in W3_DEFAULT_ARMS if arm != NATIVE_ARM for generation in (1, 2)}
    natives = {generation: GeneratedNativeRoute(
        SimpleNamespace(generation=generation),
        GeneratedLaunch(config["python"], Path(config["cwd"]), Path(config["receipts"]),
                        destinations[NATIVE_ARM, generation], modes),
        destinations[NATIVE_ARM, generation]) for generation in (1, 2)}
    return RankRoutes(stores, natives, lambda _: None)  # type: ignore[arg-type]


def route_provider(path: Path) -> Any:
    raw = path.read_bytes()

    def provide(_admission: RankAdmission) -> RankRoutes:
        return generated_routes(raw)

    return provide
