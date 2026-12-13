"""Pin the W2 rank grant, role frame and rank exit schemas (W2-BUILD-10) and every refusal of their readers.

Every document is generated. W2-BUILD-11 builds against ``read_rank_exit`` and the field tuples pinned here.
"""

import json
from typing import Any

import pytest

import retrieval_evaluation_w2_rank_exit as rank_exit
from retrieval_evaluation_mixed_grade import RANK_GRADE_FIELDS
from retrieval_supplement_primitives import canonical_bytes, digest_bytes


def _digest(label: str) -> str:
    return digest_bytes(f"generated {label}".encode())


GRANT = {
    "grant_serial": "generated-grant-1", "binding_sha256": _digest("binding"), "attempt_id": "generated-attempt",
    "admission_sha256": _digest("admission"), "schedule_sha256": _digest("schedule"),
    "destinations_sha256": _digest("destinations"), "commit": "a" * 40, "tree": "b" * 40,
    "closure_sha256": _digest("closure"), "sdk_image": _digest("sdk"), "postgres_image": _digest("postgres"),
    "role_recipe_sha256": _digest("recipe"), "ledger_root_identity": [7, 11], "attempts_root_identity": [7, 13],
}
FRAME = {"schema": rank_exit.ROLE_RESULT_SCHEMA, "attempt_id": "generated-attempt",
         "admission_sha256": _digest("admission"), "terminal_sha256": _digest("terminal"),
         "journal_sha256": _digest("journal"), "native_stdout_sha256": _digest("stdout"), "observation_count": 216,
         "delivered_frames": 36}
ROLE = {"sdk_image": _digest("sdk"), "recipe_sha256": _digest("recipe"), "entry_sha256": _digest("entry"),
        "container_id": "c" * 64, "exit_code": 0, "oom_killed": False, "stderr_sha256": _digest("stderr")}


def _exit() -> bytes:
    grant = rank_exit.read_rank_grant(rank_exit.rank_grant(**GRANT), digest_bytes(rank_exit.rank_grant(**GRANT)))
    return rank_exit.rank_exit(grant, grant_sha256=_digest("grant"), frame=FRAME, role=ROLE)


def _encode(value: dict[str, Any]) -> bytes:
    return canonical_bytes(value, ascii_only=True)


def _refused(code: str, call: Any) -> None:
    with pytest.raises(ValueError, match=f"^{code}$"):
        call()


def test_the_schemas_and_field_sets_are_pinned() -> None:
    assert rank_exit.GRANT_SCHEMA == "cloe-w2-matched-rank-grant-v1"
    assert rank_exit.EXIT_SCHEMA == "cloe-w2-matched-rank-exit-v1"
    assert rank_exit.ROLE_RESULT_SCHEMA == "cloe-w2-matched-rank-role-result-v1"
    assert rank_exit.ROLE_REFUSAL_SCHEMA == "cloe-w2-matched-rank-role-refusal-v1"
    assert rank_exit.GRANT_FIELDS == ("schema", *GRANT)
    assert rank_exit.EXIT_FIELDS == (
        "schema", "grant_sha256", "binding_sha256", "attempt_id", "admission_sha256", "schedule_sha256",
        "destinations_sha256", "rank_terminal_sha256", "rank_journal_sha256", "native_stdout_sha256",
        "observation_count", "delivered_frames", "commit", "tree", "closure_sha256", "role", "role_cleanup",
        "readback")
    assert rank_exit.EXIT_ROLE_FIELDS == tuple(ROLE)
    assert rank_exit.ROLE_CLEANUP == {"created": 1, "removed": 1, "label_census_after": 0}
    assert rank_exit.READBACK == "launcher_after_role_cleanup"
    release_rank_fields = set(RANK_GRADE_FIELDS) - {"schema", "gold_sha256", "grade_root_identity"}
    assert release_rank_fields <= set(rank_exit.EXIT_FIELDS)


def test_the_exit_round_trips_and_binds_the_grant_and_frame() -> None:
    raw = _exit()
    receipt = rank_exit.read_rank_exit(raw, digest_bytes(raw))
    assert raw == _encode(receipt) and receipt["grant_sha256"] == _digest("grant")
    assert receipt["rank_terminal_sha256"] == FRAME["terminal_sha256"] and receipt["role"] == ROLE
    assert all(receipt[key] == GRANT[key] for key in ("binding_sha256", "attempt_id", "admission_sha256",
                                                      "schedule_sha256", "destinations_sha256", "commit", "tree",
                                                      "closure_sha256"))
    _refused("w2_rank_exit:digest", lambda: rank_exit.read_rank_exit(raw, _digest("other")))


def _exit_with(**changes: Any) -> bytes:
    receipt = json.loads(_exit())
    for key, value in changes.items():
        if key.startswith("role_") and key not in receipt:
            receipt["role"][key.removeprefix("role_")] = value
        elif value is KeyError:
            del receipt[key]
        else:
            receipt[key] = value
    return _encode(receipt)


