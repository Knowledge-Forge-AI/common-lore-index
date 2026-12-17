"""Prove the D1 caller's rank-evidence custody (W5 recovery R3a, ADR 0244, spec section 3.3); no Docker.

Before the spend the caller binds a private, empty evidence root apart from the authorization, ledger and outbox;
once the owner returns after its verified teardown it re-reads only the persisted copies and requires the approved
plan's journal. A raising owner keeps its own error, with a bounded note on what was persisted. The support world
stays byte-identical, so this module drives ``run_operational_primary`` with the evidence root itself.
"""

from pathlib import Path
from unittest.mock import patch

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import SETUP, TEARDOWN, World
from src.test.unit.python.tools.w5_rank_evidence_fixtures import TERMINAL_V1, private, rank_world, write_private
from w5_heldout_cohort_markers import QUALIFICATION_HOME_MARKER
import w5_heldout_native_owner as owner
import w5_heldout_operational_caller as caller
from w5_rank_evidence_custody import JOURNAL
from w5_rank_terminal_observation import RankTerminalObserved

OTHER = "b" * 64


def _persist(*, plan=None, journal=True, tamper=False, raise_after=False):
    def persist(world, approved, evidence):
        scratch = world.root / "rank-scratch"
        rank_world(scratch, plan=plan or approved, journal=journal, terminal=TERMINAL_V1, evidence=evidence).persist()
        if tamper:
            (evidence / JOURNAL).chmod(0o644)
        if raise_after:
            raise ValueError("matched_input:w5_generated_guest_failure")
    return persist


def _run(world, evidence_root, persist=None, inputs=None):
    clock = iter(range(10_000))

    def run_guests(**kwargs):
        with kwargs["owned_runtime"] as lease:
            assert lease.rank_approval_sha256 == world.ranked[-1].identity()
            assert kwargs["evidence_root"] == evidence_root
            if persist is not None:
                persist(world, lease.rank_approval_sha256, kwargs["evidence_root"])
        world.events.append("dispatch-bound-guests")
        return b"terminal:" + world.grade_approvals[-1]("1" * 64, "2" * 64, "3" * 64).encode("ascii")

    def observe(current, *, inspect, port, postgres_uid):
        world.events.append("observe-endpoint")
        return world.live_endpoint

    read = caller.require_persisted_journal

    def require(*args, **kwargs):
        world.events.append("evidence-read")
        return read(*args, **kwargs)

    with patch.object(owner, "run_docker_native_study", run_guests), patch.object(owner, "observe_endpoint", observe), \
            patch.object(caller, "require_persisted_journal", require):
        return caller.run_operational_primary(
            inputs or world.inputs(), source=world.source, provisioner=world.provisioner(), engine=world.engine(),
            docker=Path("/fixture/docker"), socket=Path("/fixture/socket"), wait_timeout=1, controller_timeout=1,
            reply_timeout=5, now=lambda: float(next(clock)), pause=world.maintainer_pause, evidence_root=evidence_root)


def _world(tmp_path):
    world = World(tmp_path / "w").authorize()
    return world, private(world.root / "rank-evidence")


def test_the_persisted_journal_is_re_read_only_after_the_verified_teardown(tmp_path):
    world, evidence = _world(tmp_path)
    assert _run(world, evidence, _persist()) == b"terminal:" + b"1" * 64
    assert world.events == [*SETUP, "observe-endpoint", "bind-approved-controls", "dispatch-bound-guests", *TEARDOWN,
                            "evidence-read"]
    assert "database-removed" in TEARDOWN and (evidence / JOURNAL).is_file()


@pytest.mark.parametrize(("persist", "code"), (
    (None, "w5_rank_evidence_journal_required"),
    (_persist(journal=False), "w5_rank_evidence_journal_required"),
    (_persist(plan=OTHER), "w5_rank_evidence_journal_required"),
    (_persist(tamper=True), "w5_rank_evidence_member_mode"),
), ids=("empty", "no-journal", "other-plan", "tampered"))
def test_a_completed_run_without_the_approved_journal_refuses_after_teardown(tmp_path, persist, code):
    world, evidence = _world(tmp_path)
    with pytest.raises(ValueError, match=code):
        _run(world, evidence, persist)
    assert world.events[-1] == "evidence-read" and "database-removed" in world.events and len(world.spent()) == 1


