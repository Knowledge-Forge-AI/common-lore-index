"""Prepare rank controls and release grade only after independent approval."""

from dataclasses import asdict, dataclass
from hashlib import sha256
from typing import Literal

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_authority import SplitRuntimeAuthority
from retrieval_w5_matched_grade_process import GraderRuntimeWitness
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from w5_generated_grade_predecessor import read_generated_grade_predecessor
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_host_evidence_backing import host_evidence_identity
from w5_heldout_prepare_primary import PreparedPrimary
from w5_native_qualification_authority import require_native_qualification_commitment
from w5_native_control_issuer import issue_grade_controls, issue_rank_controls


Owner = tuple[int, int]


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


def stage_generated_rank(
    *, fixture, files, program, owners, release, decision_sha256, protocol_sha256, guest_uid, guest_gid,
):
    """Use the measured guest owners and separate database grants for the rank plan."""
    return _stage_rank(
        fixture=fixture, files=files, program=program, owners=owners, release=release,
        decision_sha256=decision_sha256, protocol_sha256=protocol_sha256,
        guest_uid=guest_uid, guest_gid=guest_gid, prepared_primary=None,
    )


def stage_native_qualification_rank(
    *, fixture, files, program, owners, release, prepared_primary: PreparedPrimary, guest_uid, guest_gid,
):
    """Issue operational-shaped rank controls only for the exact generated cohort."""
    require_native_qualification_commitment(fixture.inputs.commitment)
    require_match(type(prepared_primary) is PreparedPrimary, "w5_qualification_primary")
    return _stage_rank(
        fixture=fixture, files=files, program=program, owners=owners, release=release,
        decision_sha256=prepared_primary.activation.decision_sha256.removeprefix("sha256:"),
        protocol_sha256=prepared_primary.runtime.pins["protocol"].removeprefix("sha256:"),
        guest_uid=guest_uid, guest_gid=guest_gid, prepared_primary=prepared_primary,
    )


def _stage_rank(
    *, fixture, files, program, owners, release, decision_sha256, protocol_sha256,
    guest_uid, guest_gid, prepared_primary,
):
    require_match(type(owners) is ObservedGuestOwnership and type(release) is ReleaseInputs,
                  "w5_generated_rank_inputs")
    owners.verify()
    rank = fixture.database_roles["rank"]
    grade = fixture.database_roles["grade"]
    split = SplitRuntimeAuthority(rank.authority, grade.authority, digest_value(release.wheel_sha256))
    runtime = MatchedRuntimeWitness(
        program.source_manifest_sha256,
        sha256(program.bootstrap).hexdigest(),  # Replaced by the issued command commitment before publication.
        release.worker_source_sha256, release.artifact_profile_sha256, release.requirements_sha256,
        release.archive_sha256, sha256(files.recipe).hexdigest(),
    )
    controls = fixture.mounts["rank"]["/controls"]
    writer = bind_guest_member_publisher(controls, guest_uid=guest_uid, guest_gid=guest_gid, maximum=1024 * 1024)
    return issue_rank_controls(
        controls, publish=writer, files=files, program=program,
        configuration=rank.configuration_grant(owners.rank_configuration), commitment=fixture.inputs.commitment,
        split=split, decision=decision_sha256, protocol=protocol_sha256, runtime=runtime,
        attempt_owner=owners.attempt, evaluator_owner=owners.evaluator, authority_owner=owners.rank_authority,
        grade_authority_owner=owners.grade_authority, prepared_primary=prepared_primary,
    )


def bind_generated_grade_release(
    *, fixture, files, program, owners, rank, rank_approval_sha256, approve_grade, guest_uid, guest_gid,
):
    """Issue the exact successor controls after rank exit and a distinct grade authorization."""
    return _bind_grade_release(
        fixture=fixture, files=files, program=program, owners=owners, rank=rank,
        rank_approval_sha256=rank_approval_sha256, approve_grade=approve_grade,
        guest_uid=guest_uid, guest_gid=guest_gid, prepared_primary=None,
    )


def bind_native_qualification_grade_release(
    *, fixture, files, program, owners, rank, rank_approval_sha256, approve_grade,
    guest_uid, guest_gid, prepared_primary: PreparedPrimary,
):
    """Bind a separate approval for the generated cohort after rank retirement."""
    require_native_qualification_commitment(fixture.inputs.commitment)
    require_match(type(prepared_primary) is PreparedPrimary and rank.commitment == fixture.inputs.commitment
                  and rank.mode == "held_out", "w5_qualification_grade_rank")
    return _bind_grade_release(
        fixture=fixture, files=files, program=program, owners=owners, rank=rank,
        rank_approval_sha256=rank_approval_sha256, approve_grade=approve_grade,
        guest_uid=guest_uid, guest_gid=guest_gid, prepared_primary=prepared_primary,
    )


def _bind_grade_release(
    *, fixture, files, program, owners, rank, rank_approval_sha256, approve_grade,
    guest_uid, guest_gid, prepared_primary,
):
    require_match(type(owners) is ObservedGuestOwnership and type(rank) is MatchedLaunchPlan
                  and rank.identity() == digest_value(rank_approval_sha256)
                  and rank.split_runtime is not None, "w5_generated_grade_release_rank")
    owners.verify()
    require_match((owners.attempt, owners.evaluator, owners.rank_authority, owners.grade_authority)
                  == (rank.attempt_owner, rank.evaluator_owner, rank.authority_owner, rank.grade_authority_owner),
                  "w5_generated_grade_release_rank")
    rank_mounts, grade_mounts = fixture.mounts["rank"], fixture.mounts["grade"]
    controls = grade_mounts["/controls"]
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
        plan, template = issue_grade_controls(
            controls, publish=writer, rank=rank, rank_exit=rank_exit, already_admitted_rank_sha256=rank_approval_sha256,
            observed_terminal_sha256=terminal, files=files, program=program,
            configuration=fixture.database_roles["grade"].configuration_grant(owners.grade_configuration),
            rank_custody_sha256=predecessor.rank_custody_sha256, assessment_owner=owners.assessment,
            grade_owner=owners.grader, grade_binding=predecessor.binding, runtime=runtime,
            prepared_primary=prepared_primary,
        )
        expected = plan.identity()
        evidence = digest_value(approve_grade(expected, terminal, database))
        require_match(evidence == expected, "w5_generated_grade_release_approval")
        released = sha256(canonical_bytes(asdict(plan))).hexdigest(), template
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
