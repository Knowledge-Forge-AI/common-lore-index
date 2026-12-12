"""Create the custodian-side W2 query member and schedule projection."""

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import product

from retrieval_evaluation_matched_binding import SOURCE_MEMBER, MatchedStudy
from retrieval_evaluation_mixed_admission import MixedAdmission
from retrieval_evaluation_mixed_ranking import NATIVE_LAUNCH_PLAN_MEMBER, NATIVE_LAUNCH_PLAN_SCHEMA
from retrieval_evaluation_mixed_request import SCHEMA as REQUEST_SCHEMA, _plan_keys
from retrieval_evaluation_mixed_schedule import (
    SCHEMA as SCHEDULE_SCHEMA, ScheduledMixedRequest, decode_mixed_execution_schedule, decode_scheduled_mixed_request,
)
from retrieval_evaluation_public_calibration_inputs import SCHEMA as PUBLIC_CALIBRATION_SCHEMA
from retrieval_evaluation_schema import EvaluationTask, TaskCatalog
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, digest_bytes, digest_value, require, safe_id, strict_json,
)


@dataclass(frozen=True, slots=True)
class MixedRequestProjection:
    """The scoring-free query members and the schedule that authenticates them."""

    schedule: bytes
    members: tuple[tuple[str, bytes], ...]
    cases: tuple[tuple[str, int], ...]
    destinations: tuple[str, ...]


def _read_catalog(catalog_raw: bytes, expected_catalog_sha256: str) -> TaskCatalog:
    trusted_catalog = digest_value(expected_catalog_sha256, "mixed_projection_catalog")
    require(type(catalog_raw) is bytes and len(catalog_raw) <= MAX_JSON_BYTES
            and digest_bytes(catalog_raw) == trusted_catalog, "mixed_projection:catalog_digest")
    record = strict_json(catalog_raw)
    require(type(record) is dict, "mixed_projection:catalog_object")
    try:
        catalog = TaskCatalog.from_mapping(record)
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        raise ValueError("mixed_projection:catalog_schema") from None
    require(catalog_raw == canonical_bytes(catalog.to_dict(), ascii_only=True), "mixed_projection:catalog_encoding")
    return catalog


def project_public_calibration_catalog(catalog_raw: bytes, *, expected_catalog_sha256: str) -> bytes:
    """Project only the approved public calibration rows inside the custodian role."""
    catalog = _read_catalog(catalog_raw, expected_catalog_sha256)
    return canonical_bytes({
        "schema": PUBLIC_CALIBRATION_SCHEMA,
        "catalog_sha256": expected_catalog_sha256,
        "tasks": [task.to_dict() for task in catalog.calibration_tasks()],
    }, ascii_only=True)


def project_mixed_requests(
    catalog_raw: bytes,
    *,
    expected_catalog_sha256: str,
    expected_cases: tuple[tuple[str, int], ...],
    attempt_id: str,
    destination_digests: Mapping[tuple[str, int], str],
) -> MixedRequestProjection:
    """Project the admitted case order without carrying grading fields into rank."""
    catalog = _read_catalog(catalog_raw, expected_catalog_sha256)
    return project_mixed_tasks(
        catalog.held_out_tasks(), expected_cases=expected_cases, attempt_id=attempt_id,
        destination_digests=destination_digests,
    )


def project_mixed_tasks(
    tasks: tuple[EvaluationTask, ...],
    *,
    expected_cases: tuple[tuple[str, int], ...],
    attempt_id: str,
    destination_digests: Mapping[tuple[str, int], str],
) -> MixedRequestProjection:
    """Encode the wire requests from already validated custodian tasks."""
    cases = tuple((task.task_id, task.generation) for task in tasks)
    require(cases == expected_cases, "mixed_projection:case_census")
    attempt = safe_id(attempt_id, "mixed_projection_attempt")
    targets = dict(destination_digests)
    require(set(targets) == {(arm, generation) for arm in W3_DEFAULT_ARMS for _, generation in cases},
            "mixed_projection:destination_census")
    entries = []
    members = []
    destinations = []
    for ordinal, (arm, task, repetition) in enumerate(product(W3_DEFAULT_ARMS, tasks, (1, 2, 3))):
        destination = targets[arm, task.generation]
        _, allowed = _plan_keys(arm, task.requested_mode, task.intended_match_surface == "direct_handoff")
        destination_key = "native_view_sha256" if arm == "native_tools_baseline" else "publication_sha256"
        raw = canonical_bytes({
            "schema": REQUEST_SCHEMA, "task_id": task.task_id, "generation": task.generation,
            "arm": arm, "repetition": repetition, "graph_id": task.graph_id,
            "selected_bindings": task.selected_bindings, "source_path_prefix": task.source_path_prefix,
            "requested_mode": task.requested_mode, "intended_match_surface": task.intended_match_surface,
            "question": task.question, "destination": {destination_key: destination},
            "query_plan": {key: value for key, value in task.permitted_query_plan.items() if key in allowed},
        })
        entry = ScheduledMixedRequest(ordinal, task.task_id, task.generation, arm, repetition, digest_bytes(raw))
        decode_scheduled_mixed_request(entry, raw, destination_sha256=destination)
        entries.append({
            "task_id": entry.task_id, "generation": entry.generation, "arm": entry.arm,
            "repetition": entry.repetition, "request_sha256": entry.request_sha256,
        })
        members.append((entry.member, raw))
        destinations.append(destination)
    schedule = canonical_bytes({"schema": SCHEDULE_SCHEMA, "attempt_id": attempt, "entries": entries})
    decode_mixed_execution_schedule(
        schedule, expected_sha256=digest_bytes(schedule), expected_attempt_id=attempt, expected_cases=cases,
    )
    return MixedRequestProjection(schedule, tuple(members), cases, tuple(destinations))


