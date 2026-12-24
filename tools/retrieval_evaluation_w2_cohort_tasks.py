"""W2 inventory-to-catalog mapping (W2 successor build spec, W2-BUILD-5, W2-BUILD-5A and W2-BUILD-5B; pins the
task-ID rule, the mapping, the direct-row graph file key and the safety refusal-class codes).

**Row contract.** Every inventory row must hold the flat 13-key contract the prompter confirmed
(``retrieval_evaluation_w2_cohort_rows``); a row with a missing or extra key, a wrong type or a value outside a
confirmed vocabulary is refused with a bounded code that names no key, value or case content.

**Task-ID rule.** ``task_id`` is ``w2-matched-<slot, two digits>``, ``split`` is ``held_out``, ``graph_id`` is
``mixed-v1``, ``source_path_prefix`` is ``None``, ``selected_bindings`` comes from the row and
``comparator_exposure`` is the binding's fixed mapping.

**Per-arm plans.** Each arm's wire plan is derived from its ``query_plan`` entry: the two captured-projection arms and
FTS send ``query`` (FTS adds ``lexical_query_style`` when its style is one FTS runs), native sends its text as its one
fixed-string pattern and the graph arms send theirs as ``graph_query``; every arm carries ``limit`` 10. On a direct
row every arm carries ``workflow`` ``direct_handoff``. Native's text is a locator
``<binding alias>:<relative path>:<start>-<end>`` that must equal the single positive gold target; the other five
arms share one identifier token that must occur within those lines. Native carries the gold span with the token as
``expected_substring``; the graph arms carry ``graph_file_key`` of the gold's binding and path as ``canonical_key``
(never the token). The six are merged into one
``permitted_query_plan``; a key with two values, or a merged plan whose restriction to an arm's allowed keys (what
the request projection sends that arm) is not that arm's plan, is a plan conflict. Each restriction must then pass
the request decoder's plan check.

**Generation census and gold range.** A task's family, generation and route profile must equal its allocation
slot's, and its row must have a source record at that generation in a selected binding (generation 1 carried into
generation 2, as the projection does). Every gold target, and the direct-handoff span, must name a selected binding,
an existing ``(generation, binding, path)`` of the row's own records, and lines within that record at the task's
generation (lines are ``\\n``-separated; a final newline ends the last line).

**Safety refusal code.** A negative-control row's ``expected_refusal_class`` is a label, not an adapter code. The
pinned ``REFUSAL_CLASS_CODES`` maps (class, selected binding) to the one code all four applicable arms emit for a
body-text route on that metadata-only binding; an unknown class, or a selection other than exactly one mapped
binding, is refused.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath
from typing import Any

from common_lore_index.graph.keys import GraphKeyError, file_key, parse_key
from common_lore_index.retrieval.query_contracts import CapabilityState
from retrieval_evaluation_matched_binding import _EXPOSURES, CATALOG_SCHEMA
from retrieval_evaluation_mixed_policy import MIXED_V1_ALIAS_BY_BINDING_ID, MIXED_V1_GRAPH_ID, binding_id_for_alias
from retrieval_evaluation_mixed_request import _plan_keys, _query_plan, _wire_text
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_cohort_rows import (
    FTS,
    GRAPH_ARMS,
    NATIVE,
    PROJECTION_ARMS,
    RUNNABLE_STYLES,
    check_arms,
    read_inventory_rows,
)
from retrieval_evaluation_w2_selection import SLOTS, _source_entry
from retrieval_supplement_primitives import canonical_bytes, fail, require

TASK_ID_PREFIX = "w2-matched-"
PLAN_LIMIT = 10
_DIRECT = "direct_handoff"
# (expected_refusal_class, the one selected binding) -> the code the captured-projection (both backends), native and
# FTS arms all emit for a body route on that binding under ``build_mixed_v1_projection_policy`` (W2-BUILD-5B spec,
# "Direct-row and safety-code readings"). Values are ``projection_policy.ExclusionReason`` values, kept literal so the
# W2 closure does not grow by the projection-policy import chain; a unit test binds the two and runs the real
# adapters' refusal path. ``feeds`` is metadata-only (retention is checked before the feed-body rule); ``mailbox`` is
# private-memory (binding privacy is checked before retention).
REFUSAL_CLASS_CODES: dict[tuple[str, str], str] = {
    ("policy_forbidden_body_route", "feeds"): "retention_not_authorized",
    ("policy_forbidden_body_route", "mailbox"): "binding_privacy_not_authorized",
}
_HANDOFF_TOKEN_ARMS: tuple[str, ...] = (*PROJECTION_ARMS, FTS, *GRAPH_ARMS)
Documents = dict[tuple[int, str, str], bytes]


def graph_file_key(alias: str, relative_path: str) -> str:
    """The file-node canonical key the mixed-v1 graph assigns to the ``(binding alias, relative path)`` record.

    Multi-source capture prefixes each observation path with its binding alias and the file family keys the file
    observation with ``file_key`` of that path. A path ``file_key`` would normalize (``.``, ``..``, empty or
    backslash components) is refused, so two distinct records never share one key.
    """
    joined = f"{alias}/{relative_path}"
    try:
        key = file_key(joined)
        exact = parse_key(key).path == joined
    except GraphKeyError:
        fail("w2_catalog:handoff_key")
    require(exact, "w2_catalog:handoff_key")
    return key


def task_id(slot: int) -> str:
    """The pinned task-ID rule."""
    return f"{TASK_ID_PREFIX}{slot:02d}"


def row_documents(row: Mapping[str, Any]) -> Documents:
    """The row's own ``(generation, binding, path)`` records, generation 1 carried into generation 2."""
    records = row.get("source_records")
    if not isinstance(records, list) or not records:
        fail("w2_catalog:row_shape")
    documents: Documents = {}
    for record in records:
        alias, path, generation, raw = _source_entry(record)
        key = generation, alias, path.as_posix()
        require(documents.get(key, raw) == raw, "w2_catalog:conflicting_source")
        documents[key] = raw
    for (generation, alias, name), raw in tuple(documents.items()):
        if generation == 1:
            documents.setdefault((2, alias, name), raw)
    return documents


