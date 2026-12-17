"""W5 recovery R5a: the diagnostic output schema, its closed ranges and host-side validation (spec section 5.3).

Generated values only. Every literal of the standard-library output module is pinned to its source constant, so the
host never imports the floor, publication or case-loading chain to validate P's output.
"""

import ast
import copy
import json
from pathlib import Path
from typing import Any

import pytest

import retrieval_public_text_contracts as contracts
import retrieval_semantic_generator_kernel_contracts as kernel
import retrieval_semantic_primitives as primitives
import retrieval_w5_matched_floor as floor
import w5_preflight_diagnostic_exchange as exchange
import w5_preflight_diagnostic_output as output

_REPO = Path(output.__file__).resolve().parents[1]
_HEX = "a" * 64


_PINS = {"attempt_1_sha256": "3" * 64, "head_sha256": "4" * 64, "item_7_check_sha256": "5" * 64}
_RECORD: dict[str, Any] = {
    "index": 1, "cohort_sha256": "d" * 64, "commitment_sha256": _HEX, "plan_sha256": "e" * 64,
    "envelope_sha256": "f" * 64, "head_commit": "1" * 40, "head_tree": "2" * 40,
    "query_attempt_id": "w5-diagnostic-query-1", "publication_inputs": _PINS,
}


def _valid() -> dict[str, Any]:
    """A complete, ready measurement: 24 single-entry measured files, 24 queries, nothing held."""
    conditions: dict[str, Any] = {name: {"held": False, "count": 0} for name in output.CONDITIONS}
    conditions["F9_model_text"] = {"held": False}
    conditions["F6_document_records"]["count"] = 24
    conditions["F7_combined_records"]["count"] = 48
    conditions["T5_query_census"]["count"] = 24
    return {
        "schema": output.MEASUREMENT_SCHEMA, "commitment_sha256": _HEX,
        "publication": dict.fromkeys(output.PUBLICATION_FIELDS, "b" * 64), "measurement_sha256": "c" * 64,
        "conditions": conditions, "t3_codes": dict.fromkeys(output.T3_REFUSAL_CODES, 0), "t3_scope_only": 0,
        "disclosures": {
            "files": 24, "eligible_files": 24, "public_bindings": 2, "bindings_without_eligible": 0,
            "lexical_table": {"zero": {"with_fit": 0, "without_fit": 0}, "one": {"with_fit": 24, "without_fit": 0},
                              "many": {"with_fit": 0, "without_fit": 0}},
            "exclusions": dict.fromkeys(output.EXCLUSION_CATEGORIES, 0), "gap": 0, "gap_covered": 0,
            "g4_fileless": 0, "zero_entry_measured": 0, "zero_entry_unmeasured": 0, "truncated": False,
        },
        "request_caps_passed": True, "p_old": {"verdict": "ready", "clauses": [False] * 10}, "query_records": 24,
    }


def test_the_literals_equal_their_source_constants() -> None:
    assert output.FLOOR_CONDITIONS == floor.FLOOR_CONDITIONS
    assert output.TECHNICAL_CONDITIONS == floor.TECHNICAL_CONDITIONS
    assert output.T3_REFUSAL_CODES == floor.T3_REFUSAL_CODES
    assert output.EXCLUSION_CATEGORIES == tuple(sorted(contracts.PAIR_REASONS | contracts.MAINTAINED_REASON_PREFIXES))
    assert len(output.EXCLUSION_CATEGORIES) == 21 and len(output.T3_REFUSAL_CODES) == 16
    assert (output.MIN_ELIGIBLE_FILES, output.MIN_ELIGIBLE_BINDINGS, output.MAX_DOCUMENT_RECORDS, output.MAX_QUERIES,
            output.MAX_RECORDS, output.MODEL_MAX_TOKENS) == (
        floor.MIN_ELIGIBLE_FILES, floor.MIN_ELIGIBLE_BINDINGS, floor.MAX_DOCUMENT_RECORDS, floor.MAX_QUERIES,
        floor.MAX_RECORDS, floor.MAX_RECORD_TOKENS)
    assert output.MODEL_MAX_TOKENS == exchange.MODEL_MAX_TOKENS == kernel.MODEL_MAX_TOKENS
    assert exchange.MAX_RECORDS == kernel.MAX_BATCH_SIZE and output.MAX_EXCLUSIONS == primitives.MAX_REPRESENTATION_RECORDS
    assert exchange.MAX_RECORD_ID == kernel.MAX_RECORD_ID_BYTES
    inputs = (_REPO / "tools/retrieval_w5_matched_inputs.py").read_text()
    assert 'exact_rows(frame["files"], 24)' in inputs
    assert set(output.CONDITION_RANGES) == set(output.CONDITIONS) - {"F9_model_text"}
    assert output.VERDICTS == ("ready", "below_floor", "technical_failure")


