"""Bind digest-only generated stage observations to the same publication.

A bundle declaring ``qualification_failure_point`` ends with a failure terminal instead: the supervisor prints the
exact qualification-failure record in place of that point's stage frame (``FAILURE_POINT_STAGES``).

W5REC-R7 (W5 recovery spec section 9 item 11; Appendix F, readings R1 and R6): a non-complete rank terminal returns
the owner's witness record instead of a grade result. The inner module writes it whole in one rank-terminal frame
(``write_rank_terminal_frame``) before it returns, in place of the next stage frame after the rank approval; the
unchanged startup then prints its TERMINAL line, whose ``terminal_sha256`` and ``terminal_bytes`` bind the same record.
The host reads the frame with ``read_rank_terminal_frame``, requires the TERMINAL line to match it, and accepts the
witness only after teardown, on the persisted copies.
"""

from hashlib import sha256
import json
import re

from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_bytes, is_digest, strict_json
from retrieval_w5_matched_inputs import require_match

SUPERVISOR_REFUSAL = "cloe-w5-generated-supervisor-refusal-v1"
SUPERVISOR_FAILURE_TERMINAL = "cloe-w5-generated-supervisor-failure-terminal-v1"
_REFUSAL_REASON = re.compile(r"(?:matched_input:)?w5_[a-z0-9_]{1,120}")
# Copies of the qualification owner's FAILURE_SCHEMA, EXPECTED_REFUSALS and QUALIFICATION_FAILURE_POINTS (a unit
# test pins equality); importing the owner would pull its imports into the host import closure.
QUALIFICATION_FAILURE = "cloe-w5-heldout-qualification-failure-v1"
FAILURE_REFUSALS = {
    "before_observer": "matched_input:w5_qualification_model_approval",
    "after_observer": "matched_input:w5_heldout_qualification_observer_interrupt",
}
# The stage frame each failure point never emits: the refused model admission, or the refused grade approval.
FAILURE_POINT_STAGES = {"before_observer": "model", "after_observer": "grade"}
_FAILURE_FIELDS = ("schema", "point", "refusal", "reservation_sha256", "terminal_sha256", "scope")
_SCOPE_FIELDS = ("catalog_absent", "observer_absent", "observer_was_login", "logins_absent")
_FAILURE_TERMINAL_FIELDS = ("schema", "bundle_sha256", "failure_point", "failure_record")
_HEX = re.compile(r"[0-9a-f]{64}")
SUPERVISOR_RANK_TERMINAL = "cloe-w5-generated-supervisor-rank-terminal-v1"
# A copy of ``w5_native_rank_exit_witness.WITNESS_SCHEMA`` (a unit test pins equality), for the same reason as above.
RANK_TERMINAL_WITNESS = "cloe-w5-rank-terminal-witness-v1"
_RANK_TERMINAL_FIELDS = ("schema", "bundle_sha256", "witness")
FRAME_LIMIT = 4096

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


def read_supervisor_refusal(raw):
    """Return the bounded reason of the startup refusal line, or None for any other frame.

    Undecodable or non-refusal lines fall through so the stage reader keeps its own codes.
    """
    try:
        row = strict_json(raw, maximum_bytes=4096)
    except ValueError:
        return None
    if type(row) is not dict or row.get("schema") != SUPERVISOR_REFUSAL:
        return None
    reason = row.get("reason")
    require_match(set(row) == {"schema", "reason"} and type(reason) is str
                  and _REFUSAL_REASON.fullmatch(reason) is not None
                  and raw == json.dumps({"schema": SUPERVISOR_REFUSAL, "reason": reason}).encode("ascii"),
                  "w5_qualification_refusal_frame")
    return reason


def _point(value):
    return value if type(value) is str and value in FAILURE_POINT_STAGES else None


def verify_failure_record(record, *, failure_point):
    """The exact record ``run_failure_point_qualification`` returns for this point; returns its canonical bytes."""
    row = check_keys(record, _FAILURE_FIELDS, "w5_qualification_failure_record")
    scope = check_keys(row["scope"], _SCOPE_FIELDS, "w5_qualification_failure_scope")
    point = _point(failure_point)
    require_match(point is not None and row["schema"] == QUALIFICATION_FAILURE and row["point"] == point
                  and row["refusal"] == FAILURE_REFUSALS[point]
                  and all(type(row[name]) is str and _HEX.fullmatch(row[name]) is not None
                          for name in ("reservation_sha256", "terminal_sha256"))
                  and scope["catalog_absent"] is True and scope["observer_absent"] is True
                  and scope["logins_absent"] is True
                  and scope["observer_was_login"] is (point == "after_observer"),
                  "w5_qualification_failure_record_binding")
    return canonical_bytes(row)