@dataclass(frozen=True, slots=True)
class MixedAdmissionBundle:
    declaration: bytes
    authority: MixedAdmission
    native_launch_plan: bytes


def bind_mixed_admission(
    *,
    attempt_id: str,
    projection: MixedRequestProjection,
    expected_schedule_sha256: str,
    expected_cases: tuple[tuple[str, int], ...],
    command_digests: Mapping[int, str],
    candidate_source_digests: Mapping[str, str],
) -> MixedAdmissionBundle:
    """Bind exact native ordinals and independently measured commands to admission."""
    require(projection.cases == expected_cases, "mixed_projection:admission_case_census")
    schedule = decode_mixed_execution_schedule(
        projection.schedule, expected_sha256=expected_schedule_sha256,
        expected_attempt_id=attempt_id, expected_cases=expected_cases,
    )
    native_slots = tuple(entry for entry in schedule.entries if entry.arm == "native_tools_baseline")
    commands = dict(command_digests)
    require(all(type(ordinal) is int for ordinal in commands) and set(commands) == {s.ordinal for s in native_slots},
            "mixed_projection:native_command_census")
    require(len(projection.destinations) == len(projection.members) == len(schedule.entries),
            "mixed_projection:destination_census")
    for entry, (name, raw), destination in zip(schedule.entries, projection.members, projection.destinations, strict=True):
        require(name == entry.member, "mixed_projection:member_name")
        decode_scheduled_mixed_request(entry, raw, destination_sha256=destination)
    closure_digests = {name: digest_value(value, "mixed_projection_source") for name, value in candidate_source_digests.items()}
    require(NATIVE_LAUNCH_PLAN_MEMBER not in closure_digests, "mixed_projection:native_plan_collision")
    native_plan = canonical_bytes({
        "schema": NATIVE_LAUNCH_PLAN_SCHEMA,
        "slots": [{
            "ordinal": slot.ordinal, "request_sha256": slot.request_sha256,
            "destination_sha256": projection.destinations[slot.ordinal],
            "command_sha256": digest_value(commands[slot.ordinal], "mixed_projection_native_command"),
        } for slot in native_slots],
    })
    closure_digests[NATIVE_LAUNCH_PLAN_MEMBER] = digest_bytes(native_plan)
    declaration = canonical_bytes({
        "schema": "cloe-mixed-held-out-admission-v1", "attempt_id": schedule.attempt_id,
        "schedule_sha256": expected_schedule_sha256,
        "candidate_closure_digests": closure_digests,
    })
    return MixedAdmissionBundle(declaration, MixedAdmission(digest_bytes(declaration), expected_cases), native_plan)


def project_matched_admission(
    study: MatchedStudy,
    *,
    attempt_id: str,
    command_digests: Mapping[int, str],
    candidate_source_digests: Mapping[str, str],
) -> tuple[MixedRequestProjection, MixedAdmissionBundle]:
    """Use the witnessed schedule and include the binding as a retained source member."""
    require(SOURCE_MEMBER not in candidate_source_digests, "matched_projection:binding_collision")
    require(dict(candidate_source_digests) == dict(study.candidate_digests), "matched_projection:source")
    projection = project_mixed_tasks(
        study.tasks, expected_cases=study.cases, attempt_id=attempt_id, destination_digests=study.destinations,
    )
    bundle = bind_mixed_admission(
        attempt_id=attempt_id, projection=projection, expected_schedule_sha256=study.schedule_sha256,
        expected_cases=study.cases, command_digests=command_digests,
        candidate_source_digests=dict(candidate_source_digests) | {SOURCE_MEMBER: digest_bytes(study.raw_binding)},
    )
    return projection, bundle