def test_a_raising_owner_keeps_its_error_with_a_note_on_the_copies(tmp_path):
    """W5REC-R6b: after rank approval the spent attempt is observed (ruling H3); its cause keeps the owner's error and
    the copies note. The copied v1 terminal is never kept (refusal ``w5_rank_terminal_*``, never a complete rank)."""
    world, evidence = _world(tmp_path)
    with pytest.raises(RankTerminalObserved) as observed:
        _run(world, evidence, _persist(raise_after=True))
    cause = observed.value.__cause__
    assert isinstance(cause, ValueError) and "w5_generated_guest_failure" in str(cause)
    notes = cause.__notes__
    assert len([note for note in notes if note.startswith("w5_rank_evidence:")]) == 1
    assert "w5_rank_evidence:empty" not in notes and "evidence-read" not in world.events
    observation = observed.value.observation
    assert observation.observed_status == "technical_failure" and observation.ranked_slots is None
    assert observation.exposure == "ranks_produced_unopened" and str(observation.refusal).startswith("w5_rank_terminal_")
    (tmp_path / "again").mkdir()
    world, evidence = _world(tmp_path / "again")

    def fail(world, approved, evidence):
        raise ValueError("matched_input:w5_generated_guest_failure")
    with pytest.raises(RankTerminalObserved) as observed:
        _run(world, evidence, fail)
    assert observed.value.__cause__ is not None and "w5_rank_evidence:empty" in observed.value.__cause__.__notes__
    assert observed.value.observation.evidence_manifest_sha256 is None
    assert observed.value.observation.exposure == "ranks_produced_unopened"  # Empty copies after rank approval.


@pytest.mark.parametrize("case", ("not-empty", "ledger", "outbox", "inside-outbox", "home", "mode", "relative"))
def test_an_unusable_evidence_root_refuses_before_the_spend(tmp_path, case):
    world, evidence = _world(tmp_path)
    inputs = world.inputs()
    code = {"not-empty": "w5_heldout_evidence_root_not_empty", "home": "w5_heldout_qualification_home",
            "mode": "w5_authority_root_mode", "relative": "w5_heldout_evidence_root$"}.get(
        case, "w5_heldout_evidence_root_overlap")
    if case == "not-empty":
        write_private(evidence / "litter", b"")
    elif case in ("ledger", "outbox"):
        evidence = getattr(world, case)
    elif case == "inside-outbox":
        evidence = private(world.outbox / "rank-evidence")
    elif case == "home":
        (evidence / QUALIFICATION_HOME_MARKER).write_bytes(b"")
    elif case == "mode":
        evidence.chmod(0o750)
    with pytest.raises(ValueError, match=code):
        _run(world, "relative" if case == "relative" else evidence, _persist(), inputs)
    assert world.events == [] and not world.spent()


def test_an_evidence_root_inside_a_guest_root_refuses_before_any_guest(tmp_path):
    world, _evidence = _world(tmp_path)
    inputs = world.inputs()
    inside = private(world.mounts["grade"]["/assessment"].parent / "rank-evidence")
    world.mounts["grade"]["/assessment"] = inside
    with pytest.raises(RankTerminalObserved) as observed:
        _run(world, inside, _persist(), inputs)
    assert "dispatch-bound-guests" not in world.events
    # Refused inside provisioning, after the spend and before rank approval: null digests (ruling H3, rule J2).
    observation = observed.value.observation
    assert observation.refusal == "w5_heldout_evidence_guest_overlap" and observation.plan_sha256 is None
    assert observation.evidence_manifest_sha256 is None and observation.exposure == "none"
