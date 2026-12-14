"""Prove W2-SUPP-1 ``lint`` on generated draft sets (ADR 0242 decision 2; W2 supplement spec, "Lint"; R3, R4, R6).

The world is ``common_lore_index_test_support.w2_replacement_world``: both generated sets pass every check, so each
test breaks one rule of one draft and expects exactly that check name. The tests also hold the synthetic binding
mirror against the rendered setup homes and a content-free result. ``feeds_metadata_route`` (G0 item 2, which S1
requires) and the ``echo``-template, ``overlay``-agreement and ``cross_source`` pattern tests live in
``retrieval_evaluation_w2_replacement_checks.unit.test``.
"""

from __future__ import annotations

import inspect
import json
from pathlib import Path
import tomllib
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha, words
from common_lore_index_test_support.w2_replacement_world import (
    ALLOCATION_V2_SHA256,
    CONTENT_MARKER,
    ReplacementWorld,
    draft_set,
)
from common_lore_index_test_support.w2_selection_world import SECRET_MARKERS, source
from retrieval_evaluation_mixed_homes import _render_source_bindings_toml
from retrieval_evaluation_mixed_policy import binding_id_for_alias, build_mixed_v1_projection_policy
import retrieval_evaluation_w2_replacement as cli
import retrieval_evaluation_w2_replacement_lint as lint
import retrieval_evaluation_w2_setup as setup
from retrieval_evaluation_w2_selection import INVENTORY_SCHEMA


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


def test_both_generated_sets_pass_every_check(world: ReplacementWorld) -> None:
    for name in "AB":
        assert run(world, name) == {"set": name, "drafts": {f"{name}{slot}": [] for slot in (1, 4, 10)},
                                    "verdict": "pass"}
    assert lint.CHECKS == ("shape", "identity", "binding_scope", "metadata_binding", "overlay", "shell_nix_gold",
                           "cross_source", "direct_role_gold", "feeds_gold", "allocation_row", "echo")
    assert lint.SLOT_CHECKS == {"shell_nix_gold": 1, "cross_source": 1, "direct_role_gold": 4, "feeds_gold": 10}


def test_the_result_names_no_content(world: ReplacementWorld) -> None:
    withdrawn = world.rows[0]["source_records"][0]
    world.sets["A"][1]["source_records"].append(dict(withdrawn, content=words("da04copy")))
    result = run(world)
    assert result["drafts"]["A4"] == ["identity"] and result["verdict"] == "fail"
    text = json.dumps(result)
    for marker in (CONTENT_MARKER, "fixture/", *SECRET_MARKERS, "Generated", world.world.ledger):
        assert marker not in text
    assert json.loads(canon(result)) == result


# --- shape ---------------------------------------------------------------------------------------------------


def test_shape_covers_the_row_contract_generated_paths_and_repeated_records(world: ReplacementWorld) -> None:
    rows = world.sets["A"]
    rows[0]["extra"] = 1
    assert failing(world) == {**CLEAN, "A1": ["shape"]}
    del rows[0]["extra"]
    rows[1]["source_records"].append(source("companion", "fixture/da04/generated/out.txt", 1, "distractor",
                                            words("da04gen")))
    assert failing(world) == {**CLEAN, "A4": ["shape"]}
    rows[1]["source_records"].pop()
    rows[2]["source_records"].append(dict(rows[2]["source_records"][1], content=words("da10again")))
    assert failing(world) == {**CLEAN, "A10": ["shape"]}


@pytest.mark.parametrize("path, generation", [("fixture/da04/Module.py", 1), ("fixture/da04/module.py/inner.py", 1),
                                              ("fixture/da04/module.py/inner.py", 2)])
def test_shape_runs_the_casefold_and_parent_predicates_with_the_carry(world: ReplacementWorld, path: str,
                                                                      generation: int) -> None:
    # The draft's generation-1 core record is carried into generation 2, so the last case collides only there.
    world.sets["A"][1]["source_records"].append(source("core", path, generation, "distractor", words("da04extra")))
    assert failing(world)["A4"][:1] == ["shape"]


def test_a_malformed_draft_reports_shape_and_identity_only(world: ReplacementWorld) -> None:
    world.sets["A"][1]["source_records"] = [{"binding": "core"}, *world.rows[2]["source_records"]]
    assert run(world)["drafts"]["A4"] == ["shape", "identity"]


def test_a_set_without_exactly_the_replaced_slots_is_refused(world: ReplacementWorld) -> None:
    rows = world.sets["A"][:2]
    refused("w2_replacement:drafts", lambda: run(world, drafts=draft_set("A", rows)))
    refused("w2_replacement:drafts", lambda: run(world, other_drafts=draft_set("B", rows)))
    reordered = [world.sets["A"][1], world.sets["A"][0], world.sets["A"][2]]
    refused("w2_replacement:drafts", lambda: run(world, drafts=draft_set("A", reordered)))
    refused("usage", lambda: run(world, set_name="C"))


