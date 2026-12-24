"""Authenticate a complete mixed-v1 execution schedule without opening requests."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import product

from retrieval_evaluation_mixed_request import MixedExecutionRequest, decode_mixed_execution_request
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_supplement_primitives import (
    canonical_bytes, check_keys, digest_bytes, digest_value, integer, require, safe_id, strict_json,
)


SCHEMA = "cloe-mixed-execution-schedule-v1"
MAX_SCHEDULE_BYTES = 96 * 1024
_CASE_COUNT = 12
_REPETITIONS = (1, 2, 3)
SLOT_COUNT = _CASE_COUNT * len(W3_DEFAULT_ARMS) * len(_REPETITIONS)


@dataclass(frozen=True, slots=True)
class ScheduledMixedRequest:
    ordinal: int
    task_id: str
    generation: int
    arm: str
    repetition: int
    request_sha256: str

    @property
    def member(self) -> str:
        return f"requests/{self.ordinal:03d}.json"


@dataclass(frozen=True, slots=True)
class MixedExecutionSchedule:
    attempt_id: str
    entries: tuple[ScheduledMixedRequest, ...]


def decode_mixed_execution_schedule(
    raw: bytes, *, expected_sha256: str, expected_attempt_id: str, expected_cases: Sequence[tuple[str, int]],
) -> MixedExecutionSchedule:
    """Match the authorized attempt and exact ordered case identities and generations."""
    require(type(raw) is bytes and len(raw) <= MAX_SCHEDULE_BYTES, "mixed_schedule:bytes")
    require(digest_bytes(raw) == digest_value(expected_sha256, "mixed_schedule_sha256"), "mixed_schedule:digest")
    row = check_keys(
        strict_json(raw, maximum_bytes=MAX_SCHEDULE_BYTES), ("schema", "attempt_id", "entries"), "mixed_schedule",
    )
    require(raw == canonical_bytes(row), "mixed_schedule:noncanonical")
    require(row["schema"] == SCHEMA, "mixed_schedule:schema")
    attempt_id = safe_id(row["attempt_id"], "mixed_schedule_attempt")
    require(attempt_id == expected_attempt_id, "mixed_schedule:attempt")
    return MixedExecutionSchedule(attempt_id, _decode_entries(row["entries"], expected_cases))


def _decode_entries(entries: object, expected_cases: Sequence[tuple[str, int]]) -> tuple[ScheduledMixedRequest, ...]:
    require(len(expected_cases) == _CASE_COUNT, "mixed_schedule:case_count")
    cases = tuple(
        (safe_id(task_id, "mixed_schedule_task"), integer(generation, "mixed_schedule_generation", 1, 2))
        for task_id, generation in expected_cases
    )
    require(len({task_id for task_id, _ in cases}) == _CASE_COUNT, "mixed_schedule:duplicate_case")
    require(type(entries) is list and len(entries) == SLOT_COUNT, "mixed_schedule:slot_count")
    assert isinstance(entries, list)
    slots = product(W3_DEFAULT_ARMS, cases, _REPETITIONS)
    decoded = []
    for ordinal, (entry, (arm, (task_id, generation), repetition)) in enumerate(zip(entries, slots, strict=True)):
        item = check_keys(
            entry, ("task_id", "generation", "arm", "repetition", "request_sha256"), "mixed_schedule_entry",
        )
        require(
            (item["task_id"], item["arm"]) == (task_id, arm)
            and type(item["generation"]) is int and item["generation"] == generation
            and type(item["repetition"]) is int and item["repetition"] == repetition,
            "mixed_schedule:slot_order",
        )
        request_sha256 = digest_value(item["request_sha256"], "mixed_schedule_request")
        decoded.append(ScheduledMixedRequest(ordinal, task_id, generation, arm, repetition, request_sha256))
    require(len({entry.request_sha256 for entry in decoded}) == SLOT_COUNT, "mixed_schedule:duplicate_request")
    return tuple(decoded)


def decode_scheduled_mixed_request(
    entry: ScheduledMixedRequest, raw: bytes, *, destination_sha256: str,
) -> MixedExecutionRequest:
    """Decode the delivered bytes and match their slot to the admitted row."""
    request = decode_mixed_execution_request(
        raw, expected_sha256=entry.request_sha256, destination_sha256=destination_sha256,
    )
    require(
        (request.task_id, request.generation, request.arm, request.repetition)
        == (entry.task_id, entry.generation, entry.arm, entry.repetition),
        "mixed_schedule:request_slot",
    )
    return request
