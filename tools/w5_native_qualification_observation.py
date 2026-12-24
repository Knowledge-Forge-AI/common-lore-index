"""Validate the digest-only publication observation on the host."""

from retrieval_supplement_primitives import canonical_bytes, check_keys, is_digest, strict_json
from retrieval_w5_matched_inputs import require_match

OBSERVATION = "cloe-w5-native-qualification-publication-observation-v1"

_OBSERVATION_FIELDS = (
    "schema", "source", "owner_plan_sha256", "cohort_sha256", "recipe_sha256",
    "catalog_sha256", "endpoint_sha256", "route_sha256",
)


def read_publication_frame(raw: bytes, *, source, owner_plan_sha256, cohort_sha256):
    """Accept one canonical observation for the exact approved generated source and owner."""
    row = check_keys(strict_json(raw, maximum_bytes=4096), _OBSERVATION_FIELDS, "w5_qualification_publication_frame")
    require_match(
        row["schema"] == OBSERVATION and raw == canonical_bytes(row) and row["source"] == list(source)
        and row["owner_plan_sha256"] == owner_plan_sha256 and row["cohort_sha256"] == cohort_sha256
        and all(is_digest(row[name]) for name in _OBSERVATION_FIELDS[2:]),
        "w5_qualification_publication_frame_binding",
    )
    return row
