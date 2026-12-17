"""Generated evidence for the W5 later recovery-record shapes O6, O8 and O9 (ADR 0244, R4c; spec section 7.4)."""

import hashlib
from pathlib import Path
import re

import pytest

from retrieval_supplement_primitives import canonical_bytes, strict_json
from w5_recovery_records import (
    ATTEMPT_1_RECORD, ATTEMPT_2_DISPOSITION, ATTEMPT_2_REVIEW, ATTEMPT_2_TERMINAL, DISPOSITION_1, E_CAUSES,
    EXPOSURE_STATES, OBSERVED_STATUSES, OUTCOME_RULES, REVIEWED_OUTCOMES, TERMINAL_DISPOSITION, attempt_2_label,
    decision_name, diagnostic_name, reservation_slot, review_name, successor_scope, successor_slot,
)
from w5_recovery_review import encode_record, parse_record, validate_record

COHORT = "sha256:" + "5" * 64
COMMON = ["host_rank_terminal_unwitnessed", "rank_journal_not_persisted"]
HEAD = {"commit": "a" * 40, "tree": "b" * 40}
FIRST = {"name": DISPOSITION_1, "sha256": "1" * 64}
DECISION = {"name": decision_name(COHORT), "sha256": "2" * 64}
SPEC = Path(__file__).resolve().parents[5] / "docs/specs/cloe-w5-primary-recovery-v1.md"


def _diagnostics(count: int) -> list[dict]:
    return [{"name": diagnostic_name(n, COHORT), "sha256": f"{n}" * 64} for n in range(1, count + 1)]


def terminal(branch: str = "d", review_index: int = 1, **changes) -> dict:
    record = {
        "schema": "cloe-w5-heldout-attempt-terminal-disposition-v1", "reservation_slot": reservation_slot(COHORT),
        "previous": dict(FIRST), "review": {"name": review_name(review_index), "sha256": "3" * 64},
        "diagnostics": _diagnostics(2), "branch": branch,
        "cause": "o0_error_after_disposition_1" if branch == "e" else None,
        "classification": {"floor": ["F5_multi_entry_file"], "technical": ["T3_lexical_scope"]}
        if branch == "c" else None,
        "defect_codes": list(COMMON), "reviewed_outcome": "incomplete_technical", "exposure": "none",
        "maintainer_decision_sha256": "4" * 64 if branch == "e" else None,
    }
    return record | changes


def attempt_2_review(outcome: str = "ranking_complete", observed: str | None = None, **changes) -> dict:
    record = {
        "schema": "cloe-w5-heldout-attempt-2-review-v1", "decision": dict(DECISION),
        "attempt_2_terminal": {"name": ATTEMPT_2_TERMINAL, "sha256": "5" * 64},
        "observed_status": observed or outcome, "deployment": "D2", "evidence_manifest_sha256": "6" * 64,
        "launcher_export_record_sha256": "7" * 64, "evidence_checks_passed": True, "reviewed_outcome": outcome,
        "exposure": "ranks_produced_unopened" if (observed or outcome) == "ranking_complete" else "none",
        "o0_error_after_decision": False,
    }
    return record | changes


def attempt_2_disposition(outcome: str = "ranking_complete", o0_error: bool = False, **changes) -> dict:
    label, w5_outcome, decides = attempt_2_label(outcome, o0_error)
    record = {
        "schema": "cloe-w5-heldout-attempt-2-disposition-v1", "reservation_slot": successor_slot(COHORT),
        "previous": dict(FIRST), "review": {"name": ATTEMPT_2_REVIEW, "sha256": "8" * 64},
        "decision": dict(DECISION), "head": dict(HEAD), "reviewed_outcome": outcome, "exposure": "none",
        "label": label, "w5_outcome": w5_outcome, "maintainer_decides": decides,
    }
    return record | changes


def _refused(name: str, record: dict, code: str) -> None:
    with pytest.raises(ValueError, match=code):
        validate_record(name, record, COHORT)


def test_successor_slot_follows_the_section_7_3_s1_formula():
    s1 = hashlib.sha256(f"cloe-w5-matched-heldout-v1\nsuccessor-1\n{COHORT}\n".encode()).hexdigest()
    assert successor_scope(COHORT) == s1
    assert successor_slot(COHORT) == f"successor-1-{s1}.json"
    assert decision_name(COHORT) == f"w5r-decision-1-{s1}.json"


