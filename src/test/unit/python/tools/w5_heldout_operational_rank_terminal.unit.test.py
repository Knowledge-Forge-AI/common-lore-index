"""W5 recovery R4a and R6b: the operational caller's rank-terminal observation and exit status (spec 3.4, App. H).

The support world drives ``run_operational_primary`` with a fake study that persists generated copies with the real
R3a custody module and then raises. Under the R4a rulings as amended by the R6 rulings, every spent attempt outside
the grade path gets exactly one observation, published to the fresh outbox and raised as ``RankTerminalObserved``
over the original error:

- a copied v2 terminal is recorded with refusal ``w5_rank_terminal_copied``;
- a copied v1 complete terminal is recorded without a witness, as ``w5_rank_terminal_complete_unwitnessed``;
- copies without a terminal, an empty root and copies bound to another plan are recorded without a witness
  (reading R8), with the error's or the census's refusal code.

The closed record's own rules are tested in ``w5_rank_terminal_observation.unit.test.py``. This module also tests:
the entrypoint's refusals; the qualification home census after a G floor run (the real supervisor floor branch under
``run_heldout_qualification``); and the primary caller's static closure, which reaches no recovery-ledger module.
Generated data only; no Docker.
"""

from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import SETUP, TEARDOWN, World
from retrieval_supplement_primitives import canonical_bytes, digest_json
from src.test.unit.python.tools.w5_rank_evidence_fixtures import (
    TERMINAL_V1, TERMINAL_V2, identity, private, rank_world, write_event_chain,
)
from src.test.unit.python.tools.w5_rank_floor_fixtures import FloorRun, supervise_floor
import run_w5_heldout_primary as primary
from w5_heldout_cohort_markers import NATIVE_QUALIFICATION_COHORT, QUALIFICATION_HOME_MARKER
import w5_heldout_native_owner as owner
import w5_heldout_operational_caller as caller
from w5_heldout_primary_reservation import reserve_primary
import w5_heldout_qualification_owner as qualification
from w5_native_qualification_owner import QualificationApproval
from w5_native_rank_exit_witness import parse_rank_terminal_witness
from w5_rank_evidence_custody import read_rank_evidence
from w5_rank_floor_journal import (
    RANK_TERMINAL_CODE, RANK_TERMINAL_OBSERVATION, RankTerminalObservation, RankTerminalObserved,
    parse_rank_terminal_observation,
)
from w5_static_import_closure import static_closure

FAILURE = "matched_input:w5_generated_guest_failure"
CODE = "w5_generated_guest_failure"
OTHER = "b" * 64
REPO = Path(caller.__file__).resolve().parents[1]


def _persist(*, events: int = 0, journal: bool = False, terminal: str | None = None, plan: str | None = None,
             failure: type[Exception] = ValueError):
    """A guest that left ``events`` chain members (or a journal), copied by the real custody module, then a raise."""
    def persist(world, approved, evidence):
        rank = rank_world(world.root / "rank-scratch", plan=plan or approved, journal=journal, terminal=terminal,
                          evidence=evidence)
        if events:
            write_event_chain(private(rank.attempt / "ranking"), events)
        rank.persist()
        raise failure(FAILURE)
    return persist


def _run(world: World, evidence_root: Path, persist=None, inputs=None, returned: bytes | None = None):
    clock = iter(range(10_000))

    def run_guests(**kwargs):
        with kwargs["owned_runtime"] as lease:
            if persist is not None:
                persist(world, lease.rank_approval_sha256, kwargs["evidence_root"])
        world.events.append("dispatch-bound-guests")
        if returned is not None:
            return returned
        return b"terminal:" + world.grade_approvals[-1]("1" * 64, "2" * 64, "3" * 64).encode("ascii")

    def observe(current, *, inspect, port, postgres_uid):
        world.events.append("observe-endpoint")
        return world.live_endpoint

    with patch.object(owner, "run_docker_native_study", run_guests), patch.object(owner, "observe_endpoint", observe):
        return caller.run_operational_primary(
            inputs or world.inputs(), source=world.source, provisioner=world.provisioner(), engine=world.engine(),
            docker=Path("/fixture/docker"), socket=Path("/fixture/socket"), wait_timeout=1, controller_timeout=1,
            reply_timeout=5, now=lambda: float(next(clock)), pause=world.maintainer_pause, evidence_root=evidence_root)


