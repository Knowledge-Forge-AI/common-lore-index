"""Scoring-free context observation receipts bound to exact request bytes."""

from dataclasses import asdict, dataclass
from typing import Any

from common_lore_index.retrieval.context_assembly import ContextReadPort
from common_lore_index.retrieval.context_budget import serialize_compact_json
from common_lore_index.retrieval.context_contracts import (
    BUDGET_ERROR_HARD_CAP_BYTES, COMPACT_CONTEXT_SCHEMA_VERSION, MAX_BUDGET_BYTES, MIN_BUDGET_BYTES,
    PACKET_STATUSES, PACKET_TOP_LEVEL_KEYS,
)
from common_lore_index.retrieval.query_contracts import (
    DEFAULT_ORDERING_POLICY_VERSION, CapabilityState, MatchSurface, QueryEnvelope, QueryMode, QueryScope,
)
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_context_graph_execution import ContextGraphObservation, verify_current_literal_packet
from retrieval_evaluation_context_native import ContextNativeView
from retrieval_evaluation_context_request import (
    ContextExecutionSlot, GraphExecutionRequest, NativeExecutionRequest, _GRAPH_ARMS,
    _observe_admitted_graph, _observe_admitted_native, decode_context_execution_request,
)
from retrieval_evaluation_git_grep import DEFAULT_MAX_STDOUT_BYTES
from retrieval_supplement_primitives import (
    canonical_bytes, check_keys, digest_bytes, digest_value, require, strict_json, text,
)


SCHEMA = "cloe-context-execution-observation-v1"
MAX_OBSERVATION_BYTES = 16 * 1024 * 1024
_FIELDS = ("schema", "slot", "request_sha256", "kind", "output")
_PACKET_EXTRAS = {"reason", "refusal_code", "unavailable_reason"}
_BUDGET_ERROR_FIELDS = (
    "schema", "status", "reason", "budget_bytes", "min_budget_bytes", "max_budget_bytes", "required_min_bytes",
)
_NATIVE_UNAVAILABLE_REASON = "native_filesystem_has_no_typed_graph_relationships"
_NATIVE_PREFLIGHT_FAILURES = {"native_manifest_mismatch", "native_identity_selection_mismatch"}
_NATIVE_GREP_FAILURES = {"failed", "failed_timeout", "failed_stdout_overflow", "malformed_native_output"}
_NATIVE_CAPABILITIES = {
    ExecutionState.COMPLETED: CapabilityState.AVAILABLE,
    ExecutionState.UNAVAILABLE: CapabilityState.UNAVAILABLE,
    ExecutionState.FAILED: CapabilityState.FAILED,
}


@dataclass(frozen=True, slots=True)
class NativeContextObservation:
    state: ExecutionState
    envelope: QueryEnvelope
    elapsed_ns: int
    accounting: ByteLayerAccounting


@dataclass(frozen=True, slots=True)
class ContextExecutionObservation:
    slot: ContextExecutionSlot
    request_sha256: str
    measurement: ContextGraphObservation | NativeContextObservation


def _wire(admitted: GraphExecutionRequest | NativeExecutionRequest, request_sha256: str,
          kind: str, output: dict[str, Any]) -> bytes:
    raw = canonical_bytes({
        "schema": SCHEMA, "slot": asdict(admitted.slot), "request_sha256": request_sha256,
        "kind": kind, "output": output,
    })
    require(len(raw) <= MAX_OBSERVATION_BYTES, "context_observation:too_large")
    return raw


def capture_projected_context_graph(raw: bytes, *, expected_sha256: str, adapter: ContextReadPort) -> bytes:
    """Run a digest-bound graph request and retain the exact packet bytes."""
    admitted = decode_context_execution_request(raw, expected_sha256=expected_sha256)
    require(isinstance(admitted, GraphExecutionRequest), "context_request:not_graph")
    assert isinstance(admitted, GraphExecutionRequest)
    measured = _observe_admitted_graph(admitted, adapter)
    packet = serialize_compact_json(measured.packet)
    require(len(packet) == measured.serialized_bytes, "context_graph_observation:byte_count")
    return _wire(admitted, expected_sha256, "graph", {
        "packet_json": packet.decode("utf-8"), "serialized_bytes": measured.serialized_bytes,
        "elapsed_ms": measured.elapsed_ms,
    })


def capture_projected_context_native(raw: bytes, *, expected_sha256: str, view: ContextNativeView) -> bytes:
    """Run a digest-bound native request and retain its ungraded locator envelope."""
    admitted = decode_context_execution_request(raw, expected_sha256=expected_sha256)
    require(isinstance(admitted, NativeExecutionRequest), "context_request:not_native")
    assert isinstance(admitted, NativeExecutionRequest)
    state, envelope, elapsed_ns, accounting = _observe_admitted_native(admitted, view)
    return _wire(admitted, expected_sha256, "native", {
        "state": state.value, "envelope": envelope.to_dict(), "elapsed_ns": elapsed_ns,
        "accounting": accounting.to_dict(),
    })


