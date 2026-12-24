"""The attempt 2 terminal record and the O8 checks against it (W5 recovery spec 3.4, 7.4.3, 7.4.5; R6 rulings).

Ruling H6 (the complete terminal is written at the grade approval), H3 (every other status, including an attempt with
no witness), H4 (no manifest refuses O8) and F7 (written once, never rewritten). Generated ledgers, written through the
validating writer; no Docker.
"""

from dataclasses import replace
import os
from pathlib import Path
from typing import Any

import pytest

from retrieval_supplement_primitives import canonical_bytes
from w5_generated_recovery_ledger import (
    build_generated_ledgers, complete_generated_attempt_2, extend_generated_ledger, generated_attempt_2_observation,
    generated_attempt_2_terminal, write_generated_attempt_2_terminal, write_generated_diagnostic,
)
from w5_recovery_attempt_2_terminal import (
    ATTEMPT_2_TERMINAL_FIELDS, ATTEMPT_2_TERMINAL_SCHEMA, attempt_2_terminal_record, review_terminal_rules,
    validate_attempt_2_terminal,
)
from w5_recovery_ledger import load_recovery_ledger, write_recovery_record
from w5_recovery_records import (
    ATTEMPT_2_DISPOSITION, ATTEMPT_2_REVIEW, ATTEMPT_2_REVIEW_SCHEMA, ATTEMPT_2_TERMINAL, decision_name,
)

COHORT = "sha256:" + "5" * 64
NO_WITNESS = replace(generated_attempt_2_observation(COHORT, "technical_failure"), planned_slots=None,
                     ranked_slots=None, refused_slots=None, technical_conditions=(), journal_sha256=None,
                     refusal="w5_rank_terminal_commitment", exposure="ranks_produced_unopened")
NO_MANIFEST = replace(NO_WITNESS, terminal_sha256=None, evidence_manifest_sha256=None,
                      exposure="ranks_produced_unopened", refusal="w5_rank_evidence_member_mode")


class Ledger:
    def __init__(self, base: Path, branch: str | None = "a") -> None:
        reservation, self.root = base / "reservation", base / "recovery"
        for root in (reservation, self.root):
            root.mkdir(mode=0o700, parents=True)
        built = build_generated_ledgers(reservation, self.root, cohort_sha256=COHORT)
        self.options: dict[str, Any] = {"identity": built.recovery_identity, "cohort_sha256": COHORT}
        for _ in range(2):
            write_generated_diagnostic(reservation, self.root, reservation_identity=built.reservation_identity,
                                       recovery_identity=built.recovery_identity, cohort_sha256=COHORT)
        if branch is not None:
            extend_generated_ledger(self.root, branch=branch, **self.options)

    def load(self):
        return load_recovery_ledger(self.root, **self.options)

    def terminal(self, observation=None, status=None) -> str:
        return write_generated_attempt_2_terminal(self.root, observation=observation, status=status, **self.options)

    def review(self, **changes) -> dict:
        ledger = self.load()
        terminal, decision = ledger.member(ATTEMPT_2_TERMINAL), ledger.decision
        observed = terminal.record["observed_status"]
        outcome = observed if observed in ("ranking_complete", "inconclusive_floor") else "incomplete_technical"
        return {
            "schema": ATTEMPT_2_REVIEW_SCHEMA, "decision": {"name": decision.name.name, "sha256": decision.sha256},
            "attempt_2_terminal": {"name": ATTEMPT_2_TERMINAL, "sha256": terminal.sha256}, "observed_status": observed,
            "deployment": "D1", "evidence_manifest_sha256": terminal.record["evidence_manifest_sha256"] or "1" * 64,
            "launcher_export_record_sha256": None, "evidence_checks_passed": True, "reviewed_outcome": outcome,
            "exposure": terminal.record["exposure"], "o0_error_after_decision": False,
        } | changes

    def write(self, name: str, record: dict) -> str:
        return write_recovery_record(self.root, name, record, **self.options)


@pytest.mark.parametrize("status", ["ranking_complete", "inconclusive_floor", "technical_failure", "inadmissible",
                                    "cleanup_unverified"])
def test_every_status_has_a_terminal_and_only_a_complete_one_is_written_at_the_grade_approval(status):
    observation = generated_attempt_2_observation(COHORT, status, ("F5_multi_entry_file",))
    record = generated_attempt_2_terminal(COHORT, observation)
    assert tuple(sorted(record)) == tuple(sorted(ATTEMPT_2_TERMINAL_FIELDS)) and len(ATTEMPT_2_TERMINAL_FIELDS) == 16
    assert record["schema"] == ATTEMPT_2_TERMINAL_SCHEMA
    assert record["written_at"] == ("grade_approval" if status == "ranking_complete" else "after_teardown")
    other = "after_teardown" if status == "ranking_complete" else "grade_approval"
    with pytest.raises(ValueError, match="w5r_attempt_2_terminal_written_at"):
        validate_attempt_2_terminal(record | {"written_at": other})
    assert b"/" not in canonical_bytes(record)


@pytest.mark.parametrize("changes", [
    {"ranked_slots": 72, "refused_slots": 0}, {"journal_sha256": None}, {"refusal": "w5_rank_terminal_copied"},
    {"technical_conditions": ["T4_zero_token_record"]}, {"measurement_sha256": "4" * 64}, {"exposure": "none"},
])
def test_a_complete_terminal_has_exactly_the_witnessed_values(changes):
    record = generated_attempt_2_terminal(COHORT, generated_attempt_2_observation(COHORT, "ranking_complete"))
    with pytest.raises(ValueError, match="w5"):
        validate_attempt_2_terminal(record | changes)
    with pytest.raises(ValueError, match="w5r_attempt_2_terminal"):
        validate_attempt_2_terminal(record | {"extra": 1})
    with pytest.raises(ValueError):
        attempt_2_terminal_record(NO_WITNESS, rank_observation_sha256="6" * 64, written_at="grade_approval")