def _world(tmp_path: Path) -> tuple[World, Path]:
    world = World(tmp_path / "w").authorize()
    return world, private(world.root / "rank-evidence")


@pytest.mark.parametrize(("persist", "exposure", "terminal"), [
    (_persist(events=2, terminal=None), "none", False),
    (_persist(events=3, terminal=None), "ranks_produced_unopened", False),
    (_persist(journal=True, terminal=None), "ranks_produced_unopened", False),
    (_persist(terminal=None), "none", False),
], ids=("chain-2", "chain-3", "journal-without-terminal", "no-members"))
def test_an_owner_raising_after_copying_is_observed_from_the_census(tmp_path, persist, exposure, terminal):
    world, evidence = _world(tmp_path)
    with pytest.raises(RankTerminalObserved) as raised:
        _run(world, evidence, persist)
    observed = raised.value
    assert isinstance(observed.__cause__, ValueError) and str(observed.__cause__) == FAILURE
    assert world.events == [*SETUP, "observe-endpoint", "bind-approved-controls", *TEARDOWN]
    assert len(world.spent()) == 1
    raw = (world.outbox / RANK_TERMINAL_OBSERVATION).read_bytes()
    record = parse_rank_terminal_observation(raw)
    copies = read_rank_evidence(evidence, expected_identity=identity(evidence))
    assert copies is not None and observed.record_sha256 == "sha256:" + sha256(raw).hexdigest()
    assert (record["observed_status"], record["exposure"]) == ("technical_failure", exposure)
    assert (record["planned_slots"], record["ranked_slots"], record["refused_slots"]) == (None, None, None)
    assert (record["floor_conditions"], record["technical_conditions"], record["measurement_sha256"]) == ([], [], None)
    assert (record["evidence_manifest_sha256"], record["journal_sha256"], record["terminal_sha256"]) == (
        copies.manifest_sha256, copies.journal_sha256, copies.terminal_sha256)
    assert (record["terminal_sha256"] is not None) is terminal and record["plan_sha256"] == world.ranked[-1].identity()
    assert observed.observation.observed_status == "technical_failure" and record["refusal"] == CODE
    assert record["rank_observation_sha256"] is not None
    assert any(note.startswith("w5_rank_evidence:") for note in observed.__cause__.__notes__)
    assert [note for note in observed.__notes__ if note.startswith("w5_rank_terminal:")] == [
        f"w5_rank_terminal:technical_failure:{copies.manifest_sha256}:{exposure}:{CODE}"]
    assert b"/" not in raw and str(tmp_path).encode() not in raw


@pytest.mark.parametrize("failure", [KeyError, AssertionError], ids=("key-error", "assertion-error"))
def test_any_exception_after_rank_approval_with_qualifying_copies_is_observed(tmp_path, failure):
    """Closeout: the R8 path observes every ``Exception``, so a programming error there exits 3 with a
    ``technical_failure`` record (which supports only incomplete_technical or inadmissible), not a traceback."""
    world, evidence = _world(tmp_path)
    with pytest.raises(RankTerminalObserved) as raised:
        _run(world, evidence, _persist(events=3, terminal=None, failure=failure))
    cause = raised.value.__cause__
    assert isinstance(cause, failure) and type(cause) is failure
    record = parse_rank_terminal_observation((world.outbox / RANK_TERMINAL_OBSERVATION).read_bytes())
    assert (record["observed_status"], record["exposure"]) == ("technical_failure", "ranks_produced_unopened")
    # Ruling H2: ``KeyError`` text is quoted, so it records the unclassified fallback.
    assert record["refusal"] == (CODE if failure is AssertionError else "w5_rank_refusal_unclassified")
    assert primary.refusal_code(cause) in (
        FAILURE, "w5_heldout_operational_diagnostic_" + failure.__name__.lower())


def _fail(world, approved, evidence):
    raise ValueError(FAILURE)


