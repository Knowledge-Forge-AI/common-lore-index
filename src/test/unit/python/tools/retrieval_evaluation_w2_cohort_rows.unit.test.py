"""Prove the W2-BUILD-5A row contract and the row-to-task mapping on generated rows.

Rows come from ``common_lore_index_test_support.w2_cohort_world.cohort_rows`` (the confirmed 13-key shape fitted to
the in-tree allocation). Every key set, type and closed vocabulary of the confirmed contract is refused with a bounded
code, including each fallback form by arm status (W2-BUILD-12A: pinned four-key, proposal six-key ``author_proposal``,
both generated and both mapped to the same task bytes); each semantic check of the mapping (arm modes, fallbacks,
allocation cells, runnable styles, route profile, safety census, expectations, refusal class and scope, direct-handoff
span, locator, recheck token and styles, wire validity, gold range) is refused with its own code; ``merged_plan`` still
refuses a plan outside its arm keys and a restriction conflict. No code carries generated content.
"""

from __future__ import annotations

from collections.abc import Callable
import copy
import json
import re
from typing import Any

import pytest

from common_lore_index.retrieval.projection_policy import ExclusionReason
from common_lore_index_test_support.w2_cohort_world import REFUSAL, REFUSAL_CLASS, cohort_rows
from common_lore_index_test_support.w2_council_intake_world import canon, refused
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, SECRET_MARKERS
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_schema import TASK_FAMILIES
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cohort_rows as contract
from retrieval_evaluation_w2_cohort_rows import FTS, GRAPH_ARMS, NATIVE, PROJECTION_ARMS, read_row
import retrieval_evaluation_w2_cohort_tasks as tasks
from retrieval_supplement_primitives import SupplementError

ALLOCATION = json.loads(ALLOCATION_PATH.read_bytes())
CELLS = {target["id"]: target["cell"] for target in ALLOCATION["targets"]}
ROWS = cohort_rows()
# Row indices by slot: slot s holds rows 2(s-1) and 2(s-1)+1. METADATA is slot 10 (generation 2), the
# metadata_substring slot under allocation v2, where slot 1 is body_literal with a pinned FTS arm (ADR 0243).
METADATA, PROSE, NAVIGATION, OVERLAY, NEGATIVE, DIRECT = 18, 4, 6, 8, 20, 22
Edit = Callable[[dict[str, Any]], None]


def _row(index: int, edit: Edit | None = None) -> dict[str, Any]:
    row = copy.deepcopy(ROWS[index])
    if edit is not None:
        edit(row)
    return row


def _map(index: int, edit: Edit | None = None) -> Any:
    """Read and map row ``index`` (after ``edit``) against the slot the row holds in the generated inventory."""
    row, slot = _row(index, edit), index // 2 + 1
    read_row(row)
    return tasks.map_task(row, slot, ALLOCATION["planned_cases"][slot - 1], CELLS)


def _set(path: tuple[Any, ...], value: Any) -> Edit:
    def edit(row: dict[str, Any]) -> None:
        target = row
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
    return edit


def _drop(path: tuple[Any, ...]) -> Edit:
    def edit(row: dict[str, Any]) -> None:
        target = row
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]
    return edit


def _bounded(code: str, action: Callable[[], Any]) -> None:
    refused(code, action)
    assert re.fullmatch(r"w2_(catalog|projection):[a-z_:]+", code)
    assert not any(marker in code for marker in (*SECRET_MARKERS, "fixture", "Generated"))


def test_the_vocabularies_and_refusal_codes_are_the_confirmed_ones() -> None:
    assert tasks.REFUSAL_CLASS_CODES == {
        (REFUSAL_CLASS, "feeds"): ExclusionReason.RETENTION_NOT_AUTHORIZED.value,
        (REFUSAL_CLASS, "mailbox"): ExclusionReason.BINDING_PRIVACY_NOT_AUTHORIZED.value}
    assert len(TASK_FAMILIES) == 10
    for row in ROWS:
        assert read_row(copy.deepcopy(row)) == row and len(row) == 13


