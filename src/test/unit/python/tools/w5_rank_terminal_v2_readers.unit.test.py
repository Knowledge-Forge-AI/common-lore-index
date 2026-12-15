"""W5 recovery R2: the five readers of the rank terminal and terminal v2 (spec sections 3.1, 3.2; section 9, item 2).

``w5_generated_rank_interrupt_probe`` learns v2. The rank-exit witness, the grading handoff and the generated grade
predecessor stay byte-identical and accept only a v1 ``ranking_complete`` terminal, so each must refuse every v2
terminal, a v2 ``ranking_complete`` included. ``w5_heldout_qualification_owner`` is covered by its own test module,
and the launch writer's real v2 bytes reach the interrupt probe in ``retrieval_w5_matched_launch_terminal``.
"""

from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

import pytest

from retrieval_body_study_files import publish_member
from retrieval_body_study_journal_io import root_identity
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_authority import PostgresAuthority, RankExitEvidence, SplitRuntimeAuthority
from retrieval_w5_matched_design import DRY_COHORT
from retrieval_w5_matched_grading_handoff import reopen_released_ranking
from retrieval_w5_matched_inputs import InputCommitment
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRankingTerminal, MatchedRuntimeWitness, ranking_reservation
from w5_generated_grade_predecessor import read_generated_grade_predecessor
from w5_generated_rank_interrupt_probe import verify_generated_interruption_terminal
from w5_native_rank_exit_witness import issue_rank_exit_evidence

STATUSES = ("ranking_complete", "inconclusive_floor", "technical_failure", "inadmissible", "cleanup_unverified")
_SPLIT = SplitRuntimeAuthority(PostgresAuthority("b" * 64, "rank_fixture"),
                               PostgresAuthority("c" * 64, "grade_fixture"), "d" * 64)
_NULLS: dict[str, object] = {"preflight": None, "postflight": None, "detailed_preflight": None, "floor_conditions": [],
          "technical_conditions": [], "measurement_sha256": None}


def _private(root: Path, name: str) -> Path:
    path = root.resolve() / name
    path.mkdir(mode=0o700)
    return path


def _plan(tmp_path: Path, mode: Literal["synthetic", "held_out"] = "held_out") -> tuple[MatchedLaunchPlan, Path, Path]:
    attempt, evaluator, authority, grade = (_private(tmp_path, name) for name in
                                            ("attempt", "evaluator", "authority", "grade-authority"))
    cohort = DRY_COHORT if mode == "synthetic" else "synthetic-heldout-shape"
    plan = MatchedLaunchPlan(InputCommitment(cohort, "1" * 64, "2" * 64, "3" * 64, "4" * 64), mode, "e" * 64,
                             "f" * 64, MatchedRuntimeWitness(*("a" * 64 for _ in range(7))), root_identity(attempt),
                             root_identity(evaluator), root_identity(authority), root_identity(grade),
                             split_runtime=_SPLIT if mode == "held_out" else None)
    return plan, authority, attempt


def _v2(plan_sha256: str, status: str, mode: str = "held_out", stage: str = "cleanup", **fields: object) -> bytes:
    """The launch writer's v2 shape; a complete count set, so only the schema and key set can refuse it."""
    report = MatchedRankingTerminal(plan_sha256, 1, status, "proven", 72, 64, 8, "e" * 64, (1, 2))
    return canonical_bytes({"schema": "cloe-w5-matched-ranking-terminal-v2", "mode": mode, "stage": stage,
                            "report": asdict(report)} | _NULLS | {
                                "preflight": "ready", "postflight": "verified", "detailed_preflight": "ready",
                                "measurement_sha256": "9" * 64} | fields)


@pytest.mark.parametrize("status", STATUSES)
def test_the_rank_exit_witness_refuses_every_v2_terminal(tmp_path: Path, status: str) -> None:
    plan, authority, _ = _plan(tmp_path)
    digest = plan.identity()
    publish_member(authority, f"terminal-{digest}.json", _v2(digest, status))
    uid = os.getuid()
    owner = (authority.lstat().st_dev, authority.lstat().st_ino)
    exit = SimpleNamespace(identifier="i" * 64, image="sha256:" + "5" * 64, phase="generated", exit_code=0,
                           oom_killed=False, interrupted=False)
    with pytest.raises(ValueError, match="w5_native_rank_terminal:unknown_fields"):
        issue_rank_exit_evidence(
            exit, approved_container=(exit.identifier, exit.image, exit.phase), plan=plan, approved_plan_sha256=digest,
            authority=authority, host_authority_owner=owner, guest_uid=uid, verify_rank_and_worker_cleanup=lambda: True,
            observe_journal_sha256=lambda: pytest.fail("journal observed for a v2 terminal"),
        )


