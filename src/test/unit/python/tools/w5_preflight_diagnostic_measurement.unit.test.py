"""W5 recovery R5a: one generated cohort per section 4 condition through P's measurement (spec sections 4, 5.3).

The pair is the generated synthetic matched cohort. The readiness object is the real ``MatchedBaselineReadiness``;
lexical admission runs the floor module's own call sequence against a stub PostgreSQL owner whose service seams
return real resolution and envelope objects (the pattern of ``retrieval_w5_matched_floor_detail.unit.test.py``).
Each cohort's fit is injected, so ``T4`` and ``T5``, which no verified child output can reach, are covered too.
"""

from dataclasses import replace
import json
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from typing import Any

import pytest

from common_lore_index.retrieval.lexical_envelopes import LexicalScopeResolution
from common_lore_index.retrieval.query_contracts import OmissionRecord, QueryScope, refused_envelope, unavailable_envelope
from common_lore_index_test_support.retrieval_w5_matched_fixture import bind_synthetic_w5, ready_fit, synthetic_policy
import retrieval_w5_matched_floor as floor
import w5_preflight_diagnostic_output as output
from retrieval_public_text_request import DualArmRequestRefusal
from retrieval_semantic_generator_kernel import SemanticMode, SemanticText
from retrieval_w5_matched_attempt import FitObservation, publication_pair_sha256
from retrieval_w5_matched_baselines import MatchedBaselineReadiness
from retrieval_w5_matched_design import Arm
from retrieval_w5_matched_publications import MatchedPublications, bind_matched_publications, full_policy_digest
from w5_preflight_diagnostic_measurement import measure
from w5_preflight_diagnostic_requests import MeasuredText, SplitRequests, combined_caps_passed

_PLAN = "a" * 64


class _Postgres:
    def __init__(self) -> None:
        self.config = object()
        self.publication = SimpleNamespace(graph_id="graph-generated")
        self.refuse: set[tuple[str, ...]] = set()

    def admits_lexical(self, request: Any) -> bool:
        return request.selected_binding_ids not in self.refuse


def _scope(request: Any) -> QueryScope:
    return QueryScope(graph_id="graph-generated", backend="postgresql",
                      selected_binding_ids=request.selected_binding_ids).validate()


def _resolution(request: Any, *, admitted: tuple[str, ...] | None = None, omissions: tuple = (),
                envelope: Any = None) -> LexicalScopeResolution:
    selected = request.selected_binding_ids if admitted is None else admitted
    return LexicalScopeResolution(_scope(request), request.resolved_requested_mode(), request.effective_query_mode(),
                                  selected, selected, omissions, envelope)


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    seams: dict[str, Any] = {"outcome": lambda request: _resolution(request)}
    monkeypatch.setattr(floor, "resolve_ops_graph", lambda config, graph_id: SimpleNamespace(id=graph_id))
    monkeypatch.setattr(floor, "build_lexical_generation_policy", lambda graph: ("policy", graph.id))
    monkeypatch.setattr(floor, "resolve_lexical_query_scope",
                        lambda *, graph_id, lexical_policy, request: seams["outcome"](request))
    return seams


def _readiness(pair: MatchedPublications, postgres: Any, git: tuple | None) -> Any:
    observations = MappingProxyType(dict(ready_fit(pair).reachable_baselines))
    readiness = MatchedBaselineReadiness(pair, None, postgres, Path("/generated/git"), git, observations)  # type: ignore[arg-type]
    object.__setattr__(readiness, "_issued_identity", id(readiness))
    return readiness


def _requests(pair: MatchedPublications, documents: int, caps: bool | None = None) -> SplitRequests:
    docs = tuple(SemanticText(f"document:{index}", "generated public text", SemanticMode.DOCUMENT)
                 for index in range(documents))
    # Replaced pairs are not factory-issued, so the census builds the generated query records here.
    queries = tuple(SemanticText(f"query:matched-{ordinal:02}", "generated clue", SemanticMode.QUERY)
                    for ordinal in sorted(floor.census(pair).queries))
    passed = combined_caps_passed(docs, (*docs, *queries), 4096) if caps is None else caps
    return SplitRequests(b"{}", b"{}", docs, queries, passed)


