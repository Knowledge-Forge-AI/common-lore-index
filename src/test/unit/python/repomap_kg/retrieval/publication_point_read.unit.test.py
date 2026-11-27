"""Unit coverage for SQLite and PostgreSQL publication-pinned point readback."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import replace
from typing import Any

import pytest

from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin
from common_lore_index.storage.navigation_search import NavigationSearchQuery
from common_lore_index.storage.node_locations import NodeLocationsQuery
from common_lore_index.storage.errors import StorageSchemaError
from common_lore_index.storage.postgres_navigation_search import (
    read_postgres_navigation_search_with_executor,
)
from common_lore_index.storage.postgres_node_locations import (
    read_postgres_node_locations_with_executor,
)
from common_lore_index.storage.sqlite_local.navigation_queries import navigation_candidates
from common_lore_index.storage.sqlite_local.node_location_queries import node_locations


@pytest.mark.parametrize(("reader", "query"), (
    (read_postgres_navigation_search_with_executor, NavigationSearchQuery(query="synthetic")),
    (read_postgres_node_locations_with_executor, NodeLocationsQuery(canonical_key="node:synthetic")),
))
def test_postgres_point_reads_treat_missing_strict_publication_as_stale(reader, query) -> None:
    def execute(_sql):
        return {"has_accepted": False, "expected_publication_matches": False}

    args = dict(executor=execute, repository_identity="repo:synthetic", root_path="graph:synthetic")
    assert reader(query, **args)["reason"] == "publication_absent"
    pin = ExpectedPublicationPin(7, "bundle", "manifest", 2, "job", 1, "receipt")
    assert reader(replace(query, expected_publication=pin), **args)["reason"] == "stale_expected_publication"


@pytest.mark.parametrize(("reader", "query"), (
    (navigation_candidates, NavigationSearchQuery(query="synthetic")),
    (node_locations, NodeLocationsQuery(canonical_key="node:synthetic")),
))
def test_sqlite_point_reads_treat_missing_publication_as_stale(reader, query) -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE accepted_publication(generation, run_id)")
        connection.execute("CREATE TABLE runs(id, previous_run_id, publication_bundle_id, publication_job_id, publication_attempt)")
        assert reader(connection, query)["reason"] == "publication_absent"
        pin = ExpectedPublicationPin(7, "bundle", "manifest", 2, "job", 1, "receipt")
        assert reader(connection, replace(query, expected_publication=pin))["reason"] == "stale_expected_publication"


def test_postgres_navigation_and_node_locations_executor_parity() -> None:
    """Verify single-statement PostgreSQL node_locations and navigation_search JSON executors."""
    ev_row = {
        "evidence_key": "ev1",
        "link_kind": "defined_in",
        "run_id": 4,
        "raw_observation_ordinal": 1,
        "payload_hash": "sha256:1",
        "raw_kind": "file",
        "raw_source_id": "src1:a",
        "path": "core/pkg/pipeline.py",
        "start_line": 1,
        "end_line": 30,
        "extractor": "python-ast",
        "extractor_version": "1.0",
        "confidence": "1.0",
        "metadata_json": {
            "source_binding_id": "bind1:a",
            "source_binding_revision": 1,
            "source_snapshot_id": "snap1:a",
            "source_relative_path": "pkg/pipeline.py",
        },
        "publication_bundle_id": "bundle1:b",
        "snapshot_manifest_id": "manifest1:m",
        "extraction_receipt_id": "receipt1:r",
        "graph_candidate_id": "cand1:c",
        "snapshot_vector_json": [
            {"binding_id": "bind1:a", "revision": 1, "snapshot_id": "snap1:a"}
        ],
        "evidence_role": "direct",
        "node_id": 10,
    }
    loc_payload = {
        "has_accepted": True,
        "accepted": {
            "generation": 1,
            "run_id": 4,
            "publication_bundle_id": "bundle1:b",
        },
        "has_node": True,
        "node": {
            "id": 10,
            "metadata_json": {},
            "first_seen_run_id": 4,
            "last_seen_run_id": 4,
        },
        "selected_run_id": 4,
        "current_rows": [ev_row],
        "historical_rows": [],
    }
    loc_res = read_postgres_node_locations_with_executor(
        NodeLocationsQuery(canonical_key="file:core/pkg/pipeline.py", limit=5),
        executor=lambda _sql: loc_payload,
        repository_identity="repo:mixed-v1",
        root_path="graph:mixed-v1",
    )
    assert loc_res["status"] == "ok"
    assert len(loc_res["locations"]) == 1

    nav_payload = {
        "has_accepted": True,
        "accepted": loc_payload["accepted"],
        "candidate_nodes": [
            {
                "id": 10,
                "canonical_key": "file:core/pkg/pipeline.py",
                "kind": "file",
                "display_name": "pipeline.py",
                "first_seen_run_id": 4,
                "last_seen_run_id": 4,
            }
        ],
        "direct_evidence": [ev_row],
    }
    nav_res = read_postgres_navigation_search_with_executor(
        NavigationSearchQuery(query="pipeline.py", scope="all", limit=5),
        executor=lambda _sql: nav_payload,
        repository_identity="repo:mixed-v1",
        root_path="graph:mixed-v1",
    )
    assert nav_res["status"] == "ok"
    assert len(nav_res["nodes"]) == 1

    # Transport overflow under source_binding_id scope returns incomplete admission_work_limit (M4)
    overflow_res = read_postgres_navigation_search_with_executor(
        NavigationSearchQuery(query="pipeline", scope="all", source_binding_id="bind1:a", limit=5),
        executor=lambda _sql: {**nav_payload, "transport_overflow": True},
        admits_location=lambda _loc: True,
        repository_identity="repo:mixed-v1",
        root_path="graph:mixed-v1",
    )
    assert overflow_res["status"] == "incomplete"
    assert overflow_res["reason"] == "admission_work_limit"
    assert set(nav_res["accepted_publication"].keys()) == {
        "generation", "run_id", "publication_bundle_id"
    }
    assert set(loc_res["accepted_publication"].keys()) == {
        "generation", "run_id", "publication_bundle_id"
    }
    strict_accepted = {
        "generation": 1, "run_id": 4, "publication_bundle_id": "bundle1:b", "repository_id": 1,
        "snapshot_manifest_id": "manifest1:m", "extraction_receipt_id": "receipt1:r",
        "graph_candidate_id": "cand1:c", "publication_job_id": "job1", "publication_attempt": 1,
        "snapshot_vector_json": ev_row["snapshot_vector_json"],
    }
    strict_kwargs = {"repository_identity": "repo1:mixed-v1", "context_identity": True}
    loc_query = NodeLocationsQuery(canonical_key="file:core/pkg/pipeline.py", limit=5)
    nav_query = NavigationSearchQuery(query="pipeline.py", scope="all", limit=5)
    def read(fn: Any, query: Any, payload: Any) -> Any:
        return fn(query, executor=lambda _sql: payload, **strict_kwargs)
    for bad_vector in (1.5, "{"):
        bad_loc = {
            **loc_payload, "accepted": strict_accepted,
            "current_rows": [{**ev_row, "snapshot_vector_json": bad_vector}],
        }
        with pytest.raises(StorageSchemaError):
            read(read_postgres_node_locations_with_executor, loc_query, bad_loc)
        bad_nav = {
            **nav_payload, "accepted": strict_accepted,
            "direct_evidence": [{**ev_row, "snapshot_vector_json": bad_vector}],
        }
        with pytest.raises(StorageSchemaError):
            read(read_postgres_navigation_search_with_executor, nav_query, bad_nav)
    good_loc = {**loc_payload, "accepted": strict_accepted}
    good_nav = {**nav_payload, "accepted": strict_accepted}
    assert (read(read_postgres_node_locations_with_executor, loc_query, good_loc)["status"],
            read(read_postgres_navigation_search_with_executor, nav_query, good_nav)["status"]) == ("ok", "ok")
