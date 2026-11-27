"""Bind the complete mixed-v1 rank schedule to maintained routes, without grading input."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from common_lore_index.retrieval.publication_binding import ProjectionInputs
from retrieval_body_study_files import read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_mixed_admission import MixedAdmission, _decode_admission, run_claimed_mixed_attempt
from retrieval_evaluation_mixed_native_delivery import receive_native_execution
from retrieval_evaluation_mixed_native_destination import resolve_mixed_native_destination
from retrieval_evaluation_mixed_request import MAX_REQUEST_BYTES, MixedExecutionRequest
from retrieval_evaluation_mixed_schedule import ScheduledMixedRequest
from retrieval_evaluation_mixed_store_route import MixedStoreRoute
from retrieval_evaluation_repetitions import TaskOutcome
from retrieval_evaluation_views import MaterializedNativeView
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_supplement_primitives import require

_NATIVE_ARM = "native_tools_baseline"


@dataclass(frozen=True, slots=True)
class NativeLaunch:
    """A single native launch with a separately bound command digest."""

    argv: tuple[str, ...] = field(repr=False)
    cwd: Path = field(repr=False)
    metadata_root: Path = field(repr=False)
    expected_command_sha256: str
    timeout_seconds: float


@dataclass(frozen=True, slots=True)
class MixedNativeRoute:
    """One live accepted publication and its own authorized native view."""

    pin: VerifiedPublicationPin = field(repr=False)
    view: MaterializedNativeView = field(repr=False)
    inputs: ProjectionInputs = field(repr=False)
    policy: BodyProjectionPolicy
    selected_aliases: tuple[str, ...]
    launch: Callable[[ScheduledMixedRequest, bytes], NativeLaunch] = field(repr=False)

    def destination(self, generation: int) -> str:
        return resolve_mixed_native_destination(
            generation, self.pin, self.view,
            inputs=self.inputs, policy=self.policy, selected_aliases=self.selected_aliases,
        )


def run_bound_mixed_attempt(
    attempts_root: Path,
    request_root: Path,
    declaration_raw: bytes,
    schedule_raw: bytes,
    source_files: Mapping[str, bytes],
    authority: MixedAdmission,
    *,
    store_routes: Mapping[tuple[str, int], MixedStoreRoute],
    native_routes: Mapping[int, MixedNativeRoute],
    validate_envelope: Callable[[dict[str, Any]], None],
) -> Path:
    """Verify all route keys, reserve once, and execute the scheduled rank-only requests."""
    _, schedule = _decode_admission(declaration_raw, schedule_raw, authority)
    requests_identity = root_identity(request_root)
    stores, natives = dict(store_routes), dict(native_routes)
    expected_stores = {(entry.arm, entry.generation) for entry in schedule.entries if entry.arm != _NATIVE_ARM}
    expected_native = {entry.generation for entry in schedule.entries if entry.arm == _NATIVE_ARM}
    require(set(stores) == expected_stores and set(natives) == expected_native, "mixed_ranking:route_census")
    require(all(arm == route.arm and generation == route.pin.generation
                for (arm, generation), route in stores.items()), "mixed_ranking:store_route_key")
    require(all(generation == route.pin.generation for generation, route in natives.items()),
            "mixed_ranking:native_route_key")
    by_slot = {(entry.arm, entry.task_id, entry.repetition): entry for entry in schedule.entries}

    def resolve(entry: ScheduledMixedRequest) -> str:
        if entry.arm == _NATIVE_ARM:
            return natives[entry.generation].destination(entry.generation)
        return stores[entry.arm, entry.generation].destination(entry.generation).sha256

    def execute(request: MixedExecutionRequest) -> tuple[TaskOutcome, bytes | None]:
        if request.arm != _NATIVE_ARM:
            return stores[request.arm, request.generation].execute(request), None
        route = natives[request.generation]
        entry = by_slot[request.arm, request.task_id, request.repetition]
        require(root_identity(request_root) == requests_identity, "mixed_ranking:request_root_replaced")
        raw = read_member(request_root, entry.member, max_bytes=MAX_REQUEST_BYTES, expected_sha256=entry.request_sha256)
        require(root_identity(request_root) == requests_identity, "mixed_ranking:request_root_replaced")
        launch = route.launch(entry, raw)
        return receive_native_execution(
            launch.argv, launch.cwd, launch.metadata_root,
            expected_command_sha256=launch.expected_command_sha256, request_sha256=entry.request_sha256,
            destination_sha256=request.destination_sha256, timeout_seconds=launch.timeout_seconds,
        )

    return run_claimed_mixed_attempt(
        attempts_root, request_root, declaration_raw, schedule_raw, source_files, authority,
        resolve_destination=resolve, execute=execute, validate_envelope=validate_envelope,
    )