def test_the_output_and_exchange_modules_import_only_the_standard_library() -> None:
    for module in (output, exchange):
        assert module.__file__ is not None
        tree = ast.parse(Path(module.__file__).read_text())
        names = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        names |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
        assert names <= {"collections", "dataclasses", "hashlib", "json", "re", "typing"}, module.__name__


def test_a_valid_measurement_and_record_are_accepted() -> None:
    value = _valid()
    assert output.validate_measurement(value) is value
    raw = output.canonical(value)
    assert output.read_measurement(raw) == value
    record = output.diagnostic_record(value, **_RECORD)
    assert output.validate_diagnostic_record(record) is record
    assert record["query_attempt_id_sha256"] != "w5-diagnostic-query-1" and len(record["query_attempt_id_sha256"]) == 64
    assert (record["index"], record["status"], record["incomplete_cause"]) == (1, "complete", None)
    assert record["publication_inputs"] == _PINS


def _mutated(change) -> dict[str, Any]:
    value = copy.deepcopy(_valid())
    change(value)
    return value


def _set(path: tuple, item: object):
    def change(value: dict) -> None:
        target = value
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = item
    return change


_REFUSALS = {
    # Closed ranges and saturation.
    "files_range": (_set(("disclosures", "files"), 25), "w5_diagnostic_disclosure_range"),
    "slot_range": (_set(("conditions", "T1_native_binding_missing", "count"), 73), "w5_diagnostic_condition_range"),
    "binding_range": (_set(("disclosures", "public_bindings"), 3), "w5_diagnostic_disclosure_range"),
    "document_saturation": (_set(("conditions", "F6_document_records", "count"), 82), "w5_diagnostic_condition_range"),
    "combined_saturation": (_set(("conditions", "F7_combined_records", "count"), 502), "w5_diagnostic_condition_range"),
    "query_saturation": (_set(("query_records",), 26), "w5_diagnostic_query_records_range"),
    "negative": (_set(("conditions", "F3_native_plan_empty", "count"), -1), "w5_diagnostic_condition_range"),
    "exclusion_range": (_set(("disclosures", "exclusions", "public_text_span_invalid"), 501),
                        "w5_diagnostic_exclusion_range"),
    "t3_code_range": (_set(("t3_codes", "binding_not_selected"), 73), "w5_diagnostic_t3_code_range"),
    # Strict types.
    "int_as_bool": (_set(("conditions", "F1_eligible_files", "held"), 0), "w5_diagnostic_condition_held"),
    "bool_as_int": (_set(("conditions", "F3_native_plan_empty", "count"), False), "w5_diagnostic_condition_range"),
    "caps_as_int": (_set(("request_caps_passed",), 1), "w5_diagnostic_request_caps"),
    "truncated_as_str": (_set(("disclosures", "truncated"), "false"), "w5_diagnostic_disclosure_truncated"),
    "float_count": (_set(("disclosures", "gap"), 0.0), "w5_diagnostic_disclosure_range"),
    "clause_as_int": (_set(("p_old", "clauses"), [0] * 10), "w5_diagnostic_p_old_clauses"),
    "digest_upper": (_set(("measurement_sha256",), "C" * 64), "w5_diagnostic_measurement_digest"),
    # Closed keys.
    "unknown_t3_code": (lambda v: v["t3_codes"].update({"generated_unlisted_code": 0}), "w5_diagnostic_t3_code_keys"),
    "missing_t3_code": (lambda v: v["t3_codes"].pop("projection_absent"), "w5_diagnostic_t3_code_keys"),
    "extra_field": (lambda v: v.update({"path": "x.py"}), "w5_diagnostic_measurement"),
    "t10_condition": (lambda v: v["conditions"].update({"T10_measurement_drift": {"held": False, "count": 0}}),
                      "w5_diagnostic_conditions"),
    "f9_count": (_set(("conditions", "F9_model_text"), {"held": False, "count": 0}), "w5_diagnostic_condition_shape"),
    "unknown_category": (lambda v: v["disclosures"]["exclusions"].update({"other": 0}),
                         "w5_diagnostic_exclusion_categories"),
    "schema": (_set(("schema",), "other"), "w5_diagnostic_measurement_schema"),
    # Cross-sums.
    "held_without_count": (_set(("conditions", "F3_native_plan_empty", "held"), True), "w5_diagnostic_condition_count"),
    "count_without_held": (_set(("conditions", "T9_reachability_disagreement", "count"), 1),
                           "w5_diagnostic_condition_count"),
    "f6_below_cap_held": (_set(("conditions", "F6_document_records", "held"), True), "w5_diagnostic_condition_count"),
    "t0_held": (lambda v: v["conditions"].update({"T0_census_shape": {"held": True, "count": 0}}),
                "w5_diagnostic_condition_count"),
    "table_sum": (_set(("disclosures", "lexical_table", "one", "with_fit"), 23), "w5_diagnostic_table_sum"),
    "eligible": (_set(("disclosures", "eligible_files"), 23), "w5_diagnostic_eligible_files"),
    "gap_covered_above_gap": (_set(("disclosures", "gap_covered"), 1), "w5_diagnostic_gap"),
    "gap_differs_from_cells": (lambda v: v["disclosures"].update({"gap": 1, "gap_covered": 0}), "w5_diagnostic_gap"),
    "zero_measured_differs": (_set(("disclosures", "zero_entry_measured"), 1), "w5_diagnostic_zero_entry"),
    "zero_unmeasured_differs": (_set(("disclosures", "zero_entry_unmeasured"), 1), "w5_diagnostic_zero_entry"),
    "binding_spread": (_set(("disclosures", "bindings_without_eligible"), 1), "w5_diagnostic_binding_spread"),
    "truncated_without_f8": (_set(("disclosures", "truncated"), True), "w5_diagnostic_truncated"),
    "query_records": (_set(("query_records",), 23), "w5_diagnostic_query_records"),
    "t3_codes_sum": (_set(("t3_codes", "binding_not_selected"), 1), "w5_diagnostic_t3_codes"),
    "p_old_disagrees": (_set(("p_old", "clauses"), [True] + [False] * 9), "w5_diagnostic_p_old_consistency"),
    "p_old_null_ready": (_set(("p_old", "clauses"), None), "w5_diagnostic_p_old_consistency"),
    "p_old_nine": (_set(("p_old", "clauses"), [False] * 9), "w5_diagnostic_p_old_clauses"),
}


