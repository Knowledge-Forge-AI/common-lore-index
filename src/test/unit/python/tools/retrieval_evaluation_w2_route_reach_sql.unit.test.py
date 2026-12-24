"""W2-RERUN-2A route returnability: the census SQL column allow-lists and the postgres payload's publication
gate.

These tests were split unchanged from ``retrieval_evaluation_w2_route_reach.unit.test.py``
by CLOE-RC010-W5REC-INV3 so that each module meets the 400-line file-length profile; no test, assertion
or helper was edited.
"""

from __future__ import annotations

import json
import re

import pytest

from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin
from retrieval_evaluation_mixed_policy import binding_id_for_alias
import retrieval_evaluation_w2_reachability as reachability
import retrieval_evaluation_w2_route_sql as route_sql
from retrieval_evaluation_w2_route_sql import GraphRouteRow, ObservationRow
from retrieval_supplement_primitives import SupplementError

CORE, COMPANION, FEEDS = (binding_id_for_alias(alias) for alias in ("core", "companion", "feeds"))
NOTES, TEXT, OTHER = "fixture/g00/notes.md", "fixture/g00/body.txt", "fixture/g00/other.md"
VECTOR = json.dumps([[CORE, 1, "snap-core"], [COMPANION, 1, "snap-companion"]])


PIN = ExpectedPublicationPin(
    accepted_run_id=7, generation=2, publication_bundle_id="bundle", snapshot_manifest_id="manifest",
    extraction_receipt_id="receipt", job_id="11111111-1111-1111-1111-111111111111", attempt=1)
_SQL_WORD = re.compile(r"\b(insert|update|delete|create|drop|alter|truncate|grant|copy|merge|call|do|vacuum|lock|"
                       r"set|nextval|setval|pg_sleep|dblink)\b", re.IGNORECASE)
_TEXT_COLUMNS = ("chunk_text", "normalized_text", "alias_tokens_text", "ranked_vector", "phrase_vector",
                 "display_name", "content", "canonical_key", "evidence_key", "source_id", "payload_hash")


def _tables(sql: str) -> set[str]:
    return {name.removeprefix("public.") for name in re.findall(r"\b(?:FROM|JOIN)\s+([a-z_.]+)", sql)}


def _columns(sql: str, start: str, stop: str) -> list[str]:
    """The output names of the select list between ``start`` and ``stop``, split at parenthesis depth 0."""
    body = sql[sql.index(start) + len(start): sql.index(stop, sql.index(start))]
    items, depth, current = [], 0, ""
    for char in body:
        depth += {"(": 1, ")": -1}.get(char, 0)
        if char == "," and depth == 0:
            items.append(current)
            current = ""
        else:
            current += char
    items.append(current)
    return [item.strip().rsplit(" AS ", 1)[-1].split(".")[-1].strip() for item in items]