def _nonnegative(value: object, code: str) -> int:
    require(type(value) is int and value >= 0, code)
    assert isinstance(value, int)
    return value


def _graph_measurement(output: object, admitted: GraphExecutionRequest) -> ContextGraphObservation:
    row = check_keys(output, ("packet_json", "serialized_bytes", "elapsed_ms"), "context_graph_observation")
    budget = admitted.request.budget_bytes
    raw = text(row["packet_json"], "context_graph_packet", maximum=budget).encode("utf-8")
    require(len(raw) == _nonnegative(row["serialized_bytes"], "context_graph_observation:byte_count"),
            "context_graph_observation:byte_count")
    packet = strict_json(raw, maximum_bytes=budget)
    require(isinstance(packet, dict) and packet.get("schema") == COMPACT_CONTEXT_SCHEMA_VERSION,
            "context_graph_observation:packet")
    require(packet.get("status") in PACKET_STATUSES, "context_graph_observation:status")
    try:
        canonical = serialize_compact_json(packet)
    except UnicodeEncodeError:
        raise ValueError("context_graph_observation:packet_bytes") from None
    require(raw == canonical, "context_graph_observation:packet_bytes")
    if packet["status"] == "budget_error":
        check_keys(packet, _BUDGET_ERROR_FIELDS, "context_graph_budget_error")
        require(type(packet["budget_bytes"]) is int and packet["budget_bytes"] == budget,
                "context_graph_observation:budget")
        require(len(raw) <= BUDGET_ERROR_HARD_CAP_BYTES, "context_graph_observation:budget_error_size")
        require(
            packet["reason"] == "required_envelope_does_not_fit"
            and type(packet["required_min_bytes"]) is int and packet["required_min_bytes"] > budget
            and type(packet["min_budget_bytes"]) is int and packet["min_budget_bytes"] == MIN_BUDGET_BYTES
            and type(packet["max_budget_bytes"]) is int and packet["max_budget_bytes"] == MAX_BUDGET_BYTES,
            "context_graph_observation:budget_error_fields",
        )
    else:
        keys = set(packet) - _PACKET_EXTRAS
        require(keys == set(PACKET_TOP_LEVEL_KEYS), "context_graph_observation:packet_fields")
        scope = packet["scope"]
        require(isinstance(scope, dict) and scope.get("graph_id") == admitted.request.graph_id
                and scope.get("backend") == _GRAPH_ARMS[admitted.slot.arm], "context_graph_observation:destination")
        require(packet.get("requested_mode") == admitted.request.mode, "context_graph_observation:mode")
        request = packet["request"]
        require(isinstance(request, dict) and type(request.get("budget_bytes")) is int
                and request["budget_bytes"] == budget, "context_graph_observation:budget")
        work = packet["work_ledger"]
        require(isinstance(work, dict) and type(work.get("actual_bytes")) is int
                and work["actual_bytes"] == len(raw), "context_graph_observation:actual_bytes")
    verify_current_literal_packet(admitted.request, packet)
    return ContextGraphObservation(packet, len(raw), _nonnegative(row["elapsed_ms"], "context_graph_observation:elapsed"))


def _validate_native_hits(envelope: QueryEnvelope, bindings: tuple[str, ...]) -> None:
    for hit in envelope.hits:
        locator = hit.locator
        require(
            locator.binding_id in bindings and locator.start_line is not None and locator.end_line == locator.start_line
            and all(value is None for value in (
                locator.canonical_key, locator.evidence_key, locator.link_kind, hit.score, hit.snippet_digest,
                hit.chunk_id, hit.representation_version, hit.artifact_privacy,
            )),
            "context_native_observation:locator",
        )
    locators = tuple(hit.locator.identity_key() for hit in envelope.hits)
    require(locators == tuple(sorted(set(locators))), "context_native_observation:locator_order")


def _validate_native_provenance(
    envelope: QueryEnvelope, admitted: NativeExecutionRequest, state: ExecutionState,
) -> bool:
    """Return whether the outcome finished before Git grep ran."""
    expected: dict[str, object] = {
        "adapter_id": "native_context_fixture", "backend": "native_filesystem",
        "source_manifest_sha256": admitted.view_sha256,
    }
    observed = envelope.provenance
    unsupported = admitted.expand_depth > 0 or admitted.mode == "graph_investigation"
    if state == ExecutionState.FAILED:
        reason = observed.get("failure_reason")
        require(type(reason) is str and observed == (expected | {"failure_reason": reason}),
                "context_native_observation:provenance")
        if reason in _NATIVE_PREFLIGHT_FAILURES:
            return True
        require(not unsupported and (
            reason == "native_query_missing" if admitted.query is None else reason in _NATIVE_GREP_FAILURES
        ), "context_native_observation:outcome")
        return reason == "native_query_missing"

    expected["canonical_identity_claimed"] = False
    if state == ExecutionState.COMPLETED:
        require(not unsupported and admitted.query is not None, "context_native_observation:outcome")
        expected["git_version"] = text(observed.get("git_version"), "context_native_git_version", maximum=256)
    else:
        require(unsupported and envelope.unavailable_reason == _NATIVE_UNAVAILABLE_REASON,
                "context_native_observation:outcome")
    require(canonical_bytes(dict(observed)) == canonical_bytes(expected), "context_native_observation:provenance")
    return state == ExecutionState.UNAVAILABLE


