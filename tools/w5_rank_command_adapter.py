"""Connect the source-verified W5 rank command to its native entry."""

from collections.abc import Mapping
from dataclasses import dataclass

from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from retrieval_w5_matched_observer import observe_postgres_authority
from retrieval_w5_matched_rank_plan import read_ranking_plan
from w5_guest_publication_controls import load_guest_publication_controls
from w5_live_rank_runtime import open_live_rank_runtime
from w5_model_cleanup_binding import WorkerCleanupCheck
from w5_native_entry_base import CONTROLS, PUBLICATIONS, WORKER_AUTHORITY, WORKER_EXCHANGE, observe_role
from w5_native_rank_entry import execute_rank
from w5_publication_controls_binding import measure_sqlite_route
from w5_role_entry_controls import decode_entry_args, read_entry_policy


@dataclass(frozen=True, slots=True)
class RankControls:
    commitment: InputCommitment
    protocol_sha256: str
    operator_decision_sha256: str
    private_marker_scope: object
    attempt_id: str
    worker_source_closure: Mapping[str, str]


def execute_rank_command(
    *, argv, native_command, bootstrap_sha256, read_rank_controls, observe_runtime,
    observe_release_artifact,
):
    """Admit exact rank controls before dispatching the maintained rank entry."""
    args = decode_entry_args("rank", argv, native_command, bootstrap_sha256)
    baseline = observe_role("rank", args.command)

    def check_owner():
        require_match(observe_role("rank", args.command) == baseline, "w5_rank_command_owner_drift")

    entry = read_entry_policy(CONTROLS, "rank", args)
    plan = read_ranking_plan(CONTROLS, expected_plan_sha256=args.plan_sha256, mode=args.mode)
    require_match(baseline.command_sha256(args.plan_sha256) == plan.runtime.command_sha256,
                  "w5_rank_command_template_pin")
    require_match(plan.split_runtime is not None and observe_runtime() == plan.runtime, "w5_rank_command_runtime")
    assert plan.split_runtime is not None
    require_match(observe_release_artifact() == plan.split_runtime.release_artifact_sha256,
                  "w5_rank_command_release_artifact")
    check_owner()
    publication = load_guest_publication_controls(
        CONTROLS, PUBLICATIONS, role="rank", rank_plan=plan,
        operator_decision_sha256=plan.operator_decision_sha256, rank_terminal_sha256=None, entry_policy=entry,
    )
    controls = read_rank_controls(plan)
    require_match(type(controls) is RankControls and controls.commitment == plan.commitment
                  and digest_value(controls.protocol_sha256) == plan.protocol_sha256
                  and digest_value(controls.operator_decision_sha256) == plan.operator_decision_sha256,
                  "w5_rank_command_controls")
    binding = publication.binding
    worker_source = dict(controls.worker_source_closure)
    cleanup = WorkerCleanupCheck(WORKER_AUTHORITY)

    def open_runtime(inputs, config, publications, worker_authority, exchange):
        check_owner()
        require_match((publications, worker_authority, exchange) == (PUBLICATIONS, WORKER_AUTHORITY, WORKER_EXCHANGE),
                      "w5_rank_command_runtime_mounts")
        require_match(measure_sqlite_route(publication.sqlite_config, publication.recipe.sqlite_graph, publications)
                      == digest_value(binding.sqlite_route_sha256), "w5_rank_command_sqlite_route_drift")
        return open_live_rank_runtime(
            inputs, plan=plan, approved_plan_sha256=args.plan_sha256, sqlite_config=publication.sqlite_config,
            postgres_config=config, recipe=publication.recipe, approved_recipe_sha256=binding.recipe_sha256,
            policy=publication.policy, approved_policy_sha256=binding.policy_sha256, catalog=publication.catalog,
            approved_catalog_sha256=binding.catalog_sha256, scope=controls.private_marker_scope,
            attempt_id=controls.attempt_id, source_closure=worker_source, check_owner=check_owner,
            check_worker_cleanup=lambda response: cleanup.observe(args.plan_sha256, response),
        )

    check_owner()
    return execute_rank(
        command=args.command, command_owner=baseline, approved_plan_sha256=args.plan_sha256, mode=args.mode, policy=entry,
        approved_policy_sha256=args.policy_sha256, observe_runtime=observe_runtime, open_runtime=open_runtime,
        cleanup_verified=cleanup.proven,
        observe_rank_authority=lambda config: observe_postgres_authority(config, publication.recipe.postgres_graph),
        observe_release_artifact=observe_release_artifact,
    )
