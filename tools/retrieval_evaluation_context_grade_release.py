"""Grade an exact W4 census only after separate custodian release."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from retrieval_body_study_files import publish_member, read_member
from retrieval_evaluation_context_catalog import ContextGoldTarget
from retrieval_evaluation_context_grading import grade_graph_targets, grade_native_targets
from retrieval_evaluation_context_grade_readback import GRADE_TERMINAL_SCHEMA, RETENTION_TERMINAL_SCHEMA
from retrieval_evaluation_context_observation import NativeContextObservation
from retrieval_evaluation_context_projection_manifest import verify_context_projection_manifest
from retrieval_evaluation_context_retention import grade_context_retention, verify_context_retention_expectations
from retrieval_evaluation_context_terminal import read_closed_context_observation, read_verified_context_census
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES,
    canonical_bytes,
    check_keys,
    digest_bytes,
    digest_value,
    require,
    safe_id,
    safe_relative_path,
    strict_json,
    text,
)

RELEASE_SCHEMA = "cloe-context-grade-release-v1"
GOLD_SCHEMA = "cloe-context-gold-projection-v1"
RETENTION_RELEASE_SCHEMA = "cloe-context-grade-release-v2"
RETENTION_GOLD_SCHEMA = "cloe-context-gold-projection-v2"
GOLD_MEMBER = "gold.json"
_RELEASE_DIGESTS = (
    "admission_sha256", "terminal_sha256", "schedule_sha256", "criteria_sha256", "gold_sha256",
)


@dataclass(frozen=True, slots=True)
class _CaseGold:
    targets: tuple[ContextGoldTarget, ...]
    expect_ambiguous: bool = False
    expect_duplicate_path: bool = False

    def retention(self, packet: dict) -> dict:
        return asdict(grade_context_retention(
            packet, ambiguity_targets=self.targets if self.expect_ambiguous else (),
            duplicate_path_targets=self.targets if self.expect_duplicate_path else (),
        ))


def _gold_projection(raw: bytes, case_ids: Sequence[str], catalog_sha256: str | None) -> dict[str, _CaseGold]:
    with_retention = catalog_sha256 is not None
    extra = ("catalog_sha256",) if with_retention else ()
    document = check_keys(strict_json(raw), ("schema", "cases", *extra), "context_gold")
    require(raw == canonical_bytes(document), "context_gold:noncanonical")
    require(document["schema"] == (RETENTION_GOLD_SCHEMA if with_retention else GOLD_SCHEMA), "context_gold:schema")
    if with_retention:
        require(document["catalog_sha256"] == catalog_sha256, "context_gold:catalog")
    cases = document["cases"]
    require(type(cases) is list and len(cases) == len(case_ids), "context_gold:case_count")
    gold = {}
    for case_id, item in zip(case_ids, cases, strict=True):
        flags = ("expect_ambiguous", "expect_duplicate_path") if with_retention else ()
        row = check_keys(item, ("case_id", "targets", *flags), "context_gold_case")
        require(row["case_id"] == case_id, "context_gold:case_order")
        require(type(row["targets"]) is list and row["targets"], "context_gold:targets")
        targets = []
        for value in row["targets"]:
            target = check_keys(value, (
                "canonical_key", "source_binding_id", "source_relative_path", "relevance_grade", "role_expectation",
            ), "context_gold_target")
            targets.append(ContextGoldTarget(
                canonical_key=text(target["canonical_key"], "context_gold_key"),
                source_binding_id=text(target["source_binding_id"], "context_gold_binding"),
                source_relative_path=safe_relative_path(target["source_relative_path"]),
                relevance_grade=target["relevance_grade"], role_expectation=target["role_expectation"],
            ).validate())
        require(all(type(row[flag]) is bool for flag in flags), "context_gold:applicability")
        case = _CaseGold(tuple(targets), **{flag: row[flag] for flag in flags})
        if with_retention:
            verify_context_retention_expectations(
                case.targets, expect_ambiguous=case.expect_ambiguous, expect_duplicate_path=case.expect_duplicate_path,
            )
        gold[case_id] = case
    return gold


def run_released_context_grading(
    directory: Path,
    request_root: Path,
    gold_root: Path,
    grading_authority_root: Path,
    schedule_raw: bytes,
    release_raw: bytes,
    *,
    expected_release_sha256: str,
    projection_manifest_raw: bytes | None = None,
    admission_raw: bytes | None = None,
) -> bytes:
    """Verify the ranking evidence, reserve the release, then open the exact gold projection."""
    require(type(release_raw) is bytes and len(release_raw) <= MAX_JSON_BYTES, "context_grade_release:bytes")
    require(digest_bytes(release_raw) == digest_value(expected_release_sha256, "context_grade_release"),
            "context_grade_release:digest")
    document = strict_json(release_raw)
    with_retention = isinstance(document, dict) and document.get("schema") == RETENTION_RELEASE_SCHEMA
    digest_fields = (*_RELEASE_DIGESTS, "catalog_sha256") if with_retention else _RELEASE_DIGESTS
    release = check_keys(document, (
        "schema", "attempt_id", "case_ids", *digest_fields,
    ), "context_grade_release")
    require(release_raw == canonical_bytes(release), "context_grade_release:noncanonical")
    require(release["schema"] in (RELEASE_SCHEMA, RETENTION_RELEASE_SCHEMA), "context_grade_release:protocol")
    attempt = safe_id(release["attempt_id"], "context_grade_attempt")
    require(type(release["case_ids"]) is list, "context_grade_release:case_ids")
    case_ids = tuple(safe_id(case, "context_grade_case") for case in release["case_ids"])
    anchors = {key: digest_value(release[key], f"context_grade_{key}") for key in digest_fields}
    verified_projection = None
    if with_retention:
        require(type(projection_manifest_raw) is bytes, "context_grade_release:projection_required")
        assert isinstance(projection_manifest_raw, bytes)
        require(len(projection_manifest_raw) <= MAX_JSON_BYTES, "context_grade_release:projection_size")
        require(type(admission_raw) is bytes, "context_grade_release:admission_required")
        assert isinstance(admission_raw, bytes)
        require(len(admission_raw) <= MAX_JSON_BYTES and digest_bytes(admission_raw) == anchors["admission_sha256"],
                "context_grade_release:admission_digest")
        admission = strict_json(admission_raw)
        require(isinstance(admission, dict) and "projection_sha256" in admission, "context_grade_release:admission")
        verified_projection = verify_context_projection_manifest(
            projection_manifest_raw, schedule_raw, expected_projection_sha256=admission["projection_sha256"],
            expected_attempt_id=attempt, expected_catalog_sha256=anchors["catalog_sha256"],
        )
    closed = read_verified_context_census(
        directory, request_root, schedule_raw, expected_terminal_sha256=anchors["terminal_sha256"],
        expected_schedule_sha256=anchors["schedule_sha256"], expected_attempt_id=attempt,
        expected_case_ids=case_ids, expected_admission_sha256=anchors["admission_sha256"],
        expected_criteria_sha256=anchors["criteria_sha256"], expected_projection_sha256=verified_projection,
    )
    terminal_schema = RETENTION_TERMINAL_SCHEMA if with_retention else GRADE_TERMINAL_SCHEMA
    identity = {"attempt_id": attempt, "release_sha256": expected_release_sha256, **anchors}
    publish_member(grading_authority_root, f"{attempt}.reservation.json", canonical_bytes({
        "schema": "cloe-context-grade-reservation-v1", **identity,
    }))
    terminal_name = f"{attempt}.terminal.json"
    try:
        raw = read_member(gold_root, GOLD_MEMBER, max_bytes=MAX_JSON_BYTES, expected_sha256=anchors["gold_sha256"])
        gold = _gold_projection(raw, case_ids, anchors.get("catalog_sha256"))
        slots = []
        for slot in closed:
            observed = read_closed_context_observation(directory, request_root, slot)
            case = gold[observed.slot.case_id]
            measurement = observed.measurement
            if isinstance(measurement, NativeContextObservation):
                status = measurement.state.value
                rank = grade_native_targets(case.targets, measurement.envelope) if status == "completed" else None
                retention_packet = {"status": "unavailable"}
            else:
                status = measurement.packet["status"]
                rank = grade_graph_targets(case.targets, measurement.packet) if status in {"complete", "partial"} else None
                retention_packet = measurement.packet
            slots.append({
                "ordinal": slot.scheduled.ordinal, "slot": asdict(observed.slot),
                "receipt_sha256": slot.receipt_sha256, "status": status, "first_rank": rank,
                **({"retention": case.retention(retention_packet)} if with_retention else {}),
            })
        terminal = canonical_bytes({
            "schema": terminal_schema, **identity, "status": "graded", "slots": slots,
        })
        publish_member(grading_authority_root, terminal_name, terminal)
    except BaseException as error:
        try:
            publish_member(grading_authority_root, terminal_name, canonical_bytes({
                "schema": terminal_schema, **identity, "status": "failed", "slots": [],
            }))
        except Exception:
            error.add_note("Context grade failure terminal could not be persisted")
        raise
    return terminal
