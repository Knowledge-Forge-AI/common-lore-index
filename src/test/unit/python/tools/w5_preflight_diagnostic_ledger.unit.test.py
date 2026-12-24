"""W5 recovery R5b2: the section 5.4 state machine and the section 7.4.5 ``head`` checks on generated ledgers.

Every ledger here comes from R4b's builder (``w5_generated_recovery_ledger``) and every record goes through R4c's
validating writer, so the preconditions hold in generated form with no bypass (spec section 5.4).
"""

import os
from pathlib import Path
from typing import Any

import pytest

from retrieval_supplement_primitives import canonical_bytes
from w5_generated_recovery_ledger import (
    build_generated_ledgers, extend_generated_ledger, generated_diagnostic, generated_head, write_generated_diagnostic,
)
from w5_preflight_diagnostic_output import INCOMPLETE_CAUSES
from w5_preflight_diagnostic_state import diagnostic_preconditions, record_diagnostic
from w5_recovery_ledger import load_recovery_ledger, write_recovery_record
from w5_recovery_records import (
    DISPOSITION_1, TERMINAL_DISPOSITION, diagnostic_name, reservation_slot, review_name, successor_slot,
)

COHORT = "sha256:" + "4" * 64
COMMON = ["host_rank_terminal_unwitnessed", "rank_journal_not_persisted"]
COMPARED = ("head", "p_old_verdict", "conditions", "disclosures", "request_caps_passed", "measurement_sha256")
OLD, NEW = generated_head(COHORT, "superseded"), generated_head(COHORT)


class Ledgers:
    def __init__(self, base: Path, *, disposition_1: bool = True) -> None:
        self.reservation, self.recovery = base / "reservation", base / "recovery"
        for root in (self.reservation, self.recovery):
            root.mkdir()
            root.chmod(0o700)
        built = build_generated_ledgers(self.reservation, self.recovery, cohort_sha256=COHORT,
                                        disposition_1=disposition_1)
        self.roots: dict[str, Any] = {
            "reservation_root": self.reservation, "reservation_identity": built.reservation_identity,
            "recovery_root": self.recovery, "recovery_identity": built.recovery_identity, "cohort_sha256": COHORT,
        }
        self.options: dict[str, Any] = {"identity": built.recovery_identity, "cohort_sha256": COHORT}
        self.generated: dict[str, Any] = {"reservation_identity": built.reservation_identity,
                                          "recovery_identity": built.recovery_identity, "cohort_sha256": COHORT}

    def next_index(self) -> int:
        return diagnostic_preconditions(**self.roots)

    def diagnostic(self, head: dict | None = None, cause: str | None = None) -> str:
        index = self.next_index()
        return record_diagnostic(generated_diagnostic(COHORT, index, head=head, cause=cause), **self.roots)

    def load(self):
        return load_recovery_ledger(self.recovery, **self.options)

    def ref(self, name: str) -> dict[str, str]:
        return {"name": name, "sha256": self.load().members[name].sha256}

    def write(self, name: str, record: dict) -> str:
        return write_recovery_record(self.recovery, name, record, **self.options)


@pytest.fixture
def make(tmp_path):
    def factory(**kwargs: Any) -> Ledgers:
        base = tmp_path.resolve() / f"l{len(list(tmp_path.iterdir()))}"
        base.mkdir()
        return Ledgers(base, **kwargs)
    return factory


def review(ledgers: Ledgers, index: int = 1, *, cited: tuple[int, ...] = (), cause: str | None = None,
           branch: str = "e", flag: bool | None = None, head: dict | None = None) -> dict:
    """A review citing diagnostics ``cited``; a comparison exactly when ``flag`` is given."""
    pair = branch in ("a", "b", "c")
    return {
        "schema": "cloe-w5-heldout-recovery-review-v1", "index": index,
        "disposition_1_sha256": ledgers.ref(DISPOSITION_1)["sha256"],
        "diagnostics": [ledgers.ref(diagnostic_name(n, COHORT)) for n in cited],
        "comparison": None if flag is None else dict.fromkeys(COMPARED, True) | {"head": flag,
                                                                                 "p_old_clauses": [True] * 10},
        "p_old": {"verdict": "below_floor", "clauses": [i == 3 for i in range(10)]} if pair else None,
        "classification": {"floor": [], "technical": ["T3_lexical_scope"] if branch == "c" else []}
        if pair else None,
        "request_caps_passed": True if pair else None,
        "disclosures": {"gap": 0, "gap_covered": 0, "zero_entry_measured": 1, "zero_entry_unmeasured": 0}
        if pair else None,
        "attributions": [], "branch": branch, "cause": cause if branch == "e" else None, "defect_codes": COMMON,
        "expected_measurement_sha256": None, "head": head,
    }