def _measure(pair: MatchedPublications, fit: Any, postgres: Any = None, *, git: tuple | None = (1, 2, 3, 4),
             caps: bool | None = None) -> dict[str, Any]:
    postgres = postgres or _Postgres()
    documents = sum(len(counts) for counts in fit.document_tokens.values()) if fit is not None else 24
    return measure(pair, fit, baseline_readiness=_readiness(pair, postgres, git), postgres=postgres,
                   plan_sha256=_PLAN, requests=_requests(pair, documents, caps),
                   preparation=SimpleNamespace(exclusions=()),  # type: ignore[arg-type]
                   text=MeasuredText((), (), 1))


def _held(measurement: dict[str, Any]) -> dict[str, int | None]:
    return {name: entry.get("count") for name, entry in measurement["conditions"].items() if entry["held"]}


def _rebound(tmp_path: Path, entries: dict[int, int]) -> MatchedPublications:
    pair, _, _, captures, _, _ = bind_synthetic_w5(tmp_path)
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


def _slots(fit: Any, arm: Arm) -> list:
    return sorted((slot for slot in fit.reachable_baselines if slot.arm is arm), key=lambda slot: slot.ordinal)


def test_a_ready_cohort_holds_no_condition_and_leaks_nothing(tmp_path: Path, service: dict) -> None:
    pair, fit = (pair := bind_synthetic_w5(tmp_path)[0]), ready_fit(pair)
    result = _measure(pair, fit)
    queries = len(fit.query_tokens)
    assert _held(result) == {} and result["request_caps_passed"] is True
    assert {name: entry["count"] for name, entry in result["conditions"].items() if "count" in entry and entry["count"]} \
        == {"F6_document_records": 24, "F7_combined_records": 24 + queries, "T5_query_census": queries}
    assert result["p_old"] == {"verdict": "ready", "clauses": [False] * 10} and result["query_records"] == queries
    detail = floor.detailed_preflight(pair, fit, FitObservation, _readiness(pair, _Postgres(), (1, 2, 3, 4)),
                                      _Postgres(), expected_plan_sha256=_PLAN)
    assert result["measurement_sha256"] == detail.measurement_sha256
    raw = output.canonical(result)
    assert output.read_measurement(raw) == result
    forbidden = {alias for alias in (*pair.inputs.public_bindings, *pair.inputs.denied_bindings)}
    forbidden |= {item.path for item in pair.inputs.files} | {item.path.removesuffix(".py") for item in pair.inputs.files}
    forbidden |= set(pair.binding_ids.values()) | {task.clue for task in pair.inputs.tasks}
    forbidden |= {pattern for task in pair.inputs.tasks for pattern in task.native_patterns}
    forbidden |= {task.lexical.query for task in pair.inputs.tasks if task.lexical is not None}
    forbidden |= {"query:matched", "document:", "sha256:", "vector", ".py"}
    # Only the closed schema names, digests, counts and booleans may appear: scan the string values and keys apart.
    keys = {key for key in _keys(json.loads(raw))}
    assert keys <= _ALLOWED_KEYS
    values = [value for value in _strings(json.loads(raw))]
    assert all(value in _ALLOWED_VALUES or (len(value) == 64 and set(value) <= set("0123456789abcdef"))
               for value in values), values
    assert not [item for item in forbidden if item and any(item in value for value in values)]

    def walk(value: object) -> None:
        assert type(value) is not float
        for child in (value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()):
            walk(child)
    walk(json.loads(raw))


_ALLOWED_KEYS = {
    *output.CONDITIONS, *output.T3_REFUSAL_CODES, *output.EXCLUSION_CATEGORIES, *output.LEXICAL_ROWS,
    *output.FIT_COLUMNS, *output.PUBLICATION_FIELDS, "held", "count", "schema", "commitment_sha256", "publication",
    "measurement_sha256", "conditions", "t3_codes", "t3_scope_only", "disclosures", "request_caps_passed", "p_old",
    "query_records", "files", "eligible_files", "public_bindings", "bindings_without_eligible", "lexical_table",
    "exclusions", "gap", "gap_covered", "g4_fileless", "zero_entry_measured", "zero_entry_unmeasured", "truncated",
    "verdict", "clauses",
}
_ALLOWED_VALUES = {output.MEASUREMENT_SCHEMA, *output.VERDICTS}


def _keys(value: object) -> list[str]:
    if isinstance(value, dict):
        return [*value, *(key for child in value.values() for key in _keys(child))]
    return [key for child in value for key in _keys(child)] if isinstance(value, list) else []


def _strings(value: object) -> list[str]:
    if isinstance(value, dict):
        return [item for child in value.values() for item in _strings(child)]
    if isinstance(value, list):
        return [item for child in value for item in _strings(child)]
    return [value] if isinstance(value, str) else []