@pytest.mark.parametrize("name", sorted(_REFUSALS))
def test_each_out_of_range_non_strict_unknown_or_inconsistent_value_is_refused(name: str) -> None:
    change, code = _REFUSALS[name]
    with pytest.raises(ValueError, match=f"matched_input:{code}$"):
        output.validate_measurement(_mutated(change))


def test_consistent_held_conditions_are_accepted() -> None:
    def below(value: dict) -> None:
        value["conditions"]["F5_multi_entry_file"] = {"held": True, "count": 1}
        value["disclosures"]["lexical_table"]["one"]["with_fit"] = 22
        value["disclosures"]["lexical_table"]["many"]["with_fit"] = 1
        value["disclosures"]["lexical_table"]["zero"]["without_fit"] = 1
        value["disclosures"]["zero_entry_unmeasured"] = 1
        value["conditions"]["F1_eligible_files"] = {"held": False, "count": 1}
        value["disclosures"]["eligible_files"] = 23
        value["conditions"]["F8_record_tokens"] = {"held": True, "count": 2}
        value["conditions"]["T3_lexical_scope"] = {"held": True, "count": 3}
        value["t3_codes"]["binding_not_selected"] = 2
        value["t3_scope_only"] = 1
        value["disclosures"]["truncated"] = True
        value["p_old"] = {"verdict": "below_floor", "clauses": [False, False, False, True] + [False] * 6}
    output.validate_measurement(_mutated(below))
    output.validate_measurement(_mutated(lambda v: v.update({"p_old": {"verdict": "technical_failure",
                                                                       "clauses": None}})))
    f1 = _mutated(lambda v: (v["conditions"].update({"F1_eligible_files": {"held": True, "count": 3}}),
                             v["disclosures"].update({"eligible_files": 21, "gap": 3}),
                             v["disclosures"]["lexical_table"]["one"].update({"with_fit": 21, "without_fit": 3})))
    output.validate_measurement(f1)


def test_canonical_bytes_are_required() -> None:
    value = _valid()
    with pytest.raises(ValueError, match="w5_diagnostic_measurement_canonical$"):
        output.read_measurement(json.dumps(value).encode())
    with pytest.raises(ValueError, match="w5_diagnostic_measurement_bytes$"):
        output.read_measurement(output.canonical(value).replace(b"true", b"NaN", 1))
    with pytest.raises(ValueError, match="w5_diagnostic_measurement_bytes$"):
        output.read_measurement(json.dumps(value))


