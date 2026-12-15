"""W5 recovery R1: the boolean-level floor classifier and its ``43d6659c`` predicate replica (spec section 4).

Every fit is generated from the unrelated synthetic matched cohort (24 files, 12 per public binding).
"""

from collections.abc import Callable
from dataclasses import fields, replace
from pathlib import Path
from typing import Any, cast

import pytest

from common_lore_index_test_support.retrieval_w5_matched_fixture import bind_synthetic_w5, ready_fit, synthetic_policy
import retrieval_w5_matched_floor as floor
from retrieval_w5_matched_attempt import FitObservation, classify_preflight, publication_pair_sha256
from retrieval_w5_matched_design import Arm, Preflight
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_publications import MatchedPublications, bind_matched_publications, full_policy_digest, refusal_for

_PLAN = "a" * 64


def _classify_43d6659c(publications: MatchedPublications, fit: FitObservation | None) -> Preflight:
    """Verbatim body of ``classify_preflight`` at ``43d6659c`` (tools/retrieval_w5_matched_attempt.py:46-79)."""
    if fit is None:
        return Preflight.TECHNICAL_FAILURE
    require_match(type(fit) is FitObservation
                  and fit.evaluation_sha256 == publications.inputs.commitment.evaluation_sha256
                  and fit.publication_pair_sha256 == publication_pair_sha256(publications), "fit_binding")
    documents = {(file.binding, file.path) for file in publications.inputs.files}
    queries = {task.case.ordinal for task in publications.inputs.tasks if refusal_for(task, Arm.FUSION) is None}
    baselines = {
        slot for slot in publications.inputs.slots
        if slot.arm is not Arm.FUSION
        and refusal_for(publications.inputs.tasks[slot.ordinal - 1], slot.arm) is None
    }
    if (fit.document_tokens.keys() != documents or fit.query_tokens.keys() != queries
            or fit.reachable_baselines.keys() != baselines
            or any(value is None for value in fit.reachable_baselines.values())):
        return Preflight.TECHNICAL_FAILURE
    require_match(all(type(value) is bool for value in fit.reachable_baselines.values()), "fit_baseline_shape")
    counts = tuple(fit.document_tokens.values())
    require_match(all(type(values) is tuple for values in counts), "fit_document_shape")
    require_match(all(type(key) is int for key in fit.query_tokens), "fit_query_identity")
    document_tokens = tuple(value for values in counts for value in values)
    all_tokens = document_tokens + tuple(fit.query_tokens.values())
    require_match(all(type(value) is int and value >= 0 for value in all_tokens)
                  and type(fit.model_text_bytes) is int and fit.model_text_bytes > 0, "fit_measurement")
    eligible = {key for key, counts in fit.document_tokens.items() if counts}
    if (len(eligible) < 22 or {alias for alias, _ in eligible} != set(publications.inputs.public_bindings)
            or not all(fit.reachable_baselines.values())
            or any(row.lexical_entries != 1 for row in publications.postgres_capture.files)
            or len(document_tokens) > 80 or len(queries) > 24
            or len(all_tokens) > 500 or min(all_tokens) == 0 or max(all_tokens) > 512 or fit.model_text_bytes > 8 * 1024 * 1024):
        return Preflight.BELOW_FLOOR
    return Preflight.READY


def _pair(tmp_path: Path, entries: dict[int, int] | None = None) -> MatchedPublications:
    """The synthetic pair, rebound with the given per-file lexical entry counts (by inventory index)."""
    pair, _, _, captures, _, _ = bind_synthetic_w5(tmp_path)
    if not entries:
        return pair
    rows = list(captures[1].files)
    for index, count in entries.items():
        rows[index] = replace(rows[index], lexical_entries=count)
    captures[1] = replace(captures[1], files=tuple(rows))
    policy, _ = synthetic_policy()
    return bind_matched_publications(
        pair.inputs, sqlite=pair.sqlite, postgres=pair.postgres, sqlite_policy=policy, postgres_policy=policy,
        expected_policy_sha256=full_policy_digest(policy),
        read_sqlite_capture=lambda: captures[0], read_postgres_capture=lambda: captures[1],
    )