def test_the_section_1_json_block_is_attempt_1_record_byte_for_byte():
    text = SPEC.read_text(encoding="utf-8")
    section = text[text.index("\n## 1. Attempt 1 record\n"):text.index("\n## 2. Exposure states\n")]
    blocks = re.findall(r"\n```json\n(.*?)\n```\n", section, flags=re.DOTALL)
    assert len(blocks) == 1
    raw = blocks[0].encode("utf-8")
    assert raw == canonical_bytes(strict_json(raw, maximum_bytes=4096)) == canonical_bytes(ATTEMPT_1_RECORD)
    assert len(raw) == 583
    assert hashlib.sha256(raw).hexdigest() == "d231c73c165808fd4a80237612c5336f30089a8e14ba68c518584edca5b330f6"


@pytest.mark.parametrize("record", [
    terminal("c"), terminal("d"), terminal("d", diagnostics=[]), terminal("d", diagnostics=_diagnostics(4)),
    terminal("e"), terminal("e", cause="cap_reached"), terminal("e", 3, cause="diagnostics_disagree"),
])
def test_terminal_disposition_shapes_round_trip(record):
    raw = encode_record(TERMINAL_DISPOSITION, record, COHORT)
    assert parse_record(TERMINAL_DISPOSITION, raw, COHORT) == record


@pytest.mark.parametrize("cause", [cause for cause in E_CAUSES
                                   if cause not in ("cap_reached", "o0_error_after_disposition_1")])
@pytest.mark.parametrize("review_index", [1, 2])
def test_an_e_ending_below_the_cap_needs_a_terminal_cause(cause, review_index):
    _refused(TERMINAL_DISPOSITION, terminal("e", review_index, cause=cause), "w5r_terminal_e_below_cap")
    validate_record(TERMINAL_DISPOSITION, terminal("e", 3, cause=cause), COHORT)
    for terminal_cause in ("cap_reached", "o0_error_after_disposition_1"):
        validate_record(TERMINAL_DISPOSITION, terminal("e", review_index, cause=terminal_cause), COHORT)


@pytest.mark.parametrize("changes,code", [
    ({"note": 1}, "w5r_terminal:unknown_fields"),
    ({"schema": "cloe-w5-heldout-attempt-disposition-v1"}, "w5r_terminal_schema"),
    ({"reservation_slot": successor_slot(COHORT)}, "w5r_terminal_slot"),
    ({"previous": {"name": review_name(1), "sha256": "1" * 64}}, "w5r_terminal_previous_kind"),
    ({"previous": {"name": DISPOSITION_1, "sha256": "1" * 63}}, "w5r_terminal_previous_sha256"),
    ({"review": dict(DECISION)}, "w5r_terminal_review_kind"),
    ({"diagnostics": _diagnostics(2)[::-1]}, "w5r_terminal_diagnostics_order"),
    ({"diagnostics": _diagnostics(1) * 2}, "w5r_terminal_diagnostics_order"),
    ({"diagnostics": [*_diagnostics(4), _diagnostics(1)[0]]}, "w5r_terminal_diagnostics"),
    ({"diagnostics": [dict(FIRST)]}, "w5r_terminal_diagnostic_kind"),
    ({"branch": "a"}, "w5r_terminal_branch_value"),
    ({"branch": "b"}, "w5r_terminal_branch_value"),
    ({"cause": "cap_reached"}, "w5r_terminal_cause_e_only"),
    ({"reviewed_outcome": "inadmissible"}, "w5r_terminal_reviewed_outcome"),
    ({"exposure": "ranks_opened"}, "w5r_terminal_exposure"),
    ({"maintainer_decision_sha256": "4" * 64}, "w5r_terminal_maintainer_decision"),
    ({"maintainer_decision_sha256": "sha256:" + "4" * 64}, "w5r_terminal_maintainer_decision_sha256"),
    ({"classification": {"floor": [], "technical": [], "x": []}}, "w5r_terminal_classification:unknown_fields"),
    ({"classification": {"floor": []}}, "w5r_terminal_classification:missing_fields"),
    ({"classification": {"floor": ["T3_lexical_scope"], "technical": []}}, "w5r_terminal_floor_names"),
    ({"classification": {"floor": [], "technical": ["F5_multi_entry_file"]}}, "w5r_terminal_technical_names"),
    ({"defect_codes": sorted([*COMMON, "R_lexical_entries_exactly_one"])}, "w5r_defect_codes_branch"),
    ({"defect_codes": COMMON[:1]}, "w5r_defect_codes_common"),
])
def test_terminal_disposition_refusals(changes, code):
    _refused(TERMINAL_DISPOSITION, terminal("d") | changes, code)


