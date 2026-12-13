"""W2-RERUN-2A route returnability without a database: each query path's returnable rule, the class precedence,
the census SQL's tables and allowed columns, type-preserving metadata, the pins and the no-search spy.

The live censuses over disposable PostgreSQL and SQLite Local stores are proven by ``w2_reachability.int.test.py``.
Every input here is generated.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
import importlib
import json
import re
import sqlite3
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin
from common_lore_index.retrieval.query_contracts import EvaluationLocator, MatchSurface
from common_lore_index.storage.sqlite_local.node_location_queries import _location_from_vector
from retrieval_evaluation_correspondence_observation_records import _snapshot_map, _validate_metadata
from retrieval_evaluation_graph_records import _locator_from_observation_row
from retrieval_evaluation_observation_contracts import CurrentObservationReadError
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_cohort_rows import FTS, GRAPH_ARMS, NATIVE, PROJECTION_ARMS
import retrieval_evaluation_w2_query_paths as paths
import retrieval_evaluation_w2_reach_sql as reach_sql
import retrieval_evaluation_w2_reachability as reachability
from retrieval_evaluation_w2_reachability import GoldLocatorSet, Reach
import retrieval_evaluation_w2_route_reach as route_reach
import retrieval_evaluation_w2_route_sql as route_sql
from retrieval_evaluation_w2_route_sql import GraphRouteRow, ObservationRow
from retrieval_evaluation_w2_setup import SetupResult
from retrieval_supplement_primitives import SupplementError

CORE, COMPANION, FEEDS = (binding_id_for_alias(alias) for alias in ("core", "companion", "feeds"))
NOTES, TEXT, OTHER = "fixture/g00/notes.md", "fixture/g00/body.txt", "fixture/g00/other.md"
VECTOR = json.dumps([[CORE, 1, "snap-core"], [COMPANION, 1, "snap-companion"]])
SPY_TARGETS: tuple[tuple[str, str, str | None], ...] = (
    ("common_lore_index.server.investigation_read_store", "PostgresInvestigationReadStore", "navigation_search"),
    ("common_lore_index.server.investigation_read_store", "PostgresInvestigationReadStore", "node_locations"),
    ("common_lore_index.server.sqlite_read_binding", "SqliteInvestigationReadStore", "navigation_search"),
    ("common_lore_index.server.sqlite_read_binding", "SqliteInvestigationReadStore", "node_locations"),
    ("common_lore_index.storage.sqlite_local.navigation_queries", "navigation_candidates", None),
    ("common_lore_index.storage.sqlite_local.node_location_queries", "node_locations", None),
    ("common_lore_index.ops.lexical_service", "query_graph_lexical_generation", None),
    ("retrieval_evaluation_fts", "query_graph_lexical_generation", None),
    ("common_lore_index.retrieval.projection_query", "query_captured_text", None),
    ("retrieval_evaluation_reference", "query_captured_text", None),
    ("retrieval_evaluation_mixed_store_route", "MixedStoreRoute", "execute"),
    ("retrieval_evaluation_w2_view_probes", "_execute", None),
    ("retrieval_evaluation_native", "execute_native_baseline_task", None),
    ("retrieval_evaluation_native", "execute_native_baseline_task_with_breakdown", None),
    ("retrieval_evaluation_native", "run_git_grep_process", None),
    ("retrieval_evaluation_git_grep", "run_git_grep_process", None),
    ("retrieval_evaluation_correspondence_graph_scope", "query_fenced_current_observations", None),
    ("retrieval_evaluation_current_observations", "query_fenced_current_observations", None),
)


def meta(binding: str = CORE, path: str = NOTES, snapshot: str = "snap-core") -> dict[str, object]:
    return {"binding_id": binding, "source_relative_path": path, "snapshot_id": snapshot}


def row(node: int, role: str, path: str | None, start: int | None, end: int | None,
        metadata: dict[str, object] | None = None) -> GraphRouteRow:
    return GraphRouteRow(node, 7, role, path, start, end, {} if metadata is None else metadata, VECTOR)


# Node 1 is a heading with direct evidence at the notes path; node 2 is a file node whose evidence at the text
# path is only a reference; node 3 has an unsourced direct row (prefixed path only); node 4's direct row names a
# snapshot the vector does not hold, so navigation's single-binding admission rejects it.
GRAPH_ROUTE_ROWS = [
    row(1, "direct", "core/" + NOTES, 3, 5, meta()),
    row(2, "reference", "core/" + TEXT, 1, 9, meta(path=TEXT)),
    row(2, "unknown", "core/" + TEXT, None, None, meta(path=TEXT)),
    row(3, "direct", "core/" + OTHER, 2, 2),
    row(4, "direct", "core/" + NOTES, 20, 22, meta(snapshot="snap-stale")),
]
GRAPH_ROWS = [(CORE, NOTES, "core/" + NOTES, 3, 5), (CORE, TEXT, "core/" + TEXT, 1, 9),
              (CORE, TEXT, "core/" + TEXT, None, None), (None, None, "core/" + OTHER, 2, 2),
              (CORE, NOTES, "core/" + NOTES, 20, 22)]
FTS_ROWS = [(CORE, NOTES, 1, 40), (CORE, "fixture/g00/empty.txt", 0, 0), (FEEDS, NOTES, 1, 40)]


def chunk(start: int, end: int, empty: bool = False) -> SimpleNamespace:
    return SimpleNamespace(start_line=start, end_line=end, is_empty_file_record=empty)


def projected(binding: str, path: str, *chunks: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(binding_id=binding, source_relative_path=path, chunks=chunks)


PROJECTION = SimpleNamespace(projected_files=(
    projected(CORE, NOTES, chunk(1, 6), chunk(7, 12)),
    projected(CORE, "fixture/g00/empty.txt", chunk(0, 0, empty=True)),
    projected(CORE, "fixture/g00/bare.txt"),
))
_VIEW_FILES = {"core/" + NOTES: (CORE, NOTES, MatchSurface.CAPTURED_TEXT, 40),
               "core/fixture/g00/empty.txt": (CORE, "fixture/g00/empty.txt", MatchSurface.CAPTURED_TEXT, 0),
               "companion/.extracted-metadata/" + TEXT + ".meta.txt": (COMPANION, TEXT, MatchSurface.STORED_METADATA, 30)}
NATIVE_VIEW = SimpleNamespace(
    selected_relative_paths=tuple(_VIEW_FILES), path_to_binding={k: v[:2] for k, v in _VIEW_FILES.items()},
    path_to_surface={k: v[2] for k, v in _VIEW_FILES.items()},
    materialization_witness=SimpleNamespace(files=tuple(
        SimpleNamespace(view_relative_path=k, byte_length=v[3]) for k, v in _VIEW_FILES.items())))
OBSERVATIONS = [
    ObservationRow("core/" + NOTES, {**meta(), "binding_revision": 1, "start_line": 4, "end_line": 4}),
    ObservationRow("core/" + TEXT, {**meta(path=TEXT), "binding_revision": 2}),
    ObservationRow("core/" + OTHER, route_sql.NOT_OBJECT),
]


class FakeDestination:
    def __init__(self, values: list[str]) -> None:
        self.values = values

    def __call__(self, generation: int) -> Any:
        value = self.values.pop(0) if len(self.values) > 1 else self.values[0]
        return SimpleNamespace(sha256=value, lexical_generation_id="lexgen1:" + "0" * 64)


def fake_setup(monkeypatch: Any, destinations: dict[tuple[str, int], list[str]] | None = None) -> SetupResult:
    routes: dict[tuple[str, int], Any] = {}
    natives: dict[int, Any] = {}
    expected: dict[tuple[str, int], str] = {}
    for arm in W3_DEFAULT_ARMS:
        for generation in (1, 2):
            expected[arm, generation] = f"d/{arm}/{generation}"
            resolve = FakeDestination(list((destinations or {}).get((arm, generation), [expected[arm, generation]])))
            if arm == NATIVE:
                natives[generation] = SimpleNamespace(view=NATIVE_VIEW, destination=lambda g, r=resolve: r(g).sha256)
            else:
                routes[arm, generation] = SimpleNamespace(
                    arm=arm, pin=SimpleNamespace(backend=arm.partition(":")[2]), destination=resolve,
                    projection=PROJECTION if arm in PROJECTION_ARMS else None)
    for name in ("postgres_graph_rows", "sqlite_graph_rows"):
        monkeypatch.setattr(reach_sql, name, lambda route, pairs: list(GRAPH_ROWS))
    monkeypatch.setattr(reach_sql, "fts_rows", lambda route, generation, pairs: list(FTS_ROWS))
    monkeypatch.setattr(route_sql, "graph_route_rows", lambda route, pairs: list(GRAPH_ROUTE_ROWS))
    monkeypatch.setattr(route_sql, "observation_rows", lambda route, pairs: (json.loads(VECTOR), list(OBSERVATIONS)))
    monkeypatch.setattr(route_sql, "path_markers", lambda route: ())
    return SetupResult(source_projection_sha256="s", destinations=expected, measurements={}, role_epochs={},
                       store_routes=routes, native_stores=natives)


def gold(start: int | None = None, end: int | None = None, binding: str = CORE, path: str = NOTES) -> EvaluationLocator:
    return EvaluationLocator(binding, path, start, end)


def golds(*items: EvaluationLocator, bindings: tuple[str, ...] = ("core", "companion"),
          prefix: str | None = None) -> GoldLocatorSet:
    return GoldLocatorSet("generated-task", 1, bindings, prefix, tuple(items))


def classes(setup: SetupResult, arm: str, path: str, items: GoldLocatorSet) -> list[str]:
    return [item.reach_class for item in route_reach.reach_route(setup, arm, path, items)]


@pytest.mark.parametrize("arm", GRAPH_ARMS)
def test_navigation_returns_only_direct_evidence_read_from_its_source_fields(monkeypatch: Any, arm: str) -> None:
    setup = fake_setup(monkeypatch)
    items = golds(gold(4, 4), gold(1, 1, path=TEXT), gold(2, 2, path=OTHER), gold(1, 1, path="fixture/absent.md"))
    # The text file is present only as reference and unknown evidence; the unsourced row has no source fields.
    assert classes(setup, arm, paths.GRAPH_NAVIGATION, items) == [
        "match_overlap", "not_returnable", "not_returnable", "path_absent"]
    # Direct handoff reads the unsourced row by its prefixed graph path, as the adapter does.
    assert classes(setup, arm, paths.GRAPH_HANDOFF, items) == [
        "match_overlap", "not_returnable", "match_overlap", "path_absent"]
    found = route_reach.reach_route(setup, arm, paths.GRAPH_NAVIGATION, golds(gold(1, 1, path=TEXT)))
    assert found == (Reach("not_returnable", 2),)


@pytest.mark.parametrize("arm", GRAPH_ARMS)
def test_navigation_applies_the_single_binding_source_admission(monkeypatch: Any, arm: str) -> None:
    setup = fake_setup(monkeypatch)
    stale = gold(21, 21)
    # Several bindings: no admission, so the stale-snapshot node is returned.
    assert classes(setup, arm, paths.GRAPH_NAVIGATION, golds(stale)) == ["match_overlap"]
    # One binding: node 4's only direct row fails admission, node 1's passes.
    assert classes(setup, arm, paths.GRAPH_NAVIGATION, golds(stale, gold(4, 4), bindings=("core",))) == [
        "not_returnable", "match_overlap"]
    # A node with one admitted row anywhere returns all of its direct rows, including the stale one.
    rows = [*GRAPH_ROUTE_ROWS, row(4, "direct", "core/" + OTHER, 1, 1, meta(path=OTHER))]
    monkeypatch.setattr(route_sql, "graph_route_rows", lambda route, pairs: rows)
    assert classes(setup, arm, paths.GRAPH_NAVIGATION, golds(stale, bindings=("core",))) == ["match_overlap"]
    # Handoff never applies the admission.
    assert classes(setup, arm, paths.GRAPH_HANDOFF, golds(stale, bindings=("core",))) == ["match_overlap"]


@pytest.mark.parametrize("arm", GRAPH_ARMS)
def test_observations_return_only_rows_the_reader_would_accept(monkeypatch: Any, arm: str) -> None:
    setup = fake_setup(monkeypatch)
    items = golds(gold(4, 4), gold(1, 1, path=TEXT), gold(2, 2, path=OTHER))
    # A revision that differs from the accepted vector, and a payload whose metadata is not an object, are rejected.
    assert classes(setup, arm, paths.GRAPH_OBSERVATIONS, items) == ["match_overlap", "not_returnable",
                                                                    "not_returnable"]
    # A selected binding absent from the accepted vector makes the reader refuse every query.
    absent = golds(gold(4, 4), bindings=("core", "feeds"))
    assert classes(setup, arm, paths.GRAPH_OBSERVATIONS, absent) == ["not_returnable"]
    # A returnable observation is exposed even where no canonical evidence exists.
    monkeypatch.setattr(reach_sql, "postgres_graph_rows", lambda route, pairs: [])
    monkeypatch.setattr(reach_sql, "sqlite_graph_rows", lambda route, pairs: [])
    assert route_reach.reach_route(setup, arm, paths.GRAPH_OBSERVATIONS, golds(gold(4, 4))) == (
        Reach("match_overlap", 1),)


def test_body_arms_never_return_an_empty_file_or_an_excluded_binding(monkeypatch: Any) -> None:
    setup = fake_setup(monkeypatch)
    empty = gold(1, 1, path="fixture/g00/empty.txt")
    for arm in PROJECTION_ARMS:
        assert classes(setup, arm, paths.PROJECTION_LITERAL, golds(gold(4, 4), empty, gold(1, 1, path="fixture/g00/bare.txt"))) \
            == ["match_overlap", "not_returnable", "not_returnable"]
    assert classes(setup, FTS, paths.FTS_LEXICAL, golds(gold(4, 4), empty)) == ["match_overlap", "not_returnable"]
    feeds = golds(gold(4, 4, binding=FEEDS), bindings=("core", "feeds"))
    assert reachability.reach(setup, FTS, feeds)[0].reach_class == "match_overlap"
    assert classes(setup, FTS, paths.FTS_LEXICAL, feeds) == ["not_returnable"]
    metadata = gold(1, 1, binding=COMPANION, path=TEXT)
    assert classes(setup, NATIVE, paths.NATIVE_GREP, golds(gold(4, 4), empty, metadata)) == [
        "match_null_lines", "not_returnable", "match_null_lines"]
    # The native handoff opens only a raw body; an extracted-metadata file cannot be handed off.
    assert classes(setup, NATIVE, paths.NATIVE_HANDOFF, golds(gold(4, 4), empty, metadata)) == [
        "match_null_lines", "not_returnable", "not_returnable"]
    monkeypatch.setattr(NATIVE_VIEW, "materialization_witness", None)
    assert classes(setup, NATIVE, paths.NATIVE_GREP, golds(gold(4, 4))) == ["lookup_refused"]


@pytest.mark.parametrize("arm", W3_DEFAULT_ARMS)
def test_not_applicable_keeps_the_exposure_classes_but_returns_nothing(monkeypatch: Any, arm: str) -> None:
    setup = fake_setup(monkeypatch)
    items = golds(gold(4, 4), gold(500, 501), gold(1, 1, path="fixture/absent.md"))
    exposure = [item.reach_class for item in reachability.reach(setup, arm, items)]
    expected = ["not_returnable" if found in reachability.REACHABLE else found for found in exposure]
    assert classes(setup, arm, paths.NOT_APPLICABLE, items) == expected
    assert expected[0] == "not_returnable" and expected[2] == "path_absent"
    counts = [item.locations_at_path for item in route_reach.reach_route(setup, arm, paths.NOT_APPLICABLE, items)]
    assert counts == [item.locations_at_path for item in reachability.reach(setup, arm, items)]


def test_the_precedence_puts_a_returnable_match_before_not_returnable_before_the_exposure() -> None:
    at = EvaluationLocator
    seen = [at(CORE, NOTES, 1, 3), at(CORE, NOTES, 10, 12)]
    assert route_reach.classify_route(seen, [at(CORE, NOTES, 10, 12)], gold(11, 11)) == Reach("match_overlap", 2)
    assert route_reach.classify_route(seen, [at(CORE, NOTES)], gold(11, 11)) == Reach("match_null_lines", 2)
    assert route_reach.classify_route(seen, [at(CORE, NOTES, 1, 3)], gold(11, 11)) == Reach("not_returnable", 2)
    assert route_reach.classify_route(seen, [], gold(50, 51)) == Reach("path_no_overlap", 2)
    assert route_reach.classify_route([], [], gold(50, 51)) == Reach("path_absent", 0)
    assert reachability.CLASSES[-1] == "not_returnable" and reachability.REACHABLE == reachability.CLASSES[:2]


@pytest.mark.parametrize("arm", W3_DEFAULT_ARMS)
@pytest.mark.parametrize("position", [0, 1])
def test_a_destination_that_changes_before_or_after_the_read_is_lookup_refused(monkeypatch: Any, arm: str,
                                                                               position: int) -> None:
    for path in paths.PATHS_BY_ARM[arm]:
        values = [f"d/{arm}/1", f"d/{arm}/1"]
        values[position] = "changed"
        setup = fake_setup(monkeypatch, {(arm, 1): values})
        assert route_reach.reach_route(setup, arm, path, golds(gold(4, 4), gold())) == (
            Reach("lookup_refused", 0), Reach("lookup_refused", 0)), path


@pytest.mark.parametrize("arm", W3_DEFAULT_ARMS)
def test_a_failed_read_is_lookup_refused_on_every_path(monkeypatch: Any, arm: str) -> None:
    setup = fake_setup(monkeypatch)

    def broken(*_: Any) -> Any:
        raise RuntimeError("generated read failure")

    for name in ("graph_route_rows", "observation_rows", "path_markers"):
        monkeypatch.setattr(route_sql, name, broken)
    for name in ("postgres_graph_rows", "sqlite_graph_rows", "fts_rows"):
        monkeypatch.setattr(reach_sql, name, broken)
    monkeypatch.setattr(PROJECTION, "projected_files", None)
    monkeypatch.setattr(NATIVE_VIEW, "path_to_binding", {})
    for path in paths.PATHS_BY_ARM[arm]:
        assert classes(setup, arm, path, golds(gold(4, 4), gold())) == ["lookup_refused", "lookup_refused"], path


def test_the_api_refuses_a_path_the_arm_does_not_have_and_any_non_gold_input(monkeypatch: Any) -> None:
    setup = fake_setup(monkeypatch)
    for arm in W3_DEFAULT_ARMS:
        for path in set(paths.QUERY_PATHS) - set(paths.PATHS_BY_ARM[arm]):
            with pytest.raises(SupplementError, match=re.escape(reachability.INPUT)):
                route_reach.reach_route(setup, arm, path, golds(gold()))
    wrong: Any = SimpleNamespace(task_id="generated-task", generation=1, bindings=("core",), prefix=None, golds=())
    with pytest.raises(SupplementError, match=re.escape(reachability.INPUT)):
        route_reach.reach_route(setup, FTS, paths.FTS_LEXICAL, wrong)
    assert route_reach.reach_route(setup, FTS, paths.FTS_LEXICAL, golds()) == ()


def test_the_reduced_metadata_reads_exactly_as_the_product_reads_the_full_metadata() -> None:
    values: list[object] = ["text", 7, True, False, None, {"nested": 1}, [1], 1.5, ""]
    for value in values:
        full = {**meta(), "binding_revision": value, "binding_alias": value, "name": "generated", "extra": [1]}
        reduced = {key: full[key] for key in route_sql.METADATA_KEYS if key in full}
        shaped = (None, "observed", 7, None, None, None, None, "core/" + NOTES, None, None, None, None, None)
        product = _location_from_vector((*shaped, json.dumps(full), None, None, None, None, VECTOR), 0, [])
        ours = _location_from_vector((*shaped, json.dumps(reduced), None, None, None, None, VECTOR), 0, [])
        assert product["source"] == ours["source"], value
        observed = {**meta(), "binding_revision": value, "start_line": value, "line": 3, "end_line": value,
                    "body": "generated"}
        kept = {key: observed[key] for key in route_sql.OBSERVATION_KEYS if key in observed}
        for payload in (observed, kept):
            assert _locator_from_observation_row({"metadata": payload, "path": "core/" + NOTES}) \
                == _locator_from_observation_row({"metadata": observed, "path": "core/" + NOTES})
        outcomes: list[object] = []
        for payload in (observed, kept):
            try:
                valid = _validate_metadata({"metadata": payload}, _snapshot_map(json.loads(VECTOR)))
                outcomes.append({key: valid[key] for key in route_sql.OBSERVATION_KEYS if key in valid})
            except CurrentObservationReadError as error:
                outcomes.append(error.code)
        assert outcomes[0] == outcomes[1], value


def test_sqlite_json_pairs_rebuild_each_value_with_its_json_type() -> None:
    values: list[object] = ["text", 7, True, False, None, {"nested": [1, True]}, [1, "x"], 1.5]
    document = json.dumps({f"k{index}": value for index, value in enumerate(values)})
    with sqlite3.connect(":memory:") as connection:
        for index, value in enumerate(values):
            kind, found = connection.execute("SELECT json_type(?, ?), json_extract(?, ?)",
                                             (document, f"$.k{index}", document, f"$.k{index}")).fetchone()
            assert route_sql.typed(kind, found) == (True, value), value
            assert type(route_sql.typed(kind, found)[1]) is type(value)
        assert connection.execute("SELECT json_type(?, '$.missing')", (document,)).fetchone()[0] is None
    assert route_sql.typed(None, None) == (False, None)
    with pytest.raises(SupplementError, match=re.escape(route_sql.REFUSED)):
        route_sql.typed("unexpected", 1)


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


@pytest.fixture
def spies(monkeypatch: Any) -> Iterator[list[str]]:
    calls: list[str] = []
    for module_name, attribute, method in SPY_TARGETS:
        owner: Any = importlib.import_module(module_name)
        if method is not None:
            owner, attribute = getattr(owner, attribute), method
        assert callable(getattr(owner, attribute))
        monkeypatch.setattr(owner, attribute, _spy(calls, f"{module_name}.{attribute}"))
    yield calls


def _spy(calls: list[str], name: str) -> Callable[..., Any]:
    def record(*_: Any, **__: Any) -> Any:
        calls.append(name)
        raise AssertionError(f"search entry point called: {name}")
    return record


def test_no_search_or_execute_entry_point_is_called_on_any_route(monkeypatch: Any, spies: list[str]) -> None:
    setup = fake_setup(monkeypatch)
    for arm in W3_DEFAULT_ARMS:
        for path in paths.PATHS_BY_ARM[arm]:
            for bindings in (("core",), ("core", "companion")):
                result = route_reach.reach_route(setup, arm, path, golds(gold(4, 4), bindings=bindings))
                assert len(result) == 1 and result[0].reach_class != "lookup_refused", (arm, path)
    assert spies == []
