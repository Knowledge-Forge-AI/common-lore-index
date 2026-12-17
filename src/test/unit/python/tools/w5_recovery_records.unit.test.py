"""Generated evidence for the W5 recovery-ledger names, O0 records and disposition-1 (ADR 0244, R4b and R4c)."""

import copy
import hashlib
import json
from typing import Any

import pytest

from retrieval_supplement_primitives import canonical_bytes
from w5_recovery_records import (
    ATTEMPT_1_RECORD, ATTEMPT_2_TERMINAL, CANDIDATE_COMMIT, DISPOSITION_1, DISPOSITION_SCHEMA, O0_KINDS, O0_SCHEMAS,
    classify_member_name, decision_name, diagnostic_name, o0_name, primary_scope, reservation_slot, review_name,
    successor_scope, validate_disposition,
)
from w5_recovery_review import encode_record, parse_record, validate_record

COHORT = "sha256:" + "c" * 64
D1 = "d" * 64


def _hex(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def o0(kind: str) -> dict:
    plan = _hex("plan")
    bodies: dict[str, dict[str, Any]] = {
        "launcher": {"launcher_sha256": _hex("launcher"), "run_record_sha256": _hex("run"),
                     "exported_members": [{"member": f"shared-rank-authority/terminal-{plan}.json",
                                           "sha256": _hex("terminal")}],
                     "supervisor_removed": True, "residual_journal": "none"},
        "provenance": {"approval_pin_sha256": plan, "terminal_name_sha256": plan, "report_plan_sha256": plan,
                       "matched": True, "run_record_names_approved_image": True,
                       "run_record_names_approved_wheel": True},
        "exposure": {"scanned_member_sha256s": sorted([_hex("a"), _hex("b")]),
                     "class_counts": {"journal_row_key": 0, "metric_value": 0, "model_dimension_float_array": 0,
                                      "public_relative_path": 0}},
    }
    return {"schema": O0_SCHEMAS[kind], **bodies[kind]}


def disposition_1() -> dict:
    return {"schema": DISPOSITION_SCHEMA, "reservation_slot": reservation_slot(COHORT),
            "candidate_commit": CANDIDATE_COMMIT, "attempt_record": copy.deepcopy(dict(ATTEMPT_1_RECORD)),
            "classification": "incomplete_technical", "exposure": "none",
            "o0_records": {kind: {"name": o0_name(kind, COHORT), "sha256": _hex(kind)} for kind in O0_KINDS}}


def _refused(name: str, record: object, match: str | None = None) -> None:
    with pytest.raises(ValueError, match=match):
        validate_record(name, record, COHORT)


def test_scopes_match_the_reservation_formula_and_section_7_3():
    protocol = "cloe-w5-matched-heldout-v1"
    assert primary_scope(COHORT) == hashlib.sha256(f"{protocol}\n{COHORT}\n".encode()).hexdigest()
    assert successor_scope(COHORT) == hashlib.sha256(f"{protocol}\nsuccessor-1\n{COHORT}\n".encode()).hexdigest()
    expected = hashlib.sha256(f"{protocol}\ndiagnostic-2\n{COHORT}\n".encode()).hexdigest()
    assert diagnostic_name(2, COHORT) == f"w5r-diagnostic-2-{expected}.json"
    assert reservation_slot(COHORT) == f"primary-{primary_scope(COHORT)}.json"
    with pytest.raises(ValueError, match="w5_recovery_cohort"):
        primary_scope("c" * 64)


@pytest.mark.parametrize("name,kind,index", [
    (o0_name("launcher", COHORT), "o0", 0), (o0_name("exposure", COHORT, 3), "o0", 3),
    (DISPOSITION_1, "disposition", 0), (diagnostic_name(4, COHORT), "diagnostic", 4),
    (review_name(3), "review", 3), (decision_name(COHORT), "decision", 1), (ATTEMPT_2_TERMINAL, "attempt_2_terminal", 0),
    ("w5r-attempt-1-disposition-2.json", "terminal_disposition", 0),
    ("w5r-attempt-2-review.json", "attempt_2_review", 0),
    ("w5r-attempt-2-disposition-1.json", "attempt_2_disposition", 0),
])
def test_closed_census_classifies_every_member_kind(name, kind, index):
    member = classify_member_name(name, COHORT)
    assert (member.kind, member.index) == (kind, index)


@pytest.mark.parametrize("name", [
    ".tmp", ".abc.body-tmp", "w5r-o0-launcher-" + "0" * 64 + ".json", o0_name("launcher", COHORT)[:-5] + "-s4.json",
    o0_name("launcher", COHORT)[:-5] + "-s0.json", "w5r-diagnostic-5-" + "0" * 64 + ".json",
    diagnostic_name(1, COHORT).replace("-1-", "-2-"), "w5r-review-4.json", "w5r-review-0.json",
    "w5r-decision-2-" + successor_scope(COHORT) + ".json", "w5r-decision-1-" + primary_scope(COHORT) + ".json",
    "w5r-attempt-2-disposition-2.json", "w5r-attempt-1-disposition-3.json", "w5r-attempt-2-review-1.json",
    "w5r-attempt-3-disposition-1.json", "primary-x.json", 7,
])
def test_names_outside_the_census_are_refused(name):
    with pytest.raises(ValueError, match="w5_recovery_member"):
        classify_member_name(name, COHORT)


@pytest.mark.parametrize("kind", O0_KINDS)
def test_each_o0_shape_and_its_superseding_variant_round_trip(kind):
    raw = encode_record(o0_name(kind, COHORT), o0(kind), COHORT)
    assert parse_record(o0_name(kind, COHORT), raw, COHORT) == o0(kind)
    superseding = {**o0(kind), "supersedes_sha256": D1, "reason": "corrected run record digest"}
    validate_record(o0_name(kind, COHORT, 1), superseding, COHORT)
    _refused(o0_name(kind, COHORT), superseding, "unknown_fields")
    _refused(o0_name(kind, COHORT, 2), o0(kind), "missing_fields")


@pytest.mark.parametrize("kind", O0_KINDS)
def test_o0_exact_key_set_schema_and_name_binding(kind):
    _refused(o0_name(kind, COHORT), {**o0(kind), "note": "x"}, "unknown_fields")
    record = o0(kind)
    record.pop(next(key for key in record if key != "schema"))
    _refused(o0_name(kind, COHORT), record, "missing_fields")
    _refused(o0_name(kind, COHORT), {**o0(kind), "schema": "cloe-w5-other-v1"}, "w5r_o0_schema")
    other = next(item for item in O0_KINDS if item != kind)
    _refused(o0_name(other, COHORT), o0(kind))


@pytest.mark.parametrize("field,value,code", [
    ("launcher_sha256", "A" * 64, "w5r_launcher_sha256"),
    ("launcher_sha256", "sha256:" + "a" * 64, "w5r_launcher_sha256"),
    ("supervisor_removed", 1, "supervisor_removed_boolean"),
    ("residual_journal", "copy", "residual_journal"),
    ("exported_members", [{"member": "../x", "sha256": D1}], "export_member"),
    ("exported_members", [{"member": "a/./b", "sha256": D1}], "export_member"),
    ("exported_members", [{"member": "/abs", "sha256": D1}], "export_member"),
    ("exported_members", [{"member": "b", "sha256": D1}, {"member": "a", "sha256": D1}], "exports_order"),
    ("exported_members", [{"member": "a", "sha256": D1, "size": 1}], "unknown_fields"),
])
def test_launcher_field_refusals(field, value, code):
    _refused(o0_name("launcher", COHORT), {**o0("launcher"), field: value}, code)


def test_launcher_records_other_exports_and_no_removal_for_the_review():
    record = {**o0("launcher"), "exported_members": [], "supervisor_removed": False}
    validate_record(o0_name("launcher", COHORT), record, COHORT)


def test_provenance_matched_requires_three_equal_digests():
    unequal = {**o0("provenance"), "report_plan_sha256": D1}
    _refused(o0_name("provenance", COHORT), unequal, "matched_inconsistent")
    validate_record(o0_name("provenance", COHORT), {**unequal, "matched": False}, COHORT)
    _refused(o0_name("provenance", COHORT), {**o0("provenance"), "matched": 1}, "matched_boolean")
    _refused(o0_name("provenance", COHORT), {**o0("provenance"), "run_record_names_approved_wheel": "yes"}, "wheel")


@pytest.mark.parametrize("change,code", [
    (lambda r: r.update(scanned_member_sha256s=[]), "exposure_scanned"),
    (lambda r: r.update(scanned_member_sha256s=sorted(r["scanned_member_sha256s"], reverse=True)), "scanned_order"),
    (lambda r: r["class_counts"].update(metric_value=-1), "metric_value_count"),
    (lambda r: r["class_counts"].update(metric_value=True), "metric_value_count"),
    (lambda r: r["class_counts"].pop("journal_row_key"), "missing_fields"),
    (lambda r: r["class_counts"].update(gold_path=0), "unknown_fields"),
])
def test_exposure_scan_refusals(change, code):
    record = o0("exposure")
    change(record)
    _refused(o0_name("exposure", COHORT), record, code)


@pytest.mark.parametrize("reason", ["", "two\nlines", "x" * 513, "café", 3])
def test_superseding_reason_is_one_bounded_printable_ascii_line(reason):
    record = {**o0("launcher"), "supersedes_sha256": D1, "reason": reason}
    _refused(o0_name("launcher", COHORT, 1), record, "w5r_o0_reason")


def test_noncanonical_bytes_and_oversize_are_refused():
    name = o0_name("launcher", COHORT)
    raw = encode_record(name, o0("launcher"), COHORT)
    with pytest.raises(ValueError, match="noncanonical"):
        parse_record(name, json.dumps(o0("launcher"), indent=1, sort_keys=True).encode(), COHORT)
    with pytest.raises(ValueError, match="noncanonical"):
        parse_record(name, raw + b"\n", COHORT)
    with pytest.raises(ValueError, match="record_size"):
        parse_record(name, b" " * (64 * 1024 + 1), COHORT)
    # R6: the attempt 2 terminal is no longer opaque; it is parsed like every other record.
    with pytest.raises(ValueError, match="w5r_attempt_2_terminal"):
        parse_record(ATTEMPT_2_TERMINAL, canonical_bytes({}), COHORT)


def test_disposition_1_pins_section_1_and_names_one_record_of_each_kind():
    validate_record(DISPOSITION_1, disposition_1(), COHORT)
    for field, value, code in (
        ("reservation_slot", "primary-" + "0" * 64 + ".json", "disposition_slot"),
        ("candidate_commit", "43d6659c", "disposition_candidate"),
        ("classification", "complete", "disposition_classification"),
        ("exposure", "ranks_opened", "disposition_exposure"),
    ):
        _refused(DISPOSITION_1, {**disposition_1(), field: value}, code)
    changed = disposition_1()
    changed["attempt_record"]["guest_terminal"]["ranked"] = 1
    _refused(DISPOSITION_1, changed, "attempt_record")
    relabelled = disposition_1()
    relabelled["attempt_record"]["label"] = "attempt 2"
    _refused(DISPOSITION_1, relabelled, "attempt_record")
    swapped = disposition_1()
    swapped["o0_records"]["launcher"]["name"] = o0_name("exposure", COHORT)
    _refused(DISPOSITION_1, swapped, "o0_kind")
    _refused(DISPOSITION_1, {**disposition_1(), "label": "attempt 1"}, "unknown_fields")


def test_only_disposition_1_has_a_disposition_shape():
    with pytest.raises(ValueError, match="w5_recovery_member_name"):
        validate_disposition("w5r-attempt-1-disposition-2.json", disposition_1(), COHORT)