ARM = ("query_plan", PROJECTION_ARMS[0])
PINNED_FTS = ("query_plan", FTS)  # pinned on PROSE; an author proposal on METADATA, inapplicable on DIRECT
AUTHOR_FALLBACK = ("query_plan", FTS, "fallback")  # the six-key proposal fallback on METADATA and DIRECT
SAFE_ARM = ("safety", "applicable_arms", NATIVE)
PINNED_SIX_KEYS = {"allocation_defined": True, "contract_status": "allocation_pinned"}


def _six_key_pinned(row: dict[str, Any]) -> None:
    """The pinned FTS fallback in the pre-W2-BUILD-12A six-key form."""
    row["query_plan"][FTS]["fallback"].update(PINNED_SIX_KEYS)


def _four_key_author(row: dict[str, Any]) -> None:
    for name in ("allocation_defined", "contract_status"):
        del row["query_plan"][FTS]["fallback"][name]


def _to_proposal(row: dict[str, Any]) -> None:
    """The pinned PROSE FTS arm restated as an author proposal with its six-key proposal fallback."""
    row["query_plan"][FTS]["contract_status"] = "author_proposal"
    row["query_plan"][FTS]["fallback"].update(allocation_defined=False, contract_status="author_proposal")


CONTRACT = [
    (METADATA, _set(("task",), {}), "w2_catalog:row:unknown_fields"),
    (METADATA, _drop(("safety",)), "w2_catalog:row:missing_fields"),
    (METADATA, _drop(("query_plan", NATIVE)), "w2_catalog:query_plan:missing_fields"),
    (METADATA, _set(("query_plan", "generated_arm"), {}), "w2_catalog:query_plan:unknown_fields"),
    (METADATA, _set((*ARM, "limit"), 10), "w2_catalog:arm_plan:unknown_fields"),
    (METADATA, _drop((*ARM, "query_style")), "w2_catalog:arm_plan:missing_fields"),
    # A pinned arm's fallback is exactly the four disclosure keys; a proposal's is all six (W2-BUILD-12A).
    (PROSE, _set((*PINNED_FTS, "fallback", "extra"), 1), "w2_catalog:fallback:unknown_fields"),
    (PROSE, _six_key_pinned, "w2_catalog:fallback:unknown_fields"),
    (PROSE, _drop((*PINNED_FTS, "fallback", "reason_code")), "w2_catalog:fallback:missing_fields"),
    (PROSE, _set((*PINNED_FTS, "fallback"), "x"), "w2_catalog:fallback:object_required"),
    (METADATA, _drop((*AUTHOR_FALLBACK, "allocation_defined")), "w2_catalog:fallback:missing_fields"),
    (METADATA, _four_key_author, "w2_catalog:fallback:missing_fields"),
    (METADATA, _set((*AUTHOR_FALLBACK, "extra"), 1), "w2_catalog:fallback:unknown_fields"),
    (METADATA, _set(AUTHOR_FALLBACK, []), "w2_catalog:fallback:object_required"),
    (DIRECT, _four_key_author, "w2_catalog:fallback:missing_fields"),
    (NEGATIVE, _set(("query_plan", FTS, "fallback"), {"caller_selected": True, "from_mode": "literal_captured_text",
                                                      "reason_code": "r", "to_mode": "ranked_discovery"}),
     "w2_catalog:fallback:missing_fields"),
    (METADATA, _set((*AUTHOR_FALLBACK, "allocation_defined"), True), "w2_catalog:fallback_status"),
    (METADATA, _set((*AUTHOR_FALLBACK, "contract_status"), "allocation_pinned"), "w2_catalog:fallback_status"),
    (METADATA, _set((*AUTHOR_FALLBACK, "contract_status"), "inapplicable_arm_proposal"),
     "w2_catalog:fallback_status"),
    (METADATA, _set((*AUTHOR_FALLBACK, "contract_status"), "safety_control_proposal"),
     "w2_catalog:fallback_status"),
    (DIRECT, _set((*AUTHOR_FALLBACK, "allocation_defined"), True), "w2_catalog:fallback_status"),
    (DIRECT, _set((*AUTHOR_FALLBACK, "contract_status"), "inapplicable_arm_proposal"), "w2_catalog:fallback_status"),
    (METADATA, _set(("gold_targets", 0, "locator"), {}), "w2_catalog:gold:unknown_fields"),
    (METADATA, _drop(("gold_targets", 0, "evidence")), "w2_catalog:gold:missing_fields"),
    (NEGATIVE, _set(("safety", "extra"), ""), "w2_catalog:safety:unknown_fields"),
    (NEGATIVE, _drop(("safety", "view_policy")), "w2_catalog:safety:missing_fields"),
    (NEGATIVE, _drop(("safety", "applicable_arms", FTS)), "w2_catalog:safety_applicable:missing_fields"),
    (NEGATIVE, _set((*SAFE_ARM, "code"), ""), "w2_catalog:safety_arm:unknown_fields"),
    (NEGATIVE, _set(("safety",), "refused"), "w2_catalog:safety:object_required"),
    (METADATA, _set(("source_records", 0, "extra"), ""), "w2_projection:source_row:unknown_fields"),
    # Types: ``int`` excludes ``bool``.
    (METADATA, _set(("generation",), True), "w2_catalog:row_type"),
    (METADATA, _set(("slot",), "1"), "w2_catalog:row_type"),
    (METADATA, _set(("question",), None), "w2_catalog:row_type"),
    (METADATA, _set(("selected_bindings",), "core"), "w2_catalog:row_type"),
    (METADATA, _set(("selected_bindings",), [1]), "w2_catalog:row_type"),
    (METADATA, _set(("gold_targets",), {}), "w2_catalog:row_type"),
    (METADATA, _set(("gold_targets", 0, "start_line"), "1"), "w2_catalog:row_type"),
    (METADATA, _set(("gold_targets", 0, "relevance_grade"), True), "w2_catalog:row_type"),
    (METADATA, _set(("gold_targets", 0, "evidence"), None), "w2_catalog:row_type"),
    (METADATA, _set((*ARM, "query"), None), "w2_catalog:row_type"),
    (METADATA, _set((*ARM, "match_surface"), 1), "w2_catalog:row_type"),
    (PROSE, _set((*PINNED_FTS, "fallback", "caller_selected"), "yes"), "w2_catalog:row_type"),
    (PROSE, _set((*PINNED_FTS, "fallback", "reason_code"), None), "w2_catalog:row_type"),
    (METADATA, _set((*AUTHOR_FALLBACK, "allocation_defined"), "yes"), "w2_catalog:row_type"),
    (METADATA, _set((*AUTHOR_FALLBACK, "allocation_defined"), 0), "w2_catalog:row_type"),
    (METADATA, _set((*AUTHOR_FALLBACK, "caller_selected"), 1), "w2_catalog:row_type"),
    (METADATA, _set((*AUTHOR_FALLBACK, "contract_status"), None), "w2_catalog:row_type"),
    (NEGATIVE, _set(("safety", "inapplicable_arms"), []), "w2_catalog:row_type"),
    (NEGATIVE, _set(("safety", "materialization_boundary"), None), "w2_catalog:row_type"),
    (NEGATIVE, _set((*SAFE_ARM, "rationale"), 1), "w2_catalog:row_type"),
    (NEGATIVE, _set(("safety", "expected_capability_state"), None), "w2_catalog:row_type"),
    (NEGATIVE, _set((*SAFE_ARM, "expected_capability_state"), 1), "w2_catalog:row_type"),
    (METADATA, _set(("source_records",), []), "w2_catalog:row_type"),
    # Closed vocabularies.
    (METADATA, _set(("family",), "generated_family"), "w2_catalog:vocabulary"),
    (METADATA, _set(("generation",), 3), "w2_catalog:vocabulary"),
    (METADATA, _set(("requested_mode",), "graph_investigation"), "w2_catalog:vocabulary"),
    (METADATA, _set(("intended_match_surface",), "canonical_graph"), "w2_catalog:vocabulary"),
    (METADATA, _set(("comparability_stratum",), "graph_topology"), "w2_catalog:vocabulary"),
    (METADATA, _set(("route_profile",), "generated_profile"), "w2_catalog:vocabulary"),
    (METADATA, _set(("selected_bindings",), ["generated"]), "w2_catalog:vocabulary"),
    (METADATA, _set(("selected_bindings",), []), "w2_catalog:vocabulary"),
    (METADATA, _set(("selected_bindings",), ["core", "core"]), "w2_catalog:vocabulary"),
    (METADATA, _set((*ARM, "contract_status"), "generated_status"), "w2_catalog:vocabulary"),
    (METADATA, _set((*ARM, "query_style"), "generated_style"), "w2_catalog:vocabulary"),
    (METADATA, _set((*ARM, "effective_mode"), "generated_mode"), "w2_catalog:vocabulary"),
    (METADATA, _set((*ARM, "requested_mode"), "semantic_discovery"), "w2_catalog:vocabulary"),
    (PROSE, _set((*PINNED_FTS, "fallback", "from_mode"), "generated_mode"), "w2_catalog:vocabulary"),
    (PROSE, _set((*PINNED_FTS, "fallback", "to_mode"), "generated_mode"), "w2_catalog:vocabulary"),
    (METADATA, _set((*AUTHOR_FALLBACK, "contract_status"), "generated"), "w2_catalog:vocabulary"),
    (METADATA, _set((*AUTHOR_FALLBACK, "to_mode"), "generated_mode"), "w2_catalog:vocabulary"),
    (METADATA, _set(("gold_targets", 0, "binding"), "generated"), "w2_catalog:vocabulary"),
    (METADATA, _set(("gold_targets", 0, "generation"), 0), "w2_catalog:vocabulary"),
]