def test_the_maintainer_decision_digest_is_set_exactly_for_e():
    _refused(TERMINAL_DISPOSITION, terminal("e", maintainer_decision_sha256=None), "w5r_terminal_maintainer_decision")
    _refused(TERMINAL_DISPOSITION, terminal("c", maintainer_decision_sha256="4" * 64),
             "w5r_terminal_maintainer_decision")
    _refused(TERMINAL_DISPOSITION, terminal("e", cause=None), "w5r_terminal_cause_value")
    _refused(TERMINAL_DISPOSITION, terminal("e", cause="maintainer_preference"), "w5r_terminal_cause_value")


def test_the_outcome_table_covers_exactly_the_five_statuses_and_four_outcomes():
    assert OBSERVED_STATUSES == ("ranking_complete", "inconclusive_floor", "technical_failure", "inadmissible",
                                 "cleanup_unverified")
    assert REVIEWED_OUTCOMES == ("ranking_complete", "inconclusive_floor", "incomplete_technical", "inadmissible")
    assert EXPOSURE_STATES == ("none", "ranks_produced_unopened", "ranks_opened", "scores_exposed")


@pytest.mark.parametrize("observed", OBSERVED_STATUSES)
@pytest.mark.parametrize("outcome", REVIEWED_OUTCOMES)
def test_every_row_of_the_outcome_table(observed, outcome):
    record = attempt_2_review(outcome, observed)
    allowed = {"inadmissible": {"inadmissible"},
               "technical_failure": {"incomplete_technical", "inadmissible"},
               "cleanup_unverified": {"incomplete_technical", "inadmissible"}}.get(
        observed, {observed, "incomplete_technical", "inadmissible"})
    assert set(OUTCOME_RULES[observed]) == allowed
    if outcome in allowed:
        validate_record(ATTEMPT_2_REVIEW, record, COHORT)
    else:
        _refused(ATTEMPT_2_REVIEW, record, "w5r_attempt_2_review_outcome_rule")


def test_kept_outcomes_need_passed_checks_and_a_kept_floor_needs_no_exposure():
    for outcome in ("inconclusive_floor", "ranking_complete"):
        code = "kept_floor" if outcome == "inconclusive_floor" else "kept_ranking"
        _refused(ATTEMPT_2_REVIEW, attempt_2_review(outcome, evidence_checks_passed=False), code)
        validate_record(ATTEMPT_2_REVIEW, attempt_2_review("incomplete_technical", outcome,
                                                           evidence_checks_passed=False), COHORT)
    for exposure in EXPOSURE_STATES[1:]:
        _refused(ATTEMPT_2_REVIEW, attempt_2_review("inconclusive_floor", exposure=exposure), "kept_floor")
        # The higher state is still recorded when the floor is lowered (section 7.4.3).
        validate_record(ATTEMPT_2_REVIEW, attempt_2_review("inadmissible", "inconclusive_floor", exposure=exposure),
                        COHORT)


@pytest.mark.parametrize("outcome", ["ranking_complete", "incomplete_technical", "inadmissible"])
def test_an_observed_complete_ranking_always_records_ranks(outcome):
    _refused(ATTEMPT_2_REVIEW, attempt_2_review(outcome, "ranking_complete", exposure="none"),
             "w5r_attempt_2_review_exposure_rule")
    for exposure in EXPOSURE_STATES[1:]:
        validate_record(ATTEMPT_2_REVIEW, attempt_2_review(outcome, "ranking_complete", exposure=exposure), COHORT)


@pytest.mark.parametrize("changes,code", [
    ({"extra": 1}, "w5r_attempt_2_review:unknown_fields"),
    ({"schema": "cloe-w5-heldout-recovery-review-v1"}, "w5r_attempt_2_review_schema"),
    ({"decision": {"name": review_name(1), "sha256": "2" * 64}}, "w5r_attempt_2_review_decision_kind"),
    ({"attempt_2_terminal": dict(FIRST)}, "w5r_attempt_2_review_terminal_kind"),
    ({"observed_status": "complete"}, "w5r_attempt_2_review_observed_value"),
    ({"deployment": "D3"}, "w5r_attempt_2_review_deployment_value"),
    ({"evidence_manifest_sha256": None}, "w5r_attempt_2_review_evidence_manifest_sha256"),
    ({"launcher_export_record_sha256": None}, "w5r_attempt_2_review_launcher_export"),
    ({"deployment": "D1"}, "w5r_attempt_2_review_launcher_export"),
    ({"launcher_export_record_sha256": "F" * 64}, "w5r_attempt_2_review_launcher_export_sha256"),
    ({"evidence_checks_passed": 1}, "w5r_attempt_2_review_evidence_checks_boolean"),
    ({"reviewed_outcome": "w5_outcome"}, "w5r_attempt_2_review_outcome_value"),
    ({"exposure": "opened"}, "w5r_attempt_2_review_exposure_value"),
    ({"o0_error_after_decision": None}, "w5r_attempt_2_review_o0_error_boolean"),
])
def test_attempt_2_review_refusals(changes, code):
    _refused(ATTEMPT_2_REVIEW, attempt_2_review(**changes), code)


