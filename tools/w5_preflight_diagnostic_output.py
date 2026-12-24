"""Output schema, closed value ranges and host-side validation of the W5 preflight diagnostic (ADR 0244).

Recovery spec section 5.3. The measurement guest P writes one ``measurement`` object; the host controller validates
it here before writing the full ``cloe-w5-heldout-preflight-diagnostic-v1`` record. The host decodes no case, so this
module is standard library only: every name list and bound is a literal, and a unit test pins each literal to its
source constant (the floor module, the public-text contracts and the worker kernel). The output holds no path,
alias, term, text, per-task or per-ordinal value, token value or vector: only counts, booleans and digests.
Besides ``measurement_sha256``, the three ``publication`` digests are P-computed and checked here only as 64-hex,
so they are residual channels too (see ``w5_preflight_diagnostic_disclosure.publication_identities``).

Bound table (section 5.3; reviewed at O2). A count whose condition is a cap saturates at one above that cap.

**The record (R5b2; spec Appendix G).** Every record, complete or not, carries its index, the H it ran on and the
``publication_inputs`` triple of the R5b ruling 1 (b): attempt 1's pin, H's recomputed pin and the section 8.1 item 7
checker's result digest, all bare hex, disclosed and bound, never compared here. A record is ``complete`` exactly
when its ``incomplete_cause`` is null and its ``measurement`` is present and valid; an incomplete record names one
controller-observed cause from ``INCOMPLETE_CAUSES`` (R5a ruling 3) and carries no measurement. The measurement's
``g4_fileless`` counts the ``public_text_selected_evidence_missing`` exclusions that the section 5.3 join maps to no
file (R5a ruling 2): a disclosed undercount of ``gap_covered``.
"""

from collections.abc import Mapping
import hashlib
import json
import re
from typing import Any

RECORD_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-v1"
MEASUREMENT_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-measurement-v1"

FILES = 24                      # the file universe (``exact_rows(frame["files"], 24)``)
PUBLIC_BINDINGS = 2             # held-out public bindings (``w5_heldout_study_inputs.py``)
SLOTS = 72                      # 24 tasks x 3 arms
MIN_ELIGIBLE_FILES = 22
MIN_ELIGIBLE_BINDINGS = 2
MAX_DOCUMENT_RECORDS = 80
MAX_QUERIES = 24
MAX_RECORDS = 500
MODEL_MAX_TOKENS = 512
DOCUMENT_SATURATION = MAX_DOCUMENT_RECORDS + 1
QUERY_SATURATION = MAX_QUERIES + 1
RECORD_SATURATION = MAX_RECORDS + 1
MAX_EXCLUSIONS = 500            # MAX_REPRESENTATION_RECORDS bounds the verified pairs a preparation can exclude

FLOOR_CONDITIONS = (
    "F1_eligible_files", "F2_binding_spread", "F3_native_plan_empty", "F5_multi_entry_file", "F6_document_records",
    "F7_combined_records", "F8_record_tokens", "F9_model_text",
)
# T10 is launch-only (section 4.1), so it is not a diagnostic condition.
TECHNICAL_CONDITIONS = (
    "T0_census_shape", "T1_native_binding_missing", "T2_baseline_unobservable", "T3_lexical_scope",
    "T4_zero_token_record", "T5_query_census", "T7_fusion_component_unready", "T9_reachability_disagreement",
)
CONDITIONS = (*FLOOR_CONDITIONS, *TECHNICAL_CONDITIONS)
T3_REFUSAL_CODES = (
    "aggregate_budget_exceeded", "artifact_corrupt", "artifact_missing", "artifact_oversized",
    "artifact_privacy_forbidden", "binding_not_selected", "binding_privacy_not_authorized", "email_body_forbidden",
    "feed_body_forbidden", "graph_privacy_not_authorized", "invalid_utf8", "nul_byte_rejected", "projection_absent",
    "retention_not_authorized", "unresolved_inherit_policy", "unsupported_source_format",
)
# The 17 pair reasons and the 4 maintained-reason prefixes of ``retrieval_public_text_contracts``.
EXCLUSION_CATEGORIES = (
    "public_text_artifact_integrity_refused", "public_text_artifact_not_in_manifest",
    "public_text_binding_excluded", "public_text_binding_policy_missing", "public_text_body_policy_denied",
    "public_text_excerpt_blank", "public_text_excerpt_credential_shape_excluded", "public_text_excerpt_invalid_utf8",
    "public_text_excerpt_privacy_refused", "public_text_line_convention_mismatch",
    "public_text_metadata_privacy_refused", "public_text_pre_open_excluded", "public_text_projection_excluded",
    "public_text_projection_record_mismatch", "public_text_projection_record_missing",
    "public_text_projection_truncated", "public_text_selected_evidence_missing", "public_text_span_invalid",
    "public_text_span_link_mismatch", "public_text_span_out_of_file", "public_text_span_reversed",
)
LEXICAL_ROWS = ("zero", "one", "many")
FIT_COLUMNS = ("with_fit", "without_fit")
PUBLICATION_FIELDS = ("policy_sha256", "universe_sha256", "projection_sha256")
VERDICTS = ("ready", "below_floor", "technical_failure")
P_OLD_CLAUSES = 10

