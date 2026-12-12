"""Connect the maintained request, admission, fit and provisioning owners."""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TypedDict

from retrieval_public_text_contracts import PrivateMarkerScope
from retrieval_public_text_sources import closure_identity
from retrieval_public_text_study_catalog import StudyCatalog
from retrieval_semantic_bridge_transport import SANDBOX_SCRATCH_ROOT
from retrieval_semantic_experiment_bridge import ComponentExchange
from retrieval_semantic_experiment_contracts import canonical_json_bytes
from retrieval_semantic_generator_output_parser import parse_verified_worker_response
from retrieval_semantic_generator_output_receipt import VerifiedWorkerResponse
from retrieval_semantic_generator_worker_protocol import parse_worker_request
from retrieval_supplement_primitives import digest_bytes
from retrieval_w5_matched_attempt import classify_preflight
from retrieval_w5_matched_baselines import MatchedBaselineReadiness
from retrieval_w5_matched_design import Preflight
from retrieval_w5_matched_exact import (
    bind_matched_exact_reader, build_matched_worker_request, matched_worker_fit, provision_matched_worker_batch,
)
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRankingRuntime, require_matched_worker_admission
from retrieval_w5_matched_postgres import MatchedPostgres
from retrieval_w5_matched_publications import MatchedPublications, ProvisioningPublications


class WorkerFitPins(TypedDict):
    scope: PrivateMarkerScope
    request_sha256: str
    controller_admission_sha256: str
    expected_artifact_profile_identity: str


def publish_worker_request(
    plan: MatchedLaunchPlan, *, approved_plan_sha256: str, capture: ProvisioningPublications,
    preparation, scope: PrivateMarkerScope, attempt_id: str, source_closure: Mapping[str, str], scratch: Path,
) -> ComponentExchange:
    require_match(type(plan) is MatchedLaunchPlan and plan.identity() == digest_value(approved_plan_sha256)
                  and plan.split_runtime is not None and scratch == Path(SANDBOX_SCRATCH_ROOT),
                  "w5_native_worker_launch")
    require_match(type(capture) is ProvisioningPublications and type(capture._pair) is MatchedPublications
                  and capture._pair.inputs.commitment == plan.commitment, "w5_native_worker_publish_commitment")
    require_match(closure_identity("worker", source_closure) == "sha256:" + plan.runtime.worker_source_sha256,
                  "w5_native_worker_publish_source")
    request = build_matched_worker_request(
        capture, preparation, scope=scope, attempt_id=attempt_id, launch_plan_sha256=approved_plan_sha256,
        artifact_profile_identity="sha256:" + plan.runtime.artifact_profile_sha256,
    )
    parsed, _ = parse_worker_request(request)
    require_match(canonical_json_bytes(parsed) == request and parsed["attempt_id"] == attempt_id
                  and parsed["artifact_profile_identity"] == "sha256:" + plan.runtime.artifact_profile_sha256,
                  "w5_native_worker_request_bytes")
    exchange = ComponentExchange.publish_request(attempt_id=attempt_id, request=parsed, expected_source_closure=source_closure)
    require_match(exchange.request_raw == request, "w5_native_worker_request_bytes")
    exchange.emit_request_readiness()
    return exchange


def read_worker_response(
    plan: MatchedLaunchPlan, exchange: ComponentExchange, *, approved_plan_sha256: str,
    expected_request: bytes, expected_admission_sha256: str,
) -> VerifiedWorkerResponse:
    acknowledged = exchange.await_controller_admission()
    require_matched_worker_admission(
        plan, acknowledged, expected_plan_sha256=approved_plan_sha256, expected_request=expected_request,
        expected_admission_sha256=expected_admission_sha256,
    )
    print(acknowledged.admission_ack_line, flush=True)
    bundle = acknowledged.await_response()
    return parse_verified_worker_response(
        request_raw=expected_request, report_raw=bundle["report.json"], terminal_raw=bundle["terminal.json"],
        declaration_raw=bundle["declaration.json"], source_manifest_raw=bundle["source-manifest.json"],
        sources_archive_raw=bundle["sources.zip"], expected_controller_admission_sha256=expected_admission_sha256,
        expected_source_closure=dict(acknowledged.expected_source_closure),
    )