def _cohort(tmp_path: Path, name: str) -> tuple[MatchedPublications, Any, dict[str, Any]]:
    pair = bind_synthetic_w5(tmp_path)[0]
    fit = ready_fit(pair)
    docs = list(fit.document_tokens)
    queries = dict(fit.query_tokens)
    first = min(queries)
    options: dict[str, Any] = {}
    if name == "F1":
        fit = replace(fit, document_tokens=dict.fromkeys(docs[:3], ()) | {key: (8,) for key in docs[3:]})
    elif name == "F2":
        fit = replace(fit, document_tokens={key: () if key[0] == "oak" else (8,) for key in docs})
    elif name == "F3":
        native = _slots(fit, Arm.NATIVE)[0]
        tasks = list(pair.inputs.tasks)
        tasks[native.ordinal - 1] = replace(tasks[native.ordinal - 1], native_patterns=())
        pair = replace(pair, inputs=replace(pair.inputs, tasks=tuple(tasks)))
        fit = replace(fit, reachable_baselines=dict(fit.reachable_baselines) | {native: False})
    elif name == "F5":
        (tmp_path / "rebound").mkdir()
        pair = _rebound(tmp_path / "rebound", {0: 2, 5: 3})
        fit = ready_fit(pair)
    elif name in ("F6", "F7"):
        fit = replace(fit, document_tokens=dict.fromkeys(docs, (8,) * (4 if name == "F6" else 21)))
    elif name == "F8":
        fit = replace(fit, query_tokens=queries | {first: 513, first + 1: 600})
    elif name == "F9":
        fit = replace(fit, model_text_bytes=8 * 1024 * 1024 + 1)
    elif name == "T1":
        oak = pair.binding_ids["oak"]
        pair = replace(pair, sqlite_capture=replace(pair.sqlite_capture, files=tuple(
            row for row in pair.sqlite_capture.files if row.file.binding_id != oak)))
        missing = [slot for slot in _slots(fit, Arm.NATIVE) if "oak" in pair.inputs.tasks[slot.ordinal - 1].bindings]
        fit = replace(fit, publication_pair_sha256=publication_pair_sha256(pair),
                      reachable_baselines=dict(fit.reachable_baselines) | dict.fromkeys(missing, False))
    elif name == "T2":
        fit = replace(fit, reachable_baselines=dict(fit.reachable_baselines) | dict.fromkeys(_slots(fit, Arm.NATIVE)))
        options["git"] = None
    elif name == "T4":
        fit = replace(fit, query_tokens=queries | {first: 0})
    elif name == "T7":
        object.__setattr__(fit, "_shortfall_binding", (id(fit), _PLAN))
    elif name == "T9":
        fit = replace(fit, reachable_baselines=dict(fit.reachable_baselines) | {_slots(fit, Arm.NATIVE)[0]: False})
    return pair, fit, options


@pytest.mark.parametrize("name,expected", (
    ("F1", {"F1_eligible_files": 3}),
    ("F2", {"F1_eligible_files": 12, "F2_binding_spread": 1}),
    ("F3", {"F3_native_plan_empty": 1}),
    ("F5", {"F5_multi_entry_file": 2}),
    ("F6", {"F6_document_records": 81}),
    ("F7", {"F6_document_records": 81, "F7_combined_records": 501}),
    ("F8", {"F8_record_tokens": 2}),
    ("F9", {"F9_model_text": None}),
    ("T1", "T1_native_binding_missing"),
    ("T2", "T2_baseline_unobservable"),
    ("T4", {"T4_zero_token_record": 1}),
    ("T7", {"T7_fusion_component_unready": 1}),
    ("T9", {"T9_reachability_disagreement": 1}),
))
def test_one_generated_cohort_per_condition(tmp_path: Path, service: dict, name: str, expected: Any) -> None:
    pair, fit, options = _cohort(tmp_path, name)
    result = _measure(pair, fit, **options)
    held = _held(result)
    if isinstance(expected, str):
        assert set(held) == {expected} and held[expected] == len(_slots(fit, Arm.NATIVE)) - (
            0 if name == "T2" else sum(1 for slot in _slots(fit, Arm.NATIVE) if fit.reachable_baselines[slot]))
    else:
        assert held == expected
    detailed = floor.detailed_preflight(pair, fit, FitObservation, _readiness(pair, _Postgres(), options.get("git", (1, 2, 3, 4))),
                                        _Postgres(), expected_plan_sha256=_PLAN)
    assert set(held) == set(detailed.floor) | set(detailed.technical)
    assert result["disclosures"]["truncated"] is (name == "F8")
    old = floor.preflight_43d6659c(pair, fit, FitObservation)
    assert result["p_old"] == {"verdict": old.verdict.value, "clauses": None if old.clauses is None else list(old.clauses)}
    if name == "T2":
        assert result["p_old"] == {"verdict": "technical_failure", "clauses": None}
    if name in ("F6", "F7"):
        assert result["request_caps_passed"] is False


