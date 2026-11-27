"""Bind a W4 projection identity without reading any request member."""

from retrieval_supplement_primitives import MAX_JSON_BYTES, canonical_bytes, digest_bytes, digest_value, require, safe_id

SCHEMA = "cloe-context-request-projection-v1"


def context_projection_manifest(schedule_raw: bytes, *, attempt_id: str, catalog_sha256: str) -> bytes:
    return canonical_bytes({
        "schema": SCHEMA,
        "attempt_id": safe_id(attempt_id, "context_projection_attempt"),
        "catalog_sha256": digest_value(catalog_sha256, "context_projection_catalog"),
        "schedule_sha256": digest_bytes(schedule_raw),
    })


def verify_context_projection_manifest(
    manifest: bytes,
    schedule_raw: bytes,
    *,
    expected_projection_sha256: str,
    expected_attempt_id: str,
    expected_catalog_sha256: str,
) -> str:
    """Verify the authority's projection, schedule and catalog identity before request delivery."""
    require(type(manifest) is bytes and len(manifest) <= MAX_JSON_BYTES, "context_projection:bytes")
    expected = digest_value(expected_projection_sha256, "context_projection")
    require(digest_bytes(manifest) == expected, "context_projection:digest")
    require(manifest == context_projection_manifest(
        schedule_raw, attempt_id=expected_attempt_id, catalog_sha256=expected_catalog_sha256,
    ), "context_projection:manifest")
    return expected
