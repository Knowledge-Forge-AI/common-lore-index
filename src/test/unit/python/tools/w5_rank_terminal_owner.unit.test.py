"""W5 recovery R3b: the supervisor's branch with no grade step, the D1 seam and the G re-read (spec 3.2-3.4, 9).

The real ``run_native_supervisor`` and the real ``run_separate_roles`` run over a genuine floor rank (the real
``run_matched_ranking``, launched by a faked role); every grade-side callable fails the test if reached. A v2
terminal without an evidence root, and a v1 terminal shaped like attempt 1's, still reach the unchanged
``issue_rank_exit_evidence`` and are refused. The D1 caller accepts a returned witness on the persisted copies after
the verified teardown and refuses with ``w5_heldout_operational_rank_terminal`` (interim until R4a). G re-reads a
floor copy and a chain-only copy; its unchanged ``write_result`` records no TERMINAL without all five stages.
"""

from contextlib import nullcontext
from dataclasses import asdict
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import SETUP, TEARDOWN, World
from retrieval_supplement_primitives import canonical_bytes, digest_json
from src.test.unit.python.tools.w5_rank_evidence_fixtures import (
    PLAN, identity, private, rank_world, write_event_chain,
)
from src.test.unit.python.tools.w5_rank_floor_fixtures import CONTAINER, IMAGE, PHASE, Exit, FloorRun, floor_service
import run_w5_generated_qualification as runner
import run_w5_heldout_primary as primary
import w5_heldout_native_owner as owner
import w5_heldout_operational_caller as caller
from w5_native_qualification_attempt import STAGES
import w5_native_sequential_supervisor as supervisor
from w5_native_rank_exit_witness import RankTerminalEvidence, parse_rank_terminal_witness
from w5_rank_floor_journal import RANK_TERMINAL_REFUSAL, accept_rank_terminal


def _fail(name: str):
    def fail(*args, **kwargs):
        pytest.fail(f"{name} was reached on a non-complete terminal")
    return fail


class _Scope:
    pass


def _supervise(run: FloorRun, monkeypatch, *, guest=None, evidence: bool = True):
    """The real supervisor and handoff; ``guest`` runs the real launch, then may rewrite the terminal."""
    floor_service(monkeypatch)
    roots = supervisor.NativeStudyRoots(run.authority, run.grade, run.attempt, run.assessment)

    def run_role(launch, template, plan, *, approved_sha256, image, phase, drive):
        assert approved_sha256 == run.digest and not os.listdir(run.evidence)
        run.run()
        if guest is not None:
            guest(run)
        return Exit(), (CONTAINER, IMAGE, PHASE)

    monkeypatch.setattr(supervisor, "_run_role", run_role)
    monkeypatch.setattr(supervisor, "ApprovedScope", _Scope)
    monkeypatch.setattr(supervisor, "verify_scope", lambda *args, **kwargs: None)
    monkeypatch.setattr(supervisor, "authorize_read_only_observer", _fail("the observer transition"))
    monkeypatch.setattr(supervisor, "derive_enrollment", _fail("the writer enrollment"))
    monkeypatch.setattr(supervisor, "bind_grade_plan", _fail("the grade plan binder"))
    grade = {name: _fail(name) for name in (
        "load_grade_template", "open_database_supervisor", "verify_owned_database", "verify_observer",
        "observe_grade_database_sha256", "await_grade_authorization", "load_grade_plan")}
    return supervisor.run_native_supervisor(
        runtime=SimpleNamespace(uid=os.getuid(), image=IMAGE, phase=PHASE), owned_runtime=nullcontext(), roots=roots,
        rank_plan=run.plan, rank_approval_sha256=run.digest, rank_template=("rank",), launch=None, drive_rank=None,
        exact_container_absent=lambda identifier: identifier == CONTAINER, verify_worker_cleanup=lambda: True,
        database_route=None, catalog_identity=None, reviewed_grade_source="d" * 64, reviewed_grade_owner=(1, 2),
        retirement_approval=_Scope(), observe_retirement_attachment_sha256=lambda: "0" * 64,  # type: ignore[arg-type]
        evidence_root=run.evidence if evidence else None, **grade,
    )


def test_a_floor_returns_the_witness_record_with_no_grade_step(tmp_path: Path, monkeypatch) -> None:
    run = FloorRun(tmp_path)
    record = _supervise(run, monkeypatch)
    witness = parse_rank_terminal_witness(record)
    assert (witness.status, witness.floor_precheck, witness.process_cleanup_verified) == (
        "inconclusive_floor", None, True)
    assert witness.commitment_sha256 == digest_json(asdict(run.plan.commitment))
    observation = accept_rank_terminal(record, run.evidence, expected_identity=identity(run.evidence),
                                       approved_plan_sha256=run.digest,
                                       expected_commitment_sha256=witness.commitment_sha256)
    assert (observation.observed_status, observation.exposure) == ("inconclusive_floor", "none")
    assert not os.listdir(run.grade) and not os.listdir(run.assessment)


def test_a_v2_terminal_without_an_evidence_root_still_reaches_the_refusing_exit_witness(tmp_path: Path,
                                                                                       monkeypatch) -> None:
    run = FloorRun(tmp_path)
    with pytest.raises(ValueError, match="w5_native_rank_terminal"):
        _supervise(run, monkeypatch, evidence=False)


def _attempt_1_shape(run: FloorRun) -> None:
    """A v1 terminal with attempt 1's status, as the ``43d6659c`` launch wrote it."""
    terminal = run.terminal()
    run.write_terminal({key: terminal[key] for key in ("schema", "mode", "stage", "report")}
                       | {"schema": "cloe-w5-matched-ranking-terminal-v1"})


