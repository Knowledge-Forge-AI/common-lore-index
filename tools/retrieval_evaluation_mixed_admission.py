"""Prepare one-use admission and receipt custody for projected W2 requests."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from retrieval_evaluation_matched_binding import SOURCE_MEMBER
from typing import Any

from retrieval_body_study_files import MAX_MEMBER_BYTES, publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_attempts import JournalSizeLimits, admit_attempt
from retrieval_evaluation_historical_evidence import verify_completed_attempt
from retrieval_evaluation_mixed_observation import capture_scheduled_mixed_observation
from retrieval_evaluation_mixed_request import MAX_REQUEST_BYTES, MixedExecutionRequest
from retrieval_evaluation_mixed_schedule import (
    SLOT_COUNT, MixedExecutionSchedule, ScheduledMixedRequest, decode_mixed_execution_schedule,
)
from retrieval_evaluation_mixed_terminal import (
    VerifiedMixedObservationStream, verify_mixed_observation_stream, verify_native_stdout_frame,
)
from retrieval_evaluation_repetitions import TaskOutcome
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, require, safe_id, strict_json,
)

_SCHEMA = "cloe-mixed-held-out-admission-v1"
_NATIVE_ARM = "native_tools_baseline"
_NATIVE_STDOUT = "native.stdout.jsonl"
_MAX_SOURCE_BYTES = 12 * 1024 * 1024
_FIELDS = ("schema", "attempt_id", "schedule_sha256", "candidate_closure_digests")

MixedRun = Callable[[MixedExecutionRequest], tuple[TaskOutcome, bytes | None]]


@dataclass(frozen=True, slots=True)
class MixedAdmission:
    """Digest anchor and case identities supplied independently by the custodian."""

    admission_sha256: str
    cases: tuple[tuple[str, int], ...]


def _decode_admission(
    raw: bytes, schedule_raw: bytes, authority: MixedAdmission,
) -> tuple[dict[str, Any], MixedExecutionSchedule]:
    require(type(raw) is bytes and len(raw) <= MAX_JSON_BYTES, "mixed_admission:bytes")
    require(digest_bytes(raw) == digest_value(authority.admission_sha256, "mixed_admission_sha256"),
            "mixed_admission:digest")
    record = check_keys(strict_json(raw), _FIELDS, "mixed_admission")
    require(raw == canonical_bytes(record), "mixed_admission:noncanonical")
    require(record["schema"] == _SCHEMA, "mixed_admission:schema")
    require(type(record["candidate_closure_digests"]) is dict and record["candidate_closure_digests"],
            "mixed_admission:source_closure")
    schedule = decode_mixed_execution_schedule(
        schedule_raw, expected_sha256=record["schedule_sha256"], expected_cases=authority.cases,
        expected_attempt_id=safe_id(record["attempt_id"], "mixed_admission_attempt"),
    )
    return record, schedule


def run_claimed_mixed_attempt(
    attempts_root: Path,
    request_root: Path,
    declaration_raw: bytes,
    schedule_raw: bytes,
    source_files: Mapping[str, bytes],
    authority: MixedAdmission,
    *,
    resolve_destination: Callable[[ScheduledMixedRequest], str],
    execute: MixedRun,
    validate_envelope: Callable[[dict[str, Any]], None],
) -> Path:
    """Reserve before request IO and retain the receiver's actual native stdout."""
    declaration, schedule = _decode_admission(declaration_raw, schedule_raw, authority)
    candidate = declaration["candidate_closure_digests"]
    if SOURCE_MEMBER in candidate:
        require(SOURCE_MEMBER in source_files and digest_bytes(source_files[SOURCE_MEMBER]) == candidate[SOURCE_MEMBER],
                "matched_rank:study_binding")
    attempts_identity = root_identity(attempts_root)
    requests_identity = root_identity(request_root)
    require(attempts_identity != requests_identity and not attempts_root.is_relative_to(request_root)
            and not request_root.is_relative_to(attempts_root), "mixed_admission:overlapping_roots")
    require(sum(len(source) for source in source_files.values()) <= _MAX_SOURCE_BYTES, "mixed_admission:source_size")
    declaration = declaration | {"admission_sha256": authority.admission_sha256}
    declaration_sha256 = digest_bytes(canonical_bytes(declaration, ascii_only=True) + b"\n")
    journal = admit_attempt(
        attempts_root, declaration, source_files,
        size_limits=JournalSizeLimits(MAX_JSON_BYTES, MAX_MEMBER_BYTES),
        input_files={"admission.json": declaration_raw, "schedule.json": schedule_raw},
    )
    journal_identity = root_identity(journal.directory)
    native_stdout = bytearray()
    destinations: list[str] = []
    received: list[bytes | None] = []
    phase = "request"

    def observe(request: MixedExecutionRequest) -> TaskOutcome:
        outcome, frame = execute(request)
        received.append(frame)
        return outcome

    try:
        for entry in schedule.entries:
            phase = "root"
            require(root_identity(attempts_root) == attempts_identity and root_identity(journal.directory) == journal_identity,
                    "mixed_admission:root_replaced")
            require(root_identity(request_root) == requests_identity, "mixed_admission:request_root_replaced")
            phase = "request"
            raw = read_member(request_root, entry.member, max_bytes=MAX_REQUEST_BYTES, expected_sha256=entry.request_sha256)
            phase = "destination"
            destination = resolve_destination(entry)
            phase = "capture"
            received.clear()
            (_, envelope, _, _), _ = capture_scheduled_mixed_observation(
                schedule, raw, destination_sha256=destination, declaration_sha256=declaration_sha256,
                execute=observe, journal=journal, validate_envelope=validate_envelope,
            )
            phase = "post_capture_destination"
            require(resolve_destination(entry) == destination, "mixed_admission:destination_advanced")
            destinations.append(destination)
            phase = "delivery"
            require(len(received) == 1, "mixed_admission:adapter_contract")
            frame, = received
            if entry.arm == _NATIVE_ARM:
                require(frame is not None, "mixed_admission:missing_native_stdout")
                assert frame is not None
                require(len(native_stdout) + len(frame) <= MAX_MEMBER_BYTES, "mixed_admission:native_stdout_size")
                verify_native_stdout_frame(frame, envelope.to_dict())
                native_stdout.extend(frame)
            else:
                require(frame is None, "mixed_admission:unexpected_native_stdout")
        phase = "receipt"
        require(root_identity(attempts_root) == attempts_identity and root_identity(journal.directory) == journal_identity,
                "mixed_admission:root_replaced")
        capture = bytes(native_stdout)
        capture_sha256 = digest_bytes(capture)
        raw_journal = read_member(journal.directory, "observations.jsonl", max_bytes=MAX_MEMBER_BYTES)
        journal_sha256 = digest_bytes(raw_journal)
        verify_mixed_observation_stream(
            raw_journal.splitlines(keepends=True), schedule, expected_journal_sha256=journal_sha256,
            expected_destinations=destinations, native_stdout_frames=capture.splitlines(keepends=True),
            expected_native_stdout_sha256=capture_sha256,
        )
        publish_member(journal.directory, _NATIVE_STDOUT, capture)
        phase = "completion"
        require(root_identity(attempts_root) == attempts_identity and root_identity(journal.directory) == journal_identity,
                "mixed_admission:root_replaced")
        report = {"attempt_id": schedule.attempt_id, "status": "completed", "native_stdout_sha256": capture_sha256}
        journal.finish("completed", report, expected_journal_sha256=journal_sha256)
        sealed = strict_json(read_member(journal.directory, "terminal.json", max_bytes=MAX_JSON_BYTES))
        require(root_identity(journal.directory) == journal_identity and isinstance(sealed, dict)
                and sealed.get("journal_sha256") == journal_sha256
                and sealed.get("report_sha256") == digest_bytes(canonical_bytes(report, ascii_only=True) + b"\n"),
                "mixed_admission:completion_seal")
    except BaseException as error:
        try:
            require(root_identity(attempts_root) == attempts_identity and root_identity(journal.directory) == journal_identity,
                    "mixed_admission:root_replaced")
            journal.finish("failed", {"attempt_id": schedule.attempt_id, "status": "failed", "phase": phase})
        except Exception:
            error.add_note("Mixed failure terminal could not be persisted")
        raise
    return journal.directory


