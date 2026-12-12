"""Derive and approve the exact activation while keeping ledger identity private."""

from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_bytes, strict_json
from retrieval_w5_matched_inputs import require_match
from w5_heldout_activation_decision import bind_primary_activation
from w5_heldout_authority_channel import private_authority_backing
from w5_native_qualification_stage_frames import make_stage_frame, verify_stage_reply


def materialize_activation(request, *, envelope, review, cohort, ledger, publication, exchange):
    """Pin the host-reviewed activation scope, then approve the concrete owner-bound decision."""
    template = check_keys(strict_json(request, maximum_bytes=4096), (
        "schema", "runtime_envelope_sha256", "review_receipt_sha256", "cohort_sha256", "max_attempts",
    ), "w5_qualification_activation_template")
    require_match(request == canonical_bytes(template)
                  and template["schema"] == "cloe-w5-native-qualification-activation-template-v1",
                  "w5_qualification_activation_template")
    before = private_authority_backing(ledger)
    device, inode = before.identity
    decision = canonical_bytes(template | {
        "schema": "cloe-w5-heldout-primary-activation-v1", "ledger_device": device, "ledger_inode": inode,
    })
    decision_sha256 = digest_bytes(decision)
    bound = bind_primary_activation(decision, expected_decision=decision_sha256,
                                    runtime_envelope=envelope, review_receipt=review, expected_cohort=cohort)
    observed = {
        "runtime_envelope_sha256": bound.runtime_envelope_sha256,
        "review_receipt_sha256": bound.review_receipt_sha256,
        "decision_sha256": decision_sha256,
    }
    frame = make_stage_frame("activation", publication_sha256=publication, previous_sha256=publication,
                             observed=observed)
    verify_stage_reply(exchange("activation", frame), stage="activation", request=frame)
    require_match(private_authority_backing(ledger) == before, "w5_qualification_activation_ledger_drift")
    return decision, decision_sha256, digest_bytes(frame)
