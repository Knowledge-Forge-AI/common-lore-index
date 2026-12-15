"""W2-RERUN-6 reach diagnosis on a generated rebuilt setup in one disposable PostgreSQL service and SQLite Local.

The live setup is built as ``w2_reachability.int.test.py`` builds it (the W2-BUILD-5 chain over the generated cohort
world, the W2-BUILD-3 projection and the W2-BUILD-6 setup), with its own ``w2_diag_*`` databases and one generated
markdown ``core`` file per candidate. On both graph arms ``diagnose`` reports an absent gold ``path_absent`` with an
absent file node, a markdown heading gold a returnable match under ``graph_navigation``, and a ``.txt`` gold
``not_returnable`` under ``graph_navigation`` while its file node is present. The CLI runs end to end with generated
approval records, refuses a wrong attempt digest and an unknown task, and leaves the work root unchanged. Over every
catalog task no search, lexical, execute, ``git grep`` or fenced-observation entry point is called; the one allowed
read is the store's ``node_locations`` on a positive gold's file key with ``evidence_role="all"``. Nothing here is
custody data.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import stat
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
from retrieval_evaluation_mixed_policy import MIXED_V1_ALIAS_BY_BINDING_ID, binding_id_for_alias
import retrieval_evaluation_mixed_store_route as mixed_store_route
import retrieval_evaluation_native as native_adapter
import retrieval_evaluation_reference as reference_adapter
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cohort as cohort
from retrieval_evaluation_w2_cohort_rows import GRAPH_ARMS
from retrieval_evaluation_w2_cohort_tasks import graph_file_key
import retrieval_evaluation_w2_custody_approvals as approvals
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_custody_main as custody_main
import retrieval_evaluation_w2_query_paths as query_paths
import retrieval_evaluation_w2_reach_diagnosis as diagnosis
import retrieval_evaluation_w2_reachability as reachability
import retrieval_evaluation_w2_route_sql as route_sql
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_setup as setup
import retrieval_evaluation_w2_view_probes as view_probes
from retrieval_supplement_primitives import canonical_bytes

CORE = binding_id_for_alias("core")


def notes(index: int) -> str:
    """A generated markdown file whose words are unique to its candidate (as in ``w2_reachability``)."""
    tag = f"cd{index}"
    return (f"# {tag}h0 {tag}h1\n\n{tag}w0 {tag}w1\n\n## {tag}h2 {tag}h3\n\n{tag}w2 {tag}w3\n{tag}w4 {tag}w5\n\n"
            f"## {tag}h4 {tag}h5\n\n{tag}w6 {tag}w7\n{tag}w8 {tag}w9\n")


# The W2-RERUN-2 spy list. Every entry raises when called, except the store-level ``node_locations`` reads (and the
# SQLite Local reader they call), which pass through and are recorded: ADR 0241 decision 4's file-node lookup.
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
PASS_THROUGH = {
    ("common_lore_index.server.investigation_read_store", "node_locations"),
    ("common_lore_index.server.sqlite_read_binding", "node_locations"),
    ("common_lore_index.storage.sqlite_local.node_location_queries", "node_locations"),
}


@pytest.fixture(scope="module")
def live(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SimpleNamespace]:
    patch = pytest.MonkeyPatch()
    root = tmp_path_factory.mktemp("w2r6").resolve()
    rows = cohort_rows()
    for index, row in enumerate(rows):
        row["source_records"].append(source("core", f"fixture/c{index:02d}/notes.md", 1, "distractor", notes(index)))
        row["source_records"].append(source("mailbox", f"fixture/c{index:02d}/mailbox.txt", 1, "distractor",
                                            words(f"dm{index}")))
    (root / "world").mkdir()
    world = CohortWorld(root / "world", rows)
    world.pin(patch)
    chained = cohort.chain(world.catalog_documents())
    documents = world.documents
    receipt = selection.project(documents["inventory"], documents["selection"],
                                expected_selection=sha(documents["selection"]), target=root / "sources")
    with temporary_postgres() as service:
        names = {key: f"w2_diag_{key}" for key in setup.DATABASE_KEYS}
        for name in names.values():
            service.create_database(name)
        try:
            postgres = setup.SetupPostgres(service.host, service.port, service.user, names,
                                           password=service.password, psql_command=service.psql_command)
            built = setup.build_setup(source_root=root / "sources", projection_receipt_raw=receipt,
                                      expected_projection_sha256=sha(receipt), work_root=root / "work",
                                      postgres=postgres)
            reopened = setup.open_setup(work_root=root / "work", psql_command=service.psql_command,
                                        destinations_raw=built.destinations_document(),
                                        setup_record_raw=built.setup_record())
            yield SimpleNamespace(root=root, chained=chained, setup=reopened, built=built, receipt=receipt,
                                  selection=documents["selection"], psql=service.psql_command)
        finally:
            for name in names.values():
                service.psql_scalar(f'DROP DATABASE IF EXISTS "{name}";')
            patch.undo()


def _navigation_task(live: SimpleNamespace) -> Any:
    """A generated catalog task whose graph routes both take ``graph_navigation``, else one rescoped to it."""
    for task in live.chained.tasks:
        if all(query_paths.query_path(live.setup, query_paths.route_descriptor(task, arm))
               == query_paths.GRAPH_NAVIGATION for arm in GRAPH_ARMS):
            return task
    task = live.chained.tasks[0]
    plan = {key: value for key, value in task.permitted_query_plan.items() if key != "workflow"}
    return replace(task, requested_mode="ranked_discovery", intended_match_surface="stored_metadata",
                   permitted_query_plan=plan)


def _gold_task(live: SimpleNamespace, *locators: EvaluationLocator) -> Any:
    task = _navigation_task(live)
    template = next(gold for gold in task.gold_targets if gold.relevance_grade > 0)
    golds = tuple(replace(template, locator=locator) for locator in locators)
    return replace(task, generation=1, gold_targets=golds, selected_bindings=("companion", "core"),
                   source_path_prefix=None)


def _notes(live: SimpleNamespace) -> str:
    view = live.setup.native_stores[1].view
    found = sorted(path for binding, path in view.path_to_binding.values()
                   if binding == CORE and path.endswith("/notes.md"))
    assert found
    return found[0]


def _text_gold(live: SimpleNamespace) -> EvaluationLocator:
    view = live.setup.native_stores[1].view
    found = sorted((binding, path) for binding, path in view.path_to_binding.values()
                   if binding == CORE and path.endswith(".txt"))
    assert found
    return EvaluationLocator(*found[0])


def _heading(live: SimpleNamespace, path: str) -> EvaluationLocator:
    rows = route_sql.graph_route_rows(live.setup.store_routes[GRAPH_ARMS[0], 1], [(CORE, path)])
    lines = sorted(row.start_line for row in rows if row.role == "direct" and type(row.start_line) is int
                   and row.start_line >= 1)
    assert lines
    return EvaluationLocator(CORE, path, lines[0], lines[0])


def test_graph_rows_distinguish_absent_not_returnable_and_returnable(live: SimpleNamespace) -> None:
    absent = EvaluationLocator(CORE, "fixture/absent/none.md", 1, 1)
    heading = _heading(live, _notes(live))
    text = _text_gold(live)
    task = _gold_task(live, absent, heading, text)
    rows = diagnosis.diagnose(live.setup, (task,), [task.task_id])
    assert [(row["arm"], row["gold_index"]) for row in rows] == [(arm, index) for arm in W3_DEFAULT_ARMS
                                                                 for index in range(3)]
    for arm in GRAPH_ARMS:
        graph = {row["gold_index"]: row for row in rows if row["arm"] == arm}
        assert all(row["query_path"] == query_paths.GRAPH_NAVIGATION for row in graph.values()), arm
        assert graph[0]["class"] == "path_absent" and graph[0]["file_node"] == "absent", (arm, graph[0])
        assert graph[0]["locations_at_path"] == 0, (arm, graph[0])
        assert graph[1]["class"] in reachability.REACHABLE and graph[1]["locations_at_path"] >= 1, (arm, graph[1])
        assert graph[1]["file_node"] in ("null_lines", "covering_span"), (arm, graph[1])
        assert graph[2]["class"] == "not_returnable" and graph[2]["locations_at_path"] >= 1, (arm, graph[2])
        assert graph[2]["file_node"] in ("null_lines", "covering_span", "other_lines"), (arm, graph[2])
    assert all("file_node" not in row for row in rows if row["arm"] not in GRAPH_ARMS)
    assert all(row["class"] in reachability.REACHABLE for row in rows
               if row["arm"] not in GRAPH_ARMS and row["gold_index"] == 2)


def _tree(root: Path) -> dict[str, tuple[int, str]]:
    found: dict[str, tuple[int, str]] = {}
    for directory, _, files in os.walk(root):
        for name in files:
            path = Path(directory) / name
            found[str(path.relative_to(root))] = (path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
    return found


def test_the_cli_writes_the_private_report_and_refuses_a_wrong_cohort_or_task(live: SimpleNamespace,
                                                                             monkeypatch: Any,
                                                                             capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(custody_io, "check_interpreter", lambda: None)
    monkeypatch.setenv("PGPASSWORD", os.environ.get("PGPASSWORD", ""))
    base = live.root / "cli"
    base.mkdir()
    catalog = live.chained.catalog
    documents = {"destinations": live.built.destinations_document(), "setup-record": live.built.setup_record(),
                 "catalog": catalog, "selection": live.selection, "projection": live.receipt}
    paths = {name: base / f"{name}.json" for name in documents}
    for name, raw in documents.items():
        paths[name].write_bytes(raw)
    approved = {"select": {"selection_sha256": sha(live.selection), "catalog_sha256": sha(catalog)},
                "setup": {"setup_record_sha256": sha(documents["setup-record"]),
                          "destinations_sha256": seal_inputs.destinations_sha256(live.built.destinations)},
                "witness": {"exposure_sha256": sha(b"generated exposure"),
                            "witness_evidence_sha256": sha(b"generated evidence")}}
    grants: list[str] = []
    for step, digests in approved.items():
        path = base / f"approval-{step}.json"
        path.write_bytes(canonical_bytes({"schema": approvals.APPROVAL_SCHEMA, "step": step, "approved": digests}))
        grants += ["--approval", str(path)]
    named = [task.task_id for task in live.chained.tasks
             if any(gold.relevance_grade > 0 for gold in task.gold_targets)][:2]
    psql = str(Path(live.psql).resolve())

    def argv(report: str, **override: str) -> list[str]:
        options = {**{name: str(path) for name, path in paths.items()}, "work-root": str(live.root / "work"),
                   "psql": psql, "report-output": str(base / report),
                   "attempt-selection-sha256": sha(live.selection), "attempt-catalog-sha256": sha(catalog),
                   "attempt-projection-receipt-sha256": sha(live.receipt), **override}
        result = ["diagnose", *grants]
        for name, value in options.items():
            result += [f"--{name}", value]
        return [*result, *(item for task in named for item in ("--task", task))]

    before = _tree(live.root / "work")
    capsys.readouterr()
    assert custody_main.main(argv("report.json")) == 0
    out, err = capsys.readouterr()
    assert err == "" and out.count("\n") == 1
    printed = json.loads(out)
    assert set(printed) == {"reach_diagnosis_sha256", "classes"} and set(printed["classes"]) == set(
        reachability.CLASSES)
    assert not any(task in out for task in named) and str(live.root) not in out
    raw = (base / "report.json").read_bytes()
    assert stat.S_IMODE(os.lstat(base / "report.json").st_mode) == 0o600 and printed["reach_diagnosis_sha256"] == sha(raw)
    report = json.loads(raw)
    assert report["schema"] == diagnosis.SCHEMA
    assert (report["selection_sha256"], report["catalog_sha256"], report["projection_receipt_sha256"]) == (
        sha(live.selection), sha(catalog), sha(live.receipt))
    assert report["destinations_sha256"] == seal_inputs.destinations_sha256(live.built.destinations)
    assert [row["task_id"] for row in report["rows"]] == sorted(
        (row["task_id"] for row in report["rows"]), key=[task.task_id for task in live.chained.tasks].index)
    assert {row["task_id"] for row in report["rows"]} == set(named)
    assert sum(printed["classes"].values()) == len(report["rows"])
    assert _tree(live.root / "work") == before
    for task in live.chained.tasks:
        texts = [task.question, *(gold.locator.source_relative_path for gold in task.gold_targets)]
        assert not any(text.encode() in raw for text in texts)

    for override, code in (({"attempt-catalog-sha256": sha(b"generated attempt-1 catalog")}, diagnosis.COHORT),
                           ({"attempt-selection-sha256": sha(b"generated attempt-1 selection")}, diagnosis.COHORT)):
        assert custody_main.main(argv("refused.json", **override)) == 2
        assert capsys.readouterr() == ("", f"retrieval_evaluation_w2_custody_main refused: {code}\n")
        assert not (base / "refused.json").exists()
    assert custody_main.main([*argv("refused.json"), "--task", "generated-unknown-task"]) == 2
    assert capsys.readouterr() == ("", f"retrieval_evaluation_w2_custody_main refused: {diagnosis.TASK}\n")


def _spy(calls: list[str], name: str, real: Callable[..., Any] | None, reads: list[Any]) -> Callable[..., Any]:
    def record(*args: Any, **kwargs: Any) -> Any:
        if real is None:
            calls.append(name)
            raise RuntimeError(f"search entry point called: {name}")
        reads.append((name, args, kwargs))
        return real(*args, **kwargs)
    return record


def test_diagnosis_over_every_catalog_task_calls_no_search(live: SimpleNamespace, monkeypatch: Any) -> None:
    calls: list[str] = []
    reads: list[Any] = []
    for module, attribute, method in SPY_TARGETS:
        module_name = module.__name__
        owner: Any = module
        if method is not None:
            owner, attribute = getattr(owner, attribute), method
        real = getattr(owner, attribute)
        assert callable(real)
        allowed = (module_name, attribute) in PASS_THROUGH
        monkeypatch.setattr(owner, attribute, _spy(calls, f"{module_name}.{attribute}", real if allowed else None,
                                                   reads))
    tasks = live.chained.tasks
    rows = diagnosis.diagnose(live.setup, tasks, [task.task_id for task in tasks])
    assert calls == [] and rows
    assert all(row["class"] != "lookup_refused" for row in rows)
    graph = [row for row in rows if row["arm"] in GRAPH_ARMS]
    # The catalog's golds have file nodes, so a blocked or failed read cannot pass as a diagnosis value.
    assert graph and all(row["file_node"] in ("null_lines", "covering_span", "other_lines") for row in graph)
    keys = {graph_file_key(MIXED_V1_ALIAS_BY_BINDING_ID[gold.locator.binding_id], gold.locator.source_relative_path)
            for task in tasks for gold in task.gold_targets if gold.relevance_grade > 0}
    queries = [args[-1] for name, args, _ in reads if not name.endswith("node_location_queries.node_locations")]
    assert len(queries) == len(graph)
    assert all(query.evidence_role == "all" and query.canonical_key in keys for query in queries)
