"""W5 recovery R3b: the host rank-terminal witness and its acceptance (spec sections 3.2 and 3.3; section 9, R3b).

``issue_rank_terminal_evidence`` accepts only a canonical v2 terminal with one of the four non-complete statuses,
bound to its persisted copies; it records exit and cleanup facts rather than raising on them. Acceptance re-reads
the copies after teardown, parses nothing for a non-floor status, and derives the exposure lower bound. Ruling (a)
end to end: an interrupted guest's journal-less chain is copied, recorded without a journal, and can support only
``technical_failure`` (or a refusal), never a floor or a complete ranking.
"""

from dataclasses import asdict, replace
import json
import os
from pathlib import Path
from typing import Any, cast

import pytest

from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_inputs import InputCommitment
from src.test.unit.python.tools.w5_rank_evidence_fixtures import (
    PLAN, TERMINAL_V1, identity, private, rank_world, terminal_bytes, write_event_chain, write_private,
)
from src.test.unit.python.tools.w5_rank_floor_fixtures import CONTAINER, IMAGE, PHASE, Exit, FloorRun, floor_service
import w5_native_rank_exit_witness as witness_module
from w5_native_rank_exit_witness import (
    RankTerminalEvidence, issue_rank_terminal_evidence, parse_rank_terminal_witness, rank_terminal_schema,
)
import w5_rank_floor_journal as acceptance
from w5_rank_evidence_custody import require_persisted_journal

COMMITMENT = InputCommitment("synthetic-matched", "1" * 64, "2" * 64, "3" * 64, "4" * 64)


class _Plan:
    mode, split_runtime, commitment = "held_out", object(), COMMITMENT

    def identity(self) -> str:
        return PLAN


