"""Every spent attempt gets one observation, from a witness, the copied terminal or none (W5 recovery R4a and R6).

Spec 3.3 and 3.4, Appendix H; R4a rulings 1 and 2, R6 rulings H1, H3 and F7, plan-review findings F3 and F4. A copied
terminal after a raise never keeps a floor or a complete ranking; host readings only raise the exposure. Generated
copies only, no Docker.
"""

import json
from unittest.mock import patch

import pytest

from retrieval_supplement_primitives import canonical_bytes
from src.test.unit.python.tools.w5_rank_evidence_fixtures import (
    PLAN, TERMINAL_V1, TERMINAL_V2, RankWorld, identity, private, terminal_bytes, write_event_chain, write_journal,
    write_private,
)
from w5_rank_evidence_custody import MAX_EVENTS
import w5_rank_terminal_copied as copied
from w5_rank_terminal_copied import (
    complete_observation, copied_observation, failure_observation, observe_failure, observe_returned,
)
from w5_rank_terminal_observation import (
    COMPLETE_UNWITNESSED, COPIED, RANK_TERMINAL_OBSERVATION, UNCLASSIFIED, RankTerminalObserved,
    parse_rank_terminal_observation,
)

STATE = {"rank": PLAN, "rank_observation": "sha256:" + "6" * 64, "commitment": "sha256:" + "5" * 64}
ERROR = "matched_input:w5_generated_guest_failure"


def _copies(tmp_path, *, schema=TERMINAL_V2, journal=True, events=2, terminal=True, report=None, **changes):
    """Persist a closed rank whose terminal is ``terminal_bytes`` with ``report`` and top-level ``changes``."""
    root = (tmp_path / "rank").resolve()
    root.mkdir(mode=0o700)
    attempt, authority = private(root / "attempt"), private(root / "rank-authority")
    if journal:
        digest = write_journal(attempt, events)
    else:
        digest = None
        if events:
            write_event_chain(private(attempt / "ranking"), events)
    if terminal:
        value = json.loads(terminal_bytes(PLAN, digest, schema=schema))
        value["report"] |= report or {}
        write_private(authority / f"terminal-{PLAN}.json", canonical_bytes(value | changes))
    evidence_root = private(root / "rank-evidence")
    return evidence_root, RankWorld(attempt, authority, evidence_root, PLAN, digest).persist()


FLOOR = {"preflight": "below_floor", "detailed_preflight": "below_floor", "postflight": "verified",
         "floor_conditions": ["F5_multi_entry_file"], "measurement_sha256": "4" * 64}


@pytest.mark.parametrize("status", ["technical_failure", "inadmissible", "cleanup_unverified"])
def test_a_copied_non_floor_terminal_keeps_its_status_with_the_copied_refusal(tmp_path, status):
    root, evidence = _copies(tmp_path, report={"status": status})
    observation = copied_observation(root, evidence)
    assert (observation.observed_status, observation.refusal, observation.exposure) == (status, COPIED, "none")
    assert (observation.planned_slots, observation.ranked_slots) == (72, 0)
    assert observation.terminal_sha256 == evidence.terminal_sha256


def test_a_copied_partly_ranked_terminal_records_ranks_produced(tmp_path):
    root, evidence = _copies(tmp_path, report={"ranked_slots": 30, "refused_slots": 2})
    assert copied_observation(root, evidence).exposure == "ranks_produced_unopened"


@pytest.mark.parametrize("rows,exposure", [(False, "ranks_produced_unopened"), (True, "none")])
def test_a_copied_floor_is_never_kept_and_unverified_rows_raise_the_exposure(tmp_path, rows, exposure):
    """Ruling H1 and finding F3: lowered to technical_failure; reading R7 when ``verify_floor_rows`` fails."""
    root, evidence = _copies(tmp_path, report={"status": "inconclusive_floor"}, **FLOOR)
    with patch.object(copied, "verify_floor_rows", (lambda *_args: None) if rows else copied.verify_floor_rows):
        observation = copied_observation(root, evidence)
    assert observation.observed_status == "technical_failure" and observation.refusal == COPIED
    assert observation.floor_conditions == ("F5_multi_entry_file",) and observation.exposure == exposure


def test_a_copied_complete_terminal_is_a_no_witness_observation(tmp_path):
    """Ruling H3: a v1 terminal after a raise before grade approval records the complete-unwitnessed refusal."""
    root, evidence = _copies(tmp_path, schema=TERMINAL_V1)
    with pytest.raises(ValueError, match=COMPLETE_UNWITNESSED):
        copied_observation(root, evidence)
    observation = failure_observation(STATE, root, identity(root), ValueError(ERROR))
    assert observation.observed_status == "technical_failure" and observation.refusal == COMPLETE_UNWITNESSED
    assert observation.ranked_slots is None and observation.exposure == "ranks_produced_unopened"
    assert observation.evidence_manifest_sha256 == evidence.manifest_sha256


