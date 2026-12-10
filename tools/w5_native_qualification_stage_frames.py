"""Bind digest-only generated stage observations to the same publication."""

from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_bytes, is_digest, strict_json
from retrieval_w5_matched_inputs import require_match

_STAGE_FIELDS = {
    "activation": ("runtime_envelope_sha256", "review_receipt_sha256", "decision_sha256"),
    "rank": ("launch_sha256", "attachment_sha256", "retirement_scope_sha256", "retirement_runtime_sha256"),
    "model": ("launch_sha256", "request_sha256"),
    "grade": ("grade_plan_sha256", "rank_terminal_sha256", "database_sha256"),
}
_SCHEMA = "cloe-w5-native-qualification-stage-v1"
_FIELDS = ("schema", "stage", "publication_sha256", "previous_sha256", "observed")


def make_stage_frame(stage, *, publication_sha256, previous_sha256, observed):
    raw = canonical_bytes({
        "schema": _SCHEMA, "stage": stage, "publication_sha256": publication_sha256,
        "previous_sha256": previous_sha256, "observed": observed,
    })
    read_stage_frame(raw, stage=stage, publication_sha256=publication_sha256, previous_sha256=previous_sha256)
    return raw


def read_stage_frame(raw, *, stage, publication_sha256, previous_sha256):
    row = check_keys(strict_json(raw, maximum_bytes=4096), _FIELDS, "w5_qualification_stage_frame")
    require_match(stage in _STAGE_FIELDS and row["schema"] == _SCHEMA and row["stage"] == stage
                  and row["publication_sha256"] == publication_sha256 and is_digest(publication_sha256)
                  and row["previous_sha256"] == previous_sha256 and is_digest(previous_sha256)
                  and raw == canonical_bytes(row), "w5_qualification_stage_frame_binding")
    observed = check_keys(row["observed"], _STAGE_FIELDS[stage], "w5_qualification_stage_observations")
    require_match(all(is_digest(value) for value in observed.values()), "w5_qualification_stage_observation_digest")
    return row


def verify_stage_reply(raw, *, stage, request):
    row = check_keys(strict_json(raw, maximum_bytes=4096), (
        "schema", "stage", "request_sha256", "approved",
    ), "w5_qualification_stage_reply")
    require_match(row["schema"] == "cloe-w5-native-qualification-stage-reply-v1"
                  and row["stage"] == stage and row["request_sha256"] == digest_bytes(request)
                  and row["approved"] is True and raw == canonical_bytes(row),
                  "w5_qualification_stage_reply_binding")
