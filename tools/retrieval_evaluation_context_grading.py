"""Exact W4 graph/native locator grading helpers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from common_lore_index.retrieval.query_contracts import EvaluationLocator, QueryEnvelope
from retrieval_evaluation_context_catalog import ContextEvaluationTask, ContextGoldTarget


def _primary_targets(targets: Sequence[ContextGoldTarget]) -> tuple[ContextGoldTarget, ...]:
    primary_grade = max(target.relevance_grade for target in targets)
    return tuple(target for target in targets if target.relevance_grade == primary_grade)


def grade_graph_packet(task: ContextEvaluationTask, packet: Mapping[str, Any]) -> int | None:
    """Return first rank credited by canonical key plus exact binding/path identity."""
    return grade_graph_targets(task.gold_targets, packet)


def grade_graph_targets(targets: Sequence[ContextGoldTarget], packet: Mapping[str, Any]) -> int | None:
    """Credit graph rank by exact primary key, binding and path."""
    gold = {(target.canonical_key, target.source_binding_id, target.source_relative_path)
            for target in _primary_targets(targets)}
    rank = 0
    for item in (*packet.get("items", ()), *packet.get("neighbors", ())):
        rank += 1
        canonical_key = item.get("canonical_key")
        for loc in item.get("locations", ()):
            if (
                canonical_key,
                loc.get("source_binding_id"),
                loc.get("source_relative_path"),
            ) in gold:
                return rank
    return None


def grade_native_envelope(task: ContextEvaluationTask, envelope: QueryEnvelope) -> int | None:
    """Grade native output by primary binding/path only; spans and canonical keys are unclaimed."""
    return grade_native_targets(task.gold_targets, envelope)


def grade_native_targets(targets: Sequence[ContextGoldTarget], envelope: QueryEnvelope) -> int | None:
    """Credit native rank by exact primary binding and path."""
    gold_paths = {(target.source_binding_id, target.source_relative_path) for target in _primary_targets(targets)}
    for rank, hit in enumerate(envelope.hits, start=1):
        locator = hit.locator
        if (locator.binding_id, locator.source_relative_path) in gold_paths:
            return rank
    return None


NATIVE_GRADING_SCOPE = "binding_path_only"


def returned_graph_locators(packet: Mapping[str, Any]) -> tuple[EvaluationLocator, ...]:
    locators: list[EvaluationLocator] = []
    for item in (*packet.get("items", ()), *packet.get("neighbors", ())):
        for loc in item.get("locations", ()):
            try:
                locators.append(
                    EvaluationLocator(
                        binding_id=loc["source_binding_id"],
                        source_relative_path=loc["source_relative_path"],
                        start_line=loc.get("start_line"),
                        end_line=loc.get("end_line"),
                        canonical_key=item.get("canonical_key"),
                    ).validate()
                )
            except (KeyError, TypeError, ValueError):
                continue
    return tuple(locators)


__all__ = [
    "NATIVE_GRADING_SCOPE",
    "grade_graph_packet",
    "grade_graph_targets",
    "grade_native_envelope",
    "grade_native_targets",
    "returned_graph_locators",
]
