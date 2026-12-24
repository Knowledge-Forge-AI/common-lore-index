"""Publish exact host-approved replies to the supervisor-only bind mount."""

from dataclasses import dataclass

from retrieval_body_study_files import publish_pinned_root_member
from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from retrieval_w5_matched_inputs import require_match
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_reviewed_runtime import RUNTIME_SCHEMA_V1, bind_reviewed_runtime
from w5_native_qualification_observation import read_publication_frame
from w5_native_qualification_stage_frames import verify_stage_reply


@dataclass(frozen=True, slots=True)
class ReviewedPublication:
    envelope: bytes
    review: bytes
    result: bytes
    decision: bytes


def publish_publication_reply(root, observation, selected: ReviewedPublication, *, source, owner_plan, cohort):
    """Place the review artifacts before publishing the digest-bound commit record."""
    frame = canonical_bytes(observation)
    read_publication_frame(frame, source=source, owner_plan_sha256=owner_plan, cohort_sha256=cohort)
    require_match(type(selected) is ReviewedPublication, "w5_qualification_host_review_selection")
    reviewed = bind_reviewed_runtime(selected.envelope, selected.review, expected_cohort=cohort, source=source)
    require_match(reviewed.schema == RUNTIME_SCHEMA_V1, "w5_qualification_runtime_schema")
    require_match(reviewed.pins["publication_recipe"] == observation["recipe_sha256"]
                  and reviewed.pins["owner_plan"] == owner_plan
                  and digest_bytes(selected.result) == reviewed.review_result_sha256,
                  "w5_qualification_host_review_binding")
    backing = private_authority_backing(root)
    files = {
        "runtime-envelope.json": (selected.envelope, 8192),
        "review-receipt.json": (selected.review, 8192),
        "review-result.txt": (selected.result, 65536),
        "activation-decision.json": (selected.decision, 4096),
    }
    for raw, limit in files.values():
        require_match(type(raw) is bytes and 0 < len(raw) <= limit, "w5_qualification_host_review_size")
    receipt = canonical_bytes({
        "schema": "cloe-w5-native-qualification-publication-approval-v1",
        "observation_sha256": digest_bytes(frame),
        "runtime_envelope_sha256": digest_bytes(selected.envelope),
        "review_receipt_sha256": digest_bytes(selected.review),
        "review_result_sha256": digest_bytes(selected.result),
        "decision_sha256": digest_bytes(selected.decision),
    })
    for name, (raw, _limit) in files.items():
        publish_pinned_root_member(root, name, raw, expected_identity=backing.identity)
    publish_pinned_root_member(root, "publication-approval.json", receipt, expected_identity=backing.identity)
    return digest_bytes(receipt)


def publish_stage_reply(root, stage, frame, *, review):
    """Transfer only a separately selected approval of the observed request."""
    request = canonical_bytes(frame)
    require_match(stage in ("activation", "rank", "model", "grade"), "w5_qualification_host_stage")
    verify_stage_reply(review, stage=stage, request=request)
    backing = private_authority_backing(root)
    publish_pinned_root_member(root, f"{stage}-approval.json", review, expected_identity=backing.identity)
    return digest_bytes(review)
