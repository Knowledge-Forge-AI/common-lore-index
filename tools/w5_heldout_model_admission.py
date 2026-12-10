"""Release one model request for an approved held_out rank plan.

Cohort-neutral: the caller injects the commitment check, so the operational held-out caller and the
cohort-gated qualification share one admission body.
"""

from collections.abc import Callable, Mapping

from retrieval_semantic_bridge_transport import ReadyEvent
from retrieval_semantic_generator_worker_protocol import parse_worker_request
from retrieval_w5_matched_inputs import InputCommitment, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_matched_admission_bytes import matched_worker_admission_bytes


def bind_heldout_model_admission(
    *, attempt_id: str, worker_source_closure: Mapping[str, str],
    confirm_model_authorization: Callable[[str, str], bool], verify_commitment: Callable[[InputCommitment], None],
    code: str = "w5_heldout_model",
):
    """Require a separately confirmed request still bound to the held_out rank and its commitment."""
    closure = dict(worker_source_closure)
    used = False

    def admit(rank, ready, request):
        nonlocal used
        require_match(not used and type(rank) is MatchedLaunchPlan and rank.mode == "held_out"
                      and type(ready) is ReadyEvent and ready.attempt_id == attempt_id
                      and type(request) is bytes and ready.request_bytes == len(request), code + "_scope")
        verify_commitment(rank.commitment)
        parsed, _ = parse_worker_request(request)
        require_match(parsed["attempt_id"] == attempt_id, code + "_attempt")
        rank_pin = rank.identity()
        raw = matched_worker_admission_bytes(
            rank, approved_plan_sha256=rank_pin, request_raw=request, expected_request_sha256=ready.request_sha256,
            worker_source_closure=closure,
        )
        require_match(confirm_model_authorization(rank_pin, ready.request_sha256) is True, code + "_approval")
        used = True
        return raw

    return admit
