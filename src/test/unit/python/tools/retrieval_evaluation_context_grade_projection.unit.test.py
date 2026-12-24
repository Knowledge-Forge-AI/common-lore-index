"""Custodian-side projection tests with a generated W4 catalog."""

import json
from dataclasses import replace

import pytest

from common_lore_index.retrieval.context_contracts import ContextRequest, ExpectedPublicationPin
from common_lore_index_test_support.context_projection_fixture import generated_context_catalog
from retrieval_evaluation_context_grade_projection import project_context_gold
from retrieval_evaluation_context_graph_execution import verify_current_literal_packet
from retrieval_evaluation_context_grade_release import GOLD_SCHEMA
from retrieval_evaluation_context_projection_manifest import verify_context_projection_manifest
from retrieval_evaluation_context_request_projection import (
    GraphRequestDestination, NativeRequestDestination, project_context_requests,
)
from retrieval_evaluation_context_schedule import decode_context_execution_schedule, decode_scheduled_context_request
from retrieval_supplement_primitives import canonical_bytes, digest_bytes


def test_project_gold_preserves_exact_held_out_targets_and_order() -> None:
    catalog = generated_context_catalog()
    catalog_raw = json.dumps(catalog.to_dict(), indent=2).encode()
    held_out = catalog.held_out_tasks()
    ordered = [task.task_id for task in held_out]
    result = project_context_gold(
        catalog_raw, expected_catalog_sha256=digest_bytes(catalog_raw), expected_case_ids=ordered,
    )
    assert json.loads(result) == {
        "schema": GOLD_SCHEMA,
        "cases": [{"case_id": task.task_id, "targets": [target.to_dict() for target in task.gold_targets]}
                  for task in held_out],
    }
    assert b"generated query" not in result and b"synthetic-00" not in result
    with pytest.raises(ValueError, match="catalog:digest"):
        project_context_gold(catalog_raw, expected_catalog_sha256=digest_bytes(b"foreign"), expected_case_ids=ordered)
    with pytest.raises(ValueError, match="catalog:case_order"):
        project_context_gold(
            catalog_raw, expected_catalog_sha256=digest_bytes(catalog_raw), expected_case_ids=ordered[::-1],
        )
    alien = catalog.to_dict()
    alien["tasks"][20]["uncommitted_answer"] = "generated extra field"
    alien_raw = canonical_bytes(alien)
    with pytest.raises(ValueError, match="catalog:shape"):
        project_context_gold(alien_raw, expected_catalog_sha256=digest_bytes(alien_raw), expected_case_ids=ordered)


@pytest.mark.parametrize(("ambiguous", "error"), [
    (True, "ambiguous_expectation"), (False, "duplicate_path_expectation"),
])
def test_retention_projection_refuses_insufficient_applicable_targets(ambiguous: bool, error: str) -> None:
    catalog = generated_context_catalog()
    first = replace(catalog.tasks[20], expect_ambiguous=ambiguous, expect_duplicate_path=not ambiguous)
    catalog = replace(catalog, tasks=(*catalog.tasks[:20], first, *catalog.tasks[21:]))
    raw = canonical_bytes(catalog.to_dict())
    with pytest.raises(ValueError, match=error):
        project_context_gold(raw, expected_catalog_sha256=digest_bytes(raw),
                             expected_case_ids=[task.task_id for task in catalog.held_out_tasks()], include_retention=True)


