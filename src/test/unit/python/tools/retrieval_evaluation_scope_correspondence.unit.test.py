"""Literal scope admission must never widen a directory selection."""
from __future__ import annotations

from collections.abc import Callable
from itertools import product
from pathlib import Path
from typing import Any, cast

import pytest

from common_lore_index.retrieval.query_contracts import (
    DEFAULT_ORDERING_POLICY_VERSION, QUERY_CONTRACT_VERSION, CapabilityState, MatchSurface, QueryEnvelope,
    QueryMode, QueryScope,
)
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_mixed_observation import capture_scheduled_mixed_observation
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_mixed_request import SCHEMA, MixedExecutionRequest, decode_mixed_execution_request
from retrieval_evaluation_mixed_schedule import (
    SCHEMA as SCHEDULE_SCHEMA,
    MixedExecutionSchedule,
    decode_mixed_execution_schedule,
    decode_scheduled_mixed_request,
)
from retrieval_evaluation_scope import W3_DEFAULT_ARMS, evaluation_path_prefix, source_path_matches_prefix
from retrieval_evaluation_repetitions import TaskOutcome
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json


@pytest.mark.parametrize(("prefix", "path", "expected"), [
    (None, "anything/file.py", True),
    ("shared", "shared", True),
    ("shared", "shared/a.py", True),
    ("shared", "shared2/a.py", False),
    ("shared/", "shared", False),
    ("shared/", "shared/a.py", True),
    ("shared/", "shared2/a.py", False),
    ("shared/", "SHARED/a.py", False),
    ("shared%_", "shared%_/a.py", True),
    ("shared%_", "sharedXY/a.py", False),
    ("café/", "café/a.py", True),
    ("café/", "cafe\u0301/a.py", False),
    ("Δ/", "δ/a.py", False),
])
def test_source_scope_preserves_literal_directory_meaning(
    prefix: str | None, path: str, expected: bool,
) -> None:
    assert source_path_matches_prefix(path, prefix) is expected


@pytest.mark.parametrize("prefix", [
    "", " shared", "shared ", " shared/", "shared//", "shared/./", "shared/../x",
    "../shared", "/shared", "~shared", "shared\\x", "a:b", "a/*", "a/?", "a/[x]",
    "a\x00b", "a//b",
])
def test_malformed_or_lossy_scope_normalization_refuses(prefix: str) -> None:
    with pytest.raises(ValueError):
        evaluation_path_prefix(prefix)


def test_prefix_record_preserves_raw_and_canonical_meanings() -> None:
    prefix = evaluation_path_prefix("shared/")
    assert prefix is not None
    assert (prefix.raw, prefix.canonical, prefix.descendants_only) == ("shared/", "shared", True)


def _projected_slot(arm: str) -> dict[str, Any]:
    destination_key = "native_view_sha256" if arm == "native_tools_baseline" else "publication_sha256"
    return {
        "schema": SCHEMA, "task_id": "synthetic-01", "arm": arm, "repetition": 3,
        "graph_id": "mixed-v1", "generation": 2, "selected_bindings": ["core"],
        "source_path_prefix": "café/", "requested_mode": "literal_captured_text",
        "intended_match_surface": "captured_text", "question": "Find the synthetic token.",
        "query_plan": {"query": "TOKEN", "limit": 2},
        "destination": {destination_key: digest_bytes(b"synthetic destination")},
    }


def _decode(row: dict[str, Any]) -> MixedExecutionRequest:
    raw = canonical_bytes(row)
    return decode_mixed_execution_request(
        raw, expected_sha256=digest_bytes(raw), destination_sha256=digest_bytes(b"synthetic destination"),
    )


@pytest.mark.parametrize("arm", W3_DEFAULT_ARMS)
def test_projected_slot_preserves_the_query_with_an_immutable_plan(arm: str) -> None:
    row = _projected_slot(arm)
    if arm == "native_tools_baseline":
        row["query_plan"]["patterns"] = ["TOKEN"]
    admitted = _decode(row)
    assert (admitted.task_id, admitted.arm, admitted.repetition) == ("synthetic-01", arm, 3)
    assert admitted.generation == 2
    assert admitted.selected_bindings == ("core",)
    assert admitted.source_path_prefix == "café/"
    assert admitted.permitted_query_plan["query"] == "TOKEN"
    if arm == "native_tools_baseline":
        assert admitted.permitted_query_plan["patterns"] == ("TOKEN",)
    with pytest.raises(TypeError):
        cast(dict, admitted.permitted_query_plan)["query"] = "changed"


