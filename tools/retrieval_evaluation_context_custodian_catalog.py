"""Verify the W4 frozen catalog on the custodian side."""

from collections.abc import Sequence

from retrieval_evaluation_context_catalog import ContextEvaluationTask, ContextTaskCatalog
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, require, safe_id, strict_json,
)


def load_pinned_context_tasks(
    catalog_raw: bytes, *, expected_catalog_sha256: str, expected_case_ids: Sequence[str],
) -> tuple[ContextEvaluationTask, ...]:
    """Verify the original catalog and the exact ordered held-out split."""
    require(type(catalog_raw) is bytes and len(catalog_raw) <= MAX_JSON_BYTES, "context_catalog:bytes")
    require(digest_bytes(catalog_raw) == digest_value(expected_catalog_sha256, "context_catalog"),
            "context_catalog:digest")
    document = check_keys(strict_json(catalog_raw), ("schema_version", "fixture_id", "tasks"), "context_catalog")
    catalog = ContextTaskCatalog.from_mapping(document)
    require(canonical_bytes(document) == canonical_bytes(catalog.to_dict()), "context_catalog:shape")
    held_out = catalog.held_out_tasks()
    expected = tuple(safe_id(case, "context_catalog_case") for case in expected_case_ids)
    require(tuple(task.task_id for task in held_out) == expected, "context_catalog:case_order")
    return held_out