@pytest.mark.parametrize(("persist", "status", "refusal", "counts", "manifest"), [
    (_persist(events=3, terminal=TERMINAL_V2), "technical_failure", "w5_rank_terminal_copied", (72, 0, 0), True),
    (_persist(journal=True, terminal=TERMINAL_V2), "technical_failure", "w5_rank_terminal_copied", (72, 0, 0), True),
    (_persist(journal=True, terminal=TERMINAL_V1), "technical_failure", "w5_rank_terminal_complete_unwitnessed",
     (None,) * 3, True),
    (_fail, "technical_failure", CODE, (None,) * 3, False),
    (_persist(events=3, plan=OTHER), "technical_failure", "w5_rank_terminal_evidence", (None,) * 3, False),
], ids=("v2-terminal-chain-3", "journal-and-v2-terminal", "complete-copy", "empty", "other-plan"))
def test_every_spent_attempt_after_rank_approval_is_observed(tmp_path, persist, status, refusal, counts, manifest):
    """R4a rulings as amended (R6 H1, H3, F4): a copied terminal never keeps a floor or a complete ranking; empty or
    unreadable copies after rank approval are ``ranks_produced_unopened``, with no manifest digest."""
    world, evidence = _world(tmp_path)
    with pytest.raises(RankTerminalObserved) as raised:
        _run(world, evidence, persist)
    observed = raised.value
    assert type(observed.__cause__) is ValueError and str(observed.__cause__) == FAILURE
    record = parse_rank_terminal_observation((world.outbox / RANK_TERMINAL_OBSERVATION).read_bytes())
    assert (record["observed_status"], record["refusal"]) == (status, refusal)
    assert (record["planned_slots"], record["ranked_slots"], record["refused_slots"]) == counts
    assert (record["evidence_manifest_sha256"] is not None) is manifest
    assert record["exposure"] == "ranks_produced_unopened" or counts == (72, 0, 0)
    assert sorted(path.name for path in world.outbox.iterdir()) == [caller.RANK_OBSERVATION,
                                                                    RANK_TERMINAL_OBSERVATION]


def test_an_oversize_returned_witness_gets_exactly_one_observation(tmp_path):
    """O2 finding M2 on the primary caller (plan-review F6): bytes over the witness's 16 KiB limit are recorded as a
    no-witness observation from the copies' census, never zero observations."""
    world, evidence = _world(tmp_path)

    def persist(world, approved, evidence_root):
        rank_world(world.root / "rank-scratch", plan=approved, journal=True, terminal=TERMINAL_V2,
                   evidence=evidence_root).persist()
    with pytest.raises(RankTerminalObserved) as observed:
        _run(world, evidence, persist, returned=b"x" * (16 * 1024 + 1))
    observation = observed.value.observation
    assert observation.refusal == "w5_rank_terminal_witness_oversize" and observation.ranked_slots is None
    assert observation.terminal_sha256 is not None and observation.exposure == "ranks_produced_unopened"
    assert sorted(path.name for path in world.outbox.iterdir() if path.name == RANK_TERMINAL_OBSERVATION) == [
        RANK_TERMINAL_OBSERVATION]


def test_a_failure_before_the_spend_is_a_refusal_with_no_observation(tmp_path):
    """Ruling H3: an attempt is a spent slot; the owner raising before the reservation writes no record."""
    world, evidence = _world(tmp_path)

    def refuse(*_args, **_kwargs):
        raise ValueError("matched_input:w5_fixture_before_spend")
    with patch.object(owner, "prepare_primary", refuse), pytest.raises(ValueError, match="w5_fixture_before_spend"):
        _run(world, evidence)
    assert not world.spent() and not any(world.outbox.iterdir())


def test_a_failure_after_the_spend_and_before_rank_approval_is_observed_with_null_digests(tmp_path):
    """Ruling H3, rules J1 and J2: no rank plan was approved, so no copies exist and nothing was ranked."""
    world, evidence = _world(tmp_path)

    def fail_offer(*_args, **_kwargs):
        raise ValueError(FAILURE)
    provisioner = world.provisioner()
    with patch.object(world, "provisioner", lambda: replace(provisioner, provision_rank=fail_offer)), \
            pytest.raises(RankTerminalObserved) as raised:
        _run(world, evidence)
    record = parse_rank_terminal_observation((world.outbox / RANK_TERMINAL_OBSERVATION).read_bytes())
    assert len(world.spent()) == 1 and record["refusal"] == CODE and record["exposure"] == "none"
    assert all(record[key] is None for key in ("rank_observation_sha256", "plan_sha256", "evidence_manifest_sha256"))
    assert sorted(path.name for path in world.outbox.iterdir()) == [RANK_TERMINAL_OBSERVATION]
    assert raised.value.observation.planned_slots is None


