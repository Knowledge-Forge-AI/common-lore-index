"""Review and decision shapes of the W5 recovery ledger, and validation of any record by name (ADR 0244).

Recovery spec sections 5.4, 7.1 to 7.4. The validators check each record's shape and the branch rules that
the record itself can show. They do not resolve precedence between branch (c) and an (e) cause where the spec does
not: a review may reach (c) or (e) whenever that branch's own conditions hold, and the reviewer chooses. Checks
against other records (the latest review, the diagnostics' H) belong to the ledger writer and to R6. R5b makes
diagnostic records parseable here (``w5_preflight_diagnostic_output``), and the ledger checks a review's ``head``
against them (section 7.4.5).

The review's ``head`` is H, non-null exactly when the comparison is present with a true ``head`` flag (R0C). That
flag is not an agreement field: a false flag means the pair does not count, so it supports
``fewer_than_two_complete_diagnostics`` and never ``diagnostics_disagree`` (section 7.1). ``validate_record`` also
dispatches the R4c terminal disposition (O6), attempt 2 review (O8) and O9 disposition (section 7.4).
"""

from collections.abc import Mapping
import re
from typing import Any

from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_design import Preflight
from retrieval_w5_matched_floor import (
    F1_ELIGIBLE_FILES, F2_BINDING_SPREAD, F3_NATIVE_PLAN_EMPTY, F5_MULTI_ENTRY_FILE, F6_DOCUMENT_RECORDS,
    F7_COMBINED_RECORDS, F8_RECORD_TOKENS, F9_MODEL_TEXT, FLOOR_CONDITIONS, TECHNICAL_CONDITIONS,
)
from retrieval_w5_matched_inputs import require_match
from w5_preflight_diagnostic_output import validate_diagnostic_record
from w5_recovery_attempt_2_terminal import validate_attempt_2_terminal
from w5_recovery_records import (
    BRANCHES, E_CAUSES, MAX_RECORD_BYTES, MemberName, boolean, choice, classify_member_name, count, head_identity,
    hex_digest, member_ref, optional_hex, reservation_slot, validate_attempt_2_disposition, validate_attempt_2_review,
    validate_disposition, validate_o0, validate_terminal_disposition,
)

REVIEW_SCHEMA = "cloe-w5-heldout-recovery-review-v1"
DECISION_SCHEMA = "cloe-w5-heldout-recovery-decision-v1"
COMMON_DEFECT_CODES = ("host_rank_terminal_unwitnessed", "rank_journal_not_persisted")
# Section 4.2 rulings an attribution may name; T6 completes the at-most-one ruling and B1 is Appendix D's.
RULINGS = ("at_most_one", "T6", "B1", "binding_spread", "partial_generation", "invariants")
P_OLD_CLAUSES = 10
# The 43d6659c clause each floor condition came from (section 4.1 table), by its index in the ten-clause replica
# ``retrieval_w5_matched_floor.preflight_43d6659c``. Branch (b) needs each F name's clause to fail in P_old.
FLOOR_CLAUSE = {
    F1_ELIGIBLE_FILES: 0, F2_BINDING_SPREAD: 1, F3_NATIVE_PLAN_EMPTY: 2, F5_MULTI_ENTRY_FILE: 3,
    F6_DOCUMENT_RECORDS: 4, F7_COMBINED_RECORDS: 6, F8_RECORD_TOKENS: 8, F9_MODEL_TEXT: 9,
}
CONDITION_NAMES = (*FLOOR_CONDITIONS, *TECHNICAL_CONDITIONS)
_R_CODE = re.compile(r"\AR_[a-z0-9]+(?:_[a-z0-9]+)*\Z")
_MAX_DEFECT_CODES = 16
_MAX_ATTRIBUTIONS = 32
_REVIEW_FIELDS = (
    "schema", "index", "disposition_1_sha256", "diagnostics", "comparison", "p_old", "classification",
    "request_caps_passed", "disclosures", "attributions", "branch", "cause", "defect_codes",
    "expected_measurement_sha256", "head",
)
# Section 5.4: two complete diagnostics on the same H ("head"), agreeing on every compared field.
_COMPARISON_FIELDS = ("head", "p_old_verdict", "p_old_clauses", "conditions", "disclosures", "request_caps_passed",
                      "measurement_sha256")
_DISCLOSURES = ("gap", "gap_covered", "zero_entry_measured", "zero_entry_unmeasured")
_DECISION_FIELDS = (
    "schema", "index", "reservation_slot", "disposition_1_sha256", "branch", "review", "diagnostics",
    "defect_codes", "floor_conditions", "expected_measurement_sha256", "head",
)


