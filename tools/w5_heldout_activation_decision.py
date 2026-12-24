"""Verify a primary held-out approval before any runtime setup."""

from dataclasses import dataclass
from hmac import compare_digest

from retrieval_supplement_primitives import (
    canonical_bytes, check_keys, digest_bytes, digest_value, integer, require, strict_json,
)

_SCHEMA = "cloe-w5-heldout-primary-activation-v1"
_FIELDS = (
    "schema", "runtime_envelope_sha256", "review_receipt_sha256", "cohort_sha256",
    "ledger_device", "ledger_inode", "max_attempts",
)
_MAX_BYTES = 4096
_MAX_FS_IDENTIFIER = (1 << 64) - 1


@dataclass(frozen=True, slots=True)
class PrimaryActivation:
    decision_sha256: str
    runtime_envelope_sha256: str
    review_receipt_sha256: str
    cohort_sha256: str
    ledger_identity: tuple[int, int]


def bind_primary_activation(
    raw: bytes, *, expected_decision: str, runtime_envelope: bytes,
    review_receipt: bytes, expected_cohort: str,
) -> PrimaryActivation:
    """Bind exact bytes and the separately supplied sealed-cohort commitment."""
    decision = digest_value(expected_decision, "w5_activation_decision")
    cohort = digest_value(expected_cohort, "w5_activation_cohort")
    require(type(raw) is bytes and 0 < len(raw) <= _MAX_BYTES, "w5_activation:decision_bytes")
    require(compare_digest(digest_bytes(raw), decision), "w5_activation:decision_digest")
    record = check_keys(strict_json(raw, maximum_bytes=_MAX_BYTES), _FIELDS, "w5_activation_fields")
    require(raw == canonical_bytes(record) and record["schema"] == _SCHEMA, "w5_activation:wire")
    require(type(record["max_attempts"]) is int and record["max_attempts"] == 1,
            "w5_activation:one_attempt")
    runtime = digest_value(record["runtime_envelope_sha256"], "w5_activation_runtime")
    review = digest_value(record["review_receipt_sha256"], "w5_activation_review")
    require(compare_digest(digest_bytes(runtime_envelope), runtime), "w5_activation:runtime_changed")
    require(compare_digest(digest_bytes(review_receipt), review), "w5_activation:review_changed")
    require(digest_value(record["cohort_sha256"], "w5_activation_cohort") == cohort,
            "w5_activation:cohort_changed")
    device = integer(record["ledger_device"], "w5_activation_device", 0, _MAX_FS_IDENTIFIER)
    inode = integer(record["ledger_inode"], "w5_activation_inode", 1, _MAX_FS_IDENTIFIER)
    return PrimaryActivation(decision, runtime, review, cohort, (device, inode))