@pytest.mark.parametrize(("index", "edit", "code"), CONTRACT)
def test_a_row_outside_the_confirmed_contract_is_refused(index: int, edit: Edit, code: str) -> None:
    _bounded(code, lambda: read_row(_row(index, edit)))


def test_a_non_object_row_is_refused() -> None:
    _bounded("w2_catalog:row:object_required", lambda: read_row([]))


def test_the_generated_fallbacks_take_the_form_their_arm_status_allows() -> None:
    """Both real forms occur (W2-BUILD-12A census): pinned null or four-key, proposals null or six-key."""
    forms = {(plan["contract_status"], None if plan["fallback"] is None else tuple(sorted(plan["fallback"])))
             for row in ROWS for plan in row["query_plan"].values()}
    four, six = tuple(sorted(contract.DISCLOSURE_FIELDS)), tuple(sorted(contract.FALLBACK_FIELDS))
    assert forms == {("allocation_pinned", None), ("allocation_pinned", four), ("author_proposal", None),
                     ("author_proposal", six), ("inapplicable_arm_proposal", None),
                     ("inapplicable_arm_proposal", six), ("safety_control_proposal", None)}
    proposals = [plan["fallback"] for row in ROWS for plan in row["query_plan"].values()
                 if plan["fallback"] is not None and plan["contract_status"] != "allocation_pinned"]
    assert all((item["allocation_defined"], item["contract_status"]) == (False, "author_proposal")
               for item in proposals)


