"""Measurement guest P: the fit, the section 4 evaluation and the output of the W5 preflight diagnostic (ADR 0244).

Recovery spec sections 4, 5.1 and 5.3. P receives only each verifier child's output. It requires each child's
record-id sequence to equal its partition and its identities to equal its request's, builds the ``FitObservation``
as ``matched_worker_fit`` does (``retrieval_w5_matched_exact.py:234-257``), and evaluates section 4 with the floor
module's own functions: the detailed evaluation, the ``43d6659c`` replica ``P_old`` and the section 4.4 digest.

**Shortfall binding.** ``matched_worker_fit`` binds ``_shortfall_binding`` only when no vector generation exists,
and that path requires the generation to be partial (``exact.py:206-219,256-257``); with a generation it requires no
truncation. The diagnostic never provisions, so it binds exactly when either child's generation is partial, to the
diagnostic plan digest. That is the only mapping under which the split fit equals ``matched_worker_fit`` on both
partial and complete cohorts (R5a's equality test).

The output carries counts, booleans and digests only (section 5.3); ``w5_preflight_diagnostic_output`` validates it.
"""

from collections.abc import Mapping
import json
from types import MappingProxyType
from typing import Any

import retrieval_w5_matched_floor as floor
from common_lore_index.storage.semantic_candidates import digest_json
from retrieval_public_text_descriptors import PublicTextPreparation
from retrieval_semantic_generator_kernel import QUERY_PREFIX, SemanticMode, SemanticText
from retrieval_supplement_primitives import digest_bytes
from retrieval_w5_matched_attempt import FitObservation, publication_pair_sha256
from retrieval_w5_matched_baselines import MatchedBaselineReadiness
from retrieval_w5_matched_exact import _require_document_scope
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_publications import MatchedPublications
from w5_preflight_diagnostic_disclosure import disclosures, publication_identities
from w5_preflight_diagnostic_exchange import VerifierOutput
from w5_preflight_diagnostic_output import (
    DOCUMENT_SATURATION, MEASUREMENT_SCHEMA, QUERY_SATURATION, RECORD_SATURATION, validate_measurement,
)
from w5_preflight_diagnostic_requests import MeasuredText, SplitRequests


def _model_bytes(record: SemanticText) -> int:
    prefix = QUERY_PREFIX if SemanticMode(record.mode) is SemanticMode.QUERY else ""
    return len((prefix + record.text).encode("utf-8"))


def _require_output(output: VerifierOutput, raw: bytes, records: tuple[SemanticText, ...], mode: str,
                    identities: Mapping[str, str]) -> None:
    """One child's output is bound to exactly the request P built for its partition."""
    header = json.loads(raw)
    expected = {"request_sha256": digest_bytes(raw), "input_identity": header["input_identity"], **identities}
    require_match(type(output) is VerifierOutput and output.mode == mode
                  and all(getattr(output, name) == value for name, value in expected.items()),
                  "w5_diagnostic_output_binding")
    require_match([(item.record_id, item.mode) for item in output.records]
                  == [(item.record_id, SemanticMode(item.mode).value) for item in records],
                  "w5_diagnostic_output_records")
    require_match(output.model_input_bytes == sum(_model_bytes(item) for item in records), "w5_diagnostic_output_bytes")