def _names(value: object, allowed: tuple[str, ...], label: str) -> tuple[str, ...]:
    require_match(type(value) is list and all(type(item) is str and item in allowed for item in value)
                  and value == sorted(set(value)), f"{label}_names")
    assert isinstance(value, list)
    return tuple(str(item) for item in value)


def defect_codes(value: object, branch: str) -> tuple[str, ...]:
    """The common codes, plus ``R_*`` codes in branch (a) only, where at least one is required."""
    require_match(type(value) is list and len(value) <= _MAX_DEFECT_CODES and value == sorted(set(value))
                  and all(type(item) is str for item in value), "w5r_defect_codes")
    assert isinstance(value, list)
    codes = tuple(str(item) for item in value)
    extra = [code for code in codes if code not in COMMON_DEFECT_CODES]
    require_match(set(COMMON_DEFECT_CODES) <= set(codes), "w5r_defect_codes_common")
    require_match(all(len(code) <= 64 and _R_CODE.fullmatch(code) is not None for code in extra),
                  "w5r_defect_codes_rule")
    require_match(bool(extra) == (branch == "a"), "w5r_defect_codes_branch")
    return codes


def _diagnostics(value: object, cohort_sha256: str, *, exact: bool) -> list[MemberName]:
    require_match(type(value) is list and (len(value) == 2 if exact else len(value) <= 2), "w5r_diagnostics")
    assert isinstance(value, list)
    named = [classify_member_name(member_ref(item, "w5r_diagnostic")["name"], cohort_sha256) for item in value]
    require_match(all(item.kind == "diagnostic" for item in named), "w5r_diagnostics_kind")
    require_match([item.index for item in named] == sorted({item.index for item in named}), "w5r_diagnostics_order")
    return named


def _floor_names(value: object, branch: str) -> tuple[str, ...]:
    names = _names(value, FLOOR_CONDITIONS, "w5r_floor")
    if branch == "a":
        require_match(not names, "w5r_branch_a_floor")
    else:
        require_match(bool(names) and F6_DOCUMENT_RECORDS not in names and F7_COMBINED_RECORDS not in names,
                      "w5r_branch_b_floor")
    return names


def _optional(record: Mapping[str, Any], field: str, fields: tuple[str, ...]) -> dict[str, Any] | None:
    value = record[field]
    return None if value is None else check_keys(value, fields, f"w5r_review_{field}")


def _p_old(value: object) -> dict[str, Any] | None:
    if value is None:
        return None
    p_old = check_keys(value, ("verdict", "clauses"), "w5r_review_p_old")
    verdict = choice(p_old["verdict"], (Preflight.READY.value, Preflight.BELOW_FLOOR.value,
                                        Preflight.TECHNICAL_FAILURE.value), "w5r_review_p_old_verdict")
    clauses = p_old["clauses"]
    # The replica returns no clauses exactly when 43d6659c returned technical_failure before evaluating them.
    if clauses is None:
        require_match(verdict == Preflight.TECHNICAL_FAILURE.value, "w5r_review_p_old_clauses")
    else:
        require_match(type(clauses) is list and len(clauses) == P_OLD_CLAUSES
                      and all(type(item) is bool for item in clauses), "w5r_review_p_old_clauses")
        require_match(verdict == (Preflight.BELOW_FLOOR.value if any(clauses) else Preflight.READY.value),
                      "w5r_review_p_old_verdict_clauses")
    return p_old


def _agree(comparison: Mapping[str, Any] | None) -> tuple[bool, bool]:
    """``(same_head, others_agree)``: the ``head`` flag, and whether every other compared field agrees."""
    if comparison is None:
        return False, False
    clauses = comparison["p_old_clauses"]
    if clauses is not None:
        require_match(type(clauses) is list and len(clauses) == P_OLD_CLAUSES
                      and all(type(item) is bool for item in clauses), "w5r_review_comparison_clauses")
    flags = [boolean(comparison[name], f"w5r_review_comparison_{name}")
             for name in _COMPARISON_FIELDS if name not in ("head", "p_old_clauses")]
    return boolean(comparison["head"], "w5r_review_comparison_head"), all(flags) and (clauses is None or all(clauses))


def _subject(value: object) -> None:
    # A clause index of the replica or a section 4 condition name; never free text (no case material).
    require_match((type(value) is int and 0 <= value < P_OLD_CLAUSES)
                  or (type(value) is str and value in CONDITION_NAMES), "w5r_review_attribution_subject")


