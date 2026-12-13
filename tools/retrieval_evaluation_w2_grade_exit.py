"""W2 matched teardown receipt, grade role frames, scorecard and grade exit (W2-BUILD-11). Pure: no Docker or files.

**Teardown.** ``cloe-w2-matched-teardown-v1`` is canonical ASCII JSON with exactly ``TEARDOWN_FIELDS``. It names the
rank exit it follows (by digest, with that exit's binding, attempt and checkout), the empty study-label census, and
how many custody roots and setup or control databases the custodian removed: exactly ``TEARDOWN_ROOTS`` (the setup
work, control and request roots) and ``TEARDOWN_DATABASES`` (four setup and four control databases). It carries
counts, never a path or a database name.

**Grade role frames.** The grade role writes exactly one canonical ASCII line to stdout. In ``identity`` mode it is
``ROLE_IDENTITY_SCHEMA`` with the grade root's ``(st_dev, st_ino)`` as the role sees it; in ``grade`` mode it is
``ROLE_RESULT_SCHEMA`` with the attempt, the release digest and the grade terminal digest. Either mode may instead
write ``ROLE_REFUSAL_SCHEMA`` with one bounded code. A code with a launcher-owned prefix (``LAUNCHER_PREFIXES``)
becomes ``w2_grade_role:failed`` in the role, and the launcher refuses a frame that carries one
(``w2_grade_frame:code``).

**Scorecard and grade exit.** ``cloe-w2-matched-scorecard-v1`` wraps ``assess_matched_release``'s result with the
release and grade terminal digests. ``cloe-w2-matched-grade-exit-v1`` is canonical ASCII JSON with exactly
``GRADE_EXIT_FIELDS``. The launcher writes it after the role was removed and the label census was empty. It binds the
release, the rank exit, the teardown, setup-cost and stale-control receipts, the grade terminal, the scorecard, the
clean checkout (``commit``, ``tree``, ``closure_sha256``) and the grade role's ``entry_sha256`` and ``recipe_sha256``
(prompter ruling (a) of 2026-12-13). Readers require the expected digest. Refusals are bounded codes naming no content.
"""

from collections.abc import Mapping
from typing import Any

from retrieval_evaluation_w2_rank_exit import (
    EXIT_ROLE_FIELDS, READBACK, ROLE_CLEANUP, _attempt, _checkout, _CODE, _CONTAINER, _document, _identity,
)
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, fail, is_digest, require, strict_json,
)

TEARDOWN_SCHEMA = "cloe-w2-matched-teardown-v1"
SCORECARD_SCHEMA = "cloe-w2-matched-scorecard-v1"
GRADE_EXIT_SCHEMA = "cloe-w2-matched-grade-exit-v1"
ROLE_IDENTITY_SCHEMA = "cloe-w2-matched-grade-role-identity-v1"
ROLE_RESULT_SCHEMA = "cloe-w2-matched-grade-role-result-v1"
ROLE_REFUSAL_SCHEMA = "cloe-w2-matched-grade-role-refusal-v1"
MAX_FRAME_BYTES = 8192
ROLE_FAILED = "w2_grade_role:failed"
LAUNCHER_PREFIXES = ("w2_teardown", "w2_grade_release", "w2_grade_launch", "w2_grade_frame", "w2_grade_exit",
                     "w2_rank_supervisor", "w2_study_engine", "w2_rank_grant", "w2_rank_launch", "w2_rank_frame")
TEARDOWN_ROOTS = 3
TEARDOWN_DATABASES = 8

TEARDOWN_FIELDS = ("schema", "rank_exit_sha256", "binding_sha256", "attempt_id", "commit", "tree", "closure_sha256",
                   "label_census_after", "removed_roots", "absent_databases")