def _native_accounting(output: object, elapsed_ns: int, *, preflight_only: bool) -> ByteLayerAccounting:
    accounting = check_keys(output, ByteLayerAccounting().to_dict(), "context_native_accounting")
    for field in ("artifact_store_bytes_read", "model_tokens_spent", "agent_completion_cost_usd", "internal_source_io_bytes"):
        require(accounting[field] is None, "context_native_accounting:unobserved_layer")
    stdout_bytes = _nonnegative(accounting["observed_output_payload_bytes"], "context_native_accounting:bytes")
    require(stdout_bytes <= DEFAULT_MAX_STDOUT_BYTES, "context_native_accounting:bytes")
    require(not preflight_only or (stdout_bytes == 0 and elapsed_ns == 0), "context_native_accounting:preflight")
    return ByteLayerAccounting(**accounting)


def _native_measurement(output: object, admitted: NativeExecutionRequest) -> NativeContextObservation:
    row = check_keys(output, ("state", "envelope", "elapsed_ns", "accounting"), "context_native_observation")
    require(type(row["state"]) is str and row["state"] in _NATIVE_CAPABILITIES,
            "context_native_observation:state")
    state = ExecutionState(row["state"])
    require(isinstance(row["envelope"], dict), "context_native_observation:envelope")
    try:
        envelope = QueryEnvelope.from_mapping(row["envelope"])
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        raise ValueError("context_native_observation:envelope") from None
    require(canonical_bytes(envelope.to_dict()) == canonical_bytes(row["envelope"]),
            "context_native_observation:envelope")
    completed = state == ExecutionState.COMPLETED
    require(
        _NATIVE_CAPABILITIES[state] == envelope.capability_state
        and envelope.requested_mode == envelope.effective_mode == QueryMode.LITERAL_CAPTURED_TEXT
        and envelope.match_surface == (MatchSurface.CAPTURED_TEXT if completed else MatchSurface.NONE)
        and envelope.scope_complete is completed and envelope.fallback is None
        and envelope.refusal_code is None and not envelope.omissions
        and (state == ExecutionState.UNAVAILABLE or envelope.unavailable_reason is None)
        and envelope.ordering_policy_version == DEFAULT_ORDERING_POLICY_VERSION,
        "context_native_observation:capability",
    )
    require(envelope.scope == QueryScope(
        graph_id=admitted.graph_id, backend="native_filesystem", selected_binding_ids=tuple(sorted(admitted.bindings)),
    ), "context_native_observation:destination")
    _validate_native_hits(envelope, admitted.bindings)
    preflight_only = _validate_native_provenance(envelope, admitted, state)
    elapsed_ns = _nonnegative(row["elapsed_ns"], "context_native_observation:elapsed")
    accounting = _native_accounting(row["accounting"], elapsed_ns, preflight_only=preflight_only)
    require(not envelope.hits or bool(accounting.observed_output_payload_bytes), "context_native_accounting:missing_hit_bytes")
    return NativeContextObservation(state, envelope, elapsed_ns, accounting)


def decode_context_observation(
    raw: bytes, *, expected_sha256: str, request_raw: bytes, expected_request_sha256: str,
) -> ContextExecutionObservation:
    """Match externally supplied request and receipt digests before reading the observation."""
    require(type(raw) is bytes and len(raw) <= MAX_OBSERVATION_BYTES, "context_observation:bytes")
    require(digest_bytes(raw) == digest_value(expected_sha256, "context_observation_sha256"),
            "context_observation:digest")
    row = check_keys(strict_json(raw, maximum_bytes=MAX_OBSERVATION_BYTES), _FIELDS, "context_observation")
    require(raw == canonical_bytes(row), "context_observation:noncanonical")
    require(row["schema"] == SCHEMA, "context_observation:schema")
    request = decode_context_execution_request(request_raw, expected_sha256=expected_request_sha256)
    require(row["request_sha256"] == expected_request_sha256, "context_observation:request")
    require(canonical_bytes(row["slot"]) == canonical_bytes(asdict(request.slot)), "context_observation:slot")
    if isinstance(request, GraphExecutionRequest):
        require(row["kind"] == "graph", "context_observation:kind")
        measurement: ContextGraphObservation | NativeContextObservation = _graph_measurement(row["output"], request)
    else:
        require(row["kind"] == "native", "context_observation:kind")
        measurement = _native_measurement(row["output"], request)
    return ContextExecutionObservation(request.slot, expected_request_sha256, measurement)
