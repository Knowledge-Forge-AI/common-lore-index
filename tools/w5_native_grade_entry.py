"""Entrypoint for the independently authorized grade role."""

from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_grade_plan import read_grading_plan
from retrieval_w5_matched_grade_process import GraderRuntimeWitness, run_matched_grading
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_native_custody_base import RoleCustody
from w5_native_entry_base import (
    ASSESSMENT, ATTEMPT, CONTROLS, EVALUATOR, GRADER, GRADE_AUTHORITY, PUBLICATIONS, RANK_AUTHORITY,
    EntryPolicy, observe_role,
)
from w5_native_grade_custody import verify_grade_custody
from w5_rank_custody_envelope import read_rank_custody


def execute_grade(
    *, command: tuple[str, ...], command_owner: RoleCustody, approved_plan_sha256: str, rank_plan: MatchedLaunchPlan,
    approved_rank_plan_sha256: str, rank_exit: RankExitEvidence,
    policy: EntryPolicy, approved_policy_sha256: str,
    prepare_observer: Callable, observe_runtime: Callable[[], GraderRuntimeWitness],
    observe_release_artifact: Callable[[], str],
) -> bytes:
    """Bind grade custody to the command adapter's original observed owner."""
    require_match(type(policy) is EntryPolicy, "w5_entry_policy")
    policy.verify(approved_policy_sha256, "grade")
    require_match(type(rank_plan) is MatchedLaunchPlan and rank_plan.identity() == digest_value(approved_rank_plan_sha256)
                  and type(rank_exit) is RankExitEvidence, "w5_grade_entry_rank_binding")
    rank_exit.verify(approved_rank_plan_sha256, rank_exit.ranking_terminal_sha256)
    require_match(type(command_owner) is RoleCustody and observe_role("grade", command) == command_owner,
                  "w5_grade_entry_command_owner")
    plan = read_grading_plan(CONTROLS, expected_plan_sha256=approved_plan_sha256,
                            expected_ranking_sha256=approved_rank_plan_sha256)
    assessment_owner, rank_custody_sha256 = policy.assessment_owner, policy.rank_custody_sha256
    assert assessment_owner is not None and rank_custody_sha256 is not None

    def read_postgres_config(root: Path) -> OpsConfig:
        config = load_graph_registry_config_home(root)
        if type(config) is not OpsConfig:
            raise ValueError("matched_input:w5_grade_entry_postgres_config")
        return config

    def verify_custody():
        current = observe_role("grade", command)
        require_match(current == command_owner, "w5_grade_entry_mount_drift")
        retained = read_rank_custody(
            RANK_AUTHORITY, approved_rank_plan_sha256=approved_rank_plan_sha256,
            approved_rank_custody_sha256=rank_custody_sha256,
        )
        return verify_grade_custody(
            plan, approved_plan_sha256, rank_plan, retained, rank_exit, current, assessment_owner,
            policy.configuration, policy.configuration.identity(), read_postgres_config,
        )

    def runtime_witness():
        require_match(verify_custody() == (credential_evidence, config), "w5_grade_entry_custody_drift")
        return observe_runtime()

    credential_evidence, config = verify_custody()
    with TemporaryDirectory(prefix="grade-", dir=ASSESSMENT) as scratch:
        publications, postgres = prepare_observer(Path(scratch), PUBLICATIONS, EVALUATOR, config)
        return run_matched_grading(
            plan, expected_grade_plan_sha256=approved_plan_sha256, ranking_plan=rank_plan,
            ranking_authority_root=RANK_AUTHORITY, attempt_root=ATTEMPT, evaluator_root=EVALUATOR,
            grade_root=GRADER, grade_authority_root=GRADE_AUTHORITY, publications=publications,
            postgres_observer=postgres, observe_runtime=runtime_witness,
            observe_release_artifact=observe_release_artifact,
        )
