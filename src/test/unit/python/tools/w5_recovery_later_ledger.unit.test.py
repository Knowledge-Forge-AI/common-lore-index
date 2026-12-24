"""Generated evidence for the section 7.4.1 chain rules of O6, O8 and O9 at write and at load (ADR 0244, R4c)."""

import os
from pathlib import Path
from typing import Any

import pytest

from retrieval_supplement_primitives import canonical_bytes
from w5_generated_recovery_ledger import (
    build_generated_ledgers, complete_generated_attempt_2, extend_generated_ledger, generated_attempt_2_observation,
    generated_diagnostic, write_generated_attempt_2_terminal, write_generated_diagnostic,
)
from w5_recovery_ledger import load_recovery_ledger, write_recovery_record
from w5_recovery_records import (
    ATTEMPT_2_DISPOSITION, ATTEMPT_2_REVIEW, ATTEMPT_2_TERMINAL, DISPOSITION_1, TERMINAL_DISPOSITION,
    attempt_2_label, decision_name, diagnostic_name, o0_name, reservation_slot, review_name, successor_slot,
)

COHORT = "sha256:" + "6" * 64
COMMON = ["host_rank_terminal_unwitnessed", "rank_journal_not_persisted"]
HEAD = {"commit": "c" * 40, "tree": "d" * 40}
COMPARED = ("head", "p_old_verdict", "conditions", "disclosures", "request_caps_passed", "measurement_sha256")


class Ledger:
    """A generated recovery ledger holding the O0 records, disposition-1 and parseable diagnostics on ``HEAD``."""

    def __init__(self, base: Path, diagnostics: int) -> None:
        reservation, self.root = base / "reservation", base / "recovery"
        for root in (reservation, self.root):
            root.mkdir()
            root.chmod(0o700)
        built = build_generated_ledgers(reservation, self.root, cohort_sha256=COHORT)
        self.identity = built.recovery_identity
        for _ in range(diagnostics):
            write_generated_diagnostic(reservation, self.root, reservation_identity=built.reservation_identity,
                                       recovery_identity=self.identity, cohort_sha256=COHORT, head=HEAD)

    @property
    def options(self) -> dict[str, Any]:
        return {"identity": self.identity, "cohort_sha256": COHORT}

    def load(self):
        return load_recovery_ledger(self.root, **self.options)

    def write(self, name: str, record: dict) -> dict[str, str]:
        return {"name": name, "sha256": write_recovery_record(self.root, name, record, **self.options)}

    def place(self, name: str, raw: bytes) -> None:
        fd = os.open(self.root / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, raw)
        os.close(fd)

    def ref(self, name: str) -> dict[str, str]:
        return {"name": name, "sha256": self.load().members[name].sha256}

    def record(self, name: str) -> dict:
        return dict(self.load().members[name].record)

    def diagnostics(self) -> list[dict[str, str]]:
        return [{"name": item.name.name, "sha256": item.sha256} for item in self.load().diagnostics]


@pytest.fixture
def make(tmp_path):
    def factory(diagnostics: int = 0) -> Ledger:
        base = tmp_path.resolve() / f"l{len(list(tmp_path.iterdir()))}"
        base.mkdir()
        return Ledger(base, diagnostics)
    return factory


def review(ledger: Ledger, index: int = 1, branch: str = "e", cause: str = "o0_record_unresolved",
           **changes) -> dict:
    pair = branch in ("a", "b", "c")
    record = {
        "schema": "cloe-w5-heldout-recovery-review-v1", "index": index,
        "disposition_1_sha256": ledger.ref(DISPOSITION_1)["sha256"],
        "diagnostics": ledger.diagnostics()[:2] if pair else [],
        "comparison": dict.fromkeys(COMPARED, True) | {"p_old_clauses": [True] * 10} if pair else None,
        "p_old": {"verdict": "below_floor", "clauses": [i == 3 for i in range(10)]} if pair else None,
        "classification": {"floor": ["F5_multi_entry_file"] if branch in ("b", "c") else [],
                           "technical": ["T3_lexical_scope"] if branch == "c" else []} if pair else None,
        "request_caps_passed": True if pair else None,
        "disclosures": {"gap": 0, "gap_covered": 0, "zero_entry_measured": 0, "zero_entry_unmeasured": 0}
        if pair else None,
        "attributions": [{"subject": 3, "ruling": "T6"}] if branch == "a" else [], "branch": branch,
        "cause": cause if branch == "e" else None,
        "defect_codes": sorted([*COMMON, "R_lexical_entries_exactly_one"]) if branch == "a" else list(COMMON),
        "expected_measurement_sha256": "f" * 64 if pair else None, "head": dict(HEAD) if pair else None,
    }
    return record | changes


