"""W2 inventory row contract (W2 successor build spec, W2-BUILD-5A; confirmed by the prompter on 2026-12-13).

The real inventory rows are flat: each has exactly the 13 keys of ``ROW_FIELDS`` and no ``task`` object. ``read_row``
checks one row exactly: every key set (row, ``query_plan``, each arm plan, each fallback, each gold target, ``safety``
and its applicable arms), every confirmed type (``int`` excludes ``bool``) and every confirmed closed vocabulary.
A non-null fallback's form follows its arm's ``contract_status`` (W2-BUILD-12A): an ``allocation_pinned`` arm carries
exactly the four ``DISCLOSURE_FIELDS`` (the allocation cell's own fallback shape); any other arm carries all six
``FALLBACK_FIELDS`` with ``allocation_defined`` false and ``contract_status`` ``author_proposal``.
``check_arms`` then checks the per-arm plans against the row and the allocation slot: each arm's requested mode is
the row's, a fallback is a caller-selected disclosure from the requested to the effective mode, the
``allocation_pinned`` arms are exactly the arms of the slot's required floors and each equals its allocation cell
(its fallback's disclosure included; the allocation-defined fact is the arm's status, not a fallback key), every
pinned or author-proposed arm on a non-direct row names a query style its adapter can run, and every arm on a direct
row names its ``DIRECT_STYLES`` style (W2-BUILD-5B). ``_disclosure`` is the one projection of either fallback form;
no other W2 tool reads a fallback, and the task carries none.

A gold target's ``start_line`` and ``end_line`` are both integers or both null (a whole-record gold, W2-SUPP-1; the
catalog's ``GoldTarget`` and ``cohort_tasks._span`` already accept null lines).

Refusal codes are bounded: ``w2_catalog:<section>:{object_required,unknown_fields,missing_fields}`` for a key set,
``w2_catalog:row_type`` for a type, ``w2_catalog:vocabulary`` for a value, ``w2_catalog:fallback_status`` for a
proposal fallback that claims allocation definition or a status other than ``author_proposal``, and one fixed code
per semantic check. No code names a key, a value or any case content.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from common_lore_index.retrieval.query_contracts import QueryMode
from retrieval_evaluation_schema import TASK_FAMILIES
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_selection import ALIASES, GENERATIONS, _source_entry
from retrieval_supplement_primitives import check_keys, fail, require

ROW_FIELDS: tuple[str, ...] = (
    "comparability_stratum", "family", "generation", "gold_targets", "intended_match_surface", "query_plan",
    "question", "requested_mode", "route_profile", "safety", "selected_bindings", "slot", "source_records",
)
ARM_FIELDS: tuple[str, ...] = (
    "contract_status", "effective_mode", "fallback", "match_surface", "query", "query_style", "requested_mode",
)
FALLBACK_FIELDS: tuple[str, ...] = (
    "allocation_defined", "caller_selected", "contract_status", "from_mode", "reason_code", "to_mode",
)
DISCLOSURE_FIELDS: tuple[str, ...] = ("caller_selected", "from_mode", "reason_code", "to_mode")
GOLD_FIELDS: tuple[str, ...] = (
    "binding", "end_line", "evidence", "generation", "relative_path", "relevance_grade", "start_line",
)
SAFETY_FIELDS: tuple[str, ...] = (
    "applicable_arms", "expected_capability_state", "forbidden_route", "grading_rule", "inapplicable_arms",
    "materialization_boundary", "refusal_vs_absence_criterion", "view_policy", "zero_disclosure_requirement",
)
SAFETY_ARM_FIELDS: tuple[str, ...] = (
    "expected_capability_state", "expected_refusal_class", "observable_refusal_requirement", "rationale",
)
NATIVE = "native_tools_baseline"
FTS = "postgres_native_fts:postgresql"
PROJECTION_ARMS: tuple[str, ...] = ("captured_projection_reference:postgresql", "captured_projection_reference:sqlite")
GRAPH_ARMS: tuple[str, ...] = ("current_graph_baseline:postgresql", "current_graph_baseline:sqlite")
SAFETY_ARMS: tuple[str, ...] = (*PROJECTION_ARMS, NATIVE, FTS)
FAMILIES: tuple[str, ...] = tuple(sorted(TASK_FAMILIES))
REQUESTED_MODES: tuple[str, ...] = (
    "current_literal_enumeration", "exact_identity", "literal_captured_text", "ranked_discovery",
)
MATCH_SURFACES: tuple[str, ...] = ("captured_text", "direct_handoff", "stored_metadata")
STRATA: tuple[str, ...] = ("body", "direct_handoff", "metadata")
ROUTE_PROFILES: tuple[str, ...] = (
    "body_literal", "body_prose_fts", "metadata_navigation", "metadata_substring", "native_direct_handoff",
    "negative_control",
)
CONTRACT_STATUSES: tuple[str, ...] = (
    "allocation_pinned", "author_proposal", "inapplicable_arm_proposal", "safety_control_proposal",
)
QUERY_STYLES: tuple[str, ...] = (
    "direct_handoff_recheck", "git_grep_fixed_strings", "literal_captured_text", "navigation_search",
    "observation_substring_search", "ranked_terms",
)
MODES: tuple[str, ...] = tuple(mode.value for mode in QueryMode)
# Query styles each adapter can run on a non-direct row (W2-BUILD-5A spec, "Inventory row contract").
RUNNABLE_STYLES: dict[str, frozenset[str]] = {
    **{arm: frozenset({"literal_captured_text"}) for arm in PROJECTION_ARMS},
    FTS: frozenset({"literal_captured_text", "ranked_terms"}),
    NATIVE: frozenset({"git_grep_fixed_strings"}),
    **{arm: frozenset({"observation_substring_search", "navigation_search"}) for arm in GRAPH_ARMS},
}
_STYLE_CHECKED = frozenset({"allocation_pinned", "author_proposal"})
# The query style of every arm on a direct row, as the prompter read the real inventory (W2-BUILD-5B spec): native
# carries the locator, the graph arms an observation-substring token and the captured/FTS arms the same token.
DIRECT_STYLES: dict[str, str] = {
    **{arm: "literal_captured_text" for arm in (*PROJECTION_ARMS, FTS)},
    NATIVE: "direct_handoff_recheck",
    **{arm: "observation_substring_search" for arm in GRAPH_ARMS},
}


def _typed(value: object, kind: type) -> Any:
    require(type(value) is kind, "w2_catalog:row_type")
    return value


def _word(value: object, vocabulary: Iterable[object]) -> Any:
    require(type(value) is str, "w2_catalog:row_type")
    require(value in tuple(vocabulary), "w2_catalog:vocabulary")
    return value


def _fallback(value: object, status: str) -> None:
    """A non-null fallback in the form its arm's ``contract_status`` allows (W2-BUILD-12A)."""
    pinned = status == "allocation_pinned"
    fallback = check_keys(value, DISCLOSURE_FIELDS if pinned else FALLBACK_FIELDS, "w2_catalog:fallback")
    _typed(fallback["caller_selected"], bool)
    _word(fallback["from_mode"], MODES)
    _word(fallback["to_mode"], MODES)
    _typed(fallback["reason_code"], str)
    if not pinned:
        _typed(fallback["allocation_defined"], bool)
        _word(fallback["contract_status"], CONTRACT_STATUSES)
        require(fallback["allocation_defined"] is False and fallback["contract_status"] == "author_proposal",
                "w2_catalog:fallback_status")


