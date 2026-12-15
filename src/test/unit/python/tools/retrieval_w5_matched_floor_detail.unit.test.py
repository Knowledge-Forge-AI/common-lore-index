"""W5 recovery R1: reachability detail, the detailed evaluation and the measurement digest (spec sections 4.1-4.4).

The readiness object is the real ``MatchedBaselineReadiness``. Lexical admission runs the floor module's own call
sequence against a stub PostgreSQL owner whose three service seams return real resolution and envelope objects.
"""

import ast
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from typing import Any

import pytest

from common_lore_index.retrieval.lexical_envelopes import LexicalScopeResolution
from common_lore_index.retrieval.query_contracts import (
    OmissionRecord, QueryScope, refused_envelope, stale_envelope, unavailable_envelope,
)
from common_lore_index_test_support.retrieval_w5_matched_fixture import bind_synthetic_w5, ready_fit, synthetic_policy
import retrieval_w5_matched_floor as floor
from retrieval_w5_matched_attempt import FitObservation, publication_pair_sha256
from retrieval_w5_matched_baselines import MatchedBaselineReadiness
from retrieval_w5_matched_design import Arm, Preflight, Slot
from retrieval_w5_matched_publications import MatchedPublications, bind_matched_publications, full_policy_digest

_PLAN = "a" * 64
_REPO = Path(floor.__file__).resolve().parents[1]


class _Postgres:
    """Only the attributes the floor module reads; ``admits`` overrides the service decision per slot ordinal."""

    def __init__(self, admits: dict[int, list[bool]] | None = None) -> None:
        self.config = object()
        self.publication = SimpleNamespace(graph_id="graph-generated")
        self.admits = admits or {}
        self.ordinals: dict[tuple[str, ...], int] = {}

    def admits_lexical(self, request: Any) -> bool:
        answers = self.admits.get(self.ordinals.get(request.selected_binding_ids, 0), [])
        return answers.pop(0) if answers else True


def _scope(graph_id: str, request: Any) -> QueryScope:
    return QueryScope(graph_id=graph_id, backend="postgresql", selected_binding_ids=request.selected_binding_ids).validate()