def terminal(ledger: Ledger, **changes) -> dict:
    """O6 copying the latest review and citing every present diagnostic, as section 7.4.2 requires."""
    latest = ledger.load().reviews[-1]
    source = latest.record
    record = {
        "schema": "cloe-w5-heldout-attempt-terminal-disposition-v1", "reservation_slot": reservation_slot(COHORT),
        "previous": ledger.ref(DISPOSITION_1), "review": {"name": latest.name.name, "sha256": latest.sha256},
        "diagnostics": ledger.diagnostics(), "branch": source["branch"], "cause": source["cause"],
        "classification": source["classification"], "defect_codes": source["defect_codes"],
        "reviewed_outcome": "incomplete_technical", "exposure": "none",
        "maintainer_decision_sha256": "9" * 64 if source["branch"] == "e" else None,
    }
    return record | changes


def decision(ledger: Ledger, review_name_: str = review_name(1), **changes) -> dict:
    source = ledger.record(review_name_)
    record = {
        "schema": "cloe-w5-heldout-recovery-decision-v1", "index": 1, "reservation_slot": reservation_slot(COHORT),
        "disposition_1_sha256": ledger.ref(DISPOSITION_1)["sha256"], "branch": source["branch"],
        "review": ledger.ref(review_name_), "diagnostics": source["diagnostics"],
        "defect_codes": source["defect_codes"], "floor_conditions": source["classification"]["floor"],
        "expected_measurement_sha256": source["expected_measurement_sha256"], "head": source["head"],
    }
    return record | changes


def attempt_2_review(ledger: Ledger, outcome: str, observed: str | None = None, **changes) -> dict:
    observed = observed or outcome
    members = ledger.load().members
    # An absent attempt 2 terminal is cited by a made-up digest, so the order rules can be shown refusing it.
    placed = members.get(ATTEMPT_2_TERMINAL)
    terminal_ref = {"name": ATTEMPT_2_TERMINAL, "sha256": "5" * 64 if placed is None else placed.sha256}
    manifest = "1" * 64 if placed is None else placed.record["evidence_manifest_sha256"]
    record = {
        "schema": "cloe-w5-heldout-attempt-2-review-v1", "decision": ledger.ref(decision_name(COHORT)),
        "attempt_2_terminal": terminal_ref, "observed_status": observed, "deployment": "D1",
        "evidence_manifest_sha256": manifest, "launcher_export_record_sha256": None, "evidence_checks_passed": True,
        "reviewed_outcome": outcome, "exposure": "ranks_opened" if observed == "ranking_complete" else "none",
        "o0_error_after_decision": False,
    }
    return record | changes


def attempt_2_disposition(ledger: Ledger, o0_error: bool | None = None, **changes) -> dict:
    source = ledger.record(ATTEMPT_2_REVIEW)
    flag = source["o0_error_after_decision"] if o0_error is None else o0_error
    label, w5_outcome, decides = attempt_2_label(source["reviewed_outcome"], flag)
    record = {
        "schema": "cloe-w5-heldout-attempt-2-disposition-v1", "reservation_slot": successor_slot(COHORT),
        "previous": ledger.ref(DISPOSITION_1), "review": ledger.ref(ATTEMPT_2_REVIEW),
        "decision": ledger.ref(decision_name(COHORT)), "head": ledger.record(decision_name(COHORT))["head"],
        "reviewed_outcome": source["reviewed_outcome"], "exposure": source["exposure"], "label": label,
        "w5_outcome": w5_outcome, "maintainer_decides": decides,
    }
    return record | changes


