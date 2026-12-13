"""W2 matched rank engine (W2-BUILD-9): project the admission under custody, then rank without it.

``project_rank_admission`` runs on the custody side. It takes the authenticated ``MatchedStudy``, calls
``project_matched_admission`` with the planned native command digests, and publishes the 216 request members. It
returns a ``RankAdmission``, which carries no task, gold, membership or safety field. ``run_admitted_rank`` runs on
the rank side. It refuses a route census, request member, destination or native command mismatch before the one-use
attempt is reserved, then calls ``run_bound_mixed_attempt`` once and reads the completed attempt back. ``run_matched_rank``
composes both in one process. It is the engine entry for the W2-BUILD-10 launch, which owns the grant, the roles, the
supervisor and the rank exit.

The three drafts named in the spec's mapping row are ported in ``retrieval_evaluation_w2_rank_adapters`` and
re-exported here. Refusals are bounded ``w2_rank:<code>`` values that name no path or content.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any

from retrieval_body_study_files import publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_matched_binding import SOURCE_MEMBER, MatchedStudy
from retrieval_evaluation_mixed_admission import MixedAdmission, read_completed_mixed_attempt
from retrieval_evaluation_mixed_native_delivery import native_command_sha256
from retrieval_evaluation_mixed_ranking import (
    NATIVE_LAUNCH_PLAN_MEMBER, NATIVE_LAUNCH_PLAN_SCHEMA, MixedNativeRoute, NativeLaunch, run_bound_mixed_attempt,
)
from retrieval_evaluation_mixed_request import MAX_REQUEST_BYTES
from retrieval_evaluation_mixed_request_projection import project_matched_admission, project_mixed_tasks
from retrieval_evaluation_mixed_schedule import (
    MixedExecutionSchedule, ScheduledMixedRequest, decode_mixed_execution_schedule, decode_scheduled_mixed_request,
)
from retrieval_evaluation_mixed_store_route import MixedStoreRoute
from retrieval_evaluation_w2_rank_adapters import (
    SEALED_STUDY_LABEL, OwnerPaths, RankPaths, StudyEngine, execute_live_owner, run_rank_operation,
)
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, fail, require, safe_id, strict_json,
)

__all__ = (
    "NATIVE_ARM", "SEALED_STUDY_LABEL", "OwnerPaths", "RankAdmission", "RankPaths", "RankResult", "StudyEngine",
    "execute_live_owner", "planned_command_sha256", "project_rank_admission", "run_admitted_rank",
    "run_matched_rank", "run_rank_operation",
)

NATIVE_ARM = "native_tools_baseline"


@dataclass(frozen=True, slots=True)
class RankAdmission:
    """The rank-side half of a projected matched admission. It holds no field of the custody-only study."""

    attempt_id: str
    declaration: bytes = field(repr=False)
    schedule: bytes = field(repr=False)
    authority: MixedAdmission
    source_files: Mapping[str, bytes] = field(repr=False)
    destinations: tuple[str, ...] = field(repr=False)

    @property
    def admission_sha256(self) -> str:
        return self.authority.admission_sha256

    @property
    def schedule_sha256(self) -> str:
        return digest_bytes(self.schedule)


@dataclass(frozen=True, slots=True)
class RankResult:
    """The completed attempt, read back through its own terminal digest (self-anchored; see the spec's residual)."""

    attempt_id: str
    directory: Path = field(repr=False)
    admission_sha256: str
    terminal_sha256: str
    journal_sha256: str
    native_stdout_sha256: str
    observation_count: int
    delivered_frames: int


def planned_command_sha256(route: MixedNativeRoute, entry: ScheduledMixedRequest) -> str:
    """Digest of the exact argv and cwd the route will launch for one native slot, without side effects."""
    require(entry.arm == NATIVE_ARM, "w2_rank:native_slot")
    plan = getattr(route.launch, "plan", None)
    if not callable(plan):
        fail("w2_rank:native_launch_unplanned")
    launch = plan(entry)
    if not isinstance(launch, NativeLaunch):
        fail("w2_rank:native_launch")
    return native_command_sha256(launch.argv, launch.cwd)


def _empty_root(root: Path) -> bool:
    try:
        root_identity(root)
        return not any(root.iterdir())
    except (OSError, ValueError):
        return False


def _disjoint_roots(attempts_root: Path, request_root: Path) -> bool:
    """The overlap rule ``run_claimed_mixed_attempt`` applies at reservation, checked before anything is published."""
    try:
        return (root_identity(attempts_root) != root_identity(request_root)
                and not attempts_root.is_relative_to(request_root) and not request_root.is_relative_to(attempts_root))
    except (OSError, ValueError):
        return False


def project_rank_admission(
    study: MatchedStudy,
    *,
    attempt_id: str,
    candidate_sources: Mapping[str, bytes],
    native_command: Callable[[ScheduledMixedRequest], str],
    request_root: Path,
) -> RankAdmission:
    """Custody side: bind the sealed attempt and the planned native commands, then publish the request members.

    Every refusal of its own comes before the first write; an I/O failure while publishing can leave a partial set.
    ``attempt_id`` must be the seal's ``--attempt-id``.
    """
    attempt = safe_id(attempt_id, "w2_rank_attempt")
    sources = dict(candidate_sources)
    require(all(type(name) is str and type(raw) is bytes for name, raw in sources.items())
            and SOURCE_MEMBER not in sources and NATIVE_LAUNCH_PLAN_MEMBER not in sources, "w2_rank:source_members")
    require(_empty_root(request_root), "w2_rank:request_root")
    preview = project_mixed_tasks(
        study.tasks, expected_cases=study.cases, attempt_id=attempt, destination_digests=study.destinations,
    )
    require(digest_bytes(preview.schedule) == study.schedule_sha256, "w2_rank:attempt_schedule")
    schedule = decode_mixed_execution_schedule(
        preview.schedule, expected_sha256=study.schedule_sha256, expected_attempt_id=attempt,
        expected_cases=study.cases,
    )
    commands = {entry.ordinal: digest_value(native_command(entry), "w2_rank_native_command")
                for entry in schedule.entries if entry.arm == NATIVE_ARM}
    projection, bundle = project_matched_admission(
        study, attempt_id=attempt, command_digests=commands,
        candidate_source_digests={name: digest_bytes(raw) for name, raw in sources.items()},
    )
    require(projection.schedule == preview.schedule, "w2_rank:projection_drift")
    identity = root_identity(request_root)
    for name, raw in projection.members:
        publish_member(request_root, name, raw)
    require(root_identity(request_root) == identity, "w2_rank:request_root_replaced")
    files = sources | {SOURCE_MEMBER: study.raw_binding, NATIVE_LAUNCH_PLAN_MEMBER: bundle.native_launch_plan}
    return RankAdmission(attempt, bundle.declaration, projection.schedule, bundle.authority,
                         MappingProxyType(files), projection.destinations)


def _admitted(admission: RankAdmission) -> tuple[MixedExecutionSchedule, dict[int, str]]:
    """Re-read the schedule and the native launch plan from the admission's own digests."""
    require(type(admission.declaration) is bytes and len(admission.declaration) <= MAX_JSON_BYTES
            and digest_bytes(admission.declaration) == admission.authority.admission_sha256, "w2_rank:admission")
    declaration = check_keys(strict_json(admission.declaration),
                             ("schema", "attempt_id", "schedule_sha256", "candidate_closure_digests"), "w2_rank_admission")
    closure = declaration["candidate_closure_digests"]
    require(declaration["attempt_id"] == admission.attempt_id and type(closure) is dict, "w2_rank:admission")
    schedule = decode_mixed_execution_schedule(
        admission.schedule, expected_sha256=declaration["schedule_sha256"], expected_attempt_id=admission.attempt_id,
        expected_cases=admission.authority.cases,
    )
    require(len(admission.destinations) == len(schedule.entries), "w2_rank:destination_census")
    raw = admission.source_files.get(NATIVE_LAUNCH_PLAN_MEMBER)
    if type(raw) is not bytes or digest_bytes(raw) != closure.get(NATIVE_LAUNCH_PLAN_MEMBER):
        fail("w2_rank:native_plan")
    plan = check_keys(strict_json(raw), ("schema", "slots"), "w2_rank_native_plan")
    require(plan["schema"] == NATIVE_LAUNCH_PLAN_SCHEMA and type(plan["slots"]) is list
            and raw == canonical_bytes(plan), "w2_rank:native_plan")
    natives = {entry.ordinal: entry for entry in schedule.entries if entry.arm == NATIVE_ARM}
    commands: dict[int, str] = {}
    for slot in plan["slots"]:
        row = check_keys(slot, ("ordinal", "request_sha256", "destination_sha256", "command_sha256"), "w2_rank_native_slot")
        entry = natives.get(row["ordinal"]) if type(row["ordinal"]) is int else None
        require(entry is not None and row["ordinal"] not in commands and row["request_sha256"] == entry.request_sha256
                and row["destination_sha256"] == admission.destinations[entry.ordinal], "w2_rank:native_plan")
        commands[row["ordinal"]] = digest_value(row["command_sha256"], "w2_rank_native_command")
    return schedule, commands


def run_admitted_rank(
    admission: RankAdmission,
    *,
    attempts_root: Path,
    request_root: Path,
    store_routes: Mapping[tuple[str, int], MixedStoreRoute],
    native_routes: Mapping[int, MixedNativeRoute],
    validate_envelope: Callable[[dict[str, Any]], None],
) -> RankResult:
    """Rank side: check every route against the admission, reserve the attempt once, rank, and read it back."""
    schedule, commands = _admitted(admission)
    stores, natives = dict(store_routes), dict(native_routes)
    require(set(stores) == {(entry.arm, entry.generation) for entry in schedule.entries if entry.arm != NATIVE_ARM}
            and set(natives) == {entry.generation for entry in schedule.entries if entry.arm == NATIVE_ARM},
            "w2_rank:route_census")
    require(set(commands) == {entry.ordinal for entry in schedule.entries if entry.arm == NATIVE_ARM},
            "w2_rank:native_plan")
    requests_identity = root_identity(request_root)
    resolved: dict[tuple[str, int], str] = {}
    for entry in schedule.entries:
        try:
            raw = read_member(request_root, entry.member, max_bytes=MAX_REQUEST_BYTES, expected_sha256=entry.request_sha256)
            decode_scheduled_mixed_request(entry, raw, destination_sha256=admission.destinations[entry.ordinal])
        except (OSError, ValueError):
            fail("w2_rank:request")
        key = entry.arm, entry.generation
        if key not in resolved:
            native = entry.arm == NATIVE_ARM
            resolved[key] = (natives[entry.generation].destination(entry.generation) if native
                             else stores[key].destination(entry.generation).sha256)
        require(resolved[key] == admission.destinations[entry.ordinal], "w2_rank:destination")
        if entry.arm == NATIVE_ARM:
            require(planned_command_sha256(natives[entry.generation], entry) == commands[entry.ordinal],
                    "w2_rank:native_command")
    require(root_identity(request_root) == requests_identity, "w2_rank:request_root_replaced")
    directory = run_bound_mixed_attempt(
        attempts_root, request_root, admission.declaration, admission.schedule, admission.source_files,
        admission.authority, store_routes=stores, native_routes=natives, validate_envelope=validate_envelope,
    )
    terminal_sha256 = digest_bytes(read_member(directory, "terminal.json", max_bytes=MAX_JSON_BYTES))
    stream = read_completed_mixed_attempt(
        directory, admission.declaration, admission.schedule, admission.authority,
        expected_terminal_sha256=terminal_sha256, expected_destinations=admission.destinations,
    )
    delivery = stream.native_stdout
    if delivery is None or stream.observation_count != len(schedule.entries):
        fail("w2_rank:readback")
    return RankResult(admission.attempt_id, directory, admission.admission_sha256, terminal_sha256,
                      stream.journal_sha256, delivery.sha256, stream.observation_count, delivery.delivered_frames)


def run_matched_rank(
    study: MatchedStudy,
    *,
    attempt_id: str,
    candidate_sources: Mapping[str, bytes],
    request_root: Path,
    attempts_root: Path,
    store_routes: Mapping[tuple[str, int], MixedStoreRoute],
    native_routes: Mapping[int, MixedNativeRoute],
    validate_envelope: Callable[[dict[str, Any]], None],
) -> RankResult:
    """Engine entry: project with the routes' planned native commands, then rank without the study."""
    require(_disjoint_roots(attempts_root, request_root), "w2_rank:roots")
    natives = dict(native_routes)

    def native_command(entry: ScheduledMixedRequest) -> str:
        route = natives.get(entry.generation)
        if route is None:
            fail("w2_rank:route_census")
        return planned_command_sha256(route, entry)

    admission = project_rank_admission(
        study, attempt_id=attempt_id, candidate_sources=candidate_sources, native_command=native_command,
        request_root=request_root,
    )
    return run_admitted_rank(
        admission, attempts_root=attempts_root, request_root=request_root, store_routes=store_routes,
        native_routes=natives, validate_envelope=validate_envelope,
    )
