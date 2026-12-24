"""W2-RERUN-2 gold reachability on generated destinations in one disposable PostgreSQL service and SQLite Local.

The live setup is built as ``w2_view_witness.int.test.py`` builds it: the W2-BUILD-5 chain over the generated cohort
world, the W2-BUILD-3 projection and the W2-BUILD-6 setup with its 12 destinations. Every candidate also carries one
generated markdown ``core`` file, so the graph holds heading nodes with line-bearing evidence at that path. The
census then runs on all six arms: the generated catalog's golds are reachable, an absent path is ``path_absent``,
a heading node's location is counted, partial overlaps and spans past the end classify as the grader would, scope
filters drop unselected bindings and prefixes, publication-pin mismatches are ``lookup_refused``, and no search or
execute entry point is called. Nothing here is custody data.

W2-RERUN-2A adds route returnability on the same live setup: a generated ``.txt`` gold, which graph navigation can
never return, is ``not_returnable`` on both graph arms' navigation path and returnable on every body arm; a
markdown heading is returnable on navigation (with and without the single-binding admission) and on direct handoff;
the observation path is classified from the raw-observation census; and ``query_path`` plus ``reach_route`` over
every catalog route call no search or execute entry point.

W2-RERUN-4 checks the feasibility step's caller on the same routes: ``cell_feasibility.route_gold`` records the
query path and classes that ``query_path`` and ``reach_route`` give directly (prompter ruling 1), still without a
search call.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

import common_lore_index.ops.lexical_service as lexical_service
import common_lore_index.retrieval.projection_query as projection_query
from common_lore_index.retrieval.query_contracts import EvaluationLocator
import common_lore_index.server.investigation_read_store as investigation_read_store
import common_lore_index.server.sqlite_read_binding as sqlite_read_binding
import common_lore_index.storage.sqlite_local.navigation_queries as navigation_queries
import common_lore_index.storage.sqlite_local.node_location_queries as node_location_queries
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.w2_cohort_world import CohortWorld, cohort_rows
from common_lore_index_test_support.w2_council_intake_world import sha, words
from common_lore_index_test_support.w2_selection_world import source
import retrieval_evaluation_correspondence_graph_scope as graph_scope
import retrieval_evaluation_fts as fts_adapter
import retrieval_evaluation_git_grep as git_grep
from retrieval_evaluation_mixed_policy import binding_id_for_alias
import retrieval_evaluation_mixed_store_route as mixed_store_route
import retrieval_evaluation_native as native_adapter
import retrieval_evaluation_reference as reference_adapter
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cell_feasibility as feasibility
import retrieval_evaluation_w2_cohort as cohort
from retrieval_evaluation_w2_cohort_rows import FTS, GRAPH_ARMS, NATIVE, PROJECTION_ARMS
import retrieval_evaluation_w2_query_paths as query_paths
import retrieval_evaluation_w2_reach_sql as reach_sql
import retrieval_evaluation_w2_reachability as reachability
from retrieval_evaluation_w2_reachability import GoldLocatorSet
import retrieval_evaluation_w2_route_reach as route_reach
import retrieval_evaluation_w2_route_sql as route_sql
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_setup as setup
import retrieval_evaluation_w2_view_probes as view_probes

CORE, COMPANION = binding_id_for_alias("core"), binding_id_for_alias("companion")
NOTES_LINES = 14


def notes(index: int) -> str:
    """A generated markdown file of ``NOTES_LINES`` lines whose every word is unique to its candidate, so the
    candidates' internal pairs stay distinct."""
    tag = f"cn{index}"
    return (f"# {tag}h0 {tag}h1\n\n{tag}w0 {tag}w1\n\n## {tag}h2 {tag}h3\n\n{tag}w2 {tag}w3\n{tag}w4 {tag}w5\n\n"
            f"## {tag}h4 {tag}h5\n\n{tag}w6 {tag}w7\n{tag}w8 {tag}w9\n{tag}w10 {tag}w11\n")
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
    (view_probes, "_execute", None),
    (native_adapter, "execute_native_baseline_task", None),
    (native_adapter, "execute_native_baseline_task_with_breakdown", None),
    (native_adapter, "run_git_grep_process", None),
    (git_grep, "run_git_grep_process", None),
    (graph_scope, "query_fenced_current_observations", None),
)