# The closed maximum of each condition's count. F9 carries a boolean only; T0 is never held in a complete
# diagnostic, because P builds its fit from the census and refuses to report a T0 fit.
CONDITION_RANGES: Mapping[str, int] = {
    "F1_eligible_files": FILES, "F2_binding_spread": PUBLIC_BINDINGS, "F3_native_plan_empty": SLOTS,
    "F5_multi_entry_file": FILES, "F6_document_records": DOCUMENT_SATURATION,
    "F7_combined_records": RECORD_SATURATION, "F8_record_tokens": RECORD_SATURATION,
    "T0_census_shape": 0, "T1_native_binding_missing": SLOTS, "T2_baseline_unobservable": SLOTS,
    "T3_lexical_scope": SLOTS, "T4_zero_token_record": RECORD_SATURATION, "T5_query_census": QUERY_SATURATION,
    "T7_fusion_component_unready": 1, "T9_reachability_disagreement": SLOTS,
}
# Conditions whose count is a census measured against a cap; every other count holds exactly when positive.
CAPPED = {"F6_document_records": MAX_DOCUMENT_RECORDS, "F7_combined_records": MAX_RECORDS,
          "T5_query_census": MAX_QUERIES}

_MEASUREMENT_FIELDS = ("schema", "commitment_sha256", "publication", "measurement_sha256", "conditions", "t3_codes",
                       "t3_scope_only", "disclosures", "request_caps_passed", "p_old", "query_records")
_DISCLOSURE_FIELDS = ("files", "eligible_files", "public_bindings", "bindings_without_eligible", "lexical_table",
                      "exclusions", "gap", "gap_covered", "g4_fileless", "zero_entry_measured",
                      "zero_entry_unmeasured", "truncated")
G4_CATEGORY = "public_text_selected_evidence_missing"
_RECORD_FIELDS = ("schema", "index", "cohort_sha256", "commitment_sha256", "plan_sha256", "envelope_sha256", "head",
                  "query_attempt_id_sha256", "publication_inputs", "status", "incomplete_cause", "measurement")
MAX_DIAGNOSTICS = 4
PUBLICATION_INPUTS_FIELDS = ("attempt_1_sha256", "head_sha256", "item_7_check_sha256")
STATUSES = ("complete", "incomplete")
# Section 5.4 and R5a ruling 3: each cause is a stage the host controller observes failing, so P gains no new field;
# P's choice of which of its own stages fails is a residual channel that section 5.3 discloses. ``measurement_refused``
# means P's measure stage finished but the controller's section 5.3 validation refused its output.
# An empty partition or an R_D/R_Q cap or split refusal fails P's request stage; a T0 census failure fails its measure
# stage.
INCOMPLETE_CAUSES = (
    "publication", "measurement_guest_requests", "admission_identities", "worker_document", "worker_query",
    "verifier_document", "verifier_query", "measurement_guest_measure", "measurement_refused", "cleanup_unverified",
)
_HEX = re.compile(r"\A[0-9a-f]{64}\Z")
_GIT_ID = re.compile(r"\A[0-9a-f]{40}\Z")
MAX_RECORD_BYTES = 64 * 1024


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise ValueError("matched_input:" + code)


