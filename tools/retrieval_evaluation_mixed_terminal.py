"""Verify an exact, complete ungraded mixed-v1 observation stream."""

from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
import hashlib
from typing import Any, cast

from common_lore_index.retrieval.query_contracts import QueryEnvelope
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_mixed_schedule import SLOT_COUNT, MixedExecutionSchedule, ScheduledMixedRequest
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, integer, require, strict_json,
)


NATIVE_STDOUT_DELIVERY_LIMIT_BYTES = 5_120


_ROW_IDENTITY = (
    "attempt_id", "slot_ordinal", "task_id", "generation", "arm_id", "repetition",
    "request_sha256", "destination_sha256",
)
_RECORD_FIELDS = (*_ROW_IDENTITY, "event")
_OBSERVED_FIELDS = (*_RECORD_FIELDS, "execution_state", "elapsed_ns", "byte_accounting", "outcome_sha256", "envelope")
_EXECUTION_STATES = {state.value for state in ExecutionState}
_BYTE_FIELDS = tuple(ByteLayerAccounting().to_dict())


@dataclass(frozen=True, slots=True)
class NativeStdoutDelivery:
    sha256: str
    delivered_frames: int
    maximum_delivered_bytes: int
    over_limit_frames: int
    incomplete_executions: int
    execution_counts: tuple[tuple[str, int], ...]

    @property
    def meets_limit(self) -> bool:
        """Evaluate verified frame lengths separately from query outcomes."""
        return self.delivered_frames > 0 and self.over_limit_frames == 0


@dataclass(frozen=True, slots=True)
class VerifiedMixedObservationStream:
    attempt_id: str
    journal_sha256: str
    observation_count: int
    native_stdout: NativeStdoutDelivery | None = None


def verify_native_stdout_frame(raw: bytes, envelope: dict[str, Any]) -> int:
    """Count the receiver's complete canonical response, including its LF."""
    require(type(raw) is bytes and raw == canonical_bytes(envelope, ascii_only=True) + b"\n",
            "mixed_terminal:native_stdout_frame")
    return len(raw)


def _row(record: bytes, fields: tuple[str, ...], event: str, identity: dict[str, str | int]) -> dict[str, Any]:
    require(type(record) is bytes and 0 < len(record) <= MAX_JSON_BYTES, "mixed_terminal:record_size")
    require(record.endswith(b"\n"), "mixed_terminal:record_framing")
    data = check_keys(strict_json(record[:-1]), fields, "mixed_terminal_record")
    require(record == canonical_bytes(data, ascii_only=True) + b"\n", "mixed_terminal:noncanonical")
    require(data["event"] == event, "mixed_terminal:event")
    require(
        canonical_bytes({key: data[key] for key in _ROW_IDENTITY}) == canonical_bytes(identity),
        "mixed_terminal:slot_identity",
    )
    return data


def decode_mixed_execution_metadata(
    state: object, elapsed_ns: object, byte_accounting: object,
) -> tuple[ExecutionState, int, ByteLayerAccounting]:
    """Decode the metadata common to a verified observation and its native receipt."""
    require(type(state) is str and state in _EXECUTION_STATES, "mixed_terminal:execution_state")
    elapsed = integer(elapsed_ns, "mixed_terminal_elapsed_ns", 0, 2**63 - 1)
    accounting = check_keys(byte_accounting, _BYTE_FIELDS, "mixed_terminal_accounting")
    for name, value in accounting.items():
        if value is not None:
            if name == "agent_completion_cost_usd":
                require(type(value) in (int, float) and value >= 0, "mixed_terminal:accounting")
            else:
                integer(value, "mixed_terminal_accounting", 0, 2**63 - 1)
    return ExecutionState(cast(str, state)), elapsed, ByteLayerAccounting(**accounting)


def _validate_outcome(data: dict[str, Any]) -> None:
    state, _, _ = decode_mixed_execution_metadata(
        data["execution_state"], data["elapsed_ns"], data["byte_accounting"],
    )
    envelope = data["envelope"]
    require(type(envelope) is dict, "mixed_terminal:envelope")
    try:
        normalized = QueryEnvelope.from_mapping(envelope).to_dict()
    except (KeyError, OverflowError, TypeError, ValueError):
        raise ValueError("mixed_terminal:envelope") from None
    require(canonical_bytes(envelope) == canonical_bytes(normalized), "mixed_terminal:envelope")
    semantic = canonical_bytes({"execution_state": state, "envelope": normalized}, ascii_only=True)
    require(digest_bytes(semantic) == digest_value(data["outcome_sha256"], "mixed_terminal_outcome"),
            "mixed_terminal:outcome")