def fit_from_outputs(
    publications: MatchedPublications, postgres, preparation: PublicTextPreparation, requests: SplitRequests,
    document: VerifierOutput, query: VerifierOutput, *, baseline_readiness: MatchedBaselineReadiness,
    plan_sha256: str, artifact_profile_identity: str,
) -> FitObservation:
    """The ``FitObservation`` the guest would build, from the two children's outputs."""
    publications.revalidate()
    require_match(type(preparation) is PublicTextPreparation, "matched_exact_preparation")
    _require_document_scope(publications, preparation)
    publications.require_postgres_reader(postgres)
    require_match(type(requests) is SplitRequests, "w5_diagnostic_split_request")
    # The document side's representation identity is the check ``verify_matched_worker_generation`` makes.
    identities = {"representation_report_identity": str(digest_json(preparation.comparable_state())),
                  "publication_identity": str(digest_json(publications.postgres.to_dict())),
                  "artifact_profile_identity": artifact_profile_identity}
    _require_output(document, requests.document, requests.document_records, "document", identities)
    _require_output(query, requests.query, requests.query_records, "query", identities)
    aliases = {publications.binding_ids[alias]: alias for alias in publications.inputs.public_bindings}
    documents: dict[tuple[str, str], list[int]] = {(item.binding, item.path): [] for item in publications.inputs.files}
    for item, record in zip(preparation.documents, document.records, strict=True):
        desc = item.descriptor
        require_match(record.record_id == f"document:{item.identity}", "w5_diagnostic_output_records")
        documents[(aliases[desc["source_binding_id"]], desc["source_relative_path"])].append(
            record.token_count_before_limit)
    queries = {int(record.record_id.removeprefix("query:matched-")): record.token_count_before_limit
               for record in query.records}
    require_match(type(baseline_readiness) is MatchedBaselineReadiness, "baseline_preflight_binding")
    fit = FitObservation(
        publications.inputs.commitment.evaluation_sha256,
        publication_pair_sha256(publications),
        MappingProxyType({key: tuple(counts) for key, counts in documents.items()}),
        MappingProxyType(queries),
        document.model_input_bytes + query.model_input_bytes,
        baseline_readiness.observations(publications),
    )
    if document.partial or query.partial:
        object.__setattr__(fit, "_shortfall_binding", (id(fit), plan_sha256))
    publications.revalidate()
    return fit


def _slot_counts(publications: MatchedPublications, fit: Any, detail: floor.ReachabilityDetail) -> dict[str, int]:
    """Per-slot condition counts, by the floor module's own rules (``detailed_preflight``)."""
    codes = detail.codes
    t2 = {slot for slot, value in fit.reachable_baselines.items() if value is None}
    t2 |= {slot for slot, code in codes.items() if code == floor.T2_BASELINE_UNOBSERVABLE}
    t9 = {slot for slot, code in codes.items()
          if not floor._agrees(code, fit.reachable_baselines[slot])
          or any(seen is not fit.reachable_baselines[slot] for seen in detail.admitted.get(slot, ()))}
    count: dict[str, int] = {name: sum(1 for code in codes.values() if code == name)
                             for name in (floor.F3_NATIVE_PLAN_EMPTY, floor.T1_NATIVE_BINDING_MISSING,
                                          floor.T3_LEXICAL_SCOPE)}
    return count | {floor.T2_BASELINE_UNOBSERVABLE: len(t2), floor.T9_REACHABILITY_DISAGREEMENT: len(t9)}


