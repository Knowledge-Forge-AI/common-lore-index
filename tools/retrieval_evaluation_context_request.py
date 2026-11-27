"""Exact request custody for scoring-free context execution."""

from dataclasses import dataclass, fields
from types import MappingProxyType

from common_lore_index.retrieval.context_assembly import ContextReadPort
from common_lore_index.retrieval.context_budget import validate_budget_bytes
from common_lore_index.retrieval.context_contracts import ContextRequest, ContextRequestError, ExpectedPublicationPin
from common_lore_index.retrieval.query_contracts import QueryEnvelope
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_context_graph_execution import ContextGraphObservation, observe_context_graph
from retrieval_evaluation_context_native import ContextNativeView, execute_context_native_task
from retrieval_supplement_primitives import (
    canonical_bytes, check_keys, digest_bytes, digest_value, require, safe_id, strict_json, text,
)


SCHEMA = "cloe-context-execution-request-v1"
MAX_REQUEST_BYTES = 16384
_NATIVE_ARM = "native_tools_baseline"
_GRAPH_ARMS = {
    "current_graph_navigation_sqlite": "sqlite",
    "current_graph_navigation_postgres": "postgresql",
    "intent_navigation_sqlite": "sqlite",
    "intent_navigation_postgres": "postgresql",
    "compact_context_16k_sqlite": "sqlite",
    "compact_context_16k_postgres": "postgresql",
}
_GRAPH_MODES = frozenset({"current_literal_enumeration", "exact_identity", "ranked_discovery", "graph_investigation"})
_GRAPH_FIELDS = ("mode", "query", "canonical_key", "intent", "kinds", "budget_bytes", "expand_depth")
_NATIVE_FIELDS = ("mode", "query", "expand_depth")
_REQUEST_FIELDS = ("schema", "case_id", "arm", "repetition", "graph_id", "bindings", "scope", "request")


@dataclass(frozen=True, slots=True)
class ContextExecutionSlot:
    case_id: str
    arm: str
    repetition: int


@dataclass(frozen=True, slots=True)
class GraphExecutionRequest:
    slot: ContextExecutionSlot
    request: ContextRequest


@dataclass(frozen=True, slots=True)
class NativeExecutionRequest:
    slot: ContextExecutionSlot
    graph_id: str
    bindings: tuple[str, ...]
    view_sha256: str
    mode: str
    query: str | None
    expand_depth: int


def _text(value: object, label: str, *, maximum: int) -> str:
    result = text(value, label, maximum=maximum)
    require(
        result == result.strip() and all(ord(char) >= 32 and ord(char) != 127 for char in result),
        f"{label}:control_or_surrounding_whitespace",
    )
    return result


def _optional_text(value: object, label: str) -> str | None:
    return None if value is None else _text(value, label, maximum=800)


def _identifiers(value: object, label: str, *, allow_empty: bool = False) -> tuple[str, ...]:
    require(type(value) is list and len(value) <= 32 and (value or allow_empty), f"{label}:list")
    assert isinstance(value, list)
    result = tuple(_text(item, label, maximum=128) for item in value)
    require(len(set(result)) == len(result), f"{label}:duplicate")
    return result


def _graph_request(
    row: object, scope: object, slot: ContextExecutionSlot, graph_id: str, bindings: tuple[str, ...],
) -> GraphExecutionRequest:
    request = check_keys(row, _GRAPH_FIELDS, "context_graph_request")
    scope_fields = check_keys(scope, ("expected_publication",), "context_graph_scope")
    pin_fields = check_keys(
        scope_fields["expected_publication"], (field.name for field in fields(ExpectedPublicationPin)), "context_graph_pin",
    )
    for key in ("publication_bundle_id", "snapshot_manifest_id", "job_id", "extraction_receipt_id"):
        _text(pin_fields[key], "context_graph_pin_" + key, maximum=256)
    pin = ExpectedPublicationPin(**pin_fields)
    mode = safe_id(request["mode"], "context_graph_mode")
    require(mode in _GRAPH_MODES, "context_graph_mode:unsupported")
    require((mode == "current_literal_enumeration") == slot.arm.startswith("current_graph_navigation_"),
            "context_graph_mode:arm_mismatch")
    depth = request["expand_depth"]
    require(type(depth) is int and depth in (0, 1), "context_graph_request:depth")
    compact = slot.arm.startswith("compact_context_")
    require(compact or depth == 0, "context_graph_request:arm_depth")
    budget = request["budget_bytes"]
    require(validate_budget_bytes(budget) is None and (compact or budget == 65536), "context_graph_request:budget")
    kinds = _identifiers(request["kinds"], "context_graph_kinds", allow_empty=True)
    require(mode != "current_literal_enumeration" or not kinds, "context_graph_request:literal_kinds")
    query = ContextRequest(
        graph_id=graph_id, mode=mode, query=_optional_text(request["query"], "context_graph_query"),
        canonical_key=_optional_text(request["canonical_key"], "context_graph_key"),
        intent=_optional_text(request["intent"], "context_graph_intent"),
        kinds=kinds, bindings=bindings, path_prefixes=MappingProxyType({}), source_roots=MappingProxyType({}),
        budget_bytes=budget, max_items=16, expand_depth=depth, expected_publication=pin,
    )
    try:
        query.validate()
    except ContextRequestError as error:
        raise ContextRequestError("invalid context execution request", refusal_reason=error.refusal_reason) from None
    return GraphExecutionRequest(slot, query)


