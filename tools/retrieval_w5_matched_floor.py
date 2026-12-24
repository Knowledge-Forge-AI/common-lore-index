"""Floor and technical classification of the matched W5 preflight (ADR 0244; recovery spec section 4).

``classify_preflight`` in ``retrieval_w5_matched_attempt`` delegates to ``boolean_preflight``. This module must not
import that module, or anything that imports it, because the attempt module imports this one: the caller passes the
``FitObservation`` class, and the readiness and PostgreSQL objects stay unannotated (spec section 8.1, item 6).
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from hashlib import sha256
from typing import Any

from common_lore_index.ops.lexical_publication import resolve_ops_graph
from common_lore_index.retrieval.lexical_envelopes import resolve_lexical_query_scope
from common_lore_index.retrieval.lexical_policy import build_lexical_generation_policy
from common_lore_index.retrieval.projection_policy import ExclusionReason
from common_lore_index.retrieval.query_contracts import CapabilityState, UnavailableReason
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_design import Arm, Preflight, Slot
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_publications import MatchedPublications, publication_pair_sha256, refusal_for

F1_ELIGIBLE_FILES = "F1_eligible_files"
F2_BINDING_SPREAD = "F2_binding_spread"
F3_NATIVE_PLAN_EMPTY = "F3_native_plan_empty"
F5_MULTI_ENTRY_FILE = "F5_multi_entry_file"
F6_DOCUMENT_RECORDS = "F6_document_records"
F7_COMBINED_RECORDS = "F7_combined_records"
F8_RECORD_TOKENS = "F8_record_tokens"
F9_MODEL_TEXT = "F9_model_text"
T0_CENSUS_SHAPE = "T0_census_shape"
T1_NATIVE_BINDING_MISSING = "T1_native_binding_missing"
T2_BASELINE_UNOBSERVABLE = "T2_baseline_unobservable"
T3_LEXICAL_SCOPE = "T3_lexical_scope"
T4_ZERO_TOKEN_RECORD = "T4_zero_token_record"
T5_QUERY_CENSUS = "T5_query_census"
T7_FUSION_COMPONENT_UNREADY = "T7_fusion_component_unready"
T9_REACHABILITY_DISAGREEMENT = "T9_reachability_disagreement"
T10_MEASUREMENT_DRIFT = "T10_measurement_drift"
REACHABLE = "reachable"

FLOOR_CONDITIONS = (
    F1_ELIGIBLE_FILES, F2_BINDING_SPREAD, F3_NATIVE_PLAN_EMPTY, F5_MULTI_ENTRY_FILE, F6_DOCUMENT_RECORDS,
    F7_COMBINED_RECORDS, F8_RECORD_TOKENS, F9_MODEL_TEXT,
)
# T10_measurement_drift is evaluated only for launch, by ``launch_preflight``, whose only caller is
# ``run_matched_ranking`` (spec sections 3.1 and 4.1). It is therefore not one of the detailed evaluation's names.
TECHNICAL_CONDITIONS = (
    T0_CENSUS_SHAPE, T1_NATIVE_BINDING_MISSING, T2_BASELINE_UNOBSERVABLE, T3_LEXICAL_SCOPE, T4_ZERO_TOKEN_RECORD,
    T5_QUERY_CENSUS, T7_FUSION_COMPONENT_UNREADY, T9_REACHABILITY_DISAGREEMENT,
)
DETAIL_CODES = (REACHABLE, F3_NATIVE_PLAN_EMPTY, T1_NATIVE_BINDING_MISSING, T2_BASELINE_UNOBSERVABLE, T3_LEXICAL_SCOPE)
# Every immediate envelope code resolve_lexical_query_scope can produce: graph privacy, a binding exclusion reason
# (values of ExclusionReason, lexical_policy.py:233-241), unresolved_inherit_policy, and projection_absent.
T3_REFUSAL_CODES = tuple(sorted({reason.value for reason in ExclusionReason} | {UnavailableReason.PROJECTION_ABSENT.value}))

MIN_ELIGIBLE_FILES = 22
MIN_ELIGIBLE_BINDINGS = 2
MAX_DOCUMENT_RECORDS = 80
MAX_QUERIES = 24
MAX_RECORDS = 500
MAX_RECORD_TOKENS = 512
MAX_MODEL_TEXT_BYTES = 8 * 1024 * 1024
MEASUREMENT_SCHEMA = "cloe-w5-preflight-measurement-v1"


@dataclass(frozen=True, slots=True)
class Census:
    """The document, scoped fusion-query and required-baseline keys the inputs demand of a fit."""

    documents: frozenset[tuple[str, str]]
    queries: frozenset[int]
    baselines: frozenset[Slot]


@dataclass(frozen=True, slots=True)
class _Measured:
    eligible: frozenset[tuple[str, str]]
    document_tokens: tuple[int, ...]
    all_tokens: tuple[int, ...]
    queries: int
    unobservable: bool


@dataclass(frozen=True, slots=True)
class OldPredicate:
    """The ``43d6659c`` verdict and its ten clauses, ``None`` where that code returned before evaluating them."""

    verdict: Preflight
    clauses: tuple[bool, ...] | None


@dataclass(frozen=True, slots=True)
class ReachabilityDetail:
    """Per required baseline slot: the section 4.3 code, any immediate refusal code, and lexical admission."""

    codes: Mapping[Slot, str]
    refusal_codes: Mapping[Slot, str]
    admitted: Mapping[Slot, tuple[bool, bool]]


@dataclass(frozen=True, slots=True)
class DetailedPreflight:
    verdict: Preflight
    floor: tuple[str, ...]
    technical: tuple[str, ...]
    detail: ReachabilityDetail | None
    measurement_sha256: str | None


def census(publications: MatchedPublications) -> Census:
    inputs = publications.inputs
    return Census(
        frozenset((file.binding, file.path) for file in inputs.files),
        frozenset(task.case.ordinal for task in inputs.tasks if refusal_for(task, Arm.FUSION) is None),
        frozenset(slot for slot in inputs.slots if slot.arm is not Arm.FUSION
                  and refusal_for(inputs.tasks[slot.ordinal - 1], slot.arm) is None),
    )


def _measure(publications: MatchedPublications, fit: Any, fit_class: Any, *, past_unobservable: bool) -> _Measured | None:
    """The ``43d6659c`` checks, in order and with their codes. ``None`` is a ``T0`` (or boolean ``T2``) return."""
    if fit is None:
        return None
    require_match(type(fit) is fit_class
                  and fit.evaluation_sha256 == publications.inputs.commitment.evaluation_sha256
                  and fit.publication_pair_sha256 == publication_pair_sha256(publications), "fit_binding")
    expected = census(publications)
    if (fit.document_tokens.keys() != expected.documents or fit.query_tokens.keys() != expected.queries
            or fit.reachable_baselines.keys() != expected.baselines):
        return None
    unobservable = any(value is None for value in fit.reachable_baselines.values())
    if unobservable and not past_unobservable:
        return None
    require_match(all(type(value) is bool or (past_unobservable and value is None)
                      for value in fit.reachable_baselines.values()), "fit_baseline_shape")
    counts = tuple(fit.document_tokens.values())
    require_match(all(type(values) is tuple for values in counts), "fit_document_shape")
    require_match(all(type(key) is int for key in fit.query_tokens), "fit_query_identity")
    document_tokens = tuple(value for values in counts for value in values)
    all_tokens = document_tokens + tuple(fit.query_tokens.values())
    require_match(all(type(value) is int and value >= 0 for value in all_tokens)
                  and type(fit.model_text_bytes) is int and fit.model_text_bytes > 0, "fit_measurement")
    eligible = frozenset(key for key, values in fit.document_tokens.items() if values)
    return _Measured(eligible, document_tokens, all_tokens, len(expected.queries), unobservable)


def preflight_43d6659c(publications: MatchedPublications, fit: Any, fit_class: Any) -> OldPredicate:
    """Replica of the ``43d6659c`` ``classify_preflight`` verdict, with its ten clauses evaluated separately."""
    measured = _measure(publications, fit, fit_class, past_unobservable=False)
    if measured is None:
        return OldPredicate(Preflight.TECHNICAL_FAILURE, None)
    tokens = measured.all_tokens
    clauses = (
        len(measured.eligible) < MIN_ELIGIBLE_FILES,
        {alias for alias, _ in measured.eligible} != set(publications.inputs.public_bindings),
        not all(fit.reachable_baselines.values()),
        any(row.lexical_entries != 1 for row in publications.postgres_capture.files),
        len(measured.document_tokens) > MAX_DOCUMENT_RECORDS,
        measured.queries > MAX_QUERIES,
        len(tokens) > MAX_RECORDS,
        bool(tokens) and min(tokens) == 0,
        bool(tokens) and max(tokens) > MAX_RECORD_TOKENS,
        fit.model_text_bytes > MAX_MODEL_TEXT_BYTES,
    )
    return OldPredicate(Preflight.BELOW_FLOOR if any(clauses) else Preflight.READY, clauses)


def _fit_conditions(publications: MatchedPublications, fit: Any, measured: _Measured) -> tuple[set[str], set[str]]:
    """Floor and technical names that both evaluations derive from ``(pair, fit)`` alone (no ``T7``)."""
    tokens = measured.all_tokens
    public = set(publications.inputs.public_bindings)
    floor: set[str] = set()
    technical: set[str] = set()
    for name, holds in (
        (F1_ELIGIBLE_FILES, len(measured.eligible) < MIN_ELIGIBLE_FILES),
        (F2_BINDING_SPREAD, len({alias for alias, _ in measured.eligible} & public) < MIN_ELIGIBLE_BINDINGS),
        # At most one entry (protocol lines 28-33): a zero-entry file raises nothing (spec section 4.2, Appendix D).
        (F5_MULTI_ENTRY_FILE, any(row.lexical_entries > 1 for row in publications.postgres_capture.files)),
        (F6_DOCUMENT_RECORDS, len(measured.document_tokens) > MAX_DOCUMENT_RECORDS),
        (F7_COMBINED_RECORDS, len(tokens) > MAX_RECORDS),
        (F8_RECORD_TOKENS, bool(tokens) and max(tokens) > MAX_RECORD_TOKENS),
        (F9_MODEL_TEXT, fit.model_text_bytes > MAX_MODEL_TEXT_BYTES),
    ):
        if holds:
            floor.add(name)
    for name, holds in (
        (T4_ZERO_TOKEN_RECORD, bool(tokens) and min(tokens) == 0),
        (T5_QUERY_CENSUS, measured.queries > MAX_QUERIES),
    ):
        if holds:
            technical.add(name)
    return floor, technical


def _verdict(floor: set[str], technical: set[str]) -> Preflight:
    if technical:
        return Preflight.TECHNICAL_FAILURE
    return Preflight.BELOW_FLOOR if floor else Preflight.READY


def boolean_preflight(publications: MatchedPublications, fit: Any, fit_class: Any) -> Preflight:
    """The section 4 verdict from ``(pair, fit)`` alone: any ``False`` baseline is a floor shortfall."""
    measured = _measure(publications, fit, fit_class, past_unobservable=False)
    if measured is None:
        return Preflight.TECHNICAL_FAILURE
    floor, technical = _fit_conditions(publications, fit, measured)
    binding = fit._shortfall_binding
    # Without a plan digest, a binding to this fit object is enough (spec section 4.2; Appendix D, N2).
    if binding is not None and binding[0] == id(fit) and F8_RECORD_TOKENS not in floor:
        technical.add(T7_FUSION_COMPONENT_UNREADY)
    if technical:
        return Preflight.TECHNICAL_FAILURE
    # Any False reachability boolean is a baseline shortfall here, exactly as at 43d6659c (spec section 4).
    return Preflight.BELOW_FLOOR if floor or not all(fit.reachable_baselines.values()) else Preflight.READY


def _immediate_code(envelope: Any) -> str:
    """The code an immediate admission envelope carries, failing closed outside ``T3``'s list."""
    if envelope.capability_state is CapabilityState.REFUSED:
        code = envelope.refusal_code
    elif envelope.capability_state is CapabilityState.UNAVAILABLE:
        code = envelope.unavailable_reason
    else:
        code = None
    require_match(code in T3_REFUSAL_CODES, "floor_lexical_refusal_code")
    return code