@pytest.mark.parametrize(("changes", "code"), [
    ({"extra": 1}, "w2_rank_exit:encoding"),
    ({"tree": KeyError}, "w2_rank_exit:encoding"),
    ({"schema": "cloe-mixed-rank-exit-v1"}, "w2_rank_exit:encoding"),
    ({"observation_count": 215}, "w2_rank_exit:value"),
    ({"delivered_frames": 36.0}, "w2_rank_exit:value"),
    ({"rank_terminal_sha256": "sha256:" + "A" * 64}, "w2_rank_exit:value"),
    ({"commit": "a" * 39}, "w2_rank_exit:value"),
    ({"attempt_id": "../generated"}, "w2_rank_exit:value"),
    ({"readback": "role_reported"}, "w2_rank_exit:value"),
    ({"role_exit_code": 1}, "w2_rank_exit:role"),
    ({"role_exit_code": False}, "w2_rank_exit:role"),
    ({"role_oom_killed": True}, "w2_rank_exit:role"),
    ({"role_container_id": "c" * 12}, "w2_rank_exit:role"),
    ({"role_extra": 1}, "w2_rank_exit:role"),
    ({"role_cleanup": {"created": 1, "removed": 0, "label_census_after": 0}}, "w2_rank_exit:cleanup"),
    ({"role_cleanup": {"created": 1, "removed": 1, "label_census_after": 1}}, "w2_rank_exit:cleanup"),
    ({"role_cleanup": {"created": True, "removed": 1, "label_census_after": 0}}, "w2_rank_exit:cleanup"),
])
def test_every_exit_refusal(changes: dict[str, Any], code: str) -> None:
    changed = _exit_with(**changes)
    _refused(code, lambda: rank_exit.read_rank_exit(changed, digest_bytes(changed)))


def test_a_non_canonical_exit_is_refused() -> None:
    raw = _exit()
    for changed in (json.dumps(json.loads(raw)).encode(), raw + b"\n"):
        _refused("w2_rank_exit:encoding", lambda: rank_exit.read_rank_exit(changed, digest_bytes(changed)))


def test_the_exit_reader_requires_the_expected_digest() -> None:
    raw = _exit()
    with pytest.raises(TypeError):
        reader: Any = rank_exit.read_rank_exit
        reader(raw)
    _refused("w2_rank_exit_expected:invalid_sha256", lambda: rank_exit.read_rank_exit(raw, "not-a-digest"))


def test_the_grant_round_trips_and_refuses_every_shape_error() -> None:
    raw = rank_exit.rank_grant(**GRANT)
    assert rank_exit.read_rank_grant(raw, digest_bytes(raw)) == {"schema": rank_exit.GRANT_SCHEMA} | GRANT
    _refused("w2_rank_grant:digest", lambda: rank_exit.read_rank_grant(raw, _digest("other")))
    _refused("w2_rank_grant_expected:invalid_sha256", lambda: rank_exit.read_rank_grant(raw, "not-a-digest"))
    for changes, code in (
        ({"extra": 1}, "w2_rank_grant:encoding"),
        ({"schema": "cloe-w2-matched-rank-grant-v0"}, "w2_rank_grant:encoding"),
        ({"ledger_root_identity": [7]}, "w2_rank_grant:value"),
        ({"ledger_root_identity": [7, -1]}, "w2_rank_grant:value"),
        ({"attempts_root_identity": [7, 11]}, "w2_rank_grant:value"),
        ({"postgres_image": GRANT["sdk_image"]}, "w2_rank_grant:value"),
        ({"role_recipe_sha256": "generated"}, "w2_rank_grant:value"),
        ({"tree": "B" * 40}, "w2_rank_grant:value"),
        ({"grant_serial": ""}, "w2_rank_grant:value"),
    ):
        changed = _encode({"schema": rank_exit.GRANT_SCHEMA} | GRANT | changes)
        _refused(code, lambda: rank_exit.read_rank_grant(changed, digest_bytes(changed)))
    spaced = json.dumps({"schema": rank_exit.GRANT_SCHEMA} | GRANT).encode()
    _refused("w2_rank_grant:encoding", lambda: rank_exit.read_rank_grant(spaced, digest_bytes(spaced)))


def test_the_role_frame_carries_a_result_or_one_bounded_refusal() -> None:
    assert rank_exit.read_role_frame(_encode(FRAME)) == FRAME
    _refused("w2_rank:destination", lambda: rank_exit.read_role_frame(rank_exit.role_refusal_frame("w2_rank:destination")))
    for unbounded in ("/private/generated path", "no_colon", "UPPER:case", 7, "w2_rank_grant:replayed",
                      "w2_rank_launch:readback", "w2_rank_supervisor:cleanup", "w2_rank_frame:value",
                      "w2_rank_exit:role"):
        _refused("w2_rank_role:failed", lambda: rank_exit.read_role_frame(rank_exit.role_refusal_frame(unbounded)))
    for frame, code in (
        (b"not json", "w2_rank_frame:encoding"),
        (_encode(FRAME) + b" " * 8192, "w2_rank_frame:encoding"),
        (_encode(FRAME | {"extra": 1}), "w2_rank_frame:encoding"),
        (_encode(FRAME | {"observation_count": 432}), "w2_rank_frame:value"),
        (_encode(FRAME | {"terminal_sha256": "generated"}), "w2_rank_frame:value"),
        (_encode({"schema": rank_exit.ROLE_REFUSAL_SCHEMA, "code": "/generated/path:x"}), "w2_rank_frame:encoding"),
        (_encode({"schema": rank_exit.ROLE_REFUSAL_SCHEMA, "code": "w2_rank_grant:replayed"}), "w2_rank_frame:code"),
        (_encode({"schema": rank_exit.ROLE_REFUSAL_SCHEMA, "code": "w2_rank_launch:readback"}), "w2_rank_frame:code"),
    ):
        _refused(code, lambda: rank_exit.read_role_frame(frame))