def _native_request(
    row: object, scope: object, slot: ContextExecutionSlot, graph_id: str, bindings: tuple[str, ...],
) -> NativeExecutionRequest:
    request = check_keys(row, _NATIVE_FIELDS, "context_native_request")
    scope_fields = check_keys(scope, ("view_sha256",), "context_native_scope")
    view_sha256 = digest_value(scope_fields["view_sha256"], "context_native_view")
    mode = safe_id(request["mode"], "context_native_mode")
    require(mode in {"exact_identity", "ranked_discovery", "graph_investigation"}, "context_native_mode:unsupported")
    depth = request["expand_depth"]
    require(type(depth) is int and depth in (0, 1), "context_native_request:depth")
    query = _optional_text(request["query"], "context_native_query")
    # Preserve the existing native comparator's unavailable and missing-query outcomes.
    return NativeExecutionRequest(slot, graph_id, bindings, view_sha256, mode, query, depth)


def decode_context_execution_request(
    raw: bytes, *, expected_sha256: str,
) -> GraphExecutionRequest | NativeExecutionRequest:
    """Match the supplied digest and validate an execution-only request.

    The caller must establish the digest's authority before using this codec.
    """
    require(type(raw) is bytes and len(raw) <= MAX_REQUEST_BYTES, "context_request:bytes")
    require(digest_bytes(raw) == digest_value(expected_sha256, "context_request_sha256"), "context_request:digest")
    row = check_keys(strict_json(raw, maximum_bytes=MAX_REQUEST_BYTES), _REQUEST_FIELDS, "context_request")
    require(raw == canonical_bytes(row), "context_request:noncanonical")
    require(row["schema"] == SCHEMA, "context_request:schema")
    arm = safe_id(row["arm"], "context_arm")
    require(arm == _NATIVE_ARM or arm in _GRAPH_ARMS, "context_request:arm")
    repetition = row["repetition"]
    require(type(repetition) is int and 1 <= repetition <= 3, "context_request:repetition")
    slot = ContextExecutionSlot(safe_id(row["case_id"], "context_case"), arm, repetition)
    graph_id = safe_id(row["graph_id"], "context_graph")
    bindings = _identifiers(row["bindings"], "context_bindings")
    if arm == _NATIVE_ARM:
        return _native_request(row["request"], row["scope"], slot, graph_id, bindings)
    return _graph_request(row["request"], row["scope"], slot, graph_id, bindings)


def observe_projected_context_graph(
    raw: bytes, *, expected_sha256: str, adapter: ContextReadPort,
) -> ContextGraphObservation:
    """Check the request digest and graph destination before calling the read port."""
    admitted = decode_context_execution_request(raw, expected_sha256=expected_sha256)
    require(isinstance(admitted, GraphExecutionRequest), "context_request:not_graph")
    assert isinstance(admitted, GraphExecutionRequest)
    return _observe_admitted_graph(admitted, adapter)


def _observe_admitted_graph(admitted: GraphExecutionRequest, adapter: ContextReadPort) -> ContextGraphObservation:
    require(
        adapter.graph_id == admitted.request.graph_id and adapter.backend == _GRAPH_ARMS[admitted.slot.arm],
        "context_graph_scope:destination",
    )
    return observe_context_graph(admitted.request, adapter)


def observe_projected_context_native(
    raw: bytes, *, expected_sha256: str, view: ContextNativeView,
) -> tuple[ExecutionState, QueryEnvelope, int, ByteLayerAccounting]:
    """Check the request digest and exact native view before launching Git."""
    admitted = decode_context_execution_request(raw, expected_sha256=expected_sha256)
    require(isinstance(admitted, NativeExecutionRequest), "context_request:not_native")
    assert isinstance(admitted, NativeExecutionRequest)
    return _observe_admitted_native(admitted, view)


def _observe_admitted_native(
    admitted: NativeExecutionRequest, view: ContextNativeView,
) -> tuple[ExecutionState, QueryEnvelope, int, ByteLayerAccounting]:
    require(view.manifest_sha256 == admitted.view_sha256, "context_native_scope:view")
    require(
        view.identity.get("graph_id") == admitted.graph_id
        and {binding for binding, _ in view.path_to_binding.values()} == set(admitted.bindings),
        "context_native_scope:destination",
    )
    return execute_context_native_task(
        admitted, view, graph_id=admitted.graph_id, selected_binding_ids=admitted.bindings,
    )