def reachability_detail(publications: MatchedPublications, readiness, postgres) -> ReachabilityDetail:
    """Recompute section 4.3's code for every required baseline slot from the inputs the readiness attestation used."""
    readiness.observations(publications)
    git_identity = readiness._git_identity
    native_bindings = {row.file.binding_id for row in publications.sqlite_capture.files}
    codes: dict[Slot, str] = {}
    refusals: dict[Slot, str] = {}
    admitted: dict[Slot, tuple[bool, bool]] = {}
    required = census(publications).baselines
    for slot in (item for item in publications.inputs.slots if item in required):
        task = publications.inputs.tasks[slot.ordinal - 1]
        selected = tuple(publications.binding_ids[alias] for alias in task.bindings)
        if slot.arm is Arm.NATIVE:
            if git_identity is None:
                codes[slot] = T2_BASELINE_UNOBSERVABLE
            elif not set(selected) <= native_bindings:
                codes[slot] = T1_NATIVE_BINDING_MISSING
            else:
                codes[slot] = REACHABLE if task.native_patterns else F3_NATIVE_PLAN_EMPTY
            continue
        lexical = task.lexical
        require_match(lexical is not None, "missing_lexical_plan")
        assert lexical is not None
        request = replace(lexical, selected_binding_ids=selected)
        before = postgres.admits_lexical(request)
        graph = resolve_ops_graph(postgres.config, postgres.publication.graph_id)
        result = resolve_lexical_query_scope(
            graph_id=graph.id, lexical_policy=build_lexical_generation_policy(graph), request=request,
        )
        after = postgres.admits_lexical(request)
        admitted[slot] = (before, after)
        if result.immediate_envelope is not None:
            refusals[slot] = _immediate_code(result.immediate_envelope)
            codes[slot] = T3_LEXICAL_SCOPE
        elif result.pre_omissions or result.admitted_binding_ids != request.selected_binding_ids:
            codes[slot] = T3_LEXICAL_SCOPE
        else:
            codes[slot] = REACHABLE
    return ReachabilityDetail(codes, refusals, admitted)


