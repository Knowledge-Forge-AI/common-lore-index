"""W2-RERUN-2 gold reachability without a database: the locator-only input, each class, the arms' scope filters,
the census SQL's tables and columns, the publication pins and the no-search spy.

The live census over disposable PostgreSQL and SQLite Local stores is proven by ``w2_reachability.int.test.py``.
Every input here is generated.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import fields, replace
import re
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

import common_lore_index.ops.lexical_service as lexical_service
from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin
import common_lore_index.retrieval.projection_query as projection_query
from common_lore_index.retrieval.query_contracts import EvaluationLocator
import common_lore_index.server.investigation_read_store as investigation_read_store
import common_lore_index.server.sqlite_read_binding as sqlite_read_binding
import common_lore_index.storage.sqlite_local.navigation_queries as navigation_queries
import common_lore_index.storage.sqlite_local.node_location_queries as node_location_queries
import retrieval_evaluation_correspondence_graph_scope as graph_scope
import retrieval_evaluation_fts as fts_adapter
import retrieval_evaluation_git_grep as git_grep
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_mixed_request import MixedExecutionRequest
import retrieval_evaluation_mixed_store_route as mixed_store_route
import retrieval_evaluation_native as native_adapter
import retrieval_evaluation_reference as reference_adapter
from retrieval_evaluation_schema import EvaluationTask, GoldTarget
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_cohort_rows import FTS, GRAPH_ARMS, NATIVE, PROJECTION_ARMS
import retrieval_evaluation_w2_reach_sql as reach_sql
import retrieval_evaluation_w2_reachability as reachability
from retrieval_evaluation_w2_reachability import GoldLocatorSet, Reach
from retrieval_evaluation_w2_setup import SetupResult
import retrieval_evaluation_w2_view_probes as probes
from retrieval_supplement_primitives import SupplementError

CORE, COMPANION, FEEDS = (binding_id_for_alias(alias) for alias in ("core", "companion", "feeds"))
PATH = "fixture/g00/notes.md"
SPY_TARGETS: tuple[tuple[ModuleType, str, str | None], ...] = (
    (investigation_read_store, "PostgresInvestigationReadStore", "navigation_search"),
    (investigation_read_store, "PostgresInvestigationReadStore", "node_locations"),
    (sqlite_read_binding, "SqliteInvestigationReadStore", "navigation_search"),
    (sqlite_read_binding, "SqliteInvestigationReadStore", "node_locations"),
    (navigation_queries, "navigation_candidates", None),
    (node_location_queries, "node_locations", None),
    (lexical_service, "query_graph_lexical_generation", None),
    (fts_adapter, "query_graph_lexical_generation", None),
    (projection_query, "query_captured_text", None),
    (reference_adapter, "query_captured_text", None),
    (mixed_store_route, "MixedStoreRoute", "execute"),
    (probes, "_execute", None),
    (native_adapter, "execute_native_baseline_task", None),
    (native_adapter, "execute_native_baseline_task_with_breakdown", None),
    (native_adapter, "run_git_grep_process", None),
    (git_grep, "run_git_grep_process", None),
    (graph_scope, "query_fenced_current_observations", None),
)


def gold(start: int | None = None, end: int | None = None, binding: str = CORE, path: str = PATH) -> EvaluationLocator:
    return EvaluationLocator(binding, path, start, end)


def golds(*items: EvaluationLocator, bindings: tuple[str, ...] = ("core", "companion"),
          prefix: str | None = None) -> GoldLocatorSet:
    return GoldLocatorSet("generated-task", 1, bindings, prefix, tuple(items))


def refused(code: str) -> Any:
    return pytest.raises(SupplementError, match=re.escape(code))


def test_the_gold_locator_set_holds_exactly_identity_scope_and_locators() -> None:
    assert [field.name for field in fields(GoldLocatorSet)] == ["task_id", "generation", "bindings", "prefix", "golds"]
    assert not any(name in {"question", "query", "permitted_query_plan", "text", "content"}
                   for name in GoldLocatorSet.__slots__)
    for broken in ({"task_id": " "}, {"generation": 3}, {"generation": True}, {"bindings": ["core"]},
                   {"bindings": ()}, {"bindings": ("core", "core")}, {"bindings": ("other",)}, {"prefix": "../x"},
                   {"golds": [gold()]}, {"golds": (gold(0),)}, {"golds": (EvaluationLocator(CORE, PATH, 1, 1, "k"),)},
                   {"golds": (SimpleNamespace(binding_id=CORE, source_relative_path=PATH),)}):
        options: dict[str, Any] = {"task_id": "generated-task", "generation": 1, "bindings": ("core",),
                                   "prefix": None, "golds": (gold(),)} | broken
        with refused(reachability.INPUT):
            GoldLocatorSet(**options)


def test_the_builder_keeps_positive_golds_in_order_and_strips_them_to_locators() -> None:
    targets = (GoldTarget(EvaluationLocator(COMPANION, "fixture/g00/b.txt", 2, 4, "file:x", "ev", "observed"), 2, "r"),
               GoldTarget(EvaluationLocator(CORE, "fixture/g00/a.txt"), 0, "distractor"),
               GoldTarget(EvaluationLocator(CORE, "fixture/g00/c.txt", 1), 1, "r"))
    task = EvaluationTask(
        task_id="generated-task", family="exact_identity", split="heldout", question="Generated question?",
        permitted_query_plan={"query": "generated"}, graph_id="mixed-v1", generation=2,
        selected_bindings=("core", "companion"), source_path_prefix="fixture/", requested_mode="ranked_discovery",
        intended_match_surface="captured_text", comparability_stratum="body", comparator_exposure={},
        gold_targets=targets, expected_capability_state="available", expected_refusal_code=None,
        grading_rule="ranked_relevance")
    built = reachability.gold_locator_set(task)
    assert built == GoldLocatorSet("generated-task", 2, ("core", "companion"), "fixture/", (
        EvaluationLocator(COMPANION, "fixture/g00/b.txt", 2, 4), EvaluationLocator(CORE, "fixture/g00/c.txt", 1)))
    broken: tuple[Any, ...] = ({}, SimpleNamespace(graph_id="mixed-v1", gold_targets=targets),
                               replace(task, graph_id="other"))
    for value in broken:
        with refused(reachability.INPUT):
            reachability.gold_locator_set(value)


def test_reach_refuses_anything_that_is_not_a_gold_locator_set(monkeypatch: Any) -> None:
    setup = fake_setup(monkeypatch)
    request = MixedExecutionRequest(
        task_id="generated-task", arm=NATIVE, repetition=1, graph_id="mixed-v1", generation=1,
        selected_bindings=("core",), source_path_prefix=None, requested_mode="literal_captured_text",
        intended_match_surface="captured_text", question="Generated?", permitted_query_plan={"query": "x"},
        destination_sha256="d")
    look_alike = SimpleNamespace(task_id="generated-task", generation=1, bindings=("core",), prefix=None,
                                 golds=(gold(),))
    # Typed ``Any`` on purpose: each value is the wrong type, and the call must refuse it at run time.
    wrong: tuple[Any, ...] = (request, {"task_id": "generated-task", "golds": [gold()]}, look_alike, (gold(),))
    for value in wrong:
        with refused(reachability.INPUT):
            reachability.reach(setup, NATIVE, value)
    with refused(reachability.INPUT):
        reachability.reach(setup, "native", golds(gold()))
    not_a_setup: Any = SimpleNamespace(destinations={})
    with refused(reachability.INPUT):
        reachability.reach(not_a_setup, NATIVE, golds(gold()))


def test_each_class_follows_the_grader_rule_and_its_precedence() -> None:
    at = EvaluationLocator
    assert reachability.classify([], gold(5, 9)) == Reach("path_absent", 0)
    assert reachability.classify([at(COMPANION, PATH, 5, 9), at(CORE, "other.md", 5, 9)], gold(5, 9)).reach_class \
        == "path_absent"
    assert reachability.classify([at(CORE, PATH, 1, 3), at(CORE, PATH, 12, 20)], gold(5, 9)) \
        == Reach("path_no_overlap", 2)
    partial = at(CORE, PATH, 8, 12)
    assert reachability.classify([partial, at(CORE, PATH, 1, 2)], gold(5, 9)) == Reach("match_overlap", 2)
    result = {"status": "ok", "has_more": False, "locations": [{"source": {"binding_id": CORE,
              "source_relative_path": PATH}, "start_line": 8, "end_line": 12}]}
    with refused("w2_witness:graph_key"):
        probes.covering(result, CORE, PATH, 5, 9)  # containment rejects the location the grader matches
    assert reachability.classify([at(CORE, PATH)], gold(5, 9)) == Reach("match_null_lines", 1)
    assert reachability.classify([at(CORE, PATH, 30, 40)], gold()) == Reach("match_null_lines", 1)
    assert reachability.classify([at(CORE, PATH, 8, 12), at(CORE, PATH)], gold(5, 9)).reach_class == "match_null_lines"
    assert reachability.classify([at(CORE, PATH, 9)], gold(5, 9)).reach_class == "match_overlap"
    assert reachability.classify([at(CORE, PATH, 10)], gold(5, 9)).reach_class == "path_no_overlap"
    assert set(reachability.REACHABLE) == {"match_null_lines", "match_overlap"}
    # W2-RERUN-2A ruling (e): ``not_returnable`` is appended; ``reach`` itself never emits it.
    assert reachability.CLASSES == ("match_null_lines", "match_overlap", "path_no_overlap", "path_absent",
                                    "lookup_refused", "not_returnable")


class FakeDestination:
    def __init__(self, values: list[str]) -> None:
        self.values = values

    def __call__(self, generation: int) -> Any:
        value = self.values.pop(0) if len(self.values) > 1 else self.values[0]
        return SimpleNamespace(sha256=value, lexical_generation_id="lexgen1:" + "0" * 64)


def chunk(start: int, end: int) -> SimpleNamespace:
    return SimpleNamespace(start_line=start, end_line=end)


def projected(binding: str, path: str, *chunks: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(binding_id=binding, source_relative_path=path, chunks=chunks)


PROJECTION = SimpleNamespace(projected_files=(
    projected(CORE, PATH, chunk(1, 6), chunk(7, 12)),
    projected(CORE, "fixture/g00/empty.txt", chunk(0, 0)),
    projected(CORE, "fixture/g00/bare.txt"),
    projected(FEEDS, PATH, chunk(1, 80)),
    projected(CORE, "fixtures/g00/notes.md", chunk(1, 80)),
))
NATIVE_VIEW = SimpleNamespace(
    selected_relative_paths=("core/" + PATH, "feeds/" + PATH, "core/other/x.md"),
    path_to_binding={"core/" + PATH: (CORE, PATH), "feeds/" + PATH: (FEEDS, PATH), "core/other/x.md": (CORE, "other/x.md")})
GRAPH_ROWS = [(CORE, PATH, "core/" + PATH, None, None), (CORE, PATH, "core/" + PATH, 3, 5),
              (None, None, "core/" + PATH, 8, 12), (FEEDS, PATH, "feeds/" + PATH, None, None),
              (None, None, "core/fixture/g00/other.md", 1, 1)]
FTS_ROWS = [(CORE, PATH, 1, 40), (CORE, PATH, 41, 50), (CORE, "fixture/g00/empty.txt", 0, 0)]


def fake_setup(monkeypatch: Any, destinations: dict[tuple[str, int], list[str]] | None = None) -> SetupResult:
    routes: dict[tuple[str, int], Any] = {}
    natives: dict[int, Any] = {}
    expected: dict[tuple[str, int], str] = {}
    for arm in W3_DEFAULT_ARMS:
        for generation in (1, 2):
            values = list((destinations or {}).get((arm, generation), [f"d/{arm}/{generation}"]))
            expected[arm, generation] = f"d/{arm}/{generation}"
            resolve = FakeDestination(values)
            if arm == NATIVE:
                natives[generation] = SimpleNamespace(view=NATIVE_VIEW,
                                                      destination=lambda g, r=resolve: r(g).sha256)
            else:
                routes[arm, generation] = SimpleNamespace(
                    arm=arm, pin=SimpleNamespace(backend=arm.partition(":")[2]), destination=resolve,
                    projection=PROJECTION if arm in PROJECTION_ARMS else None)
    monkeypatch.setattr(reach_sql, "postgres_graph_rows", lambda route, pairs: list(GRAPH_ROWS))
    monkeypatch.setattr(reach_sql, "sqlite_graph_rows", lambda route, pairs: list(GRAPH_ROWS))
    monkeypatch.setattr(reach_sql, "fts_rows", lambda route, generation, pairs: list(FTS_ROWS))
    return SetupResult(source_projection_sha256="s", destinations=expected, measurements={}, role_epochs={},
                       store_routes=routes, native_stores=natives)


def classes(setup: SetupResult, arm: str, items: GoldLocatorSet) -> list[tuple[str, int]]:
    return [(item.reach_class, item.locations_at_path) for item in reachability.reach(setup, arm, items)]


def test_each_arm_reads_its_exposure_under_its_own_binding_and_prefix_filters(monkeypatch: Any) -> None:
    setup = fake_setup(monkeypatch)
    absent = gold(1, 1, path="fixture/g00/absent.md")
    items = golds(gold(5, 9), gold(60, 70), absent)
    assert classes(setup, NATIVE, items) == [("match_null_lines", 1), ("match_null_lines", 1), ("path_absent", 0)]
    for arm in PROJECTION_ARMS:
        assert classes(setup, arm, items) == [("match_overlap", 2), ("path_no_overlap", 2), ("path_absent", 0)]
        empty = golds(gold(3, 3, path="fixture/g00/empty.txt"), gold(3, 3, path="fixture/g00/bare.txt"))
        assert classes(setup, arm, empty) == [("match_null_lines", 1), ("match_null_lines", 1)]
    for arm in GRAPH_ARMS:
        assert classes(setup, arm, items) == [("match_null_lines", 3), ("match_null_lines", 3), ("path_absent", 0)]
    lined = [row for row in GRAPH_ROWS if row[3] is not None]
    monkeypatch.setattr(reach_sql, "sqlite_graph_rows", lambda route, pairs: lined)
    monkeypatch.setattr(reach_sql, "postgres_graph_rows", lambda route, pairs: lined)
    for arm in GRAPH_ARMS:
        # The unsourced row is identified by its prefixed graph path, as the direct-handoff adapter reads it.
        assert classes(setup, arm, golds(gold(8, 9), gold(20, 21))) == [("match_overlap", 2), ("path_no_overlap", 2)]
    assert classes(setup, FTS, items) == [("match_overlap", 2), ("path_no_overlap", 2), ("path_absent", 0)]
    assert classes(setup, FTS, golds(gold(9, 9, path="fixture/g00/empty.txt"))) == [("match_null_lines", 1)]
    # A location in an unselected binding, or outside the prefix, is never counted.
    feeds_gold = golds(gold(1, 1, binding=FEEDS))
    for arm in (NATIVE, *GRAPH_ARMS, *PROJECTION_ARMS):
        assert classes(setup, arm, feeds_gold) == [("path_absent", 0)]
        assert classes(setup, arm, golds(gold(1, 1), prefix="other/")) == [("path_absent", 0)]
    assert classes(setup, NATIVE, golds(gold(1, 1, path="other/x.md"), prefix="other/")) == [("match_null_lines", 1)]
    assert classes(setup, FTS, golds(gold(1, 1), prefix="fixture/g00")) == [("match_overlap", 2)]
    # Each adapter's own prefix rule: projection matches by ``startswith``, the others by path segments.
    loose = golds(gold(1, 1, path="fixtures/g00/notes.md"), prefix="fixture")
    assert classes(setup, PROJECTION_ARMS[0], loose) == [("match_overlap", 1)]
    for arm in (NATIVE, *GRAPH_ARMS, FTS):
        assert reachability._prefix(arm, "fixture")("fixtures/g00/notes.md") is False
        assert reachability._prefix(arm, "fixture")("fixture/g00/notes.md") is True
    assert reachability._prefix(FTS, "fixture/")("fixture") is True
    assert reachability._prefix(NATIVE, "fixture/")("fixture") is False
    assert reachability.reach(setup, NATIVE, golds()) == ()


@pytest.mark.parametrize("arm", W3_DEFAULT_ARMS)
@pytest.mark.parametrize("position", [0, 1])
def test_a_destination_that_changes_before_or_after_the_read_is_lookup_refused(monkeypatch: Any, arm: str,
                                                                               position: int) -> None:
    values = [f"d/{arm}/1", f"d/{arm}/1"]
    values[position] = "changed"
    setup = fake_setup(monkeypatch, {(arm, 1): values})
    assert classes(setup, arm, golds(gold(5, 9), gold())) == [("lookup_refused", 0), ("lookup_refused", 0)]


@pytest.mark.parametrize("arm", W3_DEFAULT_ARMS)
def test_a_failed_read_is_lookup_refused_for_every_gold(monkeypatch: Any, arm: str) -> None:
    setup = fake_setup(monkeypatch)

    def broken(*_: Any) -> Any:
        raise RuntimeError("generated read failure")

    for name in ("postgres_graph_rows", "sqlite_graph_rows", "fts_rows"):
        monkeypatch.setattr(reach_sql, name, broken)
    monkeypatch.setattr(NATIVE_VIEW, "path_to_binding", {})
    monkeypatch.setattr(PROJECTION, "projected_files", None)
    assert classes(setup, arm, golds(gold(5, 9), gold())) == [("lookup_refused", 0), ("lookup_refused", 0)]


PIN = ExpectedPublicationPin(
    accepted_run_id=7, generation=2, publication_bundle_id="bundle", snapshot_manifest_id="manifest",
    extraction_receipt_id="receipt", job_id="11111111-1111-1111-1111-111111111111", attempt=1)
_SQL_WORD = re.compile(r"\b(insert|update|delete|create|drop|alter|truncate|grant|copy|merge|call|do|vacuum|lock|"
                       r"set|nextval|setval|pg_sleep|dblink)\b", re.IGNORECASE)
# W2-RERUN-2A ruling (e): the blanket ``kind`` ban is replaced by each census's allowed columns. These RERUN-2
# censuses select no kind column, and the route censuses' allowed columns are checked in the route-reach unit test.
_BODY_COLUMNS = ("chunk_text", "normalized_text", "alias_tokens_text", "ranked_vector", "phrase_vector",
                 "display_name", "raw_observations", "payload", "content", "canonical_key", "evidence_key")


def _tables(sql: str) -> set[str]:
    return {name.removeprefix("public.") for name in re.findall(r"\b(?:FROM|JOIN)\s+([a-z_.]+)", sql)}


def test_the_census_sql_only_selects_locator_columns_from_the_named_tables() -> None:
    pairs = [(CORE, PATH), (COMPANION, "fixture/g00/it's.txt")]
    postgres = reach_sql.postgres_graph_sql("generated-repository", PIN, pairs)
    sqlite = reach_sql.sqlite_graph_sql(2)
    product = {"repositories", "runs", "graph_publication_authority"}
    ctes = {"matched_repo", "accepted_run", "node_runs", "gold", "census"}
    assert _tables(postgres) - ctes == reach_sql.GRAPH_TABLES | product
    assert _tables(sqlite) - ctes == reach_sql.GRAPH_TABLES
    assert _tables(reach_sql.FTS_SQL) == reach_sql.FTS_TABLES
    for sql in (postgres, sqlite, reach_sql.FTS_SQL):
        assert sql.lstrip().split(None, 1)[0].upper() in {"WITH", "SELECT"}
        assert _SQL_WORD.search(sql.replace("ON DELETE", "")) is None and ";" not in sql.rstrip(";")
        assert not any(column in sql for column in _BODY_COLUMNS)
    assert "acc.publication_job_id::text = '11111111-1111-1111-1111-111111111111'" in postgres
    assert "repo.repository_identity = 'generated-repository'" in postgres
    assert "r_latest" in postgres and "'it''s.txt'" not in postgres and "it''s.txt" in postgres
    assert f"'core/{PATH}'" in postgres
    for sql in (postgres, sqlite):
        # Evidence metadata leaves the store only as its two locator keys.
        uses = re.findall(r"metadata_json\s*(->>\s*'\w+'|,\s*'\$\.\w+')", sql)
        assert sql.count("metadata_json") == len(uses) and {re.sub(r"\W", "", use) for use in uses} <= {
            "binding_id", "source_relative_path"}
    with refused(reachability.INPUT):
        reach_sql.sqlite_graph_sql(0)
    with refused(reachability.INPUT):
        reach_sql.postgres_graph_sql("generated-repository", PIN, [])


def test_the_postgres_payload_refuses_without_the_accepted_and_expected_publication() -> None:
    rows = [{"binding_id": CORE, "source_relative_path": PATH, "path": "core/" + PATH, "start_line": 1,
             "end_line": 2}]
    good = {"has_accepted": True, "expected_publication_matches": True, "rows": rows}
    assert reach_sql.graph_payload_rows(good) == [(CORE, PATH, "core/" + PATH, 1, 2)]
    for broken in ({"has_accepted": False}, {"expected_publication_matches": False}, {"rows": None},
                   {"rows": ["x"]}, {"expected_publication_matches": None}):
        with refused(reach_sql.REFUSED):
            reach_sql.graph_payload_rows(good | broken)
    with refused(reach_sql.REFUSED):
        reach_sql.graph_payload_rows([good])


def test_a_pin_mismatch_reported_by_the_postgres_census_is_lookup_refused(monkeypatch: Any) -> None:
    setup = fake_setup(monkeypatch)
    stale = {"has_accepted": True, "expected_publication_matches": False, "rows": []}
    monkeypatch.setattr(reach_sql, "postgres_graph_rows", lambda route, pairs: reach_sql.graph_payload_rows(stale))
    assert classes(setup, "current_graph_baseline:postgresql", golds(gold())) == [("lookup_refused", 0)]


@pytest.fixture
def spies(monkeypatch: Any) -> Iterator[list[str]]:
    calls: list[str] = []
    for module, attribute, method in SPY_TARGETS:
        module_name = module.__name__
        owner: Any = module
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


def test_no_search_or_execute_entry_point_is_called_on_any_arm(monkeypatch: Any, spies: list[str]) -> None:
    setup = fake_setup(monkeypatch)
    for arm in W3_DEFAULT_ARMS:
        result = reachability.reach(setup, arm, golds(gold(5, 9), gold(1, 1, path="fixture/g00/absent.md")))
        assert len(result) == 2 and all(item.reach_class != "lookup_refused" for item in result)
    assert spies == []
