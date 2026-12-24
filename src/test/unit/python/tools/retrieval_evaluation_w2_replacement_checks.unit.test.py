"""Prove the W2-SUPP-1 static predicates behind ``lint`` (W2 supplement spec, "Preconditions" item 2 and "Lint"; R3,
R6).

- ``feeds_metadata_route`` (G0 item 2; S1 requires it): no ``feeds`` or ``mailbox`` record, and no ``core`` or
  ``companion`` file with a refused suffix or directory, is body-materializable; the policy resolves ``feeds`` to
  ``public-dev`` and ``mailbox``'s binding to ``private-memory``; the native view gives ``stored_metadata`` only to a
  ``feeds`` or ``mailbox`` entry that is ``public-dev`` on both privacy fields.
- The echo templates: the seven (q, p) pairs and the three thresholds against the pinned public calibration catalog,
  and the calibration refusals.
- The ``cross_source`` token rule and definition patterns, including cal-11's own form.
- ``overlay`` agrees with the projection merge ``selection._documents`` on a generated 12-row cohort: clean, and one
  variant per refusal code, each also caught by ``lint``.
- The row contract takes slot 10's whole-record gold as a null ``start_line``/``end_line`` pair (never half), and
  ``map_task`` and ``catalog_bytes`` carry it (D1).
"""

from __future__ import annotations

import ast
import copy
import inspect
import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.w2_cohort_world import cohort_rows
from common_lore_index_test_support.w2_council_intake_world import canon, descriptor, refused, sha, words
from common_lore_index_test_support.w2_replacement_world import (
    ALLOCATION_V2_PATH,
    ALLOCATION_V2_SHA256,
    ECHO_CATALOG_PATH,
    WITHDRAWN_INDICES,
    ReplacementWorld,
)
from common_lore_index_test_support.w2_selection_world import source
import retrieval_evaluation_mixed_policy as mixed_policy
from retrieval_evaluation_mixed_policy import binding_id_for_alias, build_mixed_v1_projection_policy
import retrieval_evaluation_views as views
from retrieval_evaluation_w2_cohort_rows import read_row
import retrieval_evaluation_w2_cohort_tasks as cohort_tasks
import retrieval_evaluation_w2_replacement as cli
import retrieval_evaluation_w2_replacement_echo as echo
import retrieval_evaluation_w2_replacement_lint as lint
import retrieval_evaluation_w2_replacement_sources as sources
from retrieval_evaluation_w2_selection import _documents

# --- feeds_metadata_route ------------------------------------------------------------------------------------


def test_feeds_metadata_route_no_feeds_or_mailbox_record_is_ever_body_materializable() -> None:
    """G0 item 2, first and second facts: the pre-open refusals by alias, suffix and directory."""
    for alias in lint.METADATA_BINDINGS:
        for path in ("notes.md", "run.sh", "module.py", "data.txt", "feed.rss", "nested/dir/page.atom"):
            assert lint.materializable(alias, path, b"generated\n") is False
    for alias in ("core", "companion"):
        assert lint.materializable(alias, "run.sh", b"generated\n") is True
        assert lint.materializable(alias, "pkg/module.py", b"generated\n") is True
        for suffix in (".eml", ".mbox", ".msg", ".rss", ".atom", ".opml"):
            assert lint.materializable(alias, f"pkg/notes{suffix}", b"generated\n") is False
        for directory in ("mailbox", "email", "emails", "feed", "feeds", "rss", "atom", "Feeds", "EMAIL"):
            assert lint.materializable(alias, f"pkg/{directory}/run.sh", b"generated\n") is False


def test_feeds_metadata_route_policy_resolution() -> None:
    """G0 item 2, third fact: ``feeds`` resolves to ``public-dev`` and ``mailbox``'s binding to ``private-memory``."""
    policy = build_mixed_v1_projection_policy()
    feeds = policy.bindings[binding_id_for_alias("feeds")]
    mailbox = policy.bindings[binding_id_for_alias("mailbox")]
    assert (feeds.resolved_graph_privacy, feeds.resolved_binding_privacy) == ("public-dev", "public-dev")
    assert mailbox.resolved_binding_privacy == "private-memory"
    assert "def build_mixed_v1_projection_policy" in inspect.getsource(mixed_policy)


def test_feeds_metadata_route_native_view_guard() -> None:
    """G0 item 2, fourth fact: ``stored_metadata`` only for a ``feeds`` or ``mailbox`` entry public-dev on both."""
    tree = ast.parse(inspect.getsource(views))
    guards = [node for node in ast.walk(tree) if isinstance(node, ast.If) and any(
        isinstance(part, ast.Set) and {getattr(item, "value", None) for item in part.elts} == {"feeds", "mailbox"}
        for part in ast.walk(node.test))]
    assert len(guards) == 1
    body = guards[0].body
    privacy = [node for node in body if isinstance(node, ast.If) and ast.unparse(node.test).count("'public-dev'") == 2]
    assert len(privacy) == 1 and isinstance(privacy[0].body[0], ast.Continue)
    text = ast.unparse(privacy[0].test)
    assert "resolved_graph_privacy != 'public-dev'" in text and "resolved_binding_privacy != 'public-dev'" in text
    assert "MatchSurface.STORED_METADATA" in "\n".join(ast.unparse(node) for node in body)