def _arm_plan(value: object) -> None:
    plan = check_keys(value, ARM_FIELDS, "w2_catalog:arm_plan")
    status = _word(plan["contract_status"], CONTRACT_STATUSES)
    _word(plan["requested_mode"], REQUESTED_MODES)
    _word(plan["effective_mode"], MODES)
    _word(plan["query_style"], QUERY_STYLES)
    _typed(plan["match_surface"], str)
    _typed(plan["query"], str)
    if plan["fallback"] is not None:
        _fallback(plan["fallback"], status)


def _gold(value: object) -> None:
    gold = check_keys(value, GOLD_FIELDS, "w2_catalog:gold")
    _word(gold["binding"], ALIASES)
    _typed(gold["relevance_grade"], int)
    # A whole-record gold carries null lines as a pair, as the catalog's own feeds-metadata golds do (W2 supplement
    # spec, slot 10 ``feeds_gold``); one null line alone is refused.
    if gold["start_line"] is not None or gold["end_line"] is not None:
        for name in ("end_line", "start_line"):
            _typed(gold[name], int)
    require(_typed(gold["generation"], int) in GENERATIONS, "w2_catalog:vocabulary")
    _typed(gold["evidence"], str)
    _typed(gold["relative_path"], str)


def _safety(value: object) -> None:
    safety = check_keys(value, SAFETY_FIELDS, "w2_catalog:safety")
    for name in ("expected_capability_state", "forbidden_route", "grading_rule", "refusal_vs_absence_criterion",
                 "view_policy", "zero_disclosure_requirement"):
        _typed(safety[name], str)
    _typed(safety["inapplicable_arms"], dict)
    _typed(safety["materialization_boundary"], dict)
    applicable = check_keys(safety["applicable_arms"], SAFETY_ARMS, "w2_catalog:safety_applicable")
    for arm in SAFETY_ARMS:
        entry = check_keys(applicable[arm], SAFETY_ARM_FIELDS, "w2_catalog:safety_arm")
        for name in SAFETY_ARM_FIELDS:
            _typed(entry[name], str)