def _agrees(code: str, value: object) -> bool:
    if code == REACHABLE:
        return value is True
    if code == T2_BASELINE_UNOBSERVABLE:
        return value is None
    return value is False


def measurement_sha256(publications: MatchedPublications, fit: Any, detail: ReachabilityDetail) -> str:
    """Section 4.4: a run-independent digest of the measured census, rank-free and gold-free."""
    aliases = {binding: alias for alias, binding in publications.binding_ids.items()}
    return sha256(canonical_bytes({
        "schema": MEASUREMENT_SCHEMA,
        "evaluation_sha256": publications.inputs.commitment.evaluation_sha256,
        "documents": sorted([alias, path, list(counts)] for (alias, path), counts in fit.document_tokens.items()),
        "queries": sorted([ordinal, count] for ordinal, count in fit.query_tokens.items()),
        "model_text_bytes": fit.model_text_bytes,
        "lexical_entries": sorted([aliases[row.file.binding_id], row.file.source_relative_path, row.lexical_entries]
                                  for row in publications.postgres_capture.files),
        "reachability": sorted([slot.ordinal, slot.arm.value, code] for slot, code in detail.codes.items()),
    })).hexdigest()


def detailed_preflight(
    publications: MatchedPublications, fit: Any, fit_class: Any, readiness, postgres, *, expected_plan_sha256: str,
) -> DetailedPreflight:
    """The section 4 classification with reachability detail, ``T9`` and the measurement digest."""
    measured = _measure(publications, fit, fit_class, past_unobservable=True)
    if measured is None:
        return DetailedPreflight(Preflight.TECHNICAL_FAILURE, (), (T0_CENSUS_SHAPE,), None, None)
    floor, technical = _fit_conditions(publications, fit, measured)
    if fit._shortfall_binding == (id(fit), expected_plan_sha256) and F8_RECORD_TOKENS not in floor:
        technical.add(T7_FUSION_COMPONENT_UNREADY)
    if measured.unobservable:
        technical.add(T2_BASELINE_UNOBSERVABLE)
    detail = reachability_detail(publications, readiness, postgres)
    for slot, code in detail.codes.items():
        value = fit.reachable_baselines[slot]
        if not _agrees(code, value) or any(seen is not value for seen in detail.admitted.get(slot, ())):
            technical.add(T9_REACHABILITY_DISAGREEMENT)
        if code in FLOOR_CONDITIONS:
            floor.add(code)
        elif code != REACHABLE:
            technical.add(code)
    return DetailedPreflight(_verdict(floor, technical), tuple(sorted(floor)), tuple(sorted(technical)), detail,
                             measurement_sha256(publications, fit, detail))


def launch_preflight(
    publications: MatchedPublications, fit: Any, fit_class: Any, readiness, postgres, *, expected_plan_sha256: str,
    expected_measurement_sha256: str | None,
) -> tuple[Preflight, tuple[str, ...], tuple[str, ...], str | None]:
    """Launch's detailed evaluation, as the v2 terminal records it (spec section 3.1).

    Returns the detailed verdict, the floor and technical names, and the measurement digest. ``T10`` is evaluated
    exactly when the approved plan carries an expected digest, whatever the verdict, and holds when the evaluated
    digest differs or is ``None``. It joins the technical names but not the verdict: launch's status mapping and
    gate apply it themselves. Only ``run_matched_ranking`` calls this; the section 5 diagnostic does not.
    """
    result = detailed_preflight(publications, fit, fit_class, readiness, postgres,
                                expected_plan_sha256=expected_plan_sha256)
    technical = result.technical
    if expected_measurement_sha256 is not None and result.measurement_sha256 != expected_measurement_sha256:
        technical = tuple(sorted((*technical, T10_MEASUREMENT_DRIFT)))
    return result.verdict, result.floor, technical, result.measurement_sha256
