"""Own the exact rank-to-grade lifecycle with one disposable runtime."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_grade_process import GraderRuntimeWitness
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_native_rank_exit_witness import (
    TERMINAL_V2, issue_rank_exit_evidence, issue_rank_terminal_evidence, rank_terminal_schema,
)
from w5_host_evidence_backing import host_evidence_identity
from w5_native_role_lifecycle import RoleCleanupUnverified, RoleExit, RoleOwnershipUnverified
from w5_rank_evidence_custody import bind_evidence_root, copy_rank_evidence
from w5_postgres_grade_transition import authorize_read_only_observer
from w5_restored_runtime_role_bindings import bind_grade_plan
from w5_retirement_issuer import ApprovedScope, derive_enrollment, verify_scope
from w5_role_command_envelope import role_command_template_sha256
from w5_separated_owner_handoff import run_separate_roles


TERMINAL_LIMIT = 16 * 1024
JOURNAL_LIMIT = 1024 * 1024


@dataclass(frozen=True, slots=True)
class NativeStudyRoots:
    rank_authority: Path
    grade_authority: Path
    attempt: Path
    assessment: Path | None = None


def _run_role(launch, template, plan, *, approved_sha256, image, phase, drive):
    started = None

    def owned_start(identifier):
        nonlocal started
        require_match(started is None and type(identifier) is str and re.fullmatch(r"[0-9a-f]{64}", identifier) is not None,
                      "w5_supervisor_role_start_identity")
        started = identifier
        result = drive(identifier)
        require_match(type(result) is bool, "w5_supervisor_role_interruption")
        return result

    exit_ = launch(template, plan, approved_plan_sha256=approved_sha256, interrupt=owned_start)
    require_match(started is not None and type(exit_) is RoleExit
                  and (exit_.identifier, exit_.image, exit_.phase) == (started, image, phase), "w5_supervisor_role_exit_identity")
    return exit_, (started, image, phase)


def _guest_exited(error: Exception) -> bool:
    """A role failure raised only after the lifecycle stopped and removed the guest; never a cleanup uncertainty."""
    return (not isinstance(error, (BaseExceptionGroup, RoleCleanupUnverified, RoleOwnershipUnverified))
            and getattr(error, "w5_unverified_role", None) is None)


def _read_grade_result(roots, grade, *, expected_grade, expected_journal, mode, approved_owner, guest_uid):
    require_match(host_evidence_identity(roots.grade_authority, guest_uid) == approved_owner,
                  "w5_supervisor_grade_authority")
    suffix = grade.ranking_plan_sha256 + ".json"
    raw = read_member(roots.grade_authority, "grade-terminal-" + suffix, max_bytes=TERMINAL_LIMIT)
    fields = ("schema", "mode", "grade_plan_sha256", "ranking_terminal_sha256", "journal_sha256", "status", "assessment")
    terminal = check_keys(strict_json(raw, maximum_bytes=TERMINAL_LIMIT), fields, "w5_supervisor_grade_terminal")
    require_match(raw == canonical_bytes(terminal) and terminal["schema"] == "cloe-w5-matched-grade-terminal-v1"
                  and terminal["mode"] == mode and terminal["status"] == "assessed" and type(terminal["assessment"]) is dict
                  and terminal["grade_plan_sha256"] == expected_grade
                  and terminal["ranking_terminal_sha256"] == grade.ranking_terminal_sha256
                  and terminal["journal_sha256"] == expected_journal, "w5_supervisor_grade_terminal")
    reservation = read_member(roots.grade_authority, "grade-reservation-" + suffix, max_bytes=TERMINAL_LIMIT)
    require_match(reservation == canonical_bytes({
        "schema": "cloe-w5-matched-grade-reservation-v1", "grade_plan_sha256": expected_grade,
        "ranking_terminal_sha256": grade.ranking_terminal_sha256, "journal_sha256": expected_journal,
    }), "w5_supervisor_grade_reservation")
    require_match(host_evidence_identity(roots.grade_authority, guest_uid) == approved_owner,
                  "w5_supervisor_grade_authority")
    return raw


def run_native_supervisor(
    *, runtime, owned_runtime, roots, rank_plan, rank_approval_sha256, rank_template, load_grade_template, launch,
    drive_rank, exact_container_absent, verify_worker_cleanup,
    open_database_supervisor, database_route, catalog_identity, verify_owned_database, verify_observer,
    observe_grade_database_sha256, await_grade_authorization, load_grade_plan, reviewed_grade_source, reviewed_grade_owner,
    retirement_approval: ApprovedScope | None = None, observe_retirement_attachment_sha256=None,
    evidence_root: Path | None = None,
):
    """Connect owned Docker roles, independent grade authorization and terminal evidence.

    With ``evidence_root`` (W5 recovery spec section 3.3), the rank journal and its event chain are copied there
    after the rank guest exits and before any root is torn down; a raising rank role is still copied, best effort,
    once its lifecycle has removed the guest, and its own error is re-raised unchanged.

    A v2 (non-complete) terminal with persisted evidence goes to ``issue_rank_terminal_evidence`` (phase R3b) and the
    run returns that witness record with no grade step (section 3.4); every other terminal, including a v2 terminal
    without an evidence root, goes to the unchanged ``issue_rank_exit_evidence``, which accepts only v1 complete.
    """
    require_match(type(roots) is NativeStudyRoots and type(rank_plan) is MatchedLaunchPlan and rank_plan.split_runtime is not None
                  and rank_plan.identity() == digest_value(rank_approval_sha256), "w5_supervisor_rank_plan")
    if rank_plan.mode == "held_out":
        require_match(type(retirement_approval) is ApprovedScope and callable(observe_retirement_attachment_sha256),
                      "w5_supervisor_retirement_approval_required")
    else:
        require_match(retirement_approval is None and observe_retirement_attachment_sha256 is None,
                      "w5_supervisor_synthetic_retirement_approval")
    rank_sha = rank_plan.identity()
    guest_uid = runtime.uid
    host_rank_owner = host_evidence_identity(roots.rank_authority, guest_uid)
    host_grade_owner = host_evidence_identity(roots.grade_authority, guest_uid)
    host_attempt_owner = host_evidence_identity(roots.attempt, guest_uid)
    require_match(len({host_rank_owner, host_grade_owner, host_attempt_owner}) == 3, "w5_supervisor_host_root_alias")
    require_match(not any(roots.rank_authority.iterdir()) and not any(roots.grade_authority.iterdir()),
                  "w5_supervisor_stale_authority")
    evidence_identity = None if evidence_root is None else bind_evidence_root(
        evidence_root, avoid=(roots.rank_authority, roots.grade_authority, roots.attempt))
    grade_source = digest_value(reviewed_grade_source)
    image, phase = runtime.image, runtime.phase
    observed_rank_id: str | None = None
    rank_journal = None
    grade_approval = None
    grade_template = None

    def check_rank_cleanup():
        return observed_rank_id is not None and exact_container_absent(observed_rank_id) is True and verify_worker_cleanup() is True

    def require_fresh_authority(root, owner):
        require_match(host_evidence_identity(root, guest_uid) == owner and not any(root.iterdir())
                      and host_evidence_identity(root, guest_uid) == owner, "w5_supervisor_stale_authority")

    def journal_sha256():
        require_match(host_evidence_identity(roots.attempt, guest_uid) == host_attempt_owner,
                      "w5_supervisor_rank_attempt")
        raw = read_member(roots.attempt, "ranking/matched-ranking.json", max_bytes=JOURNAL_LIMIT)
        require_match(host_evidence_identity(roots.attempt, guest_uid) == host_attempt_owner,
                      "w5_supervisor_rank_attempt")
        return sha256(raw).hexdigest()

    def persist_rank_evidence():
        if evidence_root is not None and evidence_identity is not None:
            return copy_rank_evidence(
                evidence_root=evidence_root, evidence_identity=evidence_identity, attempt=roots.attempt,
                attempt_identity=host_attempt_owner, authority=roots.rank_authority,
                authority_identity=host_rank_owner, plan_sha256=rank_sha,
            )
        return None

    def close_rank(plan):
        nonlocal observed_rank_id, rank_journal
        require_fresh_authority(roots.rank_authority, host_rank_owner)
        require_fresh_authority(roots.attempt, host_attempt_owner)
        try:
            exit_, owner = _run_role(
                launch, rank_template, plan, approved_sha256=rank_sha, image=image, phase=phase, drive=drive_rank,
            )
        except Exception as error:
            if _guest_exited(error):
                try:
                    persist_rank_evidence()
                except Exception as failure:
                    error.add_note("w5_supervisor_rank_evidence_unpersisted:" + type(failure).__name__)
            raise
        observed_rank_id = owner[0]
        evidence = persist_rank_evidence()
        if evidence is not None and evidence.terminal_sha256 is not None \
                and rank_terminal_schema(roots.rank_authority, rank_sha) == TERMINAL_V2:
            return issue_rank_terminal_evidence(
                exit_, approved_container=owner, plan=plan, approved_plan_sha256=rank_sha,
                authority=roots.rank_authority, host_authority_owner=host_rank_owner, guest_uid=guest_uid,
                verify_rank_and_worker_cleanup=check_rank_cleanup, evidence=evidence,
                grade_authority=roots.grade_authority, assessment=roots.assessment,
            )

        def observe_journal():
            nonlocal rank_journal
            rank_journal = journal_sha256()
            return rank_journal

        return issue_rank_exit_evidence(
            exit_, approved_container=owner, plan=plan, approved_plan_sha256=rank_sha, authority=roots.rank_authority,
            host_authority_owner=host_rank_owner, guest_uid=guest_uid, verify_rank_and_worker_cleanup=check_rank_cleanup,
            observe_journal_sha256=observe_journal,
        )

    def terminal_sha256():
        require_match(host_evidence_identity(roots.rank_authority, guest_uid) == host_rank_owner,
                      "w5_supervisor_rank_authority")
        raw = read_member(roots.rank_authority, f"terminal-{rank_sha}.json", max_bytes=TERMINAL_LIMIT)
        require_match(host_evidence_identity(roots.rank_authority, guest_uid) == host_rank_owner,
                      "w5_supervisor_rank_authority")
        return sha256(raw).hexdigest()

    def bind_rank():
        if retirement_approval is not None:
            verify_scope(retirement_approval, route=database_route, plan=rank_plan, catalog_identity=catalog_identity,
                         observed_attachment_sha256=observe_retirement_attachment_sha256())
        return rank_plan

    def transition(plan, observed, terminal):
        enrollment_raw: bytes | None = None
        enrollment_sha256: str | None = None
        if retirement_approval is not None:
            enrollment_raw, enrollment_sha256 = derive_enrollment(
                retirement_approval, route=database_route, plan=plan, rank_exit=observed,
                observed_terminal_sha256=terminal, observed_attachment_sha256=observe_retirement_attachment_sha256(),
            )
        with open_database_supervisor() as connection:
            authorize_read_only_observer(connection, route=database_route, plan=plan, rank_exit=observed,
                                         independently_observed_terminal_sha256=terminal, catalog_identity=catalog_identity,
                                         verify_owned_database=verify_owned_database, verify_observer=verify_observer,
                                         writer_enrollment_raw=enrollment_raw,
                                         writer_enrollment_sha256=enrollment_sha256)

    def authorize(observed, terminal, database):
        nonlocal grade_approval
        grade_approval = digest_value(await_grade_authorization(observed, terminal, database))
        return grade_approval

    def resolve_grade_runtime():
        nonlocal grade_template
        require_match(grade_approval is not None and grade_template is None, "w5_supervisor_grade_template_state")
        template = load_grade_template()
        require_match(type(template) is tuple and len(template) == 14 and all(type(part) is str for part in template)
                      and template[:3] == ("-I", "-B", "-c") and template[4:6] == ("grade", "sha256:" + grade_source)
                      and template[6::2] == ("--policy-sha256", "--mode", "--plan-sha256", "--credential-file")
                      and template[9] == rank_plan.mode and template[11] == "<approved-plan>" and template != rank_template,
                      "w5_supervisor_grade_template")
        grade_template = template
        return GraderRuntimeWitness(grade_source, role_command_template_sha256(template),
                                    rank_plan.runtime.runtime_archive_sha256)

    def close_grade(grade):
        require_match(grade_approval is not None and grade_template is not None and rank_journal == journal_sha256()
                      and grade.ranking_terminal_sha256 == terminal_sha256(), "w5_supervisor_rank_readback_drift")
        require_fresh_authority(roots.grade_authority, host_grade_owner)
        exit_, owner = _run_role(
            launch, grade_template, grade, approved_sha256=grade_approval, image=image, phase=phase,
            drive=lambda _: False,
        )
        require_match(type(exit_.exit_code) is int and exit_.exit_code == 0 and exit_.oom_killed is False
                      and exit_.interrupted is False and exact_container_absent(owner[0]) is True,
                      "w5_supervisor_grade_exit")
        return _read_grade_result(roots, grade, expected_grade=grade_approval, expected_journal=rank_journal,
                                  mode=rank_plan.mode, approved_owner=host_grade_owner, guest_uid=guest_uid)

    return run_separate_roles(
        owned_runtime=owned_runtime, bind_rank=bind_rank, start_and_close_rank=close_rank,
        verify_post_rank_cleanup=check_rank_cleanup, observe_terminal_sha256=terminal_sha256,
        prepare_grade_database=transition, observe_grade_database_sha256=observe_grade_database_sha256,
        await_grade_authorization=authorize, load_grade_plan=load_grade_plan, bind_grade=bind_grade_plan,
        resolve_grade_runtime=resolve_grade_runtime, reviewed_grade_owner=reviewed_grade_owner, run_owned_grade=close_grade,
    )