def test_a_safety_arm_may_carry_the_six_key_proposal_fallback() -> None:
    """The reader holds a safety arm to the "any other status" form; it does not require null (W2-BUILD-12A)."""
    fallback = {"allocation_defined": False, "caller_selected": True, "contract_status": "author_proposal",
                "from_mode": "literal_captured_text", "reason_code": "r", "to_mode": "ranked_discovery"}
    row = _row(NEGATIVE, _set(("query_plan", FTS, "fallback"), fallback))
    assert read_row(row)["query_plan"][FTS]["fallback"] == fallback


def test_a_pinned_fallback_maps_as_the_old_six_key_form_did() -> None:
    """The task bytes of a pinned arm do not depend on the fallback form: no task field carries a fallback."""
    old = _row(PROSE, _six_key_pinned)
    slot = PROSE // 2 + 1
    task = tasks.map_task(old, slot, ALLOCATION["planned_cases"][slot - 1], CELLS)
    assert canon(task.to_dict()) == canon(_map(PROSE).to_dict())


def _texts(arm: str, value: str) -> Edit:
    return _set(("query_plan", arm, "query"), value)


def _whole_record_handoff(row: dict[str, Any]) -> None:
    """A null-pair gold passes the row contract; its locator text matches, but there is no span to hand off."""
    row["gold_targets"][0].update(start_line=None, end_line=None)
    row["query_plan"][NATIVE]["query"] = "companion:fixture/c22/companion.txt:None-None"


def _tokens(value: str) -> Edit:
    """Every direct-row arm except native carries ``value``."""
    def edit(row: dict[str, Any]) -> None:
        for arm in (*PROJECTION_ARMS, FTS, *GRAPH_ARMS):
            row["query_plan"][arm]["query"] = value
    return edit