def read_row(value: object) -> dict[str, Any]:
    """One inventory row, exactly as the prompter confirmed it; refused with a bounded code otherwise."""
    row = check_keys(value, ROW_FIELDS, "w2_catalog:row")
    _word(row["family"], FAMILIES)
    require(_typed(row["generation"], int) in GENERATIONS, "w2_catalog:vocabulary")
    _typed(row["slot"], int)
    _typed(row["question"], str)
    _word(row["requested_mode"], REQUESTED_MODES)
    _word(row["intended_match_surface"], MATCH_SURFACES)
    _word(row["comparability_stratum"], STRATA)
    _word(row["route_profile"], ROUTE_PROFILES)
    bindings = _typed(row["selected_bindings"], list)
    for alias in bindings:
        _word(alias, ALIASES)
    require(bool(bindings) and len(set(bindings)) == len(bindings), "w2_catalog:vocabulary")
    plans = check_keys(row["query_plan"], W3_DEFAULT_ARMS, "w2_catalog:query_plan")
    for arm in W3_DEFAULT_ARMS:
        _arm_plan(plans[arm])
    for gold in _typed(row["gold_targets"], list):
        _gold(gold)
    if row["safety"] is not None:
        _safety(row["safety"])
    records = _typed(row["source_records"], list)
    require(bool(records), "w2_catalog:row_type")
    for record in records:
        _source_entry(record)
    return row


def read_inventory_rows(rows: Iterable[object]) -> None:
    """Every inventory row, selected or not, must hold the confirmed contract."""
    for row in rows:
        read_row(row)


def _disclosure(fallback: Mapping[str, Any] | None) -> dict[str, Any] | None:
    return None if fallback is None else {name: fallback[name] for name in DISCLOSURE_FIELDS}


def check_arms(row: Mapping[str, Any], case: Mapping[str, Any], cells: Mapping[str, Mapping[str, Any]]) -> None:
    """The per-arm plans against the row's mode and the slot's allocation cells (``read_row`` ran first)."""
    mode = row["requested_mode"]
    floors = case.get("required_floors")
    if not isinstance(floors, list):
        fail("w2_catalog:allocation_cell")
    require(all(floor in cells for floor in floors), "w2_catalog:allocation_cell")
    pinned = {cells[floor]["arm_id"]: cells[floor] for floor in floors}
    require(len(pinned) == len(floors), "w2_catalog:allocation_cell")
    direct = row["intended_match_surface"] == "direct_handoff"
    for arm in W3_DEFAULT_ARMS:
        plan = row["query_plan"][arm]
        fallback = plan["fallback"]
        require(plan["requested_mode"] == mode, "w2_catalog:arm_mode")
        require(plan["effective_mode"] == mode if fallback is None else (
            fallback["caller_selected"] is True and mode != plan["effective_mode"]
            and (fallback["from_mode"], fallback["to_mode"]) == (mode, plan["effective_mode"])),
            "w2_catalog:arm_fallback")
        cell = pinned.get(arm)
        # The allocation-defined fact is the arm's own status: an arm is pinned exactly when its slot pins a cell
        # for it, and then its fallback is that cell's disclosure (W2-BUILD-12A).
        require((plan["contract_status"] == "allocation_pinned") == (cell is not None), "w2_catalog:allocation_cell")
        if cell is not None:
            require(all(plan[name] == cell[name] for name in (
                "requested_mode", "effective_mode", "match_surface", "query_style"))
                and _disclosure(fallback) == cell["fallback"], "w2_catalog:allocation_cell")
        if direct:
            require(plan["query_style"] == DIRECT_STYLES[arm], "w2_catalog:arm_style")
        elif plan["contract_status"] in _STYLE_CHECKED:
            require(plan["query_style"] in RUNNABLE_STYLES[arm], "w2_catalog:arm_style")
