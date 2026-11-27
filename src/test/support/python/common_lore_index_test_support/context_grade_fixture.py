"""Generated W4 admission and grading fixtures."""

from dataclasses import replace
import json
from typing import Any, cast

import pytest

from common_lore_index.retrieval.context_assembly import ContextReadPort
from common_lore_index.retrieval.context_budget import (
    build_budget_error_envelope, compute_actual_bytes_fixpoint, serialize_compact_json,
)
from common_lore_index.retrieval.context_contracts import (
    COMPACT_CONTEXT_SCHEMA_VERSION, PACKET_TOP_LEVEL_KEYS, ExpectedPublicationPin,
)
from common_lore_index.retrieval.query_contracts import (
    DEFAULT_ORDERING_POLICY_VERSION, QUERY_CONTRACT_VERSION, CapabilityState, EvaluationLocator, MatchSurface,
    QueryEnvelope, QueryHit, QueryMode, QueryScope, unavailable_envelope,
)
from common_lore_index_test_support.context_projection_fixture import generated_context_catalog
from retrieval_body_study_files import publish_member
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_attempts import admit_attempt
import retrieval_evaluation_context_admission as admission
from retrieval_evaluation_context_calibration_custody import verify_context_calibration
from retrieval_evaluation_context_graph_execution import ContextGraphObservation
from retrieval_evaluation_context_grade_projection import project_context_gold
import retrieval_evaluation_context_grade_release as grade_release
from retrieval_evaluation_context_native import ContextNativeView
import retrieval_evaluation_context_observation as observation
from retrieval_evaluation_context_projection_manifest import verify_context_projection_manifest
from retrieval_evaluation_context_request import NativeExecutionRequest
from retrieval_evaluation_context_request_projection import (
    GraphRequestDestination, NativeRequestDestination, project_context_requests,
)
from retrieval_supplement_primitives import canonical_bytes, digest_bytes


@pytest.fixture
def retention_projection_enabled(request):
    return getattr(request, "param", False)


@pytest.fixture
def projection(tmp_path, retention_projection_enabled):
    catalog = generated_context_catalog(query="request-only sentinel")
    cases = [task.task_id for task in catalog.held_out_tasks()]
    held_out = [replace(
        task, expand_depth=0 if task.task_id == cases[0] else 1,
        gold_targets=(replace(task.gold_targets[0], canonical_key="synthetic-key", source_relative_path="sample.py"),),
    ) for task in catalog.held_out_tasks()]
    if retention_projection_enabled:
        first = held_out[0]
        target, = first.gold_targets
        second = replace(target, canonical_key="synthetic-alternative", source_binding_id="docs")
        held_out[0] = replace(first, expect_ambiguous=True, expect_duplicate_path=True, gold_targets=(target, second))
    catalog_raw = canonical_bytes(replace(catalog, tasks=(*catalog.calibration_tasks(), *held_out)).to_dict())
    catalog_sha256 = digest_bytes(catalog_raw)
    request_root = tmp_path / "projected"
    request_root.mkdir()
    pin = ExpectedPublicationPin(1, "bundle", "manifest", 1, "job", 1, "receipt")
    graph_bindings = ("core", "docs") if retention_projection_enabled else ("core",)
    destinations = {
        "sqlite": GraphRequestDestination("sqlite", "synthetic", graph_bindings, pin),
        "postgresql": GraphRequestDestination("postgresql", "synthetic", graph_bindings, replace(pin, job_id="pg-job")),
    }
    projected = project_context_requests(
        catalog_raw, expected_catalog_sha256=catalog_sha256, expected_case_ids=cases, attempt_id="synthetic-attempt",
        graphs=destinations, native=NativeRequestDestination("synthetic", ("core",), digest_bytes(b"synthetic view")),
    )
    for member, raw in projected.members:
        publish_member(request_root, member, raw)
    schedule = projected.schedule
    projected_digest = verify_context_projection_manifest(
        projected.manifest, schedule, expected_projection_sha256=projected.sha256,
        expected_attempt_id="synthetic-attempt", expected_catalog_sha256=catalog_sha256,
    )
    calibration = admit_attempt(tmp_path / "calibration", {
        "schema_version": "cloe-context-attempt-declaration-v1",
        "attempt_id": "synthetic-calibration", "split": "calibration", "candidate_closure_digests": {},
    }, {})
    calibration.append({"event": "generated-calibration"})
    calibration.finish("completed", {
        "schema_version": "cloe-context-evaluation-summary-v1", "split": "calibration",
        "attempt_id": "synthetic-calibration", "held_out_context_v1_tasks_executed": 0,
        "held_out_mixed_v1_tasks_executed": 0,
    })
    source = {"sample.py": b"# generated synthetic source\n"}
    record: dict[str, Any] = dict(
        schema=admission.SCHEMA, attempt_id="synthetic-attempt", case_ids=cases,
        criteria_sha256=digest_bytes(b"synthetic criteria"), projection_sha256=projected_digest,
        calibration_attempt_id="synthetic-calibration",
        calibration_terminal_sha256=digest_bytes((calibration.directory / "terminal.json").read_bytes()),
        candidate_closure_digests={name: digest_bytes(data) for name, data in source.items()},
        schedule_sha256=digest_bytes(schedule),
    )
    trusted = admission.ContextAdmissionEvidence(
        digest_bytes(canonical_bytes(record)), record["criteria_sha256"], record["projection_sha256"],
        *verify_context_calibration(calibration.directory, record["calibration_terminal_sha256"]),
        projection_manifest_raw=projected.manifest, catalog_sha256=catalog_sha256,
    )
    return record, schedule, source, trusted, request_root, calibration.directory, catalog_raw


