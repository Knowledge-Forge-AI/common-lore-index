"""W2 matched rank grant, role frame and rank exit receipt (W2-BUILD-10). Pure: no Docker, engine or file import.

**Grant.** ``cloe-w2-matched-rank-grant-v1`` is canonical ASCII JSON with exactly the keys in ``GRANT_FIELDS``. The
maintainer issues it for run-order step 7 and passes its digest separately. It binds the sealed binding, the projected
admission (``attempt_id``, ``admission_sha256``, ``schedule_sha256``, ``destinations_sha256``), the clean checkout
(``commit``, ``tree``, ``closure_sha256``), the two local arm64 image IDs, the exact role recipe digest, and the
``(st_dev, st_ino)`` identities of the grant ledger and the attempts root. ``grant_serial`` distinguishes a re-issued
grant for the same attempt; the ledger is keyed by grant digest, so each grant is used once.

**Role frame.** The rank role writes exactly one canonical ASCII line to its stdout: ``ROLE_RESULT_SCHEMA`` with the
fields of ``RankResult`` except ``directory``, or ``ROLE_REFUSAL_SCHEMA`` with one bounded refusal code. A role
refusal never carries a launcher-owned prefix (``LAUNCHER_PREFIXES``): the role maps one to ``w2_rank_role:failed`` and
the launcher refuses a frame that carries one (``w2_rank_frame:code``), so a launcher code always comes from the launcher.

**Rank exit.** ``cloe-w2-matched-rank-exit-v1`` is canonical ASCII JSON with exactly the keys in ``EXIT_FIELDS``. The
launcher writes it, never the role, and only after the role container was removed, the study label census was empty
and the launcher read the completed attempt back itself (``readback: "launcher_after_role_cleanup"``). It carries every
rank field the matched grade release cross-checks (``RANK_GRADE_FIELDS``) plus the grant, binding, checkout, role and
cleanup facts. ``read_rank_exit`` is the reader W2-BUILD-11 consumes; its expected digest is required. Refusals are bounded codes naming no content.
"""

from collections.abc import Mapping
import re
from typing import Any

from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, fail, is_digest, require, safe_id,
    strict_json,
)

GRANT_SCHEMA = "cloe-w2-matched-rank-grant-v1"
EXIT_SCHEMA = "cloe-w2-matched-rank-exit-v1"
ROLE_RESULT_SCHEMA = "cloe-w2-matched-rank-role-result-v1"
ROLE_REFUSAL_SCHEMA = "cloe-w2-matched-rank-role-refusal-v1"
SLOT_COUNT = 216
FRAME_COUNT = 36
READBACK = "launcher_after_role_cleanup"
ROLE_CLEANUP = {"created": 1, "removed": 1, "label_census_after": 0}
MAX_FRAME_BYTES = 8192

GRANT_FIELDS = (
    "schema", "grant_serial", "binding_sha256", "attempt_id", "admission_sha256", "schedule_sha256",
    "destinations_sha256", "commit", "tree", "closure_sha256", "sdk_image", "postgres_image", "role_recipe_sha256",
    "ledger_root_identity", "attempts_root_identity",
)
_GRANT_DIGESTS = ("binding_sha256", "admission_sha256", "schedule_sha256", "destinations_sha256", "closure_sha256",
                  "sdk_image", "postgres_image", "role_recipe_sha256")
ROLE_RESULT_FIELDS = ("schema", "attempt_id", "admission_sha256", "terminal_sha256", "journal_sha256",
                      "native_stdout_sha256", "observation_count", "delivered_frames")
EXIT_FIELDS = (
    "schema", "grant_sha256", "binding_sha256", "attempt_id", "admission_sha256", "schedule_sha256",
    "destinations_sha256", "rank_terminal_sha256", "rank_journal_sha256", "native_stdout_sha256",
    "observation_count", "delivered_frames", "commit", "tree", "closure_sha256", "role", "role_cleanup", "readback",
)
_EXIT_DIGESTS = ("grant_sha256", "binding_sha256", "admission_sha256", "schedule_sha256", "destinations_sha256",
                 "rank_terminal_sha256", "rank_journal_sha256", "native_stdout_sha256", "closure_sha256")