def _review_branch(record: Mapping[str, Any], branch: str, diagnostics: int, same_head: bool, others: bool) -> None:
    agree = same_head and others
    p_old, floor, technical = record["p_old"], record["_floor"], record["_technical"]
    caps = record["request_caps_passed"]
    if branch in ("a", "b", "c"):
        require_match(diagnostics == 2 and agree and p_old is not None and record["classification"] is not None
                      and caps is not None and record["disclosures"] is not None, "w5r_review_branch_evidence")
    if branch in ("a", "b"):
        require_match(p_old["verdict"] == Preflight.BELOW_FLOOR.value and caps is True and not technical
                      and record["expected_measurement_sha256"] is not None, "w5r_review_branch_reproduces")
        _floor_names(sorted(floor), branch)
    if branch == "a":
        require_match(bool(record["attributions"]), "w5r_review_branch_a_attribution")
    if branch == "b":
        require_match(all(p_old["clauses"][FLOOR_CLAUSE[name]] for name in floor), "w5r_review_branch_b_clause")
    if branch == "c":
        require_match(bool(technical), "w5r_review_branch_c_technical")
    cause = record["cause"]
    # Section 7.1 (R0C): a pair on different H is fewer than two complete diagnostics, never a disagreement.
    if cause == "fewer_than_two_complete_diagnostics":
        require_match(diagnostics < 2 or (record["comparison"] is not None and not same_head),
                      "w5r_review_cause_evidence")
    elif cause == "diagnostics_disagree":
        require_match(diagnostics == 2 and record["comparison"] is not None and same_head and not others,
                      "w5r_review_cause_evidence")
    elif cause == "attempt_1_not_reproduced":
        require_match(p_old is not None and record["classification"] is not None and caps is not None
                      and (p_old["verdict"] != Preflight.BELOW_FLOOR.value or caps is False
                           or F6_DOCUMENT_RECORDS in floor or F7_COMBINED_RECORDS in floor),
                      "w5r_review_cause_evidence")


def validate_review(index: int, record: Mapping[str, Any], cohort_sha256: str) -> None:
    """``cloe-w5-heldout-recovery-review-v1`` (section 7.1) with the section 7.2 branch rules."""
    check_keys(record, _REVIEW_FIELDS, "w5r_review")
    require_match(record["schema"] == REVIEW_SCHEMA, "w5r_review_schema")
    require_match(type(record["index"]) is int and record["index"] == index, "w5r_review_index")
    hex_digest(record["disposition_1_sha256"], "w5r_review_disposition_1")
    diagnostics = _diagnostics(record["diagnostics"], cohort_sha256, exact=False)
    comparison = _optional(record, "comparison", _COMPARISON_FIELDS)
    require_match(comparison is None or len(diagnostics) == 2, "w5r_review_comparison")
    same_head, others = _agree(comparison)
    p_old = _p_old(record["p_old"])
    classification = _optional(record, "classification", ("floor", "technical"))
    floor: tuple[str, ...] = ()
    technical: tuple[str, ...] = ()
    if classification is not None:
        floor = _names(classification["floor"], FLOOR_CONDITIONS, "w5r_review_floor")
        technical = _names(classification["technical"], TECHNICAL_CONDITIONS, "w5r_review_technical")
    require_match(record["request_caps_passed"] is None or type(record["request_caps_passed"]) is bool,
                  "w5r_review_request_caps")
    disclosures = _optional(record, "disclosures", _DISCLOSURES)
    if disclosures is not None:
        values = {name: count(disclosures[name], f"w5r_review_{name}") for name in _DISCLOSURES}
        require_match(values["gap_covered"] <= values["gap"], "w5r_review_gap_covered")
    attributions = record["attributions"]
    require_match(type(attributions) is list and len(attributions) <= _MAX_ATTRIBUTIONS, "w5r_review_attributions")
    for item in attributions:
        entry = check_keys(item, ("subject", "ruling"), "w5r_review_attribution")
        _subject(entry["subject"])
        choice(entry["ruling"], RULINGS, "w5r_review_attribution_ruling")
    branch = choice(record["branch"], BRANCHES, "w5r_review_branch")
    if branch == "e":
        choice(record["cause"], E_CAUSES, "w5r_review_cause")
    else:
        require_match(record["cause"] is None, "w5r_review_cause_e_only")
    defect_codes(record["defect_codes"], branch)
    optional_hex(record["expected_measurement_sha256"], "w5r_review_expected_measurement")
    _review_branch({**record, "p_old": p_old, "_floor": floor, "_technical": technical}, branch,
                   len(diagnostics), same_head, others)
    # After the branch rules, so R4b's refusal codes keep their precedence.
    if record["head"] is None:
        require_match(not same_head, "w5r_review_head_missing")
    else:
        require_match(same_head, "w5r_review_head_unexpected")
        head_identity(record["head"], "w5r_review_head")


