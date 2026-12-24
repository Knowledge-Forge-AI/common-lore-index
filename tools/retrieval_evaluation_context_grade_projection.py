"""Create a grading-only W4 projection from an authorized frozen catalog."""

from collections.abc import Sequence

from retrieval_evaluation_context_custodian_catalog import load_pinned_context_tasks
from retrieval_evaluation_context_grade_release import GOLD_SCHEMA, RETENTION_GOLD_SCHEMA
from retrieval_evaluation_context_retention import verify_context_retention_expectations
from retrieval_supplement_primitives import canonical_bytes


def project_context_gold(
    catalog_raw: bytes, *, expected_catalog_sha256: str, expected_case_ids: Sequence[str],
    include_retention: bool = False,
) -> bytes:
    """Project the admitted held-out targets without copying queries or calibration cases."""
    held_out = load_pinned_context_tasks(
        catalog_raw, expected_catalog_sha256=expected_catalog_sha256, expected_case_ids=expected_case_ids,
    )
    cases = []
    for task in held_out:
        case: dict[str, object] = {"case_id": task.task_id, "targets": [target.to_dict() for target in task.gold_targets]}
        if include_retention:
            verify_context_retention_expectations(
                task.gold_targets, expect_ambiguous=task.expect_ambiguous, expect_duplicate_path=task.expect_duplicate_path,
            )
            case.update(expect_ambiguous=task.expect_ambiguous, expect_duplicate_path=task.expect_duplicate_path)
        cases.append(case)
    if include_retention:
        return canonical_bytes({"schema": RETENTION_GOLD_SCHEMA, "catalog_sha256": expected_catalog_sha256,
                                "cases": cases})
    return canonical_bytes({"schema": GOLD_SCHEMA, "cases": cases})