def floor_decision(ledger: Ledger) -> dict:
    """A well-formed branch (b) decision on a ledger whose review reached another branch."""
    return decision(ledger, branch="b", floor_conditions=["F5_multi_entry_file"])


def late_o0(ledger: Ledger) -> dict:
    """A well-formed superseding launcher record, so only the closed-ledger rule can refuse it."""
    original = ledger.ref(o0_name("launcher", COHORT))
    return ledger.record(original["name"]) | {"supersedes_sha256": original["sha256"], "reason": "late"}


def decided(make, branch: str = "a", observation=None) -> Ledger:
    """A ledger holding the decision for ``branch`` and the attempt 2 terminal (R6: a parsed record)."""
    ledger = make(2)
    extend_generated_ledger(ledger.root, branch=branch, **ledger.options)
    write_generated_attempt_2_terminal(ledger.root, observation=observation, **ledger.options)
    return ledger


def refused(code: str, action, *args) -> None:
    with pytest.raises(ValueError, match=code):
        action(*args)


def test_o6_is_written_for_e_at_the_cap_and_at_review_index_3(make):
    capped = make(4)
    capped.write(review_name(1), review(capped, cause="cap_reached"))
    capped.write(TERMINAL_DISPOSITION, terminal(capped))
    assert len(capped.load().members[TERMINAL_DISPOSITION].record["diagnostics"]) == 4
    last = make(0)
    for index in (1, 2):
        last.write(review_name(index), review(last, index, cause="correction_unattributed"))
        refused("w5r_terminal_e_below_cap", last.write, TERMINAL_DISPOSITION, terminal(last))
    last.write(review_name(3), review(last, 3, cause="correction_unattributed"))
    last.write(TERMINAL_DISPOSITION, terminal(last))


@pytest.mark.parametrize("changes,code", [
    ({"branch": "d", "cause": None, "classification": None}, "w5_recovery_terminal_review_mismatch"),
    ({"classification": {"floor": [], "technical": ["T3_lexical_scope"]}}, "w5_recovery_terminal_review_mismatch"),
    ({"defect_codes": sorted([*COMMON, "R_lexical_entries_exactly_one"])}, "w5r_defect_codes_branch"),
    ({"previous": {"name": DISPOSITION_1, "sha256": "0" * 64}}, "w5_recovery_terminal_previous"),
    ({"diagnostics": []}, "w5_recovery_terminal_diagnostics"),
])
def test_o6_copies_the_latest_review_and_every_present_diagnostic(make, changes, code):
    ledger = make(3)
    ledger.write(review_name(1), review(ledger, branch="c"))
    refused(code, ledger.write, TERMINAL_DISPOSITION, terminal(ledger, **changes))
    one = ledger.diagnostics()[:1]
    refused("w5_recovery_terminal_diagnostics", ledger.write, TERMINAL_DISPOSITION, terminal(ledger, diagnostics=one))
    ledger.write(TERMINAL_DISPOSITION, terminal(ledger))


def test_o6_cause_and_review_must_be_the_latest(make):
    ledger = make(0)
    ledger.write(review_name(1), review(ledger, cause="o0_record_unresolved"))
    ledger.write(review_name(2), review(ledger, 2, cause="o0_error_after_disposition_1"))
    refused("w5_recovery_terminal_latest_review", ledger.write, TERMINAL_DISPOSITION,
            terminal(ledger, review=ledger.ref(review_name(1))))
    refused("w5_recovery_terminal_review_mismatch", ledger.write, TERMINAL_DISPOSITION,
            terminal(ledger, cause="cap_reached"))
    ledger.write(TERMINAL_DISPOSITION, terminal(ledger))


def test_one_ending_before_attempt_2(make):
    ledger = decided(make, "b")
    latest = ledger.load().reviews[-1]
    o6 = terminal(ledger, branch="d", cause=None, classification=None,
                  review={"name": latest.name.name, "sha256": latest.sha256})
    refused("w5_recovery_one_ending", ledger.write, TERMINAL_DISPOSITION, o6)
    ledger.place(TERMINAL_DISPOSITION, canonical_bytes(o6))
    refused("w5_recovery_one_ending", ledger.load)