def test_d1_records_no_launcher_export():
    validate_record(ATTEMPT_2_REVIEW, attempt_2_review(deployment="D1", launcher_export_record_sha256=None), COHORT)


@pytest.mark.parametrize("outcome,o0_error,expected", [
    ("ranking_complete", True, (None, None, True)),
    ("inconclusive_floor", True, (None, None, True)),
    ("ranking_complete", False, ("primary", "attempt_2_graded_outcome", False)),
    ("inconclusive_floor", False, ("attempt 2", "inconclusive_floor", False)),
    ("incomplete_technical", False, ("attempt 2", None, True)),
    ("inadmissible", False, ("attempt 2", None, True)),
    ("inadmissible", True, (None, None, True)),
])
def test_each_label_rule_in_order(outcome, o0_error, expected):
    assert attempt_2_label(outcome, o0_error) == expected
    record = attempt_2_disposition(outcome, o0_error)
    assert parse_record(ATTEMPT_2_DISPOSITION, encode_record(ATTEMPT_2_DISPOSITION, record, COHORT), COHORT) == record


@pytest.mark.parametrize("outcome", REVIEWED_OUTCOMES)
def test_a_label_that_no_rule_gives_is_refused(outcome):
    given = {attempt_2_label(outcome, False), attempt_2_label(outcome, True)}
    for labels in ((None, None, True), ("primary", "attempt_2_graded_outcome", False),
                   ("attempt 2", "inconclusive_floor", False), ("attempt 2", None, True), ("attempt 2", None, False),
                   (None, None, False), ("primary", None, True), ("attempt 1", None, True)):
        record = attempt_2_disposition(outcome, label=labels[0], w5_outcome=labels[1], maintainer_decides=labels[2])
        if labels in given:
            validate_record(ATTEMPT_2_DISPOSITION, record, COHORT)
        else:
            _refused(ATTEMPT_2_DISPOSITION, record, "w5r_attempt_2_disposition_label")


@pytest.mark.parametrize("changes,code", [
    ({"extra": 1}, "w5r_attempt_2_disposition:unknown_fields"),
    ({"schema": "cloe-w5-heldout-attempt-disposition-v1"}, "w5r_attempt_2_disposition_schema"),
    ({"reservation_slot": reservation_slot(COHORT)}, "w5r_attempt_2_disposition_slot"),
    ({"previous": {"name": TERMINAL_DISPOSITION, "sha256": "1" * 64}}, "w5r_attempt_2_disposition_previous_kind"),
    ({"review": {"name": review_name(1), "sha256": "8" * 64}}, "w5r_attempt_2_disposition_review_kind"),
    ({"decision": {"name": ATTEMPT_2_REVIEW, "sha256": "2" * 64}}, "w5r_attempt_2_disposition_decision_kind"),
    ({"head": None}, "w5r_attempt_2_disposition_head:object_required"),
    ({"head": {"commit": "a" * 40, "tree": "b" * 39}}, "w5r_attempt_2_disposition_head_tree_git_id"),
    ({"reviewed_outcome": "complete"}, "w5r_attempt_2_disposition_outcome_value"),
    ({"exposure": "opened"}, "w5r_attempt_2_disposition_exposure_value"),
    ({"maintainer_decides": 0}, "w5r_attempt_2_disposition_maintainer_decides_boolean"),
    ({"label": "Primary"}, "w5r_attempt_2_disposition_label"),
    ({"w5_outcome": "ranking_complete"}, "w5r_attempt_2_disposition_label"),
])
def test_attempt_2_disposition_refusals(changes, code):
    _refused(ATTEMPT_2_DISPOSITION, attempt_2_disposition(**changes), code)
