"""Record an authenticated W2 slot and its ungraded observation together."""

from collections.abc import Callable
from typing import Any

from retrieval_evaluation_attempts import AttemptJournal
from retrieval_evaluation_mixed_request import MixedExecutionRequest
from retrieval_evaluation_mixed_schedule import MixedExecutionSchedule, decode_scheduled_mixed_request
from retrieval_evaluation_repetitions import TaskOutcome, capture_task_observation
from retrieval_supplement_primitives import digest_value, require


def capture_scheduled_mixed_observation(
    schedule: MixedExecutionSchedule,
    raw: bytes,
    *,
    destination_sha256: str,
    declaration_sha256: str,
    execute: Callable[[MixedExecutionRequest], TaskOutcome],
    journal: AttemptJournal,
    validate_envelope: Callable[[dict[str, Any]], None],
) -> tuple[TaskOutcome, dict[str, Any]]:
    """Record the next verified slot after the caller establishes runtime authority."""
    require(journal.directory.name == schedule.attempt_id, "mixed_observation:attempt")
    require(
        journal.declaration_sha256 == digest_value(declaration_sha256, "mixed_observation_declaration"),
        "mixed_observation:declaration",
    )
    recorded = journal.record_count
    require(recorded % 2 == 0, "mixed_observation:incomplete_previous_slot")
    ordinal = recorded // 2
    require(ordinal < len(schedule.entries), "mixed_observation:schedule_complete")
    entry = schedule.entries[ordinal]
    require(entry.ordinal == ordinal, "mixed_observation:wrong_ordinal")
    request = decode_scheduled_mixed_request(entry, raw, destination_sha256=destination_sha256)
    identity = {
        "attempt_id": schedule.attempt_id, "slot_ordinal": ordinal, "task_id": request.task_id,
        "generation": request.generation, "arm_id": request.arm, "repetition": request.repetition,
        "request_sha256": entry.request_sha256, "destination_sha256": request.destination_sha256,
    }
    return capture_task_observation(
        request, request.arm, identity, lambda: execute(request), journal, validate_envelope=validate_envelope,
    )