def read_failure_terminal(raw, *, bundle_sha256):
    """Return the verified failure terminal, or None for any line that is not one (like ``read_supervisor_refusal``)."""
    try:
        row = strict_json(raw, maximum_bytes=4096)
    except ValueError:
        return None
    if type(row) is not dict or row.get("schema") != SUPERVISOR_FAILURE_TERMINAL:
        return None
    row = check_keys(row, _FAILURE_TERMINAL_FIELDS, "w5_qualification_failure_terminal")
    point = _point(row["failure_point"])
    require_match(point is not None and type(bundle_sha256) is str and _HEX.fullmatch(bundle_sha256) is not None
                  and row["bundle_sha256"] == bundle_sha256 and raw == canonical_bytes(row),
                  "w5_qualification_failure_terminal_binding")
    record = verify_failure_record(row["failure_record"], failure_point=point)
    return {"schema": SUPERVISOR_FAILURE_TERMINAL, "bundle_sha256": bundle_sha256, "failure_point": point,
            "failure_record": row["failure_record"], "failure_record_sha256": sha256(record).hexdigest(),
            "failure_record_bytes": len(record)}


def failure_terminal_line(record_bytes, *, bundle_sha256, failure_point):
    """The startup's failure terminal for the exact canonical failure record, refused unless the host reads it."""
    record = strict_json(record_bytes, maximum_bytes=4096)
    require_match(type(record) is dict and record_bytes == canonical_bytes(record),
                  "w5_qualification_failure_record_bytes")
    raw = canonical_bytes({"schema": SUPERVISOR_FAILURE_TERMINAL, "bundle_sha256": bundle_sha256,
                           "failure_point": failure_point, "failure_record": record})
    terminal = read_failure_terminal(raw, bundle_sha256=bundle_sha256)
    require_match(terminal is not None and terminal["failure_point"] == failure_point
                  and terminal["failure_record_sha256"] == sha256(record_bytes).hexdigest(),
                  "w5_qualification_failure_terminal_binding")
    return raw


def verify_stage_reply(raw, *, stage, request):
    row = check_keys(strict_json(raw, maximum_bytes=4096), (
        "schema", "stage", "request_sha256", "approved",
    ), "w5_qualification_stage_reply")
    require_match(row["schema"] == "cloe-w5-native-qualification-stage-reply-v1"
                  and row["stage"] == stage and row["request_sha256"] == digest_bytes(request)
                  and row["approved"] is True and raw == canonical_bytes(row),
                  "w5_qualification_stage_reply_binding")


def read_rank_terminal_frame(raw, *, bundle_sha256):
    """Return the carried witness record, or None for any line that is not a rank-terminal frame.

    The frame is canonical, at most ``FRAME_LIMIT`` bytes, bound to the bundle, and its witness must re-encode to
    canonical bytes under the witness schema. The witness itself is parsed field by field only by the host's
    ``accept_rank_terminal``, after teardown.
    """
    try:
        row = strict_json(raw, maximum_bytes=FRAME_LIMIT)
    except ValueError:
        return None
    if type(row) is not dict or row.get("schema") != SUPERVISOR_RANK_TERMINAL:
        return None
    row = check_keys(row, _RANK_TERMINAL_FIELDS, "w5_qualification_rank_terminal_frame")
    witness = row["witness"]
    require_match(type(bundle_sha256) is str and _HEX.fullmatch(bundle_sha256) is not None
                  and row["bundle_sha256"] == bundle_sha256 and raw == canonical_bytes(row)
                  and type(witness) is dict and witness.get("schema") == RANK_TERMINAL_WITNESS,
                  "w5_qualification_rank_terminal_frame_binding")
    record = canonical_bytes(witness)
    return {"schema": SUPERVISOR_RANK_TERMINAL, "bundle_sha256": bundle_sha256, "witness": record,
            "witness_sha256": sha256(record).hexdigest(), "witness_bytes": len(record)}


def rank_terminal_line(record_bytes, *, bundle_sha256):
    """The startup's rank-terminal frame for a canonical witness record, or None for any other inner result."""
    if type(record_bytes) is not bytes:
        return None
    try:
        record = strict_json(record_bytes, maximum_bytes=16 * 1024)
    except ValueError:
        return None
    if type(record) is not dict or record.get("schema") != RANK_TERMINAL_WITNESS:
        return None
    # A witness too large for one frame refuses here rather than falling through to the TERMINAL line.
    require_match(record_bytes == canonical_bytes(record), "w5_qualification_rank_terminal_record_bytes")
    raw = canonical_bytes({"schema": SUPERVISOR_RANK_TERMINAL, "bundle_sha256": bundle_sha256, "witness": record})
    frame = read_rank_terminal_frame(raw, bundle_sha256=bundle_sha256)
    require_match(frame is not None and frame["witness"] == record_bytes, "w5_qualification_rank_terminal_frame_binding")
    return raw


def write_rank_terminal_frame(record_bytes, *, bundle_sha256, stream):
    """Write the rank-terminal frame for a witness record to ``stream``; any other inner result writes nothing."""
    frame = rank_terminal_line(record_bytes, bundle_sha256=bundle_sha256)
    if frame is not None:
        stream.write(frame + b"\n")
        stream.flush()