def _synthetic_capture(request, raw, digest):
    if isinstance(request, NativeExecutionRequest):
        return observation.capture_projected_context_native(raw, expected_sha256=digest, view=cast(ContextNativeView, object()))
    return observation.capture_projected_context_graph(raw, expected_sha256=digest, adapter=cast(ContextReadPort, object()))


def _graph(request, _adapter):
    budget = request.request.budget_bytes
    packet = build_budget_error_envelope(
        reason="required_envelope_does_not_fit", budget_bytes=budget, required_min_bytes=budget + 1,
    )
    return ContextGraphObservation(packet, len(serialize_compact_json(packet)), 1)


def _native(request, _view):
    scope = QueryScope(graph_id=request.graph_id, backend="native_filesystem", selected_binding_ids=request.bindings)
    provenance = {"source_manifest_sha256": request.view_sha256, "adapter_id": "native_context_fixture",
                  "backend": "native_filesystem", "canonical_identity_claimed": False}
    if request.expand_depth == 0:
        hit = QueryHit(EvaluationLocator("core", "sample.py", 1, 1), MatchSurface.CAPTURED_TEXT, 1)
        envelope = QueryEnvelope(
            QUERY_CONTRACT_VERSION, QueryMode.LITERAL_CAPTURED_TEXT, QueryMode.LITERAL_CAPTURED_TEXT,
            MatchSurface.CAPTURED_TEXT, scope, DEFAULT_ORDERING_POLICY_VERSION, CapabilityState.AVAILABLE,
            hits=(hit,), scope_complete=True, provenance=provenance | {"git_version": "git version synthetic"},
        )
        return ExecutionState.COMPLETED, envelope, 1, ByteLayerAccounting(20)
    result = unavailable_envelope(
        requested_mode=QueryMode.LITERAL_CAPTURED_TEXT,
        scope=scope,
        reason="native_filesystem_has_no_typed_graph_relationships",
        provenance=provenance,
    )
    return ExecutionState.UNAVAILABLE, result, 0, ByteLayerAccounting(0)


