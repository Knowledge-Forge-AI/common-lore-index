"""Validate the finite W4 execution schedule before opening request files."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import product

from retrieval_evaluation_context_request import (
    _GRAPH_ARMS,
    _NATIVE_ARM,
    ContextExecutionSlot,
    GraphExecutionRequest,
    NativeExecutionRequest,
    decode_context_execution_request,
)
from retrieval_supplement_primitives import (
    canonical_bytes,
    check_keys,
    digest_bytes,
    digest_value,
    require,
    safe_id,
    strict_json,
)

SCHEMA = "cloe-context-execution-schedule-v1"
MAX_SCHEDULE_BYTES = 64 * 1024
_CASE_COUNT = 10
_ARMS = (_NATIVE_ARM, *_GRAPH_ARMS)
_REPETITIONS = (1, 2, 3)
SLOT_COUNT = _CASE_COUNT * len(_ARMS) * len(_REPETITIONS)


@dataclass(frozen=True, slots=True)
class ScheduledContextRequest:
    ordinal: int
    slot: ContextExecutionSlot
    request_sha256: str

    @property
    def request_member(self) -> str:
        return f"requests/{self.ordinal:03d}.json"


@dataclass(frozen=True, slots=True)
class ContextExecutionSchedule:
    attempt_id: str
    entries: tuple[ScheduledContextRequest, ...]


def iter_context_schedule_slots(case_ids: Sequence[str]) -> Iterator[ContextExecutionSlot]:
    """Derive the exact order for both producing and reading the schedule."""
    require(not isinstance(case_ids, str) and len(case_ids) == _CASE_COUNT, "context_schedule:case_count")
    cases = tuple(safe_id(case, "context_schedule_case") for case in case_ids)
    require(len(set(cases)) == _CASE_COUNT, "context_schedule:duplicate_case")
    return (ContextExecutionSlot(case, arm, repetition) for case, arm, repetition in product(cases, _ARMS, _REPETITIONS))


def decode_context_execution_schedule(
    raw: bytes, *, expected_sha256: str, expected_attempt_id: str, expected_case_ids: Sequence[str],
) -> ContextExecutionSchedule:
    """Validate exact schedule bytes against the authority's attempt and ordered cases.

    This performs no filesystem access or durable one-use admission.
    """
    require(type(raw) is bytes and len(raw) <= MAX_SCHEDULE_BYTES, "context_schedule:bytes")
    require(digest_bytes(raw) == digest_value(expected_sha256, "context_schedule_sha256"), "context_schedule:digest")
    schedule = check_keys(
        strict_json(raw, maximum_bytes=MAX_SCHEDULE_BYTES), ("schema", "attempt_id", "entries"), "context_schedule",
    )
    require(raw == canonical_bytes(schedule), "context_schedule:noncanonical")
    require(schedule["schema"] == SCHEMA, "context_schedule:schema")
    attempt_id = safe_id(schedule["attempt_id"], "context_schedule_attempt")
    require(attempt_id == expected_attempt_id, "context_schedule:attempt")
    return ContextExecutionSchedule(attempt_id, _decode_entries(schedule["entries"], expected_case_ids))


def _decode_entries(entries: object, case_ids: Sequence[str]) -> tuple[ScheduledContextRequest, ...]:
    expected = tuple(iter_context_schedule_slots(case_ids))
    require(type(entries) is list and len(entries) == len(expected), "context_schedule:slot_count")
    assert isinstance(entries, list)
    decoded = []
    for ordinal, (entry, slot) in enumerate(zip(entries, expected, strict=True)):
        row = check_keys(entry, ("case_id", "arm", "repetition", "request_sha256"), "context_schedule_entry")
        require(
            row["case_id"] == slot.case_id and row["arm"] == slot.arm
            and type(row["repetition"]) is int and row["repetition"] == slot.repetition,
            "context_schedule:slot_order",
        )
        digest = digest_value(row["request_sha256"], "context_schedule_request")
        decoded.append(ScheduledContextRequest(ordinal, slot, digest))
    require(len({item.request_sha256 for item in decoded}) == len(decoded), "context_schedule:duplicate_request_digest")
    return tuple(decoded)


def decode_scheduled_context_request(
    entry: ScheduledContextRequest, raw: bytes,
) -> GraphExecutionRequest | NativeExecutionRequest:
    """Check the admitted slot's digest and decoded identity after a caller opens its member."""
    request = decode_context_execution_request(raw, expected_sha256=entry.request_sha256)
    require(request.slot == entry.slot, "context_schedule:request_slot")
    return request
