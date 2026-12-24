"""Grade W2 held-out observations under an independently authenticated release."""

from collections.abc import Mapping
from itertools import combinations
from pathlib import Path
from typing import Any

from retrieval_body_study_files import MAX_MEMBER_BYTES, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_heldout import HeldOutAdmissionPrerequisite, validate_held_out_admission
from retrieval_evaluation_mixed_admission import MixedAdmission
from retrieval_evaluation_mixed_grade import RANK_GRADE_FIELDS, grade_verified_ranking, read_grade_release
from retrieval_evaluation_mixed_terminal import NATIVE_STDOUT_DELIVERY_LIMIT_BYTES, NativeStdoutDelivery
from retrieval_evaluation_schema import EvaluationTask, FreezeManifest, TaskCatalog
from retrieval_supplement_primitives import MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, require, strict_json

RELEASE_SCHEMA = "cloe-mixed-heldout-grade-release-v1"
TERMINAL_SCHEMA = "cloe-mixed-heldout-grade-terminal-v1"
RANK_EXIT_SCHEMA = "cloe-mixed-rank-exit-v1"
_RELEASE_FIELDS = (*RANK_GRADE_FIELDS, "rank_exit_sha256", "freeze_sha256", "criteria_sha256",
                   "prerequisite_sha256", "calibration_receipt_sha256",
                   "delivery_criterion_sha256", "delivery_calibration_sha256")
_RANK_EXIT_FIELDS = ("schema", "attempt_id", "admission_sha256", "schedule_sha256", "rank_terminal_sha256",
                     "exit_code", "rank_role_cleanup_proven")


def _validate_rank_exit(raw: bytes, release: Mapping[str, Any]) -> None:
    expected = digest_value(release["rank_exit_sha256"], "mixed_heldout_rank_exit")
    require(type(raw) is bytes and len(raw) <= MAX_JSON_BYTES and digest_bytes(raw) == expected,
            "mixed_heldout:rank_exit_digest")
    receipt = check_keys(strict_json(raw), _RANK_EXIT_FIELDS, "mixed_heldout_rank_exit")
    require(raw == canonical_bytes(receipt) and receipt["schema"] == RANK_EXIT_SCHEMA
            and type(receipt["exit_code"]) is int and receipt["exit_code"] == 0
            and receipt["rank_role_cleanup_proven"] is True, "mixed_heldout:rank_exit")
    keys = ("attempt_id", "admission_sha256", "schedule_sha256", "rank_terminal_sha256")
    require(all(receipt[key] == release[key] for key in keys), "mixed_heldout:rank_exit_binding")


def _read_object(root: Path, name: str, digest: str) -> dict[str, Any]:
    raw = read_member(root, name, max_bytes=MAX_JSON_BYTES, expected_sha256=digest)
    data = strict_json(raw)
    require(type(data) is dict and raw == canonical_bytes(data, ascii_only=True),
            "mixed_heldout:grade_input_encoding")
    return data