def test_the_terminal_needs_the_decision_and_is_written_once(tmp_path):
    undecided = Ledger(tmp_path / "undecided", branch=None)
    with pytest.raises(ValueError, match="w5_generated_attempt_2_decision_missing"):
        undecided.terminal()
    with pytest.raises(ValueError, match="w5_recovery_attempt_2_without_decision"):
        undecided.write(ATTEMPT_2_TERMINAL, generated_attempt_2_terminal(COHORT, NO_WITNESS))
    closed = Ledger(tmp_path / "closed", branch="c")
    with pytest.raises(ValueError, match="w5_recovery"):
        closed.write(ATTEMPT_2_TERMINAL, generated_attempt_2_terminal(COHORT, NO_WITNESS))
    ledger = Ledger(tmp_path / "decided")
    ledger.terminal(NO_WITNESS)
    with pytest.raises(ValueError, match="w5_recovery_member_exists"):
        ledger.terminal()
    complete_generated_attempt_2(ledger.root, **ledger.options)
    assert set(ledger.load().members) >= {ATTEMPT_2_TERMINAL, ATTEMPT_2_REVIEW, ATTEMPT_2_DISPOSITION}


def test_the_loader_parses_the_terminal(tmp_path):
    ledger = Ledger(tmp_path)
    raw = canonical_bytes(generated_attempt_2_terminal(COHORT, NO_WITNESS) | {"exposure": "scores_exposed"})
    fd = os.open(ledger.root / ATTEMPT_2_TERMINAL, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.write(fd, raw)
    os.close(fd)
    with pytest.raises(ValueError, match="w5_rank_terminal_observation"):
        ledger.load()


@pytest.mark.parametrize("changes,code", [
    ({"observed_status": "inadmissible", "reviewed_outcome": "inadmissible"}, "w5_recovery_attempt_2_review_status"),
    ({"evidence_manifest_sha256": "9" * 64}, "w5_recovery_attempt_2_review_manifest"),
])
def test_o8_must_match_the_terminal(tmp_path, changes, code):
    ledger = Ledger(tmp_path)
    ledger.terminal(NO_WITNESS)
    with pytest.raises(ValueError, match=code):
        ledger.write(ATTEMPT_2_REVIEW, ledger.review(**changes))
    ledger.write(ATTEMPT_2_REVIEW, ledger.review())


def test_o8_exposure_is_at_least_the_terminals(tmp_path):
    ledger = Ledger(tmp_path)
    ledger.terminal(NO_WITNESS)
    assert ledger.load().member(ATTEMPT_2_TERMINAL).record["exposure"] == "ranks_produced_unopened"
    with pytest.raises(ValueError, match="w5_recovery_attempt_2_review_exposure"):
        ledger.write(ATTEMPT_2_REVIEW, ledger.review(exposure="none"))
    ledger.write(ATTEMPT_2_REVIEW, ledger.review(exposure="ranks_opened"))


def test_a_terminal_without_a_manifest_refuses_o8_and_leaves_the_maintainer_the_decision(tmp_path):
    """Ruling H4: O8's shape is unchanged; the attempt goes to the maintainer outside this ledger's records."""
    ledger = Ledger(tmp_path)
    ledger.terminal(NO_MANIFEST)
    with pytest.raises(ValueError, match="w5_recovery_attempt_2_review_manifest_absent"):
        ledger.write(ATTEMPT_2_REVIEW, ledger.review())
    assert ATTEMPT_2_REVIEW not in ledger.load().members


def test_a_kept_floor_names_the_decisions_conditions_and_rests_on_a_journal(tmp_path):
    ledger = Ledger(tmp_path / "names", branch="b")
    other = generated_attempt_2_observation(COHORT, "inconclusive_floor", ("F8_partial_generation",))
    ledger.terminal(other)
    with pytest.raises(ValueError, match="w5_recovery_attempt_2_review_floor_names"):
        ledger.write(ATTEMPT_2_REVIEW, ledger.review())
    ledger.write(ATTEMPT_2_REVIEW, ledger.review(reviewed_outcome="incomplete_technical"))
    # A valid terminal that keeps an outcome always names a journal (J6 and the complete values), so the journal rule
    # is checked on the rule function itself.
    terminal = generated_attempt_2_terminal(COHORT, generated_attempt_2_observation(COHORT, "ranking_complete"))
    review = {"observed_status": "ranking_complete", "evidence_manifest_sha256": terminal["evidence_manifest_sha256"],
              "exposure": "ranks_produced_unopened", "reviewed_outcome": "ranking_complete"}
    review_terminal_rules(terminal, review, {"floor_conditions": []})
    with pytest.raises(ValueError, match="w5_recovery_attempt_2_review_journal"):
        review_terminal_rules(terminal | {"journal_sha256": None}, review, {"floor_conditions": []})


@pytest.mark.parametrize("branch,status,label,decides", [
    ("a", "ranking_complete", "primary", False), ("b", "inconclusive_floor", "attempt 2", False),
    ("a", "technical_failure", "attempt 2", True), ("b", "cleanup_unverified", "attempt 2", True),
])
def test_o9_takes_its_label_from_o8_on_the_terminal(tmp_path, branch, status, label, decides):
    ledger = Ledger(tmp_path, branch=branch)
    ledger.terminal(status=status)
    complete_generated_attempt_2(ledger.root, **ledger.options)
    disposition = ledger.load().member(ATTEMPT_2_DISPOSITION).record
    assert (disposition["label"], disposition["maintainer_decides"]) == (label, decides)
    assert ledger.load().decision.name.name == decision_name(COHORT)
