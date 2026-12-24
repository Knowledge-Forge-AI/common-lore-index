"""W2-RERUN-6 custodian reach diagnosis, without a database.

The catalog is the generated ``CohortWorld`` catalog. ``query_path``, ``reach_route`` and the file-node read are
stubbed, so the rows, the ``file_node`` classification, the cohort and task refusals, the approval gate and the
bounded CLI output are proven here; the live reads are proven by ``w2_reach_diagnosis.int.test.py``. Every input is
generated.
"""

from __future__ import annotations

from itertools import product
import json
import os
from pathlib import Path
import stat
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.retrieval.query_contracts import EvaluationLocator
from common_lore_index_test_support.w2_cohort_world import CohortWorld
from common_lore_index_test_support.w2_council_intake_world import refused, sha
from common_lore_index_test_support.w2_selection_world import SECRET_MARKERS
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cohort as cohort
from retrieval_evaluation_w2_cohort_rows import GRAPH_ARMS
import retrieval_evaluation_w2_custody_approvals as approvals
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_custody_main as custody_main
import retrieval_evaluation_w2_query_paths as query_paths
import retrieval_evaluation_w2_reach_diagnosis as diagnosis
import retrieval_evaluation_w2_reachability as reachability
from retrieval_evaluation_w2_reachability import CLASSES, Reach
import retrieval_evaluation_w2_route_reach as route_reach
import retrieval_evaluation_w2_setup as setup
from retrieval_supplement_primitives import SupplementError, canonical_bytes

CORE = binding_id_for_alias("core")
GOLD = EvaluationLocator(CORE, "generated/gold.md", 4, 6)
GRAPH = GRAPH_ARMS[0]
NO_SETUP: Any = object()  # the live reads are stubbed, so no setup is opened


@pytest.fixture
def world(tmp_path: Path, monkeypatch: Any) -> SimpleNamespace:
    (tmp_path / "world").mkdir()
    built = CohortWorld(tmp_path.resolve() / "world")
    built.pin(monkeypatch)
    chained = cohort.chain(built.catalog_documents())
    return SimpleNamespace(tasks=chained.tasks, catalog=chained.catalog, selection=built.documents["selection"],
                           projection=built.documents["projection"])


def _positive(task: Any) -> int:
    return sum(gold.relevance_grade > 0 for gold in task.gold_targets)


def _with_golds(world: SimpleNamespace) -> list[Any]:
    return [task for task in world.tasks if _positive(task)]


def _location(binding: str, path: str, start: int | None, end: int | None) -> dict[str, Any]:
    return {"source": {"binding_id": binding, "source_relative_path": path}, "path": "", "start_line": start,
            "end_line": end}


def _ok(*locations: dict[str, Any], has_more: bool = False) -> dict[str, Any]:
    return {"status": "ok", "locations": list(locations), "has_more": has_more}


def test_file_node_class_takes_the_first_value_that_applies() -> None:
    at = (CORE, GOLD.source_relative_path)
    assert diagnosis.file_node_class({"status": "unavailable", "reason": "node_not_found", "locations": []},
                                     GOLD) == "absent"
    assert diagnosis.file_node_class(_ok(_location(*at, 3, 9), _location(*at, None, None)), GOLD) == "null_lines"
    assert diagnosis.file_node_class(_ok(_location(*at, 5, 9), _location(*at, 4, 6)), GOLD) == "covering_span"
    assert diagnosis.file_node_class(_ok(_location(*at, 5, 9)), GOLD) == "other_lines"
    assert diagnosis.file_node_class(_ok(_location(*at, 1, 2)), EvaluationLocator(CORE, at[1])) == "other_lines"
    assert diagnosis.file_node_class(_ok(_location(*at, 4, None)), GOLD) == "other_lines"
    # A location at another binding or path does not count.
    other = binding_id_for_alias("companion")
    assert diagnosis.file_node_class(_ok(_location(other, at[1], None, None), _location(CORE, "else.md", 4, 6)),
                                     GOLD) == "absent"
    assert diagnosis.file_node_class(_ok(), GOLD) == "absent"
    # Prefixed graph paths are read as the graph adapter reads them.
    prefixed = {"source": {}, "path": f"core/{at[1]}", "start_line": 1, "end_line": 9}
    assert diagnosis.file_node_class(_ok(prefixed), GOLD) == "covering_span"


