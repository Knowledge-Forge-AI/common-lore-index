"""Context observations preserve admissible measurements and terminal custody."""

from copy import deepcopy
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from common_lore_index.retrieval.context_budget import compute_actual_bytes_fixpoint, serialize_compact_json
from common_lore_index.retrieval.context_contracts import COMPACT_CONTEXT_SCHEMA_VERSION, PACKET_TOP_LEVEL_KEYS
from common_lore_index.retrieval.query_contracts import DEFAULT_ORDERING_POLICY_VERSION, QUERY_CONTRACT_VERSION
from retrieval_evaluation_accounting import ByteLayerAccounting
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_context_catalog import EVALUATION_ARMS
from retrieval_evaluation_context_observation import SCHEMA, decode_context_observation
from retrieval_evaluation_context_request import SCHEMA as REQUEST_SCHEMA
from retrieval_evaluation_context_schedule import SCHEMA as SCHEDULE_SCHEMA, decode_context_execution_schedule
from retrieval_evaluation_context_terminal import decode_closed_context_index, read_verified_context_index
from retrieval_evaluation_historical_evidence import verify_completed_attempt
from retrieval_supplement_primitives import canonical_bytes, digest_bytes


def _native_receipt() -> tuple[dict, dict]:
    view_digest = digest_bytes(b"synthetic view")
    slot = {"case_id": "native-synthetic", "arm": "native_tools_baseline", "repetition": 1}
    request = {
        "schema": REQUEST_SCHEMA, **slot, "graph_id": "synthetic", "bindings": ["core"],
        "scope": {"view_sha256": view_digest},
        "request": {"mode": "ranked_discovery", "query": "synthetic", "expand_depth": 0},
    }
    hit = {
        "locator": {"binding_id": "core", "source_relative_path": "sample.md", "start_line": 1, "end_line": 1,
                    "canonical_key": None, "evidence_key": None, "link_kind": None},
        "rank": 1, "match_surface": "captured_text", "score": None, "snippet_digest": None,
        "chunk_id": None, "representation_version": None, "artifact_privacy": None,
    }
    envelope = {
        "contract_version": QUERY_CONTRACT_VERSION, "requested_mode": "literal_captured_text",
        "effective_mode": "literal_captured_text", "match_surface": "captured_text",
        "scope": {"graph_id": "synthetic", "backend": "native_filesystem", "publication_bundle_id": None,
                  "snapshot_manifest_id": None, "selected_binding_ids": ["core"], "source_path_prefix": None},
        "ordering_policy_version": DEFAULT_ORDERING_POLICY_VERSION, "capability_state": "available",
        "hits": [hit], "omissions": [], "scope_complete": True, "fallback": None,
        "unavailable_reason": None, "refusal_code": None,
        "provenance": {"adapter_id": "native_context_fixture", "backend": "native_filesystem",
                       "source_manifest_sha256": view_digest, "canonical_identity_claimed": False,
                       "git_version": "git version synthetic"},
    }
    return request, {
        "schema": SCHEMA, "slot": slot, "kind": "native", "request_sha256": digest_bytes(canonical_bytes(request)),
        "output": {"state": "completed", "envelope": envelope, "elapsed_ns": 1,
                   "accounting": ByteLayerAccounting(20).to_dict()},
    }


def _read(request: dict, receipt: dict) -> None:
    request_raw = canonical_bytes(request)
    receipt_raw = canonical_bytes(receipt)
    decode_context_observation(
        receipt_raw, expected_sha256=digest_bytes(receipt_raw), request_raw=request_raw,
        expected_request_sha256=digest_bytes(request_raw),
    )