@pytest.fixture(scope="module")
def live(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SimpleNamespace]:
    patch = pytest.MonkeyPatch()
    root = tmp_path_factory.mktemp("w2r2").resolve()
    rows = cohort_rows()
    for index, row in enumerate(rows):
        row["source_records"].append(source("core", f"fixture/c{index:02d}/notes.md", 1, "distractor",
                                            notes(index)))
        row["source_records"].append(source("mailbox", f"fixture/c{index:02d}/mailbox.txt", 1, "distractor",
                                            words(f"cm{index}")))
    (root / "world").mkdir()
    world = CohortWorld(root / "world", rows)
    world.pin(patch)
    chained = cohort.chain(world.catalog_documents())
    documents = world.documents
    sources = root / "sources"
    receipt = selection.project(documents["inventory"], documents["selection"],
                                expected_selection=sha(documents["selection"]), target=sources)
    with temporary_postgres() as service:
        names = {key: f"w2_reach_{key}" for key in setup.DATABASE_KEYS}
        for name in names.values():
            service.create_database(name)
        try:
            postgres = setup.SetupPostgres(service.host, service.port, service.user, names,
                                           password=service.password, psql_command=service.psql_command)
            built = setup.build_setup(source_root=sources, projection_receipt_raw=receipt,
                                      expected_projection_sha256=sha(receipt), work_root=root / "work",
                                      postgres=postgres)
            reopened = setup.open_setup(work_root=root / "work", psql_command=service.psql_command,
                                        destinations_raw=built.destinations_document(),
                                        setup_record_raw=built.setup_record())
            yield SimpleNamespace(chained=chained, setup=reopened)
        finally:
            for name in names.values():
                service.psql_scalar(f'DROP DATABASE IF EXISTS "{name}";')
            patch.undo()


def _notes(live: SimpleNamespace, generation: int = 1) -> str:
    """A generated notes path that the generation's projected tree holds."""
    view = live.setup.native_stores[generation].view
    found = sorted(path for binding, path in view.path_to_binding.values()
                   if binding == CORE and path.endswith("/notes.md"))
    assert found
    return found[0]


def _set(*golds: EvaluationLocator, generation: int = 1, bindings: tuple[str, ...] = ("core", "companion"),
         prefix: str | None = None) -> GoldLocatorSet:
    return GoldLocatorSet("generated-reach", generation, bindings, prefix, tuple(golds))


def _classes(live: SimpleNamespace, arm: str, golds: GoldLocatorSet) -> list[str]:
    return [item.reach_class for item in reachability.reach(live.setup, arm, golds)]


def _graph_rows(live: SimpleNamespace, arm: str, pairs: list[tuple[str, str]], generation: int = 1) -> list[Any]:
    route = live.setup.store_routes[arm, generation]
    read = reach_sql.sqlite_graph_rows if route.pin.backend == "sqlite" else reach_sql.postgres_graph_rows
    return read(route, pairs)


def test_the_generated_catalog_golds_are_reachable_on_every_arm(live: SimpleNamespace) -> None:
    seen = 0
    for task in live.chained.tasks:
        golds = reachability.gold_locator_set(task)
        for arm in W3_DEFAULT_ARMS:
            result = reachability.reach(live.setup, arm, golds)
            assert len(result) == len(golds.golds)
            assert all(item.reach_class in reachability.REACHABLE and item.locations_at_path >= 1
                       for item in result), (task.task_id, arm, result)
            seen += len(result)
    assert seen > 0


def test_an_absent_path_is_path_absent_on_every_arm(live: SimpleNamespace) -> None:
    absent = _set(EvaluationLocator(CORE, "fixture/absent/none.md", 1, 1), EvaluationLocator(COMPANION, "nowhere.txt"))
    for arm in W3_DEFAULT_ARMS:
        assert _classes(live, arm, absent) == ["path_absent", "path_absent"], arm


def test_graph_node_locations_at_the_path_are_counted_beyond_the_file_node(live: SimpleNamespace) -> None:
    path = _notes(live)
    for arm in GRAPH_ARMS:
        rows = _graph_rows(live, arm, [(CORE, path)])
        lined = [row for row in rows if isinstance(row[3], int) and row[3] >= 1]
        assert any(row[3] is None for row in rows) and lined, (arm, rows)
        # Every counted location carries its evidence source fields, so the prefixed-path fallback adds nothing here.
        assert all(row[0] == CORE and row[1] == path for row in rows), (arm, rows)
        nodes = [EvaluationLocator(CORE, path, row[3], row[4]) for row in lined]
        low, high = min(row[3] for row in lined), max(row[4] or row[3] for row in lined)
        inside = EvaluationLocator(CORE, path, high, high + 3)
        assert reachability.classify(nodes, inside).reach_class == "match_overlap"
        assert reachability.classify(nodes, EvaluationLocator(CORE, path, high + 50, high + 60)).reach_class \
            == "path_no_overlap"
        whole = reachability.reach(live.setup, arm, _set(inside, EvaluationLocator(CORE, path)))
        assert [item.reach_class for item in whole] == ["match_null_lines", "match_null_lines"]
        assert whole[0].locations_at_path == len(rows) >= 2 and low >= 1