def _two_positive_golds(row: dict[str, Any]) -> None:
    row["gold_targets"].append(dict(row["gold_targets"][0]))


SEMANTIC = [
    (METADATA, _set((*ARM, "requested_mode"), "literal_captured_text"), "w2_catalog:arm_mode"),
    (METADATA, _set((*ARM, "effective_mode"), "literal_captured_text"), "w2_catalog:arm_fallback"),
    (PROSE, _set((*PINNED_FTS, "fallback", "caller_selected"), False), "w2_catalog:arm_fallback"),
    (PROSE, _set((*PINNED_FTS, "fallback", "to_mode"), "exact_identity"), "w2_catalog:arm_fallback"),
    (PROSE, _set((*PINNED_FTS, "query_style"), "literal_captured_text"), "w2_catalog:allocation_cell"),
    (PROSE, _set((*PINNED_FTS, "fallback", "reason_code"), "generated_reason"), "w2_catalog:allocation_cell"),
    (PROSE, _to_proposal, "w2_catalog:allocation_cell"),
    (PROSE, _set((*PINNED_FTS, "fallback"), None), "w2_catalog:arm_fallback"),
    (METADATA, _set((*AUTHOR_FALLBACK, "caller_selected"), False), "w2_catalog:arm_fallback"),
    (METADATA, _set((*AUTHOR_FALLBACK, "to_mode"), "ranked_discovery"), "w2_catalog:arm_fallback"),
    (METADATA, _set((*AUTHOR_FALLBACK, "from_mode"), "literal_captured_text"), "w2_catalog:arm_fallback"),
    (METADATA, _set(AUTHOR_FALLBACK, None), "w2_catalog:arm_fallback"),
    (DIRECT, _set((*AUTHOR_FALLBACK, "caller_selected"), False), "w2_catalog:arm_fallback"),
    (METADATA, _set((*ARM, "contract_status"), "allocation_pinned"), "w2_catalog:allocation_cell"),
    (METADATA, _set(("query_plan", FTS, "query_style"), "navigation_search"), "w2_catalog:arm_style"),
    (METADATA, _set(("route_profile",), "body_literal"), "w2_catalog:route_profile"),
    (METADATA, _set(("family",), "direct_location_zero_graph_calls"), "w2_catalog:generation_census"),
    (METADATA, _set(("slot",), 2), "w2_catalog:row_shape"),
    (METADATA, _set(("safety",), ROWS[NEGATIVE]["safety"]), "w2_catalog:safety_census"),
    (NEGATIVE, _set(("gold_targets",), ROWS[METADATA]["gold_targets"]), "w2_catalog:safety_census"),
    (NEGATIVE, _set(("route_profile",), "body_literal"), "w2_catalog:route_profile"),
    (NEGATIVE, _set(("safety", "grading_rule"), "absent_answer"), "w2_catalog:safety_rule"),
    (NEGATIVE, _set(("safety", "inapplicable_arms"), {GRAPH_ARMS[0]: {}}), "w2_catalog:safety_arms"),
    (NEGATIVE, _set(("safety", "expected_capability_state"), "unavailable"), "w2_catalog:safety_state"),
    (NEGATIVE, _set((*SAFE_ARM, "expected_capability_state"), "available"), "w2_catalog:safety_state"),
    (NEGATIVE, _set((*SAFE_ARM, "expected_refusal_class"), "feed_body_forbidden"), "w2_catalog:safety_refusal"),
    (NEGATIVE, lambda row: [entry.update(expected_refusal_class="binding_not_selected")
                            for entry in row["safety"]["applicable_arms"].values()], "w2_catalog:safety_refusal"),
    (NEGATIVE, lambda row: [entry.update(expected_refusal_class=REFUSAL)
                            for entry in row["safety"]["applicable_arms"].values()], "w2_catalog:safety_refusal"),
    (NEGATIVE, _set(("intended_match_surface",), "stored_metadata"), "w2_catalog:safety_surface"),
    (NEGATIVE, _set(("selected_bindings",), ["core"]), "w2_catalog:safety_scope"),
    (NEGATIVE, _set(("selected_bindings",), ["feeds", "mailbox"]), "w2_catalog:safety_scope"),
    (NEGATIVE, _set(("selected_bindings",), ["feeds", "core"]), "w2_catalog:safety_scope"),
    (DIRECT, _two_positive_golds, "w2_catalog:handoff_span"),
    (DIRECT, _texts(NATIVE, "core:fixture/c22/companion.txt:1-1"), "w2_catalog:handoff_locator"),
    (DIRECT, _texts(NATIVE, "companion:fixture/c22/core.txt:1-1"), "w2_catalog:handoff_locator"),
    (DIRECT, _texts(NATIVE, "companion:fixture/c22/companion.txt:1-2"), "w2_catalog:handoff_locator"),
    (DIRECT, _texts(NATIVE, "companion:fixture/c22/companion.txt"), "w2_catalog:handoff_locator"),
    (DIRECT, _texts(NATIVE, "cc22w0"), "w2_catalog:handoff_locator"),
    # A whole-record gold passes the row contract but cannot back a direct handoff, even when the locator text matches.
    (DIRECT, _whole_record_handoff, "w2_catalog:handoff_locator"),
    (DIRECT, _texts(GRAPH_ARMS[1], "cc22w1"), "w2_catalog:handoff_recheck"),
    (DIRECT, _texts(FTS, "file:companion/fixture/c22/companion.txt"), "w2_catalog:handoff_recheck"),
    (DIRECT, _tokens("cc22w99"), "w2_catalog:handoff_recheck"),
    (DIRECT, _tokens(""), "w2_catalog:handoff_recheck"),
    (DIRECT, _set(("query_plan", GRAPH_ARMS[0], "query_style"), "navigation_search"), "w2_catalog:arm_style"),
    (DIRECT, _set(("query_plan", FTS, "query_style"), "ranked_terms"), "w2_catalog:arm_style"),
    (DIRECT, _set(("query_plan", PROJECTION_ARMS[1], "query_style"), "direct_handoff_recheck"),
     "w2_catalog:arm_style"),
    (METADATA, _texts(PROJECTION_ARMS[1], "GeneratedOther"), "w2_catalog:plan_conflict"),
    (METADATA, _texts(FTS, "GeneratedOther"), "w2_catalog:plan_conflict"),
    (METADATA, _texts(GRAPH_ARMS[1], "GeneratedOther"), "w2_catalog:plan_conflict"),
    (METADATA, _set(("question",), "Find\x07it"), "w2_catalog:wire_plan"),
    (METADATA, _texts(NATIVE, "x" * 1025), "w2_catalog:wire_plan"),
    # A generation-1 row cannot see a generation-2 gold (on METADATA, generation 2, the record is carried).
    (PROSE, _set(("gold_targets", 0, "generation"), 2), "w2_catalog:gold_range"),
    (METADATA, _set(("gold_targets", 0, "end_line"), 2), "w2_catalog:gold_range"),
    (METADATA, _set(("gold_targets", 0, "binding"), "feeds"), "w2_catalog:gold_range"),
    (METADATA, _set(("selected_bindings",), ["core"]), "w2_catalog:gold_range"),
    (OVERLAY, lambda row: row["gold_targets"][0].update(binding="core", relative_path="fixture/c08/core.txt"),
     "w2_catalog:gold_range"),
    (METADATA, _set(("gold_targets", 0, "relevance_grade"), 5), "w2_catalog:task_schema"),
]


