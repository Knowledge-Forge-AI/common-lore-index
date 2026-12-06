"""Compose the released W5 guest programs with one disposable Docker owner."""

from contextlib import nullcontext
from dataclasses import asdict, replace
from time import monotonic

from retrieval_public_text_sources import closure_identity
from retrieval_supplement_primitives import digest_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_docker_role_launcher import bind_docker_role_interfaces
from w5_generated_rank_interrupt_probe import (
    interrupt_owned_generated_rank, verify_generated_interruption_terminal,
)
from w5_host_evidence_backing import host_evidence_identity
from w5_heldout_prepare_primary import PreparedPrimary
from w5_native_model_runner import ModelInputPins, bind_native_model_runner
from w5_native_postgres_supervision import bind_postgres_supervision
from w5_native_rank_driver import bind_rank_driver
from w5_native_rank_transport import bind_rank_transport
from w5_native_sequential_supervisor import NativeStudyRoots, run_native_supervisor
from w5_owned_grade_database import bind_owned_grade_database
from w5_retirement_issuer import verify_scope
from w5_retirement_runtime_authority_draft import ApprovedRetirementRuntime
from w5_role_command_envelope import role_command_template_sha256


def _reviewed_command_shape_sha256(template, role):
    # Entry policy is issued after operator approval. The stage plan still binds
    # the full template, including that policy, before the guest starts.
    require_match(
        type(template) is tuple and len(template) == 14 and all(type(part) is str for part in template)
        and template[:3] == ("-I", "-B", "-c") and template[4] == role
        and template[6::2] == ("--policy-sha256", "--mode", "--plan-sha256", "--credential-file")
        and template[9] == "held_out" and template[11] == "<approved-plan>",
        "w5_docker_heldout_command_shape",
    )
    digest_value(template[7])
    return digest_json((*template[:7], "<bound-policy>", *template[8:]))


def _verify_held_out_rank(prepared, lease, model_pins, grade_source, worker_source_closure):
    rank = lease.rank_plan
    require_match(type(model_pins) is ModelInputPins and rank.identity() == digest_value(lease.rank_approval_sha256)
                  and "sha256:" + rank.operator_decision_sha256 == prepared.activation.decision_sha256,
                  "w5_docker_heldout_rank_authority")
    observed = {
        "protocol": "sha256:" + rank.protocol_sha256,
        "input_commitment": digest_json(asdict(rank.commitment)),
        "rank_source": "sha256:" + rank.runtime.source_sha256,
        "grade_source": "sha256:" + digest_value(grade_source),
        "rank_command_shape": _reviewed_command_shape_sha256(lease.rank_template, "rank"),
        "release_wheel": "sha256:" + rank.split_runtime.release_artifact_sha256,
        "oci_archive": "sha256:" + rank.runtime.runtime_archive_sha256,
        "model": "sha256:" + rank.runtime.artifact_profile_sha256,
        "model_bootstrap": "sha256:" + digest_value(model_pins.bootstrap),
        "model_requirements": "sha256:" + rank.runtime.requirements_sha256,
        "model_source_manifest": "sha256:" + digest_value(model_pins.source_manifest),
        "worker_closure": closure_identity("worker", worker_source_closure),
        "publication_recipe": "sha256:" + rank.runtime.publication_recipe_sha256,
        "owner_plan": "sha256:" + digest_value(lease.owner_plan_sha256),
    }
    require_match(
        rank.runtime.command_sha256 == role_command_template_sha256(lease.rank_template)
        and lease.rank_template[5] == observed["rank_source"]
        and rank.runtime.artifact_profile_sha256 == model_pins.artifact_profile
        and rank.runtime.requirements_sha256 == model_pins.requirements
        and "sha256:" + rank.runtime.worker_source_sha256 == observed["worker_closure"]
        and all(prepared.runtime.pins[name] == value for name, value in observed.items()),
        "w5_docker_heldout_rank_pins",
    )