def test_body_arms_report_partial_overlap_spans_past_the_end_and_whole_files(live: SimpleNamespace) -> None:
    path = _notes(live)
    partial = EvaluationLocator(CORE, path, NOTES_LINES - 1, NOTES_LINES + 5)
    past = EvaluationLocator(CORE, path, NOTES_LINES + 10, NOTES_LINES + 20)
    whole = EvaluationLocator(CORE, path)
    for arm in (*PROJECTION_ARMS, FTS):
        assert _classes(live, arm, _set(partial, past, whole)) == ["match_overlap", "path_no_overlap",
                                                                  "match_null_lines"], arm
    assert _classes(live, NATIVE, _set(partial, past, whole)) == ["match_null_lines"] * 3


def test_locations_outside_the_selected_bindings_or_prefix_are_not_counted(live: SimpleNamespace) -> None:
    path = _notes(live)
    gold = EvaluationLocator(CORE, path, 1, 1)
    for arm in W3_DEFAULT_ARMS:
        assert _classes(live, arm, _set(gold)) != ["path_absent"], arm
        assert _classes(live, arm, _set(gold, bindings=("companion",))) == ["path_absent"], arm
        assert _classes(live, arm, _set(gold, prefix="elsewhere/")) == ["path_absent"], arm
        top = path.split("/", 1)[0]
        assert _classes(live, arm, _set(gold, prefix=f"{top}/")) != ["path_absent"], arm


def test_a_changed_destination_or_a_forged_publication_pin_is_lookup_refused(live: SimpleNamespace,
                                                                            monkeypatch: Any) -> None:
    gold = EvaluationLocator(CORE, _notes(live), 1, 1)
    for arm in W3_DEFAULT_ARMS:
        destinations = dict(live.setup.destinations)
        destinations[arm, 1] = sha(b"generated-other-destination")
        changed = replace(live.setup, destinations=destinations)
        assert _classes(live, arm, _set(gold)) != ["lookup_refused"]
        assert [item.reach_class for item in reachability.reach(changed, arm, _set(gold, gold))] == [
            "lookup_refused", "lookup_refused"], arm
    real = reach_sql._graph_read_pin

    def forged(*args: Any) -> Any:
        pin = real(*args)
        assert pin is not None
        return replace(pin, attempt=pin.attempt + 1)

    monkeypatch.setattr(reach_sql, "_graph_read_pin", forged)
    for arm in GRAPH_ARMS:
        with pytest.raises(Exception):
            _graph_rows(live, arm, [(CORE, gold.source_relative_path)])
        result = reachability.reach(live.setup, arm, _set(gold))
        assert [(item.reach_class, item.locations_at_path) for item in result] == [("lookup_refused", 0)], arm


def _spy(calls: list[str], name: str) -> Callable[..., Any]:
    def record(*_: Any, **__: Any) -> Any:
        calls.append(name)
        raise RuntimeError(f"search entry point called: {name}")
    return record


def test_no_search_or_execute_entry_point_is_called_on_the_live_stores(live: SimpleNamespace,
                                                                       monkeypatch: Any) -> None:
    calls: list[str] = []
    for module, attribute, method in SPY_TARGETS:
        module_name = module.__name__
        owner: Any = module
        if method is not None:
            owner, attribute = getattr(owner, attribute), method
        assert callable(getattr(owner, attribute))
        monkeypatch.setattr(owner, attribute, _spy(calls, f"{module_name}.{attribute}"))
    path = _notes(live)
    for generation in (1, 2):
        for arm in W3_DEFAULT_ARMS:
            golds = _set(EvaluationLocator(CORE, _notes(live, generation), 2, 3), generation=generation)
            assert all(item.reach_class != "lookup_refused"
                       for item in reachability.reach(live.setup, arm, golds)), (arm, generation, path)
    assert calls == []


def _routes(live: SimpleNamespace, arm: str, path: str, golds: GoldLocatorSet) -> list[str]:
    return [item.reach_class for item in route_reach.reach_route(live.setup, arm, path, golds)]


def _text_gold(live: SimpleNamespace) -> GoldLocatorSet:
    """A generated catalog gold on a ``.txt`` body file in a body binding, with its task's scope."""
    for task in live.chained.tasks:
        golds = reachability.gold_locator_set(task)
        for gold in golds.golds:
            if gold.source_relative_path.endswith(".txt") and gold.binding_id in {CORE, COMPANION}:
                return replace(golds, golds=(gold,))
    raise AssertionError("the generated catalog holds no .txt body gold")


