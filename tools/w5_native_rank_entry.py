"""Entrypoint for the bounded rank role with no grading imports."""

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_launch import MatchedRuntimeWitness, run_matched_ranking
from retrieval_w5_matched_rank_plan import read_ranking_plan
from w5_native_custody_base import RoleCustody
from w5_native_entry_base import (
    ATTEMPT, CONTROLS, EVALUATOR, PUBLICATIONS, RANK_AUTHORITY, WORKER_AUTHORITY, WORKER_EXCHANGE,
    EntryPolicy, observe_role,
)
from w5_native_rank_custody import verify_rank_custody
from w5_rank_custody_envelope import publish_rank_custody


def execute_rank(
    *, command: tuple[str, ...], command_owner: RoleCustody,
    approved_plan_sha256: str, mode: Literal["synthetic", "held_out"],
    policy: EntryPolicy, approved_policy_sha256: str,
    observe_runtime: Callable[[], MatchedRuntimeWitness], open_runtime: Callable,
    cleanup_verified: Callable[[], bool], observe_rank_authority: Callable, observe_release_artifact: Callable[[], str],
):
    """Bind rank custody to the command adapter's original observed owner."""
    require_match(type(policy) is EntryPolicy, "w5_entry_policy")
    policy.verify(approved_policy_sha256, "rank")
    require_match(type(command_owner) is RoleCustody and observe_role("rank", command) == command_owner,
                  "w5_rank_entry_command_owner")
    plan = read_ranking_plan(CONTROLS, expected_plan_sha256=approved_plan_sha256, mode=mode)

    def read_postgres_config(root: Path) -> OpsConfig:
        config = load_graph_registry_config_home(root)
        if type(config) is not OpsConfig:
            raise ValueError("matched_input:w5_rank_entry_postgres_config")
        return config

    def observe_custody():
        current = observe_role("rank", command)
        require_match(current == command_owner, "w5_rank_entry_mount_drift")
        return verify_rank_custody(
            plan, approved_plan_sha256, current, policy.configuration, policy.configuration.identity(),
            read_postgres_config,
        )

    custody, config = observe_custody()
    publish_rank_custody(RANK_AUTHORITY, custody)

    def runtime_witness():
        require_match(observe_custody() == (custody, config), "w5_rank_entry_custody_drift")
        return observe_runtime()

    return run_matched_ranking(
        plan, expected_plan_sha256=approved_plan_sha256, evaluator_root=EVALUATOR,
        attempt_root=ATTEMPT, authority_root=RANK_AUTHORITY, observe_runtime=runtime_witness,
        open_runtime=lambda inputs: open_runtime(inputs, config, PUBLICATIONS, WORKER_AUTHORITY, WORKER_EXCHANGE),
        cleanup_verified=cleanup_verified, observe_rank_authority=lambda: observe_rank_authority(config),
        observe_release_artifact=observe_release_artifact,
    )