def _documents(pair: MatchedPublications, change: Callable[[int, tuple[int, ...]], tuple[int, ...]]) -> dict:
    return {(row.binding, row.path): change(index, (8,)) for index, row in enumerate(pair.inputs.files)}


def _bound(fit: FitObservation, plan: str = _PLAN) -> FitObservation:
    object.__setattr__(fit, "_shortfall_binding", (id(fit), plan))
    return fit


class _OtherFit:
    """A duck-typed fit with every FitObservation field."""

    def __init__(self, fit: FitObservation) -> None:
        for item in fields(FitObservation):
            setattr(self, item.name, getattr(fit, item.name))


def _mutations(pair: MatchedPublications) -> dict[str, Any]:
    fit = ready_fit(pair)
    baselines = dict(fit.reachable_baselines)
    first = next(iter(baselines))
    queries = dict(fit.query_tokens)
    ordinal, second = sorted(queries)[:2]
    return {
        "ready": fit,
        "missing_fit": None,
        "duck_type": _OtherFit(fit),
        "other_evaluation": replace(fit, evaluation_sha256="b" * 64),
        "missing_document": replace(fit, document_tokens=dict(list(fit.document_tokens.items())[1:])),
        "missing_query": replace(fit, query_tokens={}),
        "unobservable": replace(fit, reachable_baselines=baselines | {first: None}),
        "unobservable_and_malformed": replace(fit, reachable_baselines=baselines | {first: None},
                                              document_tokens=cast(Any, dict.fromkeys(fit.document_tokens, [8]))),
        "non_bool_baseline": replace(fit, reachable_baselines=cast(Any, baselines | {first: 1})),
        "list_counts": replace(fit, document_tokens=cast(Any, dict.fromkeys(fit.document_tokens, [8]))),
        "bool_query_key": replace(fit, query_tokens={(True if key == 1 else key): value for key, value in queries.items()}),
        "negative_token": replace(fit, query_tokens=queries | {ordinal: -1}),
        "zero_model_text": replace(fit, model_text_bytes=0),
        "below_census": replace(fit, document_tokens=dict.fromkeys(fit.document_tokens, ())),
        "unreachable": replace(fit, reachable_baselines=baselines | {first: False}),
        "one_binding": replace(fit, document_tokens=_documents(pair, lambda i, v: v if i < 12 else ())),
        "two_gap_files": replace(fit, document_tokens=_documents(pair, lambda i, v: () if i in (0, 12) else v)),
        "many_records": replace(fit, document_tokens=dict.fromkeys(fit.document_tokens, (8,) * 4)),
        "combined_records": replace(fit, document_tokens=dict.fromkeys(fit.document_tokens, (8,) * 21)),
        "zero_token": replace(fit, query_tokens=queries | {ordinal: 0}),
        "over_limit": replace(fit, query_tokens=queries | {ordinal: 513}),
        "model_text": replace(fit, model_text_bytes=8 * 1024 * 1024 + 1),
        "zero_and_over": replace(fit, query_tokens=queries | {ordinal: 0, second: 513}),
    }


def _outcome(function: Callable[[], object]) -> object:
    try:
        return function()
    except ValueError as error:
        return str(error)


@pytest.mark.parametrize("entries", ({}, {0: 0}, {0: 2}, {0: 0, 13: 3}))
def test_the_predicate_replica_equals_the_43d6659c_verdict_and_raise_points(tmp_path: Path, entries: dict) -> None:
    pair = _pair(tmp_path, entries)
    seen = set()
    for name, fit in _mutations(pair).items():
        old = _outcome(lambda: _classify_43d6659c(pair, fit))
        replica = _outcome(lambda: floor.preflight_43d6659c(pair, fit, FitObservation))
        if isinstance(old, str):
            assert replica == old and old.startswith("matched_input:"), name
            seen.add(old)
            continue
        assert isinstance(replica, floor.OldPredicate) and replica.verdict is old, name
        assert (replica.clauses is None) is (old is Preflight.TECHNICAL_FAILURE), name
        assert replica.clauses is None or (len(replica.clauses) == 10 and any(replica.clauses) is (old is Preflight.BELOW_FLOOR))
        seen.add(old)
    assert {Preflight.READY, Preflight.BELOW_FLOOR, Preflight.TECHNICAL_FAILURE} - {Preflight.READY if entries else None} <= seen
    assert {"matched_input:fit_binding", "matched_input:fit_baseline_shape", "matched_input:fit_document_shape",
            "matched_input:fit_query_identity", "matched_input:fit_measurement"} <= seen