def _lines(raw: bytes) -> int:
    return raw.count(b"\n") + (0 if raw.endswith(b"\n") else 1)


def _span(locator: Mapping[str, Any], generation: int, bindings: Sequence[str], documents: Documents) -> None:
    """A locator must resolve to a selected binding, an existing record of the row, and lines inside it."""
    binding = locator.get("binding_id")
    alias = MIXED_V1_ALIAS_BY_BINDING_ID.get(binding) if type(binding) is str else None
    path = locator.get("source_relative_path")
    require(alias is not None and alias in bindings and type(path) is str
            and PurePosixPath(path).as_posix() == path, "w2_catalog:gold_range")
    raw = documents.get((generation, str(alias), str(path)))
    if raw is None:
        fail("w2_catalog:gold_range")
    start, end = locator.get("start_line"), locator.get("end_line")
    if start is None:
        require(end is None, "w2_catalog:gold_range")
        return
    require(type(start) is int and 1 <= start and (end is None or (type(end) is int and start <= end))
            and (end if end is not None else start) <= _lines(raw), "w2_catalog:gold_range")


def merged_plan(plans: object, mode: str, direct: bool) -> dict[str, Any]:
    """One ``permitted_query_plan`` whose restriction to each arm's allowed keys is exactly that arm's plan."""
    if not isinstance(plans, dict) or set(plans) != set(W3_DEFAULT_ARMS):
        fail("w2_catalog:plan_arms")
    merged: dict[str, Any] = {}
    for arm in W3_DEFAULT_ARMS:
        plan = plans[arm]
        required, allowed = _plan_keys(arm, mode, direct)
        require(isinstance(plan, dict) and required <= plan.keys() <= allowed, "w2_catalog:plan_fields")
        for key, value in plan.items():
            require(merged.get(key, value) == value and type(merged.get(key, value)) is type(value),
                    "w2_catalog:plan_conflict")
            merged[key] = value
    for arm in W3_DEFAULT_ARMS:
        _, allowed = _plan_keys(arm, mode, direct)
        require({key: value for key, value in merged.items() if key in allowed} == plans[arm],
                "w2_catalog:plan_conflict")
    require(bool(merged), "w2_catalog:plan_fields")
    return merged


