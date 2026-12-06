"""Check the independently authorized grade view against closed rank custody."""

from collections.abc import Callable
from pathlib import Path

from common_lore_index.ops.config_records import OpsConfig
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_grade_process import MatchedGradePlan
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from retrieval_w5_matched_publications import GradeConfigurationBinding
from w5_native_custody_base import (
    ConfigurationEvidence, ConfigurationGrant, Owner, RankCustodyEvidence, RoleCustody, evidence_owners,
    verify_configuration,
)


def verify_grade_custody(
    plan: MatchedGradePlan, approved_plan_sha256: str, rank: MatchedLaunchPlan,
    rank_custody: RankCustodyEvidence, independently_observed_exit: RankExitEvidence,
    observed: RoleCustody, approved_scratch_owner: Owner,
    configuration: ConfigurationGrant, approved_configuration_sha256: str, load_config: Callable[[Path], OpsConfig],
) -> tuple[ConfigurationEvidence, OpsConfig]:
    require_match(type(plan) is MatchedGradePlan and type(rank) is MatchedLaunchPlan
                  and type(rank_custody) is RankCustodyEvidence
                  and rank_custody.plan_sha256 == rank.identity() == plan.ranking_plan_sha256
                  and plan.authority_owner == rank.grade_authority_owner
                  and rank.split_runtime is not None
                  and type(plan.grade_binding) is GradeConfigurationBinding
                  and plan.grade_binding.split_runtime == rank.split_runtime
                  and plan.operator_decision_sha256 == rank.operator_decision_sha256
                  and type(independently_observed_exit) is RankExitEvidence
                  and plan.rank_exit == independently_observed_exit, "w5_native_grade_approved_plan")
    require_match(plan.identity() == digest_value(approved_plan_sha256), "w5_native_grade_approved_plan")
    independently_observed_exit.verify(plan.ranking_plan_sha256, plan.ranking_terminal_sha256)
    split = rank.split_runtime
    assert split is not None
    rank_owners = rank_custody.evidence_owners
    require_match(len(rank_owners) == 4 and (rank_owners[0], rank_owners[1], rank_owners[3])
                  == (rank.attempt_owner, rank.evaluator_owner, rank.authority_owner)
                  and rank_custody.configuration.configuration_sha256 == split.rank.configuration_sha256,
                  "w5_native_rank_custody_plan")
    require_match(observed.command_sha256(approved_plan_sha256) == plan.runtime.command_sha256,
                  "w5_native_grade_command")
    require_match(evidence_owners(observed) == rank_custody.evidence_owners, "w5_native_rank_grade_continuity")
    private = tuple(observed.owners.get(root) for root in ("/grader", "/grade-authority", "/assessment"))
    require_match(private == (plan.grade_owner, plan.authority_owner, approved_scratch_owner)
                  and len(set((*private, *rank_custody.evidence_owners))) == 7, "w5_native_grade_guest_owners")
    grade, config = verify_configuration(observed, split.grade, configuration, approved_configuration_sha256, load_config)
    rank_config = rank_custody.configuration
    require_match(grade.credential_owner != rank_config.credential_owner
                  and grade.credential_sha256 != rank_config.credential_sha256
                  and rank_config.credential_sha256 not in grade.member_sha256
                  and grade.credential_sha256 not in rank_config.member_sha256, "w5_native_credential_separation")
    return grade, config
