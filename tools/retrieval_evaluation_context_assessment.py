"""Aggregate complete W4 grade evidence without reading gold or selecting criteria."""

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from common_lore_index.retrieval.context_contracts import (
    OMISSION_COUNT_KEYS, PACKET_STATUSES, QUERY_MODE_VALUES, context_absence_basis,
)
from common_lore_index.retrieval.context_work import MAX_SQL_STATEMENTS_POSTGRES, MAX_SQL_STATEMENTS_SQLITE
from retrieval_evaluation_context_grade_readback import (
    ContextGradeIdentity,
    ContextRetentionGradeIdentity,
    iter_verified_context_grades,
)
from retrieval_evaluation_context_graph_execution import ContextGraphObservation
from retrieval_evaluation_context_observation import NativeContextObservation
from retrieval_evaluation_context_retention_outcome import RetentionOutcome

_RANKABLE_GRAPH_STATUSES = {"complete", "partial"}
_MEASURED_PAIR_SCOPES = {"credited_locator", "complete_empty", "complete_uncredited"}
_SQL_LIMITS = {"postgresql": MAX_SQL_STATEMENTS_POSTGRES, "sqlite": MAX_SQL_STATEMENTS_SQLITE}
_PAIR_OUTCOMES = (
    "better_rank", "equal_rank", "worse_rank", "candidate_only", "baseline_only", "both_miss", "unavailable",
)
_CASE_OUTCOMES = ("consistent_win", "consistent_loss", "consistent_tie", "both_miss", "unavailable", "mixed")
_PAIR_DIRECTIONS = {
    "better_rank": "consistent_win", "candidate_only": "consistent_win",
    "worse_rank": "consistent_loss", "baseline_only": "consistent_loss",
    "equal_rank": "consistent_tie", "both_miss": "both_miss", "unavailable": "unavailable",
}
type _RankByArm = Mapping[str, tuple[str, int | None]]


def _optional_count(block: object, key: str) -> int | None:
    if block is None:
        return None
    if not isinstance(block, dict):
        raise ValueError(f"context_assessment:invalid_metric:{key}")
    value = block.get(key)
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise ValueError(f"context_assessment:invalid_metric:{key}")
    return value


def _positive_omissions(block: object) -> dict[str, int] | None:
    if block is None:
        return None
    if not isinstance(block, dict) or not block.keys() <= set(OMISSION_COUNT_KEYS):
        raise ValueError("context_assessment:invalid_omissions")
    if any(type(value) is not int or value < 0 for value in block.values()):
        raise ValueError("context_assessment:invalid_omissions")
    return {key: value for key, value in block.items() if value}


def classify_graph_packet_scope(packet: Mapping[str, Any], first_rank: int | None) -> str:
    """Describe packet evidence without interpreting an empty packet as a gold answer."""
    status = packet.get("status")
    if type(status) is not str or status not in PACKET_STATUSES:
        raise ValueError("context_assessment:packet_status")
    if status not in _RANKABLE_GRAPH_STATUSES:
        return status
    if first_rank is not None:
        return "credited_locator"

    omissions = _positive_omissions(packet.get("omission_counts"))
    if status == "partial":
        return "scan_incomplete" if omissions and "candidate_scan_incomplete" in omissions else "partial_uncredited"

    scope, request, publication = (packet.get(name) for name in ("scope", "request", "publication"))
    sections = tuple(packet.get(name) for name in ("items", "neighbors", "relations"))
    if not (
        isinstance(scope, dict) and scope.get("scope_complete") is True
        and isinstance(request, dict) and type(request.get("offset")) is int and request["offset"] == 0
        and isinstance(publication, dict) and type(publication.get("accepted_run_id")) is int
        and publication["accepted_run_id"] > 0
        and all(type(section) is list for section in sections) and omissions == {}
    ):
        return "complete_scope_unverified"
    if any(sections):
        return "complete_uncredited"
    counts = (scope.get("selected_binding_count"), scope.get("path_prefix_count"))
    mode = packet.get("effective_mode")
    if not all(type(count) is int and count >= 0 for count in counts) or mode not in QUERY_MODE_VALUES:
        return "complete_scope_unverified"
    if packet.get("absence_basis") != context_absence_basis(mode, scoped=any(counts)):
        return "complete_scope_unverified"
    return "complete_empty"


def _measured_pair_status(status: str, packet_scope: str) -> str:
    """Require positive evidence or verified complete scope for absence."""
    return status if packet_scope in _MEASURED_PAIR_SCOPES else "unavailable"


def _graph_metrics(measurement: ContextGraphObservation) -> dict[str, int | None]:
    packet = measurement.packet
    statements = _optional_count(packet.get("work_ledger"), "sql_statements_executed")
    if statements is not None and statements > _SQL_LIMITS[packet["scope"]["backend"]]:
        raise ValueError("context_assessment:sql_limit")
    freshness = packet.get("freshness")
    files = _optional_count(freshness, "files_checked")
    source_bytes = _optional_count(freshness, "bytes_read")
    if files or source_bytes or (isinstance(freshness, dict) and freshness.get("state") not in (None, "not_requested")):
        raise ValueError("context_assessment:freshness_disabled")
    return {
        "graph_packet_bytes": measurement.serialized_bytes,
        "sql_statements": statements,
        "freshness_files_checked": files,
        "freshness_bytes_read": source_bytes,
    }