def terminal(ledgers: Ledgers) -> dict:
    """O6 from the latest review, citing every present diagnostic (section 7.4.2)."""
    ledger = ledgers.load()
    latest = ledger.reviews[-1]
    source = latest.record
    return {
        "schema": "cloe-w5-heldout-attempt-terminal-disposition-v1", "reservation_slot": reservation_slot(COHORT),
        "previous": ledgers.ref(DISPOSITION_1), "review": {"name": latest.name.name, "sha256": latest.sha256},
        "diagnostics": [{"name": item.name.name, "sha256": item.sha256} for item in ledger.diagnostics],
        "branch": source["branch"], "cause": source["cause"], "classification": source["classification"],
        "defect_codes": source["defect_codes"], "reviewed_outcome": "incomplete_technical", "exposure": "none",
        "maintainer_decision_sha256": "9" * 64 if source["branch"] == "e" else None,
    }


def refused(code: str, action, *args, **kwargs) -> None:
    with pytest.raises(ValueError, match=code):
        action(*args, **kwargs)


def test_diagnostics_take_indexes_in_order_up_to_the_cap_complete_or_not(make):
    ledgers = make()
    assert ledgers.next_index() == 1
    ledgers.diagnostic()
    ledgers.diagnostic(cause="measurement_guest_requests")   # an empty partition or a cap refusal (R5a ruling 3)
    ledgers.diagnostic(cause="measurement_guest_measure")    # a T0 census failure (R5a ruling 3)
    assert ledgers.next_index() == 4
    ledgers.diagnostic()
    refused("w5_diagnostic_cap_reached", ledgers.next_index)
    statuses = [item.record["status"] for item in ledgers.load().diagnostics]
    assert statuses == ["complete", "incomplete", "incomplete", "complete"]


def test_every_incomplete_cause_is_recordable(make):
    for cause in INCOMPLETE_CAUSES[:4]:
        make().diagnostic(cause=cause)
    ledgers = make()
    for cause in INCOMPLETE_CAUSES[4:8]:
        ledgers.diagnostic(cause=cause)
    ledgers = make()
    for cause in INCOMPLETE_CAUSES[8:]:
        ledgers.diagnostic(cause=cause)


def test_reservation_preconditions(make):
    ledgers = make()
    (ledgers.reservation / successor_slot(COHORT)).write_bytes(b"{}")
    refused("w5_diagnostic_successor_present", ledgers.next_index)
    (ledgers.reservation / successor_slot(COHORT)).unlink()
    (ledgers.reservation / reservation_slot(COHORT)).rename(ledgers.reservation / "set-aside.json")
    refused("w5_diagnostic_primary_missing", ledgers.next_index)
    (ledgers.reservation / "set-aside.json").rename(ledgers.reservation / reservation_slot(COHORT))
    assert ledgers.next_index() == 1
    refused("w5_diagnostic_reservation_drift", diagnostic_preconditions,
            **(ledgers.roots | {"reservation_identity": ledgers.roots["recovery_identity"]}))
    refused("w5_recovery_root_overlap", diagnostic_preconditions,
            **(ledgers.roots | {"recovery_root": ledgers.reservation,
                                "recovery_identity": ledgers.roots["reservation_identity"]}))


def test_the_generated_writer_meets_the_reservation_preconditions_with_no_bypass(make):
    """Spec section 5.4 (R5b2 work-review F2): generated diagnostics go through the entry point, not the writer."""
    ledgers = make()
    (ledgers.reservation / successor_slot(COHORT)).write_bytes(b"{}")
    refused("w5_diagnostic_successor_present", write_generated_diagnostic, ledgers.reservation, ledgers.recovery,
            **ledgers.generated)
    (ledgers.reservation / successor_slot(COHORT)).unlink()
    (ledgers.reservation / reservation_slot(COHORT)).rename(ledgers.reservation / "set-aside.json")
    refused("w5_diagnostic_primary_missing", write_generated_diagnostic, ledgers.reservation, ledgers.recovery,
            **ledgers.generated)
    (ledgers.reservation / "set-aside.json").rename(ledgers.reservation / reservation_slot(COHORT))
    assert not any(name.startswith("w5r-diagnostic-") for name in os.listdir(ledgers.recovery))
    digest = write_generated_diagnostic(ledgers.reservation, ledgers.recovery, **ledgers.generated)
    assert ledgers.load().diagnostics[0].sha256 == digest