def bind_worker_ranking_runtime(
    plan: MatchedLaunchPlan, *, approved_plan_sha256: str, capture: ProvisioningPublications,
    postgres: MatchedPostgres, catalog: StudyCatalog, preparation, scope: PrivateMarkerScope,
    response: VerifiedWorkerResponse, expected_request_sha256: str, expected_admission_sha256: str,
    attest_baselines: Callable[[MatchedPublications], MatchedBaselineReadiness],
    rebind_ranking: Callable[[], MatchedPublications], check_owner: Callable[[], None],
) -> MatchedRankingRuntime:
    """Close an authenticated partial response without provisioning or issuing vector reads."""
    require_match(type(plan) is MatchedLaunchPlan and plan.identity() == digest_value(approved_plan_sha256)
                  and plan.split_runtime is not None and type(capture) is ProvisioningPublications
                  and type(response) is VerifiedWorkerResponse and response.generation is not None
                  and response.controller_admission_sha256 == expected_admission_sha256
                  and response.request_sha256 == expected_request_sha256, "w5_native_worker_runtime_binding")
    pair = capture._pair
    require_match(pair.inputs.commitment == plan.commitment and postgres.study_catalog is catalog,
                  "w5_native_worker_publication_binding")
    check_owner()
    pins: WorkerFitPins = {
        "scope": scope,
        "request_sha256": expected_request_sha256,
        "controller_admission_sha256": expected_admission_sha256,
        "expected_artifact_profile_identity": "sha256:" + plan.runtime.artifact_profile_sha256,
    }

    assert response.generation is not None
    if response.generation.partial:
        baselines = attest_baselines(pair)
        fit = matched_worker_fit(pair, postgres, preparation, response, baseline_readiness=baselines,
                                 launch_plan_sha256=approved_plan_sha256, **pins)
        require_match(classify_preflight(pair, fit) is Preflight.BELOW_FLOOR, "w5_native_worker_partial_fit")

        def refuse_vector(_):
            raise ValueError("w5_native_worker_partial_vector")

        check_owner()
        return MatchedRankingRuntime(pair, baselines, postgres, fit, refuse_vector, check_owner, scope.markers)

    # The post-provision fit checks the generation seal. Verify the original
    # plan-bound request while the capture is still unprovisioned.
    rebuilt = build_matched_worker_request(
        capture, preparation, scope=scope, attempt_id=response.attempt_id, launch_plan_sha256=approved_plan_sha256,
        artifact_profile_identity="sha256:" + plan.runtime.artifact_profile_sha256,
    )
    require_match(digest_bytes(rebuilt) == expected_request_sha256, "w5_native_worker_complete_plan")
    provision_matched_worker_batch(capture, postgres, catalog=catalog, preparation=preparation, response=response, **pins)
    check_owner()
    ranked = rebind_ranking()
    require_match(type(ranked) is MatchedPublications and ranked.inputs is pair.inputs and ranked.sqlite == pair.sqlite
                  and ranked.postgres == pair.postgres, "w5_native_worker_ranking_readback")
    baselines = attest_baselines(ranked)
    fit = matched_worker_fit(ranked, postgres, preparation, response, baseline_readiness=baselines,
                             launch_plan_sha256=approved_plan_sha256, **pins)
    read_exact = bind_matched_exact_reader(ranked, postgres, catalog=catalog, preparation=preparation,
                                           response=response, **pins)
    check_owner()
    return MatchedRankingRuntime(ranked, baselines, postgres, fit, read_exact, check_owner, scope.markers)