@pytest.mark.parametrize(("path", "bad", "error"), (
    (("output", "envelope", "provenance", "gold_targets"), [], "provenance"),
    (("output", "envelope", "provenance", "canonical_identity_claimed"), True, "provenance"),
    (("output", "envelope", "scope", "publication_bundle_id"), "synthetic-bundle", "destination"),
    (("output", "envelope", "hits", 0, "locator", "binding_id"), "other", "locator"),
    (("output", "envelope", "hits", 0, "locator", "canonical_key"), "py:synthetic", "locator"),
    (("output", "envelope", "hits", 0, "score"), 10**400, "envelope"),
    (("output", "envelope", "hits", 0, "score"), 0.5, "locator"),
    (("output", "accounting", "observed_output_payload_bytes"), None, "accounting:bytes"),
    (("output", "accounting", "observed_output_payload_bytes"), 0, "accounting:missing_hit_bytes"),
    (("output", "accounting", "internal_source_io_bytes"), 1, "accounting:unobserved_layer"),
))
def test_native_receipt_rejects_non_native_fields(path: tuple[str | int, ...], bad: object, error: str) -> None:
    request, valid = _native_receipt()
    _read(request, valid)
    changed = deepcopy(valid)
    row = changed
    for field in path[:-1]:
        row = row[field]
    row[path[-1]] = bad
    with pytest.raises(ValueError, match=error):
        _read(request, changed)


def test_native_receipt_rejects_duplicate_or_unordered_locators() -> None:
    request, receipt = _native_receipt()
    hits = receipt["output"]["envelope"]["hits"]
    hits.append(deepcopy(hits[0]) | {"rank": 2})
    with pytest.raises(ValueError, match="locator_order"):
        _read(request, receipt)
    hits[0]["locator"]["source_relative_path"] = "z.py"
    with pytest.raises(ValueError, match="locator_order"):
        _read(request, receipt)


def test_native_receipt_rejects_mode_surface_and_impossible_outcomes() -> None:
    request, receipt = _native_receipt()
    changed = deepcopy(receipt)
    changed["output"]["envelope"].update(requested_mode="semantic_discovery", effective_mode="semantic_discovery")
    with pytest.raises(ValueError, match="capability"):
        _read(request, changed)
    changed = deepcopy(receipt)
    changed["output"]["envelope"]["match_surface"] = "stored_metadata"
    changed["output"]["envelope"]["hits"][0]["match_surface"] = "stored_metadata"
    with pytest.raises(ValueError, match="capability"):
        _read(request, changed)
    for query in ({"expand_depth": 1}, {"mode": "graph_investigation"}, {"query": None}):
        substituted = request | {"request": request["request"] | query}
        with pytest.raises(ValueError, match="outcome"):
            _read(substituted, receipt | {"request_sha256": digest_bytes(canonical_bytes(substituted))})


def test_context_terminal_index_reconciles_a_sealed_full_census(tmp_path: Path) -> None:
    cases = tuple(f"synthetic-{case:02d}" for case in range(10))
    schedule_bytes = canonical_bytes({
        "schema": SCHEDULE_SCHEMA, "attempt_id": "synthetic-terminal",
        "entries": [
            {"case_id": case, "arm": arm, "repetition": repetition,
             "request_sha256": digest_bytes(canonical_bytes([case, arm, repetition]))}
            for case, arm, repetition in product(cases, EVALUATION_ARMS, (1, 2, 3))
        ],
    })
    schedule = decode_context_execution_schedule(
        schedule_bytes, expected_sha256=digest_bytes(schedule_bytes), expected_attempt_id="synthetic-terminal",
        expected_case_ids=cases,
    )
    schedule_sha256 = digest_bytes(schedule_bytes)
    declaration = {
        "attempt_id": schedule.attempt_id, "candidate_closure_digests": {}, "schedule_sha256": schedule_sha256,
    }
    journal = admit_attempt(tmp_path, declaration, {}, input_files={"schedule.json": schedule_bytes})
    for entry in schedule.entries:
        fields = {"index": entry.ordinal, "slot": asdict(entry.slot), "request_sha256": entry.request_sha256}
        journal.append(fields | {"event": "opened"})
        journal.append(fields | {"event": "closed", "receipt_sha256": digest_bytes(canonical_bytes(fields))})
    journal.finish("completed", {"status": "completed", "attempt_id": schedule.attempt_id})
    terminal = digest_bytes((journal.directory / "terminal.json").read_bytes())
    events = verify_completed_attempt(journal.directory, expected_terminal_sha256=terminal)["events"]
    closed = read_verified_context_index(
        journal.directory, schedule_bytes, expected_terminal_sha256=terminal,
        expected_schedule_sha256=schedule_sha256, expected_attempt_id=schedule.attempt_id,
        expected_case_ids=cases,
    )
    with pytest.raises(ValueError, match="event_count"):
        decode_closed_context_index(replace(schedule, entries=()), ())
    assert [row.receipt_member for row in closed] == [f"observations/{i:03d}.json" for i in range(210)]
    assert [row.receipt_sha256 for row in closed] == [close["receipt_sha256"] for close in events[1::2]]

    for changed, reason in (
        (events[:-1], "event_count"),
        (events[2:4] + events[:2] + events[4:], "open_correspondence"),
        ([events[0] | {"index": False}, *events[1:]], "open_correspondence"),
        ([events[0], events[1] | {"gold": 1}, *events[2:]], "unknown_fields"),
        ([events[0], events[1] | {"request_sha256": digest_bytes(b"other")}, *events[2:]], "close_correspondence"),
        ([events[0], events[1] | {"receipt_sha256": events[3]["receipt_sha256"]}, *events[2:]], "duplicate_receipt"),
    ):
        with pytest.raises(ValueError, match=reason):
            decode_closed_context_index(schedule, changed)

    for label, schedule_pin, archived_schedule, reason in (
        ("bad-declaration", digest_bytes(b"other schedule"), schedule_bytes, "schedule_declaration"),
        ("bad-archive", schedule_sha256, b"other schedule", "schedule_archive"),
    ):
        substitute = admit_attempt(
            tmp_path / label, declaration | {"schedule_sha256": schedule_pin}, {},
            input_files={"schedule.json": archived_schedule},
        )
        for event in events:
            substitute.append(event)
        substitute.finish("completed", {"status": "completed", "attempt_id": schedule.attempt_id})
        substitute_digest = digest_bytes((substitute.directory / "terminal.json").read_bytes())
        for trusted_digest, expected_error in ((terminal, "retained terminal digest"), (substitute_digest, reason)):
            with pytest.raises(ValueError, match=expected_error):
                read_verified_context_index(
                    substitute.directory, schedule_bytes, expected_terminal_sha256=trusted_digest,
                    expected_schedule_sha256=schedule_sha256, expected_attempt_id=schedule.attempt_id,
                    expected_case_ids=cases,
                )


