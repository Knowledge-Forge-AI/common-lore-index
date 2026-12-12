"""Match a closed, preverified W4 journal to the entire scheduled census."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from retrieval_body_study_files import read_member
from retrieval_evaluation_context_observation import (
    MAX_OBSERVATION_BYTES, ContextExecutionObservation, decode_context_observation,
)
from retrieval_evaluation_context_request import MAX_REQUEST_BYTES
from retrieval_evaluation_context_schedule import (
    SLOT_COUNT,
    ContextExecutionSchedule,
    ScheduledContextRequest,
    decode_context_execution_schedule,
    decode_scheduled_context_request,
)
from retrieval_evaluation_historical_evidence import verify_completed_attempt
from retrieval_supplement_primitives import (
    canonical_bytes,
    check_keys,
    digest_value,
    require,
)


@dataclass(frozen=True, slots=True)
class ClosedContextSlot:
    scheduled: ScheduledContextRequest
    receipt_sha256: str

    @property
    def receipt_member(self) -> str:
        return f"observations/{self.scheduled.ordinal:03d}.json"


def read_verified_context_index(
    directory: Path,
    schedule_raw: bytes,
    *,
    expected_terminal_sha256: str,
    expected_schedule_sha256: str,
    expected_attempt_id: str,
    expected_case_ids: Sequence[str],
    expected_admission_sha256: str | None = None,
    expected_criteria_sha256: str | None = None,
    expected_projection_sha256: str | None = None,
) -> tuple[ClosedContextSlot, ...]:
    """Verify the retained chain before exposing the ordered observation member names."""
    terminal_digest = digest_value(expected_terminal_sha256, "context_terminal_sha256")
    schedule = decode_context_execution_schedule(
        schedule_raw, expected_sha256=expected_schedule_sha256,
        expected_attempt_id=expected_attempt_id, expected_case_ids=expected_case_ids,
    )
    archived = verify_completed_attempt(directory, expected_terminal_sha256=terminal_digest)
    declaration = archived["declaration"]
    require(declaration.get("attempt_id") == schedule.attempt_id, "context_terminal:attempt")
    require(declaration.get("schedule_sha256") == expected_schedule_sha256, "context_terminal:schedule_declaration")
    inputs = archived["manifest"]["input_files"]
    require(inputs.get("schedule.json") == expected_schedule_sha256, "context_terminal:schedule_archive")
    if expected_admission_sha256 is not None:
        admission = digest_value(expected_admission_sha256, "context_terminal_admission")
        require(declaration.get("admission_sha256") == inputs.get("admission.json") == admission,
                "context_terminal:admission")
    if expected_criteria_sha256 is not None:
        criteria = digest_value(expected_criteria_sha256, "context_terminal_criteria")
        require(declaration.get("criteria_sha256") == criteria, "context_terminal:criteria")
    if expected_projection_sha256 is not None:
        projection = digest_value(expected_projection_sha256, "context_terminal_projection")
        require(declaration.get("projection_sha256") == inputs.get("projection.json") == projection,
                "context_terminal:projection")
    return decode_closed_context_index(schedule, archived["events"])


def read_verified_context_census(
    directory: Path,
    request_root: Path,
    schedule_raw: bytes,
    *,
    expected_terminal_sha256: str,
    expected_schedule_sha256: str,
    expected_attempt_id: str,
    expected_case_ids: Sequence[str],
    expected_admission_sha256: str | None = None,
    expected_criteria_sha256: str | None = None,
    expected_projection_sha256: str | None = None,
) -> tuple[ClosedContextSlot, ...]:
    """Verify all bound request/receipt pairs before returning the census index."""
    closed = read_verified_context_index(
        directory, schedule_raw, expected_terminal_sha256=expected_terminal_sha256,
        expected_schedule_sha256=expected_schedule_sha256, expected_attempt_id=expected_attempt_id,
        expected_case_ids=expected_case_ids,
        expected_admission_sha256=expected_admission_sha256, expected_criteria_sha256=expected_criteria_sha256,
        expected_projection_sha256=expected_projection_sha256,
    )
    for slot in closed:
        read_closed_context_observation(directory, request_root, slot)
    return closed


def read_closed_context_observation(
    directory: Path, request_root: Path, slot: ClosedContextSlot,
) -> ContextExecutionObservation:
    """Revalidate one member pair from the already verified census index."""
    entry = slot.scheduled
    request = read_member(request_root, entry.request_member, max_bytes=MAX_REQUEST_BYTES,
                          expected_sha256=entry.request_sha256)
    decode_scheduled_context_request(entry, request)
    receipt = read_member(directory, slot.receipt_member, max_bytes=MAX_OBSERVATION_BYTES,
                          expected_sha256=slot.receipt_sha256)
    return decode_context_observation(
        receipt, expected_sha256=slot.receipt_sha256, request_raw=request,
        expected_request_sha256=entry.request_sha256,
    )


def decode_closed_context_index(
    schedule: ContextExecutionSchedule, events: Sequence[object],
) -> tuple[ClosedContextSlot, ...]:
    """Check an already authenticated terminal event stream before any receipt is read."""
    require(len(schedule.entries) == SLOT_COUNT and len(events) == 2 * SLOT_COUNT, "context_terminal:event_count")
    checked: list[ClosedContextSlot] = []
    for entry, opened, closed in zip(schedule.entries, events[::2], events[1::2], strict=True):
        common = {"index": entry.ordinal, "slot": asdict(entry.slot), "request_sha256": entry.request_sha256}
        open_row = check_keys(opened, (*common, "event"), "context_terminal_open")
        require(canonical_bytes(open_row) == canonical_bytes(common | {"event": "opened"}),
                "context_terminal:open_correspondence")
        close_row = check_keys(closed, (*common, "event", "receipt_sha256"), "context_terminal_close")
        receipt_sha256 = digest_value(close_row["receipt_sha256"], "context_terminal_receipt")
        require(canonical_bytes(close_row) == canonical_bytes(
            common | {"event": "closed", "receipt_sha256": receipt_sha256}
        ), "context_terminal:close_correspondence")
        checked.append(ClosedContextSlot(entry, receipt_sha256))
    require(len({row.receipt_sha256 for row in checked}) == len(checked), "context_terminal:duplicate_receipt")
    return tuple(checked)