ROLE_IDENTITY_FIELDS = ("schema", "grade_root_identity")
ROLE_RESULT_FIELDS = ("schema", "attempt_id", "release_sha256", "grade_terminal_sha256")
SCORECARD_FIELDS = ("schema", "release_sha256", "grade_terminal_sha256", "assessment")
GRADE_EXIT_FIELDS = (
    "schema", "release_sha256", "rank_exit_sha256", "teardown_sha256", "setup_cost_sha256", "stale_controls_sha256",
    "matched_binding_sha256", "attempt_id", "grade_terminal_sha256", "scorecard_sha256", "commit", "tree",
    "closure_sha256", "role", "role_cleanup", "readback",
)
_EXIT_DIGESTS = ("release_sha256", "rank_exit_sha256", "teardown_sha256", "setup_cost_sha256", "stale_controls_sha256",
                 "matched_binding_sha256", "grade_terminal_sha256", "scorecard_sha256", "closure_sha256")


def _role_code(code: object) -> bool:
    return type(code) is str and _CODE.match(code) is not None and code.split(":", 1)[0] not in LAUNCHER_PREFIXES


def _expected(raw: object, expected_sha256: str, label: str) -> None:
    expected = digest_value(expected_sha256, f"{label}_expected")
    require(type(raw) is bytes and len(raw) <= MAX_JSON_BYTES and digest_bytes(raw) == expected, f"{label}:digest")


def _teardown_document(raw: bytes) -> dict[str, Any]:
    receipt = _document(raw, TEARDOWN_FIELDS, TEARDOWN_SCHEMA, "w2_teardown")
    _attempt(receipt["attempt_id"], "w2_teardown")
    require(all(is_digest(receipt[key]) for key in ("rank_exit_sha256", "binding_sha256", "closure_sha256"))
            and _checkout(receipt) and type(receipt["label_census_after"]) is int
            and receipt["label_census_after"] == 0
            and type(receipt["removed_roots"]) is int and receipt["removed_roots"] == TEARDOWN_ROOTS
            and type(receipt["absent_databases"]) is int and receipt["absent_databases"] == TEARDOWN_DATABASES,
            "w2_teardown:value")
    return receipt


def read_teardown(raw: bytes, expected_sha256: str) -> dict[str, Any]:
    """The teardown receipt whose digest equals ``expected_sha256``."""
    _expected(raw, expected_sha256, "w2_teardown")
    return _teardown_document(raw)


def teardown_receipt(**fields: Any) -> bytes:
    """Canonical teardown bytes for exactly ``TEARDOWN_FIELDS`` minus ``schema``."""
    raw = canonical_bytes({"schema": TEARDOWN_SCHEMA} | fields, ascii_only=True)
    _teardown_document(raw)
    return raw


def role_identity_frame(identity: tuple[int, int]) -> bytes:
    frame = canonical_bytes({"schema": ROLE_IDENTITY_SCHEMA, "grade_root_identity": list(identity)}, ascii_only=True)
    read_identity_frame(frame)
    return frame


def role_result_frame(*, attempt_id: str, release_sha256: str, grade_terminal_sha256: str) -> bytes:
    frame = canonical_bytes({"schema": ROLE_RESULT_SCHEMA, "attempt_id": attempt_id, "release_sha256": release_sha256,
                             "grade_terminal_sha256": grade_terminal_sha256}, ascii_only=True)
    read_result_frame(frame)
    return frame


def role_refusal_frame(code: object) -> bytes:
    """The role's one refusal line; an unbounded or launcher-owned code becomes ``w2_grade_role:failed``."""
    bounded = code if _role_code(code) else ROLE_FAILED
    return canonical_bytes({"schema": ROLE_REFUSAL_SCHEMA, "code": bounded}, ascii_only=True)


