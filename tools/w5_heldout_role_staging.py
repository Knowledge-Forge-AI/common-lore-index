"""Stage rank controls and release grade controls only after independent grade approval.

Cohort-neutral: this module imports no test support and no qualification module, so the operational held-out
caller may reach it. Cohort-gated wrappers live in ``w5_generated_role_staging``.
"""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_authority import SplitRuntimeAuthority
from retrieval_w5_matched_grade_process import GraderRuntimeWitness
from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from w5_generated_grade_predecessor import read_generated_grade_predecessor
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_host_evidence_backing import host_evidence_identity
from w5_heldout_prepare_primary import PreparedPrimary
from w5_native_control_issuer import issue_grade_controls, issue_rank_controls


Owner = tuple[int, int]
Mounts = Mapping[str, Mapping[str, Path]]


@dataclass(frozen=True, slots=True)
class ObservedGuestOwnership:
    attempt: Owner
    evaluator: Owner
    rank_authority: Owner
    grade_authority: Owner
    rank_configuration: Owner
    grade_configuration: Owner
    grader: Owner
    assessment: Owner

    def verify(self):
        values = (self.attempt, self.evaluator, self.rank_authority, self.grade_authority, self.rank_configuration,
                  self.grade_configuration, self.grader, self.assessment)
        require_match(all(type(owner) is tuple and len(owner) == 2 and all(type(value) is int for value in owner)
                          and owner[0] >= 0 and owner[1] > 0 for owner in values)
                      and len(set(values)) == len(values), "w5_generated_role_owners")


@dataclass(frozen=True, slots=True)
class ReleaseInputs:
    archive_sha256: str
    wheel_sha256: str
    worker_source_sha256: str
    artifact_profile_sha256: str
    requirements_sha256: str


def stage_heldout_rank(
    *, mounts: Mounts, commitment: InputCommitment, database_roles: Mapping[str, Any], files, program, owners,
    release, prepared_primary: PreparedPrimary, guest_uid, guest_gid, expected_measurement_sha256: str | None = None,
):
    """Issue held_out rank controls bound to the reserved primary's decision and protocol.

    ``expected_measurement_sha256`` is the optional plan field of spec section 3.1 (W5REC-R7); absent, the issued
    plan is unchanged.
    """
    require_match(type(prepared_primary) is PreparedPrimary, "w5_heldout_staging_primary")
    return stage_rank(
        mounts=mounts, commitment=commitment, database_roles=database_roles, files=files, program=program,
        owners=owners, release=release,
        decision_sha256=prepared_primary.activation.decision_sha256.removeprefix("sha256:"),
        protocol_sha256=prepared_primary.runtime.pins["protocol"].removeprefix("sha256:"),
        guest_uid=guest_uid, guest_gid=guest_gid, prepared_primary=prepared_primary,
        expected_measurement_sha256=expected_measurement_sha256,
    )


def stage_rank(
    *, mounts, commitment, database_roles, files, program, owners, release, decision_sha256, protocol_sha256,
    guest_uid, guest_gid, prepared_primary, expected_measurement_sha256: str | None = None,
):
    """Use the measured guest owners and separate database grants for the rank plan."""
    require_match(type(owners) is ObservedGuestOwnership and type(release) is ReleaseInputs,
                  "w5_generated_rank_inputs")
    owners.verify()
    rank = database_roles["rank"]
    grade = database_roles["grade"]
    split = SplitRuntimeAuthority(rank.authority, grade.authority, digest_value(release.wheel_sha256))
    runtime = MatchedRuntimeWitness(
        program.source_manifest_sha256,
        sha256(program.bootstrap).hexdigest(),  # Replaced by the issued command commitment before publication.
        release.worker_source_sha256, release.artifact_profile_sha256, release.requirements_sha256,
        release.archive_sha256, sha256(files.recipe).hexdigest(),
    )
    controls = mounts["rank"]["/controls"]
    writer = bind_guest_member_publisher(controls, guest_uid=guest_uid, guest_gid=guest_gid, maximum=1024 * 1024)
    return issue_rank_controls(
        controls, publish=writer, files=files, program=program,
        configuration=rank.configuration_grant(owners.rank_configuration), commitment=commitment,
        split=split, decision=decision_sha256, protocol=protocol_sha256, runtime=runtime,
        attempt_owner=owners.attempt, evaluator_owner=owners.evaluator, authority_owner=owners.rank_authority,
        grade_authority_owner=owners.grade_authority, prepared_primary=prepared_primary,
        expected_measurement_sha256=expected_measurement_sha256,
    )


def bind_heldout_grade_release(
    *, mounts: Mounts, commitment: InputCommitment, database_roles: Mapping[str, Any], files, program, owners, rank,
    rank_approval_sha256, approve_grade, prepared_primary: PreparedPrimary, guest_uid, guest_gid,
    deferred_program=None, disclose=None,
):
    """Bind a separate grade approval for the reserved held_out rank after its retirement."""
    require_match(type(prepared_primary) is PreparedPrimary and type(rank) is MatchedLaunchPlan
                  and rank.commitment == commitment and rank.mode == "held_out", "w5_heldout_staging_grade_rank")
    return bind_grade_release(
        mounts=mounts, database_roles=database_roles, files=files, program=program, owners=owners, rank=rank,
        rank_approval_sha256=rank_approval_sha256, approve_grade=approve_grade,
        guest_uid=guest_uid, guest_gid=guest_gid, prepared_primary=prepared_primary,
        deferred_program=deferred_program, disclose=disclose,
    )


