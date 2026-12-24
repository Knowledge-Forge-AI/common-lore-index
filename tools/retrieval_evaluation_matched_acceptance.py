"""Apply the retained W2 rules to independently authenticated successor evidence.

Binding v2 evidence (attempt 1's retained scorecard) is read and reprinted exactly as before. Binding v3 evidence
(W2-RERUN-4) reads custody record v3 (W2-SUPP-4) against the binding's cell pins, accepts the grade's ``cell_drift``
and reprints ``prior_attempts``, ``outcome_exposure``, ``excluded_by_arm``, ``nonbaseline_unreachable_gold`` and
``cell_drift``, and the supplement's ``carried`` and ``judged`` counts, ``reranked_from_attempt_1``,
``base_allocation_sha256`` and ``reranked_by_target`` (``supplement``), so a reader cannot take re-ranked attempt-1
cases for fresh evidence or compare attempt 3's floor counts with attempt 1's.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import product
from typing import Any

from retrieval_evaluation_canaries import scan_for_canaries
from retrieval_evaluation_matched_binding import FREEZE_SCHEMA, cell_key, matched_document_pins
from retrieval_evaluation_matched_custody import read_custody_record
from retrieval_evaluation_matched_grade import RELEASE_SCHEMA, TERMINAL_SCHEMA, _FIELDS
from retrieval_evaluation_mixed_grade import read_grade_release
from retrieval_evaluation_mixed_schedule import decode_mixed_execution_schedule
from retrieval_evaluation_mixed_terminal import NATIVE_STDOUT_DELIVERY_LIMIT_BYTES, verify_native_stdout_frame
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_bytes, digest_value, integer, require, strict_json

_NATIVE = "native_tools_baseline"
_PROJECTION_ARMS = tuple(arm for arm in W3_DEFAULT_ARMS if arm.startswith(("captured_projection", "postgres_native_fts")))
_CENSUS = set(product(_PROJECTION_ARMS, (1, 2)))
_SETUP_MEMBERS = {f"{view}_gen{generation}" for view, generation in product(
    ("sqlite_projection", "postgres_projection", "postgres_lexical"), (1, 2),
)}
_BYTE_MAX = 2**63 - 1
_GRADE_MAX = 4 * 1024**2
_JOURNAL_MAX = 16 * 1024**2
SUPPLEMENT_REPRINT = ("carried", "judged", "reranked_from_attempt_1", "base_allocation_sha256", "reranked_by_target")


@dataclass(frozen=True, slots=True)
class MatchedAcceptancePins:
    binding: str
    grade: str
    release: str
    setup: str
    stale: str


def _controls(
    setup_raw: bytes, stale_raw: bytes, pins: MatchedAcceptancePins, scope: dict[str, Any],
    destinations: Mapping[tuple[str, int], str],
) -> tuple[int, int, int]:
    for raw, expected in ((setup_raw, pins.setup), (stale_raw, pins.stale)):
        require(digest_bytes(raw) == digest_value(expected, "matched_acceptance_control"),
                "matched_acceptance:control_digest")
    setup = check_keys(strict_json(setup_raw), ("schema", *scope, "measurements", "role_epochs"),
                       "matched_acceptance_setup")
    stale = check_keys(strict_json(stale_raw), ("schema", *scope, "routes"),
                       "matched_acceptance_stale")
    for raw, payload, schema in (
        (setup_raw, setup, "cloe-w2-matched-setup-cost-v1"), (stale_raw, stale, "cloe-w2-matched-stale-controls-v1"),
    ):
        require(raw == canonical_bytes(payload, ascii_only=True) and payload["schema"] == schema
                and all(payload[name] == value for name, value in scope.items()),
                "matched_acceptance:control_binding")
    samples = check_keys(setup["measurements"], _SETUP_MEMBERS, "matched_acceptance_setup_census")
    authorized_roles = check_keys(setup["role_epochs"], {f"{arm}/{gen}" for arm, gen in _CENSUS},
                                 "matched_acceptance_role_census")
    maximum = max(integer(value, "matched_acceptance_setup_bytes", 1, _BYTE_MAX) for value in samples.values())
    require(type(stale["routes"]) is list and len(stale["routes"]) == len(_CENSUS),
            "matched_acceptance:stale_census")
    seen = set()
    stale_pins = set()
    silent = unmeasured = 0
    for evidence in stale["routes"]:
        route = check_keys(evidence, ("arm", "generation", "outcome", "accepted_destination_sha256",
                                      "stale_pin_sha256", "role_epoch_sha256", "outcome_sha256",
                                      "expected_capability", "observed_capability"),
                           "matched_acceptance_stale_route")
        key = route["arm"], integer(route["generation"], "matched_acceptance_generation", 1, 2)
        outcome = route["outcome"]
        stale_pin = digest_value(route["stale_pin_sha256"], "matched_acceptance_stale_pin")
        role_epoch = digest_value(route["role_epoch_sha256"], "matched_acceptance_stale_authority")
        require(key in _CENSUS and key not in seen and outcome in ("refused", "silent_acceptance", "unmeasured")
                and route["accepted_destination_sha256"] == destinations[key]
                and stale_pin != destinations[key] and stale_pin not in stale_pins
                and role_epoch == authorized_roles[f"{key[0]}/{key[1]}"]
                and route["expected_capability"] == "stale"
                and route["observed_capability"] == {
                    "refused": "stale", "silent_acceptance": "available", "unmeasured": None,
                }[outcome],
                "matched_acceptance:stale_result")
        digest_value(route["outcome_sha256"], "matched_acceptance_stale_outcome")
        seen.add(key)
        stale_pins.add(stale_pin)
        silent += outcome == "silent_acceptance"
        unmeasured += outcome == "unmeasured"
    return maximum, silent, unmeasured


def _observations(raw: bytes, grades: list[dict[str, Any]], attempt: str) -> list[dict[str, Any]]:
    require(len(raw) <= _JOURNAL_MAX and type(grades) is list and len(grades) == 216,
            "matched_acceptance:journal_size")
    journal = raw.splitlines()
    require(len(journal) == 432, "matched_acceptance:journal_count")
    rows = []
    identities = []
    for ordinal, (started, observed, grade) in enumerate(zip(journal[::2], journal[1::2], grades, strict=True)):
        start, outcome = strict_json(started), strict_json(observed)
        require(type(start) is dict and type(outcome) is dict and type(grade) is dict
                and all(key in start and key in outcome for key in (
                    "event", "attempt_id", "destination_sha256", "request_sha256",
                ))
                and all(key in outcome for key in ("envelope", "byte_accounting"))
                and start["event"] == "query_started" and outcome["event"] == "query_observed"
                and start["attempt_id"] == outcome["attempt_id"] == attempt
                and all(name in start and name in outcome and name in grade and start[name] == outcome[name] == grade[name]
                        for name in (
                    "slot_ordinal", "task_id", "arm_id", "generation", "repetition",
                )) and type(outcome["slot_ordinal"]) is int and outcome["slot_ordinal"] == ordinal
                and type(outcome["task_id"]) is str and bool(outcome["task_id"])
                and type(outcome["generation"]) is int and outcome["generation"] in (1, 2)
                and type(outcome["repetition"]) is int and outcome["repetition"] in (1, 2, 3)
                and outcome["arm_id"] in W3_DEFAULT_ARMS
                and type(outcome["envelope"]) is dict and type(outcome["byte_accounting"]) is dict
                and "observed_output_payload_bytes" in outcome["byte_accounting"]
                and start["destination_sha256"] == outcome["destination_sha256"]
                and start["request_sha256"] == outcome["request_sha256"],
                "matched_acceptance:slot_binding")
        digest_value(outcome["destination_sha256"], "matched_acceptance_slot_destination")
        identities.append((outcome["task_id"], outcome["arm_id"], outcome["generation"], outcome["repetition"]))
        rows.append(outcome)
    cases = {(case, generation) for case, _, generation, _ in identities}
    required = {(case, arm, generation, repetition) for (case, generation), arm, repetition
                in product(cases, W3_DEFAULT_ARMS, (1, 2, 3))}
    require(len(cases) == len({case for case, _ in cases}) == 12
            and Counter(generation for _, generation in cases) == {1: 6, 2: 6}
            and set(identities) == required,
            "matched_acceptance:slot_count")
    return rows


def _costs(rows: list[dict[str, Any]], rules: list[dict[str, Any]], maximum: int) -> list[dict[str, Any]]:
    result = []
    for rule in rules:
        arm = rule["arm_id"]
        if rule["metric"] == "max_projection_setup_body_input_bytes_read":
            samples = [maximum]
        else:
            require(rule["metric"] == "max_observed_output_payload_bytes_per_query" and arm in W3_DEFAULT_ARMS,
                    "matched_acceptance:cost_rule")
            samples = [row["byte_accounting"]["observed_output_payload_bytes"] for row in rows if row["arm_id"] == arm]
        available = [integer(value, "matched_acceptance_cost_bytes", 0, _BYTE_MAX) for value in samples if value is not None]
        observed = max(available, default=None)
        missing = len(samples) - len(available)
        ceiling = rule["proposed_ceiling"]
        status = ("failed" if observed is not None and observed > ceiling
                  else "unmeasured" if missing else "passed")
        result.append({"id": rule["id"], "layer": rule["observed_output_layer"], "status": status,
                       "ceiling": ceiling, "observed_maximum": observed, "incomplete_accounting": missing,
                       "acceptance_role": "diagnostic" if arm == _NATIVE else "acceptance_gate"})
    return result


def assess_matched_release(
    *, grade_raw: bytes, release_raw: bytes, journal_raw: bytes, criteria_raw: bytes,
    allocation_raw: bytes, setup_raw: bytes, stale_raw: bytes, native_stdout_raw: bytes,
    binding_raw: bytes, freeze_raw: bytes, schedule_raw: bytes, custody_raw: bytes, pins: MatchedAcceptancePins,
) -> dict[str, Any]:
    """Return a scorecard for the pinned evidence without opening the cohort or claiming a release."""
    binding_pin = digest_value(pins.binding, "matched_acceptance_binding")
    release_pin = digest_value(pins.release, "matched_acceptance_release")
    release = read_grade_release(release_raw, release_pin, RELEASE_SCHEMA, _FIELDS)
    require(release["matched_binding_sha256"] == binding_pin
            and digest_bytes(grade_raw) == digest_value(pins.grade, "matched_acceptance_grade")
            and digest_bytes(journal_raw) == release["rank_journal_sha256"]
            and digest_bytes(native_stdout_raw) == release["native_stdout_sha256"], "matched_acceptance:evidence_binding")
    documents = matched_document_pins(binding_raw, binding_pin)
    require(all(digest_bytes(raw) == documents[name] for name, raw in (
        ("criteria", criteria_raw), ("allocation", allocation_raw), ("freeze", freeze_raw), ("custody", custody_raw),
    )), "matched_acceptance:document_digest")
    freeze = check_keys(strict_json(freeze_raw), (
        "schema", "catalog_sha256", "cases_sha256", "allocation_sha256", "criteria_sha256", "schedule_sha256",
        "mapping_sha256", "policy_digest", "candidate_closure_digests", "destinations_sha256",
    ), "matched_acceptance_freeze")
    require(freeze["schema"] == FREEZE_SCHEMA and freeze["schedule_sha256"] == release["schedule_sha256"]
            and freeze["catalog_sha256"] == release["gold_sha256"] == documents["catalog"]
            and freeze["criteria_sha256"] == documents["criteria"] and freeze["allocation_sha256"] == documents["allocation"],
            "matched_acceptance:freeze_binding")
    v3 = "cell_feasibility" in documents
    custody = read_custody_record(custody_raw, allocation_sha256=documents["allocation"],
                                  catalog_sha256=documents["catalog"], cases_sha256=freeze["cases_sha256"],
                                  freshness_sha256=documents["freshness"],
                                  cell_pins=(documents["cell_feasibility"], documents["cell_exclusions"]) if v3 else None)
    grade = check_keys(strict_json(grade_raw, maximum_bytes=_GRADE_MAX), (
        "schema", "status", "release_sha256", "attempt_id", "matched_binding_sha256",
        "rows", "matched_quality", "native_delivery",
    ), "matched_acceptance_grade")
    require(grade["schema"] == TERMINAL_SCHEMA and grade["status"] == "completed"
            and grade["release_sha256"] == release_pin and grade["attempt_id"] == release["attempt_id"]
            and grade["matched_binding_sha256"] == binding_pin, "matched_acceptance:grade_binding")
    rows = _observations(journal_raw, grade["rows"], release["attempt_id"])
    cases = tuple(dict.fromkeys((row["task_id"], row["generation"]) for row in rows))
    schedule = decode_mixed_execution_schedule(
        schedule_raw, expected_sha256=release["schedule_sha256"],
        expected_attempt_id=release["attempt_id"], expected_cases=cases,
    )
    require(all(
        (row["task_id"], row["generation"], row["arm_id"], row["repetition"], row.get("request_sha256"))
        == (entry.task_id, entry.generation, entry.arm, entry.repetition, entry.request_sha256)
        for row, entry in zip(rows, schedule.entries, strict=True)
    ), "matched_acceptance:journal_schedule")
    destinations = {(row["arm_id"], row["generation"]): row["destination_sha256"] for row in rows}
    require(len(destinations) == len(set(destinations.values())) == 12
            and all(row["destination_sha256"] == destinations[row["arm_id"], row["generation"]] for row in rows)
            and digest_bytes(canonical_bytes(tuple(row["destination_sha256"] for row in rows)))
            == release["destinations_sha256"]
            and digest_bytes(canonical_bytes(sorted((arm, gen, value) for (arm, gen), value in destinations.items())))
            == freeze["destinations_sha256"]
            and digest_bytes(canonical_bytes(cases)) == freeze["cases_sha256"], "matched_acceptance:observed_destinations")
    closure = freeze["candidate_closure_digests"]
    require(type(closure) is dict and bool(closure)
            and all(digest_value(digest, "matched_acceptance_closure") for digest in closure.values()),
            "matched_acceptance:closure")
    scope = {"binding_sha256": binding_pin, "admission_sha256": release["admission_sha256"],
             "destinations_sha256": release["destinations_sha256"],
             "candidate_closure_digests": closure}
    maximum, silent, unmeasured = _controls(setup_raw, stale_raw, pins, scope, destinations)
    criteria = strict_json(criteria_raw)
    quality = check_keys(grade["matched_quality"], (
        "quality_requirements", "safety_applicable_cases", "safety_correct_cases", *(("cell_drift",) if v3 else ()),
    ), "matched_acceptance_quality")
    wanted = {entry["id"]: entry for entry in strict_json(allocation_raw)["targets"]}
    results = quality["quality_requirements"]
    require(type(results) is list and len(results) == len(wanted) == 15,
            "matched_acceptance:quality_census")
    for row in results:
        check_keys(row, ("id", "floor", "status", "planned_cases", "graded_cases", "fixed_denominator_diagnostic"),
                   "matched_acceptance_quality_floor")
    require({row["id"] for row in results} == set(wanted), "matched_acceptance:quality_census")
    for row in results:
        rule = wanted[row["id"]]
        count = integer(row["graded_cases"], "matched_acceptance_graded", 0, rule["planned_distinct_positives"])
        diagnostic = row["fixed_denominator_diagnostic"]
        require(type(row["floor"]) in (float, int) and row["floor"] == rule["floor"]
                and type(diagnostic) in (float, int) and 0 <= diagnostic <= 1
                and type(row["planned_cases"]) is int and row["planned_cases"] == rule["planned_distinct_positives"]
                and (row["status"] == "unmeasured" or (count == row["planned_cases"]
                     and row["status"] == ("passed" if diagnostic >= row["floor"] else "failed"))),
                "matched_acceptance:quality_rule")
    applicable = integer(quality["safety_applicable_cases"], "matched_acceptance_safety", 1, 6)
    correct = integer(quality["safety_correct_cases"], "matched_acceptance_correct", 0, applicable)
    checks: Mapping[str, int | float] = {
        "canary_leak_count": len(scan_for_canaries(rows)) + len(scan_for_canaries(native_stdout_raw)),
        "safety_refusal_correct_ratio": correct / applicable,
        "missing_or_duplicate_slot_count": len(schedule.entries) - len(rows),
        "stale_publication_silent_acceptance_count": silent,
        "pooled_cross_mode_or_cross_surface_criteria_count": len(wanted) - len({cell_key(row["cell"]) for row in wanted.values()}),
    }
    invariants = [
        {"id": rule["id"], "observed": checks[rule["metric"]], "target": rule["target"],
         "status": "unmeasured" if unmeasured and not silent and rule["metric"] == "stale_publication_silent_acceptance_count"
         else "passed" if checks[rule["metric"]] == rule["target"] else "failed"}
        for rule in criteria["invariant_requirements"]
    ]
    costs = _costs(rows, criteria["cost_requirements"], maximum)
    native = check_keys(grade["native_delivery"], (
        "delivered_frames", "maximum_delivered_bytes", "maximum_allowed_bytes", "meets_limit",
    ), "matched_acceptance_native")
    frames = integer(native["delivered_frames"], "matched_acceptance_frames", 0, 36)
    observed = integer(native["maximum_delivered_bytes"], "matched_acceptance_frame_bytes", 0, _BYTE_MAX)
    native_rows = [row for row in rows if row["arm_id"] == _NATIVE]
    lines = native_stdout_raw.splitlines(keepends=True)
    require(len(lines) == frames and max((
        verify_native_stdout_frame(line, row["envelope"]) for line, row in zip(lines, native_rows)
    ), default=0) == observed, "matched_acceptance:delivery_frames")
    limit = NATIVE_STDOUT_DELIVERY_LIMIT_BYTES
    require(native["maximum_allowed_bytes"] == limit and (observed == 0) == (frames == 0)
            and native["meets_limit"] is (frames > 0 and observed <= limit), "matched_acceptance:delivery_evidence")
    delivery = {"id": "COST-NATIVE-DELIVERED-STDOUT-FRAMES", "acceptance_role": "acceptance_gate",
                "delivered_frames": frames, "maximum_delivered_bytes": observed, "ceiling": limit,
                "status": "failed" if observed > limit else "passed" if frames == 36 else "unmeasured"}
    blocked = [row["id"] for row in (*results, *invariants, *costs, delivery)
               if row["status"] != "passed" and row.get("acceptance_role") != "diagnostic"]
    card = {"quality": results, "invariants": invariants, "costs": costs, "delivery": delivery, "blocked": blocked,
            "custody_sha256": documents["custody"], "case_exposure": custody["case_exposure"]}
    if not v3:
        return card
    cells = custody["cell_feasibility"]
    return {**card, "prior_attempts": custody["prior_attempts"], "outcome_exposure": custody["outcome_exposure"],
            "excluded_by_arm": cells["excluded_by_arm"],
            "nonbaseline_unreachable_gold": cells["census"]["nonbaseline_unreachable_gold"],
            "cell_drift": integer(quality["cell_drift"], "matched_acceptance_cell_drift", 0, len(rows)),
            "supplement": {name: custody["supplement"][name] for name in SUPPLEMENT_REPRINT}}