def test_a_failure_in_the_grade_path_is_not_a_rank_terminal(tmp_path):
    """Ruling H3 and plan review F2: once the grade-approval callback is entered, later failures are the grade
    path's; the error stays the outcome and no observation is written."""
    world, evidence = _world(tmp_path)

    def persist(world, approved, evidence_root):
        rank_world(world.root / "rank-scratch", plan=approved, terminal=TERMINAL_V1, evidence=evidence_root).persist()
        world.grade_approvals[-1]("1" * 64, "2" * 64, "3" * 64)
        raise ValueError(FAILURE)
    with pytest.raises(ValueError, match=FAILURE):
        _run(world, evidence, persist)
    assert not (world.outbox / RANK_TERMINAL_OBSERVATION).exists()


def test_a_failed_publication_keeps_the_original_error_with_its_notes(tmp_path):
    """Plan review F3: outbox drift or a failed exclusive create never replaces the owner's own error."""
    world, evidence = _world(tmp_path)
    real = caller.AuthorizationChannel.publish

    def publish(self, name, record):
        if name == RANK_TERMINAL_OBSERVATION:
            raise OSError("fixture: outbox drift")
        return real(self, name, record)
    with patch.object(caller.AuthorizationChannel, "publish", publish), \
            pytest.raises(ValueError, match=FAILURE) as raised:
        _run(world, evidence, _persist(events=3, terminal=None))
    notes = raised.value.__notes__
    assert "w5_rank_terminal_unobserved:OSError" in notes and any(n.startswith("w5_rank_evidence:") for n in notes)
    assert not (world.outbox / RANK_TERMINAL_OBSERVATION).exists()


def test_after_an_observed_terminal_the_same_ledger_refuses_another_primary(tmp_path):
    world, evidence = _world(tmp_path)
    with pytest.raises(RankTerminalObserved):
        _run(world, evidence, _persist(events=3))
    spent = world.spent()
    world.events.clear()
    world.pins["grade_command_shape"] = "sha256:" + "4" * 64  # a distinct decision for the same cohort
    world.authorize("authorization-second", "outbox-second")
    with pytest.raises(ValueError, match="w5_heldout_primary_slot_exists"):
        _run(world, private(world.root / "rank-evidence-second"), _persist(events=3))
    assert world.events == [] and world.spent() == spent and not any(world.outbox.iterdir())


def _observation(**changes) -> RankTerminalObservation:
    base = RankTerminalObservation("technical_failure", None, "1" * 64, "2" * 64, "3" * 64, "4" * 64, 72, 0, 0, (),
                                   ("T4_zero_token_record",), "5" * 64, "none")
    return replace(base, **changes)


# The entrypoint.


def _argv(world: World, cohort: str | None = None) -> list[str]:
    argv = ["--authorization-dir", str(world.authorization), "--ledger", str(world.ledger),
            "--observation-outbox", str(world.outbox), "--cohort-sha256", cohort or world.cohort,
            "--docker", "/fixture/docker", "--docker-socket", "/fixture/socket", "--wait-timeout", "1",
            "--controller-timeout", "1", "--reply-timeout", "5"]
    for key, value in world.digests.items():
        argv += ["--" + key.replace("_", "-") + "-sha256", value]
    return argv


