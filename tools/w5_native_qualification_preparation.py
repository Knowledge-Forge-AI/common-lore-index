"""Validate a generated qualification preparation grant without granting guest starts."""

from collections.abc import Callable
from dataclasses import asdict

from retrieval_supplement_primitives import (
    canonical_bytes,
    check_keys,
    digest_bytes,
    digest_json,
    strict_json,
)
from retrieval_w5_matched_inputs import require_match
from w5_native_qualification_inner import PHASE, InnerQualificationAuthority
from w5_native_qualification_owner import (
    PublicationObservation,
    QualificationApproval,
    QualificationScope,
)

_SCHEMA = "cloe-w5-native-qualification-preparation-grant-v1"
_FIELDS = ("schema", "phase", "mode", "bundle_sha256", "scope_sha256", "preparation_starts")
_STARTS = {"supervisor": 1, "database": 1, "publisher": 1, "rank": 0, "model": 0, "grade": 0}


def bind_preparation_grant(
    raw: bytes, *, expected_grant_sha256: str, expected_bundle_sha256: str,
    approve_runtime: Callable[[PublicationObservation], QualificationApproval],
) -> InnerQualificationAuthority:
    """Advance one generated setup to review while leaving guest starts closed."""
    require_match(digest_bytes(raw) == expected_grant_sha256, "w5_qualification_preparation_grant_digest")
    grant = check_keys(strict_json(raw, maximum_bytes=4096), _FIELDS, "w5_qualification_preparation_grant")
    require_match(raw == canonical_bytes(grant) and grant["schema"] == _SCHEMA and grant["phase"] == PHASE
                  and grant["mode"] == "generated-native-qualification"
                  and grant["bundle_sha256"] == "sha256:" + expected_bundle_sha256
                  and grant["preparation_starts"] == _STARTS
                  and all(type(value) is int for value in grant["preparation_starts"].values()),
                  "w5_qualification_preparation_grant_scope")
    state = "new"

    def verify(bundle_sha256: str) -> bool:
        nonlocal state
        require_match(state == "new" and bundle_sha256 == expected_bundle_sha256, "w5_qualification_preparation_start")
        state = "started"
        return True

    def confirm(scope: QualificationScope) -> bool:
        nonlocal state
        require_match(state == "started" and type(scope) is QualificationScope
                      and digest_json(asdict(scope)) == grant["scope_sha256"], "w5_qualification_preparation_scope")
        state = "prepared"
        return True

    def review(observation: PublicationObservation) -> QualificationApproval:
        nonlocal state
        require_match(state == "prepared" and type(observation) is PublicationObservation
                      and digest_json(asdict(observation.scope)) == grant["scope_sha256"], "w5_qualification_preparation_review")
        state = "reviewed"
        return approve_runtime(observation)

    return InnerQualificationAuthority(expected_bundle_sha256, verify, confirm, review)
