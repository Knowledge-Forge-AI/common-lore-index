"""Generated evidence for the W5 recovery review and decision shapes and branch rules (ADR 0244, R4b and R4c)."""

from typing import Any

import pytest

from retrieval_w5_matched_floor import FLOOR_CONDITIONS, TECHNICAL_CONDITIONS
from w5_recovery_records import E_CAUSES, decision_name, diagnostic_name, reservation_slot, review_name
from w5_recovery_review import (
    COMMON_DEFECT_CODES, FLOOR_CLAUSE, RULINGS, validate_decision, validate_record, validate_review,
)

COHORT = "sha256:" + "e" * 64
D = "d" * 64
COMMON = list(COMMON_DEFECT_CODES)
DIAGNOSTICS = [{"name": diagnostic_name(1, COHORT), "sha256": "1" * 64},
               {"name": diagnostic_name(2, COHORT), "sha256": "2" * 64}]
AGREE = {"head": True, "p_old_verdict": True, "p_old_clauses": [True] * 10, "conditions": True, "disclosures": True,
         "request_caps_passed": True, "measurement_sha256": True}
DISCLOSURES = {"gap": 2, "gap_covered": 1, "zero_entry_measured": 3, "zero_entry_unmeasured": 0}
HEAD = {"commit": "a" * 40, "tree": "b" * 40}


def _clauses(*indices: int) -> list[bool]:
    return [index in indices for index in range(10)]


def review(branch: str = "a", **changes) -> dict:
    """A review that reaches ``branch``: (a) a misfired at-most-one clause, (b) F5, (c) T3, (d), (e) cap."""
    floor = {"b": ["F5_multi_entry_file"]}.get(branch, [])
    technical = ["T3_lexical_scope"] if branch == "c" else []
    record: dict[str, Any] = {
        "schema": "cloe-w5-heldout-recovery-review-v1", "index": 1, "disposition_1_sha256": D,
        "diagnostics": list(DIAGNOSTICS), "comparison": dict(AGREE),
        "p_old": {"verdict": "below_floor", "clauses": _clauses(3)},
        "classification": {"floor": floor, "technical": technical}, "request_caps_passed": True,
        "disclosures": dict(DISCLOSURES),
        "attributions": [{"subject": 3, "ruling": "T6"}, {"subject": 3, "ruling": "at_most_one"}]
        if branch == "a" else [],
        "branch": branch, "cause": "cap_reached" if branch == "e" else None,
        "defect_codes": sorted([*COMMON, "R_lexical_entries_exactly_one"]) if branch == "a" else list(COMMON),
        "expected_measurement_sha256": "f" * 64,
    }
    record.update(changes)
    # Section 7.1 (R4c): H is recorded exactly when the comparison is present with a true head flag.
    if "head" not in changes:
        comparison = record["comparison"]
        record["head"] = dict(HEAD) if comparison is not None and comparison["head"] is True else None
    return record


def decision(branch: str = "a", **changes) -> dict:
    record = {
        "schema": "cloe-w5-heldout-recovery-decision-v1", "index": 1, "reservation_slot": reservation_slot(COHORT),
        "disposition_1_sha256": D, "branch": branch, "review": {"name": review_name(2), "sha256": D},
        "diagnostics": list(DIAGNOSTICS),
        "defect_codes": sorted([*COMMON, "R_lexical_entries_exactly_one"]) if branch == "a" else list(COMMON),
        "floor_conditions": ["F5_multi_entry_file"] if branch == "b" else [],
        "expected_measurement_sha256": "f" * 64, "head": {"commit": "a" * 40, "tree": "b" * 40},
    }
    record.update(changes)
    return record