def test_an_incomplete_result_is_refused_unless_a_cover_was_found() -> None:
    at = (CORE, GOLD.source_relative_path)
    assert diagnosis.file_node_class(_ok(_location(*at, 5, 9), has_more=True), GOLD) == "refused"
    assert diagnosis.file_node_class(_ok(has_more=True), GOLD) == "refused"
    assert diagnosis.file_node_class(_ok(_location(*at, 1, 9), has_more=True), GOLD) == "covering_span"
    assert diagnosis.file_node_class(_ok(_location(*at, None, None), has_more=True), GOLD) == "null_lines"


@pytest.mark.parametrize("result", [
    None, [], {"status": "unavailable", "reason": "publication_mismatch", "locations": []},
    {"status": "ok", "locations": None, "has_more": False}, {"status": "ok", "locations": []},
    {"status": "ok", "locations": [], "has_more": None}, {"status": "refused", "locations": [], "has_more": False},
])
def test_any_other_status_or_a_malformed_result_is_refused(result: object) -> None:
    assert diagnosis.file_node_class(result, GOLD) == "refused"


def test_the_file_node_read_is_refused_on_a_failure_or_a_destination_change(monkeypatch: Any) -> None:
    calls: list[tuple[str, int, str]] = []
    live = {"value": "sha256:" + "a" * 64}
    fake: Any = SimpleNamespace(destinations={(GRAPH, 1): "sha256:" + "a" * 64})

    def node_locations(_setup: Any, arm: str, generation: int, key: str) -> dict[str, Any]:
        calls.append((arm, generation, key))
        return _ok(_location(CORE, GOLD.source_relative_path, None, None))

    monkeypatch.setattr(diagnosis, "_node_locations", node_locations)
    monkeypatch.setattr(reachability, "_live", lambda *_: (live["value"], None))
    assert diagnosis.file_node(fake, GRAPH, 1, GOLD) == "null_lines"
    assert calls == [(GRAPH, 1, diagnosis.graph_file_key("core", GOLD.source_relative_path))]
    live["value"] = "sha256:" + "b" * 64
    assert diagnosis.file_node(fake, GRAPH, 1, GOLD) == "refused"
    live["value"] = "sha256:" + "a" * 64
    assert diagnosis.file_node(fake, GRAPH, 2, GOLD) == "refused"
    calls.clear()
    assert diagnosis.file_node(fake, GRAPH, 1, EvaluationLocator("binding:unknown", "x.md", 1, 1)) == "refused"
    assert diagnosis.file_node(fake, GRAPH, 1, EvaluationLocator(CORE, "a/../b.md", 1, 1)) == "refused"
    assert calls == []

    def raising(*_: Any) -> Any:
        raise RuntimeError("generated store failure")

    monkeypatch.setattr(diagnosis, "_node_locations", raising)
    assert diagnosis.file_node(fake, GRAPH, 1, GOLD) == "refused"
    changes = iter(["sha256:" + "a" * 64, "sha256:" + "c" * 64])
    monkeypatch.setattr(diagnosis, "_node_locations", node_locations)
    monkeypatch.setattr(reachability, "_live", lambda *_: (next(changes), None))
    assert diagnosis.file_node(fake, GRAPH, 1, GOLD) == "refused"


