"""Read the approved source and entry controls before the host creates a role."""

from dataclasses import asdict

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_grade_plan import read_grading_plan
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_rank_plan import PLAN_LIMIT, decode_plan_fields, read_ranking_plan
from w5_host_plan_command import launch_approved_role
from w5_native_role_host import bind_host_role_launcher
from w5_publication_catalog_loader import CATALOG_LIMIT, CATALOG_MEMBER
from w5_publication_controls_binding import PublicationControlBinding, read_publication_binding
from w5_publication_policy_loader import POLICY_MEMBER
from w5_publication_route_loader import RECIPE_MEMBER, SQLITE_CONFIG_MEMBER
from w5_role_command_envelope import role_command_template_sha256
from w5_role_entry_controls import decode_entry_args, read_entry_policy
from w5_role_source_bootstrap import MANIFEST_LIMIT, verify_source


def verify_host_publication_members(controls, raw, *, role, rank_plan, decision, terminal):
    binding = PublicationControlBinding(**decode_plan_fields(raw, PublicationControlBinding, "w5_host_publication"))
    require_match(binding.role == role and binding.operator_decision_sha256 == decision
                  and binding.evaluation_sha256 == rank_plan.commitment.evaluation_sha256
                  and binding.rank_terminal_sha256 == terminal
                  and digest_value(binding.recipe_sha256) == rank_plan.runtime.publication_recipe_sha256,
                  "w5_host_publication_scope")
    for member, maximum, pin in (
        (RECIPE_MEMBER, PLAN_LIMIT, binding.recipe_sha256),
        (SQLITE_CONFIG_MEMBER, PLAN_LIMIT, binding.sqlite_config_sha256),
        (POLICY_MEMBER, PLAN_LIMIT, binding.policy_sha256),
        (CATALOG_MEMBER, CATALOG_LIMIT, binding.catalog_sha256),
    ):
        read_member(controls, member, max_bytes=maximum, expected_sha256="sha256:" + digest_value(pin))


def bind_host_verified_controls(runtime, *, role_roots, bootstrap_sha256, engine, observe_rank_failure=None):
    """Expose only the plan-authorized rank/grade launch path."""
    require_match(set(role_roots) == {"rank", "grade", "model"}, "w5_host_control_role_scope")
    mounts = {role: dict(config) for role, config in role_roots.items()}
    launch = bind_host_role_launcher(
        runtime, rank=mounts["rank"], grade=mounts["grade"], model=mounts["model"],
        **engine, observe_rank_failure=observe_rank_failure,
    )
    roots = {role: (mounts[role]["/source"], mounts[role]["/controls"]) for role in ("rank", "grade")}

    def launch_verified(template, plan, *, approved_plan_sha256, interrupt=None):
        def preflight(role, command, *, approved_command_sha256, interrupt=None):
            require_match(role_command_template_sha256(command) == digest_value(approved_command_sha256),
                          "w5_host_control_command_pin")
            source, controls = roots[role]
            args = decode_entry_args(role, command[6:], command, bootstrap_sha256)
            require_match(args.source_sha256 == "sha256:" + digest_value(plan.runtime.source_sha256),
                          "w5_host_control_plan_source")
            manifest = read_member(controls, "role-source-manifest.json", max_bytes=MANIFEST_LIMIT,
                                   expected_sha256=args.source_sha256)
            verify_source(source, manifest, args.source_sha256, role)
            policy = read_entry_policy(controls, role, args)
            publication_raw = read_publication_binding(controls, policy.publication_binding_sha256)
            if role == "rank":
                rank_plan = read_ranking_plan(controls, expected_plan_sha256=args.plan_sha256, mode=args.mode)
                terminal = None
            else:
                read_grading_plan(controls, expected_plan_sha256=args.plan_sha256,
                                  expected_ranking_sha256=plan.ranking_plan_sha256)
                rank_plan = read_ranking_plan(controls, expected_plan_sha256=plan.ranking_plan_sha256, mode=args.mode)
                observed_exit = read_member(controls, "rank-exit.json", max_bytes=PLAN_LIMIT)
                require_match(observed_exit == canonical_bytes(asdict(plan.rank_exit)), "w5_host_rank_exit_pin")
                terminal = plan.rank_exit.ranking_terminal_sha256
            split = rank_plan.split_runtime
            require_match(split is not None and (role == "rank" or plan.grade_binding.split_runtime == split),
                          "w5_host_control_configuration_plan")
            assert split is not None
            authority = split.rank if role == "rank" else split.grade
            require_match(digest_json(policy.configuration.members) == "sha256:" + authority.configuration_sha256,
                          "w5_host_control_configuration_plan")
            verify_host_publication_members(
                controls, publication_raw, role=role, rank_plan=rank_plan,
                decision=plan.operator_decision_sha256, terminal=terminal,
            )
            return launch(role, command, approved_command_sha256=approved_command_sha256, interrupt=interrupt)

        return launch_approved_role(launch=preflight, template=template, plan=plan,
                                    approved_plan_sha256=approved_plan_sha256, interrupt=interrupt)

    return launch_verified