def test_a_v1_floor_shaped_like_attempt_1_is_refused_as_before(tmp_path: Path, monkeypatch) -> None:
    run = FloorRun(tmp_path)
    with pytest.raises(ValueError, match="w5_native_rank_report"):
        _supervise(run, monkeypatch, guest=_attempt_1_shape)
    assert os.listdir(run.evidence)  # persisted before the witness refused


# D1: the operational caller after the owner's verified teardown.


def _d1(world: World, *, terminal_status: str = "technical_failure", commitment: str | None = None):
    evidence_root = private(world.root / "rank-evidence")
    clock = iter(range(10_000))

    def run_guests(**kwargs):
        with kwargs["owned_runtime"] as lease:
            approved = lease.rank_approval_sha256
            rank = rank_world(world.root / "rank-scratch", plan=approved, events=3, evidence=evidence_root)
            evidence = rank.persist()
            terminal = json.loads((rank.authority / f"terminal-{approved}.json").read_bytes())
            report = terminal["report"]
            witness = RankTerminalEvidence(
                approved, str(evidence.terminal_sha256), evidence.manifest_sha256,
                commitment or digest_json(asdict(lease.rank_plan.commitment)), "1" * 64, "2" * 64, "3" * 64,
                "held_out", "cleanup", terminal_status, "proven", 72, report["ranked_slots"], 0,
                evidence.journal_sha256, "ready", "technical_failure", "ready", (), (), None, 0, False, False, True,
                None)
        world.events.append("dispatch-bound-guests")
        return witness.record()

    def observe(current, *, inspect, port, postgres_uid):
        world.events.append("observe-endpoint")
        return world.live_endpoint

    original = caller.refuse_rank_terminal

    def refuse(*args, **kwargs):
        world.events.append("rank-terminal-accepted")
        return original(*args, **kwargs)

    with patch.object(owner, "run_docker_native_study", run_guests), patch.object(owner, "observe_endpoint", observe), \
            patch.object(caller, "refuse_rank_terminal", refuse):
        return caller.run_operational_primary(
            world.inputs(), source=world.source, provisioner=world.provisioner(), engine=world.engine(),
            docker=Path("/fixture/docker"), socket=Path("/fixture/socket"), wait_timeout=1, controller_timeout=1,
            reply_timeout=5, now=lambda: float(next(clock)), pause=world.maintainer_pause,
            evidence_root=evidence_root)


def test_d1_accepts_the_witness_after_teardown_then_refuses_with_the_interim_code(tmp_path: Path) -> None:
    world = World(tmp_path / "w").authorize()
    with pytest.raises(ValueError) as raised:
        _d1(world)
    assert world.events == [*SETUP, "observe-endpoint", "bind-approved-controls", "dispatch-bound-guests",
                            *TEARDOWN, "rank-terminal-accepted"]
    assert "database-removed" in TEARDOWN and len(world.spent()) == 1
    error = raised.value
    assert str(error) == "matched_input:" + RANK_TERMINAL_REFUSAL
    assert primary.refusal_code(error) == "matched_input:w5_heldout_operational_rank_terminal"
    notes = [note for note in error.__notes__ if note.startswith("w5_rank_terminal:")]
    assert len(notes) == 1 and notes[0].startswith("w5_rank_terminal:technical_failure:")
    assert notes[0].endswith(":none")


def test_d1_refuses_a_witness_bound_to_another_commitment(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="w5_rank_terminal_commitment"):
        _d1(World(tmp_path / "w").authorize(), commitment="sha256:" + "0" * 64)


# G: the host re-read after the outer container is gone, and the unchanged result writer.


def test_g_re_reads_a_floor_copy_and_a_chain_only_copy(tmp_path: Path, monkeypatch, capsys) -> None:
    floor_service(monkeypatch)
    run = FloorRun(tmp_path / "floor")
    run.run()
    evidence = run.persist()
    passed = runner.read_persisted_rank_evidence(run.evidence, identity(run.evidence), {"schema": runner.TERMINAL})
    assert passed == evidence
    chain = rank_world(tmp_path / "chain", journal=False, terminal=None)
    write_event_chain(private(chain.attempt / "ranking"), 3)
    persisted = chain.persist()
    refusal = {"schema": runner.REFUSAL_RESULT}
    assert runner.read_persisted_rank_evidence(chain.evidence, identity(chain.evidence), refusal) == persisted
    with pytest.raises(ValueError, match="rank_evidence_journal"):
        runner.read_persisted_rank_evidence(chain.evidence, identity(chain.evidence), {"schema": runner.TERMINAL})
    printed = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert printed[:2] == [{"rank_evidence": evidence.manifest_sha256}, {"rank_evidence": persisted.manifest_sha256}]


@pytest.mark.parametrize("approved", (STAGES[:3], STAGES[:4]), ids=("through-rank", "through-model"))
def test_g_writes_no_terminal_for_a_run_that_never_reached_grade(tmp_path: Path, approved) -> None:
    root = tmp_path.resolve()
    terminal = {"schema": runner.TERMINAL, "bundle_sha256": "c" * 64, "terminal_sha256": "1" * 64,
                "terminal_bytes": len(canonical_bytes({"schema": "cloe-w5-rank-terminal-witness-v1"}))}
    with pytest.raises(ValueError, match="w5_qualification_host_terminal_stages$"):
        runner.write_result(root, "phase", terminal, failure_point=None, approved=list(approved))
    assert not (root / "evidence").exists() or not os.listdir(root / "evidence")