# --- echo ----------------------------------------------------------------------------------------------------

TEMPLATE_COUNTS = {"cal-01": (1, 0), "cal-02": (1, 1), "cal-03": (2, 0), "cal-11": (1, 0), "cal-16": (1, 0),
                   "cal-17": (1, 0), "cal-23": (1, 0)}


def catalog() -> dict[str, Any]:
    return json.loads(ECHO_CATALOG_PATH.read_bytes())


def test_echo_templates_and_thresholds_against_the_pinned_catalog() -> None:
    raw = ECHO_CATALOG_PATH.read_bytes()
    tasks = {task["task_id"]: task for task in catalog()["tasks"]}
    assert {name: echo.task_counts(tasks[name]) for name in TEMPLATE_COUNTS} == TEMPLATE_COUNTS
    assert echo.TEMPLATES == {1: ("cal-11",), 4: ("cal-01", "cal-02", "cal-03"), 10: ("cal-16", "cal-17", "cal-23")}
    assert echo.read_echo_catalog(raw, expected_sha256=cli.ECHO_CATALOG_SHA256) == {1: 1, 4: 1, 10: 1}


@pytest.mark.parametrize("edit", ["digest", "missing_template", "threshold_zero", "not_json"])
def test_the_echo_calibration_refuses(edit: str) -> None:
    document = catalog()
    if edit == "missing_template":
        document["tasks"] = [task for task in document["tasks"] if task["task_id"] != "cal-11"]
    elif edit == "threshold_zero":
        task = next(task for task in document["tasks"] if task["task_id"] == "cal-11")
        task["question"] = "Generated question that quotes nothing."
    raw = b"not json" if edit == "not_json" else canon(document)
    expected = sha(b"other") if edit == "digest" else sha(raw)
    refused(echo.CALIBRATION, lambda: echo.read_echo_catalog(raw, expected_sha256=expected))


def test_echo_counts_casefold_non_overlapping_queries_and_distinct_gold_paths() -> None:
    assert echo.echo_counts("Find AA in aaaa", ["aa"], []) == (3, 0)
    assert echo.echo_counts("No queries here", [], ["pkg/a.py"]) == (0, 0)
    assert echo.echo_counts("See PKG/A.PY and a.py", ["", "x"], ["pkg/a.py", "pkg/a.py", "other/b.py"]) == (0, 1)
    assert echo.echo_counts("Open b.py", ["q"], ["other/b.py"]) == (0, 1)


# --- cross_source --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("query, token", [("RetrievalExecutionPipeline", "RetrievalExecutionPipeline"),
                                          ("foo bar_baz qu", "bar_baz"), ("abc-de", "abc"), ("x.y.zz", None),
                                          ("", None), ("run_9 --x", "run_9")])
def test_the_defining_token_is_the_last_long_run(query: str, token: str | None) -> None:
    assert sources.defining_token(query) == token


def test_cal_11s_own_form_is_a_python_definition_of_its_token() -> None:
    tasks = {task["task_id"]: task for task in catalog()["tasks"]}
    token = sources.defining_token(tasks["cal-11"]["permitted_query_plan"]["query"])
    assert token == "RetrievalExecutionPipeline"
    assert sources.defines("pkg/pipeline.py", "import x\n\nclass RetrievalExecutionPipeline:\n    pass\n", token)


@pytest.mark.parametrize("path, text, expected", [
    ("a.py", "class Foo:\n", True), ("a.py", "    async def Foo(x):\n", True), ("a.py", "Foo = 1\n", True),
    ("a.py", "Foo: int = 1\n", True), ("a.py", "Foo == 1\n", False), ("a.py", "FooBar = 1\n", False),
    ("a.py", "x = Foo\n", False), ("a.py", "def Foobar():\n", False), ("a.py", "    Foo = 1\n", False),
    ("a.sh", "Foo() {\n", True), ("a.bash", "function Foo() {\n", True), ("a.zsh", "  Foo () { :; }\n", True),
    ("a.sh", "function Foo {\n", False), ("a.sh", "export Foo=1\n", True), ("a.sh", "readonly Foo=1\n", True),
    ("a.sh", "declare -r -x Foo=1\n", True), ("a.sh", "Foo=1\n", True), ("a.sh", "echo Foo=1\n", False),
    ("a.sh", "Foo =1\n", False), ("a.nix", "{\n  Foo = 1;\n}\n", True), ("a.nix", "Foo == 1\n", False),
    ("a.nix", "x.Foo = 1;\n", False), ("a.txt", "Foo = 1\n", False), ("a.PY", "class Foo:\n", False),
])
def test_the_definition_patterns(path: str, text: str, expected: bool) -> None:
    assert sources.defines(path, text, "Foo") is expected
    assert all(pattern.count(sources.TOKEN) == 1 for patterns in sources.DEFINITIONS.values() for pattern in patterns)


# --- overlay agreement ---------------------------------------------------------------------------------------


