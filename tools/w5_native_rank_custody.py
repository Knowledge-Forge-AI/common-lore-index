"""Check custody for the rank role without importing grader code."""

from collections.abc import Callable
from pathlib import Path

from common_lore_index.ops.config_records import OpsConfig
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_native_custody_base import (
    ConfigurationGrant, RankCustodyEvidence, RoleCustody, evidence_owners, verify_configuration,
)


def verify_rank_custody(
    plan: MatchedLaunchPlan, approved_plan_sha256: str, observed: RoleCustody,
    configuration: ConfigurationGrant, approved_configuration_sha256: str, load_config: Callable[[Path], OpsConfig],
) -> tuple[RankCustodyEvidence, OpsConfig]:
    require_match(type(plan) is MatchedLaunchPlan and plan.identity() == digest_value(approved_plan_sha256)
                  and plan.split_runtime is not None, "w5_native_rank_approved_plan")
    split = plan.split_runtime
    assert split is not None
    require_match(observed.command_sha256(approved_plan_sha256) == plan.runtime.command_sha256,
                  "w5_native_rank_command")
    require_match(tuple(observed.owners.get(root) for root in ("/attempt", "/evaluator", "/rank-authority"))
                  == (plan.attempt_owner, plan.evaluator_owner, plan.authority_owner), "w5_native_rank_guest_owners")
    evidence, config = verify_configuration(observed, split.rank, configuration, approved_configuration_sha256, load_config)
    return RankCustodyEvidence(plan.identity(), evidence_owners(observed), evidence), config