@pytest.fixture(autouse=True)
def _plan(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(witness_module, "MatchedLaunchPlan", _Plan)


def _terminal(status: str = "technical_failure", *, journal: str | None, **changes) -> bytes:
    value = json.loads(terminal_bytes(PLAN, journal))
    value["report"] |= {"status": status} | changes.pop("report", {})
    return canonical_bytes(value | changes)


FLOOR = {"preflight": "below_floor", "postflight": "verified", "detailed_preflight": "below_floor",
         "floor_conditions": ["F1_eligible_files"], "technical_conditions": []}


class _World:
    def __init__(self, tmp_path: Path, *, journal: bool = True, events: int = 2, terminal: bytes | None = None,
                 chain_only: int | None = None) -> None:
        self.rank = rank_world(tmp_path / "w", journal=journal, events=events, terminal=None)
        if chain_only is not None:
            write_event_chain(private(self.rank.attempt / "ranking"), chain_only)
        raw = terminal if terminal is not None else _terminal(journal=self.rank.journal_sha256)
        write_private(self.rank.authority / f"terminal-{PLAN}.json", raw)
        write_private(self.rank.authority / f"reservation-{PLAN}.json", b"{}")
        base = self.rank.attempt.parent
        self.grade, self.assessment = private(base / "grade-authority"), private(base / "assessment")
        self.cleanup = True

    def witness(self, *, exit=None, container=(CONTAINER, IMAGE, PHASE), evidence=None, plan=None):
        return issue_rank_terminal_evidence(
            exit or Exit(), approved_container=container, plan=cast(Any, plan or _Plan()),
            approved_plan_sha256=PLAN,
            authority=self.rank.authority, host_authority_owner=identity(self.rank.authority), guest_uid=os.getuid(),
            verify_rank_and_worker_cleanup=lambda: self.cleanup, evidence=evidence or self.rank.persist(),
            grade_authority=self.grade, assessment=self.assessment,
        )

    def accept(self, raw: bytes, **kwargs):
        kwargs.setdefault("expected_commitment_sha256", digest_json(asdict(COMMITMENT)))
        return acceptance.accept_rank_terminal(raw, self.rank.evidence, expected_identity=identity(self.rank.evidence),
                                               approved_plan_sha256=PLAN, **kwargs)


@pytest.mark.parametrize("status", ("technical_failure", "inadmissible", "cleanup_unverified"))
def test_a_non_floor_status_is_recorded_and_never_parsed(tmp_path: Path, monkeypatch, status: str) -> None:
    world = _World(tmp_path, terminal=None)
    (world.rank.authority / f"terminal-{PLAN}.json").unlink()
    digest = world.rank.journal_sha256
    write_private(world.rank.authority / f"terminal-{PLAN}.json", _terminal(status, journal=digest))
    monkeypatch.setattr(acceptance, "verify_floor_rows", lambda *a, **k: pytest.fail("a non-floor was parsed"))
    world.cleanup = False
    witness = world.witness(exit=Exit(exit_code=3, oom_killed=True))
    assert (witness.status, witness.floor_precheck, witness.process_cleanup_verified) == (status, None, False)
    assert (witness.exit_code, witness.oom_killed, witness.commitment_sha256) == (3, True, digest_json(asdict(COMMITMENT)))
    observation = world.accept(witness.record(), expected_commitment_sha256=digest_json(asdict(COMMITMENT)))
    assert (observation.observed_status, observation.refusal, observation.exposure) == (status, None, "none")


def test_ranked_slots_raise_the_exposure_bound(tmp_path: Path, monkeypatch) -> None:
    raw = _terminal(journal=None, report={"ranked_slots": 3})
    world = _World(tmp_path, journal=False, terminal=raw, chain_only=1)
    world.rank = replace(world.rank, journal_sha256=None)
    observation = world.accept(world.witness().record())
    assert (observation.observed_status, observation.exposure) == ("technical_failure", "ranks_produced_unopened")


def test_the_record_round_trips_and_its_parser_is_strict(tmp_path: Path) -> None:
    record = _World(tmp_path).witness().record()
    parsed = parse_rank_terminal_witness(record)
    assert parsed.record() == record and type(parsed) is RankTerminalEvidence
    value = json.loads(record)
    for forged in (record + b" ", canonical_bytes(value | {"extra": 1}),
                   canonical_bytes(value | {"status": "ranking_complete"}),
                   canonical_bytes(value | {"floor_precheck": "w5_rank_floor_exit"}),
                   canonical_bytes(value | {"schema": "cloe-w5-rank-terminal-witness-v2"})):
        with pytest.raises(ValueError):
            parse_rank_terminal_witness(forged)
    assert not acceptance.is_rank_terminal_witness(b"terminal:" + b"1" * 64)
    assert acceptance.is_rank_terminal_witness(record)


def _recanonicalized(world: _World):
    """Persisted while canonical; the guest-side terminal then gains a trailing byte the witness refuses."""
    evidence = world.rank.persist()
    path = world.rank.authority / f"terminal-{PLAN}.json"
    raw = path.read_bytes()
    path.unlink()
    write_private(path, raw + b"\n")
    return evidence


WITNESS_REFUSALS = {
    "container": (lambda w: w.witness(container=("0" * 64, IMAGE, PHASE)), "w5_native_rank_exit"),
    "plan": (lambda w: w.witness(plan=object()), "w5_native_rank_exit_plan"),
    "status": (lambda w: w.witness(), "w5_native_rank_report"),
    "evidence": (lambda w: w.witness(evidence=replace(w.rank.persist(), terminal_sha256="0" * 64)),
                 "w5_native_rank_evidence"),
    "non-canonical": (lambda w: w.witness(evidence=_recanonicalized(w)), "w5_native_rank_terminal"),
    "v1-complete": (lambda w: w.witness(), "w5_native_rank_terminal"),
    "v1-floor": (lambda w: w.witness(), "w5_native_rank_terminal"),
}


@pytest.mark.parametrize("case", sorted(WITNESS_REFUSALS))
def test_the_witness_refuses_anything_but_a_bound_non_complete_v2_terminal(tmp_path: Path, case: str) -> None:
    call, code = WITNESS_REFUSALS[case]
    terminal = None
    if case == "status":
        terminal = _terminal("ranking_complete", journal=None)
    elif case == "non-canonical":
        terminal = _terminal(journal=None)
    elif case == "v1-complete":
        terminal = terminal_bytes(PLAN, None, schema=TERMINAL_V1)
    elif case == "v1-floor":
        value = json.loads(terminal_bytes(PLAN, None, schema=TERMINAL_V1))
        value["report"] |= {"status": "inconclusive_floor", "ranked_slots": 0, "refused_slots": 0}
        terminal = canonical_bytes(value)
    world = _World(tmp_path, journal=terminal is None, terminal=terminal)
    with pytest.raises(ValueError, match=code):
        call(world)


def test_a_floor_witness_never_parses_the_guest_attempt_root(tmp_path: Path, monkeypatch) -> None:
    from retrieval_w5_matched_launch import MatchedLaunchPlan
    monkeypatch.setattr(witness_module, "MatchedLaunchPlan", MatchedLaunchPlan)
    floor_service(monkeypatch)
    run = FloorRun(tmp_path)
    run.run()
    evidence = run.persist()
    monkeypatch.setattr(witness_module, "read_member", _only_authority(run.authority))
    assert run.witness(evidence).floor_precheck is None


def _cleanup_raises() -> bool:
    raise RuntimeError("w5_role_lifecycle_cleanup_unverified")


def test_a_raising_cleanup_check_is_recorded_unknown_and_never_keeps_the_floor(tmp_path: Path, monkeypatch) -> None:
    """O2 finding m7 (W5REC-R9 reading): a cleanup check that raises records ``process_cleanup_verified`` as None
    (unknown), not False; the floor precheck still fails on it, and the witness record round-trips."""
    from retrieval_w5_matched_launch import MatchedLaunchPlan
    monkeypatch.setattr(witness_module, "MatchedLaunchPlan", MatchedLaunchPlan)
    floor_service(monkeypatch)
    run = FloorRun(tmp_path)
    run.run()
    evidence = run.persist()
    run.cleanup_verified = _cleanup_raises
    witness = run.witness(evidence)
    assert witness.process_cleanup_verified is None and witness.floor_precheck == "w5_rank_floor_process_cleanup"
    assert parse_rank_terminal_witness(witness.record()) == witness
    for value in (0, "unknown"):
        raw = canonical_bytes(json.loads(witness.record()) | {"process_cleanup_verified": value})
        with pytest.raises(ValueError, match="w5_rank_terminal_witness"):
            parse_rank_terminal_witness(raw)


def _only_authority(authority: Path):
    original = witness_module.read_member

    def read(root, relative, **kwargs):
        assert root == authority, "the owner-side witness read a guest or evidence member"
        return original(root, relative, **kwargs)
    return read


@pytest.mark.parametrize("events", (1, 2, 3, 6))
def test_ruling_a_an_interrupted_journal_less_chain_supports_no_floor_and_no_complete(tmp_path: Path,
                                                                                    events: int) -> None:
    raw = _terminal("inconclusive_floor", journal=None, report={"cleanup": "proven"}, stage="cleanup", **FLOOR)
    world = _World(tmp_path, journal=False, terminal=raw, chain_only=events)
    evidence = world.rank.persist()
    assert evidence.journal_sha256 is None and len(evidence.members) == events + 2  # the lock and terminal.json
    witness = world.witness(evidence=evidence)
    assert witness.floor_precheck == "w5_rank_floor_journal_absent"
    observation = world.accept(witness.record())
    assert (observation.observed_status, observation.refusal) == ("technical_failure", "w5_rank_floor_journal_absent")
    assert observation.exposure == ("ranks_produced_unopened" if events > 2 else "none")
    assert observation.journal_sha256 is None
    with pytest.raises(ValueError, match="w5_rank_evidence_journal_required"):
        require_persisted_journal(world.rank.evidence, expected_identity=identity(world.rank.evidence),
                                  plan_sha256=PLAN)


def test_ruling_a_a_forged_complete_terminal_over_the_chain_is_refused(tmp_path: Path) -> None:
    world = _World(tmp_path, journal=False, terminal=terminal_bytes(PLAN, None, schema=TERMINAL_V1), chain_only=3)
    evidence = world.rank.persist()
    assert evidence.journal_sha256 is None and rank_terminal_schema(world.rank.authority, PLAN) == TERMINAL_V1
    with pytest.raises(ValueError, match="w5_native_rank_terminal"):
        world.witness(evidence=evidence)
    with pytest.raises(ValueError, match="w5_rank_evidence_journal_required"):
        require_persisted_journal(world.rank.evidence, expected_identity=identity(world.rank.evidence),
                                  plan_sha256=PLAN)


@pytest.mark.parametrize("case", ("manifest", "plan", "commitment", "no-commitment", "changed-copy"))
def test_acceptance_binds_the_witness_to_the_re_read_copies(tmp_path: Path, case: str) -> None:
    world = _World(tmp_path)
    witness = world.witness()
    kwargs: dict[str, str | None] = {}
    if case == "manifest":
        witness = replace(witness, evidence_manifest_sha256="0" * 64)
    elif case == "plan":
        witness = replace(witness, plan_sha256="0" * 64)
    elif case == "commitment":
        kwargs = {"expected_commitment_sha256": "sha256:" + "0" * 64}
    elif case == "no-commitment":
        kwargs = {"expected_commitment_sha256": None}
    else:
        (world.rank.evidence / "evidence-manifest.json").chmod(0o640)
    code = {"commitment": "w5_rank_terminal_commitment", "no-commitment": "w5_rank_terminal_commitment",
            "changed-copy": "w5_rank_evidence_member_mode"}.get(
        case, "w5_rank_terminal_evidence")
    with pytest.raises(ValueError, match=code):
        world.accept(witness.record(), **kwargs)
