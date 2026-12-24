"""Join a sealed W4 grade to the exact observations without opening gold."""

from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from retrieval_evaluation_context_observation import ContextExecutionObservation, NativeContextObservation
from retrieval_evaluation_context_projection_manifest import context_projection_manifest
from retrieval_evaluation_context_retention_outcome import ContextRetentionEvidence, RetentionOutcome
from retrieval_evaluation_context_terminal import read_closed_context_observation, read_verified_context_index
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, require, strict_json,
)

GRADE_TERMINAL_SCHEMA = "cloe-context-grade-terminal-v1"
RETENTION_TERMINAL_SCHEMA = "cloe-context-grade-terminal-v2"


@dataclass(frozen=True, slots=True)
class ContextGradeIdentity:
    attempt_id: str
    release_sha256: str
    admission_sha256: str
    terminal_sha256: str
    schedule_sha256: str
    criteria_sha256: str
    gold_sha256: str


@dataclass(frozen=True, slots=True)
class ContextRetentionGradeIdentity(ContextGradeIdentity):
    catalog_sha256: str


@dataclass(frozen=True, slots=True)
class GradedContextObservation:
    ordinal: int
    observation: ContextExecutionObservation
    first_rank: int | None
    retention: ContextRetentionEvidence | None = None


def _decode_retention(value: object, *, graph_available: bool) -> ContextRetentionEvidence:
    row = check_keys(value, ("ambiguity", "duplicate_path"), "context_grade_retention")
    try:
        result = ContextRetentionEvidence(RetentionOutcome(row["ambiguity"]), RetentionOutcome(row["duplicate_path"]))
    except (ValueError, TypeError):
        raise ValueError("context_grade_readback:retention") from None
    require(result.duplicate_path != RetentionOutcome.INCOMPLETE, "context_grade_readback:retention")
    require(not graph_available or result.duplicate_path != RetentionOutcome.UNAVAILABLE,
            "context_grade_readback:retention_status")
    for outcome in (result.ambiguity, result.duplicate_path):
        require(graph_available or outcome in {RetentionOutcome.UNAVAILABLE, RetentionOutcome.NOT_APPLICABLE},
                "context_grade_readback:retention_status")
    return result


def iter_verified_context_grades(
    directory: Path,
    request_root: Path,
    schedule_raw: bytes,
    grade_raw: bytes,
    *,
    expected_identity: ContextGradeIdentity,
    expected_grade_sha256: str,
    expected_case_ids: Sequence[str],
) -> Iterator[GradedContextObservation]:
    """Stream in schedule order. An assessment must exhaust the iterator before publishing."""
    require(type(grade_raw) is bytes and len(grade_raw) <= MAX_JSON_BYTES, "context_grade_readback:bytes")
    require(digest_bytes(grade_raw) == digest_value(expected_grade_sha256, "context_grade_readback"),
            "context_grade_readback:digest")
    identity = asdict(expected_identity)
    for key, value in identity.items():
        if key != "attempt_id":
            digest_value(value, f"context_grade_readback_{key}")
    grade = check_keys(strict_json(grade_raw), ("schema", *identity, "status", "slots"), "context_grade_readback")
    require(grade_raw == canonical_bytes(grade), "context_grade_readback:noncanonical")
    with_retention = isinstance(expected_identity, ContextRetentionGradeIdentity)
    schema = RETENTION_TERMINAL_SCHEMA if with_retention else GRADE_TERMINAL_SCHEMA
    require(grade["schema"] == schema and grade["status"] == "graded",
            "context_grade_readback:terminal")
    require(all(grade[key] == value for key, value in identity.items()), "context_grade_readback:identity")

    projection_sha256 = None
    if isinstance(expected_identity, ContextRetentionGradeIdentity):
        projection_sha256 = digest_bytes(context_projection_manifest(
            schedule_raw, attempt_id=expected_identity.attempt_id, catalog_sha256=expected_identity.catalog_sha256,
        ))
    closed = read_verified_context_index(
        directory, schedule_raw,
        expected_terminal_sha256=expected_identity.terminal_sha256,
        expected_schedule_sha256=expected_identity.schedule_sha256,
        expected_attempt_id=expected_identity.attempt_id,
        expected_case_ids=expected_case_ids,
        expected_admission_sha256=expected_identity.admission_sha256,
        expected_criteria_sha256=expected_identity.criteria_sha256,
        expected_projection_sha256=projection_sha256,
    )
    slots = grade["slots"]
    require(type(slots) is list and len(slots) == len(closed), "context_grade_readback:slot_count")
    extra = ("retention",) if with_retention else ()
    applicability: dict[str, tuple[bool, bool]] = {}
    for slot, item in zip(closed, slots, strict=True):
        row = check_keys(item, ("ordinal", "slot", "receipt_sha256", "status", "first_rank", *extra), "context_grade_slot")
        expected = {
            "ordinal": slot.scheduled.ordinal, "slot": asdict(slot.scheduled.slot), "receipt_sha256": slot.receipt_sha256,
        }
        require(canonical_bytes({key: row[key] for key in expected}) == canonical_bytes(expected),
                "context_grade_readback:slot")
        observation = read_closed_context_observation(directory, request_root, slot)
        measurement = observation.measurement
        status = (
            measurement.state.value if isinstance(measurement, NativeContextObservation) else measurement.packet["status"]
        )
        require(row["status"] == status, "context_grade_readback:status")
        rank = row["first_rank"]
        if rank is not None:
            require(type(rank) is int and rank > 0 and status in {"completed", "complete", "partial"},
                    "context_grade_readback:rank")
            if isinstance(measurement, NativeContextObservation):
                candidate_count = len(measurement.envelope.hits)
            else:
                items, neighbors = measurement.packet.get("items"), measurement.packet.get("neighbors")
                if not isinstance(items, list) or not isinstance(neighbors, list):
                    raise ValueError("context_grade_readback:candidates")
                candidate_count = len(items) + len(neighbors)
            require(rank <= candidate_count, "context_grade_readback:rank")
        retention = None
        if with_retention:
            retention = _decode_retention(
                row["retention"], graph_available=not isinstance(measurement, NativeContextObservation)
                and status in {"complete", "partial"},
            )
            applies = (retention.ambiguity != RetentionOutcome.NOT_APPLICABLE,
                       retention.duplicate_path != RetentionOutcome.NOT_APPLICABLE)
            require(applicability.setdefault(observation.slot.case_id, applies) == applies,
                    "context_grade_readback:retention_applicability")
        yield GradedContextObservation(slot.scheduled.ordinal, observation, rank, retention)
