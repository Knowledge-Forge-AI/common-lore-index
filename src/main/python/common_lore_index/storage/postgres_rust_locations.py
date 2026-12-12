"""Current, observed Rust syntax locations for one authorized publication."""

from dataclasses import dataclass
from typing import Any

from common_lore_index.graph.keys import GraphKeyError, parse_key
from common_lore_index.graph.rust_keys import MAX_RUST_KEY_BYTES, rust_item_key
from common_lore_index.storage.errors import StorageSchemaError
from common_lore_index.storage.rust_direct_authority import (
    ELIGIBILITY_REFUSAL_REASONS,
    RUST_DIRECT_ELIGIBILITY_CTE_SQL,
    RustDirectAuthorityRecord,
    RustDirectEligibilityQuery,
    _execute_read_only_fetchone,
    _record_from_columns,
)

_LOCATABLE_KINDS = {
    "rust.module": "mod",
    "rust.function": "fn",
    "rust.trait": "trait",
    "rust.impl": "impl",
}
_TREE_BASES = frozenset({"complete_tree", "partial_tree_usable_scope"})
_MEMBER_STATES = frozenset(
    {"complete", "error_incomplete", "macro_incomplete", "truncated"}
)

_LOCATIONS_SQL = f"""
WITH {RUST_DIRECT_ELIGIBILITY_CTE_SQL},
target_node AS MATERIALIZED (
    SELECT n.id, n.display_name, n.metadata_json
    FROM eligible_rust_authority auth
    JOIN public.canonical_nodes n
      ON n.repository_id = auth.repository_id AND n.last_seen_run_id = auth.run_id
    WHERE n.graph_key_version = 1 AND n.canonical_key = %(canonical_key)s::text AND n.kind = %(kind)s::text
    LIMIT 1
),
locator_window AS MATERIALIZED (
    SELECT DISTINCT e.path, e.start_line, e.end_line
    FROM eligible_rust_authority auth
    CROSS JOIN target_node n
    JOIN public.canonical_node_evidence link ON link.canonical_node_id = n.id
    JOIN public.canonical_evidence e
      ON e.id = link.canonical_evidence_id AND e.repository_id = auth.repository_id AND e.run_id = auth.run_id
    JOIN public.raw_observations raw
      ON raw.repository_id = e.repository_id AND raw.run_id = e.run_id AND raw.ordinal = e.raw_observation_ordinal
    WHERE pg_catalog.current_setting('transaction_read_only') = 'on'
      AND e.graph_key_version = 1
      AND link.link_kind = 'observed' AND e.raw_kind = 'rust.item' AND raw.kind = 'rust.item'
      AND raw.payload_json -> 'metadata' ->> 'pointer' = %(pointer)s::text
      AND e.path IS NOT NULL AND octet_length(e.path) <= %(maximum_path_bytes)s::int
      AND e.start_line > 0 AND e.end_line >= e.start_line
    ORDER BY e.path, e.start_line, e.end_line
    LIMIT %(window)s::int
)
SELECT pg_catalog.current_setting('transaction_read_only'), state.status,
       (SELECT run_id FROM eligible_rust_authority),
       COALESCE((SELECT jsonb_agg(jsonb_build_array(path, start_line, end_line)
                                  ORDER BY path, start_line, end_line) FROM locator_window), '[]'::jsonb),
       (SELECT jsonb_build_array(display_name, metadata_json ->> 'completeness_basis',
                                 metadata_json ->> 'member_list', metadata_json -> 'name_ambiguity',
                                 metadata_json ->> 'item_kind') FROM target_node),
       (SELECT jsonb_build_array(repository_id, authority_kind, run_id, graph_id, binding_id,
                                 source_generation, config_generation, extractor_generation,
                                 canonicalizer_generation, witnessed_identity, completed_run_count,
                                 completed_run_census_sha256) FROM eligible_rust_authority)
FROM rust_direct_eligibility_state state
"""


@dataclass(frozen=True, slots=True)
class RustSourceLocation:
    path: str
    start_line: int
    end_line: int


@dataclass(frozen=True, slots=True)
class RustSyntaxNode:
    display_name: str
    completeness_basis: str
    member_list: str | None
    name_ambiguity: int
    item_kind: str


@dataclass(frozen=True, slots=True)
class RustNodeLocations:
    authority_status: str
    run_id: int | None
    locations: tuple[RustSourceLocation, ...]
    has_more: bool
    node: RustSyntaxNode | None = None
    authority: RustDirectAuthorityRecord | None = None