def test_request_projection_seals_all_members_and_keeps_arm_destinations() -> None:
    catalog = generated_context_catalog()
    first = replace(catalog.tasks[20], expand_depth=1, kind="python.class", budget_bytes=4096)
    catalog = replace(catalog, tasks=(*catalog.tasks[:20], first, *catalog.tasks[21:]))
    raw = canonical_bytes(catalog.to_dict())
    cases = tuple(task.task_id for task in catalog.held_out_tasks())
    pin = ExpectedPublicationPin(1, "bundle", "manifest", 1, "job", 1, "receipt")
    sqlite = GraphRequestDestination("sqlite", "local", ("core",), pin)
    pg = GraphRequestDestination("postgresql", "server", ("core", "docs"), replace(pin, job_id="pg-job"))
    native = NativeRequestDestination("local", ("core",), digest_bytes(b"synthetic manifest"))
    attempt = "projected-test"

    def project(graphs: dict[str, GraphRequestDestination]):
        return project_context_requests(
            raw, expected_catalog_sha256=digest_bytes(raw), expected_case_ids=cases,
            attempt_id=attempt, graphs=graphs, native=native,
        )

    destinations = {"sqlite": sqlite, "postgresql": pg}
    projection = project(destinations)
    assert project(destinations) == projection
    manifest = json.loads(projection.manifest)
    assert manifest["catalog_sha256"] == digest_bytes(raw) and manifest["schedule_sha256"] == digest_bytes(projection.schedule)
    pins = dict(expected_projection_sha256=projection.sha256, expected_attempt_id=attempt,
                expected_catalog_sha256=digest_bytes(raw))
    assert verify_context_projection_manifest(projection.manifest, projection.schedule, **pins) == projection.sha256
    with pytest.raises(ValueError, match="projection:manifest"):
        verify_context_projection_manifest(projection.manifest, b"substituted", **pins)
    for field, value, error in (
        ("expected_projection_sha256", digest_bytes(b"foreign projection"), "digest"),
        ("expected_attempt_id", "foreign-attempt", "manifest"),
        ("expected_catalog_sha256", digest_bytes(b"foreign catalog"), "manifest"),
    ):
        with pytest.raises(ValueError, match=f"projection:{error}"):
            verify_context_projection_manifest(projection.manifest, projection.schedule, **(pins | {field: value}))
    schedule = decode_context_execution_schedule(
        projection.schedule, expected_sha256=manifest["schedule_sha256"],
        expected_attempt_id=attempt, expected_case_ids=cases,
    )
    first_case = {}
    for (name, member), entry in zip(projection.members, schedule.entries, strict=True):
        assert name == entry.request_member
        assert all(token not in member for token in (b"gold_targets", b"synthetic-key", b"sample-"))
        assert decode_scheduled_context_request(entry, member).slot == entry.slot
        if entry.slot.case_id == cases[0] and entry.slot.repetition == 1:
            first_case[entry.slot.arm] = json.loads(member)
    assert len(projection.members) == 210 and len(first_case) == 7
    baseline = first_case["native_tools_baseline"]
    assert baseline["scope"] == {"view_sha256": native.view_sha256}
    assert baseline["request"] == {"mode": "ranked_discovery", "query": first.query, "expand_depth": 1}
    for suffix, destination in (("sqlite", sqlite), ("postgres", pg)):
        literal = first_case[f"current_graph_navigation_{suffix}"]
        intent = first_case[f"intent_navigation_{suffix}"]
        compact = first_case[f"compact_context_16k_{suffix}"]
        assert all(row["graph_id"] == destination.graph_id and row["bindings"] == list(destination.binding_ids)
                   and row["scope"] == {"expected_publication": destination.publication.to_dict()}
                   for row in (literal, intent, compact))
        assert literal["request"] == {
            "mode": "current_literal_enumeration", "query": first.query, "canonical_key": None,
            "kinds": [], "intent": None, "budget_bytes": 65536, "expand_depth": 0,
        }
        assert intent["request"] | {"budget_bytes": 4096, "expand_depth": 1} == compact["request"]
        assert intent["request"]["kinds"] == ["python.class"] and intent["request"]["intent"] == "definition"
    with pytest.raises(ValueError, match="graph_backend"):
        project({"sqlite": pg, "postgresql": sqlite})

@pytest.mark.parametrize(("relation", "run_id", "path", "reason"), [
    ("historical_run", 7, "src/current.py", "location_publication"),
    ("accepted_run", 7, "src/current.py", "location_publication"),
    ("accepted_run", 8, "sibling/current.py", "path_prefix"),
    ("accepted_run", 8, "src/current.py", None),
])
def test_literal_evidence_requires_the_accepted_run_and_scope(relation, run_id, path, reason) -> None:
    request = ContextRequest(graph_id="fixture", mode="current_literal_enumeration", query="current",
                             bindings=("core",), path_prefixes={"core": ("src",)})
    packet = {
        "status": "partial", "effective_mode": request.mode, "publication": {"accepted_run_id": 8},
        "items": [{"locations": [{"publication_relation": relation, "run_id": run_id,
                                  "source_binding_id": "core", "source_relative_path": path}]}],
        "neighbors": [], "relations": [],
    }
    if reason is None:
        verify_current_literal_packet(request, packet)
    else:
        with pytest.raises(ValueError, match=f"context_literal_observation:{reason}"):
            verify_current_literal_packet(request, packet)
