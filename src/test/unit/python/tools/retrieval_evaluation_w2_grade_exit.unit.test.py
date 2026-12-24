"""Pin the W2-BUILD-11 teardown receipt, grade role frames and grade exit schemas on generated values."""

from typing import Any

import pytest

import retrieval_evaluation_w2_grade_exit as schema
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

DIGEST = digest_bytes(b"generated value")
TEARDOWN = {"rank_exit_sha256": DIGEST, "binding_sha256": DIGEST, "attempt_id": "generated-attempt", "commit": "a" * 40,
            "tree": "b" * 40, "closure_sha256": DIGEST, "label_census_after": 0, "removed_roots": 3,
            "absent_databases": 8}
ROLE = {"sdk_image": DIGEST, "recipe_sha256": DIGEST, "entry_sha256": DIGEST, "container_id": "c" * 64,
        "exit_code": 0, "oom_killed": False, "stderr_sha256": DIGEST}
EXIT = {"release_sha256": DIGEST, "rank_exit_sha256": DIGEST, "teardown_sha256": DIGEST, "setup_cost_sha256": DIGEST,
        "stale_controls_sha256": DIGEST, "matched_binding_sha256": DIGEST, "attempt_id": "generated-attempt",
        "grade_terminal_sha256": DIGEST, "scorecard_sha256": DIGEST, "commit": "a" * 40, "tree": "b" * 40,
        "closure_sha256": DIGEST, "role": ROLE}


def _refused(code: str, call: Any) -> None:
    with pytest.raises(ValueError, match=f"^{code}$"):
        call()


def test_the_teardown_receipt_round_trips_and_names_counts_only() -> None:
    raw = schema.teardown_receipt(**TEARDOWN)
    assert schema.read_teardown(raw, digest_bytes(raw))["removed_roots"] == schema.TEARDOWN_ROOTS == 3
    assert schema.TEARDOWN_DATABASES == 8
    assert set(schema.TEARDOWN_FIELDS) == {"schema", *TEARDOWN}
    _refused("w2_teardown:digest", lambda: schema.read_teardown(raw, DIGEST))
    _refused("w2_teardown:encoding", lambda: schema.read_teardown(raw + b" ", digest_bytes(raw + b" ")))


@pytest.mark.parametrize("override", [
    {"label_census_after": 1}, {"label_census_after": False}, {"removed_roots": 0}, {"removed_roots": 2}, {"removed_roots": True},
    {"absent_databases": -1}, {"absent_databases": 0}, {"absent_databases": 7},
    {"rank_exit_sha256": "generated"}, {"commit": "A" * 40},
])
def test_a_teardown_value_outside_the_schema_is_refused(override: dict[str, Any]) -> None:
    _refused("w2_teardown:value", lambda: schema.teardown_receipt(**(TEARDOWN | override)))


def test_frames_round_trip_and_refusals_keep_launcher_codes_out_of_the_role() -> None:
    identity = schema.role_identity_frame((7, 11))
    assert schema.read_identity_frame(identity)["grade_root_identity"] == [7, 11]
    result = schema.role_result_frame(attempt_id="generated-attempt", release_sha256=DIGEST,
                                      grade_terminal_sha256=DIGEST)
    assert schema.read_result_frame(result)["release_sha256"] == DIGEST
    _refused("w2_grade_frame:encoding", lambda: schema.read_result_frame(identity))
    _refused("w2_grade_frame:encoding", lambda: schema.read_identity_frame(b"x" * 9000))
    _refused("w2_grade_frame:value", lambda: schema.read_identity_frame(canonical_bytes(
        {"schema": schema.ROLE_IDENTITY_SCHEMA, "grade_root_identity": [1]}, ascii_only=True)))
    _refused("matched_grade:catalog_release",
             lambda: schema.read_result_frame(schema.role_refusal_frame("matched_grade:catalog_release")))
    for code in ("w2_grade_launch:readback", "w2_teardown:census", "w2_rank_launch:readback", "w2_rank_grant:digest",
                 "w2_rank_frame:code", "not a code"):
        _refused("w2_grade_role:failed", lambda code=code: schema.read_result_frame(schema.role_refusal_frame(code)))
    forged = canonical_bytes({"schema": schema.ROLE_REFUSAL_SCHEMA, "code": "w2_grade_launch:readback"},
                             ascii_only=True)
    _refused("w2_grade_frame:code", lambda: schema.read_result_frame(forged))


def test_the_grade_exit_round_trips_and_binds_the_role_and_controls() -> None:
    raw = schema.grade_exit(**EXIT)
    receipt = schema.read_grade_exit(raw, digest_bytes(raw))
    assert receipt["role_cleanup"] == {"created": 1, "removed": 1, "label_census_after": 0}
    assert receipt["readback"] == "launcher_after_role_cleanup"
    assert {"teardown_sha256", "setup_cost_sha256", "stale_controls_sha256"} <= set(schema.GRADE_EXIT_FIELDS)
    _refused("w2_grade_exit:digest", lambda: schema.read_grade_exit(raw, DIGEST))


@pytest.mark.parametrize(("override", "code"), [
    ({"role": ROLE | {"exit_code": 3}}, "role"), ({"role": ROLE | {"oom_killed": True}}, "role"),
    ({"role": ROLE | {"container_id": "short"}}, "role"), ({"role": {"sdk_image": DIGEST}}, "role"),
    ({"role_cleanup": {"created": 1, "removed": 0, "label_census_after": 0}}, "cleanup"),
    ({"readback": "role"}, "value"), ({"scorecard_sha256": "generated"}, "value"), ({"tree": "z" * 40}, "value"),
])
def test_a_grade_exit_outside_the_schema_is_refused(override: dict[str, Any], code: str) -> None:
    _refused(f"w2_grade_exit:{code}", lambda: schema.grade_exit(**(EXIT | override)))


def test_the_scorecard_is_canonical_ascii_around_the_assessment() -> None:
    raw = schema.scorecard(release_sha256=DIGEST, grade_terminal_sha256=DIGEST, assessment={"blocked": []})
    assert raw == canonical_bytes({"schema": schema.SCORECARD_SCHEMA, "release_sha256": DIGEST,
                                   "grade_terminal_sha256": DIGEST, "assessment": {"blocked": []}}, ascii_only=True)
