"""Drive one admitted rank container and its owned model exchange."""

from collections.abc import Mapping
from dataclasses import dataclass

from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_host_model_cleanup import publish_model_cleanup
from w5_model_cleanup_binding import ModelCleanupBinding
from w5_native_controller_exchange import deliver_rank_worker_response
from w5_native_role_lifecycle import RoleExit


@dataclass(frozen=True, slots=True)
class ClosedModelRun:
    identifier: str
    exit: RoleExit
    members: Mapping[str, bytes]


def bind_rank_driver(
    plan, *, approved_sha256, attempt_id, worker_source_closure, worker_authority,
    model_image, model_phase, guest_uid, guest_gid, transport_for_rank, issue_admission, run_owned_model, exact_model_absent,
):
    """Release response bytes through the verified controller and retain its cleanup witness."""
    require_match(type(plan) is MatchedLaunchPlan and plan.split_runtime is not None
                  and plan.identity() == digest_value(approved_sha256), "w5_rank_driver_plan")
    closure = dict(worker_source_closure)
    entered = False
    closed_model = None
    cleanup_recorded = False
    publish = bind_guest_member_publisher(worker_authority, guest_uid=guest_uid, guest_gid=guest_gid, maximum=8192)

    def drive(identifier):
        nonlocal entered, closed_model, cleanup_recorded
        require_match(not entered, "w5_rank_driver_replay")
        entered = True
        transport = transport_for_rank(identifier)

        def produce(ready, request, admission):
            nonlocal closed_model
            candidate = run_owned_model(ready, request, admission)
            require_match(type(candidate) is ClosedModelRun and type(candidate.exit) is RoleExit
                          and candidate.identifier != identifier
                          and candidate.exit.identifier == candidate.identifier
                          and candidate.exit.image == model_image and candidate.exit.phase == model_phase,
                          "w5_rank_driver_model_owner")
            closed_model = candidate
            return candidate.members

        def record(response):
            nonlocal cleanup_recorded
            require_match(closed_model is not None and cleanup_recorded is False, "w5_rank_driver_model_cleanup")
            assert closed_model is not None
            publish_model_cleanup(publish, ModelCleanupBinding.for_response(approved_sha256, response),
                                  closed_model.exit, identifier=closed_model.identifier, image=model_image,
                                  phase=model_phase, verify_absent=exact_model_absent)
            cleanup_recorded = True

        deliver_rank_worker_response(
            plan, approved_plan_sha256=approved_sha256, attempt_id=attempt_id, worker_source_closure=closure,
            deadline=transport.deadline, require_rank=transport.require_rank,
            observe_rank_identity=transport.observe_rank_identity, await_frame=transport.await_frame,
            invoke=transport.invoke, issue_admission=issue_admission, produce_response=produce,
            record_worker_cleanup=record,
        )
        return False

    def verify_cleanup():
        return (cleanup_recorded and closed_model is not None
                and exact_model_absent(closed_model.identifier) is True)

    return drive, verify_cleanup