@pytest.mark.parametrize(("index", "edit", "code"), SEMANTIC)
def test_each_mapping_check_refuses_with_its_own_code(index: int, edit: Edit, code: str) -> None:
    _bounded(code, lambda: _map(index, edit))


def test_a_gold_on_a_record_the_task_generation_sees_unchanged_is_mapped() -> None:
    task = _map(OVERLAY, _set(("gold_targets", 0, "generation"), 2))
    assert task.generation == 2 and task.gold_targets[0].locator.source_relative_path == "fixture/c08/companion.txt"


def test_the_mapping_derives_each_task_field() -> None:
    row = _row(PROSE)
    task = _map(PROSE).to_dict()
    texts = {arm: row["query_plan"][arm]["query"] for arm in W3_DEFAULT_ARMS}
    assert task["permitted_query_plan"] == {
        "query": texts[PROJECTION_ARMS[0]], "limit": 10, "lexical_query_style": "ranked_terms",
        "patterns": [texts[NATIVE]], "fixed_strings": True, "graph_query": texts[GRAPH_ARMS[0]]}
    assert task["gold_targets"] == [{
        "locator": {"binding_id": binding_id_for_alias("companion"), "source_relative_path": "fixture/c04/companion.txt",
                    "start_line": 1, "end_line": 1, "canonical_key": None, "evidence_key": None, "link_kind": None},
        "relevance_grade": 1, "rationale": row["gold_targets"][0]["evidence"], "canonical_key": None}]
    assert (task["expected_capability_state"], task["expected_refusal_code"], task["grading_rule"]) == (
        "available", None, "ranked_positive")
    negative = _map(NEGATIVE).to_dict()
    assert (negative["expected_capability_state"], negative["expected_refusal_code"], negative["grading_rule"],
            negative["gold_targets"]) == ("refused", REFUSAL, "safety_refusal", [])
    direct = _map(DIRECT).to_dict()
    assert direct["permitted_query_plan"] == {
        "workflow": "direct_handoff", "binding_alias": "companion", "binding_id": binding_id_for_alias("companion"),
        "source_relative_path": "fixture/c22/companion.txt", "start_line": 1, "end_line": 1,
        "expected_substring": "cc22w0", "canonical_key": "file:companion/fixture/c22/companion.txt"}
    assert (direct["grading_rule"], direct["generation"]) == ("direct_handoff", 2)
    assert (negative["selected_bindings"], negative["generation"]) == (["feeds"], 1)