def _identity(attempt: str, entry: ScheduledMixedRequest, destination: str) -> dict[str, str | int]:
    return {
        "attempt_id": attempt, "slot_ordinal": entry.ordinal, "task_id": entry.task_id,
        "generation": entry.generation, "arm_id": entry.arm, "repetition": entry.repetition,
        "request_sha256": entry.request_sha256,
        "destination_sha256": digest_value(destination, "mixed_terminal_destination"),
    }


def verify_mixed_observation_stream(
    journal_lines: Iterable[bytes], schedule: MixedExecutionSchedule, *,
    expected_journal_sha256: str, expected_destinations: Sequence[str],
    native_stdout_frames: Iterable[bytes] | None = None, expected_native_stdout_sha256: str | None = None,
) -> VerifiedMixedObservationStream:
    """Verify the stream after the caller authenticates the completed terminal.

    The caller validates its declaration, source archive and record count,
    and independently resolves each destination for the authorized schedule.
    An optional capture must be the separately authenticated client stdout.
    """
    require(len(schedule.entries) == SLOT_COUNT, "mixed_terminal:schedule_size")
    require(len(expected_destinations) == len(schedule.entries), "mixed_terminal:destinations")
    expected = digest_value(expected_journal_sha256, "mixed_terminal_journal")
    require((native_stdout_frames is None) == (expected_native_stdout_sha256 is None),
            "mixed_terminal:native_stdout_binding")
    journal = hashlib.sha256()
    delivery = hashlib.sha256()
    frames = None if native_stdout_frames is None else iter(native_stdout_frames)
    delivered = maximum_bytes = over_limit = 0
    execution_counts: Counter[str] = Counter()
    lines: Iterator[bytes] = iter(journal_lines)
    for ordinal, (entry, destination) in enumerate(zip(schedule.entries, expected_destinations, strict=True)):
        require(entry.ordinal == ordinal, "mixed_terminal:schedule_ordinal")
        identity = _identity(schedule.attempt_id, entry, destination)
        for event, fields in (("query_started", _RECORD_FIELDS), ("query_observed", _OBSERVED_FIELDS)):
            record = next(lines, b"")
            require(record != b"", "mixed_terminal:missing_event")
            data = _row(record, fields, event, identity)
            journal.update(record)
            if event == "query_observed":
                _validate_outcome(data)
                if frames is not None and entry.arm == "native_tools_baseline":
                    frame = next(frames, b"")
                    frame_bytes = verify_native_stdout_frame(frame, data["envelope"])
                    delivery.update(frame)
                    delivered += 1
                    maximum_bytes = max(maximum_bytes, frame_bytes)
                    over_limit += frame_bytes > NATIVE_STDOUT_DELIVERY_LIMIT_BYTES
                    execution_counts[data["execution_state"]] += 1
    sentinel = object()
    require(next(lines, sentinel) is sentinel, "mixed_terminal:extra_event")
    actual = "sha256:" + journal.hexdigest()
    require(actual == expected, "mixed_terminal:journal")
    native_stdout = None
    if frames is not None:
        require(next(frames, sentinel) is sentinel, "mixed_terminal:extra_native_stdout")
        delivery_sha256 = "sha256:" + delivery.hexdigest()
        require(delivery_sha256 == expected_native_stdout_sha256, "mixed_terminal:native_stdout_digest")
        native_stdout = NativeStdoutDelivery(
            sha256=delivery_sha256,
            delivered_frames=delivered,
            maximum_delivered_bytes=maximum_bytes,
            over_limit_frames=over_limit,
            incomplete_executions=delivered - execution_counts[ExecutionState.COMPLETED],
            execution_counts=tuple((state.value, execution_counts[state]) for state in ExecutionState),
        )
    return VerifiedMixedObservationStream(schedule.attempt_id, actual, len(schedule.entries), native_stdout)