def run_docker_native_study(
    *, owned_runtime, docker, socket, bootstrap_sha256, model_bootstrap, model_pins,
    wait_timeout, controller_timeout, worker_source_closure, attempt_id, issue_admission,
    catalog_identity, await_grade_authorization, load_grade_plan, load_grade_template,
    reviewed_grade_source, reviewed_grade_owner, retirement_runtime: ApprovedRetirementRuntime | None = None,
    interrupt_after_reservation: bool = False, prepared_primary: PreparedPrimary | None = None,
):
    """Launch only from a provisioned owner lease and release after owner cleanup."""
    require_match(type(controller_timeout) is int and controller_timeout > 0, "w5_docker_controller_timeout")
    if prepared_primary is not None:
        require_match(type(prepared_primary) is PreparedPrimary and prepared_primary.claim_launch(),
                      "w5_docker_heldout_primary_replay")
    with owned_runtime as lease:
        runtime = lease.runtime
        mounts = {role: dict(paths) for role, paths in lease.role_roots.items()}
        rank = lease.rank_plan
        rank_sha = lease.rank_approval_sha256
        require_match(rank.mode in {"synthetic", "held_out"} and rank.split_runtime is not None,
                      "w5_docker_study_rank_scope")
        if rank.mode == "held_out":
            require_match(type(retirement_runtime) is ApprovedRetirementRuntime, "w5_docker_retirement_authority_required")
            require_match(type(prepared_primary) is PreparedPrimary, "w5_docker_heldout_primary_required")
        else:
            require_match(retirement_runtime is None, "w5_docker_synthetic_retirement_authority")
            require_match(prepared_primary is None, "w5_docker_synthetic_primary")
        require_match(type(interrupt_after_reservation) is bool
                      and (not interrupt_after_reservation or rank.mode == "synthetic"),
                      "w5_generated_interrupt_scope")
        if prepared_primary is not None:
            _verify_held_out_rank(prepared_primary, lease, model_pins, reviewed_grade_source, worker_source_closure)

        def checked_grade_template():
            template = load_grade_template()
            if prepared_primary is not None:
                require_match(
                    prepared_primary.runtime.pins["grade_command_shape"]
                    == _reviewed_command_shape_sha256(template, "grade"),
                    "w5_docker_heldout_grade_template",
                )
            return template

        database_route = lease.database_route
        socket_options = {}
        grade_options = {}
        scope = None
        observe_attachment = None
        if retirement_runtime is not None:
            scope = retirement_runtime.scope
            require_match(lease.database.identity() == lease.database_sha256 == scope.attachment_sha256,
                          "w5_docker_retirement_attachment")
            observe_attachment = retirement_runtime.observe_attachment_sha256
            verify_scope(scope, route=database_route, plan=rank, catalog_identity=catalog_identity,
                         observed_attachment_sha256=observe_attachment())
            socket_options = {"verify_approved_endpoint": retirement_runtime.matches_open_socket}
            grade_options = {"retirement_scope": scope, "study_route": database_route,
                             "observe_attachment_sha256": observe_attachment}
        launch_guest, launch_model, inspect, absent = bind_docker_role_interfaces(
            runtime, role_roots=mounts, bootstrap_sha256=bootstrap_sha256, docker=docker, socket=socket,
            wait_timeout=wait_timeout, database=lease.database, database_sha256=lease.database_sha256,
            diagnose_generated_rank=rank.mode == "synthetic",
        )
        endpoint = dict(database=lease.database, inspect=inspect, port=lease.postgres_port, postgres_uid=lease.postgres_uid)
        open_database_supervisor, verify_owned_database = bind_postgres_supervision(route=database_route, **endpoint, **socket_options)
        open_observer, verify_owned_observer = bind_postgres_supervision(
            route=replace(database_route, supervisor=rank.split_runtime.grade.login), **endpoint, **socket_options,
        )
        verify_observer, observe_grade_database_sha256 = bind_owned_grade_database(
            open_observer=open_observer, verify_owned_observer=verify_owned_observer, rank=rank,
            catalog_identity=catalog_identity, attachment_sha256=lease.database_sha256, **grade_options,
        )
        model = bind_native_model_runner(launch_model, runtime=runtime, mounts=mounts["model"],
                                         bootstrap=model_bootstrap, pins=model_pins)

        def transport(identifier):
            return bind_rank_transport(identifier, docker=docker, socket=socket,
                                       deadline=monotonic() + controller_timeout, inspect=inspect,
                                       image=runtime.image, phase=runtime.phase)

        drive, worker_cleanup = bind_rank_driver(
            rank, approved_sha256=rank_sha, attempt_id=attempt_id, worker_source_closure=worker_source_closure,
            worker_authority=mounts["rank"]["/worker-authority"], model_image=runtime.image, model_phase=runtime.phase,
            guest_uid=runtime.uid, guest_gid=runtime.gid,
            transport_for_rank=transport, issue_admission=issue_admission, run_owned_model=model, exact_model_absent=absent,
        )
        roots = NativeStudyRoots(mounts["rank"]["/rank-authority"], mounts["grade"]["/grade-authority"],
                                 mounts["rank"]["/attempt"])
        observed_interruption = None

        def interrupt_rank(identifier):
            nonlocal observed_interruption
            require_match(observed_interruption is None, "w5_generated_interrupt_replay")
            owners = tuple(host_evidence_identity(root, runtime.uid) for root in (
                roots.rank_authority, roots.grade_authority, roots.attempt,
            ))
            reservation = interrupt_owned_generated_rank(
                identifier=identifier, image=runtime.image, phase=runtime.phase, rank_sha256=rank_sha,
                authority=roots.rank_authority, transport=transport(identifier), inspect=inspect,
            )
            observed_interruption = identifier, reservation, owners
            return True

        def run_supervisor():
            return run_native_supervisor(
                runtime=runtime, owned_runtime=nullcontext(), roots=roots, rank_plan=rank, rank_approval_sha256=rank_sha,
                rank_template=lease.rank_template, load_grade_template=checked_grade_template, launch=launch_guest, drive_rank=interrupt_rank if interrupt_after_reservation else drive,
                exact_container_absent=absent, verify_worker_cleanup=worker_cleanup,
                open_database_supervisor=open_database_supervisor, database_route=database_route, catalog_identity=catalog_identity,
                verify_owned_database=verify_owned_database, verify_observer=verify_observer,
                observe_grade_database_sha256=observe_grade_database_sha256, await_grade_authorization=await_grade_authorization,
                load_grade_plan=load_grade_plan, reviewed_grade_source=reviewed_grade_source, reviewed_grade_owner=reviewed_grade_owner,
                retirement_approval=scope, observe_retirement_attachment_sha256=observe_attachment,
            )

        try:
            return run_supervisor()
        except ValueError as error:
            if not interrupt_after_reservation or str(error) != "matched_input:w5_native_rank_interrupted":
                raise
            require_match(observed_interruption is not None, "w5_generated_interrupt_signal_missing")
            assert observed_interruption is not None
            identifier, reservation, owners = observed_interruption
            require_match(absent(identifier), "w5_generated_interrupt_rank_cleanup")
            return verify_generated_interruption_terminal(
                rank_sha256=rank_sha, authority=roots.rank_authority, grade_authority=roots.grade_authority,
                attempt=roots.attempt, reservation_sha256=reservation, guest_uid=runtime.uid, expected_owners=owners,
            )
