"""The successor launcher spends attempt 2 once and writes its terminal exactly once (W5 recovery R6; no Docker).

Spec section 7.6 and Appendix H, rulings H3, H6 and F7. Real here: the successor caller and owner, the reservation
and recovery ledgers, the evidence copy, the copied-terminal and no-witness observations, and the O8 and O9
writers. Faked, as in the R4a operational tests: the provisioner, engine, endpoint and guest study.
"""

import os
from unittest.mock import patch

import pytest

import run_w5_heldout_successor as entry
from retrieval_supplement_primitives import strict_json
from src.test.unit.python.tools.w5_heldout_successor_fixtures import SuccessorWorld, persist_rank
from src.test.unit.python.tools.w5_rank_evidence_fixtures import TERMINAL_V2, identity
from w5_generated_recovery_ledger import complete_generated_attempt_2
import w5_heldout_operational_caller as caller
import w5_heldout_successor_caller as successor_caller
from w5_heldout_successor_owner import SUCCESSOR_RESERVATION_SCHEMA
import w5_rank_terminal_copied as copied
from w5_rank_evidence_custody import read_rank_evidence
from w5_rank_terminal_observation import (
    COMPLETE_UNWITNESSED, COPIED, RANK_TERMINAL_OBSERVATION, RankTerminalObservation, RankTerminalObserved,
    parse_rank_terminal_observation,
)
from w5_recovery_records import ATTEMPT_2_DISPOSITION, ATTEMPT_2_REVIEW, ATTEMPT_2_TERMINAL, successor_slot


def _written(world: SuccessorWorld) -> bool:
    return world.ledger().member(ATTEMPT_2_TERMINAL) is not None


def _terminal(world: SuccessorWorld) -> dict:
    member = world.ledger().member(ATTEMPT_2_TERMINAL)
    assert member is not None and member.record is not None
    return dict(member.record)


def _outbox(world: SuccessorWorld) -> set[str]:
    return {path.name for path in world.world.outbox.iterdir()}


def _slot(world: SuccessorWorld) -> dict:
    name = successor_slot(world.world.cohort)
    assert sorted(os.listdir(world.world.ledger))[-1] == name and len(os.listdir(world.world.ledger)) == 2
    return strict_json((world.world.ledger / name).read_bytes())


def _close(world: SuccessorWorld, outcome: str, decides: bool) -> None:
    """O8 and O9 rest on the ledger terminal (section 7.4.3), through the validating writer."""
    complete_generated_attempt_2(world.recovery, **world.options)
    members = world.ledger().members
    review, disposition = (members[name].record for name in (ATTEMPT_2_REVIEW, ATTEMPT_2_DISPOSITION))
    assert review is not None and disposition is not None
    assert review["reviewed_outcome"] == outcome and disposition["maintainer_decides"] is decides
    assert review["evidence_manifest_sha256"] == _terminal(world)["evidence_manifest_sha256"]


def test_a_complete_rank_writes_its_terminal_at_the_grade_approval_before_the_grade_observation(tmp_path):
    world = SuccessorWorld(tmp_path)
    seen: list[bool] = []
    pause = world.world.maintainer_pause

    def maintainer(seconds):
        if (world.world.outbox / caller.GRADE_OBSERVATION).exists() and not seen:
            seen.append(ATTEMPT_2_TERMINAL in os.listdir(world.recovery))
        pause(seconds)
    world.world.maintainer_pause = maintainer
    assert world.run() == b"terminal:" + b"1" * 64
    assert seen == [True]  # Ruling H6: the terminal exists before the maintainer sees the grade observation.
    terminal = _terminal(world)
    evidence = read_rank_evidence(world.evidence, expected_identity=identity(world.evidence))
    assert evidence is not None
    assert terminal["observed_status"] == "ranking_complete" and terminal["written_at"] == "grade_approval"
    assert (terminal["ranked_slots"], terminal["refused_slots"]) == (64, 8) and terminal["refusal"] is None
    assert terminal["evidence_manifest_sha256"] == evidence.manifest_sha256
    assert terminal["exposure"] == "ranks_produced_unopened"
    assert RANK_TERMINAL_OBSERVATION not in _outbox(world)
    reservation = _slot(world)
    assert reservation["schema"] == SUCCESSOR_RESERVATION_SCHEMA and reservation["index"] == 1
    assert reservation["recovery_decision_sha256"] == world.decision_sha256
    assert world.expected == [world.ledger().decision.record["expected_measurement_sha256"]]
    _close(world, "ranking_complete", False)
    assert world.ledger().member(ATTEMPT_2_DISPOSITION).record["label"] == "primary"