def _frame(raw: bytes, fields: tuple[str, ...], schema: str) -> dict[str, Any]:
    require(type(raw) is bytes and len(raw) <= MAX_FRAME_BYTES, "w2_grade_frame:encoding")
    try:
        value = strict_json(raw, maximum_bytes=MAX_FRAME_BYTES)
    except ValueError:
        fail("w2_grade_frame:encoding")
    if isinstance(value, dict) and value.get("schema") == ROLE_REFUSAL_SCHEMA:
        refusal = _document(raw, ("schema", "code"), ROLE_REFUSAL_SCHEMA, "w2_grade_frame", MAX_FRAME_BYTES)
        require(type(refusal["code"]) is str and _CODE.match(refusal["code"]) is not None, "w2_grade_frame:encoding")
        require(_role_code(refusal["code"]), "w2_grade_frame:code")
        fail(refusal["code"])
    return _document(raw, fields, schema, "w2_grade_frame", MAX_FRAME_BYTES)


def read_identity_frame(raw: bytes) -> dict[str, Any]:
    """An identity frame; a refusal frame raises its own bounded code."""
    frame = _frame(raw, ROLE_IDENTITY_FIELDS, ROLE_IDENTITY_SCHEMA)
    require(_identity(frame["grade_root_identity"]), "w2_grade_frame:value")
    return frame


def read_result_frame(raw: bytes) -> dict[str, Any]:
    """A grade result frame; a refusal frame raises its own bounded code."""
    frame = _frame(raw, ROLE_RESULT_FIELDS, ROLE_RESULT_SCHEMA)
    _attempt(frame["attempt_id"], "w2_grade_frame")
    require(is_digest(frame["release_sha256"]) and is_digest(frame["grade_terminal_sha256"]), "w2_grade_frame:value")
    return frame


def scorecard(*, release_sha256: str, grade_terminal_sha256: str, assessment: Mapping[str, Any]) -> bytes:
    """Canonical ASCII scorecard bytes around an ``assess_matched_release`` result."""
    return canonical_bytes({"schema": SCORECARD_SCHEMA, "release_sha256": release_sha256,
                            "grade_terminal_sha256": grade_terminal_sha256, "assessment": dict(assessment)},
                           ascii_only=True)


def _grade_exit_document(raw: bytes) -> dict[str, Any]:
    receipt = _document(raw, GRADE_EXIT_FIELDS, GRADE_EXIT_SCHEMA, "w2_grade_exit")
    _attempt(receipt["attempt_id"], "w2_grade_exit")
    require(all(is_digest(receipt[key]) for key in _EXIT_DIGESTS) and _checkout(receipt)
            and receipt["readback"] == READBACK, "w2_grade_exit:value")
    try:
        role = check_keys(receipt["role"], EXIT_ROLE_FIELDS, "w2_grade_exit_role")
    except ValueError:
        fail("w2_grade_exit:role")
    require(all(is_digest(role[key]) for key in ("sdk_image", "recipe_sha256", "entry_sha256", "stderr_sha256"))
            and type(role["container_id"]) is str and _CONTAINER.match(role["container_id"]) is not None
            and type(role["exit_code"]) is int and role["exit_code"] == 0 and role["oom_killed"] is False,
            "w2_grade_exit:role")
    cleanup = receipt["role_cleanup"]
    require(type(cleanup) is dict and cleanup == ROLE_CLEANUP
            and all(type(value) is int for value in cleanup.values()), "w2_grade_exit:cleanup")
    return receipt


def read_grade_exit(raw: bytes, expected_sha256: str) -> dict[str, Any]:
    """The grade exit whose digest equals ``expected_sha256``."""
    _expected(raw, expected_sha256, "w2_grade_exit")
    return _grade_exit_document(raw)


def grade_exit(**fields: Any) -> bytes:
    """Canonical grade exit bytes for exactly ``GRADE_EXIT_FIELDS`` minus ``schema``, ``role_cleanup`` and ``readback``."""
    raw = canonical_bytes({"schema": GRADE_EXIT_SCHEMA, "role_cleanup": dict(ROLE_CLEANUP), "readback": READBACK}
                          | fields, ascii_only=True)
    _grade_exit_document(raw)
    return raw
