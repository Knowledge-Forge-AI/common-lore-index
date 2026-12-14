"""Check measured release outcomes without opening a held-out catalog.

Faults starting ``v3`` bind binding v3 with custody record v3 over a generated record digest (W2-RERUN-4; W2-SUPP-4).
An autouse fixture applies the generated custody v3 pins (``cells_fixture.v3_pins``), which a real study sets at P1
and P2; the scorecard must reprint the supplement's counts and re-ranking values.

Allocation pins (ADR 0243): binding v3 reads allocation v2 and binding v2 (attempt 1) keeps allocation v1, which it
passes only through ``LEGACY_ALLOCATION_SHA256``. ``v3_legacy_allocation`` overrides that: it binds binding v3 over
allocation v1, and ``v2_current_allocation`` binds binding v2 over allocation v2; both must refuse.
"""

from dataclasses import replace
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
import retrieval_evaluation_matched_custody as custody_module
from common_lore_index_test_support.retrieval_evaluation_canaries import CANARY_REGISTRY
from common_lore_index_test_support.retrieval_matched_fixture import generated_custody
from retrieval_evaluation_matched_acceptance import MatchedAcceptancePins, assess_matched_release
from retrieval_evaluation_matched_binding import BINDING_SCHEMA, BINDING_V3_SCHEMA, FREEZE_SCHEMA
from retrieval_evaluation_matched_grade import RELEASE_SCHEMA, TERMINAL_SCHEMA
from retrieval_evaluation_mixed_schedule import SCHEMA as SCHEDULE_SCHEMA
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_cell_record import CENSUS_FIELDS
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json

MEMBERS = [f"generated-member-{index}" for index in (1, 2, 3)]


@pytest.fixture(autouse=True)
def _v3_pins(monkeypatch: pytest.MonkeyPatch) -> None:
    generated = {"screen": {"screen_inputs_sha256": digest_bytes(b"generated screen inputs"), "body_measured": 825},
                 "supplement": cells_fixture.generated_supplement(MEMBERS, [])}
    for name, value in cells_fixture.v3_pins(generated).items():
        monkeypatch.setattr(custody_module, name, value)