def cohort(world: ReplacementWorld) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """A 12-row cohort: set A's drafts in slots 1, 4 and 10 and the first retained row of every other slot."""
    rows: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(world.rows):
        if index not in WITHDRAWN_INDICES and row["slot"] not in {candidate["slot"] for candidate in rows.values()}:
            rows[descriptor(row)] = row
    for row in world.sets["A"]:
        rows[descriptor(row)] = row
    selected = sorted(rows, key=lambda commitment: rows[commitment]["slot"])
    assert [rows[commitment]["slot"] for commitment in selected] == list(range(1, 13))
    return rows, selected


def overlay_union(rows: dict[str, dict[str, Any]], draft: dict[str, Any]) -> frozenset[str]:
    return frozenset().union(*(sources.overlay_codes(draft, other) for other in rows.values()
                               if other["slot"] != draft["slot"]))


VARIANTS: dict[str, tuple[str, str, int]] = {
    "conflicting_source": ("companion", "fixture/c02/companion.txt", 1),
    "casefold_collision": ("companion", "FIXTURE/C02/COMPANION.TXT", 1),
    "parent_collision": ("companion", "fixture/c02/companion.txt/inner.txt", 2),
}


@pytest.mark.parametrize("code", [None, *VARIANTS])
def test_overlay_agrees_with_the_projection_merge_on_a_12_row_cohort(tmp_path: Path, code: str | None) -> None:
    world = ReplacementWorld(tmp_path)
    draft = world.sets["A"][1]
    if code is not None:
        binding, path, generation = VARIANTS[code]
        draft["source_records"].append(source(binding, path, generation, "distractor", words("da04agree")))
    rows, selected = cohort(world)
    if code is None:
        _documents(copy.deepcopy(rows), selected)
        assert all(not overlay_union(rows, row) for row in world.sets["A"])
        return
    refused(f"w2_projection:{code}", lambda: _documents(copy.deepcopy(rows), selected))
    assert overlay_union(rows, draft) == {code}
    assert "overlay" in lint.lint(lint.LintInputs(
        set_name="A", drafts=world.set_raw("A"), other_drafts=world.set_raw("B"),
        base_pending_ledger=world.world.pending_raw, base_inventory=world.world.inventory_raw,
        history=world.world.history_raw, catalog=world.catalog_raw, exclusions=world.exclusions, base_screen_inputs=world.screen_raw, base_body_root=world.world.bodies,
        allocation=world.allocation_raw, echo_catalog=world.echo_raw, expected_base_sha256=world.world.ledger,
        expected_allocation_sha256=ALLOCATION_V2_SHA256, expected_echo_sha256=cli.ECHO_CATALOG_SHA256,
    ))["drafts"]["A4"]


def test_a_collision_between_two_non_draft_rows_does_not_count() -> None:
    first = {"slot": 2, "source_records": [source("core", "pkg/a.txt", 1, "eligible", "one\n"),
                                           source("core", "PKG/A.TXT", 1, "eligible", "two\n")]}
    draft = {"slot": 1, "source_records": [source("core", "other/b.txt", 1, "eligible", "three\n")]}
    assert sources.overlay_codes(draft, first) == frozenset()
    assert sources.own_collisions(first) == {sources.CASEFOLD}


# --- the whole-record gold (D1) ------------------------------------------------------------------------------

METADATA = 18  # the generated cohort's first slot-10 row (``slot = index // 2 + 1``)


def _whole_record(index: int) -> dict[str, Any]:
    row = copy.deepcopy(cohort_rows()[index])
    if index == METADATA:
        row["gold_targets"][0].update(start_line=None, end_line=None)
    return row


def test_the_row_contract_takes_a_whole_record_gold_only_as_a_null_pair() -> None:
    """Slot 10's brief needs a whole-record gold; ``map_task`` and the catalog already resolve a null span."""
    assert read_row(_whole_record(METADATA))["gold_targets"][0]["start_line"] is None
    for line in ("start_line", "end_line"):
        half = copy.deepcopy(cohort_rows()[METADATA])
        half["gold_targets"][0][line] = None
        refused("w2_catalog:row_type", lambda: read_row(half))
    allocation = json.loads(ALLOCATION_V2_PATH.read_bytes())
    cells = {target["id"]: target["cell"] for target in allocation["targets"]}
    locator = cohort_tasks.map_task(_whole_record(METADATA), 10, allocation["planned_cases"][9],
                                    cells).gold_targets[0].locator
    assert (locator.start_line, locator.end_line) == (None, None)
    rows = {f"generated-{index:02d}": _whole_record(index) for index in range(24)}
    catalog = json.loads(cohort_tasks.catalog_bytes(rows, [f"generated-{index:02d}" for index in range(0, 24, 2)],
                                                    allocation))
    spans = {slot: [(gold["locator"]["start_line"], gold["locator"]["end_line"]) for gold in task["gold_targets"]]
             for slot, task in enumerate(catalog["tasks"], 1)}
    assert spans[10] == [(None, None)] and all(span in ([(1, 1)], []) for slot, span in spans.items() if slot != 10)