def test_each_census_selects_exactly_its_allowed_columns_from_the_named_tables() -> None:
    pairs = [(CORE, NOTES), (COMPANION, "fixture/g00/it's.txt")]
    graph_pg = route_sql.postgres_graph_route_sql("generated-repository", PIN, pairs)
    graph_lite = route_sql.sqlite_graph_route_sql(2)
    obs_pg = route_sql.postgres_observation_sql("generated-repository", PIN, pairs)
    obs_lite = route_sql.sqlite_observation_sql(2)
    product = {"repositories", "runs", "graph_publication_authority"}
    assert _tables(graph_pg) - {"matched_repo", "accepted_run", "node_runs", "gold", "touched", "census"} \
        == route_sql.GRAPH_TABLES | product
    assert _tables(graph_lite) - {"node_runs", "gold", "touched"} == route_sql.GRAPH_TABLES
    assert _tables(obs_pg) - {"matched_repo", "accepted_run", "gold", "census"} == route_sql.OBSERVATION_TABLES | product
    assert _tables(obs_lite) - {"gold"} == route_sql.OBSERVATION_TABLES
    assert _columns(graph_pg, "census AS MATERIALIZED (\n    SELECT", "\n    FROM touched") \
        == list(route_sql.POSTGRES_GRAPH_COLUMNS)
    assert _columns(graph_lite, "\nSELECT", "\nFROM touched") == list(route_sql.SQLITE_GRAPH_COLUMNS)
    assert _columns(obs_pg, "census AS MATERIALIZED (\n    SELECT", "\n    FROM public.raw_observations") \
        == list(route_sql.POSTGRES_OBSERVATION_COLUMNS)
    assert _columns(obs_lite, "\nSELECT", "\nFROM raw_observations") == list(route_sql.SQLITE_OBSERVATION_COLUMNS)
    for sql in (graph_pg, graph_lite, obs_pg, obs_lite):
        assert sql.lstrip().split(None, 1)[0].upper() in {"WITH", "SELECT"}
        assert _SQL_WORD.search(sql.replace("ON DELETE", "")) is None and ";" not in sql.rstrip(";")
        assert not any(column in sql for column in _TEXT_COLUMNS)
        assert "it''s.txt" in sql or "?" in sql
    for sql in (graph_pg, graph_lite):
        # The role is the product's own SQL; evidence metadata leaves the store only as the identity keys.
        assert "'direct'" in sql and "inferred_from_edge" in sql
        keys = set(re.findall(r"metadata_json(?:\s*->>?\s*'|,\s*'\$\.)(\w+)'", sql))
        assert keys <= set(route_sql.METADATA_KEYS)
    for sql in (obs_pg, obs_lite):
        # The payload leaves the store only as its metadata type and the reader's keys.
        uses = re.findall(r"payload_json(?:\s*->\s*'metadata'(?:\s*->>?\s*'(\w+)')?|,\s*'\$\.metadata(?:\.(\w+))?')", sql)
        assert sql.count("payload_json") == len(uses)
        assert {name for pair in uses for name in pair if name} <= set(route_sql.OBSERVATION_KEYS)
    assert "acc.publication_job_id::text = '11111111-1111-1111-1111-111111111111'" in graph_pg + obs_pg
    for count in (0, -1):
        with pytest.raises(SupplementError, match=re.escape(reachability.INPUT)):
            route_sql.sqlite_graph_route_sql(count)
        with pytest.raises(SupplementError, match=re.escape(reachability.INPUT)):
            route_sql.sqlite_observation_sql(count)


def test_the_postgres_payload_refuses_without_the_accepted_and_expected_publication() -> None:
    rows = [{"node_id": 1, "run_id": 7, "evidence_role": "direct", "path": "core/" + NOTES, "start_line": 1,
             "end_line": 2, "binding_id": CORE, "snapshot_vector_json": json.loads(VECTOR)}]
    good = {"has_accepted": True, "expected_publication_matches": True, "rows": rows, "accepted": {}}
    found = [route_sql.graph_row(item) for item in route_sql.payload_rows(good)]
    assert found == [GraphRouteRow(1, 7, "direct", "core/" + NOTES, 1, 2, {"binding_id": CORE},
                                   json.dumps(json.loads(VECTOR), sort_keys=True, separators=(",", ":")))]
    for broken in ({"has_accepted": False}, {"expected_publication_matches": False}, {"rows": None},
                   {"rows": ["x"]}, {"expected_publication_matches": None}):
        with pytest.raises(SupplementError, match=re.escape(route_sql.REFUSED)):
            route_sql.payload_rows(good | broken)
    for value in ([good], None):
        with pytest.raises(SupplementError, match=re.escape(route_sql.REFUSED)):
            route_sql.payload_rows(value)
    with pytest.raises(SupplementError, match=re.escape(route_sql.REFUSED)):
        route_sql.payload_rows({k: v for k, v in good.items() if k != "accepted"}, accepted=True)
    with pytest.raises(SupplementError, match=re.escape(route_sql.REFUSED)):
        route_sql.graph_row({**rows[0], "node_id": "1"})
    assert route_sql.observation_row("p", "array", {"binding_id": CORE}) == ObservationRow("p", route_sql.NOT_OBJECT)