def test_the_boolean_evaluation_raises_exactly_where_43d6659c_raises(tmp_path: Path) -> None:
    pair = _pair(tmp_path)
    for name, fit in _mutations(pair).items():
        old = _outcome(lambda: _classify_43d6659c(pair, fit))
        new = _outcome(lambda: classify_preflight(pair, fit))
        assert isinstance(old, str) is isinstance(new, str) and (not isinstance(old, str) or old == new), name


@pytest.mark.parametrize("name,expected", (
    ("ready", Preflight.READY),
    ("missing_fit", Preflight.TECHNICAL_FAILURE),         # T0
    ("missing_document", Preflight.TECHNICAL_FAILURE),    # T0
    ("missing_query", Preflight.TECHNICAL_FAILURE),       # T0
    ("unobservable", Preflight.TECHNICAL_FAILURE),        # T2
    ("below_census", Preflight.BELOW_FLOOR),              # F1
    ("one_binding", Preflight.BELOW_FLOOR),               # F1 and F2
    ("unreachable", Preflight.BELOW_FLOOR),               # an unreachable baseline
    ("many_records", Preflight.BELOW_FLOOR),              # F6
    ("combined_records", Preflight.BELOW_FLOOR),          # F6 and F7
    ("over_limit", Preflight.BELOW_FLOOR),                # F8
    ("model_text", Preflight.BELOW_FLOOR),                # F9
    ("zero_token", Preflight.TECHNICAL_FAILURE),          # T4
    ("zero_and_over", Preflight.TECHNICAL_FAILURE),       # T4 before F8
))
def test_each_generated_condition_classifies_with_technical_precedence(tmp_path: Path, name: str, expected: Preflight) -> None:
    pair = _pair(tmp_path)
    assert classify_preflight(pair, _mutations(pair)[name]) is expected


