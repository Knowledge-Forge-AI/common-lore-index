"""W2-RERUN-1 cell probe on generated destinations in one disposable PostgreSQL service (ADR 0241).

The setup is built as in ``w2_view_witness.int.test.py`` from the generated cohort world over allocation v2 (ADR
0243), with generated distractor records: a ``feeds`` record under ``fixture/meta/`` on both slot-1 candidates
(generation 1, carried into generation 2), a ``feeds`` record under ``fixture/meta/feeds/`` on both slot-10
candidates (generation 2), and a ``companion`` record under ``fixture/meta/`` on both slot-5 candidates (generation
2). Both slot-4 candidates also gain a generation-1 ``companion`` Markdown note with one heading: navigation search
returns only ``direct`` evidence (Markdown pages and sections, Python symbols), so plain text files alone could never
give the graph ``navigation_search`` cells a hit. Slot 10 is the only metadata-substring slot under allocation v2.
Four catalogs run through the live adapters:

- the base catalog: 72 routes, 46 planned memberships, stable across runs, with nothing but enumerations in the rows;
- catalog N rescopes slot 10 to ``companion`` and ``feeds`` under ``fixture/meta/``. Its native scope holds the
  co-selected slot-5 candidate's captured-text file (``pinned_mismatch``);
- catalog M rescopes slot 10 to the same bindings under ``fixture/meta/feeds/``. Its native scope holds only
  extracted metadata (``pinned_match``);
- catalog E is catalog M with each non-direct task's query texts set to a token of a file in its scope. Its real
  requests run here only, and each real cell is taken from ``matched_quality`` itself over full generated grade rows.
  Every route whose real query returns a hit must give the nonce probe's cell, and every one of the 15 target cells
  must be reached by such a route. If this fails for any arm, W2-RERUN-1 stops and returns to design.

Nothing here is custody data.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
import json
from pathlib import PurePosixPath
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.retrieval.query_contracts import QueryEnvelope
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.retrieval_matched_fixture import generated_exposure
from common_lore_index_test_support.w2_cohort_world import CRITERIA_PATH, CohortWorld, cohort_rows
from common_lore_index_test_support.w2_council_intake_world import canon, sha, words
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, SECRET_MARKERS, source
import retrieval_evaluation_matched_binding as binding
import retrieval_evaluation_matched_grade as matched_grade
from retrieval_evaluation_grading import grade_task_execution
from retrieval_evaluation_scope import W3_DEFAULT_ARMS, source_path_matches_prefix
import retrieval_evaluation_w2_cell_probe as cell_probe
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_setup as setup
import retrieval_evaluation_w2_view_probes as probes

CRITERIA = CRITERIA_PATH.read_bytes()
ALLOCATION = ALLOCATION_PATH.read_bytes()
META = "fixture/meta/"
FEEDS = f"{META}feeds/"
NATIVE = "native_tools_baseline"
BODY = ("core", "companion")
RESCOPED = 9


def _rows() -> list[dict[str, Any]]:
    rows = cohort_rows()
    for index, row in enumerate(rows):
        if row["slot"] in (1, 10):
            prefix, generation = (META, 1) if row["slot"] == 1 else (FEEDS, 2)
            row["source_records"].append(source("feeds", f"{prefix}c{index:02d}-feeds.txt", generation,
                                                "distractor", words(f"cx{index}")))
        if row["slot"] == 4:
            row["source_records"].append(source("companion", f"fixture/c{index:02d}/notes.md", 1, "distractor",
                                                f"# NoteSection{index:02d}\n\nGenerated note cn{index}w0.\n"))
        if row["slot"] == 5:
            row["source_records"].append(source("companion", f"{META}c{index:02d}-extra.txt", 2, "distractor",
                                                words(f"cy{index}")))
    return rows


@pytest.fixture(scope="module")
def live(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SimpleNamespace]:
    patch = pytest.MonkeyPatch()
    root = tmp_path_factory.mktemp("w2r1").resolve()
    (root / "world").mkdir()
    world = CohortWorld(root / "world", _rows())
    world.pin(patch)
    chained = cohort.chain(world.catalog_documents())
    documents = world.documents
    sources = root / "sources"
    receipt = selection.project(documents["inventory"], documents["selection"],
                                expected_selection=sha(documents["selection"]), target=sources)
    with temporary_postgres() as service:
        names = {key: f"w2_cellprobe_{key}" for key in setup.DATABASE_KEYS}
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
            projected = setup.read_projected_sources(sources, receipt, expected_projection_sha256=sha(receipt))
            yield SimpleNamespace(chained=chained, setup=reopened, documents=projected,
                                  destinations=dict(reopened.destinations))
        finally:
            for name in names.values():
                service.psql_scalar(f'DROP DATABASE IF EXISTS "{name}";')
            patch.undo()


def _forged(live: SimpleNamespace, edit: Callable[[list[dict[str, Any]]], None]) -> bytes:
    catalog = json.loads(live.chained.catalog)
    edit(catalog["tasks"])
    return canon(catalog)


def _rescope(prefix: str) -> Callable[[list[dict[str, Any]]], None]:
    def edit(tasks: list[dict[str, Any]]) -> None:
        tasks[RESCOPED].update(selected_bindings=["companion", "feeds"], source_path_prefix=prefix)
    return edit


def _exposure(live: SimpleNamespace, catalog: bytes) -> bytes:
    return generated_exposure(binding._tasks(catalog), catalog, live.destinations, json.loads(ALLOCATION))


def _probe(live: SimpleNamespace, catalog: bytes) -> cell_probe.CellProbe:
    return cell_probe.probe_routes(setup=live.setup, catalog_raw=catalog, allocation_raw=ALLOCATION,
                                   criteria_raw=CRITERIA, exposure_raw=_exposure(live, catalog),
                                   documents=live.documents)


def _scope(live: SimpleNamespace, task: dict[str, Any]) -> list[tuple[str, str, bytes]]:
    return [(alias, path, raw) for (generation, alias, path), raw in sorted(live.documents.items())
            if generation == task["generation"] and alias in task["selected_bindings"]
            and source_path_matches_prefix(path, task["source_path_prefix"])]


def _rows_by_route(result: cell_probe.CellProbe) -> dict[tuple[str, str], dict[str, Any]]:
    return {(row["task_id"], row["arm"]): row for row in result.routes}


def test_the_base_catalog_probes_seventy_two_live_routes_stably(live: SimpleNamespace) -> None:
    result = _probe(live, live.chained.catalog)
    rows = result.routes
    assert len(rows) == 72 and sum(row["planned_floor"] is not None for row in rows) == 46
    direct = {task.task_id for task in live.chained.tasks if task.intended_match_surface == "direct_handoff"}
    assert all(row["probe"] == ("direct_locator" if row["task_id"] in direct else "nonce") for row in rows)
    assert all(tuple(row) == cell_probe.ROUTE_FIELDS and tuple(row["observed_cell"]) == binding.CELL_FIELDS
               and row["cell_status"] in cell_probe.CELL_STATUSES for row in rows)
    assert _probe(live, live.chained.catalog) == result
    raw = canon(list(rows))
    assert b"fixture/" not in raw and b"Generated" not in raw and b"w2cell" not in raw
    assert not any(marker.encode() in raw for marker in SECRET_MARKERS)
    statuses = {(row["task_id"], row["arm"]): row["cell_status"] for row in rows}
    # The base catalog scopes every metadata-substring task to the body bindings, so native scans captured text there.
    mismatched = {key for key, status in statuses.items() if status == "pinned_mismatch"}
    assert mismatched == {(live.chained.tasks[RESCOPED].task_id, NATIVE)}
    assert not any(status in ("not_completed", "unplanned_floor_hit") for status in statuses.values())


def test_a_co_selected_captured_text_file_moves_the_native_cell_and_a_metadata_scope_keeps_it(
        live: SimpleNamespace) -> None:
    wide, narrow = _forged(live, _rescope(META)), _forged(live, _rescope(FEEDS))
    tenth = binding._tasks(wide)[RESCOPED]
    assert (tenth.generation, tenth.comparability_stratum) == (2, "metadata")
    rows = _rows_by_route(_probe(live, wide))
    assert rows[tenth.task_id, NATIVE]["cell_status"] == "pinned_mismatch"
    assert rows[tenth.task_id, NATIVE]["observed_cell"]["match_surface"] == "captured_text"
    rows = _rows_by_route(_probe(live, narrow))
    assert rows[tenth.task_id, NATIVE]["cell_status"] == "pinned_match"
    assert rows[tenth.task_id, NATIVE]["observed_cell"]["match_surface"] == "stored_metadata"
    scoped = _scope(live, json.loads(wide)["tasks"][RESCOPED])
    bodies = [path for alias, path, _ in scoped if alias in BODY]
    feeds = sorted(path for alias, path, _ in scoped if alias == "feeds")
    # The one captured-text file is the slot-5 candidate's; the slot-1 and own slot-10 feeds records are metadata.
    assert len(bodies) == 1 and bodies[0] in (f"{META}c08-extra.txt", f"{META}c09-extra.txt")
    assert len(feeds) == 2 and feeds[0] in (f"{META}c00-feeds.txt", f"{META}c01-feeds.txt")
    assert feeds[1] in (f"{FEEDS}c18-feeds.txt", f"{FEEDS}c19-feeds.txt")
    narrowed = _scope(live, json.loads(narrow)["tasks"][RESCOPED])
    assert [(alias, path) for alias, path, _ in narrowed] == [("feeds", feeds[1])]


def _tokens(live: SimpleNamespace) -> Callable[[list[dict[str, Any]]], None]:
    """Catalog E: catalog M with each non-direct task's query texts taken from a file in its scope: a body token
    (or the file name in a metadata-only scope) for ``query`` and ``patterns``, and the file name (its path on a
    ranked-discovery task the heading of the Markdown note in its scope) for ``graph_query``."""
    def edit(tasks: list[dict[str, Any]]) -> None:
        _rescope(FEEDS)(tasks)
        for task in tasks:
            if task["intended_match_surface"] == "direct_handoff":
                continue
            scoped = _scope(live, task)
            bodies = [(path, raw) for alias, path, raw in scoped if alias in BODY]
            path, raw = bodies[0] if bodies else scoped[0][1:]
            name = PurePosixPath(path).name
            token = probes.first_token(raw) if bodies else name
            plan = task["permitted_query_plan"]
            plan["query"] = token
            if "patterns" in plan:
                plan["patterns"] = [token] * len(plan["patterns"])
            if "graph_query" in plan:
                notes = [raw for _, note, raw in scoped if note.endswith(".md")]
                # Navigation search locates only direct evidence, here the note's page and section.
                plan["graph_query"] = probes.first_token(notes[0]) if task["requested_mode"] == "ranked_discovery" \
                    else name
    return edit


def _real_cells(live: SimpleNamespace, catalog: bytes, monkeypatch: pytest.MonkeyPatch) -> tuple[
        dict[tuple[str, str], dict[str, Any]], dict[tuple[str, str], int]]:
    """Run the real requests and take each route's cell from ``matched_quality`` over full generated grade rows."""
    tasks = binding._tasks(catalog)
    keys, floors, members = binding._allocation(ALLOCATION, json.loads(CRITERIA), sha(CRITERIA), tasks)
    safety, routes = binding._exposure(_exposure(live, catalog), tasks, {
        "catalog_sha256": sha(catalog), "mapping_sha256": sha(canon(binding._EXPOSURES))},
        live.destinations, keys, members)
    study = binding.MatchedStudy(b"", tasks, sha(b"generated schedule"), live.destinations, {}, keys, floors,
                                 members, safety, routes)
    by_id = {task.task_id: task for task in tasks}
    journal: list[bytes] = [b"{}"]
    grades: list[dict[str, Any]] = []
    hits: dict[tuple[str, str], int] = {}
    for (task_id, arm), request in cell_probe.route_requests(tasks, live.destinations).items():
        state, envelope = probes._execute(live.setup, request)
        hits[task_id, arm] = len(envelope.hits)
        wire = envelope.to_dict()
        graded = grade_task_execution(by_id[task_id], execution_state=state,
                                      envelope=QueryEnvelope.from_mapping(wire)).to_dict()
        for repetition in (1, 2, 3):
            journal += [canon({"task_id": task_id, "arm_id": arm, "generation": request.generation,
                               "repetition": repetition, "destination_sha256": request.destination_sha256,
                               "envelope": wire, "outcome_sha256": sha(canon(wire))}), b"{}"]
            grades.append({"slot_ordinal": len(grades), "arm_id": arm, "generation": request.generation,
                           "repetition": repetition, "elapsed_ns": 1} | graded)
    recorded: dict[tuple[str, str], list[dict[str, Any]]] = {}
    real = matched_grade.upgrade_slot_to_v2

    def recording(slot: Any, task: Any, **options: Any) -> dict[str, Any]:
        upgraded = real(slot, task, **options)
        recorded.setdefault((task.task_id, options["arm_id"]), []).append(
            {field: upgraded[field] for field in binding.CELL_FIELDS})
        return upgraded

    monkeypatch.setattr(matched_grade, "upgrade_slot_to_v2", recording)
    matched_grade.matched_quality(study, b"\n".join(journal[:-1]), grades)
    assert len(recorded) == 72 and all(len(cells) == 3 and cells[0] == cells[1] == cells[2]
                                       for cells in recorded.values())
    return {route: cells[0] for route, cells in recorded.items()}, hits


def test_the_nonce_probe_cell_equals_the_real_query_cell_on_every_arm(live: SimpleNamespace,
                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    catalog = _forged(live, _tokens(live))
    real, hits = _real_cells(live, catalog, monkeypatch)
    probed = _rows_by_route(_probe(live, catalog))
    tasks = binding._tasks(catalog)
    keys, _, members = binding._allocation(ALLOCATION, json.loads(CRITERIA), sha(CRITERIA), tasks)
    compared = [route for route in probed if hits[route] > 0]
    differing = sorted(route for route in compared
                       if binding.cell_key(real[route]) != binding.cell_key(probed[route]["observed_cell"]))
    assert differing == [], "equivalence failed: W2-RERUN-1 stops and returns to design"
    reached = {members[route] for route in compared
               if route in members and keys.get(binding.cell_key(real[route])) == members[route]}
    missing = {floor: sorted((route[0], hits[route], keys.get(binding.cell_key(real[route])))
                             for route, identifier in members.items() if identifier == floor)
               for floor in set(keys.values()) - reached}
    assert reached == set(keys.values()), missing
    assert {route[1] for route in compared} == set(W3_DEFAULT_ARMS)