def validate_decision(record: Mapping[str, Any], cohort_sha256: str) -> None:
    """``cloe-w5-heldout-recovery-decision-v1`` (section 7.3), index 1, binding H."""
    check_keys(record, _DECISION_FIELDS, "w5r_decision")
    require_match(record["schema"] == DECISION_SCHEMA, "w5r_decision_schema")
    require_match(type(record["index"]) is int and record["index"] == 1, "w5r_decision_index")
    require_match(record["reservation_slot"] == reservation_slot(cohort_sha256), "w5r_decision_slot")
    hex_digest(record["disposition_1_sha256"], "w5r_decision_disposition_1")
    branch = choice(record["branch"], ("a", "b"), "w5r_decision_branch")
    review = member_ref(record["review"], "w5r_decision_review")
    require_match(classify_member_name(review["name"], cohort_sha256).kind == "review", "w5r_decision_review")
    _diagnostics(record["diagnostics"], cohort_sha256, exact=True)
    defect_codes(record["defect_codes"], branch)
    _floor_names(record["floor_conditions"], branch)
    hex_digest(record["expected_measurement_sha256"], "w5r_decision_expected_measurement")
    head_identity(record["head"], "w5r_decision_head")


def validate_record(name: str, record: object, cohort_sha256: str) -> MemberName:
    """Validate one decoded record against the shape its name selects; R6 makes the attempt 2 terminal parseable."""
    member = classify_member_name(name, cohort_sha256)
    require_match(isinstance(record, dict), "w5_recovery_record_object")
    assert isinstance(record, dict)
    if member.kind == "o0":
        validate_o0(member, record)
    elif member.kind == "disposition":
        validate_disposition(name, record, cohort_sha256)
    elif member.kind == "review":
        validate_review(member.index, record, cohort_sha256)
    elif member.kind == "decision":
        validate_decision(record, cohort_sha256)
    elif member.kind == "terminal_disposition":
        validate_terminal_disposition(record, cohort_sha256)
        # The review vocabulary for O6's copies of the review's fields; the ledger requires them equal.
        if (classification := record["classification"]) is not None:
            check_keys(classification, ("floor", "technical"), "w5r_terminal_classification")
            _names(classification["floor"], FLOOR_CONDITIONS, "w5r_terminal_floor")
            _names(classification["technical"], TECHNICAL_CONDITIONS, "w5r_terminal_technical")
        defect_codes(record["defect_codes"], record["branch"])
    elif member.kind == "attempt_2_terminal":
        validate_attempt_2_terminal(record)
    elif member.kind == "attempt_2_review":
        validate_attempt_2_review(record, cohort_sha256)
    elif member.kind == "attempt_2_disposition":
        validate_attempt_2_disposition(record, cohort_sha256)
    elif member.kind == "diagnostic":
        # R5b: the section 5.3 record, bound to this ledger's cohort and to the index its name carries.
        # Record digests are bare hex (section 7.4); the ledger's cohort is the ``sha256:`` scope string.
        validate_diagnostic_record(record)
        require_match("sha256:" + record["cohort_sha256"] == cohort_sha256 and record["index"] == member.index,
                      "w5_recovery_diagnostic_scope")
    else:
        require_match(False, "w5_recovery_record_opaque")
    return member


def parse_record(name: str, raw: bytes, cohort_sha256: str) -> dict[str, Any]:
    """Decode canonical record bytes and validate them against the shape the name selects."""
    require_match(type(raw) is bytes and 0 < len(raw) <= MAX_RECORD_BYTES, "w5_recovery_record_size")
    record = strict_json(raw, maximum_bytes=MAX_RECORD_BYTES)
    require_match(canonical_bytes(record) == raw, "w5_recovery_record_noncanonical")
    validate_record(name, record, cohort_sha256)
    return dict(record)


def encode_record(name: str, record: Mapping[str, Any], cohort_sha256: str) -> bytes:
    """Canonical bytes of a record, validated first."""
    raw = canonical_bytes(dict(record))
    parse_record(name, raw, cohort_sha256)
    return raw