def _refusal(code: str):
    if code == "projection_absent":
        return lambda request: _resolution(request, admitted=(), envelope=unavailable_envelope(
            requested_mode=request.resolved_requested_mode(), scope=_scope(request), reason=code))
    return lambda request: _resolution(request, admitted=(), envelope=refused_envelope(
        requested_mode=request.resolved_requested_mode(), scope=_scope(request), refusal_code=code))


@pytest.mark.parametrize("code", (*floor.T3_REFUSAL_CODES, "scope_only"))
def test_t3_counts_each_refusal_code_and_the_scope_only_slots(tmp_path: Path, service: dict, code: str) -> None:
    pair = bind_synthetic_w5(tmp_path)[0]
    fit = ready_fit(pair)
    lexical = _slots(fit, Arm.LEXICAL)
    if code == "scope_only":
        def outcome(request: Any) -> LexicalScopeResolution:
            omission = OmissionRecord(request.selected_binding_ids[0], None, "binding_not_selected", "generated")
            return _resolution(request, omissions=(omission.validate(),))
        service["outcome"] = outcome
    else:
        service["outcome"] = _refusal(code)
    postgres = _Postgres()
    postgres.refuse = {tuple(pair.binding_ids[alias] for alias in pair.inputs.tasks[slot.ordinal - 1].bindings)
                       for slot in lexical}
    result = _measure(pair, replace(fit, reachable_baselines=dict(fit.reachable_baselines) | dict.fromkeys(lexical, False)),
                      postgres)
    assert _held(result) == {"T3_lexical_scope": len(lexical)}
    expected = dict.fromkeys(floor.T3_REFUSAL_CODES, 0) | ({} if code == "scope_only" else {code: len(lexical)})
    assert result["t3_codes"] == expected
    assert result["t3_scope_only"] == (len(lexical) if code == "scope_only" else 0)


def test_the_query_census_invariant_counts_when_the_cap_is_lowered(
    tmp_path: Path, service: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``T5`` cannot hold on real inputs (at most 24 fusion slots); lowering the cap in both modules exercises it."""
    pair = bind_synthetic_w5(tmp_path)[0]
    fit = ready_fit(pair)
    monkeypatch.setattr(floor, "MAX_QUERIES", len(fit.query_tokens) - 1)
    monkeypatch.setitem(output.CAPPED, "T5_query_census", len(fit.query_tokens) - 1)
    assert _held(_measure(pair, fit)) == {"T5_query_census": len(fit.query_tokens)}


def test_a_t0_fit_is_refused_so_the_diagnostic_is_incomplete(tmp_path: Path, service: dict) -> None:
    pair = bind_synthetic_w5(tmp_path)[0]
    for fit in (None, replace(ready_fit(pair), query_tokens={})):
        with pytest.raises(ValueError, match="matched_input:w5_diagnostic_census_shape$"):
            _measure(pair, fit)


def test_request_caps_passed_is_the_combined_census_and_cap_check() -> None:
    query = tuple(SemanticText(f"query:matched-{index:02}", "generated clue", SemanticMode.QUERY) for index in range(24))

    def documents(count: int, text: str = "generated public text") -> tuple[SemanticText, ...]:
        return tuple(SemanticText(f"document:{index}", text, SemanticMode.DOCUMENT) for index in range(count))

    assert combined_caps_passed(documents(80), (*documents(80), *query), 4096) is True
    assert combined_caps_passed(documents(81), (*documents(81), *query), 4096) is False        # F6
    assert combined_caps_passed(documents(477), (*documents(477), *query), 4096) is False      # F7: 501 records
    assert combined_caps_passed(documents(0), query, 4096) is False
    big = documents(9, "x" * (1024 * 1024))
    assert combined_caps_passed(big, (*big, *query), 4096) is False                            # text over 8 MiB
    assert combined_caps_passed(documents(80), (*documents(80), *query), 8 * 1024 * 1024 + 1) is False
    with pytest.raises(DualArmRequestRefusal):
        bad = documents(1, "\ud800")
        combined_caps_passed(bad, (*bad, *query), 4096)
