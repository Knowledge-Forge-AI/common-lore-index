"""W5 recovery R4a: the operational caller's rank-terminal observation and exit status (spec 3.4, 9 item 5).

The support world drives ``run_operational_primary`` with a fake study that persists generated copies with the real
R3a custody module and then raises (Appendix F, reading R8): a journal-less chain of two and of three events, a v2
terminal without a journal, a persisted journal with no terminal and an empty manifest are each observed from the
census alone, published to the fresh outbox and raised as ``RankTerminalObserved`` over the original error. An empty
root, copies bound to another plan, and copies holding both a journal and a terminal (a complete rank's) keep the
original error. The closed record parser, the entrypoint's refusals, the qualification home census after a G floor
run (the real supervisor floor branch under ``run_heldout_qualification``) and the primary caller's static closure,
which reaches no recovery-ledger module, are tested here. Generated data only; no Docker.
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
    OBSERVATION_FIELDS, RANK_TERMINAL_CODE, RANK_TERMINAL_OBSERVATION, RankTerminalObservation,
    RankTerminalObserved, parse_rank_terminal_observation, rank_terminal_observation_record,
)
from w5_static_import_closure import static_closure

FAILURE = "matched_input:w5_generated_guest_failure"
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


def _run(world: World, evidence_root: Path, persist=None, inputs=None):
    clock = iter(range(10_000))

    def run_guests(**kwargs):
        with kwargs["owned_runtime"] as lease:
            if persist is not None:
                persist(world, lease.rank_approval_sha256, kwargs["evidence_root"])
        world.events.append("dispatch-bound-guests")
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
    (_persist(events=2), "none", False),
    (_persist(events=3), "ranks_produced_unopened", False),
    (_persist(events=3, terminal=TERMINAL_V2), "ranks_produced_unopened", True),
    (_persist(journal=True), "ranks_produced_unopened", False),
    (_persist(), "none", False),
], ids=("chain-2", "chain-3", "v2-terminal-chain-3", "journal-without-terminal", "no-members"))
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
    assert observed.observation.observed_status == "technical_failure"
    assert any(note.startswith("w5_rank_evidence:") for note in observed.__cause__.__notes__)
    assert [note for note in observed.__notes__ if note.startswith("w5_rank_terminal:")] == [
        f"w5_rank_terminal:technical_failure:{copies.manifest_sha256}:{exposure}"]
    assert b"/" not in raw and str(tmp_path).encode() not in raw


@pytest.mark.parametrize("failure", [KeyError, AssertionError], ids=("key-error", "assertion-error"))
def test_any_exception_after_rank_approval_with_qualifying_copies_is_observed(tmp_path, failure):
    """Closeout: the R8 path observes every ``Exception``, so a programming error there exits 3 with a
    ``technical_failure`` record (which supports only incomplete_technical or inadmissible), not a traceback."""
    world, evidence = _world(tmp_path)
    with pytest.raises(RankTerminalObserved) as raised:
        _run(world, evidence, _persist(events=3, failure=failure))
    cause = raised.value.__cause__
    assert isinstance(cause, failure) and type(cause) is failure
    record = parse_rank_terminal_observation((world.outbox / RANK_TERMINAL_OBSERVATION).read_bytes())
    assert (record["observed_status"], record["exposure"]) == ("technical_failure", "ranks_produced_unopened")
    assert primary.refusal_code(cause) in (
        FAILURE, "w5_heldout_operational_diagnostic_" + failure.__name__.lower())


@pytest.mark.parametrize(("persist", "note"), [
    (None, "w5_rank_evidence:empty"),
    (_persist(events=3, plan=OTHER), None),
    (_persist(journal=True, terminal=TERMINAL_V2), None),
    (_persist(journal=True, terminal=TERMINAL_V1), None),
], ids=("empty", "other-plan", "journal-and-v2-terminal", "complete-copy"))
def test_no_observation_keeps_the_original_error_and_writes_no_record(tmp_path, persist, note):
    """F1: copies holding both a journal and a terminal (a complete rank's) are never observed after a raise."""
    world, evidence = _world(tmp_path)

    def fail(world, approved, evidence):
        raise ValueError(FAILURE)
    with pytest.raises(ValueError, match=FAILURE) as raised:
        _run(world, evidence, persist or fail)
    assert type(raised.value) is ValueError and not (world.outbox / RANK_TERMINAL_OBSERVATION).exists()
    assert sorted(path.name for path in world.outbox.iterdir()) == [caller.RANK_OBSERVATION]
    notes = raised.value.__notes__
    persisted = [item for item in notes if item.startswith("w5_rank_evidence:")]
    assert persisted == [note] if note else len(persisted) == 1 and persisted != ["w5_rank_evidence:empty"]


def test_a_manifest_bound_to_another_plan_is_noted_as_unobserved(tmp_path):
    world, evidence = _world(tmp_path)
    with pytest.raises(ValueError, match=FAILURE) as raised:
        _run(world, evidence, _persist(events=3, plan=OTHER))
    assert "w5_rank_terminal_unobserved:ValueError" in raised.value.__notes__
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
        _run(world, evidence, _persist(events=3))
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


# The closed outbox record.


def _observation(**changes) -> RankTerminalObservation:
    base = RankTerminalObservation("technical_failure", None, "1" * 64, "2" * 64, "3" * 64, "4" * 64, 72, 0, 0, (),
                                   ("T4_zero_token_record",), "5" * 64, "none")
    return replace(base, **changes)


UNWITNESSED = {"terminal_sha256": None, "planned_slots": None, "ranked_slots": None, "refused_slots": None,
               "technical_conditions": (), "measurement_sha256": None, "exposure": "ranks_produced_unopened"}
FLOOR = {"observed_status": "inconclusive_floor", "floor_conditions": ("F5_multi_entry_file",),
         "technical_conditions": ()}


def _raw(**changes) -> bytes:
    return canonical_bytes(rank_terminal_observation_record(_observation(), rank_observation_sha256="sha256:" + "6" * 64)
                           | changes)


@pytest.mark.parametrize("observation", [
    _observation(), _observation(**UNWITNESSED), _observation(**UNWITNESSED | {"journal_sha256": None,
                                                                               "exposure": "none"}),
    _observation(**FLOOR), _observation(ranked_slots=40, refused_slots=8, exposure="ranks_produced_unopened"),
    _observation(observed_status="cleanup_unverified"), _observation(observed_status="inadmissible"),
], ids=("technical", "journal-unwitnessed", "chain-unwitnessed", "floor", "partly-ranked", "cleanup", "inadmissible"))
def test_the_record_holds_exactly_the_section_3_4_fields(observation):
    record = rank_terminal_observation_record(observation, rank_observation_sha256="sha256:" + "6" * 64)
    raw = canonical_bytes(record)
    assert tuple(sorted(record)) == tuple(sorted(OBSERVATION_FIELDS)) and len(OBSERVATION_FIELDS) == 14
    assert parse_rank_terminal_observation(raw) == record and record["rank_observation_sha256"] == "6" * 64
    assert b"/" not in raw and len(raw) < 2048


@pytest.mark.parametrize("raw", [
    _raw(extra=1), canonical_bytes({k: v for k, v in json.loads(_raw()).items() if k != "exposure"}),
    _raw() + b"\n", _raw().replace(b'":', b'": ', 1), _raw(plan_sha256="A" * 64), _raw(terminal_sha256="sha256:" + "2" * 64),
    _raw(schema="cloe-w5-heldout-rank-terminal-observation-v2"), _raw(observed_status="ranking_complete"),
    _raw(ranked_slots=None), _raw(planned_slots=71), _raw(ranked_slots=70, refused_slots=8), _raw(refused_slots=-1),
    _raw(ranked_slots=True), _raw(ranked_slots=1), _raw(terminal_sha256=None), _raw(exposure="ranks_opened"),
    _raw(exposure="scores_exposed"), _raw(technical_conditions=["T9_reachability_disagreement", "T4_zero_token_record"]),
    _raw(technical_conditions=["T4_zero_token_record"] * 2), _raw(floor_conditions=["../F5"]),
    _raw(**UNWITNESSED | {"technical_conditions": []} | {"observed_status": "inconclusive_floor"}),
    _raw(**UNWITNESSED | {"technical_conditions": ["T4_zero_token_record"]}),
    _raw(**UNWITNESSED | {"technical_conditions": [], "measurement_sha256": "5" * 64}),
    _raw(**UNWITNESSED | {"technical_conditions": [], "terminal_sha256": "2" * 64}),
    _raw(**UNWITNESSED | {"technical_conditions": [], "exposure": "none"}),
    _raw(**FLOOR | {"floor_conditions": ["F5_multi_entry_file"], "technical_conditions": ["T4_zero_token_record"]}),
    _raw(**FLOOR | {"floor_conditions": [], "technical_conditions": []}),
    _raw(**FLOOR | {"floor_conditions": ["F5_multi_entry_file"], "technical_conditions": [], "journal_sha256": None}),
    _raw(**FLOOR | {"floor_conditions": ["F5_multi_entry_file"], "technical_conditions": [],
                    "exposure": "ranks_produced_unopened"}),
    _raw(**FLOOR | {"floor_conditions": ["F5_multi_entry_file"], "technical_conditions": [], "refused_slots": 8}),
    b"{" + b" " * (16 * 1024) + b"}", "not bytes",
])
def test_the_parser_refuses_every_record_outside_its_rules(raw):
    with pytest.raises(ValueError):
        parse_rank_terminal_observation(raw)


def test_the_record_builder_refuses_an_invalid_observation():
    with pytest.raises(ValueError, match="w5_rank_terminal_observation"):
        rank_terminal_observation_record(_observation(observed_status="ranking_complete"),
                                         rank_observation_sha256="sha256:" + "6" * 64)
    with pytest.raises(ValueError, match="w5_rank_terminal_observation"):
        rank_terminal_observation_record(_observation(), rank_observation_sha256="sha256:short")
    with pytest.raises(ValueError, match="w5_rank_terminal_observation"):
        rank_terminal_observation_record(object(), rank_observation_sha256="sha256:" + "6" * 64)  # type: ignore[arg-type]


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
    ("qualification-home", "matched_input:w5_heldout_qualification_home"),
])
def test_the_entrypoint_refuses_before_any_spend(tmp_path, capsys, case, code):
    root = tmp_path.resolve()
    if case == "qualification-home":
        root = qualification.create_qualification_home(root / "home").root
    world = World(root / "w").authorize()
    if case == "stale-observation":
        (world.outbox / RANK_TERMINAL_OBSERVATION).write_bytes(b"{}")
    cohort = NATIVE_QUALIFICATION_COHORT if case == "qualification-cohort" else None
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
