"""Names and shapes of the W5 recovery-ledger records (ADR 0244; recovery spec sections 0, 1, 2, 5.4, 6 and 7.4).

Pure validation: no file I/O. Every record is canonical JSON with an exact key set, strict booleans and integers,
and bare lowercase SHA-256 hex digests. Names carry the cohort scope digests P, S1 and Dn, so the ledger is bound
to one cohort, passed by the caller. Diagnostic records (R5a) and the attempt 2 terminal (R6) are only name-checked.
The review and decision shapes, and ``parse_record`` over every shape, live in ``w5_recovery_review``.

Only disposition-1 has a member name and shape here. The spec (sections 5.4 and 7.4) requires a terminal disposition
at O6 and an O9 disposition after attempt 2, but names neither file, so this module does not invent one: any later
disposition is outside the closed census and refused until a spec amendment names it.
"""

from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import re
from typing import Any

from retrieval_supplement_primitives import canonical_bytes, check_keys, is_digest
from retrieval_w5_matched_inputs import require_match

PROTOCOL = "cloe-w5-matched-heldout-v1"
MAX_RECORD_BYTES = 64 * 1024
MAX_OPAQUE_BYTES = 1024 * 1024
MAX_SUPERSESSIONS = 3
MAX_DIAGNOSTICS = 4
MAX_REVIEWS = 3

LAUNCHER, PROVENANCE, EXPOSURE = "launcher", "provenance", "exposure"
O0_KINDS = (LAUNCHER, PROVENANCE, EXPOSURE)
O0_SCHEMAS = {
    LAUNCHER: "cloe-w5-recovery-launcher-record-v1",
    PROVENANCE: "cloe-w5-recovery-provenance-v1",
    EXPOSURE: "cloe-w5-recovery-exposure-scan-v1",
}
DISPOSITION_SCHEMA = "cloe-w5-heldout-attempt-disposition-v1"
EXPOSURE_CLASSES = ("journal_row_key", "metric_value", "model_dimension_float_array", "public_relative_path")
EXPOSURE_STATES = ("none", "ranks_produced_unopened", "ranks_opened", "scores_exposed")
BRANCHES = ("a", "b", "c", "d", "e")
# Section 7.1: the closed set of branch (e) causes. The first five are the section 7.2 (e) row; the reviewed-floor
# check and an unattributable correction are the two (e) results stated after the table; the last is section 6.
E_CAUSES = (
    "fewer_than_two_complete_diagnostics", "diagnostics_disagree", "attempt_1_not_reproduced",
    "o0_record_unresolved", "cap_reached", "reviewed_floor_clause_failed", "correction_unattributed",
    "o0_error_after_disposition_1",
)
INCOMPLETE_TECHNICAL = "incomplete_technical"
CANDIDATE_COMMIT = "43d6659c2cf4843b4bc9f41ed69999ef3203efbe"
# Section 1, fixed: the recovery ledger never rewrites it. Candidate, slot, classification and exposure are top-level
# disposition-1 fields. The launcher digest is given in section 1 only as a prefix; its full value is in the O0
# launcher record, which disposition-1 names by digest.
ATTEMPT_1_RECORD: Mapping[str, Any] = {
    "label": "attempt 1",
    "deployment": "D2",
    "guest_terminal": {"version": 1, "mode": "held_out", "stage": "cleanup", "status": "inconclusive_floor",
                       "planned": 72, "ranked": 0, "refused": 0, "cleanup": "proven",
                       "journal_digest": "present", "journal_owner": "present"},
    "host_witness": {"refusal": "w5_native_rank_report", "journal_digest": "not_observed", "grade": "not_run"},
    "implied": {"preflight": "below_floor", "rows": {"state": "unstarted", "count": 72, "order": "schedule"},
                "events": ["prepared", "closed"], "journal_readback": "passed",
                "postflight": "verified_or_technical_failure_unwitnessed"},
    "journal": "not_exported",
}

DISPOSITION_1 = "w5r-attempt-1-disposition-1.json"
ATTEMPT_2_TERMINAL = "w5r-attempt-2-terminal.json"

_HEX = re.compile(r"\A[0-9a-f]{64}\Z")
_GIT_ID = re.compile(r"\A[0-9a-f]{40}\Z")
_MEMBER = re.compile(r"\A[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*\Z")
_REASON = re.compile(r"\A[\x20-\x7e]{1,512}\Z")
_O0_NAME = re.compile(r"\Aw5r-o0-(launcher|provenance|exposure)-([0-9a-f]{64})(?:-s([1-3]))?\.json\Z")
_DIAGNOSTIC_NAME = re.compile(r"\Aw5r-diagnostic-([1-4])-([0-9a-f]{64})\.json\Z")
_REVIEW_NAME = re.compile(r"\Aw5r-review-([1-3])\.json\Z")
_DECISION_NAME = re.compile(r"\Aw5r-decision-1-([0-9a-f]{64})\.json\Z")
_MAX_EXPORTS = 16
_MAX_SCANNED = 4096
_MAX_COUNT = 2**31 - 1