def test_nothing_is_written_after_o6(make):
    ledger = make(2)
    extend_generated_ledger(ledger.root, branch="c", **ledger.options)
    first = ledger.load()
    refused("w5_recovery_closed", ledger.write, review_name(2), review(ledger, 2))
    refused("w5_recovery_closed", ledger.write, decision_name(COHORT), floor_decision(ledger))
    refused("w5_recovery_closed", ledger.write, o0_name("launcher", COHORT, 1), late_o0(ledger))
    assert ledger.load().members.keys() == first.members.keys()


@pytest.mark.parametrize("member", ["review", "diagnostic", "decision"])
def test_a_member_placed_after_o6_is_refused_at_load(make, member):
    ledger = make(2)
    extend_generated_ledger(ledger.root, branch="c", **ledger.options)
    if member == "review":
        ledger.place(review_name(2), canonical_bytes(review(ledger, 2)))
        code = "w5_recovery_terminal_latest_review"
    elif member == "diagnostic":
        ledger.place(diagnostic_name(3, COHORT), canonical_bytes(generated_diagnostic(COHORT, 3, head=HEAD)))
        code = "w5_recovery_terminal_diagnostics"
    else:
        ledger.place(decision_name(COHORT), canonical_bytes(floor_decision(ledger)))
        code = "w5_recovery_one_ending"
    refused(code, ledger.load)


def test_the_decision_head_is_the_latest_reviews_at_write_and_at_load(make):
    ledger = make(2)
    ledger.write(review_name(1), review(ledger, branch="a"))
    other = {"commit": "e" * 40, "tree": "d" * 40}
    refused("w5_recovery_decision_head", ledger.write, decision_name(COHORT), decision(ledger, head=other))
    ledger.place(decision_name(COHORT), canonical_bytes(decision(ledger, head=other)))
    refused("w5_recovery_decision_head", ledger.load)


def test_no_review_after_the_decision_even_when_placed(make):
    ledger = decided(make, "a")
    ledger.place(review_name(2), canonical_bytes(review(ledger, 2, branch="a")))
    refused("w5_recovery_decision_latest_review", ledger.load)


def test_o8_needs_the_decision_and_the_attempt_2_terminal(make):
    ledger = make(2)
    extend_generated_ledger(ledger.root, branch="a", **ledger.options)
    record = attempt_2_review(ledger, "ranking_complete")
    refused("w5_recovery_attempt_2_review_order", ledger.write, ATTEMPT_2_REVIEW, record)
    ledger.place(ATTEMPT_2_REVIEW, canonical_bytes(record))
    refused("w5_recovery_attempt_2_review_order", ledger.load)
    (ledger.root / ATTEMPT_2_REVIEW).unlink()
    write_generated_attempt_2_terminal(ledger.root, **ledger.options)
    stale = {"name": decision_name(COHORT), "sha256": "0" * 64}
    refused("w5_recovery_attempt_2_review_order", ledger.write, ATTEMPT_2_REVIEW,
            attempt_2_review(ledger, "ranking_complete", decision=stale))
    ledger.write(ATTEMPT_2_REVIEW, attempt_2_review(ledger, "ranking_complete"))
    refused("w5_recovery_member_exists", ledger.write, ATTEMPT_2_REVIEW, attempt_2_review(ledger, "inadmissible"))


@pytest.mark.parametrize("branch,outcome", [("a", "inconclusive_floor"), ("b", "ranking_complete")])
def test_an_outcome_kept_against_the_decision_branch_is_refused(make, branch, outcome):
    ledger = decided(make, branch, generated_attempt_2_observation(COHORT, outcome, ("F5_multi_entry_file",)))
    refused("w5_recovery_attempt_2_review_branch", ledger.write, ATTEMPT_2_REVIEW, attempt_2_review(ledger, outcome))
    # Lowered, it is recorded and goes to the maintainer (section 7.4.3).
    ledger.write(ATTEMPT_2_REVIEW, attempt_2_review(ledger, "incomplete_technical", outcome))
    ledger.write(ATTEMPT_2_DISPOSITION, attempt_2_disposition(ledger))
    assert ledger.record(ATTEMPT_2_DISPOSITION)["maintainer_decides"] is True


