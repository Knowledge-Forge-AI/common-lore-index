"""Read the preauthorized retirement scope from supervisor-controlled bytes."""

from hashlib import sha256

from retrieval_public_text_study_schema import StudyNames
from retrieval_supplement_primitives import (
    canonical_bytes,
    check_keys,
    strict_json,
    text,
)
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_retirement_issuer import ApprovedScope

SCHEMA = "cloe-w5-retirement-scope-v1"
FIELDS = (
    "schema", "launch_sha256", "attachment_sha256", "catalog_identity", "database", "supervisor",
    "server_version_number",
)
MAX_BYTES = 4096


def read_approved_scope(raw: bytes, *, expected_sha256: str) -> ApprovedScope:
    """Require the digest supplied by the launch authority outside this document."""
    require_match(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES
                  and sha256(raw).hexdigest() == digest_value(expected_sha256), "w5_retirement_approval_digest")
    record = check_keys(strict_json(raw, maximum_bytes=MAX_BYTES), FIELDS, "w5_retirement_approval_fields")
    require_match(raw == canonical_bytes(record) and record["schema"] == SCHEMA, "w5_retirement_approval_wire")
    launch = digest_value(record["launch_sha256"])
    attachment = digest_value(record["attachment_sha256"])
    catalog = record["catalog_identity"]
    require_match(type(catalog) is str, "w5_retirement_approval_catalog")
    StudyNames(catalog)
    database = text(record["database"], "w5_retirement_approval_database", 63)
    supervisor = text(record["supervisor"], "w5_retirement_approval_supervisor", 63)
    version = record["server_version_number"]
    require_match(type(version) is int and version > 0, "w5_retirement_approval_route")
    return ApprovedScope(launch, attachment, catalog, database, supervisor, version)
