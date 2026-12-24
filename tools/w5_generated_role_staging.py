"""Gate the shared rank staging and grade release to the generated cohorts.

The cohort-neutral bodies live in ``w5_heldout_role_staging``; grade controls are written only after the
independent grade approval matches the issued plan.
"""

from retrieval_w5_matched_inputs import require_match
from w5_heldout_prepare_primary import PreparedPrimary
from w5_heldout_role_staging import (
    ObservedGuestOwnership,
    ReleaseInputs,
    bind_grade_release,
    bind_heldout_grade_release,
    stage_heldout_rank,
    stage_rank,
)
from w5_native_qualification_authority import require_native_qualification_commitment

__all__ = (
    "ObservedGuestOwnership", "ReleaseInputs", "bind_generated_grade_release",
    "bind_native_qualification_grade_release", "stage_generated_rank", "stage_native_qualification_rank",
)


def stage_generated_rank(
    *, fixture, files, program, owners, release, decision_sha256, protocol_sha256, guest_uid, guest_gid,
):
    """Use the measured guest owners and separate database grants for the rank plan."""
    return stage_rank(
        mounts=fixture.mounts, commitment=fixture.inputs.commitment, database_roles=fixture.database_roles,
        files=files, program=program, owners=owners, release=release,
        decision_sha256=decision_sha256, protocol_sha256=protocol_sha256,
        guest_uid=guest_uid, guest_gid=guest_gid, prepared_primary=None,
    )


def stage_native_qualification_rank(
    *, fixture, files, program, owners, release, prepared_primary: PreparedPrimary, guest_uid, guest_gid,
    expected_measurement_sha256=None,
):
    """Issue operational-shaped rank controls only for an exact generated qualification cohort.

    ``expected_measurement_sha256`` (W5REC-R7) is the approved plan's expected digest; absent, nothing changes.
    """
    require_native_qualification_commitment(fixture.inputs.commitment)
    require_match(type(prepared_primary) is PreparedPrimary, "w5_qualification_primary")
    return stage_heldout_rank(
        mounts=fixture.mounts, commitment=fixture.inputs.commitment, database_roles=fixture.database_roles,
        files=files, program=program, owners=owners, release=release, prepared_primary=prepared_primary,
        guest_uid=guest_uid, guest_gid=guest_gid, expected_measurement_sha256=expected_measurement_sha256,
    )


def bind_generated_grade_release(
    *, fixture, files, program, owners, rank, rank_approval_sha256, approve_grade, guest_uid, guest_gid,
):
    """Issue the exact successor controls after rank exit and a distinct grade authorization."""
    return bind_grade_release(
        mounts=fixture.mounts, database_roles=fixture.database_roles, files=files, program=program, owners=owners,
        rank=rank, rank_approval_sha256=rank_approval_sha256, approve_grade=approve_grade,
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
    return bind_heldout_grade_release(
        mounts=fixture.mounts, commitment=fixture.inputs.commitment, database_roles=fixture.database_roles,
        files=files, program=program, owners=owners, rank=rank, rank_approval_sha256=rank_approval_sha256,
        approve_grade=approve_grade, prepared_primary=prepared_primary, guest_uid=guest_uid, guest_gid=guest_gid,
    )
