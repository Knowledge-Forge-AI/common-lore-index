"""Release one model request for an approved held_out rank plan.

Cohort-neutral: the caller injects the commitment check, so the operational held-out caller and the
cohort-gated qualification share one admission body. ``require_reviewed_model`` is the model identity check the
generated path performs from its bundle pins, compared here with the reviewed runtime envelope instead.
"""

from collections.abc import Callable, Mapping
from hashlib import sha256

from retrieval_public_text_sources import closure_identity
from retrieval_semantic_bridge_transport import ReadyEvent
from retrieval_semantic_generator_artifacts import derive_offline_requirements
from retrieval_semantic_generator_worker_protocol import parse_worker_request
from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_matched_admission_bytes import matched_worker_admission_bytes
from w5_native_model_runner import ModelInputPins


def _bare(value: object) -> str:
    require_match(type(value) is str, "digest")
    return digest_value(str(value).removeprefix("sha256:"))


def require_reviewed_model(
    pins: Mapping[str, str], *, model_bootstrap: bytes, model_pins: ModelInputPins,
    worker_source_closure: Mapping[str, str], code: str = "w5_heldout_model_identity",
) -> None:
    """Refuse unless the model bootstrap, pins and worker closure are exactly the reviewed envelope's.

    As on the generated path, the requirements digest is derived from this checkout's frozen artifact profile
    rather than taken from a record, and the worker source identity is the closure identity of the exact map.
    """
    require_match(type(model_bootstrap) is bytes and type(model_pins) is ModelInputPins
                  and isinstance(worker_source_closure, Mapping) and bool(worker_source_closure), code + "_shape")
    bootstrap = sha256(model_bootstrap).hexdigest()
    requirements = sha256(derive_offline_requirements().encode()).hexdigest()
    require_match(_bare(model_pins.bootstrap) == bootstrap and _bare(model_pins.requirements) == requirements,
                  code + "_inputs")
    observed = {
        "model_bootstrap": bootstrap,
        "model_source_manifest": _bare(model_pins.source_manifest),
        "model_requirements": requirements,
        "model": _bare(model_pins.artifact_profile),
        "worker_closure": _bare(closure_identity("worker", dict(worker_source_closure))),
    }
    require_match(all(pins.get(name) == "sha256:" + value for name, value in observed.items()), code)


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