def test_graph_observation_rejects_inconsistent_packet_budget_or_byte_counter() -> None:
    slot = {"case_id": "synthetic-budget", "arm": "compact_context_16k_sqlite", "repetition": 1}
    request = {
        "schema": REQUEST_SCHEMA, **slot, "graph_id": "synthetic", "bindings": ["core"],
        "scope": {"expected_publication": {
            "accepted_run_id": 1, "publication_bundle_id": "bundle", "snapshot_manifest_id": "manifest",
            "generation": 1, "job_id": "job", "attempt": 1, "extraction_receipt_id": "receipt",
        }},
        "request": {"mode": "ranked_discovery", "query": "synthetic", "canonical_key": None,
                    "intent": "definition", "kinds": [], "budget_bytes": 16384, "expand_depth": 0},
    }
    packet = dict.fromkeys(PACKET_TOP_LEVEL_KEYS) | {
        "schema": COMPACT_CONTEXT_SCHEMA_VERSION, "status": "stale", "requested_mode": "ranked_discovery",
        "scope": {"graph_id": "synthetic", "backend": "sqlite"}, "request": {"budget_bytes": 16384},
        "work_ledger": {},
    }
    complete, _ = compute_actual_bytes_fixpoint(packet)
    receipt: dict[str, Any] = {
        "schema": SCHEMA, "slot": slot, "kind": "graph", "request_sha256": digest_bytes(canonical_bytes(request)),
        "output": {"packet_json": complete.decode(), "serialized_bytes": len(complete), "elapsed_ms": 1},
    }
    _read(request, receipt)
    wrong_budget = packet | {"request": {"budget_bytes": 32768}}
    budget_bytes, _ = compute_actual_bytes_fixpoint(wrong_budget)
    wrong_accounting = serialize_compact_json(packet | {"work_ledger": {"actual_bytes": True}})
    for altered, error in (
        (budget_bytes, "context_graph_observation:budget"),
        (wrong_accounting, "context_graph_observation:actual_bytes"),
        (serialize_compact_json(packet | {"work_ledger": {"actual_bytes": 0}}),
         "context_graph_observation:actual_bytes"),
    ):
        changed = receipt | {"output": receipt["output"] | {"packet_json": altered.decode(),
                                                            "serialized_bytes": len(altered)}}
        with pytest.raises(ValueError, match=error):
            _read(request, changed)