def test_a_raise_after_a_copied_v2_terminal_is_observed_never_kept(tmp_path):
    world = SuccessorWorld(tmp_path)
    with pytest.raises(RankTerminalObserved) as observed:
        world.run(persist_rank(terminal=TERMINAL_V2, raise_after=True))
    assert "w5_generated_guest_failure" in str(observed.value.__cause__)
    record = parse_rank_terminal_observation((world.world.outbox / RANK_TERMINAL_OBSERVATION).read_bytes())
    terminal = _terminal(world)
    assert record["refusal"] == terminal["refusal"] == COPIED and terminal["written_at"] == "after_teardown"
    assert record["observed_status"] == terminal["observed_status"] == "technical_failure"
    assert caller.GRADE_OBSERVATION not in _outbox(world)
    _close(world, "incomplete_technical", True)


def test_a_raise_after_a_copied_complete_terminal_is_a_no_witness_observation(tmp_path):
    world = SuccessorWorld(tmp_path)
    with pytest.raises(RankTerminalObserved):
        world.run(persist_rank(raise_after=True))
    terminal = _terminal(world)
    assert terminal["observed_status"] == "technical_failure" and terminal["refusal"] == COMPLETE_UNWITNESSED
    assert terminal["ranked_slots"] is None and terminal["exposure"] == "ranks_produced_unopened"
    _close(world, "incomplete_technical", True)


def test_a_failed_terminal_write_at_the_callback_stops_before_any_grade_step(tmp_path):
    """Ruling F7: no grade observation; the raise path records the attempt and writes the terminal once."""
    world = SuccessorWorld(tmp_path)
    real, calls = successor_caller.write_recovery_record, []

    def flaky(*args, **kwargs):
        calls.append(args[2]["written_at"])
        if len(calls) == 1:
            raise ValueError("matched_input:w5_recovery_ledger_busy")
        return real(*args, **kwargs)
    with patch.object(successor_caller, "write_recovery_record", flaky), pytest.raises(RankTerminalObserved):
        world.run()
    assert calls == ["grade_approval", "after_teardown"]
    assert caller.GRADE_OBSERVATION not in _outbox(world)
    terminal = _terminal(world)
    assert terminal["refusal"] == COMPLETE_UNWITNESSED and terminal["written_at"] == "after_teardown"
    record = parse_rank_terminal_observation((world.world.outbox / RANK_TERMINAL_OBSERVATION).read_bytes())
    assert {key: record[key] for key in ("observed_status", "refusal", "evidence_manifest_sha256")} == {
        key: terminal[key] for key in ("observed_status", "refusal", "evidence_manifest_sha256")}


def test_a_raise_after_the_terminal_was_written_leaves_it_standing(tmp_path):
    """Ruling F7: later failures belong to the grade path; no outbox observation, no second write."""
    world = SuccessorWorld(tmp_path)
    world.world.grade_reply = {"grade_plan_sha256": "0" * 64}
    with pytest.raises(ValueError, match="w5_heldout_grade_approval_plan"):
        world.run()
    terminal = _terminal(world)
    assert terminal["observed_status"] == "ranking_complete" and terminal["written_at"] == "grade_approval"
    assert RANK_TERMINAL_OBSERVATION not in _outbox(world)


def _floor(world: SuccessorWorld):
    def accept(result, root, *, expected_identity, approved_plan_sha256, expected_commitment_sha256):
        evidence = read_rank_evidence(root, expected_identity=expected_identity)
        assert evidence is not None
        return RankTerminalObservation(
            "inconclusive_floor", None, approved_plan_sha256, evidence.terminal_sha256, evidence.manifest_sha256,
            evidence.journal_sha256, 72, 0, 0, ("F5_multi_entry_file",), (), "4" * 64, "none")
    return accept


def test_a_witnessed_floor_writes_the_outbox_record_and_the_terminal(tmp_path):
    world = SuccessorWorld(tmp_path, branch="b")
    with patch.object(copied, "is_rank_terminal_witness", lambda result: True), \
            patch.object(copied, "accept_rank_terminal", _floor(world)), pytest.raises(RankTerminalObserved):
        world.run(persist_rank(terminal=TERMINAL_V2), grade=False)
    terminal = _terminal(world)
    record = parse_rank_terminal_observation((world.world.outbox / RANK_TERMINAL_OBSERVATION).read_bytes())
    assert terminal["observed_status"] == record["observed_status"] == "inconclusive_floor"
    assert terminal["floor_conditions"] == world.ledger().decision.record["floor_conditions"]
    _close(world, "inconclusive_floor", False)


def test_a_refused_witness_is_a_no_witness_terminal_with_its_code(tmp_path):
    world = SuccessorWorld(tmp_path)

    def refuse(*args, **kwargs):
        raise ValueError("matched_input:w5_rank_terminal_commitment")
    with patch.object(copied, "is_rank_terminal_witness", lambda result: True), \
            patch.object(copied, "accept_rank_terminal", refuse), pytest.raises(RankTerminalObserved):
        world.run(persist_rank(terminal=TERMINAL_V2), grade=False)
    terminal = _terminal(world)
    assert terminal["refusal"] == "w5_rank_terminal_commitment" and terminal["ranked_slots"] is None
    _close(world, "incomplete_technical", True)


