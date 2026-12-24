"""Bind W5 role plans to the verified release runtime before any data mount."""

from typing import Literal

from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_grade_plan import decode_grading_plan
from retrieval_w5_matched_grade_process import GraderRuntimeWitness, MatchedGradePlan
from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from retrieval_w5_matched_rank_plan import decode_ranking_plan


def bind_rank_plan(
    raw: bytes,
    *,
    approved_plan_sha256: str,
    mode: Literal["synthetic", "held_out"],
    commitment: InputCommitment,
    reviewed_runtime: MatchedRuntimeWitness,
    restored_archive_sha256: str,
    release_wheel_sha256: str,
    operator_decision_sha256: str,
    protocol_sha256: str,
) -> MatchedLaunchPlan:
    plan = decode_ranking_plan(raw, expected_plan_sha256=approved_plan_sha256, mode=mode)
    require_match(plan.commitment == commitment and plan.runtime == reviewed_runtime,
                  "owner_rank_inputs_and_runtime")
    require_match(plan.runtime.runtime_archive_sha256 == digest_value(restored_archive_sha256),
                  "owner_rank_runtime_archive")
    require_match(plan.operator_decision_sha256 == digest_value(operator_decision_sha256)
                  and plan.protocol_sha256 == digest_value(protocol_sha256),
                  "owner_rank_decision_and_protocol")
    require_match(plan.split_runtime is not None
                  and plan.split_runtime.release_artifact_sha256 == digest_value(release_wheel_sha256),
                  "owner_rank_release_wheel")
    return plan


def bind_grade_plan(
    raw: bytes,
    *,
    independently_approved_grade_sha256: str,
    rank_plan: MatchedLaunchPlan,
    observed_exit: RankExitEvidence,
    reviewed_runtime: GraderRuntimeWitness,
    reviewed_grade_owner: tuple[int, int],
) -> MatchedGradePlan:
    rank_identity = rank_plan.identity()
    grade = decode_grading_plan(
        raw, expected_plan_sha256=independently_approved_grade_sha256,
        expected_ranking_sha256=rank_identity,
    )
    verify_grade_plan(grade, rank_plan=rank_plan, observed_exit=observed_exit,
                      reviewed_runtime=reviewed_runtime, reviewed_grade_owner=reviewed_grade_owner)
    return grade


def verify_grade_plan(
    grade: MatchedGradePlan, *, rank_plan: MatchedLaunchPlan, observed_exit: RankExitEvidence,
    reviewed_runtime: GraderRuntimeWitness, reviewed_grade_owner: tuple[int, int],
) -> None:
    """Verify the decoded grade plan against the observed runtime and rank exit."""
    rank_identity = rank_plan.identity()
    observed_exit.verify(rank_identity, observed_exit.ranking_terminal_sha256)
    require_match(grade.ranking_plan_sha256 == rank_identity, "owner_grade_rank_plan")
    require_match(grade.runtime == reviewed_runtime and grade.rank_exit == observed_exit
                  and grade.ranking_terminal_sha256 == observed_exit.ranking_terminal_sha256,
                  "owner_grade_runtime_and_rank_exit")
    require_match(grade.runtime.runtime_sha256 == rank_plan.runtime.runtime_archive_sha256,
                  "owner_grade_runtime_archive")
    require_match(grade.grade_owner not in {rank_plan.attempt_owner, rank_plan.evaluator_owner,
                                           rank_plan.authority_owner, rank_plan.grade_authority_owner},
                  "owner_grade_custody_alias")
    require_match(grade.authority_owner == rank_plan.grade_authority_owner
                  and grade.grade_owner == reviewed_grade_owner
                  and grade.operator_decision_sha256 == rank_plan.operator_decision_sha256
                  and rank_plan.split_runtime is not None
                  and grade.grade_binding is not None
                  and grade.grade_binding.split_runtime == rank_plan.split_runtime,
                  "owner_grade_split_authority")