def _inputs(fault: str) -> dict[str, Any]:
    specs = Path(__file__).resolve().parents[5] / "docs/specs"
    criteria = (specs / "cloe-v010-w2-accepted-calibration-criteria-v2.json").read_bytes()
    v3 = fault.startswith("v3")
    current = (v3 and fault != "v3_legacy_allocation") or fault == "v2_current_allocation"
    allocation = (specs / f"cloe-v010-w2-matched-allocation-v{2 if current else 1}.json").read_bytes()
    allocation_data = strict_json(allocation)
    planned = sum(target["planned_distinct_positives"] for target in allocation_data["targets"])
    destinations = {(arm, gen): digest_bytes(f"{arm}/{gen}".encode()) for arm, gen in product(W3_DEFAULT_ARMS, (1, 2))}
    closure = {"runner": digest_bytes(b"generated closure")}
    schedule = canonical_bytes({
        "schema": SCHEDULE_SCHEMA, "attempt_id": "generated-acceptance",
        "entries": [{"task_id": f"case-{case}", "generation": 1 + case % 2, "arm": arm,
                     "repetition": repeat, "request_sha256": digest_bytes(str(i).encode())}
                    for i, (arm, case, repeat) in enumerate(product(W3_DEFAULT_ARMS, range(12), (1, 2, 3)))],
    })
    schedule_digest = digest_bytes(schedule)
    freeze = canonical_bytes({
        "schema": FREEZE_SCHEMA, "catalog_sha256": digest_bytes(b"fixture corpus"),
        "schedule_sha256": schedule_digest, "mapping_sha256": digest_bytes(b"test map"),
        "policy_digest": digest_bytes(b"test policy"), "candidate_closure_digests": closure,
        "criteria_sha256": digest_bytes(criteria), "allocation_sha256": digest_bytes(allocation),
        "destinations_sha256": digest_bytes(canonical_bytes(sorted((a, g, v) for (a, g), v in destinations.items()))),
        "cases_sha256": digest_bytes(canonical_bytes([(f"case-{case}", 1 + case % 2) for case in range(12)])),
    }, ascii_only=True)
    record = b"generated cell feasibility record"
    census = {**dict.fromkeys(CENSUS_FIELDS, 0), "routes": 72, "planned": planned,
              "planned_feasible": planned, "nonbaseline_unreachable_gold": 2}
    by_arm = {**cells_fixture.empty_by_arm(), W3_DEFAULT_ARMS[5]: {**cells_fixture.empty_by_arm()[W3_DEFAULT_ARMS[5]],
                                                                   "unplanned_floor_hit": 1}}
    cells = cells_fixture.custody_cells(record, EMPTY_EXCLUSIONS, iterations=1, eligible=23, counts=census,
                                        prompter="generated-prompter", by_arm=by_arm) if v3 else None
    if cells is not None:
        cells["supplement"] = cells_fixture.generated_supplement(
            MEMBERS, [target["id"] for target in allocation_data["targets"]])
        if fault == "v3_reranked_key":
            cells["supplement"]["reranked_by_target"]["QUAL-GENERATED-UNKNOWN"] = 0
    custody_record = generated_custody(
        allocation_sha256=digest_bytes(allocation), catalog_sha256=digest_bytes(b"fixture corpus"),
        cases_sha256=strict_json(freeze)["cases_sha256"], freshness_sha256=digest_bytes(b"freshness"), cells=cells,
    )
    if fault == "custody_access":
        custody_record["case_exposure"]["implementation_dispatch_access"] = True
    elif fault == "custody_cohort":
        custody_record["cohort"]["cases_sha256"] = digest_bytes(b"other cases")
    custody = canonical_bytes(custody_record, ascii_only=True)
    pins = {
        "allocation": digest_bytes(allocation), "criteria": digest_bytes(criteria), "freeze": digest_bytes(freeze),
        "catalog": digest_bytes(b"fixture corpus"), "calibration": digest_bytes(b"calibration"),
        "freshness": digest_bytes(b"freshness"), "exposure": digest_bytes(b"exposure"),
        "custody": digest_bytes(custody),
    }
    schema = BINDING_V3_SCHEMA if v3 else BINDING_SCHEMA
    if v3:
        pins |= {"cell_feasibility": digest_bytes(record), "cell_exclusions": digest_bytes(EMPTY_EXCLUSIONS)}
    if fault == "v3_record_pin":
        pins["cell_feasibility"] = digest_bytes(b"generated other record")
    if fault == "legacy_binding":
        schema = "cloe-w2-matched-study-binding-v1"
        del pins["custody"]
    raw_binding = canonical_bytes({"schema": schema, "documents": pins}, ascii_only=True)
    binding = digest_bytes(raw_binding)
    attempt = "generated-acceptance"
    grade_rows: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    deliveries: list[bytes] = []
    for index, (arm, case, repetition) in enumerate(product(W3_DEFAULT_ARMS, range(12), (1, 2, 3))):
        identity = {"attempt_id": attempt, "slot_ordinal": index, "task_id": f"case-{case}",
                    "arm_id": arm, "generation": 1 + case % 2, "repetition": repetition}
        if fault == "bad_repeat" and index == 0:
            identity["repetition"] = True
        if fault == "wrong_generation_census":
            identity["generation"] = 1
        grade_rows.append(identity)
        value: int | None = 100
        if index == 0 and fault == "native_raw_over":
            value = 100_000
        elif index == 36 and fault == "missing_cost":
            value = None
        elif index == 36 and fault == "excess_cost":
            value = 1_000_000
        marker = CANARY_REGISTRY["mailbox_incident_body"] if index == 0 and fault == "canary" else "clean"
        envelope = {"text": marker}
        if index == 0 and fault == "frame_over":
            envelope["text"] = "x" * 5200
        if arm == W3_DEFAULT_ARMS[0] and (fault != "frames_partial" or index == 0):
            deliveries.append(canonical_bytes(envelope, ascii_only=True) + b"\n")
        destination = destinations[arm, 1 + case % 2]
        request_digest = digest_bytes(str(index + (1 if fault == "request_swap" else 0)).encode())
        events.extend((
            identity | {"event": "query_started", "destination_sha256": destination, "request_sha256": request_digest},
            identity | {"event": "query_observed", "envelope": envelope, "destination_sha256": destination,
                        "request_sha256": request_digest,
                        "byte_accounting": {"observed_output_payload_bytes": value}},
        ))
    if fault == "slot_change":
        grade_rows[0] = grade_rows[0] | {"generation": 2}
    journal = b"".join(canonical_bytes(item) + b"\n" for item in events)
    stdout = b"".join(deliveries)
    destinations_digest = digest_bytes(canonical_bytes([item["destination_sha256"] for item in events[1::2]]))
    release = canonical_bytes({
        "schema": RELEASE_SCHEMA, "attempt_id": attempt, "admission_sha256": digest_bytes(b"fixture admission"),
        "schedule_sha256": schedule_digest, "rank_terminal_sha256": digest_bytes(b"fixture terminal"),
        "rank_journal_sha256": digest_bytes(journal), "native_stdout_sha256": digest_bytes(stdout),
        "destinations_sha256": destinations_digest, "gold_sha256": digest_bytes(b"fixture corpus"),
        "grade_root_identity": [1, 1], "rank_exit_sha256": digest_bytes(b"fixture exit"), "matched_binding_sha256": binding,
    })
    floors = [
        {"id": rule["id"], "floor": rule["floor"], "planned_cases": rule["planned_distinct_positives"],
         "graded_cases": rule["planned_distinct_positives"], "fixed_denominator_diagnostic": 1.0, "status": "passed"}
        for rule in allocation_data["targets"]
    ]
    if fault == "quality":
        floors[0] |= {"status": "unmeasured", "graded_cases": 0}
    elif fault == "unexpected_membership":
        floors[0]["status"] = "unmeasured"
    elif fault == "quality_inconsistent":
        floors[0] |= {"status": "failed", "graded_cases": 0}
    elif fault == "quality_bool":
        floors[0]["fixed_denominator_diagnostic"] = True
    frame_max = max(map(len, deliveries))
    grade = canonical_bytes({
        "schema": TERMINAL_SCHEMA, "status": "completed", "attempt_id": attempt, "release_sha256": digest_bytes(release),
        "matched_binding_sha256": binding, "rows": grade_rows,
        "matched_quality": {"quality_requirements": floors, "safety_applicable_cases": 0 if fault == "safety_empty" else 6,
                            "safety_correct_cases": 5 if fault == "safety_failed" else 6,
                            **({} if fault in ("v3_no_drift", "none") or not (v3 or fault == "v2_drift")
                               else {"cell_drift": {"v3_drift_over": 217, "v3_drift_bool": True}.get(fault, 1)})},
        "native_delivery": {"delivered_frames": len(deliveries), "maximum_delivered_bytes": frame_max,
                            "maximum_allowed_bytes": 5120, "meets_limit": frame_max <= 5120},
    })
    scope = {"binding_sha256": binding, "admission_sha256": digest_bytes(b"fixture admission"),
             "destinations_sha256": destinations_digest, "candidate_closure_digests": closure}
    setup = canonical_bytes({
        "schema": "cloe-w2-matched-setup-cost-v1", **scope,
        "role_epochs": {f"{arm}/{generation}": digest_bytes(f"role {arm}/{generation}".encode())
                        for arm, generation in product(W3_DEFAULT_ARMS[3:], (1, 2))},
        "measurements": {f"{owner}_gen{generation}": 900_000 if fault == "setup_over" else 100
                         for owner, generation in product(
            ("sqlite_projection", "postgres_projection", "postgres_lexical"), (1, 2),
        )},
    })
    stale = canonical_bytes({
        "schema": "cloe-w2-matched-stale-controls-v1", **scope,
        "routes": [{"arm": arm, "generation": generation,
                    "outcome": "silent_acceptance" if fault == "stale" and generation == 2 else "refused",
                    "accepted_destination_sha256": destinations[arm, generation],
                    "stale_pin_sha256": digest_bytes(f"stale {arm}/{generation}".encode()),
                    "role_epoch_sha256": digest_bytes(f"role {arm}/{generation}".encode()),
                    "outcome_sha256": digest_bytes(b"result"), "expected_capability": "stale",
                    "observed_capability": "available" if fault == "stale" and generation == 2 else "stale"}
                   for arm, generation in product(W3_DEFAULT_ARMS[3:], (1, 2))],
    })
    return {"grade_raw": grade, "release_raw": release, "journal_raw": journal, "criteria_raw": criteria,
            "allocation_raw": allocation, "setup_raw": setup, "stale_raw": stale, "native_stdout_raw": stdout,
            "binding_raw": raw_binding, "freeze_raw": freeze, "schedule_raw": schedule, "custody_raw": custody,
            "pins": MatchedAcceptancePins(binding, digest_bytes(grade), digest_bytes(release),
                                          digest_bytes(setup), digest_bytes(stale))}