@pytest.mark.parametrize(("returned", "code"), [(b"x" * (16 * 1024 + 1), copied.WITNESS_OVERSIZE),
                                               (b"rank-terminal", copied.UNWITNESSED_RETURN)],
                         ids=["oversize", "non-witness"])
def test_a_returned_non_witness_is_one_no_witness_terminal(tmp_path, returned, code):
    """O2 finding M2: an oversize witness, or any non-witness return outside the grade path, gets exactly one outbox
    observation and one ledger terminal, supporting only incomplete_technical or inadmissible."""
    world = SuccessorWorld(tmp_path)
    with pytest.raises(RankTerminalObserved) as observed:
        world.run(persist_rank(terminal=TERMINAL_V2), grade=False, returned=returned)
    assert observed.value.observation.refusal == code, observed.value.observation
    assert RANK_TERMINAL_OBSERVATION in _outbox(world), _outbox(world)
    terminal = _terminal(world)
    assert terminal["refusal"] == code and terminal["ranked_slots"] is None
    _close(world, "incomplete_technical", True)


def test_an_unwritable_ledger_terminal_is_a_note_and_the_outbox_record_stands(tmp_path):
    world = SuccessorWorld(tmp_path)

    def busy(*args, **kwargs):
        raise ValueError("matched_input:w5_recovery_ledger_busy")
    with patch.object(successor_caller, "write_recovery_record", busy), \
            pytest.raises(RankTerminalObserved) as observed:
        world.run(persist_rank(terminal=TERMINAL_V2, raise_after=True))
    assert "w5_recovery_attempt_2_terminal_unwritten:w5_recovery_ledger_busy" in observed.value.__notes__
    assert RANK_TERMINAL_OBSERVATION in _outbox(world) and not _written(world)


def test_a_refused_precheck_spends_nothing_and_observes_nothing(tmp_path):
    world = SuccessorWorld(tmp_path)
    with pytest.raises(ValueError, match="w5_heldout_successor_decision"):
        world.run(successor=world.successor(recovery_decision_sha256="e" * 64))
    assert len(os.listdir(world.world.ledger)) == 1 and not _outbox(world) and not _written(world)
    assert world.world.events == [] and world.expected == []


def _argv(world: SuccessorWorld, envelope: str, cohort: str | None = None, identity: str = "1-2") -> list[str]:
    w = world.world
    argv = ["--authorization-dir", str(w.authorization), "--ledger", str(w.ledger),
            "--observation-outbox", str(w.outbox), "--cohort-sha256", cohort or w.cohort, "--docker", "/fixture/docker",
            "--docker-socket", "/fixture/socket", "--wait-timeout", "1", "--controller-timeout", "1",
            "--reply-timeout", "1", "--recovery-ledger", str(world.recovery), "--recovery-ledger-identity", identity,
            "--recovery-decision-sha256", world.decision_sha256, "--diagnostic-envelope", envelope,
            "--attempt-1-commitment-sha256", w.cohort]
    for key, digest in w.digests.items():
        argv += ["--" + key.replace("_", "-") + "-sha256", digest]
    return argv


def test_the_entry_refuses_a_malformed_recovery_identity_and_a_missing_argument(tmp_path, capsys):
    world = SuccessorWorld(tmp_path)
    w = world.world
    argv = _argv(world, str(tmp_path / "e.json"))
    assert entry.main(argv) == 1
    assert capsys.readouterr().err.strip() == "matched_input:w5_heldout_successor_recovery_identity"
    with pytest.raises(SystemExit) as usage:
        entry.main(argv[:-2])
    assert usage.value.code == 2 and len(os.listdir(w.ledger)) == 1


@pytest.mark.parametrize(("cohort", "code"), [
    (caller.FLOOR_QUALIFICATION_COHORT_SHA256, "w5_heldout_floor_qualification_cohort"),
    (caller.NATIVE_QUALIFICATION_COHORT, "w5_heldout_non_operational_cohort"),
])
def test_the_entry_refuses_a_generated_qualification_cohort_before_any_spend(tmp_path, capsys, cohort, code):
    """R7 ruling F5: the successor launcher refuses the floor-qualification cohort (and the native one) at entry."""
    world = SuccessorWorld(tmp_path)
    before = sorted(os.listdir(world.recovery))
    # The cohort check is the first step, before the recovery identity or envelope arguments are read.
    assert entry.main(_argv(world, str(tmp_path / "absent.json"), cohort)) == 1
    assert capsys.readouterr() == ("", "matched_input:" + code + "\n")
    assert len(os.listdir(world.world.ledger)) == 1 and not _outbox(world) and not _written(world)
    assert sorted(os.listdir(world.recovery)) == before and world.world.events == []