EXIT_ROLE_FIELDS = ("sdk_image", "recipe_sha256", "entry_sha256", "container_id", "exit_code", "oom_killed",
                    "stderr_sha256")
_GIT_OBJECT = re.compile(r"[0-9a-f]{40}\Z")
_CONTAINER = re.compile(r"[0-9a-f]{64}\Z")
_CODE = re.compile(r"[a-z0-9_]{1,48}:[a-z0-9_]{1,48}\Z")
ROLE_FAILED = "w2_rank_role:failed"
LAUNCHER_PREFIXES = ("w2_rank_grant", "w2_rank_launch", "w2_rank_supervisor", "w2_rank_frame", "w2_rank_exit")


def _role_code(code: object) -> bool:
    return type(code) is str and _CODE.match(code) is not None and code.split(":", 1)[0] not in LAUNCHER_PREFIXES


def _document(raw: object, fields: tuple[str, ...], schema: str, label: str, maximum: int = MAX_JSON_BYTES) -> dict[str, Any]:
    if not isinstance(raw, bytes) or type(raw) is not bytes or len(raw) > maximum:
        fail(f"{label}:encoding")
    try:
        document = check_keys(strict_json(raw, maximum_bytes=maximum), fields, label)
    except ValueError:
        fail(f"{label}:encoding")
    require(document["schema"] == schema and raw == canonical_bytes(document, ascii_only=True), f"{label}:encoding")
    return document


def _identity(value: object) -> bool:
    return (type(value) is list and len(value) == 2
            and all(type(item) is int and 0 <= item < 2 ** 64 for item in value))


def _checkout(document: Mapping[str, Any]) -> bool:
    return all(type(document[key]) is str and _GIT_OBJECT.match(document[key]) is not None for key in ("commit", "tree"))


def _attempt(value: object, label: str) -> None:
    try:
        safe_id(value, label)
    except ValueError:
        fail(f"{label}:value")


def read_rank_grant(raw: bytes, expected_sha256: str) -> dict[str, Any]:
    """The grant whose digest equals the maintainer's separately supplied ``expected_sha256``."""
    expected = digest_value(expected_sha256, "w2_rank_grant_expected")
    require(type(raw) is bytes and digest_bytes(raw) == expected, "w2_rank_grant:digest")
    grant = _document(raw, GRANT_FIELDS, GRANT_SCHEMA, "w2_rank_grant")
    _attempt(grant["attempt_id"], "w2_rank_grant")
    _attempt(grant["grant_serial"], "w2_rank_grant")
    require(all(is_digest(grant[key]) for key in _GRANT_DIGESTS) and _checkout(grant)
            and _identity(grant["ledger_root_identity"]) and _identity(grant["attempts_root_identity"])
            and grant["ledger_root_identity"] != grant["attempts_root_identity"]
            and grant["sdk_image"] != grant["postgres_image"], "w2_rank_grant:value")
    return grant


def rank_grant(**fields: Any) -> bytes:
    """Canonical grant bytes for exactly ``GRANT_FIELDS`` minus ``schema``; refused unless ``read_rank_grant`` accepts them."""
    raw = canonical_bytes({"schema": GRANT_SCHEMA} | fields, ascii_only=True)
    read_rank_grant(raw, digest_bytes(raw))
    return raw


def _counts(document: Mapping[str, Any]) -> bool:
    return (type(document["observation_count"]) is int and document["observation_count"] == SLOT_COUNT
            and type(document["delivered_frames"]) is int and document["delivered_frames"] == FRAME_COUNT)


def role_result_frame(result: Any) -> bytes:
    """The role's one result line (without the newline) for a ``RankResult``."""
    frame = canonical_bytes({"schema": ROLE_RESULT_SCHEMA} | {
        key: getattr(result, key) for key in ROLE_RESULT_FIELDS if key != "schema"}, ascii_only=True)
    read_role_frame(frame)
    return frame


def role_refusal_frame(code: object) -> bytes:
    """The role's one refusal line; an unbounded or launcher-owned code becomes ``w2_rank_role:failed``."""
    bounded = code if _role_code(code) else ROLE_FAILED
    return canonical_bytes({"schema": ROLE_REFUSAL_SCHEMA, "code": bounded}, ascii_only=True)