def test_a_malformed_copied_terminal_is_refused_by_its_shape(tmp_path):
    root, evidence = _copies(tmp_path, schema=TERMINAL_V1, report={"ranked_slots": 72, "refused_slots": 0})
    observation = failure_observation(STATE, root, identity(root), ValueError(ERROR))
    assert observation.refusal == "w5_rank_terminal_copy_shape" and observation.planned_slots is None


@pytest.mark.parametrize("journal,events,exposure", [(True, 2, "ranks_produced_unopened"), (False, 2, "none"),
                                                     (False, 3, "ranks_produced_unopened")])
def test_copies_without_a_terminal_are_observed_from_the_census(tmp_path, journal, events, exposure):
    """R4a ruling 2 (reading R8): the error's own code, exposure from the census without parsing."""
    root, evidence = _copies(tmp_path, journal=journal, events=events, terminal=False)
    observation = failure_observation(STATE, root, identity(root), ValueError(ERROR))
    assert observation.refusal == "w5_generated_guest_failure" and observation.exposure == exposure
    assert observation.evidence_manifest_sha256 == evidence.manifest_sha256 and observation.terminal_sha256 is None


def test_empty_or_unreadable_copies_after_rank_approval_record_ranks_produced(tmp_path):
    """Finding F4: after rank approval, copies that show nothing do not show that nothing was ranked."""
    empty = private((tmp_path / "empty").resolve())
    observation = failure_observation(STATE, empty, identity(empty), OSError("disk"))
    assert observation.refusal == UNCLASSIFIED and observation.evidence_manifest_sha256 is None
    assert observation.exposure == "ranks_produced_unopened" and observation.plan_sha256 == PLAN
    root, _evidence = _copies(tmp_path)
    write_private(root / "stray.json", b"{}")
    observation = failure_observation(STATE, root, identity(root), ValueError(ERROR))
    assert str(observation.refusal).startswith("w5_rank_evidence") and observation.evidence_manifest_sha256 is None
    assert observation.exposure == "ranks_produced_unopened"


def test_copies_bound_to_another_plan_are_not_read(tmp_path):
    root, _evidence = _copies(tmp_path)
    observation = failure_observation({**STATE, "rank": "b" * 64}, root, identity(root), ValueError(ERROR))
    assert observation.refusal == "w5_rank_terminal_evidence" and observation.evidence_manifest_sha256 is None


def test_a_failure_before_rank_approval_has_null_digests(tmp_path):
    empty = private((tmp_path / "empty").resolve())
    observation = failure_observation({}, empty, identity(empty), ValueError("matched_input:w5_heldout_x"))
    assert (observation.plan_sha256, observation.evidence_manifest_sha256, observation.exposure) == (None, None, "none")
    assert observation.refusal == "w5_heldout_x"


class Outbox:
    def __init__(self, fail: bool = False) -> None:
        self.records: dict[str, dict] = {}
        self.fail = fail

    def __call__(self, name: str, record: dict) -> str:
        if self.fail:
            raise OSError("outbox")
        parse_rank_terminal_observation(canonical_bytes(record))
        self.records[name] = record
        return "sha256:" + "8" * 64


def test_observe_failure_publishes_once_for_a_spent_attempt_outside_the_grade_path(tmp_path):
    root, _evidence = _copies(tmp_path)
    for state, spent in (({**STATE, "grade": "entered"}, True), (STATE, False)):
        outbox, error = Outbox(), ValueError(ERROR)
        observe_failure(outbox, state, root, identity(root), error, spent=spent)
        assert not outbox.records and any(note.startswith("w5_rank_evidence:") for note in error.__notes__)
    outbox, error = Outbox(), ValueError(ERROR)
    with pytest.raises(RankTerminalObserved) as observed:
        observe_failure(outbox, STATE, root, identity(root), error, spent=True)
    assert observed.value.__cause__ is error and list(outbox.records) == [RANK_TERMINAL_OBSERVATION]
    assert outbox.records[RANK_TERMINAL_OBSERVATION]["rank_observation_sha256"] == "6" * 64


def test_a_failed_publication_or_ledger_write_is_a_note(tmp_path):
    root, _evidence = _copies(tmp_path)
    error = ValueError(ERROR)
    observe_failure(Outbox(fail=True), STATE, root, identity(root), error, spent=True)
    assert "w5_rank_terminal_unobserved:OSError" in error.__notes__
    written = []

    def ledger(observation, rank_observation):
        written.append(observation)
        raise ValueError("matched_input:w5_recovery_member_exists")
    with pytest.raises(RankTerminalObserved) as observed:
        observe_failure(Outbox(), STATE, root, identity(root), ValueError(ERROR), spent=True, record_terminal=ledger)
    assert "w5_recovery_attempt_2_terminal_unwritten:w5_recovery_member_exists" in observed.value.__notes__
    assert written == [observed.value.observation]


def test_a_full_chain_complete_rank_is_observed_at_grade_approval(tmp_path):
    """Review F1: 146 events plus ``terminal.json`` pass the census, so a witnessed complete rank reaches the grade."""
    root, evidence = _copies(tmp_path, schema=TERMINAL_V1, events=MAX_EVENTS)
    observation = complete_observation(root, identity(root), plan_sha256=PLAN,
                                       terminal_sha256="sha256:" + str(evidence.terminal_sha256))
    assert (observation.observed_status, observation.ranked_slots) == ("ranking_complete", 64)
    assert observation.evidence_manifest_sha256 == evidence.manifest_sha256