def _keys(value: object, fields: tuple[str, ...], code: str) -> Mapping[str, Any]:
    _require(isinstance(value, dict) and set(value) == set(fields), code)
    assert isinstance(value, dict)
    return value


def _count(value: object, maximum: int, code: str) -> int:
    _require(type(value) is int and 0 <= value <= maximum, code)
    assert isinstance(value, int)
    return value


def _flag(value: object, code: str) -> bool:
    _require(type(value) is bool, code)
    return bool(value)


def _hex(value: object, code: str) -> str:
    _require(type(value) is str and _HEX.fullmatch(value) is not None, code)
    return str(value)


def _conditions(value: object) -> tuple[dict[str, bool], dict[str, int]]:
    conditions = _keys(value, CONDITIONS, "w5_diagnostic_conditions")
    held: dict[str, bool] = {}
    counts: dict[str, int] = {}
    for name in CONDITIONS:
        fields = ("held",) if name == "F9_model_text" else ("held", "count")
        entry = _keys(conditions[name], fields, "w5_diagnostic_condition_shape")
        held[name] = _flag(entry["held"], "w5_diagnostic_condition_held")
        if name != "F9_model_text":
            counts[name] = _count(entry["count"], CONDITION_RANGES[name], "w5_diagnostic_condition_range")
    return held, counts


def _disclosures(value: object) -> Mapping[str, Any]:
    disclosures = _keys(value, _DISCLOSURE_FIELDS, "w5_diagnostic_disclosures")
    for name in ("files", "eligible_files", "gap", "gap_covered", "zero_entry_measured", "zero_entry_unmeasured"):
        _count(disclosures[name], FILES, "w5_diagnostic_disclosure_range")
    for name in ("public_bindings", "bindings_without_eligible"):
        _count(disclosures[name], PUBLIC_BINDINGS, "w5_diagnostic_disclosure_range")
    _flag(disclosures["truncated"], "w5_diagnostic_disclosure_truncated")
    table = _keys(disclosures["lexical_table"], LEXICAL_ROWS, "w5_diagnostic_lexical_table")
    for row in LEXICAL_ROWS:
        cells = _keys(table[row], FIT_COLUMNS, "w5_diagnostic_lexical_table")
        for column in FIT_COLUMNS:
            _count(cells[column], FILES, "w5_diagnostic_lexical_table_range")
    exclusions = _keys(disclosures["exclusions"], EXCLUSION_CATEGORIES, "w5_diagnostic_exclusion_categories")
    for category in EXCLUSION_CATEGORIES:
        _count(exclusions[category], MAX_EXCLUSIONS, "w5_diagnostic_exclusion_range")
    _count(disclosures["g4_fileless"], MAX_EXCLUSIONS, "w5_diagnostic_disclosure_range")
    _require(disclosures["g4_fileless"] <= exclusions[G4_CATEGORY], "w5_diagnostic_g4_fileless")
    return disclosures


def _p_old(value: object) -> None:
    p_old = _keys(value, ("verdict", "clauses"), "w5_diagnostic_p_old")
    verdict, clauses = p_old["verdict"], p_old["clauses"]
    _require(type(verdict) is str and verdict in VERDICTS, "w5_diagnostic_p_old_verdict")
    if clauses is None:
        # The 43d6659c replica returns before its clauses only with a technical failure (T0 or T2).
        _require(verdict == "technical_failure", "w5_diagnostic_p_old_consistency")
        return
    _require(type(clauses) is list and len(clauses) == P_OLD_CLAUSES and all(type(item) is bool for item in clauses),
             "w5_diagnostic_p_old_clauses")
    _require(verdict == ("below_floor" if any(clauses) else "ready"), "w5_diagnostic_p_old_consistency")