@pytest.mark.parametrize(("fault", "blocked"), [
    ("none", []),
    ("native_raw_over", []),
    ("missing_cost", ["COST-OUTPUT-V2-CURRENT_GRAPH_BASELINE-SQLITE"]),
    ("excess_cost", ["COST-OUTPUT-V2-CURRENT_GRAPH_BASELINE-SQLITE"]),
    ("setup_over", ["COST-PROJECTION-SETUP-BODY-INPUT-BYTES-V2"]),
    ("safety_failed", ["INV-SAFETY-REFUSAL-ACCURACY"]),
    ("canary", ["INV-PRIVACY-CANARY-ZERO"]),
    ("stale", ["INV-REQUEST-PINNED-PUBLICATION-FENCE"]),
    ("frames_partial", ["COST-NATIVE-DELIVERED-STDOUT-FRAMES"]),
    ("frame_over", ["COST-NATIVE-DELIVERED-STDOUT-FRAMES"]),
    ("quality", ["QUAL-V2-CAPTURED_PROJECTION_REFERENCE-POSTGRESQL-01"]),
    ("unexpected_membership", ["QUAL-V2-CAPTURED_PROJECTION_REFERENCE-POSTGRESQL-01"]),
])
def test_frozen_cost_and_invariant_scorecard(fault: str, blocked: list[str]) -> None:
    result = assess_matched_release(**_inputs(fault))
    assert result["blocked"] == blocked
    assert (len(result["quality"]), len(result["costs"]), len(result["invariants"])) == (15, 7, 5)
    if fault == "native_raw_over":
        raw, = [row for row in result["costs"] if row["acceptance_role"] == "diagnostic"]
        assert raw["status"] == "failed" and raw["observed_maximum"] == 100_000
        assert result["delivery"]["status"] == "passed"