def _stub(monkeypatch: Any, classes: dict[str, str] | None = None) -> list[tuple[str, str, str]]:
    """``query_path`` returns a path per arm, ``reach_route`` a class per arm, ``file_node`` a fixed value."""
    seen: list[tuple[str, str, str]] = []

    def path(_setup: Any, route: query_paths.RouteDescriptor) -> str:
        return query_paths.PATHS_BY_ARM[route.arm][0]

    def reach(_setup: Any, arm: str, query_path: str, golds: Any) -> tuple[Reach, ...]:
        seen.append((golds.task_id, arm, query_path))
        return tuple(Reach((classes or {}).get(arm, "match_overlap"), index + 1) for index in range(len(golds.golds)))

    monkeypatch.setattr(query_paths, "query_path", path)
    monkeypatch.setattr(route_reach, "reach_route", reach)
    monkeypatch.setattr(diagnosis, "file_node", lambda _setup, arm, generation, gold: f"node:{arm}:{generation}")
    return seen


def test_rows_follow_catalog_arm_and_gold_order_with_file_node_on_graph_arms_only(world: SimpleNamespace,
                                                                                  monkeypatch: Any) -> None:
    seen = _stub(monkeypatch)
    tasks = _with_golds(world)
    named = [tasks[1].task_id, tasks[0].task_id]
    rows = diagnosis.diagnose(NO_SETUP, world.tasks, named)
    expected = [(task.task_id, arm, index) for task in tasks[:2] for arm in W3_DEFAULT_ARMS
                for index in range(_positive(task))]
    assert [(row["task_id"], row["arm"], row["gold_index"]) for row in rows] == expected
    for row in rows:
        task = next(task for task in tasks if task.task_id == row["task_id"])
        keys = (*diagnosis.ROW_FIELDS, "file_node") if row["arm"] in GRAPH_ARMS else diagnosis.ROW_FIELDS
        assert tuple(row) == keys
        assert row["query_path"] == query_paths.PATHS_BY_ARM[row["arm"]][0]
        assert row["locations_at_path"] == row["gold_index"] + 1
        if row["arm"] in GRAPH_ARMS:
            assert row["file_node"] == f"node:{row['arm']}:{task.generation}"
    assert seen == [(task.task_id, arm, query_paths.PATHS_BY_ARM[arm][0]) for task in tasks[:2]
                    for arm in W3_DEFAULT_ARMS]


def test_absent_not_returnable_and_returnable_stay_distinct(world: SimpleNamespace, monkeypatch: Any) -> None:
    classes = {GRAPH_ARMS[0]: "not_returnable", GRAPH_ARMS[1]: "path_absent"}
    _stub(monkeypatch, classes)
    task = _with_golds(world)[0]
    rows = diagnosis.diagnose(NO_SETUP, world.tasks, [task.task_id])
    by_arm = {row["arm"]: row["class"] for row in rows if row["gold_index"] == 0}
    assert by_arm == {arm: classes.get(arm, "match_overlap") for arm in W3_DEFAULT_ARMS}
    counts = diagnosis.class_counts(rows)
    assert tuple(counts) == CLASSES and sum(counts.values()) == len(rows)
    assert counts["not_returnable"] == counts["path_absent"] == _positive(task)


def test_a_task_without_positive_gold_gives_no_rows_and_reads_nothing(world: SimpleNamespace,
                                                                       monkeypatch: Any) -> None:
    seen: list[Any] = _stub(monkeypatch)
    bare = [task for task in world.tasks if not _positive(task)]
    assert bare and all(task.grading_rule == "safety_refusal" for task in bare)
    monkeypatch.setattr(query_paths, "route_descriptor", lambda *args: seen.append(args))
    assert diagnosis.diagnose(NO_SETUP, world.tasks, [task.task_id for task in bare]) == [] and seen == []


def test_an_unknown_duplicate_or_empty_task_list_refuses(world: SimpleNamespace, monkeypatch: Any) -> None:
    _stub(monkeypatch)
    first = world.tasks[0].task_id
    for named in ([], [first, first], ["generated-unknown-task"], [first, "generated-unknown-task"], (first, 1)):
        refused(diagnosis.TASK, lambda named=named: diagnosis.diagnose(NO_SETUP, world.tasks, named))