def test_lint_reads_the_probes_draft_set_format_with_each_sets_own_label(world: ReplacementWorld) -> None:
    # Ruling (d): the set is read under its own label and the other set under the other label.
    refused("w2_replacement:drafts", lambda: run(world, drafts=draft_set("B", world.sets["A"])))
    refused("w2_replacement:drafts", lambda: run(world, other_drafts=draft_set("A", world.sets["B"])))
    refused("w2_replacement:drafts", lambda: run(world, drafts=draft_set("A", world.sets["A"], schema="other")))
    inventory = canon({"schema": INVENTORY_SCHEMA, "candidates": world.sets["A"]})
    refused("w2_replacement:drafts:unknown_fields", lambda: run(world, drafts=inventory))
    assert run(world, "B")["verdict"] == "pass"


# --- identity ------------------------------------------------------------------------------------------------


def _record(world: ReplacementWorld, row: int, **fields: Any) -> None:
    world.sets["A"][row]["source_records"][1].update(fields)


@pytest.mark.parametrize("case", ["retained_path", "withdrawn_path", "historical_exact", "historical_normalized",
                                  "other_set_exact", "peer_path", "base_content"])
def test_identity_compares_against_every_other_case_and_draft(world: ReplacementWorld, case: str) -> None:
    retained, withdrawn = world.rows[2]["source_records"][0], world.rows[0]["source_records"][0]
    if case == "retained_path":
        _record(world, 1, binding=retained["binding"], relative_path=retained["relative_path"])
    elif case == "withdrawn_path":
        _record(world, 1, binding=withdrawn["binding"], relative_path=withdrawn["relative_path"])
    elif case == "historical_exact":
        _record(world, 1, content=words("he0"))
    elif case == "historical_normalized":
        _record(world, 1, content=words("he0").upper().replace(" ", "   "))
    elif case == "other_set_exact":
        _record(world, 1, content=world.sets["B"][1]["source_records"][1]["content"])
    elif case == "peer_path":
        _record(world, 1, binding="companion", relative_path="fixture/da01/defs.nix")
    else:
        _record(world, 1, content=world.rows[5]["source_records"][1]["content"])
    names = {draft: checks for draft, checks in failing(world).items() if checks}
    assert names.get("A4", ["identity"])[0] == "identity" and set(names) <= {"A1", "A4"}
    assert all(checks[0] == "identity" for checks in names.values())


def test_identity_compares_gold_locators_with_the_history(world: ReplacementWorld) -> None:
    row = world.sets["A"][1]
    row["source_records"].append(source("companion", "fixture/h00/gold.txt", 1, "distractor", words("da04gold")))
    row["gold_targets"].append({**row["gold_targets"][0], "binding": "companion",
                                "relative_path": "fixture/h00/gold.txt", "relevance_grade": 0})
    assert failing(world) == {**CLEAN, "A4": ["identity"]}


def test_a_path_in_both_generations_must_change_its_content(world: ReplacementWorld) -> None:
    records = world.sets["A"][2]["source_records"]
    records[1]["content"] = records[0]["content"]
    assert failing(world)["A10"][0] == "identity"


# --- binding scope and metadata bindings ---------------------------------------------------------------------


@pytest.mark.parametrize("slot, edit", [(10, "feeds_and_core"), (10, "mailbox"), (1, "feeds_selected"),
                                        (4, "record_outside")])
def test_binding_scope_is_feeds_only_for_slot_10_and_body_only_for_1_and_4(world: ReplacementWorld, slot: int,
                                                                           edit: str) -> None:
    row = world.sets["A"][(1, 4, 10).index(slot)]
    if edit == "feeds_and_core":
        row["selected_bindings"] = ["feeds", "core"]
    elif edit == "mailbox":
        row["selected_bindings"] = ["feeds", "mailbox"]
        row["source_records"].append(source("mailbox", "fixture/da10/mail.txt", 2, "distractor", words("da10m")))
    elif edit == "feeds_selected":
        row["selected_bindings"] = ["core", "companion", "feeds"]
    else:
        row["source_records"].append(source("feeds", "fixture/da04/feed.txt", 1, "distractor", words("da04feed")))
    assert "binding_scope" in failing(world)[f"A{slot}"]


def test_metadata_binding_uses_the_imported_predicate(world: ReplacementWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    original = lint.materializable
    monkeypatch.setattr(lint, "materializable", lambda alias, path, raw: alias == "feeds" or original(alias, path, raw))
    assert failing(world) == {**CLEAN, "A10": ["metadata_binding"]}


# --- overlay -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("path, generation", [("FIXTURE/C02/COMPANION.TXT", 1), ("fixture/c02/companion.txt/inner.txt", 1),
                                              ("fixture/c02/companion.txt/inner.txt", 2)])