@pytest.mark.parametrize(("case", "code"), [
    ("stale-observation", "matched_input:w5_heldout_outbox_not_empty"),
    ("qualification-cohort", "matched_input:w5_heldout_non_operational_cohort"),
    ("floor-cohort", "matched_input:w5_heldout_floor_qualification_cohort"),
    ("qualification-home", "matched_input:w5_heldout_qualification_home"),
])
def test_the_entrypoint_refuses_before_any_spend(tmp_path, capsys, case, code):
    root = tmp_path.resolve()
    if case == "qualification-home":
        root = qualification.create_qualification_home(root / "home").root
    world = World(root / "w").authorize()
    if case == "stale-observation":
        (world.outbox / RANK_TERMINAL_OBSERVATION).write_bytes(b"{}")
    cohort = {"qualification-cohort": NATIVE_QUALIFICATION_COHORT,
              "floor-cohort": caller.FLOOR_QUALIFICATION_COHORT_SHA256}.get(case)
    assert primary.main(_argv(world, cohort)) == 1
    printed = capsys.readouterr()
    assert (printed.out, printed.err) == ("", code + "\n") and not world.spent()


@pytest.mark.parametrize("cause", [None, ValueError(FAILURE)])
def test_an_observed_terminal_exits_3_and_a_refusal_still_exits_1(tmp_path, capsys, cause):
    world = World(tmp_path.resolve() / "w").authorize()
    observed = RankTerminalObserved(_observation(), "sha256:" + "7" * 64)
    observed.__cause__ = cause

    def raising(*_args, **_kwargs):
        raise observed
    with patch.object(primary, "load_operational_inputs", raising):
        assert primary.main(_argv(world)) == primary.RANK_TERMINAL_EXIT == 3
    printed = capsys.readouterr()
    assert printed.out == RANK_TERMINAL_CODE + "\n" and printed.err == ("" if cause is None else FAILURE + "\n")
    assert not isinstance(observed, ValueError) and str(observed) == "matched_input:" + RANK_TERMINAL_CODE

    def refusing(*_args, **_kwargs):
        raise ValueError("matched_input:" + RANK_TERMINAL_CODE)
    with patch.object(primary, "load_operational_inputs", refusing):
        assert primary.main(_argv(world)) == 1
    assert capsys.readouterr().out == ""


# The qualification home after a G floor run, and the primary caller's closure.


def test_the_qualification_home_census_holds_after_a_g_floor_run(tmp_path, monkeypatch):
    """Spec 3.4: G writes no ``w5r-*`` record, so the home ledger census (``verify_qualification_failure``) holds."""
    home = qualification.create_qualification_home(tmp_path.resolve() / "home")
    run = FloorRun(tmp_path / "floor")

    def refuse(*_args):
        raise AssertionError("no approval is requested on a floor")
    approval = QualificationApproval(b"{}", "sha256:" + "0" * 64, b"{}", b"{}", b"", home.ledger, home.approvals,
                                     refuse, refuse, refuse)

    def drive(*, approve_runtime, **_kwargs):
        granted = approve_runtime("observation")
        reserve_primary(granted.ledger, ledger_identity=identity(granted.ledger),
                        cohort_sha256=digest_json(asdict(run.plan.commitment)),
                        decision_sha256="sha256:" + "8" * 64, runtime_sha256="sha256:" + "9" * 64)
        return supervise_floor(run, monkeypatch)

    with patch.object(qualification, "run_generated_native_qualification", drive):
        record = qualification.run_heldout_qualification(home=home, observer=None, approve_runtime=lambda _o: approval)
    witness = parse_rank_terminal_witness(record)
    assert (witness.status, witness.floor_precheck) == ("inconclusive_floor", None)
    spent = sorted(os.listdir(home.ledger))
    assert len(spent) == 1 and spent[0].startswith("primary-")  # the census of verify_qualification_failure
    assert not [path for path in home.root.rglob("*") if path.name.startswith("w5r-")]
    assert sorted(path.name for path in home.root.iterdir()) == [QUALIFICATION_HOME_MARKER, "approvals", "ledger"]
    qualification.verify_home(home)


def test_the_primary_caller_reaches_no_recovery_ledger_module():
    """Spec 3.4: the primary caller writes no ledger record; its static closure names no ``w5r-`` member."""
    closure = static_closure(REPO, ("tools", "src/main/python"), ("run_w5_heldout_primary",))
    assert "tools/w5_heldout_operational_caller.py" in closure and "tools/w5_rank_floor_journal.py" in closure
    assert not [path for path in closure if path.startswith("tools/w5_recovery_")]
    assert not [path for path, raw in closure.items() if b"w5r-" in raw]