def test_a_query_path_refusal_refuses_with_its_own_code(world: SimpleNamespace, monkeypatch: Any) -> None:
    _stub(monkeypatch)

    def refusing(*_: Any) -> str:
        raise SupplementError(query_paths.INPUT)

    monkeypatch.setattr(query_paths, "query_path", refusing)
    task = _with_golds(world)[0]
    refused(query_paths.INPUT, lambda: diagnosis.diagnose(NO_SETUP, world.tasks, [task.task_id]))


def test_each_unequal_attempt_digest_refuses_cohort() -> None:
    actual = {field: "sha256:" + str(index) * 64 for index, field in enumerate(diagnosis.COHORT_FIELDS)}
    diagnosis.check_cohort(actual, dict(actual))
    for field in diagnosis.COHORT_FIELDS:
        refused(diagnosis.COHORT, lambda field=field: diagnosis.check_cohort(actual, {**actual, field: "sha256:" + "f" * 64}))
        refused(diagnosis.COHORT, lambda field=field: diagnosis.check_cohort(
            actual, {key: value for key, value in actual.items() if key != field}))


def test_the_report_is_canonical_ascii_with_the_four_digests() -> None:
    digests = {field: "sha256:" + str(index) * 64 for index, field in enumerate(diagnosis.REPORT_FIELDS[1:-1])}
    rows = [{"task_id": "generated-task", "arm": GRAPH, "gold_index": 0, "class": "path_absent",
             "query_path": "graph_navigation", "locations_at_path": 0, "file_node": "absent"}]
    raw = diagnosis.report_bytes(digests, rows)
    document = json.loads(raw)
    assert raw == canonical_bytes(document, ascii_only=True) and raw.isascii()
    assert tuple(sorted(document)) == tuple(sorted(diagnosis.REPORT_FIELDS))
    assert document["schema"] == diagnosis.SCHEMA == "cloe-w2-reach-diagnosis-v1"
    assert {field: document[field] for field in digests} == digests and document["rows"] == rows


def _fake_setup(projection: bytes) -> setup.SetupResult:
    return setup.SetupResult(
        sha(projection), {key: sha(f"{key[0]}/{key[1]}".encode()) for key in product(W3_DEFAULT_ARMS, (1, 2))},
        dict.fromkeys(setup.MEASUREMENTS, 1), {key: sha(key.encode()) for key in setup.ROLE_KEYS}, {}, {})


def _write(path: Path, raw: bytes) -> Path:
    path.write_bytes(raw)
    return path