def _summarize(values: list[int | None]) -> dict[str, int | None]:
    measured = [value for value in values if value is not None]
    return {
        "measured": len(measured),
        "unmeasured": len(values) - len(measured),
        "minimum": min(measured, default=None),
        "maximum": max(measured, default=None),
    }


def _paired_outcome(candidate: tuple[str, int | None], baseline: tuple[str, int | None]) -> str:
    candidate_status, candidate_rank = candidate
    baseline_status, baseline_rank = baseline
    if candidate_status not in _RANKABLE_GRAPH_STATUSES or baseline_status not in _RANKABLE_GRAPH_STATUSES:
        return "unavailable"
    if candidate_rank is None:
        return "both_miss" if baseline_rank is None else "baseline_only"
    if baseline_rank is None:
        return "candidate_only"
    if candidate_rank < baseline_rank:
        return "better_rank"
    return "equal_rank" if candidate_rank == baseline_rank else "worse_rank"


def _classify_case_pair(outcomes: Sequence[str]) -> str:
    directions = {_PAIR_DIRECTIONS[outcome] for outcome in outcomes}
    if "unavailable" in directions:
        return "unavailable"
    return next(iter(directions)) if len(directions) == 1 else "mixed"


def _summarize_graph_pair(
    pairs: Mapping[tuple[str, int], _RankByArm], arm: str, baseline: str,
) -> tuple[dict[str, object], dict[str, object]]:
    by_case: dict[str, list[str]] = defaultdict(list)
    candidate_partial_cases = set()
    baseline_partial_cases = set()
    rank_losses = []
    unverified_locators = 0
    for (case_id, _), group in pairs.items():
        candidate, incumbent = group[arm], group[baseline]
        outcome = _paired_outcome(candidate, incumbent)
        by_case[case_id].append(outcome)
        if candidate[0] == "partial":
            candidate_partial_cases.add(case_id)
        if incumbent[0] == "partial":
            baseline_partial_cases.add(case_id)
        if outcome in {"better_rank", "equal_rank", "worse_rank"}:
            assert candidate[1] is not None and incumbent[1] is not None
            rank_losses.append(max(0, candidate[1] - incumbent[1]))
        elif outcome == "unavailable" and incumbent[0] in _RANKABLE_GRAPH_STATUSES and incumbent[1] is not None:
            unverified_locators += 1
    counts = Counter(outcome for repetitions in by_case.values() for outcome in repetitions)
    case_counts = Counter(_classify_case_pair(repetitions) for repetitions in by_case.values())
    identity = {"arm": arm, "baseline": baseline}
    return (
        {**identity, "counts": {outcome: counts[outcome] for outcome in _PAIR_OUTCOMES}},
        {
            **identity,
            "counts": {outcome: case_counts[outcome] for outcome in _CASE_OUTCOMES},
            "candidate_cases_with_partial": len(candidate_partial_cases),
            "baseline_cases_with_partial": len(baseline_partial_cases),
            "cases_with_lost_locator": sum("baseline_only" in repetitions for repetitions in by_case.values()),
            "unverified_locator_repeats": unverified_locators,
            "paired_rank_repeats": len(rank_losses),
            "maximum_positions_lost": max(rank_losses, default=None),
        },
    )