def gold_target(gold: Mapping[str, Any], generation: int, bindings: Sequence[str],
                documents: Documents) -> dict[str, Any]:
    """A real gold target in the ``GoldTarget`` mapping form; its record must be the one the task sees."""
    alias, path = gold["binding"], gold["relative_path"]
    own = documents.get((gold["generation"], alias, path))
    require(gold["generation"] <= generation and own is not None
            and documents.get((generation, alias, path)) == own, "w2_catalog:gold_range")
    locator = {"binding_id": binding_id_for_alias(alias), "source_relative_path": path,
               "start_line": gold["start_line"], "end_line": gold["end_line"],
               "canonical_key": None, "evidence_key": None, "link_kind": None}
    _span(locator, generation, bindings, documents)
    return {"locator": locator, "relevance_grade": gold["relevance_grade"], "rationale": gold["evidence"],
            "canonical_key": None}


def _direct_plans(row: Mapping[str, Any], generation: int, documents: Documents) -> dict[str, dict[str, Any]]:
    """Native's locator must be the single positive gold; the shared token must occur within the gold lines."""
    texts = {arm: row["query_plan"][arm]["query"] for arm in W3_DEFAULT_ARMS}
    positive = [gold for gold in row["gold_targets"] if gold["relevance_grade"] > 0]
    require(len(positive) == 1, "w2_catalog:handoff_span")
    gold = positive[0]
    alias, path, start, end = gold["binding"], gold["relative_path"], gold["start_line"], gold["end_line"]
    # A whole-record (null-line) gold has no span to hand off to.
    require(type(start) is int and type(end) is int and texts[NATIVE] == f"{alias}:{path}:{start}-{end}",
            "w2_catalog:handoff_locator")
    tokens = {texts[arm] for arm in _HANDOFF_TOKEN_ARMS}
    raw = documents.get((generation, alias, path))
    if raw is None or len(tokens) != 1:
        fail("w2_catalog:handoff_recheck")
    token = tokens.pop()
    span = b"\n".join(raw.split(b"\n")[start - 1:end])
    require(token != "" and token.encode("utf-8") in span, "w2_catalog:handoff_recheck")
    key = graph_file_key(alias, path)
    plans: dict[str, dict[str, Any]] = {arm: {"workflow": _DIRECT} for arm in W3_DEFAULT_ARMS}
    plans[NATIVE].update({
        "binding_alias": alias, "binding_id": binding_id_for_alias(alias), "source_relative_path": path,
        "start_line": start, "end_line": end, "expected_substring": token})
    for arm in GRAPH_ARMS:
        plans[arm]["canonical_key"] = key
    return plans


def arm_plans(row: Mapping[str, Any], generation: int, documents: Documents) -> dict[str, dict[str, Any]]:
    """The six wire plans derived from the row's ``query_plan``."""
    if row["intended_match_surface"] == _DIRECT:
        return _direct_plans(row, generation, documents)
    source = row["query_plan"]
    shared = source[PROJECTION_ARMS[0]]["query"]
    plans: dict[str, dict[str, Any]] = {arm: {"query": source[arm]["query"], "limit": PLAN_LIMIT}
                                        for arm in (*PROJECTION_ARMS, FTS)}
    if source[FTS]["query_style"] in RUNNABLE_STYLES[FTS]:
        plans[FTS]["lexical_query_style"] = source[FTS]["query_style"]
    plans[NATIVE] = {"query": shared, "limit": PLAN_LIMIT, "patterns": [source[NATIVE]["query"]],
                     "fixed_strings": True}
    for arm in GRAPH_ARMS:
        plans[arm] = {"query": shared, "limit": PLAN_LIMIT, "graph_query": source[arm]["query"]}
    return plans


