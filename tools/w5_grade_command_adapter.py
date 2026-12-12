"""Connect the source-verified W5 grade command to its native entry."""

from dataclasses import asdict

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_grade_plan import read_grading_plan
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_rank_plan import PLAN_LIMIT, decode_plan_fields, read_ranking_plan
from w5_guest_publication_controls import load_guest_publication_controls
from w5_live_grade_publications import bind_grade_prepare_observer
from w5_native_entry_base import CONTROLS, PUBLICATIONS, observe_role
from w5_native_grade_entry import execute_grade
from w5_publication_controls_binding import measure_sqlite_route
from w5_restored_runtime_role_bindings import verify_grade_plan
from w5_role_entry_controls import decode_entry_args, read_entry_policy

RANK_EXIT_MEMBER = "rank-exit.json"


def execute_grade_command(
    *, argv, native_command, bootstrap_sha256, observe_runtime,
    observe_release_artifact,
):
    """Admit exact grade, rank-exit, runtime, and publication controls in that order."""
    args = decode_entry_args("grade", argv, native_command, bootstrap_sha256)
    baseline = observe_role("grade", args.command)

    def check_owner():
        require_match(observe_role("grade", args.command) == baseline, "w5_grade_command_owner_drift")

    entry = read_entry_policy(CONTROLS, "grade", args)
    rank_exit_raw = read_member(CONTROLS, RANK_EXIT_MEMBER, max_bytes=PLAN_LIMIT)
    rank_exit = RankExitEvidence(**decode_plan_fields(rank_exit_raw, RankExitEvidence, "w5_grade_command_rank_exit"))
    rank_identity = rank_exit.ranking_plan_sha256
    rank_plan = read_ranking_plan(CONTROLS, expected_plan_sha256=rank_identity, mode=args.mode)
    require_match(rank_plan.split_runtime is not None, "w5_grade_command_split_runtime")
    assert rank_plan.split_runtime is not None
    grade_plan = read_grading_plan(CONTROLS, expected_plan_sha256=args.plan_sha256, expected_ranking_sha256=rank_identity)
    require_match(grade_plan.rank_exit is not None
                  and rank_exit_raw == canonical_bytes(asdict(grade_plan.rank_exit)), "w5_grade_command_rank_exit_pin")
    require_match(baseline.command_sha256(args.plan_sha256) == grade_plan.runtime.command_sha256,
                  "w5_grade_command_template_pin")
    verify_grade_plan(grade_plan, rank_plan=rank_plan, observed_exit=rank_exit,
                      reviewed_runtime=observe_runtime(), reviewed_grade_owner=baseline.owners["/grader"])
    require_match(observe_release_artifact() == rank_plan.split_runtime.release_artifact_sha256,
                  "w5_grade_command_release_artifact")
    check_owner()
    publication = load_guest_publication_controls(
        CONTROLS, PUBLICATIONS, role="grade", rank_plan=rank_plan,
        operator_decision_sha256=grade_plan.operator_decision_sha256,
        rank_terminal_sha256=rank_exit.ranking_terminal_sha256, entry_policy=entry,
    )
    binding = publication.binding
    observer = bind_grade_prepare_observer(
        plan=rank_plan, expected_plan_sha256=rank_identity, recipe=publication.recipe,
        expected_recipe_sha256=binding.recipe_sha256, sqlite_config=publication.sqlite_config,
        policy=publication.policy, expected_policy_sha256=binding.policy_sha256,
        catalog=publication.catalog, expected_catalog_sha256=binding.catalog_sha256, check_owner=check_owner,
    )

    def prepare_observer(scratch, publications, evaluator, config):
        check_owner()
        require_match(publications == PUBLICATIONS, "w5_grade_command_runtime_mounts")
        require_match(measure_sqlite_route(publication.sqlite_config, publication.recipe.sqlite_graph, publications)
                      == digest_value(binding.sqlite_route_sha256), "w5_grade_command_sqlite_route_drift")
        return observer(scratch, publications, evaluator, config)

    check_owner()
    return execute_grade(
        command=args.command, command_owner=baseline, approved_plan_sha256=args.plan_sha256, rank_plan=rank_plan,
        approved_rank_plan_sha256=rank_identity, rank_exit=rank_exit, policy=entry, approved_policy_sha256=args.policy_sha256,
        prepare_observer=prepare_observer, observe_runtime=observe_runtime, observe_release_artifact=observe_release_artifact,
    )