@pytest.mark.parametrize(("change", "reason"), [
    ({"gold": []}, "unknown_fields"),
    ({"repetition": True}, "integer_required"),
    ({"generation": 3}, "mixed_generation"),
    ({"arm": "invented"}, "mixed_request:arm"),
    ({"schema": "unsupported"}, "schema_or_graph"),
    ({"graph_id": "other"}, "schema_or_graph"),
    ({"selected_bindings": []}, "mixed_request:bindings"),
    ({"selected_bindings": ["other"]}, "unknown_binding"),
    ({"repetition": 0}, "mixed_repetition"),
    ({"repetition": 4}, "mixed_repetition"),
    ({"intended_match_surface": "none"}, "mixed_request:surface"),
    ({"intended_match_surface": "invented"}, "mixed_request:surface"),
    ({"requested_mode": "invented"}, "mixed_request:mode"),
    ({"question": "public\x01query"}, "mixed_question:control"),
    ({"source_path_prefix": "core\x1f/"}, "mixed_prefix:control"),
    ({"query_plan": {"query": "token", "patterns": []}}, "mixed_plan:patterns"),
    ({"query_plan": {"query": "token", "patterns": "token"}}, "mixed_plan:patterns"),
    ({"query_plan": {"query": "token", "patterns": ["x"] * 17}}, "mixed_plan:patterns"),
    ({"query_plan": {"query": "token", "workflow": "direct_handoff"}}, "mixed_plan:fields"),
    ({"query_plan": {"query": "token", "canonical_key": "node:example"}}, "mixed_plan:fields"),
    ({"query_plan": {"limit": 2}}, "mixed_plan:fields"),
    ({"selected_bindings": ["core", "core"]}, "duplicate_binding"),
    ({"source_path_prefix": "café//"}, "mixed_prefix:invalid_scope"),
    ({"query_plan": {"query": "token", "expected_answers": []}}, "mixed_plan:fields"),
    ({"query_plan": {"query": "token", "fixed_strings": 1}}, "mixed_plan:boolean"),
    ({"query_plan": {"query": "token", "limit": 0}}, "mixed_plan_limit"),
    ({"destination": {"publication_sha256": digest_bytes(b"synthetic destination")}}, "unknown_fields"),
])
def test_projected_slot_refuses_invalid_envelopes(change: dict[str, Any], reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        _decode(_projected_slot("native_tools_baseline") | change)


def _native_handoff() -> dict[str, Any]:
    row = _projected_slot("native_tools_baseline")
    row["requested_mode"] = "exact_identity"
    row["intended_match_surface"] = "direct_handoff"
    row["query_plan"] = {
        "workflow": "direct_handoff", "binding_alias": "core", "binding_id": binding_id_for_alias("core"),
        "source_relative_path": "café/fixture.py", "start_line": 2, "end_line": 3, "expected_substring": "TOKEN",
    }

    return row


def test_projected_slot_preserves_native_handoff_range_and_checks_scope() -> None:
    row = _native_handoff()
    admitted = _decode(row)
    assert admitted.permitted_query_plan["start_line"] == 2
    assert "fixture.py" not in repr(admitted)
    assert "TOKEN" not in repr(admitted)
    assert "synthetic token" not in repr(admitted)
    for key, value, reason in (
        ("source_relative_path", "café-other/fixture.py", "handoff_scope"),
        ("binding_id", binding_id_for_alias("companion"), "handoff_binding"),
        ("end_line", 1, "handoff_range"),
        ("end_line", 82, "handoff_range"),
    ):
        with pytest.raises(ValueError, match=reason):
            _decode(row | {"query_plan": row["query_plan"] | {key: value}})


def test_projected_slot_requires_both_exact_digest_matches_and_canonical_json() -> None:
    raw = canonical_bytes(_projected_slot("native_tools_baseline"))
    destination = digest_bytes(b"synthetic destination")
    with pytest.raises(ValueError, match="mixed_request:digest"):
        decode_mixed_execution_request(raw, expected_sha256=destination, destination_sha256=destination)
    with pytest.raises(ValueError, match="mixed_destination:mismatch"):
        decode_mixed_execution_request(raw, expected_sha256=digest_bytes(raw), destination_sha256=digest_bytes(b"other"))
    noncanonical = raw + b"\n"
    with pytest.raises(ValueError, match="noncanonical"):
        decode_mixed_execution_request(
            noncanonical, expected_sha256=digest_bytes(noncanonical), destination_sha256=destination,
        )


@pytest.mark.parametrize("alias", ["mailbox", "feeds"])
def test_projected_native_handoff_refuses_metadata_only_bindings(alias: str) -> None:
    row = _native_handoff()
    row["selected_bindings"] = [alias]
    row["query_plan"].update({"binding_alias": alias, "binding_id": binding_id_for_alias(alias)})
    with pytest.raises(ValueError, match="handoff_body_binding"):
        _decode(row)


def test_projected_handoff_rejects_nonportable_path_id_and_unused_fields() -> None:
    row = _native_handoff() | {"source_path_prefix": None}
    for change, code in (
        ({"task_id": "x" * 125}, "handoff_id_length"),
        ({"query_plan": row["query_plan"] | {"source_relative_path": "~file.py"}}, "handoff_path"),
        ({"query_plan": row["query_plan"] | {"query": "extra"}}, "mixed_plan:fields"),
        ({"query_plan": {"workflow": "direct_handoff"}}, "mixed_plan:fields"),
        ({"selected_bindings": ["companion"]}, "handoff_binding"),
    ):
        with pytest.raises(ValueError, match=code):
            _decode(row | change)


@pytest.mark.parametrize("arm", W3_DEFAULT_ARMS[1:])
def test_projected_direct_plan_only_exposes_fields_its_arm_reads(arm: str) -> None:
    row = _projected_slot(arm) | {
        "source_path_prefix": None, "requested_mode": "exact_identity", "intended_match_surface": "direct_handoff",
    }
    plan = {"workflow": "direct_handoff"}
    if arm.startswith("current_graph_baseline:"):
        with pytest.raises(ValueError, match="mixed_plan:fields"):
            _decode(row | {"query_plan": plan})
        plan["canonical_key"] = "file:core/fixture.py"
    assert _decode(row | {"query_plan": plan}).permitted_query_plan == plan
    with pytest.raises(ValueError, match="mixed_plan:fields"):
        _decode(row | {"query_plan": plan | {"source_relative_path": "fixture.py"}})


@pytest.mark.parametrize("arm", W3_DEFAULT_ARMS)
@pytest.mark.parametrize("mode", ["ranked_discovery", "graph_investigation"])
def test_projected_graph_intent_preserves_catalog_surface(arm: str, mode: str) -> None:
    row = _projected_slot(arm) | {"requested_mode": mode, "intended_match_surface": "canonical_graph"}
    if mode == "graph_investigation" and arm.startswith("current_graph_baseline:"):
        row["query_plan"]["seed_node"] = "file:core/fixture.py"
    request = _decode(row)
    assert request.arm == arm
    assert request.requested_mode == mode
    assert request.intended_match_surface == "canonical_graph"
    assert "canonical_graph" not in {surface.value for surface in MatchSurface}


def test_projected_graph_investigation_requires_seed_and_correct_destination_kind() -> None:
    row = _projected_slot("current_graph_baseline:sqlite") | {"requested_mode": "graph_investigation"}
    with pytest.raises(ValueError, match="mixed_plan:fields"):
        _decode(row)
    row["query_plan"]["seed_node"] = "file:core/fixture.py"
    assert _decode(row).permitted_query_plan["seed_node"] == "file:core/fixture.py"
    row["destination"] = {"native_view_sha256": digest_bytes(b"synthetic destination")}
    with pytest.raises(ValueError, match="unknown_fields"):
        _decode(row)


def test_projected_fts_style_and_extracted_metadata() -> None:
    row = _projected_slot("postgres_native_fts:postgresql") | {"intended_match_surface": "extracted_metadata"}
    row["query_plan"].update({"lexical_query_style": "ranked_terms", "projection_query_mode": "lexical"})
    assert _decode(row).intended_match_surface == "extracted_metadata"
    row["query_plan"]["lexical_query_style"] = "unsupported"
    with pytest.raises(ValueError, match="unsupported_choice"):
        _decode(row)


def test_projected_slot_rejects_oversized_bytes_duplicate_keys_and_invalid_digests() -> None:
    from retrieval_evaluation_mixed_request import MAX_REQUEST_BYTES

    destination = digest_bytes(b"synthetic destination")
    request = canonical_bytes(_projected_slot("native_tools_baseline"))
    for raw, expected, target, reason in (
        (b" " * (MAX_REQUEST_BYTES + 1), destination, destination, "mixed_request:bytes"),
        (b'{"schema":1,"schema":2}', digest_bytes(b'{"schema":1,"schema":2}'), destination, "duplicate"),
        (request, "invalid", destination, "invalid_sha256"),
        (request, digest_bytes(request), "invalid", "invalid_sha256"),
    ):
        with pytest.raises(ValueError, match=reason):
            decode_mixed_execution_request(raw, expected_sha256=expected, destination_sha256=target)


def _refuses_schedule(action: Callable[[], object], reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        action()


def _generated_schedule_members() -> tuple[tuple[tuple[str, int], ...], str, list[bytes], list[dict[str, str | int]]]:
    cases = tuple((f"generated-{index:02d}", 1 + index % 2) for index in range(12))
    destination = digest_bytes(b"generated destination")
    payloads: list[bytes] = []
    rows: list[dict[str, str | int]] = []
    for arm, (task_id, generation), repetition in product(W3_DEFAULT_ARMS, cases, (1, 2, 3)):
        slot: dict[str, str | int] = {
            "task_id": task_id, "arm": arm, "generation": generation, "repetition": repetition,
        }
        key = "native_view_sha256" if arm == "native_tools_baseline" else "publication_sha256"
        request = canonical_bytes({
            **slot, "schema": SCHEMA, "graph_id": "mixed-v1", "selected_bindings": ["core"],
            "source_path_prefix": "generated/", "requested_mode": "ranked_discovery",
            "intended_match_surface": "stored_metadata", "question": "Find the generated marker.",
            "query_plan": {"query": "generated keyword"}, "destination": {key: destination},
        })
        rows.append(slot | {"request_sha256": digest_bytes(request)})
        payloads.append(request)
    return cases, destination, payloads, rows


def test_schedule_matches_all_216_generated_slots_and_refuses_substitution() -> None:
    cases, destination, payloads, rows = _generated_schedule_members()

    def admit(entries: list[dict[str, str | int]], expected_attempt: str = "generated-attempt") -> MixedExecutionSchedule:
        raw = canonical_bytes({"schema": SCHEDULE_SCHEMA, "attempt_id": "generated-attempt", "entries": entries})
        return decode_mixed_execution_schedule(
            raw, expected_sha256=digest_bytes(raw), expected_attempt_id=expected_attempt, expected_cases=cases,
        )

    schedule = admit(rows)
    assert len(schedule.entries) == 216
    assert [row.member for row in schedule.entries] == [f"requests/{index:03d}.json" for index in range(216)]
    for entry, payload in zip(schedule.entries, payloads, strict=True):
        decoded = decode_scheduled_mixed_request(entry, payload, destination_sha256=destination)
        assert (decoded.task_id, decoded.generation, decoded.arm, decoded.repetition) == (
            entry.task_id, entry.generation, entry.arm, entry.repetition,
        )
    _refuses_schedule(lambda: admit(rows[:-1]), "slot_count")
    _refuses_schedule(lambda: admit([rows[1], rows[0], *rows[2:]]), "slot_order")
    _refuses_schedule(lambda: admit([rows[0] | {"request_sha256": rows[1]["request_sha256"]}, *rows[1:]]), "duplicate_request")
    _refuses_schedule(lambda: admit([rows[0] | {"generation": 2}, *rows[1:]]), "slot_order")
    _refuses_schedule(lambda: admit(rows, "wrong-attempt"), "mixed_schedule:attempt")
    rebound = admit([rows[0] | {"request_sha256": digest_bytes(b"mismatch")}, *rows[1:]])
    _refuses_schedule(lambda: decode_scheduled_mixed_request(rebound.entries[0], payloads[0], destination_sha256=destination),
            "mixed_request:digest")
    rebased = admit([rows[0] | {"request_sha256": rows[1]["request_sha256"]},
                     rows[1] | {"request_sha256": rows[0]["request_sha256"]}, *rows[2:]])
    _refuses_schedule(lambda: decode_scheduled_mixed_request(rebased.entries[0], payloads[1], destination_sha256=destination),
            "mixed_schedule:request_slot")
    _refuses_schedule(lambda: decode_scheduled_mixed_request(schedule.entries[0], payloads[0], destination_sha256=digest_bytes(b"other")),
            "mixed_destination:mismatch")

def test_observation_journal_records_actual_slot_and_refuses_replay(tmp_path: Path) -> None:
    cases, destination, payloads, rows = _generated_schedule_members()
    attempt = "generated-observations"
    manifest = canonical_bytes({"schema": SCHEDULE_SCHEMA, "attempt_id": attempt, "entries": rows})
    schedule = decode_mixed_execution_schedule(
        manifest, expected_sha256=digest_bytes(manifest), expected_attempt_id=attempt, expected_cases=cases,
    )
    journal = admit_attempt(tmp_path, {"attempt_id": attempt, "candidate_closure_digests": {}}, {})
    calls: list[int] = []

    def execute(request: MixedExecutionRequest) -> TaskOutcome:
        calls.append(request.repetition)
        mode = QueryMode(request.requested_mode)
        result = QueryEnvelope(
            contract_version=QUERY_CONTRACT_VERSION, requested_mode=mode, effective_mode=mode,
            match_surface=MatchSurface.CAPTURED_TEXT,
            scope=QueryScope(graph_id=request.graph_id, backend="native_filesystem"),
            ordering_policy_version=DEFAULT_ORDERING_POLICY_VERSION,
            capability_state=CapabilityState.AVAILABLE, scope_complete=True,
        ).validate()
        return ExecutionState.COMPLETED, result, 4, ByteLayerAccounting()

    def run(raw: bytes, *, declared: str = journal.declaration_sha256, target: str = destination) -> None:
        capture_scheduled_mixed_observation(
            schedule, raw, destination_sha256=target, declaration_sha256=declared,
            execute=execute, journal=journal, validate_envelope=lambda _envelope: None,
        )

    with pytest.raises(ValueError, match="mixed_observation:declaration"):
        run(payloads[0], declared=digest_bytes(b"other declaration"))
    with pytest.raises(ValueError, match="mixed_destination:mismatch"):
        run(payloads[0], target=digest_bytes(b"other target"))
    assert calls == [] and journal.record_count == 0
    for raw in payloads[:3]:
        run(raw)
    assert calls == [1, 2, 3]
    events = [strict_json(line) for line in (journal.directory / "observations.jsonl").read_bytes().splitlines()]
    assert [row["repetition"] for row in events] == [1, 1, 2, 2, 3, 3]
    assert [row["slot_ordinal"] for row in events] == [0, 0, 1, 1, 2, 2]
    assert {row["destination_sha256"] for row in events} == {destination}
    assert [(row["event"], row["request_sha256"]) for row in events] == [
        (event, digest_bytes(raw)) for raw in payloads[:3] for event in ("query_started", "query_observed")
    ]
    with pytest.raises(ValueError, match="mixed_request:digest"):
        run(payloads[0])
    assert calls == [1, 2, 3] and journal.record_count == 6
    journal.append({"event": "query_started"})
    with pytest.raises(ValueError, match="mixed_observation:incomplete_previous_slot"):
        run(payloads[3])
    assert calls == [1, 2, 3] and journal.record_count == 7