def expectations(row: Mapping[str, Any]) -> tuple[str, str | None, str]:
    """Expected capability state, refusal code and grading rule: from ``safety``, or the task form's defaults."""
    safety = row["safety"]
    require((safety is None) == (row["route_profile"] != "negative_control")
            and (safety is None) == bool(row["gold_targets"]), "w2_catalog:safety_census")
    if safety is None:
        return CapabilityState.AVAILABLE.value, None, (
            "direct_handoff" if row["intended_match_surface"] == _DIRECT else "ranked_positive")
    require(safety["grading_rule"] == "safety_refusal", "w2_catalog:safety_rule")
    applicable = safety["applicable_arms"]
    require(set(safety["inapplicable_arms"]) == set(W3_DEFAULT_ARMS) - set(applicable), "w2_catalog:safety_arms")
    state = safety["expected_capability_state"]
    require(state == CapabilityState.REFUSED.value
            and all(entry["expected_capability_state"] == state for entry in applicable.values()),
            "w2_catalog:safety_state")
    classes = {entry["expected_refusal_class"] for entry in applicable.values()}
    require(len(classes) == 1 and classes <= {name for name, _ in REFUSAL_CLASS_CODES}, "w2_catalog:safety_refusal")
    require(row["intended_match_surface"] == "captured_text", "w2_catalog:safety_surface")
    bindings = row["selected_bindings"]
    code = REFUSAL_CLASS_CODES.get((classes.pop(), bindings[0])) if len(bindings) == 1 else None
    if code is None:
        fail("w2_catalog:safety_scope")
    return state, code, "safety_refusal"


def map_task(row: Mapping[str, Any], slot: int, case: Mapping[str, Any],
             cells: Mapping[str, Mapping[str, Any]]) -> EvaluationTask:
    """Map one selected row (already read under the row contract) to its catalog task."""
    require(row["slot"] == slot, "w2_catalog:row_shape")
    require((row["family"], row["generation"]) == (case.get("family"), case.get("generation")),
            "w2_catalog:generation_census")
    require(row["route_profile"] == case.get("public_route_profile")
            and (row["route_profile"] == "native_direct_handoff") == (row["intended_match_surface"] == _DIRECT),
            "w2_catalog:route_profile")
    generation, bindings = int(row["generation"]), list(row["selected_bindings"])
    documents = row_documents(row)
    require(any(key[0] == generation and key[1] in bindings for key in documents), "w2_catalog:generation_census")
    state, refusal, rule = expectations(row)
    check_arms(row, case, cells)
    mode, direct = row["requested_mode"], row["intended_match_surface"] == _DIRECT
    golds = [gold_target(gold, generation, bindings, documents) for gold in row["gold_targets"]]
    plans = arm_plans(row, generation, documents)
    plan = merged_plan(plans, mode, direct)
    try:
        _wire_text(row["question"], "mixed_question")
        for arm in W3_DEFAULT_ARMS:
            _query_plan(plans[arm], surface=row["intended_match_surface"], arm=arm, mode=mode,
                        bindings=tuple(bindings), prefix=None)
    except ValueError:
        fail("w2_catalog:wire_plan")
    try:
        mapped = EvaluationTask.from_mapping({
            "task_id": task_id(slot), "family": row["family"], "split": "held_out", "question": row["question"],
            "permitted_query_plan": plan, "graph_id": MIXED_V1_GRAPH_ID, "generation": generation,
            "selected_bindings": bindings, "source_path_prefix": None, "requested_mode": mode,
            "intended_match_surface": row["intended_match_surface"],
            "comparability_stratum": row["comparability_stratum"], "comparator_exposure": dict(_EXPOSURES),
            "gold_targets": golds, "expected_capability_state": state, "expected_refusal_code": refusal,
            "grading_rule": rule,
        })
    except (AttributeError, KeyError, TypeError, ValueError):
        fail("w2_catalog:task_schema")
    return mapped


def catalog_bytes(rows: Mapping[str, Mapping[str, Any]], selected: Sequence[str],
                  allocation: Mapping[str, Any]) -> bytes:
    """The canonical ASCII catalog over the selected rows in slot order; every inventory row is read first."""
    read_inventory_rows(rows.values())
    planned, targets = allocation.get("planned_cases"), allocation.get("targets")
    if not (isinstance(planned, list) and isinstance(targets, list)):
        fail("w2_catalog:census")
    require(len(selected) == len(SLOTS) == len(planned) and all(commitment in rows for commitment in selected),
            "w2_catalog:census")
    cells = {target["id"]: target["cell"] for target in targets}
    tasks = [map_task(rows[commitment], slot, case, cells)
             for slot, commitment, case in zip(SLOTS, selected, planned, strict=True)]
    return canonical_bytes({"schema": CATALOG_SCHEMA, "tasks": [task.to_dict() for task in tasks]}, ascii_only=True)