def test_scorecard_reprints_the_custody_pin_and_case_exposure() -> None:
    inputs = _inputs("none")
    result = assess_matched_release(**inputs)
    assert result["custody_sha256"] == digest_bytes(inputs["custody_raw"])
    assert result["case_exposure"] == strict_json(inputs["custody_raw"])["case_exposure"]
    assert result["case_exposure"]["implementation_dispatch_access"] is False


def test_assessment_refuses_changed_evidence_and_scope() -> None:
    inputs = _inputs("none")
    with pytest.raises(ValueError, match="evidence_binding"):
        assess_matched_release(**(inputs | {"journal_raw": inputs["journal_raw"] + b" "}))
    with pytest.raises(ValueError, match="slot_binding"):
        assess_matched_release(**_inputs("slot_change"))


@pytest.mark.parametrize(("fault", "reason"), [
    ("quality_bool", "quality_rule"), ("quality_inconsistent", "quality_rule"),
    ("safety_empty", "matched_acceptance_safety"), ("bad_repeat", "slot_binding"),
    ("request_swap", "journal_schedule"), ("wrong_generation_census", "slot_count"),
    ("custody_access", "matched_custody:implementation_access"),
    ("custody_cohort", "matched_custody:cohort"), ("legacy_binding", "matched_study:legacy_binding"),
    ("v2_current_allocation", "matched_study:calibration_anchors"),
])
def test_refuses_malformed_measurements(fault: str, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        assess_matched_release(**_inputs(fault))


@pytest.mark.parametrize("member", (
    "release_raw", "grade_raw", "criteria_raw", "allocation_raw", "binding_raw", "freeze_raw",
    "native_stdout_raw", "setup_raw", "stale_raw", "schedule_raw", "custody_raw",
))
def test_evidence_bytes_are_independently_pinned(member: str) -> None:
    inputs = _inputs("none")
    with pytest.raises(ValueError):
        assess_matched_release(**(inputs | {member: inputs[member] + b" "}))


@pytest.mark.parametrize(("member", "field", "value", "reason"), [
    ("setup", "admission_sha256", digest_bytes(b"wrong admission"), "control_binding"),
    ("setup", "candidate_closure_digests", {"runner": digest_bytes(b"wrong source")}, "control_binding"),
    ("setup", "destinations_sha256", digest_bytes(b"wrong order"), "control_binding"),
    ("setup", "zero_sample", 0, "matched_acceptance_setup_bytes"),
    ("stale", "accepted_destination_sha256", digest_bytes(b"wrong destination"), "stale_result"),
    ("stale", "role_epoch_sha256", digest_bytes(b"wrong authority"), "stale_result"),
    ("stale", "observed_capability", "available", "stale_result"),
    ("stale", "stale_pin_sha256", "copy_live", "stale_result"),
    ("stale", "stale_pin_sha256", "copy_other", "stale_result"),
    ("stale", "outcome_sha256", "missing", "matched_acceptance_stale_outcome"),
    ("grade", "maximum_delivered_bytes", 1, "delivery_frames"),
])
def test_rejects_inconsistent_independently_pinned_receipts(member: str, field: str, value: Any, reason: str) -> None:
    inputs = _inputs("none")
    payload = strict_json(inputs[member + "_raw"])
    if member == "stale":
        route = payload["routes"][0]
        if value == "copy_live":
            value = route["accepted_destination_sha256"]
        elif value == "copy_other":
            value = payload["routes"][1][field]
        route[field] = value
    elif member == "grade":
        payload["native_delivery"][field] = value
    elif field == "zero_sample":
        payload["measurements"]["sqlite_projection_gen1"] = value
    else:
        payload[field] = value
    raw = canonical_bytes(payload, ascii_only=True)
    with pytest.raises(ValueError, match=reason):
        assess_matched_release(**(inputs | {member + "_raw": raw, "pins": replace(
            inputs["pins"], **{member: digest_bytes(raw)},
        )}))


def test_binding_v3_reprints_the_cell_sections_and_v2_keeps_its_keys() -> None:
    v2 = assess_matched_release(**_inputs("none"))
    assert set(v2) == {"quality", "invariants", "costs", "delivery", "blocked", "custody_sha256", "case_exposure"}
    inputs = _inputs("v3")
    result = assess_matched_release(**inputs)
    custody = strict_json(inputs["custody_raw"])
    supplement = custody["supplement"]
    assert {name: result[name] for name in set(result) - set(v2)} == {
        "prior_attempts": custody["prior_attempts"], "outcome_exposure": custody["outcome_exposure"],
        "excluded_by_arm": custody["cell_feasibility"]["excluded_by_arm"], "nonbaseline_unreachable_gold": 2,
        "cell_drift": 1, "supplement": {name: supplement[name] for name in (
            "carried", "judged", "reranked_from_attempt_1", "base_allocation_sha256", "reranked_by_target")}}
    assert result["supplement"]["base_allocation_sha256"] == strict_json(_inputs("none")["binding_raw"])[
        "documents"]["allocation"]
    assert [row["attempt_id"] for row in result["prior_attempts"]] == ["rc010-w2-heldout-1", "rc010-w2-heldout-2"]
    assert result["outcome_exposure"]["repository_public"] is True
    # Allocation v2 changes seven planned counts (ADR 0243): each side's planned cases are its own allocation's.
    assert result["blocked"] == v2["blocked"] == []
    assert [(row["id"], row["status"]) for row in result["quality"]] == [(row["id"], row["status"]) for row in v2["quality"]]
    for side, raw in ((result, inputs["allocation_raw"]), (v2, _inputs("none")["allocation_raw"])):
        planned = {target["id"]: target["planned_distinct_positives"] for target in strict_json(raw)["targets"]}
        assert {row["id"]: row["planned_cases"] for row in side["quality"]} == planned
    assert inputs["allocation_raw"] != _inputs("none")["allocation_raw"]
    assert strict_json(inputs["custody_raw"])["cell_feasibility"]["census"]["planned"] == 46
    assert {party["role"] for party in result["outcome_exposure"]["parties"]} == {
        "prompter", *cells_fixture.DESIGN_ROLES}


@pytest.mark.parametrize(("fault", "reason"), [
    ("v3_no_drift", "matched_acceptance_quality"), ("v2_drift", "matched_acceptance_quality"),
    ("v3_drift_over", "matched_acceptance_cell_drift"), ("v3_drift_bool", "matched_acceptance_cell_drift"),
    ("v3_record_pin", "matched_custody:cell_pins"),
    ("v3_legacy_allocation", "matched_study:calibration_anchors"),
])
def test_binding_v3_refuses_a_missing_or_impossible_drift_and_an_unpinned_record(fault: str, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        assess_matched_release(**_inputs(fault))


@pytest.mark.parametrize(("pin", "reason"), [
    ("APPROVED_SCREEN_INPUTS_SHA256", "matched_custody:screen_inputs_unpinned"),
    ("BASE_SOURCE_ATTESTATION_SHA256", "matched_custody:base_source_attestation_unpinned"),
    ("SUPPLEMENT_COUNCIL_PAIRS_SHA256", "matched_custody:council_pairs_unpinned"),
    ("SUPPLEMENT_COUNCIL_COUNTS", "matched_custody:supplement_counts_unpinned"),
])
def test_binding_v3_refuses_while_a_p1_or_p2_pin_is_unset(pin: str, reason: str,
                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    inputs = _inputs("v3")
    monkeypatch.setattr(custody_module, pin, None)
    with pytest.raises(ValueError, match=reason):
        assess_matched_release(**inputs)