@pytest.fixture
def cli(world: SimpleNamespace, tmp_path: Path, monkeypatch: Any, capsys: pytest.CaptureFixture[str]) -> SimpleNamespace:
    root = tmp_path.resolve()
    (root / "in").mkdir()
    (root / "work").mkdir()
    psql = _write(root / "psql", b"#!/bin/sh\nexit 1\n")
    psql.chmod(0o755)
    fake = _fake_setup(world.projection)
    documents = {"destinations": fake.destinations_document(), "setup-record": fake.setup_record(),
                 "catalog": world.catalog, "selection": world.selection, "projection": world.projection}
    paths = {name: _write(root / "in" / f"{name}.json", raw) for name, raw in documents.items()}
    digests = {"select": {"selection_sha256": sha(world.selection), "catalog_sha256": sha(world.catalog)},
               "setup": {"setup_record_sha256": sha(documents["setup-record"]),
                         "destinations_sha256": diagnosis.seal_inputs.destinations_sha256(fake.destinations)},
               "witness": {"exposure_sha256": sha(b"generated exposure"),
                           "witness_evidence_sha256": sha(b"generated evidence")}}

    def approval(step: str, **override: str) -> Path:
        name = f"approval-{step}-{len(list(root.glob('approval-*')))}.json"
        approved = {**digests.get(step, dict.fromkeys(approvals.APPROVAL_FIELDS.get(step, ()), sha(b"x"))), **override}
        return _write(root / name, canonical_bytes({"schema": approvals.APPROVAL_SCHEMA, "step": step,
                                                   "approved": approved}))

    attempt = {"attempt-selection-sha256": sha(world.selection), "attempt-catalog-sha256": sha(world.catalog),
               "attempt-projection-receipt-sha256": sha(world.projection)}
    task = _with_golds(world)[0].task_id

    def words(*, grants: list[Path] | None = None, skip: tuple[str, ...] = (), **override: str) -> list[str]:
        result = ["diagnose"]
        for path in ([approval(step) for step in diagnosis.PREREQUISITES] if grants is None else grants):
            result += ["--approval", str(path)]
        options = {**{name: str(path) for name, path in paths.items()}, "work-root": str(root / "work"),
                   "psql": str(psql), "report-output": str(root / "report.json"), **attempt, "task": task, **override}
        for name, value in options.items():
            if name not in skip:
                result += [f"--{name}", value]
        return result

    opened: list[Any] = []

    def open_setup(**kwargs: Any) -> setup.SetupResult:
        opened.append(kwargs)
        return fake

    monkeypatch.setattr(custody_io, "check_interpreter", lambda: None)
    monkeypatch.setattr(diagnosis, "open_setup", open_setup)
    _stub(monkeypatch, {GRAPH_ARMS[0]: "not_returnable", GRAPH_ARMS[1]: "path_absent"})

    def run(argv: list[str]) -> tuple[int, str, str]:
        capsys.readouterr()
        status = custody_main.main(argv)
        captured = capsys.readouterr()
        assert str(root) not in captured.out + captured.err
        return status, captured.out, captured.err

    def refuses(argv: list[str], code: str) -> None:
        assert run(argv) == (2, "", f"retrieval_evaluation_w2_custody_main refused: {code}\n")
        assert not os.path.lexists(root / "report.json") and opened == []

    return SimpleNamespace(root=root, words=words, approval=approval, run=run, refuses=refuses, opened=opened,
                           task=task, paths=paths, documents=documents, fake=fake, world=world)


def test_the_step_writes_a_private_report_and_prints_only_its_digest_and_class_counts(cli: SimpleNamespace) -> None:
    status, out, err = cli.run(cli.words())
    assert (status, err) == (0, "")
    printed = json.loads(out)
    assert out.count("\n") == 1 and tuple(printed) == ("classes", "reach_diagnosis_sha256")
    assert tuple(printed["classes"]) == tuple(sorted(CLASSES)) and cli.task not in out
    raw = (cli.root / "report.json").read_bytes()
    assert stat.S_IMODE(os.lstat(cli.root / "report.json").st_mode) == 0o600
    assert printed["reach_diagnosis_sha256"] == sha(raw)
    report = json.loads(raw)
    assert report["selection_sha256"] == sha(cli.documents["selection"])
    assert report["catalog_sha256"] == sha(cli.documents["catalog"])
    assert report["projection_receipt_sha256"] == sha(cli.documents["projection"])
    assert report["destinations_sha256"] == diagnosis.seal_inputs.destinations_sha256(cli.fake.destinations)
    assert {row["task_id"] for row in report["rows"]} == {cli.task} and report["rows"]
    assert sum(printed["classes"].values()) == len(report["rows"]) and printed["classes"]["not_returnable"] >= 1
    assert len(cli.opened) == 1
    task = next(task for task in cli.world.tasks if task.task_id == cli.task)
    texts = [*SECRET_MARKERS, task.question, *(gold.locator.source_relative_path for gold in task.gold_targets),
             *(value for value in task.permitted_query_plan.values() if type(value) is str and len(value) > 3)]
    assert texts and not any(text.encode() in raw or text in out for text in texts)