def _resolution(request: Any, graph_id: str = "graph-generated", *, admitted: tuple[str, ...] | None = None,
                omissions: tuple = (), envelope: Any = None) -> LexicalScopeResolution:
    selected = request.selected_binding_ids if admitted is None else admitted
    return LexicalScopeResolution(_scope(graph_id, request), request.resolved_requested_mode(),
                                  request.effective_query_mode(), selected, selected, omissions, envelope)


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Seams for graph resolution, policy and scope resolution; ``outcome`` maps a request to its resolution."""
    seams: dict[str, Any] = {"outcome": lambda request: _resolution(request), "calls": []}
    monkeypatch.setattr(floor, "resolve_ops_graph", lambda config, graph_id: SimpleNamespace(id=graph_id))
    monkeypatch.setattr(floor, "build_lexical_generation_policy", lambda graph: ("policy", graph.id))

    def resolve(*, graph_id: str, lexical_policy: Any, request: Any) -> LexicalScopeResolution:
        seams["calls"].append((graph_id, lexical_policy, request.selected_binding_ids))
        return seams["outcome"](request)

    monkeypatch.setattr(floor, "resolve_lexical_query_scope", resolve)
    return seams


def _readiness(pair: MatchedPublications, postgres: Any, git: tuple | None) -> Any:
    observations = MappingProxyType(dict(ready_fit(pair).reachable_baselines))
    readiness = MatchedBaselineReadiness(pair, None, postgres, Path("/generated/git"), git, observations)  # type: ignore[arg-type]
    object.__setattr__(readiness, "_issued_identity", id(readiness))
    return readiness


def _detailed(pair: MatchedPublications, fit: Any, postgres: Any | None = None, *, git: tuple | None = (1, 2, 3, 4),
              plan: str = _PLAN) -> floor.DetailedPreflight:
    postgres = postgres or _Postgres()
    return floor.detailed_preflight(pair, fit, FitObservation, _readiness(pair, postgres, git), postgres,
                                    expected_plan_sha256=plan)


def _setup(tmp_path: Path) -> tuple[MatchedPublications, FitObservation]:
    pair = bind_synthetic_w5(tmp_path)[0]
    return pair, ready_fit(pair)


def _rebound(tmp_path: Path, entries: dict[int, int]) -> MatchedPublications:
    """The synthetic pair, rebound with the given lexical entry counts by inventory index (capture order is input order)."""
    pair, _, _, captures, _, _ = bind_synthetic_w5(tmp_path)
    rows = list(captures[1].files)
    aliases = {binding: alias for alias, binding in pair.binding_ids.items()}
    assert [(aliases[row.file.binding_id], row.file.source_relative_path) for row in rows] == [
        (file.binding, file.path) for file in pair.inputs.files]
    for index, count in entries.items():
        rows[index] = replace(rows[index], lexical_entries=count)
    captures[1] = replace(captures[1], files=tuple(rows))
    policy, _ = synthetic_policy()
    return bind_matched_publications(
        pair.inputs, sqlite=pair.sqlite, postgres=pair.postgres, sqlite_policy=policy, postgres_policy=policy,
        expected_policy_sha256=full_policy_digest(policy),
        read_sqlite_capture=lambda: captures[0], read_postgres_capture=lambda: captures[1],
    )


def _without(pair: MatchedPublications, fit: FitObservation, gaps: tuple[int, ...]) -> FitObservation:
    """``fit`` with no document records for the files at the given inventory indexes."""
    keys = [(file.binding, file.path) for file in pair.inputs.files]
    return replace(fit, document_tokens={key: () if keys.index(key) in gaps else value
                                         for key, value in fit.document_tokens.items()})


def _slots(fit: Any, arm: Arm) -> list[Slot]:
    return sorted((slot for slot in fit.reachable_baselines if slot.arm is arm), key=lambda slot: slot.ordinal)


def test_a_ready_fit_has_no_condition_and_every_slot_reachable(tmp_path: Path, service: dict) -> None:
    pair, fit = _setup(tmp_path)
    result = _detailed(pair, fit)
    assert (result.verdict, result.floor, result.technical) == (Preflight.READY, (), ())
    assert result.detail is not None and set(result.detail.codes.values()) == {floor.REACHABLE}
    assert len(service["calls"]) == len(_slots(fit, Arm.LEXICAL))
    assert {call[1] for call in service["calls"]} == {("policy", "graph-generated")}


def test_native_detail_attributes_t2_t1_and_f3(tmp_path: Path, service: dict) -> None:
    pair, fit = _setup(tmp_path)
    native = _slots(fit, Arm.NATIVE)
    unobservable = replace(fit, reachable_baselines=dict(fit.reachable_baselines) | dict.fromkeys(native))
    result = _detailed(pair, unobservable, git=None)
    assert result.verdict is Preflight.TECHNICAL_FAILURE and result.technical == ("T2_baseline_unobservable",)
    assert result.detail is not None and {result.detail.codes[slot] for slot in native} == {"T2_baseline_unobservable"}
    assert floor.boolean_preflight(pair, unobservable, FitObservation) is Preflight.TECHNICAL_FAILURE

    oak = pair.binding_ids["oak"]
    elm_only = replace(pair, sqlite_capture=replace(pair.sqlite_capture, files=tuple(
        row for row in pair.sqlite_capture.files if row.file.binding_id != oak)))
    missing = [slot for slot in native if "oak" in pair.inputs.tasks[slot.ordinal - 1].bindings]
    shortfit = replace(fit, publication_pair_sha256=publication_pair_sha256(elm_only),
                       reachable_baselines=dict(fit.reachable_baselines) | dict.fromkeys(missing, False))
    result = _detailed(elm_only, shortfit)
    assert missing and result.technical == ("T1_native_binding_missing",) and result.floor == ()

    first = native[0]
    tasks = list(pair.inputs.tasks)
    tasks[first.ordinal - 1] = replace(tasks[first.ordinal - 1], native_patterns=())
    empty = replace(pair, inputs=replace(pair.inputs, tasks=tuple(tasks)))
    planless = replace(fit, reachable_baselines=dict(fit.reachable_baselines) | {first: False})
    result = _detailed(empty, planless)
    assert (result.verdict, result.floor, result.technical) == (Preflight.BELOW_FLOOR, ("F3_native_plan_empty",), ())
    assert floor.boolean_preflight(empty, planless, FitObservation) is Preflight.BELOW_FLOOR


def _refusal(code: str):
    if code == "projection_absent":
        return lambda request: _resolution(request, admitted=(), envelope=unavailable_envelope(
            requested_mode=request.resolved_requested_mode(), scope=_scope("graph-generated", request), reason=code))
    return lambda request: _resolution(request, admitted=(), envelope=refused_envelope(
        requested_mode=request.resolved_requested_mode(), scope=_scope("graph-generated", request), refusal_code=code))


@pytest.mark.parametrize("code", floor.T3_REFUSAL_CODES)
def test_every_immediate_refusal_code_is_t3_with_its_code(tmp_path: Path, service: dict, code: str) -> None:
    pair, fit = _setup(tmp_path)
    service["outcome"] = _refusal(code)
    refused = replace(fit, reachable_baselines=dict(fit.reachable_baselines) | dict.fromkeys(_slots(fit, Arm.LEXICAL), False))
    postgres = _Postgres()
    postgres.admits = {0: [False] * 200}
    result = _detailed(pair, refused, postgres)
    assert (result.verdict, result.floor, result.technical) == (Preflight.TECHNICAL_FAILURE, (), ("T3_lexical_scope",))
    assert result.detail is not None and set(result.detail.refusal_codes.values()) == {code}
    assert floor.boolean_preflight(pair, refused, FitObservation) is Preflight.BELOW_FLOOR


@pytest.mark.parametrize("kind", ("pre_omission", "admitted_differs"))
def test_scope_shortfalls_without_an_envelope_are_t3(tmp_path: Path, service: dict, kind: str) -> None:
    pair, fit = _setup(tmp_path)
    target = _slots(fit, Arm.LEXICAL)[0]
    selected = tuple(pair.binding_ids[alias] for alias in pair.inputs.tasks[target.ordinal - 1].bindings)

    def outcome(request: Any) -> LexicalScopeResolution:
        if request.selected_binding_ids != selected:
            return _resolution(request)
        if kind == "pre_omission":
            omission = OmissionRecord(selected[0], None, "binding_not_selected", "generated").validate()
            return _resolution(request, omissions=(omission,))
        return _resolution(request, admitted=selected[:1])

    service["outcome"] = outcome
    shared = [slot for slot in _slots(fit, Arm.LEXICAL) if pair.inputs.tasks[slot.ordinal - 1].bindings
              == pair.inputs.tasks[target.ordinal - 1].bindings]
    postgres = _Postgres()
    postgres.ordinals = {selected: target.ordinal}
    postgres.admits = {target.ordinal: [False] * 200}
    result = _detailed(pair, replace(fit, reachable_baselines=dict(fit.reachable_baselines) | dict.fromkeys(shared, False)),
                       postgres)
    assert result.technical == ("T3_lexical_scope",) and result.detail is not None
    assert {slot for slot, code in result.detail.codes.items() if code != floor.REACHABLE} == set(shared)
    assert result.detail.refusal_codes == {}


@pytest.mark.parametrize("kind", ("unknown_code", "stale_state"))
def test_an_unlisted_code_or_state_fails_closed(tmp_path: Path, service: dict, kind: str) -> None:
    pair, fit = _setup(tmp_path)
    if kind == "unknown_code":
        service["outcome"] = _refusal("generated_unlisted_code")
    else:
        service["outcome"] = lambda request: _resolution(request, admitted=(), envelope=stale_envelope(
            requested_mode=request.resolved_requested_mode(), scope=_scope("graph-generated", request),
            detail="generated"))
    with pytest.raises(ValueError, match="matched_input:floor_lexical_refusal_code$"):
        _detailed(pair, fit)


def test_t3_codes_are_exactly_what_scope_resolution_can_emit() -> None:
    """AST of ``resolve_lexical_query_scope``: every envelope code is an enum value on the closed list."""
    source = (_REPO / "src/main/python/common_lore_index/retrieval/lexical_envelopes.py").read_text()
    function = next(node for node in ast.walk(ast.parse(source))
                    if isinstance(node, ast.FunctionDef) and node.name == "resolve_lexical_query_scope")
    calls = [node for node in ast.walk(function) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
             and node.func.id.endswith("_envelope")]
    assert {call.func.id for call in calls} == {"refused_envelope", "unavailable_envelope"}  # type: ignore[attr-defined]
    enums = {"ExclusionReason": floor.ExclusionReason, "UnavailableReason": floor.UnavailableReason}
    named = {getattr(enums[node.value.id], node.attr).value for node in ast.walk(function)
             if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in enums}
    assert named == {"graph_privacy_not_authorized", "unresolved_inherit_policy", "projection_absent"}
    for call in calls:
        (value,) = [keyword.value for keyword in call.keywords if keyword.arg in ("refusal_code", "reason")]
        assert (ast.unparse(value) == "unauthorized_reasons[0]"
                or ast.unparse(value).startswith(("ExclusionReason.", "UnavailableReason.")))
    policy = (_REPO / "src/main/python/common_lore_index/retrieval/lexical_policy.py").read_text()
    assert "excluded_reasons[b.binding_id] = reason.value" in policy and "policy_excluded_reasons[b.binding_id] = base_reason.value" in policy
    assert named <= set(floor.T3_REFUSAL_CODES)
    assert set(floor.T3_REFUSAL_CODES) == {reason.value for reason in floor.ExclusionReason} | {"projection_absent"}


@pytest.mark.parametrize("kind", ("reachable_false", "unreachable_true", "unobservable_true", "observable_none",
                                  "admission_disagrees", "admission_drifts"))
def test_each_reachability_disagreement_is_t9(tmp_path: Path, service: dict, kind: str) -> None:
    pair, fit = _setup(tmp_path)
    native, lexical = _slots(fit, Arm.NATIVE)[0], _slots(fit, Arm.LEXICAL)[0]
    values = dict(fit.reachable_baselines)
    postgres, pairing = _Postgres(), pair
    git: tuple | None = (1, 2, 3, 4)
    expected = {"T9_reachability_disagreement"}
    if kind == "reachable_false":
        values[native] = False
    elif kind == "unreachable_true":
        tasks = list(pair.inputs.tasks)
        tasks[native.ordinal - 1] = replace(tasks[native.ordinal - 1], native_patterns=())
        pairing = replace(pair, inputs=replace(pair.inputs, tasks=tuple(tasks)))
    elif kind == "unobservable_true":
        git = None
        expected.add("T2_baseline_unobservable")
    elif kind == "observable_none":
        values[native] = None
        expected.add("T2_baseline_unobservable")
    else:
        selected = tuple(pair.binding_ids[alias] for alias in pair.inputs.tasks[lexical.ordinal - 1].bindings)
        postgres.ordinals = {selected: lexical.ordinal}
        postgres.admits = {lexical.ordinal: [False] * 200 if kind == "admission_disagrees" else [True, False] * 100}
    result = _detailed(pairing, replace(fit, reachable_baselines=values), postgres, git=git)
    assert result.verdict is Preflight.TECHNICAL_FAILURE and set(result.technical) == expected
    assert result.floor == (("F3_native_plan_empty",) if kind == "unreachable_true" else ())


@pytest.mark.parametrize("plan,expected", ((_PLAN, ("T7_fusion_component_unready",)), ("c" * 64, ())))
def test_detailed_t7_requires_the_expected_plan_digest(tmp_path: Path, service: dict, plan: str, expected: tuple) -> None:
    pair, fit = _setup(tmp_path)
    object.__setattr__(fit, "_shortfall_binding", (id(fit), plan))
    assert _detailed(pair, fit).technical == expected
    assert floor.boolean_preflight(pair, fit, FitObservation) is Preflight.TECHNICAL_FAILURE
    over = replace(fit, query_tokens=dict(fit.query_tokens) | {min(fit.query_tokens): 513})
    object.__setattr__(over, "_shortfall_binding", (id(over), plan))
    assert _detailed(pair, over).floor == ("F8_record_tokens",) and _detailed(pair, over).technical == ()


def test_every_fit_condition_is_named_in_the_detailed_evaluation(tmp_path: Path, service: dict) -> None:
    pair, fit = _setup(tmp_path)
    docs = list(fit.document_tokens)
    oak = {key: () if key[0] == "oak" else value for key, value in fit.document_tokens.items()}
    cases: dict[tuple[str, ...], dict[str, Any]] = {
        ("F1_eligible_files",): {"document_tokens": dict.fromkeys(docs[:3], ()) | {k: (8,) for k in docs[3:]}},
        ("F1_eligible_files", "F2_binding_spread"): {"document_tokens": oak},
        ("F6_document_records",): {"document_tokens": dict.fromkeys(docs, (8,) * 4)},
        ("F6_document_records", "F7_combined_records"): {"document_tokens": dict.fromkeys(docs, (8,) * 21)},
        ("F8_record_tokens",): {"query_tokens": dict(fit.query_tokens) | {min(fit.query_tokens): 513}},
        ("F9_model_text",): {"model_text_bytes": 8 * 1024 * 1024 + 1},
    }
    for names, change in cases.items():
        result = _detailed(pair, replace(fit, **change))
        assert (result.verdict, result.floor, result.technical) == (Preflight.BELOW_FLOOR, names, ()), names
    (tmp_path / "multi").mkdir()
    multi = _rebound(tmp_path / "multi", {0: 2})
    result = _detailed(multi, ready_fit(multi))
    assert (result.verdict, result.floor, result.technical) == (Preflight.BELOW_FLOOR, ("F5_multi_entry_file",), ())
    zero = _detailed(pair, replace(fit, query_tokens=dict(fit.query_tokens) | {min(fit.query_tokens): 0}))
    assert (zero.verdict, zero.technical) == (Preflight.TECHNICAL_FAILURE, ("T4_zero_token_record",))
    for missing in (None, replace(fit, query_tokens={})):
        result = _detailed(pair, missing)
        assert (result.technical, result.detail, result.measurement_sha256) == (("T0_census_shape",), None, None)


def test_the_query_census_invariant_is_technical_in_the_detailed_evaluation(
    tmp_path: Path, service: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pair, fit = _setup(tmp_path)
    monkeypatch.setattr(floor, "MAX_QUERIES", len(fit.query_tokens) - 1)
    result = _detailed(pair, fit)
    assert (result.verdict, result.floor, result.technical) == (Preflight.TECHNICAL_FAILURE, (), ("T5_query_census",))
    below = _detailed(pair, replace(fit, document_tokens=dict.fromkeys(fit.document_tokens, ())))
    assert (below.verdict, below.technical) == (Preflight.TECHNICAL_FAILURE, ("T5_query_census",))
    assert below.floor == ("F1_eligible_files", "F2_binding_spread")


def test_a_readiness_object_issued_for_another_pair_is_refused(tmp_path: Path, service: dict) -> None:
    pair, fit = _setup(tmp_path)
    (tmp_path / "other").mkdir()
    other = bind_synthetic_w5(tmp_path / "other")[0]
    postgres = _Postgres()
    with pytest.raises(ValueError, match="matched_input:baseline_preflight_binding$"):
        floor.detailed_preflight(pair, fit, FitObservation, _readiness(other, postgres, (1, 2, 3, 4)), postgres,
                                 expected_plan_sha256=_PLAN)
    unissued = _readiness(pair, postgres, (1, 2, 3, 4))
    object.__setattr__(unissued, "_issued_identity", None)
    with pytest.raises(ValueError, match="matched_input:baseline_preflight_binding$"):
        floor.detailed_preflight(pair, fit, FitObservation, unissued, postgres, expected_plan_sha256=_PLAN)
    assert service["calls"] == []


@pytest.mark.parametrize("entries,gaps,floor_names", (
    ({0: 0}, (), ()),                                   # zero entries, measured by the fit
    ({0: 0}, (0,), ()),                                 # zero entries, no fit record
    ({0: 0, 1: 0}, (0, 1), ()),
    ({0: 2}, (), ("F5_multi_entry_file",)),
    ({0: 2}, (0,), ("F5_multi_entry_file",)),           # F5 without a fit record
    ({}, (0,), ()),                                     # one entry, no fit record (a gap file)
    ({}, (0, 12), ()),                                  # a gap file in each binding
    ({}, (0, 1, 2), ("F1_eligible_files",)),            # gaps count toward F1 as at 43d6659c (21 of 24)
))
def test_at_most_one_and_gap_files_in_both_evaluations(
    tmp_path: Path, service: dict, entries: dict, gaps: tuple, floor_names: tuple,
) -> None:
    """Spec section 4.2 (Appendix D, T6 and B1): no condition but F5, and only F1 when gaps leave fewer than 22."""
    pair = _rebound(tmp_path, entries)
    fit = _without(pair, ready_fit(pair), gaps)
    assert sum(1 for counts in fit.document_tokens.values() if counts) == 24 - len(gaps)
    expected = Preflight.BELOW_FLOOR if floor_names else Preflight.READY
    result = _detailed(pair, fit)
    assert (result.verdict, result.floor, result.technical) == (expected, floor_names, ())
    assert floor.boolean_preflight(pair, fit, FitObservation) is expected


def test_the_measurement_digest_is_stable_and_run_independent(tmp_path: Path, service: dict) -> None:
    pair, fit = _setup(tmp_path)
    base = _detailed(pair, fit)
    assert base.detail is not None and base.measurement_sha256 is not None and len(base.measurement_sha256) == 64
    reordered = replace(fit, document_tokens=dict(reversed(list(fit.document_tokens.items()))),
                        query_tokens=dict(reversed(list(fit.query_tokens.items()))),
                        reachable_baselines=dict(reversed(list(fit.reachable_baselines.items()))))
    shuffled = replace(pair, postgres_capture=replace(pair.postgres_capture, files=tuple(reversed(pair.postgres_capture.files))))
    assert floor.measurement_sha256(shuffled, reordered, base.detail) == base.measurement_sha256
    renamed = {binding: "bind1:" + str(index) * 64 for index, binding in enumerate(sorted(pair.binding_ids.values()))}
    rerun = replace(
        pair, binding_ids=MappingProxyType({alias: renamed[binding] for alias, binding in pair.binding_ids.items()}),
        postgres_capture=replace(pair.postgres_capture, lexical_generation_id="lexical-other",
                                 vector_generation_id="vector-other", files=tuple(
            replace(row, file=replace(row.file, binding_id=renamed[row.file.binding_id], snapshot_id="snap-other"))
            for row in pair.postgres_capture.files)))
    assert floor.measurement_sha256(rerun, fit, base.detail) == base.measurement_sha256
    changed = replace(fit, model_text_bytes=fit.model_text_bytes + 1)
    assert floor.measurement_sha256(pair, changed, base.detail) != base.measurement_sha256
    entries = replace(pair, postgres_capture=replace(pair.postgres_capture, files=(
        replace(pair.postgres_capture.files[0], lexical_entries=0), *pair.postgres_capture.files[1:])))
    assert floor.measurement_sha256(entries, fit, base.detail) != base.measurement_sha256