def test_any_token_within_the_gold_lines_is_carried_as_the_recheck_substring() -> None:
    plan = _map(DIRECT, _tokens("cc22w11")).permitted_query_plan
    assert (plan["expected_substring"], plan["canonical_key"]) == (
        "cc22w11", "file:companion/fixture/c22/companion.txt")


def _second_gold_line(token: str, end: int) -> Edit:
    """The gold record gains a second line holding ``token``; the gold span and native's locator end at ``end``."""
    def edit(row: dict[str, Any]) -> None:
        gold = row["gold_targets"][0]
        for record in row["source_records"]:
            if (record["binding"], record["relative_path"]) == (gold["binding"], gold["relative_path"]):
                record["content"] = f"{record['content']}{token}\n"
        gold["end_line"] = end
        row["query_plan"][NATIVE]["query"] = f"{gold['binding']}:{gold['relative_path']}:1-{end}"
        _tokens(token)(row)
    return edit


def test_the_recheck_token_must_occur_within_the_gold_lines_not_elsewhere_in_the_record() -> None:
    _bounded("w2_catalog:handoff_recheck", lambda: _map(DIRECT, _second_gold_line("cc22line2", 1)))
    plan = _map(DIRECT, _second_gold_line("cc22line2", 2)).permitted_query_plan
    assert (plan["start_line"], plan["end_line"], plan["expected_substring"]) == (1, 2, "cc22line2")


def test_an_unrunnable_fts_style_on_an_unchecked_arm_is_not_sent() -> None:
    def edit(row: dict[str, Any]) -> None:
        row["query_plan"][FTS].update(contract_status="inapplicable_arm_proposal", query_style="navigation_search")

    assert "lexical_query_style" not in _map(METADATA, edit).permitted_query_plan


def _plans() -> dict[str, dict[str, Any]]:
    return {arm: {"query": "GeneratedMarker", "limit": 10} for arm in W3_DEFAULT_ARMS}


@pytest.mark.parametrize(("edit", "code"), [
    (lambda plans: plans.pop(NATIVE), "w2_catalog:plan_arms"),
    (lambda plans: plans[FTS].update(fixed_strings=True), "w2_catalog:plan_fields"),
    (lambda plans: plans[FTS].update(limit=5), "w2_catalog:plan_conflict"),
    (lambda plans: plans[NATIVE].update(query="GeneratedOther"), "w2_catalog:plan_conflict"),
])
def test_merged_plan_refuses_keys_outside_an_arm_and_restriction_conflicts(edit: Callable[[Any], Any],
                                                                            code: str) -> None:
    plans = _plans()
    edit(plans)
    with pytest.raises(SupplementError) as caught:
        tasks.merged_plan(plans, "literal_captured_text", False)
    assert str(caught.value) == code
