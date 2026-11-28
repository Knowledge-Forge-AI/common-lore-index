"""Exercise mixed-v1 destination and native launch authority."""

from collections.abc import Callable
from dataclasses import replace
from itertools import product
from pathlib import Path

import pytest

from common_lore_index_test_support.w5_semantic_support import make_w5_readback_adapter, make_w5_verified_pin
from retrieval_evaluation_mixed_policy import MIXED_V1_GRAPH_ID
from retrieval_evaluation_mixed_request_projection import project_mixed_requests
from retrieval_evaluation_mixed_native_worker import execute_native_query_file
from retrieval_evaluation_mixed_ranking import NATIVE_LAUNCH_PLAN_MEMBER, NATIVE_LAUNCH_PLAN_SCHEMA, _native_grants
from retrieval_evaluation_mixed_schedule import SCHEMA, decode_mixed_execution_schedule
from retrieval_evaluation_mixed_store_destination import resolve_mixed_store_destination
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_semantic_provenance import AcceptedStoreReadback
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

ARM = "current_graph_baseline:sqlite"


@pytest.mark.parametrize("substitute,error", (
    (lambda live: replace(live, graph_id="other-graph"), "readback_graph_id_mismatch"),
    (lambda live: replace(live, repository_identity="repo1:other"), "readback_repository_identity_mismatch"),
    (lambda live: replace(live, backend="postgresql"), "readback_backend_mismatch"),
))
def test_mixed_destination_refuses_same_run_route_substitution(
    substitute: Callable[[AcceptedStoreReadback], AcceptedStoreReadback], error: str,
) -> None:
    live = make_w5_readback_adapter(graph_id=MIXED_V1_GRAPH_ID)
    pin = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    assert resolve_mixed_store_destination(ARM, 1, pin).accepted_reference.run_id == 1
    live.current = substitute(live.current)
    with pytest.raises(ValueError, match=error):
        resolve_mixed_store_destination(ARM, 1, pin)


def test_mixed_destination_refuses_publication_advance() -> None:
    live = make_w5_readback_adapter(graph_id=MIXED_V1_GRAPH_ID)
    pin = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    original = resolve_mixed_store_destination(ARM, 1, pin)
    live.advance()
    with pytest.raises(ValueError, match="stale_publication_receipt"):
        resolve_mixed_store_destination(ARM, 1, pin)
    fresh = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    assert resolve_mixed_store_destination(ARM, 2, fresh).sha256 != original.sha256


def test_mixed_destination_refuses_unissued_or_foreign_pin() -> None:
    foreign = make_w5_verified_pin()
    with pytest.raises(ValueError, match="mixed_store_destination:graph"):
        resolve_mixed_store_destination(ARM, 1, foreign)
    with pytest.raises(ValueError, match="mixed_store_destination:unverified_publication"):
        resolve_mixed_store_destination(ARM, 1, replace(foreign, graph_id=MIXED_V1_GRAPH_ID))


def test_mixed_destination_fts_requires_separate_lexical_state() -> None:
    live = make_w5_readback_adapter(graph_id=MIXED_V1_GRAPH_ID, backend="postgresql")
    pin = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    with pytest.raises(ValueError, match="mixed_store_destination:lexical_configuration"):
        resolve_mixed_store_destination("postgres_native_fts:postgresql", 1, pin)


@pytest.mark.parametrize(
    ("change", "reason"),
    (
        ("missing", "native_plan_bytes"),
        ("oversized", "native_plan_bytes"),
        ("noncanonical", "native_plan_encoding"),
        ("schema", "native_plan_encoding"),
        ("census", "native_plan_census"),
        ("ordinal", "native_plan_slot"),
        ("boolean_ordinal", "native_plan_slot"),
        ("request", "native_plan_slot"),
    ),
)
def test_native_plan_requires_an_exact_canonical_schedule(change: str, reason: str) -> None:
    cases = tuple((f"generated-{index:02d}", 1 + index % 2) for index in range(12))
    schedule_raw = canonical_bytes({
        "schema": SCHEMA, "attempt_id": "generated-plan",
        "entries": [
            {
                "task_id": task, "generation": generation, "arm": arm, "repetition": repetition,
                "request_sha256": digest_bytes(f"{arm}/{task}/{repetition}".encode()),
            }
            for arm, (task, generation), repetition in product(W3_DEFAULT_ARMS, cases, (1, 2, 3))
        ],
    })
    schedule = decode_mixed_execution_schedule(
        schedule_raw, expected_sha256=digest_bytes(schedule_raw),
        expected_attempt_id="generated-plan", expected_cases=cases,
    )
    destination = digest_bytes(b"native destination")
    command = digest_bytes(b"native command")
    slots = [
        {
            "ordinal": entry.ordinal, "request_sha256": entry.request_sha256,
            "destination_sha256": destination, "command_sha256": command,
        }
        for entry in schedule.entries if entry.arm == "native_tools_baseline"
    ]
    assert len(slots) == 36
    schema = NATIVE_LAUNCH_PLAN_SCHEMA
    if change == "schema":
        schema = "unrecognized"
    elif change == "census":
        slots.pop()
    elif change == "ordinal":
        slots[0]["ordinal"] = slots[1]["ordinal"]
    elif change == "boolean_ordinal":
        assert slots[0]["ordinal"] == 0
        slots[0]["ordinal"] = False
    elif change == "request":
        slots[0]["request_sha256"] = digest_bytes(b"different request")
    raw = canonical_bytes({"schema": schema, "slots": slots})
    if change == "oversized":
        raw += b" " * (16 * 1024)
    elif change == "noncanonical":
        raw += b"\n"
    source_files = {} if change == "missing" else {NATIVE_LAUNCH_PLAN_MEMBER: raw}
    declaration = {"candidate_closure_digests": {NATIVE_LAUNCH_PLAN_MEMBER: digest_bytes(raw)}}

    with pytest.raises(ValueError, match=f"mixed_ranking:{reason}"):
        _native_grants(declaration, schedule, source_files)



def test_bound_native_worker_refuses_writable_request_mount(tmp_path: Path) -> None:
    inputs, view, receipt = (tmp_path / name for name in ("inputs", "view", "receipt"))
    for root in (inputs, view, receipt):
        root.mkdir(mode=0o700)
    digest = digest_bytes(b"generated digest")
    with pytest.raises(ValueError, match="mixed_native_worker:input_mount_writable"):
        execute_native_query_file(
            inputs, view, receipt, request_sha256=digest,
            destination_sha256=digest, view_descriptor_sha256=digest,
        )
    assert not any(receipt.iterdir())



def test_custodian_projection_sanitizes_malformed_catalog_rows() -> None:
    raw = canonical_bytes({
        "schema_version": "cloe-retrieval-task-catalog-v1", "fixture_id": "generated", "tasks": [42],
    }, ascii_only=True)
    with pytest.raises(ValueError, match="mixed_projection:catalog_schema"):
        project_mixed_requests(
            raw, expected_catalog_sha256=digest_bytes(raw), expected_cases=(),
            attempt_id="generated", destination_digests={},
        )
