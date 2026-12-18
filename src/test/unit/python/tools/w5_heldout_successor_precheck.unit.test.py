"""The successor precheck refuses before any Docker work (W5 recovery spec section 7.6, ruling F5; generated, no Docker).

Each refusal leaves the reservation ledger without a ``successor-`` slot and the recovery ledger unchanged.
"""

from dataclasses import replace
import os

import pytest

from retrieval_supplement_primitives import canonical_bytes, digest_json
from src.test.unit.python.tools.w5_heldout_successor_fixtures import HEAD, SuccessorWorld, envelope_bytes
from w5_generated_recovery_ledger import (
    extend_generated_ledger, generated_attempt_2_observation, generated_attempt_2_terminal,
    write_generated_attempt_2_terminal,
)
from w5_heldout_cohort_markers import NATIVE_QUALIFICATION_COHORT, QUALIFICATION_HOME_MARKER
from w5_heldout_operational_caller import FLOOR_QUALIFICATION_COHORT_SHA256
from w5_heldout_successor_caller import ENVELOPE_SCHEMA as SUCCESSOR_ENVELOPE_SCHEMA
from w5_heldout_successor_caller import verify_successor_authority
from w5_preflight_diagnostic_plan import ENVELOPE_SCHEMA as DIAGNOSTIC_ENVELOPE_SCHEMA
from w5_recovery_ledger import write_recovery_record
from w5_recovery_records import TERMINAL_DISPOSITION, o0_name, successor_slot


def _check(world: SuccessorWorld, **changes):
    return verify_successor_authority(world.world.inputs(), world.successor(**changes), source=world.world.source,
                                      others=(world.evidence,))


def _refused(world: SuccessorWorld, code: str, **changes) -> None:
    before = sorted(os.listdir(world.recovery)), sorted(os.listdir(world.world.ledger))
    with pytest.raises(ValueError, match=code):
        _check(world, **changes)
    assert (sorted(os.listdir(world.recovery)), sorted(os.listdir(world.world.ledger))) == before
    assert not any(name.startswith("successor-") for name in before[1])


@pytest.mark.parametrize("branch", ["a", "b"])
def test_a_decided_ledger_passes_and_returns_the_decisions_expected_digest(tmp_path, branch):
    world = SuccessorWorld(tmp_path, branch=branch)
    activation, reviewed, expected = _check(world)
    assert activation.cohort_sha256 == world.world.cohort and {"commit": reviewed.commit, "tree": reviewed.tree} == HEAD
    assert expected == world.ledger().decision.record["expected_measurement_sha256"]


def test_a_missing_or_other_decision_refuses(tmp_path):
    _refused(SuccessorWorld(tmp_path / "none", decision=False), "w5_heldout_successor_decision")
    _refused(SuccessorWorld(tmp_path / "other"), "w5_heldout_successor_decision", recovery_decision_sha256="e" * 64)


@pytest.mark.parametrize("branch", ["c", "d", "e"])
def test_a_review_of_another_branch_refuses_with_its_terminal_disposition(tmp_path, branch):
    world = SuccessorWorld(tmp_path, decision=False)
    written = extend_generated_ledger(world.recovery, branch=branch, **world.options)
    assert TERMINAL_DISPOSITION in written
    _refused(world, "w5_heldout_successor_decision")


def test_a_spent_or_missing_reservation_slot_refuses(tmp_path):
    world = SuccessorWorld(tmp_path / "spent")
    for index in (1, 2):
        name = successor_slot(world.world.cohort).replace("successor-1-", f"successor-{index}-")
        (world.world.ledger / name).write_bytes(b"{}")
        with pytest.raises(ValueError, match="w5_heldout_successor_slot_exists"):
            _check(world)
        (world.world.ledger / name).unlink()
    for name in os.listdir(world.world.ledger):
        (world.world.ledger / name).unlink()
    with pytest.raises(ValueError, match="w5_heldout_successor_primary_absent"):
        _check(world)


def test_an_attempt_2_record_already_written_refuses(tmp_path):
    world = SuccessorWorld(tmp_path)
    write_generated_attempt_2_terminal(world.recovery, **world.options)
    _refused(world, "w5_heldout_successor_later_disposition")


def test_disposition_1_and_every_o0_kind_are_required(tmp_path):
    _refused(SuccessorWorld(tmp_path / "first", disposition_1=False), "w5_heldout_successor_disposition_1_absent")
    # An O0 record disposition-1 names cannot go missing: the loader refuses the ledger before the precheck reads it.
    world = SuccessorWorld(tmp_path / "o0")
    (world.recovery / o0_name("launcher", world.world.cohort)).unlink()
    with pytest.raises(ValueError, match="w5_recovery_"):
        _check(world)


