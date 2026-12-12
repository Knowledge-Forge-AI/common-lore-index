"""Encode and verify the generated publication review handoff without runtime access."""

import os
from dataclasses import asdict, dataclass

from retrieval_body_study_files import (
    publish_pinned_root_member,
    read_member,
    read_pinned_root,
)
from retrieval_supplement_primitives import (
    canonical_bytes,
    check_keys,
    digest_bytes,
    digest_json,
    strict_json,
)
from retrieval_w5_matched_inputs import require_match
from w5_heldout_authority_channel import private_authority_backing
from w5_native_qualification_owner import PublicationObservation

from w5_native_qualification_observation import OBSERVATION, read_publication_frame as read_publication_frame
_RECEIPT = "cloe-w5-native-qualification-publication-approval-v1"
_FIELDS = ("schema", "observation_sha256", "runtime_envelope_sha256", "review_receipt_sha256",
           "review_result_sha256", "decision_sha256")


@dataclass(frozen=True, slots=True)
class RuntimeHandoff:
    envelope: bytes
    review: bytes
    result: bytes
    decision: bytes
    decision_sha256: str


def publication_frame(observed: PublicationObservation) -> bytes:
    """Expose no directory paths, network credentials, captured text or question bodies."""
    require_match(type(observed) is PublicationObservation, "w5_qualification_observation_type")
    return canonical_bytes({
        "schema": OBSERVATION,
        "source": observed.scope.source,
        "owner_plan_sha256": observed.scope.owner_plan_sha256,
        "cohort_sha256": observed.scope.cohort_sha256,
        "recipe_sha256": observed.recipe_sha256,
        "catalog_sha256": observed.catalog_sha256,
        "endpoint_sha256": digest_json(asdict(observed.endpoint)),
        "route_sha256": digest_json(asdict(observed.database_route)),
    })


def read_runtime_handoff(root, *, expected_identity, observation, expected_approval_sha256):
    """Read one externally pinned result bound to the exact publication observation."""
    require_match(private_authority_backing(root).identity == expected_identity, "w5_qualification_handoff_root")
    with read_pinned_root(root, expected_identity=expected_identity) as read:
        raw = read("publication-approval.json", max_bytes=4096, expected_sha256=expected_approval_sha256)
        row = _approval(raw, observation)
        members = _read_approval_members(read, row)
    return RuntimeHandoff(
        members["runtime-envelope.json"], members["review-receipt.json"],
        members["review-result.txt"], members["activation-decision.json"], row["decision_sha256"],
    )


def _approval(raw, observation):
    row = check_keys(strict_json(raw, maximum_bytes=4096), _FIELDS, "w5_qualification_publication_approval")
    require_match(row["schema"] == _RECEIPT and raw == canonical_bytes(row)
                  and row["observation_sha256"] == digest_bytes(publication_frame(observation)),
                  "w5_qualification_handoff_observation")
    return row


def _read_approval_members(read, row):
    return {
        "runtime-envelope.json": read("runtime-envelope.json", max_bytes=8192, expected_sha256=row["runtime_envelope_sha256"]),
        "review-receipt.json": read("review-receipt.json", max_bytes=8192, expected_sha256=row["review_receipt_sha256"]),
        "review-result.txt": read("review-result.txt", max_bytes=65536, expected_sha256=row["review_result_sha256"]),
        "activation-decision.json": read("activation-decision.json", max_bytes=4096, expected_sha256=row["decision_sha256"]),
    }


def copy_runtime_handoff(mounted, private, *, observation, expected_approval_sha256):
    """Move only verified reply members from the host mount into private supervisor custody."""
    require_match(mounted.resolve(strict=True) == mounted and mounted.is_dir() and mounted.is_mount()
                  and os.statvfs(mounted).f_flag & os.ST_RDONLY != 0, "w5_qualification_handoff_host_mount")
    identity = private_authority_backing(private)
    require_match(not any(private.iterdir()) and not (mounted.is_relative_to(private) or private.is_relative_to(mounted)),
                  "w5_qualification_handoff_private_root")

    def read(name, *, max_bytes, expected_sha256):
        return read_member(mounted, name, max_bytes=max_bytes, expected_sha256=expected_sha256)

    raw = read("publication-approval.json", max_bytes=4096, expected_sha256=expected_approval_sha256)
    row = _approval(raw, observation)
    members = _read_approval_members(read, row)
    for name, data in members.items():
        publish_pinned_root_member(private, name, data, expected_identity=identity.identity)
    publish_pinned_root_member(private, "publication-approval.json", raw, expected_identity=identity.identity)
    return read_runtime_handoff(private, expected_identity=identity.identity, observation=observation,
                                expected_approval_sha256=expected_approval_sha256)
