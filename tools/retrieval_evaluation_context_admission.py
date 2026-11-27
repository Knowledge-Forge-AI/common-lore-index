"""One-use admission and capture for an externally authorized W4 projection."""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from retrieval_body_study_files import publish_member, read_member
from retrieval_evaluation_attempts import AttemptJournal, admit_attempt
from retrieval_evaluation_context_observation import decode_context_observation
from retrieval_evaluation_context_projection_manifest import verify_context_projection_manifest
from retrieval_evaluation_context_request import (
    MAX_REQUEST_BYTES,
    GraphExecutionRequest,
    NativeExecutionRequest,
)
from retrieval_evaluation_context_schedule import (
    ContextExecutionSchedule,
    decode_context_execution_schedule,
    decode_scheduled_context_request,
)
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES,
    canonical_bytes,
    check_keys,
    digest_bytes,
    digest_value,
    require,
    safe_id,
    strict_json,
)

SCHEMA = "cloe-context-held-out-admission-v1"
_FIELDS = (
    "schema", "attempt_id", "criteria_sha256", "projection_sha256", "calibration_attempt_id",
    "calibration_terminal_sha256", "candidate_closure_digests", "schedule_sha256", "case_ids",
)
ContextCapture = Callable[[GraphExecutionRequest | NativeExecutionRequest, bytes, str], bytes]


@dataclass(frozen=True, slots=True)
class ContextAdmissionEvidence:
    """Trusted receipt anchor, live measurements and custodian-verified calibration identity."""

    admission_sha256: str
    criteria_sha256: str
    projection_sha256: str
    calibration_attempt_id: str
    calibration_terminal_sha256: str
    projection_manifest_raw: bytes
    catalog_sha256: str


def claim_context_attempt(
    attempts_root: Path,
    admission_raw: bytes,
    schedule_raw: bytes,
    source_files: Mapping[str, bytes],
    evidence: ContextAdmissionEvidence,
) -> tuple[AttemptJournal, ContextExecutionSchedule]:
    """Match exact authority and exclusively persist the claim before request access."""
    require(type(admission_raw) is bytes and len(admission_raw) <= MAX_JSON_BYTES,
            "context_admission:bytes")
    require(digest_bytes(admission_raw) == digest_value(evidence.admission_sha256, "context_admission_sha256"),
            "context_admission:digest")
    record = check_keys(strict_json(admission_raw), _FIELDS, "context_admission")
    require(admission_raw == canonical_bytes(record), "context_admission:noncanonical")
    require(record["schema"] == SCHEMA, "context_admission:protocol")
    for key, actual in (("criteria_sha256", evidence.criteria_sha256),
                        ("projection_sha256", evidence.projection_sha256)):
        require(record[key] == digest_value(actual, key), f"context_admission:{key}")
    require(isinstance(record["candidate_closure_digests"], dict) and record["candidate_closure_digests"],
            "context_admission:source_closure")
    require(type(record["case_ids"]) is list, "context_admission:case_ids")
    attempt = safe_id(record["attempt_id"], "context_admission_attempt")
    calibration_attempt = safe_id(record["calibration_attempt_id"], "context_admission_calibration_attempt")
    require(attempt != calibration_attempt, "context_admission:attempt_reuses_calibration")
    schedule = decode_context_execution_schedule(
        schedule_raw, expected_sha256=record["schedule_sha256"], expected_attempt_id=attempt,
        expected_case_ids=record["case_ids"],
    )
    verify_context_projection_manifest(
        evidence.projection_manifest_raw, schedule_raw, expected_projection_sha256=evidence.projection_sha256,
        expected_attempt_id=attempt, expected_catalog_sha256=evidence.catalog_sha256,
    )
    require(
        calibration_attempt == evidence.calibration_attempt_id
        and record["calibration_terminal_sha256"] == digest_value(
            evidence.calibration_terminal_sha256, "context_calibration_terminal",
        ),
        "context_admission:calibration",
    )
    journal = admit_attempt(
        attempts_root, record | {"admission_sha256": evidence.admission_sha256}, source_files,
        input_files={
            "admission.json": admission_raw, "schedule.json": schedule_raw, "projection.json": evidence.projection_manifest_raw,
        },
    )
    return journal, schedule


def run_claimed_context_attempt(
    attempts_root: Path,
    request_root: Path,
    admission_raw: bytes,
    schedule_raw: bytes,
    source_files: Mapping[str, bytes],
    evidence: ContextAdmissionEvidence,
    *,
    capture: ContextCapture,
) -> Path:
    """Run one admitted schedule and retain exact receipts. The caller owns activation."""
    journal, schedule = claim_context_attempt(attempts_root, admission_raw, schedule_raw, source_files, evidence)
    phase = "request_read"
    try:
        for entry in schedule.entries:
            fields = {"index": entry.ordinal, "slot": asdict(entry.slot), "request_sha256": entry.request_sha256}
            phase = "request_read"
            journal.append(fields | {"event": "opened"})
            raw = read_member(
                request_root, entry.request_member, max_bytes=MAX_REQUEST_BYTES,
                expected_sha256=entry.request_sha256,
            )
            request = decode_scheduled_context_request(entry, raw)
            phase = "capture"
            receipt = capture(request, raw, entry.request_sha256)
            digest = digest_bytes(receipt)
            decode_context_observation(
                receipt, expected_sha256=digest, request_raw=raw, expected_request_sha256=entry.request_sha256,
            )
            phase = "receipt_publication"
            publish_member(journal.directory, f"observations/{entry.ordinal:03d}.json", receipt)
            journal.append(fields | {"event": "closed", "receipt_sha256": digest})
    except BaseException as error:
        try:
            journal.finish("failed", {"status": "failed", "attempt_id": schedule.attempt_id, "phase": phase})
        except Exception:
            error.add_note("Context failure terminal could not be persisted")
        raise
    journal.finish("completed", {"status": "completed", "attempt_id": schedule.attempt_id})
    return journal.directory