def test_overlay_pairs_a_draft_with_retained_rows_with_the_carry(world: ReplacementWorld, path: str,
                                                                 generation: int) -> None:
    # The retained slot-2 row's generation-1 companion record is carried into generation 2, so the last case collides
    # only through the carry.
    assert world.rows[2]["source_records"][2]["relative_path"] == "fixture/c02/companion.txt"
    world.sets["A"][1]["source_records"].append(source("companion", path, generation, "distractor", words("da04o")))
    assert failing(world) == {**CLEAN, "A4": ["overlay"]}


def test_overlay_counts_other_drafts_but_not_the_same_slot(world: ReplacementWorld) -> None:
    other = world.sets["B"][0]["source_records"][0]
    world.sets["A"][1]["source_records"].append(
        source(other["binding"], other["relative_path"].upper(), 1, "distractor", words("da04b01")))
    assert failing(world) == {**CLEAN, "A4": ["overlay"]}
    world.sets["A"][1]["source_records"].pop()
    world.sets["A"][0]["source_records"].append(
        source(other["binding"], other["relative_path"].upper(), 1, "distractor", words("da01b01")))
    assert failing(world) == CLEAN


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


# --- allocation row and echo ---------------------------------------------------------------------------------


@pytest.mark.parametrize("field, value", [("family", "absent_ambiguous_changed_deleted_stale"),
                                          ("route_profile", "body_prose_fts"), ("generation", 2)])
def test_allocation_row_compares_the_draft_with_its_v2_row(world: ReplacementWorld, field: str, value: Any) -> None:
    world.sets["A"][1][field] = value
    assert "allocation_row" in failing(world)["A4"]


def test_allocation_row_runs_check_arms_and_map_task(world: ReplacementWorld) -> None:
    world.sets["A"][0]["query_plan"]["native_tools_baseline"]["query_style"] = "ranked_terms"
    assert failing(world)["A1"] == ["allocation_row"]
    world.sets["A"][0]["query_plan"]["native_tools_baseline"]["query_style"] = "git_grep_fixed_strings"
    world.sets["A"][1]["gold_targets"][0]["end_line"] = 99
    assert failing(world)["A4"] == ["allocation_row"]


def test_the_allocation_and_echo_catalog_are_read_against_the_callers_pins(world: ReplacementWorld) -> None:
    refused("w2_selection:allocation_digest", lambda: run(world, expected_allocation_sha256=sha(b"other")))
    refused("w2_replacement:echo_calibration", lambda: run(world, expected_echo_sha256=sha(b"other")))


@pytest.mark.parametrize("suffix, names", [(" {query} again {query}", ["echo:query"]), (" in module.py", ["echo:gold_path"]),
                                           (" fixture/da04/module.py {query} {query}", ["echo:query", "echo:gold_path"])])
def test_echo_names_its_failing_part(world: ReplacementWorld, suffix: str, names: list[str]) -> None:
    row = world.sets["A"][1]
    row["question"] += suffix.format(query=row["query_plan"]["native_tools_baseline"]["query"])
    assert failing(world) == {**CLEAN, "A4": names}


def test_echo_passes_a_question_that_quotes_nothing(world: ReplacementWorld) -> None:
    world.sets["A"][1]["question"] = "Where is the generated helper defined?"
    assert failing(world) == CLEAN


# --- mirrors -------------------------------------------------------------------------------------------------


def test_the_synthetic_bindings_mirror_the_rendered_setup_homes() -> None:
    rendered = tomllib.loads(_render_source_bindings_toml(Path("/generated/root"), "mixed-v1"))
    homes = {entry["alias"]: entry for entry in rendered["graphs"]["source_bindings"]}
    assert set(homes) == set(lint.HOME_BINDINGS)
    for alias, (privacy, retention, resolution, role, excludes) in lint.HOME_BINDINGS.items():
        home, binding = homes[alias], lint.manifest_binding(alias)
        assert (home["privacy"], home["evidence_retention"], home["resolution_policy"], home["role"],
                tuple(home.get("exclude_paths", ()))) == (privacy, retention, resolution, role, excludes)
        assert (binding.binding_id, binding.source_definition_id, binding.alias, binding.logical_root,
                binding.input_name, binding.privacy_policy, binding.evidence_retention_policy, binding.role,
                binding.extractor_profile) == (
            home["binding_id"], home["source_definition_id"], alias, home["logical_root"], home["input_name"],
            privacy, retention, role, home["extractor_profile"])
        assert binding.binding_id == binding_id_for_alias(alias)


def test_lint_uses_the_setups_projection_policy() -> None:
    assert lint._POLICY.policy_digest() == build_mixed_v1_projection_policy().policy_digest()
    assert "policy = build_mixed_v1_projection_policy()" in inspect.getsource(setup._open)