def test_a_text_gold_is_not_returnable_on_graph_navigation_and_returnable_on_body_arms(live: SimpleNamespace) -> None:
    golds = _text_gold(live)
    for arm in GRAPH_ARMS:
        # Represented in the graph's exposure, but navigation returns only direct (Python or Markdown) evidence.
        assert _classes(live, arm, golds) == [reachability.reach(live.setup, arm, golds)[0].reach_class]
        assert _classes(live, arm, golds)[0] in reachability.REACHABLE, arm
        assert _routes(live, arm, query_paths.GRAPH_NAVIGATION, golds) == ["not_returnable"], arm
        assert _routes(live, arm, query_paths.GRAPH_HANDOFF, golds) == ["not_returnable"], arm
        assert _routes(live, arm, query_paths.NOT_APPLICABLE, golds) == ["not_returnable"], arm
    for arm, path in ((NATIVE, query_paths.NATIVE_GREP), (NATIVE, query_paths.NATIVE_HANDOFF), (FTS, query_paths.FTS_LEXICAL),
                      *((arm, query_paths.PROJECTION_LITERAL) for arm in PROJECTION_ARMS)):
        assert _routes(live, arm, path, golds)[0] in reachability.REACHABLE, (arm, path)


def test_a_markdown_heading_is_returnable_on_navigation_and_on_direct_handoff(live: SimpleNamespace) -> None:
    path = _notes(live)
    for arm in GRAPH_ARMS:
        rows = route_sql.graph_route_rows(live.setup.store_routes[arm, 1], [(CORE, path)])
        headings = [row for row in rows if row.role == "direct" and isinstance(row.start_line, int)
                    and row.start_line >= 1]
        assert headings, (arm, rows)
        low = min(row.start_line for row in headings if isinstance(row.start_line, int))
        gold = EvaluationLocator(CORE, path, low, low)
        for bindings in (("core", "companion"), ("core",)):
            golds = _set(gold, bindings=bindings)
            # The page node's direct evidence has null lines, so the match may be either reachable class.
            for path_kind in (query_paths.GRAPH_NAVIGATION, query_paths.GRAPH_HANDOFF):
                assert _routes(live, arm, path_kind, golds)[0] in reachability.REACHABLE, (arm, bindings, path_kind)
        # The census returns locator, role and identity columns only.
        assert all(set(row.metadata) <= set(route_sql.METADATA_KEYS) for row in rows)


def test_the_observation_path_is_classified_from_the_raw_observation_census(live: SimpleNamespace) -> None:
    path = _notes(live)
    for arm in GRAPH_ARMS:
        vector, rows = route_sql.observation_rows(live.setup.store_routes[arm, 1], [(CORE, path)])
        assert vector and rows, arm
        assert all(isinstance(row.metadata, dict) and set(row.metadata) <= set(route_sql.OBSERVATION_KEYS)
                   for row in rows), arm
        golds = _set(EvaluationLocator(CORE, path))
        assert _routes(live, arm, query_paths.GRAPH_OBSERVATIONS, golds)[0] in reachability.REACHABLE, arm


def test_route_returnability_over_every_catalog_route_calls_no_search(live: SimpleNamespace,
                                                                      monkeypatch: Any) -> None:
    calls: list[str] = []
    for module, attribute, method in SPY_TARGETS:
        module_name = module.__name__
        owner: Any = module
        if method is not None:
            owner, attribute = getattr(owner, attribute), method
        monkeypatch.setattr(owner, attribute, _spy(calls, f"{module_name}.{attribute}"))
    seen: set[tuple[str, str]] = set()
    for task in live.chained.tasks:
        golds = reachability.gold_locator_set(task)
        for arm in W3_DEFAULT_ARMS:
            path = query_paths.query_path(live.setup, query_paths.route_descriptor(task, arm))
            result = route_reach.reach_route(live.setup, arm, path, golds)
            assert len(result) == len(golds.golds) and all(item.reach_class != "lookup_refused" for item in result)
            seen.add((arm, path))
            classes = [item.reach_class for item in result]
            unreachable = sum(item not in reachability.REACHABLE for item in classes)
            assert feasibility.route_gold(live.setup, task, arm, planned=True) == (classes, 0, path)
            assert feasibility.route_gold(live.setup, task, arm, planned=False) == (None, unreachable, path)
    assert calls == [] and {arm for arm, _ in seen} == set(W3_DEFAULT_ARMS)