def bind_grade_release(
    *, mounts, database_roles, files, program, owners, rank, rank_approval_sha256, approve_grade,
    guest_uid, guest_gid, prepared_primary, deferred_program=None, disclose=None,
):
    """Issue grade controls in memory, and write them only after the grade approval matches the issued plan.

    No failure before approval, including a refused or substituted approval, leaves a grade plan, rank exit
    or entry policy in the grade controls root. The members are written in the issuer's order, so
    ``grade-plan.json`` is written last and never exists without the controls issued with it.

    With a ``deferred_program`` (the operational path), the grade program is not on the grade roots yet:
    issuance reads only the program digests under ``deferred_program.issue_root``, and the program is staged onto
    the grade roots only after the approval matched, before the pending controls are written. ``disclose``, if
    given, receives the per-run values the grade plan embeds (digests only) before the approval is requested.
    """
    require_match(type(owners) is ObservedGuestOwnership and type(rank) is MatchedLaunchPlan
                  and rank.identity() == digest_value(rank_approval_sha256)
                  and rank.split_runtime is not None, "w5_generated_grade_release_rank")
    owners.verify()
    require_match((owners.attempt, owners.evaluator, owners.rank_authority, owners.grade_authority)
                  == (rank.attempt_owner, rank.evaluator_owner, rank.authority_owner, rank.grade_authority_owner),
                  "w5_generated_grade_release_rank")
    rank_mounts, grade_mounts = mounts["rank"], mounts["grade"]
    controls = grade_mounts["/controls"]
    issue_root = controls if deferred_program is None else deferred_program.issue_root
    authority, attempt = rank_mounts["/rank-authority"], rank_mounts["/attempt"]
    host_authority_owner = host_evidence_identity(authority, guest_uid)
    host_attempt_owner = host_evidence_identity(attempt, guest_uid)
    writer = bind_guest_member_publisher(controls, guest_uid=guest_uid, guest_gid=guest_gid, maximum=1024 * 1024)
    runtime = GraderRuntimeWitness(program.source_manifest_sha256, sha256(program.bootstrap).hexdigest(),
                                   rank.runtime.runtime_archive_sha256)
    # The caller's prepared primary fixes the rank mode exactly as the control issuer admitted it.
    expected_mode: Literal["synthetic", "held_out"] = "synthetic" if prepared_primary is None else "held_out"
    entered = False
    released = None

    def authorize(rank_exit, terminal_sha256, database_sha256):
        nonlocal entered, released
        require_match(not entered, "w5_generated_grade_release_replay")
        entered = True
        terminal = digest_value(terminal_sha256)
        database = digest_value(database_sha256)
        rank_exit.verify(rank_approval_sha256, terminal)
        predecessor = read_generated_grade_predecessor(
            authority=authority, attempt=attempt, host_authority_owner=host_authority_owner,
            host_attempt_owner=host_attempt_owner, guest_uid=guest_uid, rank=rank, rank_exit=rank_exit,
            mode=expected_mode,
        )
        pending: list[tuple[str, bytes]] = []
        configuration = database_roles["grade"].configuration_grant(owners.grade_configuration)
        plan, template = issue_grade_controls(
            issue_root, publish=lambda name, raw: pending.append((name, raw)), rank=rank, rank_exit=rank_exit,
            already_admitted_rank_sha256=rank_approval_sha256, observed_terminal_sha256=terminal, files=files,
            program=program, configuration=configuration,
            rank_custody_sha256=predecessor.rank_custody_sha256, assessment_owner=owners.assessment,
            grade_owner=owners.grader, grade_binding=predecessor.binding, runtime=runtime,
            prepared_primary=prepared_primary,
        )
        expected = plan.identity()
        plan_raw = canonical_bytes(asdict(plan))
        require_match(pending[-1:] == [("grade-plan.json", plan_raw)], "w5_generated_grade_release_order")
        if disclose is not None:
            disclose(plan_sha256=expected, terminal_sha256=terminal, database_sha256=database,
                     rank_custody_sha256=predecessor.rank_custody_sha256,
                     publication_pair_sha256=predecessor.binding.ranked_pair_sha256, configuration=configuration)
        evidence = digest_value(approve_grade(expected, terminal, database))
        require_match(evidence == expected, "w5_generated_grade_release_approval")
        if deferred_program is not None:
            deferred_program.stage()
        for name, raw in pending:
            writer(name, raw)
        released = sha256(plan_raw).hexdigest(), template
        return expected

    def load_plan():
        require_match(released is not None, "w5_generated_grade_release_unapproved")
        assert released is not None
        return read_member(controls, "grade-plan.json", max_bytes=1024 * 1024, expected_sha256="sha256:" + released[0])

    def load_template():
        require_match(released is not None, "w5_generated_grade_release_unapproved")
        assert released is not None
        return released[1]

    return authorize, load_plan, load_template