@pytest.mark.parametrize("which", ["envelope", "argument", "runtime"])
def test_a_changed_commitment_refuses(tmp_path, which):
    """Ruling F5: the envelope pin, the dossier's digest and H's runtime pin must be one whole-commitment digest."""
    other = digest_json({"changed": which})
    changed = {"pins": {"input_commitment": other}}
    if which == "envelope":
        _refused(SuccessorWorld(tmp_path, envelope_changes=changed), "w5_heldout_successor_commitment")
    elif which == "argument":
        _refused(SuccessorWorld(tmp_path), "w5_heldout_successor_commitment", attempt_1_commitment_sha256=other)
    else:
        # The envelope and the dossier agree with each other, but not with H's runtime envelope pin.
        _refused(SuccessorWorld(tmp_path, envelope_changes=changed), "w5_heldout_successor_commitment",
                 attempt_1_commitment_sha256=other)


def test_an_envelope_the_diagnostics_do_not_bind_refuses(tmp_path):
    world = SuccessorWorld(tmp_path)
    _refused(world, "w5_heldout_successor_envelope",
             diagnostic_envelope=envelope_bytes(world.world, extra="other envelope"))
    _refused(world, "w5_heldout_successor_envelope", diagnostic_envelope=world.envelope + b"\n")
    _refused(world, "w5_heldout_successor_envelope", diagnostic_envelope=canonical_bytes({"schema": "other"}))
    # W5REC-R9: the v1 single-image envelope (attempt 1's O1 build) is no longer the reviewed schema.
    _refused(world, "w5_heldout_successor_envelope", diagnostic_envelope=envelope_bytes(
        world.world, schema="cloe-w5-heldout-preflight-diagnostic-envelope-v1"))


def test_the_successor_reads_the_diagnostic_envelope_schema_the_reader_binds():
    """The caller does not import the diagnostic program (spec 8.1 item 7), so its schema literal is pinned here."""
    assert SUCCESSOR_ENVELOPE_SCHEMA == DIAGNOSTIC_ENVELOPE_SCHEMA == "cloe-w5-heldout-preflight-diagnostic-envelope-v2"


def test_a_decision_on_another_h_refuses(tmp_path):
    world = SuccessorWorld(tmp_path, head={"commit": "e" * 40, "tree": "2" * 40})
    _refused(world, "w5_heldout_successor_head")
    world = SuccessorWorld(tmp_path / "checkout")
    with pytest.raises(ValueError, match="w5_reviewed_runtime:source_changed"):
        verify_successor_authority(world.world.inputs(), world.successor(), source=("e" * 40, "2" * 40))


def test_a_recovery_root_overlapping_another_root_or_in_a_home_refuses(tmp_path):
    world = SuccessorWorld(tmp_path)
    with pytest.raises(ValueError, match="w5_heldout_successor_recovery_identity"):
        _check(world, recovery_identity=(0, 0))
    with pytest.raises(ValueError, match="w5_recovery_root_overlap"):
        _check(world, recovery_root=world.world.outbox)
    home = SuccessorWorld(tmp_path / "home")
    (home.world.root / QUALIFICATION_HOME_MARKER).write_bytes(b"")
    with pytest.raises(ValueError, match="qualification_home"):
        _check(home)


def test_a_valid_terminal_record_is_still_refused_as_a_later_record(tmp_path):
    """The precheck reads the ledger under H's validators; a placed terminal is a later record, not ignored."""
    world = SuccessorWorld(tmp_path)
    observation = generated_attempt_2_observation(world.world.cohort, "technical_failure")
    write_recovery_record(world.recovery, "w5r-attempt-2-terminal.json",
                          generated_attempt_2_terminal(world.world.cohort, observation), **world.options)
    _refused(world, "w5_heldout_successor_later_disposition")


@pytest.mark.parametrize(("cohort", "code"), [(FLOOR_QUALIFICATION_COHORT_SHA256, "w5_heldout_floor_qualification_cohort"),
                                              (NATIVE_QUALIFICATION_COHORT, "w5_heldout_non_operational_cohort")])
def test_a_generated_qualification_cohort_refuses_first(tmp_path, cohort, code):
    """R7 ruling F5: directly built inputs naming a generated cohort refuse before any ledger is read."""
    world = SuccessorWorld(tmp_path)
    before = sorted(os.listdir(world.recovery)), sorted(os.listdir(world.world.ledger))
    with pytest.raises(ValueError, match=code):
        verify_successor_authority(replace(world.world.inputs(), expected_cohort=cohort), world.successor(),
                                   source=world.world.source, others=(world.evidence,))
    assert (sorted(os.listdir(world.recovery)), sorted(os.listdir(world.world.ledger))) == before
