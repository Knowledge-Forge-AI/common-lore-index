"""Prove W2-SUPP-1 ``lint`` gold checks: shell/nix, cross-source, direct-role, feeds and slot scoping.

These tests were split unchanged from ``retrieval_evaluation_w2_replacement_lint.unit.test.py``
by CLOE-RC010-W5REC-INV3 so that each module meets the 400-line file-length profile; no test, assertion
or helper was edited.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import words
from common_lore_index_test_support.w2_replacement_world import ALLOCATION_V2_SHA256, ReplacementWorld
from common_lore_index_test_support.w2_selection_world import source
import retrieval_evaluation_w2_replacement as cli
import retrieval_evaluation_w2_replacement_lint as lint


@pytest.fixture
def world(tmp_path: Path) -> ReplacementWorld:
    return ReplacementWorld(tmp_path)


def run(world: ReplacementWorld, name: str = "A", **overrides: Any) -> dict[str, Any]:
    other = "B" if name == "A" else "A"
    arguments: dict[str, Any] = {
        "set_name": name, "drafts": world.set_raw(name), "other_drafts": world.set_raw(other),
        "base_pending_ledger": world.world.pending_raw, "base_inventory": world.world.inventory_raw,
        "history": world.world.history_raw, "catalog": world.catalog_raw, "exclusions": world.exclusions, "base_screen_inputs": world.screen_raw,
        "base_body_root": world.world.bodies, "allocation": world.allocation_raw, "echo_catalog": world.echo_raw,
        "expected_base_sha256": world.world.ledger, "expected_allocation_sha256": ALLOCATION_V2_SHA256,
        "expected_echo_sha256": cli.ECHO_CATALOG_SHA256,
    }
    arguments.update(overrides)
    return lint.lint(lint.LintInputs(**arguments))


def failing(world: ReplacementWorld, name: str = "A") -> dict[str, list[str]]:
    return dict(run(world, name)["drafts"])


CLEAN: dict[str, list[str]] = {"A1": [], "A4": [], "A10": []}


# --- slot gold checks ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("edit", ["two_lines", "no_query", "txt_suffix", "unselected", "excluded_cache",
                                  "feeds_directory", "null_lines"])
def test_shell_nix_gold_checks_each_rule(world: ReplacementWorld, edit: str) -> None:
    row = world.sets["A"][0]
    record, gold = row["source_records"][0], row["gold_targets"][0]
    if edit == "two_lines":
        gold["end_line"] = 2
    elif edit == "no_query":
        record["content"] = "echo nothing here\n" + record["content"].split("\n", 1)[1]
    elif edit == "txt_suffix":
        record["relative_path"] = gold["relative_path"] = "fixture/da01/run.txt"
    elif edit == "unselected":
        row["selected_bindings"] = ["companion"]
        row["source_records"][1]["binding"] = "companion"
    elif edit == "excluded_cache":
        record["binding"] = gold["binding"] = "companion"
        record["relative_path"] = gold["relative_path"] = "excluded_cache/da01/run.sh"
    elif edit == "feeds_directory":
        record["relative_path"] = gold["relative_path"] = "feeds/da01/run.sh"
    else:
        gold["start_line"] = gold["end_line"] = None
    assert "shell_nix_gold" in failing(world)["A1"]


def test_shell_nix_gold_accepts_a_nix_gold_in_companion(world: ReplacementWorld) -> None:
    row = world.sets["A"][0]
    record, gold = row["source_records"][0], row["gold_targets"][0]
    record["binding"] = gold["binding"] = "companion"
    record["relative_path"] = gold["relative_path"] = "fixture/da01/run.nix"
    assert failing(world)["A1"] == []


@pytest.mark.parametrize("edit", ["arms_differ", "no_token", "only_in_gold", "generation_2", "txt_definition",
                                  "not_a_definition"])
def test_cross_source_needs_one_query_whose_token_another_body_record_defines(world: ReplacementWorld,
                                                                             edit: str) -> None:
    row = world.sets["A"][0]
    plans, defining = row["query_plan"], row["source_records"][1]
    token = plans["native_tools_baseline"]["query"]
    if edit == "arms_differ":
        plans["native_tools_baseline"]["query"] = token[:-1]
    elif edit == "no_token":
        for arm in lint.CROSS_SOURCE_ARMS:
            plans[arm]["query"] = "a b"
        row["source_records"][0]["content"] = "echo a b\n" + row["source_records"][0]["content"]
    elif edit == "only_in_gold":
        defining["content"] = words("da01plain")
        row["source_records"][0]["content"] += f"{token}() {{ :; }}\n"
    elif edit == "generation_2":
        defining["generation"] = 2
    elif edit == "txt_definition":
        defining["relative_path"] = "fixture/da01/defs.txt"
    else:
        defining["content"] = f"{{\n  x = {token} == 1;\n}}\n"
    assert "cross_source" in failing(world)["A1"]


@pytest.mark.parametrize("edit", ["shell_suffix", "unselected", "feeds_binding"])
def test_direct_role_gold_needs_a_python_or_markdown_body_gold(world: ReplacementWorld, edit: str) -> None:
    row = world.sets["A"][1]
    record, gold = row["source_records"][0], row["gold_targets"][0]
    if edit == "shell_suffix":
        record["relative_path"] = gold["relative_path"] = "fixture/da04/module.sh"
    elif edit == "unselected":
        row["selected_bindings"] = ["companion"]
    else:
        record["binding"] = gold["binding"] = "companion"
        record["relative_path"] = gold["relative_path"] = "fixture/da04/feeds/module.py"
    assert "direct_role_gold" in failing(world)["A4"]


def test_direct_role_gold_accepts_a_markdown_gold(world: ReplacementWorld) -> None:
    row = world.sets["A"][1]
    record, gold = row["source_records"][0], row["gold_targets"][0]
    record["relative_path"] = gold["relative_path"] = "fixture/da04/guide.md"
    record["content"] = "# Generated da04 heading\n\nbody text\n"
    assert failing(world)["A4"] == []


@pytest.mark.parametrize("edit", ["two_positive", "no_positive", "integer_lines", "generation_1", "carried_only",
                                  "unchanged"])
def test_feeds_gold_is_one_whole_record_added_or_changed_in_generation_2(world: ReplacementWorld, edit: str) -> None:
    row = world.sets["A"][2]
    gold, records = row["gold_targets"][0], row["source_records"]
    if edit == "two_positive":
        records.append(source("feeds", "fixture/da10/second.txt", 2, "eligible", words("da10second")))
        row["gold_targets"].append({**gold, "relative_path": "fixture/da10/second.txt"})
    elif edit == "no_positive":
        gold["relevance_grade"] = 0
    elif edit == "integer_lines":
        gold["start_line"] = gold["end_line"] = 1
    elif edit == "generation_1":
        gold["generation"] = 1
    elif edit == "carried_only":
        records.pop()
        gold["generation"] = 2
    else:
        records[1]["content"] = records[0]["content"]
    assert "feeds_gold" in failing(world)["A10"]


def test_feeds_gold_accepts_a_record_new_in_generation_2(world: ReplacementWorld) -> None:
    row = world.sets["A"][2]
    row["source_records"].pop(0)
    assert failing(world) == CLEAN


def test_slot_checks_apply_only_to_their_slot(world: ReplacementWorld) -> None:
    one, four, ten = world.sets["A"]
    assert lint.body_gold(four, lint.GOLD_FORMATS[1], single_line=True) is False
    assert lint.feeds_gold(one) is False and lint.cross_source(ten) is False
    assert lint.body_gold(ten, lint.GOLD_FORMATS[4], single_line=False) is False
    assert failing(world) == CLEAN