def test_the_query_census_invariant_is_technical(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pair = _pair(tmp_path)
    fit = ready_fit(pair)
    monkeypatch.setattr(floor, "MAX_QUERIES", len(fit.query_tokens) - 1)
    assert classify_preflight(pair, fit) is Preflight.TECHNICAL_FAILURE
    unreachable = replace(fit, reachable_baselines=dict.fromkeys(fit.reachable_baselines, False))
    assert classify_preflight(pair, unreachable) is Preflight.TECHNICAL_FAILURE


@pytest.mark.parametrize("entries,documents,expected,old", (
    ({0: 0}, None, Preflight.READY, Preflight.BELOW_FLOOR),             # zero entries, measured by the fit
    ({0: 0}, (0,), Preflight.READY, Preflight.BELOW_FLOOR),             # zero entries, no fit record
    ({0: 0, 1: 0}, (0, 1), Preflight.READY, Preflight.BELOW_FLOOR),
    ({0: 2}, None, Preflight.BELOW_FLOOR, Preflight.BELOW_FLOOR),       # F5
    ({0: 2}, (0,), Preflight.BELOW_FLOOR, Preflight.BELOW_FLOOR),       # F5 without a fit record
))
def test_at_most_one_lexical_entry_is_the_floor(
    tmp_path: Path, entries: dict, documents: tuple[int, ...] | None, expected: Preflight, old: Preflight,
) -> None:
    pair = _pair(tmp_path, entries)
    fit = ready_fit(pair)
    if documents is not None:
        fit = replace(fit, document_tokens=_documents(pair, lambda i, v: () if i in documents else v))
    assert classify_preflight(pair, fit) is expected
    assert _classify_43d6659c(pair, fit) is old and floor.preflight_43d6659c(pair, fit, FitObservation).verdict is old


@pytest.mark.parametrize("gap,expected", (((0,), Preflight.READY), ((0, 12), Preflight.READY),
                                          ((0, 1, 2), Preflight.BELOW_FLOOR)))
def test_a_gap_file_raises_no_condition_and_is_not_fit_eligible(tmp_path: Path, gap: tuple, expected: Preflight) -> None:
    """One lexical entry and no fit record: no condition, and the file does not count toward F1 (22 of 24).

    No exclusion reaches either evaluation (``FitObservation`` has no field for one), so a file a declared preparation
    exclusion covers and an uncovered one classify identically (spec section 4.2; Appendix D, B1).
    """
    pair = _pair(tmp_path)
    fit = replace(ready_fit(pair), document_tokens=_documents(pair, lambda i, v: () if i in gap else v))
    assert not any("exclu" in item.name for item in fields(FitObservation))
    assert classify_preflight(pair, fit) is expected
    assert _classify_43d6659c(pair, fit) is expected


def test_binding_spread_with_both_bindings_and_with_one(tmp_path: Path) -> None:
    pair = _pair(tmp_path)
    fit = ready_fit(pair)
    both = replace(fit, document_tokens=_documents(pair, lambda i, v: () if i in (0, 12) else v))
    assert {alias for (alias, _), counts in both.document_tokens.items() if counts} == {"elm", "oak"}
    assert classify_preflight(pair, both) is Preflight.READY
    one = _mutations(pair)["one_binding"]
    assert {alias for (alias, _), counts in one.document_tokens.items() if counts} == {"elm"}
    assert classify_preflight(pair, one) is Preflight.BELOW_FLOOR


def test_partial_generation_with_an_over_limit_record_is_a_floor_not_t7(tmp_path: Path) -> None:
    pair = _pair(tmp_path)
    fit = ready_fit(pair)
    over = _bound(replace(fit, document_tokens=_documents(pair, lambda i, v: (513,) if i == 0 else v)))
    assert classify_preflight(pair, over) is Preflight.BELOW_FLOOR


@pytest.mark.parametrize("plan", (_PLAN, "c" * 64))
def test_boolean_t7_matches_the_fit_binding_whatever_its_plan_digest(tmp_path: Path, plan: str) -> None:
    pair = _pair(tmp_path)
    fit = ready_fit(pair)
    assert classify_preflight(pair, fit) is Preflight.READY
    assert classify_preflight(pair, _bound(ready_fit(pair), plan)) is Preflight.TECHNICAL_FAILURE
    stale = ready_fit(pair)
    object.__setattr__(stale, "_shortfall_binding", (id(fit), plan))
    assert classify_preflight(pair, stale) is Preflight.READY
    floor_fit = _bound(replace(fit, document_tokens=dict.fromkeys(fit.document_tokens, ())), plan)
    assert classify_preflight(pair, floor_fit) is Preflight.TECHNICAL_FAILURE


def test_the_condition_names_and_closed_code_list_are_fixed() -> None:
    assert floor.FLOOR_CONDITIONS == (
        "F1_eligible_files", "F2_binding_spread", "F3_native_plan_empty", "F5_multi_entry_file",
        "F6_document_records", "F7_combined_records", "F8_record_tokens", "F9_model_text")
    assert floor.TECHNICAL_CONDITIONS == (
        "T0_census_shape", "T1_native_binding_missing", "T2_baseline_unobservable", "T3_lexical_scope",
        "T4_zero_token_record", "T5_query_census", "T7_fusion_component_unready", "T9_reachability_disagreement")
    retired = ("F4", "T6", "T8")
    assert not any(name.startswith(retired) for name in floor.FLOOR_CONDITIONS + floor.TECHNICAL_CONDITIONS)
    assert "projection_absent" in floor.T3_REFUSAL_CODES and "binding_not_selected" in floor.T3_REFUSAL_CODES
    assert list(floor.T3_REFUSAL_CODES) == sorted(set(floor.T3_REFUSAL_CODES)) and len(floor.T3_REFUSAL_CODES) == 16