def build_verified_context_assessment(
    directory: Path,
    request_root: Path,
    schedule_raw: bytes,
    grade_raw: bytes,
    *,
    expected_identity: ContextGradeIdentity,
    expected_grade_sha256: str,
    expected_case_ids: Sequence[str],
    include_packet_scope: bool = False,
    require_measured_pairs: bool = False,
) -> dict[str, object]:
    """Return aggregate evidence only after the complete anchored census is verified."""
    with_retention = isinstance(expected_identity, ContextRetentionGradeIdentity)
    if require_measured_pairs and not include_packet_scope:
        raise ValueError("context_assessment:measured_pairs_require_packet_scope")
    if include_packet_scope and not with_retention:
        raise ValueError("context_assessment:packet_scope_requires_retention")
    scope_counts: dict[str, Counter[str]] = defaultdict(Counter)
    scope_groups: dict[tuple[str, int], dict[str, str]] = defaultdict(dict)
    statuses: dict[str, Counter[str]] = defaultdict(Counter)
    ranks: dict[str, Counter[int]] = defaultdict(Counter)
    metrics: dict[str, dict[str, list[int | None]]] = defaultdict(lambda: defaultdict(list))
    retention_counts: dict[str, dict[str, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
    partial_cases: dict[str, set[str]] = defaultdict(set)
    measured_omissions: Counter[str] = Counter()
    omission_counts: dict[str, Counter[str]] = defaultdict(Counter)
    omission_repeats: dict[str, Counter[str]] = defaultdict(Counter)
    omission_cases: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    pairs: dict[tuple[str, int], dict[str, tuple[str, int | None]]] = defaultdict(dict)
    for grade in iter_verified_context_grades(
        directory, request_root, schedule_raw, grade_raw, expected_identity=expected_identity,
        expected_grade_sha256=expected_grade_sha256, expected_case_ids=expected_case_ids,
    ):
        slot = grade.observation.slot
        measurement = grade.observation.measurement
        if isinstance(measurement, NativeContextObservation):
            status = measurement.state.value
            sample = {
                "native_stdout_bytes": measurement.accounting.observed_output_payload_bytes,
                "native_source_io_bytes": measurement.accounting.internal_source_io_bytes,
            }
        else:
            status = measurement.packet["status"]
            sample = _graph_metrics(measurement)
            pair_status = status
            if include_packet_scope:
                packet_scope = classify_graph_packet_scope(measurement.packet, grade.first_rank)
                scope_counts[slot.arm][packet_scope] += 1
                scope_groups[slot.case_id, slot.repetition][slot.arm] = packet_scope
                if require_measured_pairs:
                    pair_status = _measured_pair_status(status, packet_scope)
            pairs[slot.case_id, slot.repetition][slot.arm] = (pair_status, grade.first_rank)
            if with_retention and status in _RANKABLE_GRAPH_STATUSES:
                if status == "partial":
                    partial_cases[slot.arm].add(slot.case_id)
                omissions = _positive_omissions(measurement.packet.get("omission_counts"))
                if omissions is not None:
                    measured_omissions[slot.arm] += 1
                    for reason, count in omissions.items():
                        omission_counts[slot.arm][reason] += count
                        omission_repeats[slot.arm][reason] += 1
                        omission_cases[slot.arm][reason].add(slot.case_id)
        statuses[slot.arm][status] += 1
        if grade.first_rank is not None:
            ranks[slot.arm][grade.first_rank] += 1
        for name, value in sample.items():
            metrics[slot.arm][name].append(value)
        if grade.retention is not None:
            retention_counts[slot.arm]["ambiguity"][grade.retention.ambiguity] += 1
            retention_counts[slot.arm]["duplicate_path"][grade.retention.duplicate_path] += 1
    comparisons = []
    case_comparisons = []
    scope_comparisons = []
    for backend in ("sqlite", "postgres"):
        baseline = f"current_graph_navigation_{backend}"
        for prefix in ("intent_navigation", "compact_context_16k"):
            arm = f"{prefix}_{backend}"
            repeats, cases = _summarize_graph_pair(pairs, arm, baseline)
            comparisons.append(repeats)
            case_comparisons.append(cases)
            if include_packet_scope:
                scoped = Counter((group[arm], group[baseline]) for group in scope_groups.values())
                scope_comparisons.append({
                    "arm": arm, "baseline": baseline,
                    "counts": [{"candidate": left, "baseline": right, "repeats": count}
                               for (left, right), count in sorted(scoped.items())],
                })
    return {
        "schema": ("cloe-context-assessment-evidence-v4" if require_measured_pairs else
                   "cloe-context-assessment-evidence-v3" if include_packet_scope else
                   "cloe-context-assessment-evidence-v2" if with_retention else "cloe-context-assessment-evidence-v1"),
        "grade_sha256": expected_grade_sha256,
        "execution_terminal_sha256": expected_identity.terminal_sha256,
        "criteria_sha256": expected_identity.criteria_sha256,
        **({"catalog_sha256": expected_identity.catalog_sha256}
           if isinstance(expected_identity, ContextRetentionGradeIdentity) else {}),
        "arms": {
            arm: {
                "slots": counts.total(),
                "statuses": dict(counts),
                "first_ranks": {str(rank): count for rank, count in sorted(ranks[arm].items())},
                "without_rank": counts.total() - ranks[arm].total(),
                "measurements": {metric: _summarize(values) for metric, values in metrics[arm].items()},
                **({"retention": {
                    check: {outcome.value: counts[outcome] for outcome in RetentionOutcome}
                    for check, counts in retention_counts[arm].items()
                }} if with_retention else {}),
                **({
                    "partial_cases": len(partial_cases[arm]),
                    "omissions": {
                        "measured_repeats": measured_omissions[arm],
                        "unmeasured_repeats": counts.total() - measured_omissions[arm],
                        "categories": {
                            reason: {"count": count, "repeats": omission_repeats[arm][reason],
                                     "cases": len(omission_cases[arm][reason])}
                            for reason, count in sorted(omission_counts[arm].items())
                        },
                    },
                } if with_retention and arm in metrics and "graph_packet_bytes" in metrics[arm] else {}),
            }
            for arm, counts in statuses.items()
        },
        "paired_graph_ranks": comparisons,
        **({"paired_graph_cases": case_comparisons} if with_retention else {}),
        **({"packet_scope_by_arm": {arm: dict(counts) for arm, counts in scope_counts.items()},
            "paired_graph_packet_scope": scope_comparisons} if include_packet_scope else {}),
    }