@pytest.mark.parametrize("change,code", (
    ({"commitment_sha256": "9" * 64}, "w5_diagnostic_record_commitment"),
    ({"head_commit": "1" * 39}, "w5_diagnostic_record_head"),
    ({"head_tree": "G" * 40}, "w5_diagnostic_record_head"),
    ({"plan_sha256": "sha256:" + "e" * 64}, "w5_diagnostic_record_digest"),
    ({"query_attempt_id": ""}, "w5_diagnostic_query_attempt"),
))
def test_record_assembly_refuses_a_mismatched_commitment_or_head(change: dict, code: str) -> None:
    options = _RECORD | change
    with pytest.raises(ValueError, match=f"matched_input:{code}$"):
        output.diagnostic_record(_valid(), **options)


@pytest.mark.parametrize("change,code", (
    ({"index": 0}, "w5_diagnostic_record_index"),
    ({"index": 5}, "w5_diagnostic_record_index"),
    ({"index": True}, "w5_diagnostic_record_index"),
    ({"publication_inputs": {**_PINS, "attempt_1_sha256": "sha256:" + "3" * 64}},
     "w5_diagnostic_record_publication_inputs"),
    ({"publication_inputs": {k: v for k, v in _PINS.items() if k != "item_7_check_sha256"}},
     "w5_diagnostic_record_publication_inputs"),
    ({"publication_inputs": {**_PINS, "rank_plan_sha256": "6" * 64}}, "w5_diagnostic_record_publication_inputs"),
    ({"incomplete_cause": "grade_staging"}, "w5_diagnostic_record_cause"),
))
def test_record_index_publication_inputs_and_cause_are_closed(change: dict, code: str) -> None:
    with pytest.raises(ValueError, match=f"matched_input:{code}$"):
        output.diagnostic_record(None if "incomplete_cause" in change else _valid(), **(_RECORD | change))


@pytest.mark.parametrize("cause", output.INCOMPLETE_CAUSES)
def test_an_incomplete_record_names_one_observed_cause_and_carries_no_measurement(cause: str) -> None:
    """R5a ruling 3: an empty partition, a cap or split refusal, or a T0 census failure leaves the record incomplete."""
    record = output.diagnostic_record(None, **_RECORD, incomplete_cause=cause)
    assert (record["status"], record["incomplete_cause"], record["measurement"]) == ("incomplete", cause, None)
    assert record["head"] == {"commit": "1" * 40, "tree": "2" * 40} and record["publication_inputs"] == _PINS
    with pytest.raises(ValueError, match="matched_input:w5_diagnostic_record_status$"):
        output.diagnostic_record(_valid(), **_RECORD, incomplete_cause=cause)


@pytest.mark.parametrize("change,code", (
    ({"status": "incomplete"}, "w5_diagnostic_record_cause"),
    ({"status": "complete", "incomplete_cause": "publication"}, "w5_diagnostic_record_status"),
    ({"status": "partial"}, "w5_diagnostic_record_status"),
    ({"measurement": None}, "w5_diagnostic_measurement"),
))
def test_complete_exactly_when_the_cause_is_null_and_the_measurement_is_valid(change: dict, code: str) -> None:
    record = output.diagnostic_record(_valid(), **_RECORD) | change
    with pytest.raises(ValueError, match=f"matched_input:{code}$"):
        output.validate_diagnostic_record(record)


def test_g4_fileless_is_bounded_by_its_category_count() -> None:
    """R5a ruling 2: the file-less G4 exclusions are disclosed, at most the G4 category's exclusion count."""
    assert output.G4_CATEGORY in output.EXCLUSION_CATEGORIES

    def g4(fileless: int, category: int):
        def change(value: dict) -> None:
            value["disclosures"]["g4_fileless"] = fileless
            value["disclosures"]["exclusions"][output.G4_CATEGORY] = category
        return change
    output.validate_measurement(_mutated(g4(2, 2)))
    output.validate_measurement(_mutated(g4(0, 3)))
    with pytest.raises(ValueError, match="matched_input:w5_diagnostic_g4_fileless$"):
        output.validate_measurement(_mutated(g4(3, 2)))
    with pytest.raises(ValueError, match="matched_input:w5_diagnostic_disclosure_range$"):
        output.validate_measurement(_mutated(g4(-1, 0)))
    with pytest.raises(ValueError, match="matched_input:w5_diagnostic_disclosures$"):
        output.validate_measurement(_mutated(lambda v: v["disclosures"].pop("g4_fileless")))