def _refused_review(record: dict, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        validate_review(record["index"], record, COHORT)


@pytest.mark.parametrize("branch", ["a", "b", "c", "d", "e"])
def test_each_branch_is_accepted_at_its_exact_shape(branch):
    validate_record(review_name(1), review(branch), COHORT)


def test_review_index_schema_and_key_set():
    with pytest.raises(ValueError, match="w5r_review_index"):
        validate_review(1, {**review(), "index": 2}, COHORT)
    with pytest.raises(ValueError, match="w5r_review_index"):
        validate_record(review_name(2), review(), COHORT)
    _refused_review({**review(), "schema": "x"}, "review_schema")
    _refused_review({**review(), "verdict": "a"}, "unknown_fields")
    record = review()
    del record["disclosures"]
    _refused_review(record, "missing_fields")


def test_the_closed_e_cause_set():
    assert E_CAUSES == (
        "fewer_than_two_complete_diagnostics", "diagnostics_disagree", "attempt_1_not_reproduced",
        "o0_record_unresolved", "cap_reached", "reviewed_floor_clause_failed", "correction_unattributed",
        "o0_error_after_disposition_1",
    )
    for cause in ("o0_record_unresolved", "cap_reached", "reviewed_floor_clause_failed",
                  "correction_unattributed", "o0_error_after_disposition_1"):
        validate_review(1, review("e", cause=cause), COHORT)
    _refused_review(review("e", cause="maintainer_preference"), "w5r_review_cause_value")
    _refused_review(review("e", cause=None), "w5r_review_cause_value")
    _refused_review(review("c", cause="cap_reached"), "cause_e_only")


def test_e_causes_rest_on_the_evidence_they_name():
    one = review("e", cause="fewer_than_two_complete_diagnostics", diagnostics=DIAGNOSTICS[:1], comparison=None)
    validate_review(1, one, COHORT)
    _refused_review(review("e", cause="fewer_than_two_complete_diagnostics"), "cause_evidence")
    disagree = review("e", cause="diagnostics_disagree", comparison={**AGREE, "p_old_clauses": _clauses(0)})
    validate_review(1, disagree, COHORT)
    _refused_review(review("e", cause="diagnostics_disagree"), "cause_evidence")
    _refused_review(review("e", cause="attempt_1_not_reproduced"), "cause_evidence")
    for changes in ({"p_old": {"verdict": "ready", "clauses": _clauses()}}, {"request_caps_passed": False},
                    {"classification": {"floor": ["F7_combined_records"], "technical": []}}):
        validate_review(1, review("e", cause="attempt_1_not_reproduced", **changes), COHORT)


@pytest.mark.parametrize("branch", ["a", "b", "c"])
@pytest.mark.parametrize("changes", [
    {"diagnostics": DIAGNOSTICS[:1], "comparison": None},
    {"comparison": None},
    {"comparison": {**AGREE, "measurement_sha256": False}},
    {"comparison": {**AGREE, "head": False}},
    {"comparison": {**AGREE, "p_old_clauses": _clauses(1, 2, 3, 4, 5, 6, 7, 8, 9)}},
    {"p_old": None},
    {"classification": None},
    {"request_caps_passed": None},
    {"disclosures": None},
])
def test_branches_a_b_c_need_two_agreeing_complete_diagnostics(branch, changes):
    _refused_review(review(branch, **changes), "branch_evidence")


@pytest.mark.parametrize("branch", ["a", "b"])
@pytest.mark.parametrize("changes", [
    {"p_old": {"verdict": "ready", "clauses": _clauses()}},
    {"p_old": {"verdict": "technical_failure", "clauses": None}},
    {"request_caps_passed": False},
    {"expected_measurement_sha256": None},
])
def test_successor_branches_need_attempt_1_to_reproduce(branch, changes):
    _refused_review(review(branch, **changes), "branch_reproduces")


def test_branch_a_needs_an_empty_c_an_r_code_and_an_attribution():
    _refused_review(review("a", classification={"floor": ["F1_eligible_files"], "technical": []}), "branch_a_floor")
    _refused_review(review("a", classification={"floor": [], "technical": ["T4_zero_token_record"]}),
                    "branch_reproduces")
    _refused_review(review("a", defect_codes=COMMON), "defect_codes_branch")
    _refused_review(review("a", attributions=[]), "branch_a_attribution")


def test_branch_b_rests_on_failing_43d6659c_clauses_and_never_on_f6_or_f7():
    for name in ("F6_document_records", "F7_combined_records"):
        clause = FLOOR_CLAUSE[name]
        _refused_review(review("b", p_old={"verdict": "below_floor", "clauses": _clauses(3, clause)},
                               classification={"floor": sorted(["F5_multi_entry_file", name]), "technical": []}),
                        "branch_b_floor")
    _refused_review(review("b", classification={"floor": [], "technical": []}), "branch_b_floor")
    _refused_review(review("b", classification={"floor": ["F1_eligible_files"], "technical": []}), "branch_b_clause")
    validate_review(1, review("b", p_old={"verdict": "below_floor", "clauses": _clauses(0, 3)},
                              classification={"floor": ["F1_eligible_files", "F5_multi_entry_file"],
                                              "technical": []}), COHORT)
    _refused_review(review("b", defect_codes=sorted([*COMMON, "R_x"])), "defect_codes_branch")
    assert set(FLOOR_CLAUSE) == set(FLOOR_CONDITIONS)


def test_branch_c_needs_a_t_name_and_takes_any_p_old():
    _refused_review(review("c", classification={"floor": ["F5_multi_entry_file"], "technical": []}),
                    "branch_c_technical")
    validate_review(1, review("c", p_old={"verdict": "technical_failure", "clauses": None},
                              comparison={**AGREE, "p_old_clauses": None},
                              classification={"floor": ["F5_multi_entry_file"], "technical": ["T0_census_shape"]},
                              expected_measurement_sha256=None), COHORT)


@pytest.mark.parametrize("changes,code", [
    ({"p_old": {"verdict": "below_floor", "clauses": _clauses()}}, "verdict_clauses"),
    ({"p_old": {"verdict": "ready", "clauses": _clauses(1)}}, "verdict_clauses"),
    ({"p_old": {"verdict": "below_floor", "clauses": None}}, "p_old_clauses"),
    ({"p_old": {"verdict": "below_floor", "clauses": [1] * 10}}, "p_old_clauses"),
    ({"p_old": {"verdict": "inadmissible", "clauses": None}}, "verdict_value"),
    ({"classification": {"floor": ["T3_lexical_scope"], "technical": []}}, "floor_names"),
    ({"classification": {"floor": [], "technical": ["T10_measurement_drift"]}}, "technical_names"),
    ({"classification": {"floor": [], "technical": ["T6_zero_entry_projection_gap"]}}, "technical_names"),
    ({"classification": {"floor": [], "technical": ["T3_lexical_scope", "T1_native_binding_missing"]}},
     "technical_names"),
    ({"disclosures": {**DISCLOSURES, "gap_covered": 3}}, "gap_covered"),
    ({"disclosures": {**DISCLOSURES, "gap": -1}}, "gap_count"),
    ({"request_caps_passed": 1}, "request_caps"),
    ({"comparison": {**AGREE, "conditions": 1}}, "comparison_conditions"),
    ({"diagnostics": [DIAGNOSTICS[1], DIAGNOSTICS[0]]}, "diagnostics_order"),
    ({"diagnostics": [*DIAGNOSTICS, DIAGNOSTICS[0]]}, "w5r_diagnostics"),
    ({"diagnostics": [{"name": review_name(1), "sha256": D}]}, "diagnostics_kind"),
    ({"diagnostics": DIAGNOSTICS[:1]}, "w5r_review_comparison"),
    ({"defect_codes": ["host_rank_terminal_unwitnessed"]}, "defect_codes_common"),
    ({"defect_codes": sorted([*COMMON, "R_Bad"])}, "defect_codes_rule"),
    ({"defect_codes": sorted([*COMMON, "other"])}, "defect_codes_rule"),
    ({"defect_codes": list(reversed(COMMON))}, "w5r_defect_codes"),
    ({"expected_measurement_sha256": "sha256:" + "f" * 64}, "expected_measurement_sha256"),
])
def test_review_field_refusals(changes, code):
    _refused_review(review("d", **changes), code)


def test_attribution_subjects_are_closed_values():
    for subject in (0, 9, "F2_binding_spread", "T7_fusion_component_unready"):
        validate_review(1, review("d", attributions=[{"subject": subject, "ruling": "binding_spread"}]), COHORT)
    for subject in (10, -1, True, "src/a.py", "zero-entry file"):
        _refused_review(review("d", attributions=[{"subject": subject, "ruling": "T6"}]), "attribution_subject")
    _refused_review(review("d", attributions=[{"subject": 1, "ruling": "maintainer"}]), "attribution_ruling")
    assert RULINGS == ("at_most_one", "T6", "B1", "binding_spread", "partial_generation", "invariants")


@pytest.mark.parametrize("branch", ["a", "b"])
def test_decision_shapes(branch):
    validate_record(decision_name(COHORT), decision(branch), COHORT)


@pytest.mark.parametrize("changes,code", [
    ({"index": 2}, "decision_index"),
    ({"branch": "c"}, "decision_branch_value"),
    ({"reservation_slot": "successor-1.json"}, "decision_slot"),
    ({"review": {"name": DIAGNOSTICS[0]["name"], "sha256": D}}, "decision_review"),
    ({"diagnostics": DIAGNOSTICS[:1]}, "w5r_diagnostics"),
    ({"defect_codes": COMMON}, "defect_codes_branch"),
    ({"floor_conditions": ["F1_eligible_files"]}, "branch_a_floor"),
    ({"expected_measurement_sha256": None}, "expected_measurement_sha256"),
    ({"head": {"commit": "a" * 40}}, "missing_fields"),
    ({"head": {"commit": "A" * 40, "tree": "b" * 40}}, "head_commit_git_id"),
    ({"head": {"commit": "a" * 40, "tree": "b" * 64}}, "head_tree_git_id"),
    ({"successor_slot": "x"}, "unknown_fields"),
])
def test_decision_refusals(changes, code):
    with pytest.raises(ValueError, match=code):
        validate_decision({**decision("a"), **changes}, COHORT)


def test_decision_branch_b_floor_names():
    with pytest.raises(ValueError, match="branch_b_floor"):
        validate_decision(decision("b", floor_conditions=[]), COHORT)
    with pytest.raises(ValueError, match="branch_b_floor"):
        validate_decision(decision("b", floor_conditions=["F6_document_records"]), COHORT)
    assert "T3_lexical_scope" in TECHNICAL_CONDITIONS


def test_a_false_head_flag_is_fewer_than_two_complete_diagnostics_never_a_disagreement():
    """Replaces R4b's pinned case: a pair on different H does not count (section 7.1, corrected by R0C)."""
    different = {**AGREE, "head": False}
    validate_review(1, review("e", cause="fewer_than_two_complete_diagnostics", comparison=different), COHORT)
    _refused_review(review("e", cause="diagnostics_disagree", comparison=different), "cause_evidence")
    # The flag alone never makes a disagreement: some other compared field must differ, on the same H.
    _refused_review(review("e", cause="diagnostics_disagree", comparison=dict(AGREE)), "cause_evidence")
    validate_review(1, review("e", cause="diagnostics_disagree", comparison={**AGREE, "conditions": False}), COHORT)
    # Two cited diagnostics with no comparison, or a true flag, are not fewer than two complete diagnostics.
    for comparison in (None, dict(AGREE), {**AGREE, "conditions": False}):
        _refused_review(review("e", cause="fewer_than_two_complete_diagnostics", comparison=comparison),
                        "cause_evidence")


@pytest.mark.parametrize("changes,code", [
    ({"head": None}, "w5r_review_head_missing"),
    ({"comparison": {**AGREE, "head": False}, "head": dict(HEAD)}, "w5r_review_head_unexpected"),
    ({"comparison": {**AGREE, "head": False, "conditions": False}, "head": dict(HEAD)}, "w5r_review_head_unexpected"),
    ({"diagnostics": DIAGNOSTICS[:1], "comparison": None, "head": dict(HEAD)}, "w5r_review_head_unexpected"),
    ({"head": {"commit": "a" * 40}}, "w5r_review_head:missing_fields"),
    ({"head": {"commit": "a" * 40, "tree": "B" * 40}}, "w5r_review_head_tree_git_id"),
    ({"head": {"commit": "a" * 64, "tree": "b" * 40}}, "w5r_review_head_commit_git_id"),
    ({"head": "a" * 40}, "w5r_review_head:object_required"),
])
def test_review_head_is_h_exactly_when_the_pair_ran_on_the_same_h(changes, code):
    _refused_review(review("d", **changes), code)


def test_review_head_follows_the_comparison_on_every_branch():
    for branch in ("a", "b", "c", "d", "e"):
        assert review(branch)["head"] == HEAD
        validate_review(1, review(branch), COHORT)
    for comparison in (None, {**AGREE, "head": False}):
        record = review("d", comparison=comparison)
        assert record["head"] is None
        validate_review(1, record, COHORT)
    _refused_review({k: v for k, v in review("d").items() if k != "head"}, "missing_fields")