def _grading_graph(request, adapter, *, with_ranked):
    arm = request.slot.arm
    partial_compact = arm == "compact_context_16k_sqlite"
    ranked = arm.startswith("intent_navigation_") or partial_compact
    stale = with_ranked and partial_compact and request.slot.case_id == "synthetic-21"
    ranked_case = request.slot.case_id == "synthetic-20" and (
        arm.startswith("current_graph_navigation_") or (with_ranked and ranked)
    )
    if not (ranked_case or stale):
        return _graph(request, adapter)
    sqlite = arm.endswith("_sqlite")
    items: list[dict[str, Any]] = [
        {"canonical_key": "synthetic-key", "rank": 1, "locations": [
            {"source_binding_id": "core", "source_relative_path": "sample.py" if sqlite else "different.py"},
        ]},
        {"canonical_key": "synthetic-alternative", "rank": 2, "locations": [
            {"source_binding_id": "docs", "source_relative_path": "sample.py"},
        ]},
    ]
    packet = dict.fromkeys(PACKET_TOP_LEVEL_KEYS) | {
        "schema": COMPACT_CONTEXT_SCHEMA_VERSION, "status": "complete" if sqlite and not partial_compact else "partial",
        "requested_mode": request.request.mode,
        "scope": {"graph_id": request.request.graph_id, "backend": "sqlite" if sqlite else "postgresql"},
        "request": {"budget_bytes": request.request.budget_bytes}, "work_ledger": {},
        "ordering": {"ambiguity": {"status": "ambiguous" if ranked else "unambiguous",
                                   "tied_top_count": 2 if ranked else 0}},
        "items": items, "neighbors": [], "relations": [],
    }
    if request.request.mode == "current_literal_enumeration":
        pin = request.request.expected_publication
        assert pin is not None
        packet["effective_mode"] = request.request.mode
        packet["publication"] = {"accepted_run_id": pin.accepted_run_id}
        if "docs" not in request.request.bindings:
            items.pop()
        for item in items:
            for location in item["locations"]:
                location.update(run_id=pin.accepted_run_id, publication_relation="accepted_run")
    for item in items:
        item["rank_tiers"] = {"exactness_tier": 0, "affinity_tier": 0, "match_class_tier": 0}
    if partial_compact:
        items.pop()
        packet["omission_counts"] = {"ambiguous_alternative_omitted_by_budget": 1}
    if stale:
        packet.update(status="stale", items=[], omission_counts={"unlocatable_kind_pattern_excluded": 1})
    raw, _ = compute_actual_bytes_fixpoint(packet)
    return ContextGraphObservation(json.loads(raw), len(raw), 1)


@pytest.fixture
def completed_grade_attempt(projection, retention_projection_enabled, tmp_path, monkeypatch):
    record, schedule, source, trusted, requests, calibration, catalog_raw = projection
    calibration.rename(tmp_path / "unmounted-calibration")
    monkeypatch.setattr(observation, "_observe_admitted_graph",
                        lambda request, adapter: _grading_graph(request, adapter, with_ranked=retention_projection_enabled))
    monkeypatch.setattr(observation, "_observe_admitted_native", _native)
    completed = admission.run_claimed_context_attempt(
        tmp_path / "attempts", requests, canonical_bytes(record), schedule, source, trusted, capture=_synthetic_capture,
    )
    gold_root, authority = tmp_path / "gold", tmp_path / "grade-authority"
    gold_root.mkdir()
    authority.mkdir()
    gold = project_context_gold(catalog_raw, expected_catalog_sha256=digest_bytes(catalog_raw),
                                expected_case_ids=record["case_ids"], include_retention=retention_projection_enabled)
    publish_member(gold_root, grade_release.GOLD_MEMBER, gold)
    release = dict(
        schema=grade_release.RELEASE_SCHEMA, attempt_id=record["attempt_id"], case_ids=record["case_ids"],
        admission_sha256=trusted.admission_sha256, criteria_sha256=record["criteria_sha256"],
        terminal_sha256=digest_bytes((completed / "terminal.json").read_bytes()),
        schedule_sha256=record["schedule_sha256"], gold_sha256=digest_bytes(gold),
    )
    if retention_projection_enabled:
        release.update(schema=grade_release.RETENTION_RELEASE_SCHEMA, catalog_sha256=digest_bytes(catalog_raw))
    return completed, requests, gold_root, authority, schedule, release
