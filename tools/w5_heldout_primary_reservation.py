"""Reserve the primary attempt for one matched held-out study."""

import hashlib
from pathlib import Path

from retrieval_body_study_contracts import refuse
from retrieval_body_study_files import publish_pinned_root_member
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, is_digest

_PROTOCOL = "cloe-w5-matched-heldout-v1"


def reserve_primary(
    ledger: Path, *, ledger_identity: tuple[int, int], cohort_sha256: str,
    decision_sha256: str, runtime_sha256: str,
) -> str:
    """Record a primary attempt before staging or reading any cohort inputs."""
    for value in (cohort_sha256, decision_sha256, runtime_sha256):
        refuse(is_digest(value), "w5_primary:invalid_sha256")
    scope = hashlib.sha256(f"{_PROTOCOL}\n{cohort_sha256}\n".encode("ascii")).hexdigest()
    record = canonical_bytes({
        "schema": "cloe-w5-primary-reservation-v1",
        "protocol": _PROTOCOL,
        "cohort_sha256": cohort_sha256,
        "decision_sha256": decision_sha256,
        "runtime_sha256": runtime_sha256,
    })
    publish_pinned_root_member(
        ledger, f"primary-{scope}.json", record, expected_identity=ledger_identity,
    )
    return digest_bytes(record)