def _held_agrees(name: str, held: bool, count: int, disclosures: Mapping[str, Any]) -> bool:
    if name == "F1_eligible_files":
        return held == (disclosures["files"] - count < MIN_ELIGIBLE_FILES)
    if name == "F2_binding_spread":
        return held == (disclosures["public_bindings"] - count < MIN_ELIGIBLE_BINDINGS)
    if name in CAPPED:
        return held == (count > CAPPED[name])
    return held == (count > 0)


def _cross_sums(held: Mapping[str, bool], counts: Mapping[str, int], disclosures: Mapping[str, Any],
                measurement: Mapping[str, Any]) -> None:
    table = disclosures["lexical_table"]
    column = {name: sum(table[row][name] for row in LEXICAL_ROWS) for name in FIT_COLUMNS}
    for name, count in counts.items():
        _require(_held_agrees(name, held[name], count, disclosures), "w5_diagnostic_condition_count")
    _require(not held["T0_census_shape"], "w5_diagnostic_census_shape")
    _require(column["with_fit"] + column["without_fit"] == disclosures["files"], "w5_diagnostic_table_sum")
    _require(disclosures["eligible_files"] == disclosures["files"] - counts["F1_eligible_files"]
             == column["with_fit"], "w5_diagnostic_eligible_files")
    _require(column["without_fit"] == counts["F1_eligible_files"], "w5_diagnostic_eligible_files")
    _require(disclosures["bindings_without_eligible"] == counts["F2_binding_spread"],
             "w5_diagnostic_binding_spread")
    _require(counts["F5_multi_entry_file"] == table["many"]["with_fit"] + table["many"]["without_fit"],
             "w5_diagnostic_multi_entry")
    _require(disclosures["gap"] == table["one"]["without_fit"] + table["many"]["without_fit"]
             and disclosures["gap_covered"] <= disclosures["gap"], "w5_diagnostic_gap")
    _require(disclosures["zero_entry_measured"] == table["zero"]["with_fit"]
             and disclosures["zero_entry_unmeasured"] == table["zero"]["without_fit"], "w5_diagnostic_zero_entry")
    _require(disclosures["truncated"] == (counts["F8_record_tokens"] > 0), "w5_diagnostic_truncated")
    _require(counts["F6_document_records"] <= counts["F7_combined_records"]
             and counts["F8_record_tokens"] <= counts["F7_combined_records"]
             and counts["T4_zero_token_record"] <= counts["F7_combined_records"], "w5_diagnostic_record_census")
    _require(measurement["query_records"] == counts["T5_query_census"], "w5_diagnostic_query_records")
    codes = measurement["t3_codes"]
    _require(sum(codes.values()) + measurement["t3_scope_only"] == counts["T3_lexical_scope"],
             "w5_diagnostic_t3_codes")


def validate_measurement(value: object) -> Mapping[str, Any]:
    """Validate P's only output as a closed channel: keys, strict types, closed ranges and cross-sums."""
    measurement = _keys(value, _MEASUREMENT_FIELDS, "w5_diagnostic_measurement")
    _require(measurement["schema"] == MEASUREMENT_SCHEMA, "w5_diagnostic_measurement_schema")
    _hex(measurement["commitment_sha256"], "w5_diagnostic_commitment")
    _hex(measurement["measurement_sha256"], "w5_diagnostic_measurement_digest")
    publication = _keys(measurement["publication"], PUBLICATION_FIELDS, "w5_diagnostic_publication")
    for name in PUBLICATION_FIELDS:
        _hex(publication[name], "w5_diagnostic_publication_digest")
    held, counts = _conditions(measurement["conditions"])
    codes = _keys(measurement["t3_codes"], T3_REFUSAL_CODES, "w5_diagnostic_t3_code_keys")
    for code in T3_REFUSAL_CODES:
        _count(codes[code], SLOTS, "w5_diagnostic_t3_code_range")
    _count(measurement["t3_scope_only"], SLOTS, "w5_diagnostic_t3_code_range")
    disclosures = _disclosures(measurement["disclosures"])
    _flag(measurement["request_caps_passed"], "w5_diagnostic_request_caps")
    _p_old(measurement["p_old"])
    _count(measurement["query_records"], QUERY_SATURATION, "w5_diagnostic_query_records_range")
    _cross_sums(held, counts, disclosures, measurement)
    return measurement


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def read_measurement(raw: object) -> Mapping[str, Any]:
    """Parse P's output bytes: canonical JSON only, then the closed validation."""
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_RECORD_BYTES, "w5_diagnostic_measurement_bytes")
    assert isinstance(raw, bytes)
    try:
        value = json.loads(raw.decode("ascii"), parse_constant=_no_constant)
    except (UnicodeDecodeError, ValueError):
        raise ValueError("matched_input:w5_diagnostic_measurement_bytes") from None
    _require(canonical(value) == raw, "w5_diagnostic_measurement_canonical")
    return validate_measurement(value)


