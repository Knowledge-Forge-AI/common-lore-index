"""Issue one model admission for a verified generated rank request."""

from retrieval_semantic_bridge_transport import ReadyEvent
from retrieval_semantic_generator_worker_protocol import parse_worker_request
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_matched_admission_bytes import matched_worker_admission_bytes


def bind_generated_model_admission(*, attempt_id, worker_source_closure, confirm_model_authorization):
    """Require the controller's one generated model grant before emitting admission bytes."""
    closure = dict(worker_source_closure)
    used = False

    def admit(rank, ready, request):
        nonlocal used
        require_match(not used and type(rank) is MatchedLaunchPlan and rank.mode == "synthetic"
                      and type(ready) is ReadyEvent and ready.attempt_id == attempt_id
                      and type(request) is bytes and ready.request_bytes == len(request), "w5_generated_model_admission_scope")
        parsed, _ = parse_worker_request(request)
        require_match(parsed["attempt_id"] == attempt_id, "w5_generated_model_admission_attempt")
        rank_sha = rank.identity()
        raw = matched_worker_admission_bytes(
            rank, approved_plan_sha256=rank_sha, request_raw=request, expected_request_sha256=ready.request_sha256,
            worker_source_closure=closure,
        )
        require_match(confirm_model_authorization(rank_sha, ready.request_sha256) is True,
                      "w5_generated_model_admission_approval")
        used = True
        return raw

    return admit