def test_the_approvals_are_exactly_select_setup_and_witness(cli: SimpleNamespace) -> None:
    for step in diagnosis.PREREQUISITES:
        cli.refuses(cli.words(grants=[cli.approval(name) for name in diagnosis.PREREQUISITES if name != step]),
                    "w2_approval:missing")
    every = [cli.approval(name) for name in diagnosis.PREREQUISITES]
    cli.refuses(cli.words(grants=[*every, cli.approval("intake")]), "w2_approval:unexpected")
    cli.refuses(cli.words(grants=[*every, cli.approval("select")]), "w2_approval:unexpected")
    cli.refuses(cli.words(grants=[*every, _write(cli.root / "bad.json", b"{")]), "w2_approval:encoding")
    cli.refuses(cli.words(grants=[*every, cli.root / "absent.json"]), "w2_approval:encoding")
    diagnose = _write(cli.root / "diagnose.json", canonical_bytes({
        "schema": approvals.APPROVAL_SCHEMA, "step": "diagnose", "approved": {}}))
    cli.refuses(cli.words(grants=[*every, diagnose]), "w2_approval:step")


def test_an_existing_output_or_a_missing_option_refuses_before_any_read(cli: SimpleNamespace) -> None:
    _write(cli.root / "report.json", b"")
    assert cli.run(cli.words(grants=[]))[2] == "retrieval_evaluation_w2_custody_main refused: w2_custody:output_exists\n"
    (cli.root / "report.json").unlink()
    for option in ("task", "attempt-catalog-sha256", "work-root", "report-output"):
        cli.refuses(cli.words(skip=(option,)), "usage")


def test_a_document_the_approvals_do_not_name_refuses_digests(cli: SimpleNamespace) -> None:
    for step, field in (("select", "selection_sha256"), ("select", "catalog_sha256"),
                        ("setup", "setup_record_sha256"), ("setup", "destinations_sha256")):
        grants = [cli.approval(name, **({field: sha(b"other")} if name == step else {}))
                  for name in diagnosis.PREREQUISITES]
        cli.refuses(cli.words(grants=grants), "w2_approval:digests")
    # A projection receipt the approved setup record does not name (a retained receipt of the same selection).
    other = json.loads(cli.documents["projection"])
    other["source_commitment_sha256"] = sha(b"generated other commitment")
    stale = _write(cli.root / "stale-projection.json", canonical_bytes(other, ascii_only=True))
    cli.refuses(cli.words(projection=str(stale), **{"attempt-projection-receipt-sha256": sha(stale.read_bytes())}),
                "w2_approval:digests")
    other["selection_sha256"] = sha(b"generated other selection")
    foreign = _write(cli.root / "foreign-projection.json", canonical_bytes(other, ascii_only=True))
    cli.refuses(cli.words(projection=str(foreign)), "w2_approval:digests")


def test_an_attempt_digest_mismatch_refuses_cohort_before_the_setup_is_opened(cli: SimpleNamespace) -> None:
    for option in diagnosis.ATTEMPT_TEXTS:
        cli.refuses(cli.words(**{option: sha(b"generated attempt-1 digest")}), diagnosis.COHORT)
        cli.refuses(cli.words(**{option: "not-a-digest"}), diagnosis.COHORT)


def test_an_unknown_or_repeated_task_refuses_before_the_setup_is_opened(cli: SimpleNamespace) -> None:
    cli.refuses(cli.words(task="generated-unknown-task"), diagnosis.TASK)
    words = cli.words()
    cli.refuses([*words, "--task", cli.task], diagnosis.TASK)


def test_diagnose_is_a_read_only_step_outside_the_approval_table() -> None:
    assert "diagnose" not in custody_main.STEPS
    assert "diagnose" not in approvals.APPROVAL_FIELDS and "diagnose" not in approvals.PREREQUISITES
    assert custody_main.READ_ONLY_STEPS == {"diagnose": diagnosis.diagnose_step}
    assert diagnosis.PREREQUISITES == ("select", "setup", "witness")
    assert all(step in approvals.APPROVAL_FIELDS for step in diagnosis.PREREQUISITES)