def _scope(cohort_sha256: str, label: str | None) -> str:
    require_match(is_digest(cohort_sha256), "w5_recovery_cohort")
    middle = "" if label is None else f"{label}\n"
    return hashlib.sha256(f"{PROTOCOL}\n{middle}{cohort_sha256}\n".encode("ascii")).hexdigest()


def primary_scope(cohort_sha256: str) -> str:
    """P: the scope of attempt 1's slot ``primary-<P>.json`` (``w5_heldout_primary_reservation``)."""
    return _scope(cohort_sha256, None)


def successor_scope(cohort_sha256: str) -> str:
    """S1 (spec section 7.3)."""
    return _scope(cohort_sha256, "successor-1")


def diagnostic_scope(cohort_sha256: str, index: int) -> str:
    """Dn (spec section 5.4)."""
    require_match(type(index) is int and 1 <= index <= MAX_DIAGNOSTICS, "w5_recovery_diagnostic_index")
    return _scope(cohort_sha256, f"diagnostic-{index}")


def reservation_slot(cohort_sha256: str) -> str:
    return f"primary-{primary_scope(cohort_sha256)}.json"


def o0_name(kind: str, cohort_sha256: str, supersession: int = 0) -> str:
    require_match(kind in O0_KINDS and type(supersession) is int and 0 <= supersession <= MAX_SUPERSESSIONS,
                  "w5_recovery_o0_name")
    suffix = f"-s{supersession}" if supersession else ""
    return f"w5r-o0-{kind}-{primary_scope(cohort_sha256)}{suffix}.json"


def diagnostic_name(index: int, cohort_sha256: str) -> str:
    return f"w5r-diagnostic-{index}-{diagnostic_scope(cohort_sha256, index)}.json"


def review_name(index: int) -> str:
    require_match(type(index) is int and 1 <= index <= MAX_REVIEWS, "w5r_review_index")
    return f"w5r-review-{index}.json"


def decision_name(cohort_sha256: str) -> str:
    return f"w5r-decision-1-{successor_scope(cohort_sha256)}.json"


@dataclass(frozen=True, slots=True)
class MemberName:
    """A recovery-ledger member name, classified. ``index`` is k, n or the supersession number."""

    name: str
    kind: str
    o0_kind: str | None = None
    index: int = 0


def classify_member_name(name: object, cohort_sha256: str) -> MemberName:
    """Classify a member name against the closed ledger census; anything else (temporaries, dotfiles) is refused."""
    require_match(type(name) is str, "w5_recovery_member_name")
    assert isinstance(name, str)
    if name == DISPOSITION_1:
        return MemberName(name, "disposition")
    if name == ATTEMPT_2_TERMINAL:
        return MemberName(name, "attempt_2_terminal")
    if (match := _O0_NAME.fullmatch(name)) is not None:
        require_match(match[2] == primary_scope(cohort_sha256), "w5_recovery_member_scope")
        return MemberName(name, "o0", match[1], int(match[3] or 0))
    if (match := _DIAGNOSTIC_NAME.fullmatch(name)) is not None:
        require_match(match[2] == diagnostic_scope(cohort_sha256, int(match[1])), "w5_recovery_member_scope")
        return MemberName(name, "diagnostic", index=int(match[1]))
    if (match := _REVIEW_NAME.fullmatch(name)) is not None:
        return MemberName(name, "review", index=int(match[1]))
    if (match := _DECISION_NAME.fullmatch(name)) is not None:
        require_match(match[1] == successor_scope(cohort_sha256), "w5_recovery_member_scope")
        return MemberName(name, "decision", index=1)
    require_match(False, "w5_recovery_member_name")
    raise AssertionError  # pragma: no cover


def sha256_hex(raw: bytes) -> str:
    require_match(type(raw) is bytes, "w5_recovery_bytes")
    return hashlib.sha256(raw).hexdigest()


def hex_digest(value: object, label: str) -> str:
    require_match(type(value) is str and _HEX.fullmatch(value) is not None, f"{label}_sha256")
    return str(value)


def optional_hex(value: object, label: str) -> str | None:
    return None if value is None else hex_digest(value, label)


def git_id(value: object, label: str) -> str:
    require_match(type(value) is str and _GIT_ID.fullmatch(value) is not None, f"{label}_git_id")
    return str(value)


def boolean(value: object, label: str) -> bool:
    require_match(type(value) is bool, f"{label}_boolean")
    return bool(value)


def count(value: object, label: str, maximum: int = _MAX_COUNT) -> int:
    require_match(type(value) is int and 0 <= value <= maximum, f"{label}_count")
    assert isinstance(value, int)
    return value


def choice(value: object, allowed: tuple[str, ...], label: str) -> str:
    require_match(type(value) is str and value in allowed, f"{label}_value")
    return str(value)


def member_ref(value: object, label: str) -> dict[str, str]:
    """``{name, sha256}`` naming a ledger member by its exact bytes."""
    ref = check_keys(value, ("name", "sha256"), f"{label}_ref")
    require_match(type(ref["name"]) is str and ref["name"].startswith("w5r-"), f"{label}_ref_name")
    hex_digest(ref["sha256"], label)
    return ref