def _no_constant(_value: str) -> object:
    raise ValueError("non-finite JSON constant")


def diagnostic_record(
    measurement: object, *, index: int, cohort_sha256: str, commitment_sha256: str, plan_sha256: str,
    envelope_sha256: str, head_commit: str, head_tree: str, query_attempt_id: str,
    publication_inputs: Mapping[str, str], incomplete_cause: str | None = None,
) -> dict[str, Any]:
    """The full record the controller writes: its own digests, H, the W_Q attempt-id digest, the R5b ruling 1
    ``publication_inputs`` triple, and either P's measurement (complete) or the observed cause (incomplete)."""
    _require(type(query_attempt_id) is str and bool(query_attempt_id), "w5_diagnostic_query_attempt")
    record = {
        "schema": RECORD_SCHEMA, "index": index, "cohort_sha256": cohort_sha256,
        "commitment_sha256": commitment_sha256, "plan_sha256": plan_sha256, "envelope_sha256": envelope_sha256,
        "head": {"commit": head_commit, "tree": head_tree},
        "query_attempt_id_sha256": hashlib.sha256(query_attempt_id.encode("utf-8")).hexdigest(),
        "publication_inputs": dict(publication_inputs) if isinstance(publication_inputs, Mapping) else None,
        "status": "complete" if incomplete_cause is None else "incomplete",
        "incomplete_cause": incomplete_cause, "measurement": measurement,
    }
    validate_diagnostic_record(record)
    return record


def validate_diagnostic_record(value: object) -> Mapping[str, Any]:
    record = _keys(value, _RECORD_FIELDS, "w5_diagnostic_record")
    _require(record["schema"] == RECORD_SCHEMA, "w5_diagnostic_record_schema")
    _count(record["index"], MAX_DIAGNOSTICS, "w5_diagnostic_record_index")
    _require(record["index"] >= 1, "w5_diagnostic_record_index")
    for name in ("cohort_sha256", "commitment_sha256", "plan_sha256", "envelope_sha256", "query_attempt_id_sha256"):
        _hex(record[name], "w5_diagnostic_record_digest")
    head = _keys(record["head"], ("commit", "tree"), "w5_diagnostic_record_head")
    _require(all(type(head[name]) is str and _GIT_ID.fullmatch(head[name]) is not None for name in head),
             "w5_diagnostic_record_head")
    pins = _keys(record["publication_inputs"], PUBLICATION_INPUTS_FIELDS, "w5_diagnostic_record_publication_inputs")
    for name in PUBLICATION_INPUTS_FIELDS:
        _hex(pins[name], "w5_diagnostic_record_publication_inputs")
    status, cause = record["status"], record["incomplete_cause"]
    _require(type(status) is str and status in STATUSES, "w5_diagnostic_record_status")
    if status == "complete":
        _require(cause is None, "w5_diagnostic_record_status")
        measurement = validate_measurement(record["measurement"])
        _require(measurement["commitment_sha256"] == record["commitment_sha256"], "w5_diagnostic_record_commitment")
    else:
        _require(type(cause) is str and cause in INCOMPLETE_CAUSES, "w5_diagnostic_record_cause")
        _require(record["measurement"] is None, "w5_diagnostic_record_status")
    _require(len(canonical(record)) <= MAX_RECORD_BYTES, "w5_diagnostic_record_bytes")
    return record
