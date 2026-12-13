"""W2 inventory-to-catalog mapping (W2 successor build spec, W2-BUILD-5; pins the task-ID rule and the mapping).

**Row contract (provisional; the prompter confirms it before run-order step 2).** Each selected inventory row carries
``slot``, ``selected_bindings`` and ``source_records`` (the six-key W2-BUILD-3 shape) and a ``task`` object with
exactly these keys: ``family``, ``generation``, ``question``, ``plans``, ``graph_id``, ``source_path_prefix``,
``requested_mode``, ``intended_match_surface``, ``comparability_stratum``, ``gold_targets``,
``expected_capability_state``, ``expected_refusal_code`` and ``grading_rule``. Any other row shape is refused with a
bounded code that names no key. The real inventory is hashed into the pinned pending ledger, so a different real row
shape is fixed here, never by reshaping rows.

**Task-ID rule.** ``task_id`` is ``w2-matched-<slot, two digits>``, ``split`` is ``held_out``, ``graph_id`` must be
``mixed-v1``, ``selected_bindings`` comes from the row and ``comparator_exposure`` is the binding's fixed mapping.

**Per-arm plans.** ``plans`` holds one plan per W3 default arm. Each must hold its arm's required keys and only its
allowed keys (``retrieval_evaluation_mixed_request._plan_keys``). The six are merged into one
``permitted_query_plan``; a key with two values, or a merged plan whose restriction to an arm's allowed keys (what
the request projection sends that arm) is not that arm's plan, is a plan conflict.

**Generation census and gold range.** A task's family and generation must equal its allocation slot's, and its row
must have a source record at that generation in a selected binding (generation 1 carried into generation 2, as the
projection does). Every gold locator, and a direct-handoff span, must name a selected body or binding through the
mixed-v1 binding identifiers, an existing ``(generation, binding, path)`` of the row's own records, and lines within
that record (lines are ``\\n``-separated; a final newline ends the last line).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath
from typing import Any

from retrieval_evaluation_matched_binding import _EXPOSURES, CATALOG_SCHEMA
from retrieval_evaluation_mixed_policy import MIXED_V1_ALIAS_BY_BINDING_ID, MIXED_V1_GRAPH_ID
from retrieval_evaluation_mixed_request import _plan_keys
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_selection import GENERATIONS, SLOTS, _source_entry
from retrieval_supplement_primitives import canonical_bytes, check_keys, fail, require

TASK_FIELDS: tuple[str, ...] = (
    "family", "generation", "question", "plans", "graph_id", "source_path_prefix", "requested_mode",
    "intended_match_surface", "comparability_stratum", "gold_targets", "expected_capability_state",
    "expected_refusal_code", "grading_rule",
)
TASK_ID_PREFIX = "w2-matched-"
_DIRECT = "direct_handoff"
_SPAN_FIELDS = ("binding_id", "source_relative_path", "start_line", "end_line")
Documents = dict[tuple[int, str, str], bytes]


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


def map_task(row: Mapping[str, Any], slot: int, case: Mapping[str, Any]) -> EvaluationTask:
    """Map one selected inventory row to its catalog task under the provisional row contract."""
    task = check_keys(row.get("task"), TASK_FIELDS, "w2_catalog:task")
    selected = row.get("selected_bindings")
    if not (isinstance(selected, list) and all(type(item) is str for item in selected)):
        fail("w2_catalog:row_shape")
    bindings: list[str] = list(selected)
    require(type(row.get("slot")) is int and row["slot"] == slot, "w2_catalog:row_shape")
    require(task["graph_id"] == MIXED_V1_GRAPH_ID, "w2_catalog:graph")
    require(type(task["generation"]) is int and (task["family"], task["generation"])
            == (case.get("family"), case.get("generation")) and task["generation"] in GENERATIONS,
            "w2_catalog:generation_census")
    generation = int(task["generation"])
    documents = row_documents(row)
    require(any(key[0] == generation and key[1] in bindings for key in documents), "w2_catalog:generation_census")
    mode, surface = task["requested_mode"], task["intended_match_surface"]
    require(type(mode) is str and type(surface) is str, "w2_catalog:task_shape")
    plan = merged_plan(task["plans"], mode, surface == _DIRECT)
    if surface == _DIRECT and "source_relative_path" in plan:
        _span({"binding_id": plan.get("binding_id"), **{key: plan.get(key) for key in _SPAN_FIELDS[1:]}},
              generation, bindings, documents)
    golds = task["gold_targets"]
    if not isinstance(golds, list) or not all(isinstance(gold, dict) for gold in golds):
        fail("w2_catalog:task_shape")
    for gold in golds:
        locator = gold.get("locator")
        if not isinstance(locator, dict):
            fail("w2_catalog:task_shape")
        _span(locator, generation, bindings, documents)
    try:
        mapped = EvaluationTask.from_mapping({
            **{key: task[key] for key in TASK_FIELDS if key != "plans"},
            "task_id": task_id(slot), "split": "held_out", "permitted_query_plan": plan,
            "selected_bindings": bindings, "comparator_exposure": dict(_EXPOSURES),
        })
    except (AttributeError, KeyError, TypeError, ValueError):
        fail("w2_catalog:task_schema")
    return mapped


def catalog_bytes(rows: Sequence[Mapping[str, Any]], planned_cases: Sequence[Mapping[str, Any]]) -> bytes:
    """The canonical ASCII catalog over the selected rows in slot order."""
    require(len(rows) == len(SLOTS) == len(planned_cases), "w2_catalog:census")
    tasks = [map_task(row, slot, case) for slot, row, case in zip(SLOTS, rows, planned_cases, strict=True)]
    return canonical_bytes({"schema": CATALOG_SCHEMA, "tasks": [task.to_dict() for task in tasks]}, ascii_only=True)