def _heldout_tasks(
    gold_root: Path,
    calibration_directory: Path,
    live_candidate_digests: Mapping[str, str],
    authority: MixedAdmission,
    release: Mapping[str, Any],
) -> dict[tuple[str, int], EvaluationTask]:
    prerequisite = HeldOutAdmissionPrerequisite.from_mapping(
        _read_object(gold_root, "prerequisite.json", release["prerequisite_sha256"]),
    )
    require(
        prerequisite.accepted_criteria_sha256 == release["criteria_sha256"]
        and prerequisite.freeze_sha256 == release["freeze_sha256"]
        and prerequisite.catalog_sha256 == release["gold_sha256"]
        and digest_bytes(canonical_bytes(prerequisite.calibration_artifact_digests, ascii_only=True))
        == release["calibration_receipt_sha256"],
        "mixed_heldout:prerequisite_binding",
    )
    # W2's delivered-byte criterion is separate from the retained v2 arm metrics.
    read_member(gold_root, "native-delivery-criterion.md", max_bytes=MAX_JSON_BYTES,
                expected_sha256=release["delivery_criterion_sha256"])
    read_member(gold_root, "native-delivery-calibration.json", max_bytes=MAX_JSON_BYTES,
                expected_sha256=release["delivery_calibration_sha256"])
    catalog = TaskCatalog.from_mapping(_read_object(gold_root, "catalog.json", release["gold_sha256"]))
    freeze = FreezeManifest.from_mapping(_read_object(gold_root, "freeze.json", release["freeze_sha256"]))
    criteria = _read_object(gold_root, "criteria.json", release["criteria_sha256"])
    require(catalog.catalog_digest() == release["gold_sha256"]
            and freeze.freeze_digest() == release["freeze_sha256"]
            and freeze.catalog_sha256 == release["gold_sha256"], "mixed_heldout:catalog_binding")
    def read_calibration(name: str, maximum: int) -> bytes:
        return read_member(calibration_directory, name, max_bytes=min(maximum, MAX_MEMBER_BYTES))

    validate_held_out_admission(
        prerequisite, criteria, catalog, freeze, live_candidate_digests=live_candidate_digests,
        calibration_directory=calibration_directory, allow_held_out_in_current_milestone=True,
        calibration_read_file=read_calibration,
    )
    tasks = catalog.held_out_tasks()
    require(tuple((task.task_id, task.generation) for task in tasks) == authority.cases,
            "mixed_heldout:catalog_census")
    return {(task.task_id, task.generation): task for task in tasks}


def grade_heldout_mixed_attempt(
    ranking_root: Path,
    gold_root: Path,
    grade_root: Path,
    release_raw: bytes,
    declaration_raw: bytes,
    schedule_raw: bytes,
    authority: MixedAdmission,
    *,
    rank_exit_raw: bytes,
    calibration_directory: Path,
    live_candidate_digests: Mapping[str, str],
    expected_release_sha256: str,
    destinations: tuple[str, ...],
) -> Path:
    """Verify the custodian release and rank exit before opening held-out inputs."""
    release = read_grade_release(release_raw, expected_release_sha256, RELEASE_SCHEMA, _RELEASE_FIELDS)
    _validate_rank_exit(rank_exit_raw, release)
    roots = (ranking_root, gold_root, grade_root, calibration_directory)
    identities = tuple(root_identity(root) for root in roots)
    require(len(set(identities)) == len(roots) and all(
        not left.is_relative_to(right) and not right.is_relative_to(left)
        for left, right in combinations(roots, 2)
    ), "mixed_grade:overlapping_roots")
    frozen_candidate = dict(live_candidate_digests)

    def load_tasks() -> dict[tuple[str, int], EvaluationTask]:
        require(tuple(root_identity(root) for root in roots) == identities, "mixed_grade:root_replaced")
        tasks = _heldout_tasks(gold_root, calibration_directory, frozen_candidate, authority, release)
        require(tuple(root_identity(root) for root in roots) == identities, "mixed_grade:root_replaced")
        return tasks

    def report_facts(native: NativeStdoutDelivery) -> dict[str, Any]:
        return {
            "accepted_criteria_sha256": release["criteria_sha256"],
            "calibration_receipt_sha256": release["calibration_receipt_sha256"],
            "native_delivery": {
                "criterion_sha256": release["delivery_criterion_sha256"],
                "calibration_sha256": release["delivery_calibration_sha256"],
                "maximum_allowed_bytes": NATIVE_STDOUT_DELIVERY_LIMIT_BYTES,
                "delivered_frames": native.delivered_frames,
                "maximum_delivered_bytes": native.maximum_delivered_bytes,
                "over_limit_frames": native.over_limit_frames,
                "incomplete_executions": native.incomplete_executions,
                "execution_counts": dict(native.execution_counts),
                "meets_limit": native.meets_limit,
            },
        }

    return grade_verified_ranking(
        ranking_root, gold_root, grade_root, release_raw, release, declaration_raw, schedule_raw, authority,
        destinations=destinations, terminal_schema=TERMINAL_SCHEMA, load_tasks=load_tasks, report_facts=report_facts,
    )