def read_role_frame(raw: bytes) -> dict[str, Any]:
    """A role result frame. A refusal frame raises its own bounded code; anything else is ``w2_rank_frame:*``."""
    require(type(raw) is bytes and len(raw) <= MAX_FRAME_BYTES, "w2_rank_frame:encoding")
    try:
        value = strict_json(raw, maximum_bytes=MAX_FRAME_BYTES)
    except ValueError:
        fail("w2_rank_frame:encoding")
    if isinstance(value, dict) and value.get("schema") == ROLE_REFUSAL_SCHEMA:
        refusal = _document(raw, ("schema", "code"), ROLE_REFUSAL_SCHEMA, "w2_rank_frame", MAX_FRAME_BYTES)
        require(type(refusal["code"]) is str and _CODE.match(refusal["code"]) is not None, "w2_rank_frame:encoding")
        require(_role_code(refusal["code"]), "w2_rank_frame:code")
        fail(refusal["code"])
    frame = _document(raw, ROLE_RESULT_FIELDS, ROLE_RESULT_SCHEMA, "w2_rank_frame", MAX_FRAME_BYTES)
    _attempt(frame["attempt_id"], "w2_rank_frame")
    require(all(is_digest(frame[key]) for key in ROLE_RESULT_FIELDS[2:6]) and _counts(frame), "w2_rank_frame:value")
    return frame


def read_rank_exit(raw: bytes, expected_sha256: str) -> dict[str, Any]:
    """The rank exit receipt whose digest equals ``expected_sha256``; W2-BUILD-11 passes the release's."""
    expected = digest_value(expected_sha256, "w2_rank_exit_expected")
    require(type(raw) is bytes and digest_bytes(raw) == expected, "w2_rank_exit:digest")
    return _rank_exit_document(raw)


def _rank_exit_document(raw: bytes) -> dict[str, Any]:
    receipt = _document(raw, EXIT_FIELDS, EXIT_SCHEMA, "w2_rank_exit")
    _attempt(receipt["attempt_id"], "w2_rank_exit")
    require(all(is_digest(receipt[key]) for key in _EXIT_DIGESTS) and _checkout(receipt) and _counts(receipt)
            and receipt["readback"] == READBACK, "w2_rank_exit:value")
    try:
        role = check_keys(receipt["role"], EXIT_ROLE_FIELDS, "w2_rank_exit_role")
    except ValueError:
        fail("w2_rank_exit:role")
    require(all(is_digest(role[key]) for key in ("sdk_image", "recipe_sha256", "entry_sha256", "stderr_sha256"))
            and type(role["container_id"]) is str and _CONTAINER.match(role["container_id"]) is not None
            and type(role["exit_code"]) is int and role["exit_code"] == 0 and role["oom_killed"] is False,
            "w2_rank_exit:role")
    cleanup = receipt["role_cleanup"]
    require(type(cleanup) is dict and cleanup == ROLE_CLEANUP
            and all(type(value) is int for value in cleanup.values()), "w2_rank_exit:cleanup")
    return receipt


def rank_exit(grant: Mapping[str, Any], *, grant_sha256: str, frame: Mapping[str, Any], role: Mapping[str, Any]) -> bytes:
    """Canonical exit bytes from a read grant, a role result frame the launcher re-verified, and the role facts."""
    receipt = {
        "schema": EXIT_SCHEMA, "grant_sha256": grant_sha256, "readback": READBACK, "role_cleanup": dict(ROLE_CLEANUP),
        "rank_terminal_sha256": frame["terminal_sha256"], "rank_journal_sha256": frame["journal_sha256"],
        "native_stdout_sha256": frame["native_stdout_sha256"], "observation_count": frame["observation_count"],
        "delivered_frames": frame["delivered_frames"], "role": dict(role),
    } | {key: grant[key] for key in ("binding_sha256", "attempt_id", "admission_sha256", "schedule_sha256",
                                     "destinations_sha256", "commit", "tree", "closure_sha256")}
    raw = canonical_bytes(receipt, ascii_only=True)
    _rank_exit_document(raw)
    return raw