def _conditions(publications: MatchedPublications, fit: Any, detail: floor.ReachabilityDetail,
                plan_sha256: str) -> dict[str, dict[str, Any]]:
    documents = [value for counts in fit.document_tokens.values() for value in counts]
    tokens = documents + list(fit.query_tokens.values())
    eligible = {key for key, counts in fit.document_tokens.items() if counts}
    public = set(publications.inputs.public_bindings)
    f8 = sum(1 for value in tokens if value > floor.MAX_RECORD_TOKENS)
    binding = fit._shortfall_binding
    counts = {
        floor.F1_ELIGIBLE_FILES: len(fit.document_tokens) - len(eligible),
        floor.F2_BINDING_SPREAD: len(public - {alias for alias, _ in eligible}),
        floor.F5_MULTI_ENTRY_FILE: sum(1 for row in publications.postgres_capture.files if row.lexical_entries > 1),
        floor.F6_DOCUMENT_RECORDS: min(len(documents), DOCUMENT_SATURATION),
        floor.F7_COMBINED_RECORDS: min(len(tokens), RECORD_SATURATION),
        floor.F8_RECORD_TOKENS: min(f8, RECORD_SATURATION),
        floor.T0_CENSUS_SHAPE: 0,
        floor.T4_ZERO_TOKEN_RECORD: min(sum(1 for value in tokens if value == 0), RECORD_SATURATION),
        floor.T5_QUERY_CENSUS: min(len(floor.census(publications).queries), QUERY_SATURATION),
        floor.T7_FUSION_COMPONENT_UNREADY: int(binding == (id(fit), plan_sha256) and f8 == 0),
    } | _slot_counts(publications, fit, detail)
    held = {
        floor.F1_ELIGIBLE_FILES: len(eligible) < floor.MIN_ELIGIBLE_FILES,
        floor.F2_BINDING_SPREAD: len({alias for alias, _ in eligible} & public) < floor.MIN_ELIGIBLE_BINDINGS,
        floor.F6_DOCUMENT_RECORDS: len(documents) > floor.MAX_DOCUMENT_RECORDS,
        floor.F7_COMBINED_RECORDS: len(tokens) > floor.MAX_RECORDS,
        floor.T5_QUERY_CENSUS: len(floor.census(publications).queries) > floor.MAX_QUERIES,
    }
    conditions: dict[str, dict[str, Any]] = {
        name: {"held": held.get(name, counts[name] > 0), "count": counts[name]} for name in counts
    }
    conditions[floor.F9_MODEL_TEXT] = {"held": fit.model_text_bytes > floor.MAX_MODEL_TEXT_BYTES}
    return conditions


def measure(
    publications: MatchedPublications, fit: Any, *, baseline_readiness: MatchedBaselineReadiness, postgres,
    plan_sha256: str, requests: SplitRequests, preparation: PublicTextPreparation, text: MeasuredText,
) -> dict[str, Any]:
    """Section 4 on P's fit, as the closed section 5.3 output; a ``T0`` fit is refused (incomplete diagnostic)."""
    result = floor.detailed_preflight(publications, fit, FitObservation, baseline_readiness, postgres,
                                      expected_plan_sha256=plan_sha256)
    old = floor.preflight_43d6659c(publications, fit, FitObservation)
    require_match(result.detail is not None and result.measurement_sha256 is not None, "w5_diagnostic_census_shape")
    assert result.detail is not None and result.measurement_sha256 is not None
    conditions = _conditions(publications, fit, result.detail, plan_sha256)
    named = {name for name, entry in conditions.items() if entry["held"]}
    # Every boolean must be the floor module's own result, not a re-derivation that could drift from it.
    require_match(named == set(result.floor) | set(result.technical), "w5_diagnostic_condition_drift")
    refusals = list(result.detail.refusal_codes.values())
    measurement = {
        "schema": MEASUREMENT_SCHEMA,
        "commitment_sha256": publications.inputs.commitment.evaluation_sha256,
        "publication": publication_identities(publications),
        "measurement_sha256": result.measurement_sha256,
        "conditions": conditions,
        "t3_codes": {code: refusals.count(code) for code in floor.T3_REFUSAL_CODES},
        "t3_scope_only": sum(1 for slot, code in result.detail.codes.items()
                             if code == floor.T3_LEXICAL_SCOPE and slot not in result.detail.refusal_codes),
        "disclosures": disclosures(
            publications, fit, preparation.exclusions, text,
            ineligible_bindings=conditions[floor.F2_BINDING_SPREAD]["count"],
            truncated=conditions[floor.F8_RECORD_TOKENS]["count"] > 0),
        "request_caps_passed": requests.request_caps_passed,
        "p_old": {"verdict": old.verdict.value, "clauses": None if old.clauses is None else list(old.clauses)},
        "query_records": min(len(requests.query_records), QUERY_SATURATION),
    }
    validate_measurement(measurement)
    return measurement