@pytest.mark.parametrize("status", STATUSES)
def test_the_grading_handoff_refuses_every_v2_terminal(tmp_path: Path, status: str) -> None:
    plan, authority, attempt = _plan(tmp_path, "synthetic")
    digest = plan.identity()
    raw = _v2(digest, status, mode="synthetic")
    publish_member(authority, f"terminal-{digest}.json", raw)
    publish_member(authority, f"reservation-{digest}.json", ranking_reservation(plan, digest))
    with pytest.raises(ValueError, match="matched_terminal:unknown_fields"):
        reopen_released_ranking(plan, expected_plan_sha256=digest, expected_terminal_sha256=sha256(raw).hexdigest(),
                                authority_root=authority, attempt_root=attempt,
                                publications=None)  # type: ignore[arg-type]


@pytest.mark.parametrize("status", STATUSES)
def test_the_grade_predecessor_refuses_every_v2_terminal(tmp_path: Path, status: str) -> None:
    plan, authority, attempt = _plan(tmp_path)
    digest = plan.identity()
    raw = _v2(digest, status)
    publish_member(authority, f"terminal-{digest}.json", raw)
    uid = os.getuid()
    with pytest.raises(ValueError, match="w5_grade_predecessor_terminal:unknown_fields"):
        read_generated_grade_predecessor(
            authority=authority, attempt=attempt, guest_uid=uid,
            host_authority_owner=(authority.lstat().st_dev, authority.lstat().st_ino),
            host_attempt_owner=(attempt.lstat().st_dev, attempt.lstat().st_ino), rank=plan,
            rank_exit=RankExitEvidence(digest, sha256(raw).hexdigest(), 0, True), mode="held_out",
        )


def _interruption(tmp_path: Path, terminal: bytes) -> dict:
    authority, grade, attempt = (_private(tmp_path, name) for name in ("authority", "grade", "attempt"))
    plan = "7" * 64
    reservation = canonical_bytes({"schema": "cloe-w5-matched-reservation-v1", "plan_sha256": plan,
                                   "mode": "synthetic", "planned_slots": 72})
    publish_member(authority, f"reservation-{plan}.json", reservation)
    publish_member(authority, f"terminal-{plan}.json", terminal)
    roots = (authority, grade, attempt)
    return json.loads(verify_generated_interruption_terminal(
        rank_sha256=plan, authority=authority, grade_authority=grade, attempt=attempt,
        reservation_sha256=sha256(reservation).hexdigest(), guest_uid=os.getuid(),
        expected_owners=tuple((root.lstat().st_dev, root.lstat().st_ino) for root in roots)))


def _interrupted(**changes: object) -> bytes:
    """The interrupt terminal: stage ``runtime``, no journal, cleanup unverified, every v2 field null or empty."""
    report = MatchedRankingTerminal("7" * 64, 5, "cleanup_unverified", "unverified", 72, 0, 0, None, None)
    terminal = {"schema": "cloe-w5-matched-ranking-terminal-v2", "mode": "synthetic", "stage": "runtime",
                "report": asdict(report)} | _NULLS
    return canonical_bytes({key: value for key, value in (terminal | changes).items() if value != "<drop>"})


def test_the_interrupt_probe_accepts_the_v2_interrupt_terminal(tmp_path: Path) -> None:
    raw = _interrupted()
    witness = _interruption(tmp_path, raw)
    assert witness["rank_terminal_sha256"] == sha256(raw).hexdigest() and witness["observation_journal_created"] is False


@pytest.mark.parametrize("change", (
    {"schema": "cloe-w5-matched-ranking-terminal-v1"},
    {key: "<drop>" for key in _NULLS},
    {"measurement_sha256": "<drop>"},
    {"extra": None},
    {"floor_conditions": ["F1_eligible_files"]},
    {"technical_conditions": ["T10_measurement_drift"]},
    {"preflight": "ready"},
    {"postflight": "verified"},
    {"detailed_preflight": "ready"},
    {"measurement_sha256": "9" * 64},
    {"stage": "cleanup"},
    {"mode": "held_out"},
))
def test_the_interrupt_probe_refuses_any_other_terminal(tmp_path: Path, change: dict) -> None:
    with pytest.raises(ValueError, match="w5_generated_interrupt_terminal$"):
        _interruption(tmp_path, _interrupted(**change))
