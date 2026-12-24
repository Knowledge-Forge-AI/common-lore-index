"""Bind the complete mixed-v1 rank schedule to maintained routes, without grading input."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from common_lore_index.retrieval.publication_binding import ProjectionInputs
from retrieval_body_study_files import publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_mixed_admission import MixedAdmission, _decode_admission, run_claimed_mixed_attempt
from retrieval_evaluation_mixed_native_delivery import receive_native_execution
from retrieval_evaluation_mixed_native_destination import resolve_mixed_native_destination
from retrieval_evaluation_mixed_native_worker import encode_native_view_descriptor, native_file_worker_argv
from retrieval_evaluation_mixed_request import MAX_REQUEST_BYTES, MixedExecutionRequest
from retrieval_evaluation_mixed_schedule import MixedExecutionSchedule, ScheduledMixedRequest
from retrieval_evaluation_mixed_store_route import MixedStoreRoute
from retrieval_evaluation_repetitions import TaskOutcome
from retrieval_evaluation_views import MaterializedNativeView
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_bytes, digest_value, require, strict_json

_NATIVE_ARM = "native_tools_baseline"
NATIVE_LAUNCH_PLAN_MEMBER = "native-launch-plan.json"
NATIVE_LAUNCH_PLAN_SCHEMA = "cloe-mixed-native-launch-plan-v1"
_MAX_NATIVE_PLAN_BYTES = 16 * 1024


@dataclass(frozen=True, slots=True)
class NativeLaunch:
    """Process and receipt directory supplied by the native launcher."""

    argv: tuple[str, ...] = field(repr=False)
    cwd: Path = field(repr=False)
    metadata_root: Path = field(repr=False)
    timeout_seconds: float


def _native_slot_name(entry: ScheduledMixedRequest) -> str:
    require(entry.arm == _NATIVE_ARM and type(entry.ordinal) is int and 0 <= entry.ordinal < 216,
            "mixed_ranking:native_file_slot")
    return f"slot-{entry.ordinal:03d}"


def stage_native_file_input(
    staging_root: Path, entry: ScheduledMixedRequest, raw: bytes, view: MaterializedNativeView,
) -> None:
    """Publish the checked query and witness before mounting the fixture read-only."""
    identity = root_identity(staging_root)
    require(digest_bytes(raw) == entry.request_sha256, "mixed_ranking:native_file_request")
    descriptor = encode_native_view_descriptor(view)
    slot = staging_root / _native_slot_name(entry)
    slot.mkdir(mode=0o700)
    publish_member(slot, "request.json", raw)
    publish_member(slot, "view.json", descriptor)
    require(root_identity(staging_root) == identity, "mixed_ranking:native_file_input_replaced")


@dataclass(frozen=True, slots=True)
class NativeFileLaunchLayout:
    """One mounted native route, with stable per-slot query and receipt paths."""

    interpreter: Path
    source_root: Path
    input_root: Path
    receipt_root: Path
    view: MaterializedNativeView = field(repr=False)
    timeout_seconds: float

    def plan(self, entry: ScheduledMixedRequest) -> NativeLaunch:
        name = _native_slot_name(entry)
        witness = self.view.materialization_witness
        require(witness is not None, "mixed_ranking:native_file_witness")
        assert witness is not None
        metadata_root = self.receipt_root / name
        argv = native_file_worker_argv(
            self.interpreter, self.source_root, self.input_root / name, self.view.view_root, metadata_root,
            request_sha256=entry.request_sha256, destination_sha256=witness.witness_digest,
            view_descriptor_sha256=digest_bytes(encode_native_view_descriptor(self.view)),
        )
        return NativeLaunch(argv, self.source_root, metadata_root, self.timeout_seconds)

    def __call__(self, entry: ScheduledMixedRequest, raw: bytes) -> NativeLaunch:
        """Provide one fresh receipt directory for the exact planned worker."""
        plan = self.plan(entry)
        require(digest_bytes(raw) == entry.request_sha256, "mixed_ranking:native_file_request")
        identity = root_identity(self.receipt_root)
        plan.metadata_root.mkdir(mode=0o700)
        require(root_identity(self.receipt_root) == identity, "mixed_ranking:native_file_receipt_replaced")
        return plan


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


@dataclass(frozen=True, slots=True)
class _NativeGrant:
    destination_sha256: str
    command_sha256: str


def _native_grants(
    declaration: dict[str, Any], schedule: MixedExecutionSchedule, source_files: Mapping[str, bytes],
) -> dict[int, _NativeGrant]:
    """Match command and view digests to native slots using the admitted archive member."""
    raw = source_files.get(NATIVE_LAUNCH_PLAN_MEMBER)
    require(raw is not None and type(raw) is bytes and len(raw) <= _MAX_NATIVE_PLAN_BYTES,
            "mixed_ranking:native_plan_bytes")
    assert raw is not None
    expected = declaration["candidate_closure_digests"].get(NATIVE_LAUNCH_PLAN_MEMBER)
    require(digest_bytes(raw) == expected, "mixed_ranking:native_plan_digest")
    plan = check_keys(
        strict_json(raw, maximum_bytes=_MAX_NATIVE_PLAN_BYTES), ("schema", "slots"), "mixed_ranking_native_plan",
    )
    require(plan["schema"] == NATIVE_LAUNCH_PLAN_SCHEMA and raw == canonical_bytes(plan),
            "mixed_ranking:native_plan_encoding")
    entries = tuple(entry for entry in schedule.entries if entry.arm == _NATIVE_ARM)
    slots = plan["slots"]
    require(type(slots) is list and len(slots) == len(entries), "mixed_ranking:native_plan_census")
    result: dict[int, _NativeGrant] = {}
    for entry, slot in zip(entries, slots, strict=True):
        row = check_keys(slot, ("ordinal", "request_sha256", "destination_sha256", "command_sha256"),
                         "mixed_ranking_native_grant")
        require(type(row["ordinal"]) is int and row["ordinal"] == entry.ordinal
                and row["request_sha256"] == entry.request_sha256, "mixed_ranking:native_plan_slot")
        result[entry.ordinal] = _NativeGrant(
            digest_value(row["destination_sha256"], "mixed_ranking_native_destination"),
            digest_value(row["command_sha256"], "mixed_ranking_native_command"),
        )
    return result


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
    declaration, schedule = _decode_admission(declaration_raw, schedule_raw, authority)
    requests_identity = root_identity(request_root)
    stores, natives = dict(store_routes), dict(native_routes)
    expected_stores = {(entry.arm, entry.generation) for entry in schedule.entries if entry.arm != _NATIVE_ARM}
    expected_native = {entry.generation for entry in schedule.entries if entry.arm == _NATIVE_ARM}
    require(set(stores) == expected_stores and set(natives) == expected_native, "mixed_ranking:route_census")
    require(all(arm == route.arm and generation == route.pin.generation
                for (arm, generation), route in stores.items()), "mixed_ranking:store_route_key")
    require(all(generation == route.pin.generation for generation, route in natives.items()),
            "mixed_ranking:native_route_key")
    frozen_sources = dict(source_files)
    grants = _native_grants(declaration, schedule, frozen_sources)
    by_slot = {(entry.arm, entry.task_id, entry.repetition): entry for entry in schedule.entries}

    def resolve(entry: ScheduledMixedRequest) -> str:
        if entry.arm == _NATIVE_ARM:
            destination = natives[entry.generation].destination(entry.generation)
            require(destination == grants[entry.ordinal].destination_sha256, "mixed_ranking:native_plan_destination")
            return destination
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
            expected_command_sha256=grants[entry.ordinal].command_sha256, request_sha256=entry.request_sha256,
            destination_sha256=request.destination_sha256, timeout_seconds=launch.timeout_seconds,
        )

    return run_claimed_mixed_attempt(
        attempts_root, request_root, declaration_raw, schedule_raw, frozen_sources, authority,
        resolve_destination=resolve, execute=execute, validate_envelope=validate_envelope,
    )