def test_o9_needs_o8_and_matching_references(make):
    ledger = decided(make, "b")
    placeholder = {"name": ATTEMPT_2_REVIEW, "sha256": "8" * 64}
    record = {
        "schema": "cloe-w5-heldout-attempt-2-disposition-v1", "reservation_slot": successor_slot(COHORT),
        "previous": ledger.ref(DISPOSITION_1), "review": placeholder, "decision": ledger.ref(decision_name(COHORT)),
        "head": ledger.record(decision_name(COHORT))["head"], "reviewed_outcome": "inconclusive_floor",
        "exposure": "none", "label": "attempt 2", "w5_outcome": "inconclusive_floor", "maintainer_decides": False,
    }
    refused("w5_recovery_attempt_2_disposition_order", ledger.write, ATTEMPT_2_DISPOSITION, record)
    ledger.place(ATTEMPT_2_DISPOSITION, canonical_bytes(record))
    refused("w5_recovery_attempt_2_disposition_order", ledger.load)
    (ledger.root / ATTEMPT_2_DISPOSITION).unlink()
    complete_generated_attempt_2(ledger.root, disposition=False, **ledger.options)
    mismatched: list[dict[str, Any]] = [{"previous": {"name": DISPOSITION_1, "sha256": "0" * 64}},
                                        {"review": placeholder},
                                        {"decision": {"name": decision_name(COHORT), "sha256": "0" * 64}}]
    for changes in mismatched:
        refused("w5_recovery_attempt_2_disposition_order", ledger.write, ATTEMPT_2_DISPOSITION,
                attempt_2_disposition(ledger, **changes))


@pytest.mark.parametrize("changes,code", [
    ({"head": {"commit": "0" * 40, "tree": "d" * 40}}, "w5_recovery_attempt_2_disposition_head"),
    ({"reviewed_outcome": "incomplete_technical", "label": "attempt 2", "w5_outcome": None,
      "maintainer_decides": True}, "w5_recovery_attempt_2_disposition_review"),
    ({"exposure": "ranks_opened"}, "w5_recovery_attempt_2_disposition_review"),
    ({"label": None, "w5_outcome": None, "maintainer_decides": True}, "w5_recovery_attempt_2_disposition_label"),
])
def test_o9_follows_o8_and_the_decision(make, changes, code):
    ledger = decided(make, "b")
    complete_generated_attempt_2(ledger.root, disposition=False, **ledger.options)
    refused(code, ledger.write, ATTEMPT_2_DISPOSITION, attempt_2_disposition(ledger, **changes))
    ledger.write(ATTEMPT_2_DISPOSITION, attempt_2_disposition(ledger))
    assert ledger.record(ATTEMPT_2_DISPOSITION)["label"] == "attempt 2"


def test_an_o0_error_after_the_decision_leaves_the_label_to_the_maintainer(make):
    ledger = decided(make, "a")
    ledger.write(ATTEMPT_2_REVIEW, attempt_2_review(ledger, "ranking_complete", o0_error_after_decision=True))
    refused("w5_recovery_attempt_2_disposition_label", ledger.write, ATTEMPT_2_DISPOSITION,
            attempt_2_disposition(ledger, o0_error=False))
    ledger.write(ATTEMPT_2_DISPOSITION, attempt_2_disposition(ledger))
    assert (ledger.record(ATTEMPT_2_DISPOSITION)["label"], ledger.record(ATTEMPT_2_DISPOSITION)["w5_outcome"]) == (
        None, None)


def test_nothing_is_written_after_o9(make):
    ledger = decided(make, "a")
    complete_generated_attempt_2(ledger.root, **ledger.options)
    assert ledger.record(ATTEMPT_2_DISPOSITION)["label"] == "primary"
    refused("w5_recovery_closed", ledger.write, review_name(2), review(ledger, 2))
    refused("w5_recovery_closed", ledger.write, TERMINAL_DISPOSITION,
            terminal(ledger, branch="d", cause=None, classification=None, defect_codes=COMMON))
    refused("w5_recovery_closed", ledger.write, o0_name("launcher", COHORT, 1), late_o0(ledger))