def _rust_location_key(canonical_key: str) -> tuple[str, str, str]:
    try:
        if (
            type(canonical_key) is not str
            or len(canonical_key.encode("utf-8")) > MAX_RUST_KEY_BYTES
        ):
            raise GraphKeyError("invalid Rust item key length")
        parsed = parse_key(canonical_key)
        if (
            parsed.namespace not in _LOCATABLE_KINDS
            or rust_item_key(parsed.namespace, *parsed.segments) != canonical_key
        ):
            raise GraphKeyError("unsupported Rust location key")
        path = parse_key(parsed.segments[0]).path
        if path is None or any(ord(char) < 0x20 or ord(char) == 0x7F for char in path):
            raise GraphKeyError("unsupported Rust source path")
        return parsed.namespace, path, parsed.segments[1]
    except (GraphKeyError, UnicodeError, TypeError):
        raise ValueError("invalid Rust location key") from None


def _rust_location(row: Any, expected_path: str) -> RustSourceLocation:
    if type(row) is not list or len(row) != 3:
        raise StorageSchemaError("invalid Rust location row")
    path, start, end = row
    if (
        type(path) is not str
        or path != expected_path
        or type(start) is not int
        or type(end) is not int
        or not 0 < start <= end
    ):
        raise StorageSchemaError("invalid Rust location row")
    return RustSourceLocation(path, start, end)


def _rust_syntax_node(row: Any, kind: str) -> RustSyntaxNode | None:
    if row is None:
        return None
    if type(row) is not list or len(row) != 5:
        raise StorageSchemaError("invalid Rust syntax node")
    display_name, completeness, member_list, ambiguity, item_kind = row
    if (
        type(display_name) is not str
        or not display_name
        or type(completeness) is not str
        or completeness not in _TREE_BASES
        or (
            member_list is not None
            and (type(member_list) is not str or member_list not in _MEMBER_STATES)
        )
        or type(ambiguity) is not int
        or ambiguity < 0
        or item_kind != _LOCATABLE_KINDS[kind]
    ):
        raise StorageSchemaError("invalid Rust syntax node")
    return RustSyntaxNode(display_name, completeness, member_list, ambiguity, item_kind)


def _read_rust_node_locations(
    connection: Any,
    eligibility: RustDirectEligibilityQuery,
    canonical_key: str,
    *,
    limit: int = 10,
) -> RustNodeLocations:
    """Read eligibility and its matching observed locations in the same statement."""
    if (
        type(eligibility) is not RustDirectEligibilityQuery
        or type(limit) is not int
        or not 1 <= limit <= 100
    ):
        raise ValueError("invalid Rust locations request")
    kind, expected_path, pointer = _rust_location_key(canonical_key)
    params = eligibility.sql_params() | {
        "canonical_key": canonical_key,
        "kind": kind,
        "pointer": pointer,
        "maximum_path_bytes": MAX_RUST_KEY_BYTES,
        "window": limit + 1,
    }
    row = _execute_read_only_fetchone(connection, _LOCATIONS_SQL, params)
    if type(row) is not tuple or len(row) != 6 or row[0] != "on":
        raise StorageSchemaError(
            "Rust location readback requires a read-only transaction"
        )
    _, status, run_id, locations, node_row, authority_row = row
    if type(locations) is not list or len(locations) > limit + 1:
        raise StorageSchemaError("invalid Rust location window")
    if status == "eligible" and type(run_id) is int and run_id > 0:
        decoded = tuple(
            _rust_location(location, expected_path) for location in locations
        )
        node = _rust_syntax_node(node_row, kind)
        if type(authority_row) is not list or (node is None and decoded):
            raise StorageSchemaError("invalid Rust location authority")
        authority = _record_from_columns(tuple(authority_row))
        if (authority.run_id, authority.graph_id, authority.binding_id) != (
            run_id,
            eligibility.graph_id,
            eligibility.binding_id,
        ):
            raise StorageSchemaError("invalid Rust location authority")
        return RustNodeLocations(
            status, run_id, decoded[:limit], len(decoded) > limit, node, authority
        )
    if (
        type(status) is str
        and status in ELIGIBILITY_REFUSAL_REASONS
        and run_id is None
        and not locations
        and node_row is None
        and authority_row is None
    ):
        return RustNodeLocations(status, None, (), False)
    raise StorageSchemaError("invalid Rust location authority")
