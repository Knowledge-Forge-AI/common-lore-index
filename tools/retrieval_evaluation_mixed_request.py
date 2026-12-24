"""Exact request correspondence for scoring-free mixed-v1 execution."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from common_lore_index.retrieval.query_contracts import MatchSurface, QueryMode
from retrieval_evaluation_mixed_policy import (
    MIXED_V1_BINDINGS, MIXED_V1_BODY_BINDINGS, MIXED_V1_GRAPH_ID, binding_id_for_alias,
)
from retrieval_evaluation_scope import W3_DEFAULT_ARMS, evaluation_path_prefix, source_path_matches_prefix
from retrieval_supplement_primitives import (
    canonical_bytes, check_keys, digest_bytes, digest_value, fail, integer, require,
    safe_id, safe_relative_path, strict_json, text,
)

from source_navigation_consumer import MAX_SOURCE_LINES


SCHEMA = "cloe-mixed-execution-request-v1"
MAX_REQUEST_BYTES = 16384
_REQUEST_FIELDS = (
    "schema", "task_id", "arm", "repetition", "graph_id", "generation", "selected_bindings",
    "source_path_prefix", "requested_mode", "intended_match_surface", "question", "query_plan", "destination",
)
_HANDOFF_FIELDS = frozenset({
    "binding_alias", "binding_id", "source_relative_path", "start_line", "end_line", "expected_substring",
})
_PLAN_CHOICES = {
    "workflow": {"direct_handoff"},
    "lexical_query_style": {"ranked_terms", "normalized_phrase", "literal_captured_text"},
    "projection_query_mode": {"literal", "lexical"},
}
_NATIVE_ARM = "native_tools_baseline"
_FTS_ARM = "postgres_native_fts:postgresql"
_QUERY_FIELDS = frozenset({"query", "limit"})
# Catalog intent names describe the requested evaluation surface. Adapters
# independently report the observed product MatchSurface in their envelope.
_SURFACES = ({surface.value for surface in MatchSurface} - {"none"}) | {"canonical_graph", "extracted_metadata"}
_MODES = {mode.value for mode in QueryMode}


@dataclass(frozen=True, slots=True)
class MixedExecutionRequest:
    task_id: str
    arm: str
    repetition: int
    graph_id: str
    generation: int
    selected_bindings: tuple[str, ...]
    source_path_prefix: str | None = field(repr=False)
    requested_mode: str
    intended_match_surface: str
    question: str = field(repr=False)
    permitted_query_plan: Mapping[str, str | int | bool | tuple[str, ...]] = field(repr=False)
    destination_sha256: str


def _bindings(value: object) -> tuple[str, ...]:
    require(type(value) is list and 1 <= len(value) <= len(MIXED_V1_BINDINGS), "mixed_request:bindings")
    assert isinstance(value, list)
    bindings = tuple(safe_id(item, "mixed_binding") for item in value)
    require(set(bindings) <= set(MIXED_V1_BINDINGS), "mixed_request:unknown_binding")
    require(len(set(bindings)) == len(bindings), "mixed_request:duplicate_binding")
    return bindings


def _wire_text(value: object, label: str, *, maximum: int = 2048) -> str:
    result = text(value, label, maximum=maximum)
    require(not any(ord(char) < 32 or ord(char) == 127 for char in result), f"{label}:control")
    return result


def _plan_keys(arm: str, mode: str, direct: bool) -> tuple[frozenset[str], frozenset[str]]:
    graph = arm.startswith("current_graph_baseline:")
    if direct:
        if arm == _NATIVE_ARM:
            return _HANDOFF_FIELDS, _HANDOFF_FIELDS | {"workflow"}
        if graph:
            return frozenset({"canonical_key"}), frozenset({"canonical_key", "workflow"})
        return frozenset(), frozenset({"workflow"})
    required = frozenset({"query"})
    if graph and mode == "graph_investigation":
        required |= {"seed_node"}
    if graph:
        return required, required | _QUERY_FIELDS | {"graph_query"}
    if arm == _NATIVE_ARM:
        return required, _QUERY_FIELDS | {"patterns", "fixed_strings", "ignore_case"}
    if arm == _FTS_ARM:
        return required, _QUERY_FIELDS | {"lexical_query_style", "projection_query_mode"}
    return required, _QUERY_FIELDS


def _plan_value(key: str, value: object) -> str | int | bool | tuple[str, ...]:
    if key in _PLAN_CHOICES:
        selected = safe_id(value, "mixed_plan_" + key)
        require(selected in _PLAN_CHOICES[key], "mixed_plan:unsupported_choice")
        return selected
    if key == "patterns":
        require(type(value) is list and 1 <= len(value) <= 16, "mixed_plan:patterns")
        assert isinstance(value, list)
        return tuple(_wire_text(item, "mixed_pattern", maximum=1024) for item in value)
    if key == "limit":
        return integer(value, "mixed_plan_limit", 1, 100)
    if key in {"start_line", "end_line"}:
        return integer(value, "mixed_plan_line", 1, 2**31 - 1)
    if key in {"fixed_strings", "ignore_case"}:
        require(type(value) is bool, "mixed_plan:boolean_required")
        assert isinstance(value, bool)
        return value
    if key == "source_relative_path":
        path = safe_relative_path(value)
        require(not path.startswith("~"), "mixed_plan:handoff_path")
        return path
    if key == "expected_substring":
        return text(value, "mixed_plan_recheck", maximum=2048)
    return _wire_text(value, "mixed_plan_" + key)


def _query_plan(
    value: object, *, surface: str, arm: str, mode: str, bindings: tuple[str, ...], prefix: str | None,
) -> Mapping[str, str | int | bool | tuple[str, ...]]:
    direct = surface == "direct_handoff"
    required, allowed = _plan_keys(arm, mode, direct)
    require(type(value) is dict and required <= value.keys() <= allowed, "mixed_plan:fields")
    assert isinstance(value, dict)
    plan = {key: _plan_value(key, item) for key, item in value.items()}
    if direct and arm == _NATIVE_ARM:
        alias = str(plan["binding_alias"])
        require(alias in bindings and plan["binding_id"] == binding_id_for_alias(alias), "mixed_plan:handoff_binding")
        require(alias in MIXED_V1_BODY_BINDINGS, "mixed_plan:handoff_body_binding")
        require(source_path_matches_prefix(str(plan["source_relative_path"]), prefix), "mixed_plan:handoff_scope")
        start, end = plan["start_line"], plan["end_line"]
        assert type(start) is int and type(end) is int
        require(0 <= end - start < MAX_SOURCE_LINES, "mixed_plan:handoff_range")
    return MappingProxyType(plan)


def decode_mixed_execution_request(
    raw: bytes, *, expected_sha256: str, destination_sha256: str,
) -> MixedExecutionRequest:
    """Validate one projected slot using independently supplied byte and destination identities."""
    require(type(raw) is bytes and len(raw) <= MAX_REQUEST_BYTES, "mixed_request:bytes")
    require(digest_bytes(raw) == digest_value(expected_sha256, "mixed_request_sha256"), "mixed_request:digest")
    row = check_keys(strict_json(raw, maximum_bytes=MAX_REQUEST_BYTES), _REQUEST_FIELDS, "mixed_request")
    require(raw == canonical_bytes(row), "mixed_request:noncanonical")
    require(row["schema"] == SCHEMA and row["graph_id"] == MIXED_V1_GRAPH_ID, "mixed_request:schema_or_graph")
    arm = text(row["arm"], "mixed_arm", maximum=64)
    require(arm in W3_DEFAULT_ARMS, "mixed_request:arm")
    destination_key = "native_view_sha256" if arm == _NATIVE_ARM else "publication_sha256"
    destination = check_keys(row["destination"], (destination_key,), "mixed_destination")
    bound = digest_value(destination[destination_key], destination_key)
    require(bound == digest_value(destination_sha256, "mixed_destination_sha256"), "mixed_destination:mismatch")
    bindings = _bindings(row["selected_bindings"])
    raw_prefix = row["source_path_prefix"]
    prefix_text = None if raw_prefix is None else _wire_text(raw_prefix, "mixed_prefix", maximum=512)
    try:
        scope = evaluation_path_prefix(prefix_text)
    except ValueError:
        fail("mixed_prefix:invalid_scope")
    prefix = None if scope is None else scope.raw
    mode = safe_id(row["requested_mode"], "mixed_mode")
    require(mode in _MODES, "mixed_request:mode")
    surface = safe_id(row["intended_match_surface"], "mixed_surface")
    require(surface in _SURFACES, "mixed_request:surface")
    task_id = safe_id(row["task_id"], "mixed_task")
    if arm == _NATIVE_ARM and surface == "direct_handoff":
        require(len(task_id) <= 124, "mixed_task:handoff_id_length")
    plan = _query_plan(row["query_plan"], surface=surface, arm=arm, mode=mode, bindings=bindings, prefix=prefix)
    return MixedExecutionRequest(
        task_id=task_id, arm=arm,
        repetition=integer(row["repetition"], "mixed_repetition", 1, 3),
        graph_id=MIXED_V1_GRAPH_ID, generation=integer(row["generation"], "mixed_generation", 1, 2),
        selected_bindings=bindings, source_path_prefix=prefix, requested_mode=mode, intended_match_surface=surface,
        question=_wire_text(row["question"], "mixed_question"),
        permitted_query_plan=plan, destination_sha256=bound,
    )
