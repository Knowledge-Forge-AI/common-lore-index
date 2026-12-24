"""Carry an approved W5 role plan to the host launcher's argv digest."""

from retrieval_w5_matched_grade_process import MatchedGradePlan
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_role_command_envelope import bind_role_command, role_command_template_sha256


def launch_approved_role(launch, template, plan, *, approved_plan_sha256, interrupt=None):
    """Verify the role plan and its template before offering the final argv."""
    require_match(type(plan) in (MatchedLaunchPlan, MatchedGradePlan)
                  and plan.identity() == digest_value(approved_plan_sha256), "w5_host_role_plan")
    argv = bind_role_command(template, approved_plan_sha256)
    role = "rank" if type(plan) is MatchedLaunchPlan else "grade"
    require_match(argv[4] == role and (role == "grade" or argv[9] == plan.mode), "w5_host_role_plan_scope")
    require_match(role_command_template_sha256(template) == plan.runtime.command_sha256, "w5_host_role_template_pin")
    if role == "rank":
        require_match(plan.split_runtime is not None, "w5_host_rank_split_authority")
    else:
        require_match(plan.rank_exit is not None and plan.grade_binding is not None
                      and plan.grade_binding.split_runtime is not None, "w5_host_grade_split_authority")
    return launch(role, argv, approved_command_sha256=role_command_template_sha256(argv), interrupt=interrupt)
