"""Release one model request for the exact generated native cohort."""

from retrieval_semantic_bridge_transport import ReadyEvent
from retrieval_semantic_generator_worker_protocol import parse_worker_request
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_matched_admission_bytes import matched_worker_admission_bytes
from w5_native_qualification_authority import require_native_qualification_commitment


def bind_native_qualification_model_admission(*, attempt_id, worker_source_closure, confirm_model_authorization):
    """Require a separately approved request still bound to the generated cohort."""
    closure = dict(worker_source_closure)
    used = False

    def admit(rank, ready, request):
        nonlocal used
        require_match(not used and type(rank) is MatchedLaunchPlan and rank.mode == "held_out"
                      and type(ready) is ReadyEvent and ready.attempt_id == attempt_id
                      and type(request) is bytes and ready.request_bytes == len(request), "w5_qualification_model_scope")
        require_native_qualification_commitment(rank.commitment)
        parsed, _ = parse_worker_request(request)
        require_match(parsed["attempt_id"] == attempt_id, "w5_qualification_model_attempt")
        rank_pin = rank.identity()
        raw = matched_worker_admission_bytes(
            rank, approved_plan_sha256=rank_pin, request_raw=request, expected_request_sha256=ready.request_sha256,
            worker_source_closure=closure,
        )
        require_match(confirm_model_authorization(rank_pin, ready.request_sha256) is True,
                      "w5_qualification_model_approval")
        used = True
        return raw

    return admit