@pytest.mark.parametrize("path", ["failure", "returned"])
def test_an_observation_breaking_a_record_rule_still_gets_one_no_witness_observation(tmp_path, path):
    """Review F2: a terminal past the shape rules but breaking J4's slot sum is recorded once, counting nothing."""
    root, evidence = _copies(tmp_path, report={"ranked_slots": 70, "refused_slots": 10})
    outbox, written = Outbox(), []

    def ledger(observation, _rank_observation):
        written.append(observation)
    with pytest.raises(RankTerminalObserved) as observed:
        if path == "failure":
            observe_failure(outbox, STATE, root, identity(root), ValueError(ERROR), spent=True, record_terminal=ledger)
        else:
            with patch.object(copied, "is_rank_terminal_witness", lambda _result: True), \
                    patch.object(copied, "accept_rank_terminal",
                                 lambda *_args, **_kwargs: copied_observation(root, evidence)):
                observe_returned(outbox, STATE, b"witness", root, identity(root), record_terminal=ledger)
    observation = observed.value.observation
    assert observation.refusal == "w5_rank_terminal_observation_j4" and observation.ranked_slots is None
    assert observation.exposure == "ranks_produced_unopened" and observation.terminal_sha256 == evidence.terminal_sha256
    assert list(outbox.records) == [RANK_TERMINAL_OBSERVATION] and written == [observation]


def test_observe_returned_records_a_refused_witness(tmp_path):
    root, evidence = _copies(tmp_path)
    # A non-witness result returns quietly only once the run entered the grade path (O2 finding M2).
    observe_returned(Outbox(), {**STATE, "grade": "entered"}, b"graded", root, identity(root))

    def refuse(*_args, **_kwargs):
        raise ValueError("matched_input:w5_rank_terminal_commitment")
    with patch.object(copied, "is_rank_terminal_witness", lambda _result: True), \
            patch.object(copied, "accept_rank_terminal", refuse), pytest.raises(RankTerminalObserved) as observed:
        observe_returned(Outbox(), STATE, b"witness", root, identity(root))
    observation = observed.value.observation
    assert observation.refusal == "w5_rank_terminal_commitment" and observation.ranked_slots is None
    assert observation.terminal_sha256 == evidence.terminal_sha256 and observation.exposure == "ranks_produced_unopened"


@pytest.mark.parametrize(("result", "code"), [
    (b"x" * (16 * 1024 + 1), copied.WITNESS_OVERSIZE),
    (b"{" + b" " * (16 * 1024 - 2) + b"}", copied.UNWITNESSED_RETURN),
    (b"graded", copied.UNWITNESSED_RETURN),
    (None, copied.UNWITNESSED_RETURN),
])
def test_a_returned_non_witness_outside_the_grade_path_gets_exactly_one_observation(tmp_path, result, code):
    """O2 finding M2: an oversize witness (over the 16 KiB parse limit) or any other non-witness result after the spend
    is a no-witness observation from the copies' census, never zero observations (R4a)."""
    root, evidence = _copies(tmp_path)
    outbox, written = Outbox(), []
    with pytest.raises(RankTerminalObserved) as observed:
        observe_returned(outbox, STATE, result, root, identity(root),
                         record_terminal=lambda observation, _rank: written.append(observation))
    observation = observed.value.observation
    assert observation.refusal == code and observation.observed_status == "technical_failure"
    assert observation.ranked_slots is None and observation.terminal_sha256 == evidence.terminal_sha256
    assert list(outbox.records) == [RANK_TERMINAL_OBSERVATION] and written == [observation]
    assert outbox.records[RANK_TERMINAL_OBSERVATION]["refusal"] == code


def test_a_returned_non_witness_whose_copies_fail_still_gets_one_observation(tmp_path):
    """Plan-review F6: a copy-read failure in the no-witness branch records that failure's code, not no observation."""
    root, _evidence = _copies(tmp_path)
    outbox = Outbox()
    with pytest.raises(RankTerminalObserved) as observed:
        observe_returned(outbox, {**STATE, "rank": "0" * 64}, b"x" * (16 * 1024 + 1), root, identity(root))
    assert observed.value.observation.refusal == "w5_rank_terminal_evidence"
    assert observed.value.observation.terminal_sha256 is None and list(outbox.records) == [RANK_TERMINAL_OBSERVATION]


def test_a_returned_non_witness_before_rank_approval_has_null_digests(tmp_path):
    root, _evidence = _copies(tmp_path)
    with pytest.raises(RankTerminalObserved) as observed:
        observe_returned(Outbox(), {}, b"graded", root, identity(root))
    observation = observed.value.observation
    assert (observation.refusal, observation.plan_sha256, observation.exposure) == (
        copied.UNWITNESSED_RETURN, None, "none")