def read_completed_mixed_attempt(
    directory: Path,
    declaration_raw: bytes,
    schedule_raw: bytes,
    authority: MixedAdmission,
    *,
    expected_terminal_sha256: str,
    expected_destinations: tuple[str, ...],
) -> VerifiedMixedObservationStream:
    """Use the trusted terminal digest to authenticate the report's stdout digest."""
    declaration, schedule = _decode_admission(declaration_raw, schedule_raw, authority)
    require(directory.name == schedule.attempt_id, "mixed_admission:directory")
    journal_identity = root_identity(directory)
    terminal_sha256 = digest_value(expected_terminal_sha256, "mixed_terminal_sha256")
    terminal_raw = read_member(directory, "terminal.json", max_bytes=MAX_JSON_BYTES, expected_sha256=terminal_sha256)
    terminal_record = strict_json(terminal_raw)
    require(isinstance(terminal_record, dict) and terminal_record.get("status") == "completed",
            "mixed_admission:attempt_not_completed")
    retained = verify_completed_attempt(
        directory, expected_terminal_sha256=terminal_sha256,
        read_file=lambda name, maximum: read_member(directory, name, max_bytes=min(maximum, MAX_MEMBER_BYTES)),
    )
    require(retained["declaration"] == (declaration | {"admission_sha256": authority.admission_sha256}), "mixed_admission:retained_declaration")
    require(retained["manifest"]["input_files"] == {
        "admission.json": authority.admission_sha256, "schedule.json": digest_bytes(schedule_raw),
    }, "mixed_admission:retained_inputs")
    terminal = retained["terminal"]
    require(terminal["observation_count"] == 2 * SLOT_COUNT, "mixed_admission:record_count")
    report = check_keys(retained["report"], ("attempt_id", "status", "native_stdout_sha256"), "mixed_admission_report")
    stdout_sha256 = digest_value(report["native_stdout_sha256"], "mixed_admission_stdout")
    capture = read_member(directory, _NATIVE_STDOUT, max_bytes=MAX_MEMBER_BYTES, expected_sha256=stdout_sha256)
    # The historical verifier authenticates the full archive. The stream verifier rechecks
    # the journal's digest, framing and exact per-slot identity during the second read.
    journal = read_member(directory, "observations.jsonl", max_bytes=MAX_MEMBER_BYTES, expected_sha256=terminal["journal_sha256"])
    require(root_identity(directory) == journal_identity, "mixed_admission:root_replaced")
    return verify_mixed_observation_stream(
        journal.splitlines(keepends=True), schedule, expected_journal_sha256=terminal["journal_sha256"],
        expected_destinations=expected_destinations, native_stdout_frames=capture.splitlines(keepends=True),
        expected_native_stdout_sha256=stdout_sha256,
    )