def test_recovery_preconditions_and_the_writer_refuse_before_disposition_1_and_out_of_order(make):
    early = make(disposition_1=False)
    refused("w5_recovery_disposition_1_missing", early.next_index)
    refused("w5_recovery_disposition_1_missing", early.write, diagnostic_name(1, COHORT), generated_diagnostic(COHORT, 1))
    refused("w5_recovery_disposition_1_missing", write_generated_diagnostic, early.reservation, early.recovery,
            **early.generated)
    ledgers = make()
    refused("w5_recovery_diagnostic_order", ledgers.write, diagnostic_name(2, COHORT), generated_diagnostic(COHORT, 2))
    refused("w5_diagnostic_index", record_diagnostic, generated_diagnostic(COHORT, 2), **ledgers.roots)
    # A record bound to another index or another cohort is refused by its name's scope.
    refused("w5_recovery_diagnostic_scope", ledgers.write, diagnostic_name(1, COHORT), generated_diagnostic(COHORT, 2))
    refused("w5_recovery_diagnostic_scope", ledgers.write, diagnostic_name(1, COHORT),
            generated_diagnostic("sha256:" + "5" * 64, 1))
    assert not any(name.startswith("w5r-diagnostic-") for name in os.listdir(ledgers.recovery))


def test_no_diagnostic_after_the_decision_or_after_o6(make):
    """R4c F1: the loader cannot see write order, so the writer and the entry point refuse it."""
    decided = make()
    decided.diagnostic()
    decided.diagnostic()
    extend_generated_ledger(decided.recovery, branch="a", **decided.options)
    refused("w5_recovery_diagnostic_after_decision", decided.next_index)
    refused("w5_recovery_diagnostic_after_decision", decided.write, diagnostic_name(3, COHORT),
            generated_diagnostic(COHORT, 3))
    refused("w5_recovery_diagnostic_after_decision", write_generated_diagnostic, decided.reservation,
            decided.recovery, **decided.generated)
    ended = make()
    extend_generated_ledger(ended.recovery, branch="d", **ended.options)
    refused("w5_recovery_closed", ended.next_index)
    refused("w5_recovery_closed", ended.write, diagnostic_name(1, COHORT), generated_diagnostic(COHORT, 1))
    refused("w5_recovery_closed", write_generated_diagnostic, ended.reservation, ended.recovery, **ended.generated)


def test_a_review_head_must_equal_every_cited_diagnostics_h(make):
    ledgers = make()
    ledgers.diagnostic(NEW)
    ledgers.diagnostic(NEW)
    refused("w5_recovery_review_head_diagnostic", ledgers.write, review_name(1),
            review(ledgers, cited=(1, 2), branch="c", flag=True, head=OLD))
    # Placed by hand, the same review is refused at load.
    (ledgers.recovery / review_name(1)).write_bytes(canonical_bytes(review(ledgers, cited=(1, 2), branch="c",
                                                                           flag=True, head=OLD)))
    (ledgers.recovery / review_name(1)).chmod(0o600)
    refused("w5_recovery_review_head_diagnostic", ledgers.load)
    (ledgers.recovery / review_name(1)).unlink()
    ledgers.write(review_name(1), review(ledgers, cited=(1, 2), branch="c", flag=True, head=NEW))


def test_after_a_restart_a_review_cannot_rest_on_the_superseded_pair(make):
    ledgers = make()
    ledgers.diagnostic(OLD)
    ledgers.diagnostic(OLD)
    ledgers.diagnostic(NEW)
    refused("w5_recovery_review_head_latest", ledgers.write, review_name(1),
            review(ledgers, cited=(1, 2), branch="c", flag=True, head=OLD))
    # The superseded pair still counts toward the cap: one more diagnostic, then the cap.
    ledgers.write(review_name(1), review(ledgers, cited=(3,), cause="fewer_than_two_complete_diagnostics"))
    ledgers.diagnostic(NEW)
    refused("w5_diagnostic_cap_reached", ledgers.next_index)
    ledgers.write(review_name(2), review(ledgers, 2, cited=(3, 4), branch="c", flag=True, head=NEW))


