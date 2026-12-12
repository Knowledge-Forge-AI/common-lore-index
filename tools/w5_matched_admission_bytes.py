"""Derive the expected W5 admission from the approved plan and the exact request."""

from collections.abc import Mapping
from hashlib import sha256

from retrieval_public_text_sources import closure_identity
from retrieval_semantic_experiment_contracts import canonical_json_bytes
from retrieval_semantic_generator_worker_contracts import CONTROLLER_ADMISSION_SCHEMA, WORKER_SOURCE_FILES
from retrieval_semantic_generator_worker_protocol import parse_controller_admission, parse_worker_request
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan

IDENTITIES = ("input_identity", "representation_report_identity", "publication_identity", "artifact_profile_identity")


def expected_matched_worker_admission_sha256(
    plan: MatchedLaunchPlan,
    *,
    approved_plan_sha256: str,
    request_raw: bytes,
    expected_request_sha256: str,
    worker_source_closure: Mapping[str, str],
) -> str:
    """Recover the expected digest from the same canonical bytes used by the host."""
    raw = matched_worker_admission_bytes(
        plan, approved_plan_sha256=approved_plan_sha256, request_raw=request_raw,
        expected_request_sha256=expected_request_sha256, worker_source_closure=worker_source_closure,
    )
    return "sha256:" + sha256(raw).hexdigest()


def matched_worker_admission_bytes(
    plan: MatchedLaunchPlan,
    *,
    approved_plan_sha256: str,
    request_raw: bytes,
    expected_request_sha256: str,
    worker_source_closure: Mapping[str, str],
) -> bytes:
    """Construct the exact admission emitted for an already authorized owner."""
    require_match(type(plan) is MatchedLaunchPlan and plan.split_runtime is not None
                  and plan.identity() == digest_value(approved_plan_sha256), "matched_admission_plan")
    request, _ = parse_worker_request(request_raw)
    request_digest = "sha256:" + sha256(request_raw).hexdigest()
    require_match(request_digest == expected_request_sha256 and canonical_json_bytes(request) == request_raw
                  and request["artifact_profile_identity"] == "sha256:" + plan.runtime.artifact_profile_sha256,
                  "matched_admission_request")
    source = dict(worker_source_closure)
    require_match(set(source) == set(WORKER_SOURCE_FILES)
                  and closure_identity("worker", source) == "sha256:" + plan.runtime.worker_source_sha256,
                  "matched_admission_source")
    raw = canonical_json_bytes({
        "schema": CONTROLLER_ADMISSION_SCHEMA,
        "phase": "w5-matched-retrieval",
        "scope": plan.mode,
        "operator_authority_sha256": "sha256:" + plan.operator_decision_sha256,
        "gate_references": {
            "matched_launch": "sha256:" + approved_plan_sha256,
            "matched_protocol": "sha256:" + plan.protocol_sha256,
        },
        "bounded_component_execution_admitted": True,
        "request_sha256": request_digest,
        "candidate_closure_digests": source,
        **{key: request[key] for key in IDENTITIES},
    })
    admission_digest = "sha256:" + sha256(raw).hexdigest()
    parse_controller_admission(raw, expected_admission_sha256=admission_digest, request=request,
                               request_sha256=request_digest, source_closure=source)
    return raw
