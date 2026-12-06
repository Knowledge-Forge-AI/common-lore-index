"""Deliver an externally authorized worker packet to one owned native rank role."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from math import isfinite
from time import monotonic

from retrieval_semantic_bridge_transport import READY_PREFIX, ReadyEvent, encode_response_bundle, parse_readiness_line
from retrieval_semantic_experiment_bridge import ADMISSION_ACK_PREFIX
from retrieval_semantic_generator_output_parser import parse_verified_worker_response
from retrieval_semantic_generator_output_receipt import VerifiedWorkerResponse
from retrieval_semantic_generator_worker_contracts import MAX_ADMISSION_BYTES
from retrieval_semantic_generator_worker_protocol import parse_worker_request
from retrieval_supplement_host_transport import (
    admission_publish_plan, decode_request_result, parse_admission_ack_line, request_read_plan, response_publish_plan,
)
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_matched_admission_bytes import expected_matched_worker_admission_sha256


@dataclass(frozen=True, slots=True)
class ControllerDelivery:
    request_sha256: str
    admission_sha256: str
    partial: bool


def deliver_rank_worker_response(
    plan: MatchedLaunchPlan, *, approved_plan_sha256: str, attempt_id: str,
    worker_source_closure: Mapping[str, str], deadline: float, require_rank: Callable[[], str],
    observe_rank_identity: Callable[[], str],
    await_frame: Callable[[str, float], bytes],
    invoke: Callable[[tuple[str, ...], bytes | None, int, float], bytes],
    issue_admission: Callable[[ReadyEvent, bytes], bytes],
    produce_response: Callable[[ReadyEvent, bytes, bytes], Mapping[str, bytes]],
    record_worker_cleanup: Callable[[VerifiedWorkerResponse], None],
) -> ControllerDelivery:
    """Keep the worker gated on a verified ACK for the exact admitted request."""
    require_match(type(plan) is MatchedLaunchPlan and plan.split_runtime is not None
                  and plan.identity() == digest_value(approved_plan_sha256), "w5_controller_plan")
    require_match(type(deadline) in (int, float) and isfinite(deadline) and monotonic() < deadline,
                  "w5_controller_deadline")
    source_closure = dict(worker_source_closure)
    identifier = require_rank()

    def current(*, running: bool = True) -> None:
        observer = require_rank if running else observe_rank_identity
        require_match(monotonic() < deadline and observer() == identifier,
                      "w5_controller_rank_lease")

    def frame(prefix: str) -> bytes:
        current()
        result = await_frame(prefix, deadline)
        current()
        require_match(type(result) is bytes and len(result) <= 4096, "w5_controller_frame")
        return result

    def transport(argv: tuple[str, ...], payload: bytes | None, maximum: int, *, terminal_allowed: bool = False) -> bytes:
        current()
        result = invoke(argv, payload, maximum, deadline)
        current(running=not terminal_allowed)
        require_match(type(result) is bytes and len(result) <= maximum, "w5_controller_transport")
        return result

    ready = parse_readiness_line(frame(READY_PREFIX))
    require_match(type(ready) is ReadyEvent and ready.attempt_id == attempt_id
                  and ready.request_relative_path == f"{attempt_id}/w5-component-{ready.nonce}/request.json",
                  "w5_controller_readiness")
    assert type(ready) is ReadyEvent
    request = decode_request_result(transport(request_read_plan(identifier, ready), None, ready.request_bytes + 20480), ready)
    document, _ = parse_worker_request(request)
    require_match(document["attempt_id"] == attempt_id, "w5_controller_request_attempt")
    expected = expected_matched_worker_admission_sha256(
        plan, approved_plan_sha256=approved_plan_sha256, request_raw=request,
        expected_request_sha256=ready.request_sha256, worker_source_closure=source_closure,
    )
    current()
    admission = issue_admission(ready, request)
    current()
    require_match(type(admission) is bytes and 0 < len(admission) <= MAX_ADMISSION_BYTES
                  and "sha256:" + sha256(admission).hexdigest() == expected,
                  "w5_controller_admission")
    argv, payload = admission_publish_plan(identifier, ready, admission)
    transport(argv, payload, 0)
    parse_admission_ack_line(frame(ADMISSION_ACK_PREFIX), ready=ready, admission_sha256=expected)

    current()
    produced = produce_response(ready, request, admission)
    current()
    require_match(isinstance(produced, Mapping), "w5_controller_response_binding")
    members = dict(produced)
    require_match(members.get("request.json") == request and members.get("admission.json") == admission,
                  "w5_controller_response_binding")
    bundle = encode_response_bundle(members)
    verified = parse_verified_worker_response(
        request_raw=request, report_raw=members["report.json"], terminal_raw=members["terminal.json"],
        declaration_raw=members["declaration.json"], source_manifest_raw=members["source-manifest.json"],
        sources_archive_raw=members["sources.zip"], expected_controller_admission_sha256=expected,
        expected_source_closure=source_closure,
    )
    require_match(verified.generation is not None and verified.attempt_id == attempt_id, "w5_controller_worker_generation")
    current()
    record_worker_cleanup(verified)
    current()
    argv, payload = response_publish_plan(identifier, ready, bundle)
    transport(argv, payload, 0, terminal_allowed=True)
    assert verified.generation is not None
    return ControllerDelivery(ready.request_sha256, expected, verified.generation.partial)