def test_a_pair_on_different_h_is_fewer_than_two_complete_diagnostics(make):
    ledgers = make()
    ledgers.diagnostic(OLD)
    ledgers.diagnostic(NEW)
    refused("w5r_review_cause_evidence", ledgers.write, review_name(1),
            review(ledgers, cited=(1, 2), cause="diagnostics_disagree", flag=False))
    ledgers.write(review_name(1), review(ledgers, cited=(1, 2), cause="fewer_than_two_complete_diagnostics",
                                         flag=False))
    same = make()
    same.diagnostic(NEW)
    same.diagnostic(NEW)
    refused("w5_recovery_review_head_flag", same.write, review_name(1),
            review(same, cited=(1, 2), cause="fewer_than_two_complete_diagnostics", flag=False))


def test_a_counted_pair_needs_two_complete_diagnostics(make):
    """Section 5.4: an incomplete diagnostic cannot back a counted pair; the review cites the complete one alone."""
    ledgers = make()
    ledgers.diagnostic(NEW)
    ledgers.diagnostic(NEW, cause="verifier_query")
    refused("w5_recovery_review_incomplete_diagnostic", ledgers.write, review_name(1),
            review(ledgers, cited=(1, 2), branch="c", flag=True, head=NEW))
    refused("w5_recovery_review_incomplete_diagnostic", ledgers.write, review_name(1),
            review(ledgers, cited=(1, 2), cause="diagnostics_disagree", flag=True, head=NEW)
            | {"comparison": dict.fromkeys(COMPARED, True) | {"measurement_sha256": False, "p_old_clauses": [True] * 10}})
    ledgers.write(review_name(1), review(ledgers, cited=(1,), cause="fewer_than_two_complete_diagnostics"))


def test_no_terminal_disposition_for_e_below_the_cap_except_a_late_o0_error(make):
    ledgers = make()
    ledgers.diagnostic(OLD)
    ledgers.diagnostic(NEW)
    ledgers.write(review_name(1), review(ledgers, cited=(1, 2), cause="fewer_than_two_complete_diagnostics",
                                         flag=False))
    refused("w5r_terminal_e_below_cap", ledgers.write, TERMINAL_DISPOSITION, terminal(ledgers))
    ledgers.write(review_name(2), review(ledgers, 2, cause="o0_error_after_disposition_1"))
    ledgers.write(TERMINAL_DISPOSITION, terminal(ledgers))
    assert len(ledgers.load().members[TERMINAL_DISPOSITION].record["diagnostics"]) == 2


@pytest.mark.parametrize("ending", ["c", "d", "e_cap_reached", "e_review_3"])
def test_o6_is_written_through_the_writer_for_each_allowed_ending(make, ending):
    ledgers = make()
    if ending == "c":
        ledgers.diagnostic()
        ledgers.diagnostic()
        ledgers.write(review_name(1), review(ledgers, cited=(1, 2), branch="c", flag=True, head=NEW))
    elif ending == "d":
        ledgers.diagnostic(cause="publication")
        ledgers.write(review_name(1), review(ledgers, branch="d"))
    elif ending == "e_cap_reached":
        for cause in (None, "worker_document", None, "cleanup_unverified"):
            ledgers.diagnostic(cause=cause)
        ledgers.write(review_name(1), review(ledgers, cited=(1,), cause="cap_reached"))
    else:
        ledgers.diagnostic(cause="worker_query")
        for index in (1, 2, 3):
            ledgers.write(review_name(index), review(ledgers, index, cause="fewer_than_two_complete_diagnostics"))
    ledgers.write(TERMINAL_DISPOSITION, terminal(ledgers))
    ledger = ledgers.load()
    assert ledger.members[TERMINAL_DISPOSITION].record["diagnostics"] == [
        {"name": item.name.name, "sha256": item.sha256} for item in ledger.diagnostics]
    refused("w5_recovery_closed", ledgers.next_index)