def _o0_body(kind: str, record: Mapping[str, Any]) -> None:
    if kind == LAUNCHER:
        hex_digest(record["launcher_sha256"], "w5r_launcher")
        hex_digest(record["run_record_sha256"], "w5r_launcher_run_record")
        exports = record["exported_members"]
        require_match(type(exports) is list and len(exports) <= _MAX_EXPORTS, "w5r_launcher_exports")
        for item in exports:
            entry = check_keys(item, ("member", "sha256"), "w5r_launcher_export")
            require_match(type(entry["member"]) is str and len(entry["member"]) <= 255
                          and _MEMBER.fullmatch(entry["member"]) is not None
                          and not {".", ".."} & set(entry["member"].split("/")), "w5r_launcher_export_member")
            hex_digest(entry["sha256"], "w5r_launcher_export")
        members = [item["member"] for item in exports]
        require_match(members == sorted(set(members)), "w5r_launcher_exports_order")
        boolean(record["supervisor_removed"], "w5r_launcher_supervisor_removed")
        require_match(record["residual_journal"] == "none", "w5r_launcher_residual_journal")
    elif kind == PROVENANCE:
        digests = [hex_digest(record[field], "w5r_provenance")
                   for field in ("approval_pin_sha256", "terminal_name_sha256", "report_plan_sha256")]
        # "matched" means the recomputed identity equals all three, so it cannot hold unless they are equal.
        require_match(not boolean(record["matched"], "w5r_provenance_matched") or len(set(digests)) == 1,
                      "w5r_provenance_matched_inconsistent")
        boolean(record["run_record_names_approved_image"], "w5r_provenance_image")
        boolean(record["run_record_names_approved_wheel"], "w5r_provenance_wheel")
    else:
        scanned = record["scanned_member_sha256s"]
        require_match(type(scanned) is list and 0 < len(scanned) <= _MAX_SCANNED, "w5r_exposure_scanned")
        for value in scanned:
            hex_digest(value, "w5r_exposure_scanned")
        require_match(scanned == sorted(set(scanned)), "w5r_exposure_scanned_order")
        counts = check_keys(record["class_counts"], EXPOSURE_CLASSES, "w5r_exposure_classes")
        for name in EXPOSURE_CLASSES:
            count(counts[name], f"w5r_exposure_{name}")


_O0_FIELDS = {
    LAUNCHER: ("launcher_sha256", "run_record_sha256", "exported_members", "supervisor_removed",
               "residual_journal"),
    PROVENANCE: ("approval_pin_sha256", "terminal_name_sha256", "report_plan_sha256", "matched",
                 "run_record_names_approved_image", "run_record_names_approved_wheel"),
    EXPOSURE: ("scanned_member_sha256s", "class_counts"),
}


def validate_o0(member: MemberName, record: Mapping[str, Any]) -> None:
    kind = member.o0_kind
    assert kind is not None
    extra = ("supersedes_sha256", "reason") if member.index else ()
    check_keys(record, ("schema", *_O0_FIELDS[kind], *extra), f"w5r_o0_{kind}")
    require_match(record["schema"] == O0_SCHEMAS[kind], "w5r_o0_schema")
    _o0_body(kind, record)
    if member.index:
        hex_digest(record["supersedes_sha256"], "w5r_o0_supersedes")
        # Custodian discipline: the reason is a bounded printable-ASCII line and must hold no case material.
        require_match(type(record["reason"]) is str and _REASON.fullmatch(record["reason"]) is not None,
                      "w5r_o0_reason")


_DISPOSITION_1_FIELDS = ("schema", "reservation_slot", "candidate_commit", "attempt_record", "classification",
                         "exposure", "o0_records")


def validate_disposition(name: str, record: Mapping[str, Any], cohort_sha256: str) -> None:
    """Disposition-1 (section 6), the only disposition whose member name the spec defines."""
    require_match(name == DISPOSITION_1, "w5_recovery_member_name")
    check_keys(record, _DISPOSITION_1_FIELDS, "w5r_disposition")
    require_match(record["schema"] == DISPOSITION_SCHEMA, "w5r_disposition_schema")
    choice(record["exposure"], EXPOSURE_STATES, "w5r_disposition_exposure")
    require_match(record["reservation_slot"] == reservation_slot(cohort_sha256), "w5r_disposition_slot")
    require_match(record["candidate_commit"] == CANDIDATE_COMMIT, "w5r_disposition_candidate")
    require_match(canonical_bytes(record["attempt_record"]) == canonical_bytes(ATTEMPT_1_RECORD),
                  "w5r_disposition_attempt_record")
    require_match(record["classification"] == INCOMPLETE_TECHNICAL, "w5r_disposition_classification")
    require_match(record["exposure"] == "none", "w5r_disposition_exposure")
    refs = check_keys(record["o0_records"], O0_KINDS, "w5r_disposition_o0_records")
    for kind in O0_KINDS:
        ref = member_ref(refs[kind], "w5r_disposition_o0")
        named = classify_member_name(ref["name"], cohort_sha256)
        require_match(named.kind == "o0" and named.o0_kind == kind, "w5r_disposition_o0_kind")
