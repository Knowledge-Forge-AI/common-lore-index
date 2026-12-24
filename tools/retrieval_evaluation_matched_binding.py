"""Authenticate the calibration and custody evidence for a matched W2 successor.

Binding v2 pins eight documents and custody record v1; it is still read so attempt 1's retained scorecard reprints.
Binding v3 (W2-RERUN-4, ADR 0241) adds ``cell_feasibility`` (the final cell feasibility record) and
``cell_exclusions`` (the exclusions its selection consumed), and requires custody record v3 (W2-SUPP-4; v2 was never
sealed and is refused). Its custody ``supplement.reranked_by_target`` must have exactly the allocation's target ids as
keys, each at most that target's membership count (``matched_study:reranked_by_target``). Its record must be
``feasible`` and is cross-bound by ``retrieval_evaluation_w2_cell_record.bind_record``;
``MatchedStudy.record_cells`` then holds each planned route's recorded cell key for the grade's ``cell_drift``.

Allocation pins (ADR 0243): a binding v3 document must pin allocation v2 (``APPROVED_ALLOCATION_SHA256``); a binding
v2 document (attempt 1) must pin allocation v1 (``LEGACY_ALLOCATION_SHA256``). The mapping is one to one, so a binding v2
pinning v2 refuses too. ``_allocation`` takes the membership census from the allocation's
``planned_distinct_positives`` (45 under v1, 46 under v2). ``bind_record`` reads the record against the bound allocation
bytes, and its census against that allocation's pinned digest.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import product
from typing import Any

import retrieval_evaluation_w2_cell_record as cell_record
from retrieval_evaluation_matched_custody import read_custody_record
from retrieval_evaluation_schema import TASK_FAMILIES, EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_bytes, digest_value, require, safe_id, strict_json

BINDING_SCHEMA = "cloe-w2-matched-study-binding-v2"
BINDING_V3_SCHEMA = "cloe-w2-matched-study-binding-v3"
LEGACY_BINDING_SCHEMA = "cloe-w2-matched-study-binding-v1"
CATALOG_SCHEMA = "cloe-w2-matched-heldout-catalog-v1"
FREEZE_SCHEMA = "cloe-w2-matched-heldout-freeze-v1"
SOURCE_MEMBER = "matched-study-binding.json"
APPROVED_ALLOCATION_SHA256 = "sha256:1047e6a5c7968909e0ffa668da8bedc0a217acea5d5cb71a6f3fb000958743ff"
LEGACY_ALLOCATION_SHA256 = "sha256:6e0213b780b232069c763aa06ce6ed24da14af412e3078585f653fabb5e48a93"
APPROVED_CRITERIA_SHA256 = "sha256:5611c07d946263f55fa017015bd47d41a473d76cbcd5874d077fa20c459e56e4"
APPROVED_CALIBRATION_TERMINAL = "sha256:34916194ff71b20b2bdbdb7f5cc71dfc146cd9fb8083077ec6af978662699d4e"
APPROVED_DELIVERY_RULE = "sha256:fb20975083d4f259c16e6df304159c4bfe25095f52a89a076d752fc6cefbfa04"
APPROVED_DELIVERY_CALIBRATION = "sha256:221beafcea444fb9d02ca7ee197762acbc11400a32789bbb8cda6ecab43f9b8d"
CELL_FIELDS = (
    "arm_id", "backend", "comparability_stratum", "comparator_exposure", "requested_mode",
    "effective_mode", "fallback", "match_surface", "query_style",
)
_POSITIVE = frozenset({"ranked_positive", "direct_handoff"})
_ARMS = frozenset(W3_DEFAULT_ARMS)
_EXPOSURES = {
    "native_tools_baseline": "authorized_bodies_and_approved_metadata",
    **{arm: "accepted_canonical_and_observation_metadata" if arm.startswith("current_graph_baseline:")
       else "projected_authorized_bodies" for arm in W3_DEFAULT_ARMS if arm != "native_tools_baseline"},
}
_VIEW_CONTENT = {
    "authorized_bodies_and_approved_metadata": ("native_read_view", ("authorized_bodies", "approved_metadata")),
    "accepted_canonical_and_observation_metadata": ("accepted_graph_view", ("canonical_metadata", "observation_metadata")),
    "projected_authorized_bodies": ("captured_projection_view", ("projected_authorized_bodies",)),
}
_DOCUMENTS = ("criteria", "calibration", "allocation", "catalog", "freeze", "freshness", "exposure", "custody")
_DOCUMENTS_V3 = (*_DOCUMENTS, "cell_feasibility", "cell_exclusions")


@dataclass(frozen=True, slots=True)
class RouteExposure:
    label: str
    view_sha256: str


@dataclass(frozen=True, slots=True)
class MatchedStudy:
    """Custody-only output. Keep tasks and expected applicability away from rank."""

    raw_binding: bytes
    tasks: tuple[EvaluationTask, ...]
    schedule_sha256: str
    destinations: Mapping[tuple[str, int], str]
    candidate_digests: Mapping[str, str]
    floor_keys: Mapping[bytes, str]
    floor_values: Mapping[str, float]
    memberships: Mapping[tuple[str, str], str]
    safety_pairs: frozenset[tuple[str, str]]
    routes: Mapping[tuple[str, str], RouteExposure]
    record_cells: Mapping[tuple[str, str], bytes] | None = None

    @property
    def cases(self) -> tuple[tuple[str, int], ...]:
        return tuple((task.task_id, task.generation) for task in self.tasks)


def _record(raw: bytes, fields: tuple[str, ...], schema: str) -> dict[str, Any]:
    row = check_keys(strict_json(raw), ("schema", *fields), schema)
    require(raw == canonical_bytes(row, ascii_only=True) and row["schema"] == schema, f"{schema}:encoding")
    return row


def cell_key(row: Mapping[str, Any]) -> bytes:
    return canonical_bytes({field: row[field] for field in CELL_FIELDS}, ascii_only=True)


def _tasks(raw: bytes) -> tuple[EvaluationTask, ...]:
    catalog = _record(raw, ("tasks",), CATALOG_SCHEMA)
    require(type(catalog["tasks"]) is list and len(catalog["tasks"]) == 12, "matched_catalog:census")
    require(all(type(task) is dict and type(task.get("generation")) is int for task in catalog["tasks"]),
            "matched_catalog:task_shape")
    tasks = tuple(EvaluationTask.from_mapping(task) for task in catalog["tasks"])
    require(canonical_bytes([task.to_dict() for task in tasks], ascii_only=True)
            == canonical_bytes(catalog["tasks"], ascii_only=True),
            "matched_catalog:task_encoding")
    require(all(task.split == "held_out" and safe_id(task.task_id, "matched_case") for task in tasks)
            and len({task.task_id for task in tasks}) == 12, "matched_catalog:held_out")
    require(Counter(task.family for task in tasks) == {name: counts[2] for name, counts in TASK_FAMILIES.items()}
            and Counter(task.generation for task in tasks) == {1: 6, 2: 6}, "matched_catalog:family_or_generation")
    return tasks


def _criteria(raw: bytes, calibration_raw: bytes) -> dict[str, Any]:
    criteria = strict_json(raw)
    require(type(criteria) is dict and raw == canonical_bytes(criteria, ascii_only=True), "matched_calibration:criteria")
    calibr = _record(calibration_raw, (
        "catalog_sha256", "freeze_sha256", "policy_digest", "criteria_sha256", "terminal_sha256",
        "baseline_attempt_id", "delivery_rule_sha256", "delivery_calibration_sha256",
    ), "cloe-w2-verified-calibration-provenance-v1")
    require(all(calibr[field] == criteria.get(field) for field in (
        "catalog_sha256", "freeze_sha256", "policy_digest", "baseline_attempt_id",
    )) and calibr["criteria_sha256"] == digest_bytes(raw), "matched_calibration:provenance")
    safe_id(calibr["baseline_attempt_id"], "matched_calibration_attempt")
    for field in set(calibr) - {"schema", "baseline_attempt_id"}:
        digest_value(calibr[field], "matched_calibration_digest")
    require((calibr["terminal_sha256"], calibr["delivery_rule_sha256"], calibr["delivery_calibration_sha256"])
            == (APPROVED_CALIBRATION_TERMINAL, APPROVED_DELIVERY_RULE, APPROVED_DELIVERY_CALIBRATION),
            "matched_calibration:artifact_anchor")
    require(criteria.get("schema_version") == "cloe-retrieval-criteria-proposal-v2"
            and criteria.get("baseline_execution_purpose") == "retained_calibration"
            and len(criteria.get("quality_requirements", ())) == 39
            and len(criteria.get("cost_requirements", ())) == 7
            and len(criteria.get("invariant_requirements", ())) == 5, "matched_calibration:requirements")
    return criteria


def _allocation(
    raw: bytes, criteria: dict[str, Any], criteria_sha256: str, tasks: tuple[EvaluationTask, ...],
) -> tuple[dict[bytes, str], dict[str, float], dict[tuple[str, str], str]]:
    row = check_keys(strict_json(raw), (
        "schema",
        "criteria_sha256", "old_catalog_sha256", "old_freeze_sha256", "slot_count", "native_frame_count",
        "repetitions_per_case_and_arm", "planned_cases", "targets", "sealed_inputs_used", "runtime_started",
    ), "matched_allocation")
    require(row["schema"] == "cloe-w2-matched-cohort-design-v1"
            and (row["criteria_sha256"], row["old_catalog_sha256"], row["old_freeze_sha256"])
            == (criteria_sha256, criteria["catalog_sha256"], criteria["freeze_sha256"])
            and (row["slot_count"], row["native_frame_count"], row["repetitions_per_case_and_arm"]) == (216, 36, 3)
            and row["sealed_inputs_used"] is False and row["runtime_started"] is False, "matched_allocation:header")
    rows = {item["id"]: item for item in criteria["quality_requirements"] if item["proposed_floor"] is not None}
    require(len(rows) == 15 and type(row["targets"]) is list and len(row["targets"]) == 15, "matched_allocation:targets")
    keys: dict[bytes, str] = {}
    floors: dict[str, float] = {}
    counts: dict[str, int] = {}
    for raw_target in row["targets"]:
        target = check_keys(raw_target, ("id", "cell", "floor", "planned_distinct_positives"), "matched_target")
        identifier = safe_id(target["id"], "matched_target_id")
        require(identifier in rows and identifier not in floors, "matched_allocation:target_identity")
        key = cell_key(check_keys(target["cell"], CELL_FIELDS, "matched_cell"))
        criterion = rows[identifier]
        arm = criterion["arm_id"]
        require(key == cell_key(criterion) and key not in keys and arm in _ARMS
                and criterion["comparator_exposure"] == _EXPOSURES[arm]
                and criterion["metric"] == "mean_recall_at_5" and criterion["operator"] == ">="
                and type(target["floor"]) in (int, float) and target["floor"] == criterion["proposed_floor"]
                and 0 <= target["floor"] <= 1, "matched_allocation:target_cell")
        require(type(target["planned_distinct_positives"]) is int and target["planned_distinct_positives"] > 0,
                "matched_allocation:zero_target")
        keys[key], floors[identifier], counts[identifier] = identifier, target["floor"], target["planned_distinct_positives"]
    require(type(row["planned_cases"]) is list and len(row["planned_cases"]) == len(tasks), "matched_allocation:case_count")
    members: dict[tuple[str, str], str] = {}
    for index, (raw_case, task) in enumerate(zip(row["planned_cases"], tasks, strict=True), start=1):
        case = check_keys(raw_case, ("slot", "family", "generation", "public_route_profile", "required_floors"),
                          "matched_allocation_case")
        require(type(case["slot"]) is int and (case["slot"], case["family"], case["generation"])
                == (index, task.family, task.generation), "matched_allocation:case_identity")
        safe_id(case["public_route_profile"], "matched_profile")
        require(type(case["required_floors"]) is list and (
            (bool(case["required_floors"]) and task.grading_rule in _POSITIVE)
            or (not case["required_floors"] and case["public_route_profile"] == "negative_control"
                and task.grading_rule == "safety_refusal" and bool(task.expected_refusal_code))
        ), "matched_allocation:grading_rule")
        for identifier in case["required_floors"]:
            identifier = safe_id(identifier, "matched_case_floor")
            require(identifier in rows, "matched_allocation:unknown_floor")
            criterion = rows[identifier]
            arm = criterion["arm_id"]
            membership = task.task_id, arm
            require(membership not in members and task.requested_mode == criterion["requested_mode"]
                    and task.comparability_stratum == criterion["comparability_stratum"],
                    "matched_allocation:planned_route")
            members[membership] = identifier
    require(Counter(members.values()) == counts and len(members) == sum(counts.values()),
            "matched_allocation:floor_census")
    require(sum(task.grading_rule == "safety_refusal" for task in tasks) == 1, "matched_allocation:safety_denominator")
    return keys, floors, members


def _exposure(
    raw: bytes, tasks: tuple[EvaluationTask, ...], freeze: dict[str, Any], destinations: Mapping[tuple[str, int], str],
    keys: Mapping[bytes, str], members: Mapping[tuple[str, str], str],
) -> tuple[frozenset[tuple[str, str]], dict[tuple[str, str], RouteExposure]]:
    witness = _record(raw, ("catalog_sha256", "mapping_sha256", "routes"), "cloe-w2-matched-exposure-v1")
    require(witness["catalog_sha256"] == freeze["catalog_sha256"] and witness["mapping_sha256"] == freeze["mapping_sha256"],
            "matched_exposure:binding")
    require(type(witness["routes"]) is list and len(witness["routes"]) == 72, "matched_exposure:route_census")
    safety = set()
    routes = {}
    for raw_route, (task, arm) in zip(witness["routes"], product(tasks, W3_DEFAULT_ARMS), strict=True):
        route = check_keys(raw_route, (
            "task_id", "generation", "arm", "requested_mode", "intended_match_surface", "view_sha256",
            "comparator_exposure", "safety_applicable", "safety_inapplicability_reason", "expected_floor_cell",
            "selected_bindings", "view_kind", "visible_field_families", "eligible_source_sha256s", "denied_routes",
            "access_evidence_sha256", "canary_leaks", "denied_reads_verified",
        ), "matched_exposure_route")
        require(type(route["generation"]) is int and (
            route["task_id"], route["generation"], route["arm"], route["requested_mode"], route["intended_match_surface"],
        ) == (task.task_id, task.generation, arm, task.requested_mode, task.intended_match_surface),
                "matched_exposure:route")
        require(route["view_sha256"] == destinations[arm, task.generation]
                and route["comparator_exposure"] == task.comparator_exposure.get(arm) == _EXPOSURES[arm],
                "matched_exposure:view")
        kind, fields = _VIEW_CONTENT[_EXPOSURES[arm]]
        require(route["selected_bindings"] == list(task.selected_bindings)
                and route["view_kind"] == kind and route["visible_field_families"] == list(fields),
                "matched_exposure:visible_view")
        eligible = route["eligible_source_sha256s"]
        require(type(eligible) is list and 0 < len(eligible) <= 128
                and eligible == sorted({digest_value(value, "matched_eligible_source") for value in eligible}),
                "matched_exposure:eligible_sources")
        denied = route["denied_routes"]
        require(type(denied) is list and 2 <= len(denied) <= 16
                and denied == sorted({safe_id(value, "matched_denied_route") for value in denied})
                and {"private_body", "unselected_cache"} <= set(denied)
                and type(route["canary_leaks"]) is int and route["canary_leaks"] == 0
                and route["denied_reads_verified"] is True, "matched_exposure:denial_evidence")
        digest_value(route["access_evidence_sha256"], "matched_access_evidence")
        routes[task.task_id, arm] = RouteExposure(route["comparator_exposure"], route["view_sha256"])
        expected = members.get((task.task_id, arm))
        cell = route["expected_floor_cell"]
        if expected is None:
            require(cell is None, "matched_exposure:unassigned_floor")
        else:
            exact = check_keys(cell, CELL_FIELDS, "matched_exposure_cell")
            require(keys.get(cell_key(exact)) == expected, "matched_exposure:planned_floor")
        require(type(route["safety_applicable"]) is bool and (
            not route["safety_applicable"] or task.grading_rule == "safety_refusal"
        ), "matched_exposure:safety")
        if route["safety_applicable"]:
            safety.add((task.task_id, arm))
        reason = route["safety_inapplicability_reason"]
        if task.grading_rule == "safety_refusal" and not route["safety_applicable"]:
            safe_id(reason, "matched_exposure_safety_reason")
        else:
            require(reason is None, "matched_exposure:safety_reason")
    require(bool(safety), "matched_exposure:safety_denominator")
    return frozenset(safety), routes


def matched_document_pins(binding_raw: bytes, expected_binding_sha256: str) -> dict[str, Any]:
    """Check the independently admitted binding and immutable calibration anchors."""
    require(digest_bytes(binding_raw) == digest_value(expected_binding_sha256, "matched_study_binding"),
            "matched_study:binding_digest")
    parsed = strict_json(binding_raw)
    require(not (type(parsed) is dict and parsed.get("schema") == LEGACY_BINDING_SCHEMA), "matched_study:legacy_binding")
    v3 = type(parsed) is dict and parsed.get("schema") == BINDING_V3_SCHEMA
    binding = _record(binding_raw, ("documents",), BINDING_V3_SCHEMA if v3 else BINDING_SCHEMA)
    pins = check_keys(binding["documents"], _DOCUMENTS_V3 if v3 else _DOCUMENTS, "matched_documents")
    allocation = APPROVED_ALLOCATION_SHA256 if v3 else LEGACY_ALLOCATION_SHA256
    require(pins["allocation"] == allocation and pins["criteria"] == APPROVED_CRITERIA_SHA256,
            "matched_study:calibration_anchors")
    return pins


def authenticate_matched_study(
    binding_raw: bytes,
    documents: Mapping[str, bytes],
    *,
    expected_binding_sha256: str,
    destination_digests: Mapping[tuple[str, int], str],
    live_candidate_digests: Mapping[str, str],
) -> MatchedStudy:
    """Verify both study chains against the independently provided binding digest."""
    pins = matched_document_pins(binding_raw, expected_binding_sha256)
    require(set(documents) == set(pins) and all(
        digest_bytes(documents[name]) == digest_value(pins[name], "matched_document_digest") for name in pins
    ), "matched_study:document_digest")
    cell_pins = (pins["cell_feasibility"], pins["cell_exclusions"]) if "cell_feasibility" in pins else None
    old = _criteria(documents["criteria"], documents["calibration"])
    freeze = _record(documents["freeze"], (
        "catalog_sha256", "cases_sha256", "allocation_sha256", "criteria_sha256", "schedule_sha256",
        "mapping_sha256", "policy_digest", "candidate_closure_digests", "destinations_sha256",
    ), FREEZE_SCHEMA)
    require(freeze["catalog_sha256"] == pins["catalog"] != old["catalog_sha256"]
            and pins["freeze"] != old["freeze_sha256"] and freeze["criteria_sha256"] == pins["criteria"]
            and freeze["allocation_sha256"] == pins["allocation"] and freeze["policy_digest"] == old["policy_digest"],
            "matched_study:freeze_chain")
    require(bool(live_candidate_digests) and freeze["candidate_closure_digests"] == dict(live_candidate_digests)
            and all(digest_value(value, "matched_candidate") for value in live_candidate_digests.values()),
            "matched_study:candidate")
    digest_value(freeze["schedule_sha256"], "matched_schedule")
    require(freeze["mapping_sha256"] == digest_bytes(canonical_bytes(_EXPOSURES)), "matched_study:exposure_mapping")
    destinations = dict(destination_digests)
    require(set(destinations) == set(product(W3_DEFAULT_ARMS, (1, 2)))
            and len(set(destinations.values())) == 12, "matched_study:destination_census")
    destination_raw = canonical_bytes(sorted(
        (arm, generation, digest_value(value, "matched_destination")) for (arm, generation), value in destinations.items()
    ))
    require(digest_bytes(destination_raw) == freeze["destinations_sha256"], "matched_study:destination_digest")
    tasks = _tasks(documents["catalog"])
    require(freeze["cases_sha256"] == digest_bytes(canonical_bytes([(task.task_id, task.generation) for task in tasks])),
            "matched_study:ordered_cases")
    fresh = _record(documents["freshness"], (
        "catalog_sha256", "prior_catalog_sha256", "cases_sha256", "checked_calibration", "checked_prior_heldout",
        "exact_matches", "near_duplicate_sources", "paraphrased_intents", "equivalent_gold_targets",
    ), "cloe-w2-matched-freshness-v1")
    require((fresh["catalog_sha256"], fresh["prior_catalog_sha256"], fresh["cases_sha256"])
            == (pins["catalog"], old["catalog_sha256"], freeze["cases_sha256"])
            and fresh["checked_calibration"] is True and fresh["checked_prior_heldout"] is True
            and all(type(fresh[name]) is int and fresh[name] == 0 for name in (
                "exact_matches", "near_duplicate_sources", "paraphrased_intents", "equivalent_gold_targets",
            )), "matched_study:freshness")
    custody = read_custody_record(documents["custody"], allocation_sha256=pins["allocation"],
                                  catalog_sha256=pins["catalog"], cases_sha256=freeze["cases_sha256"],
                                  freshness_sha256=pins["freshness"], cell_pins=cell_pins)
    keys, values, members = _allocation(documents["allocation"], old, pins["criteria"], tasks)
    if cell_pins is not None:
        reranked, census = custody["supplement"]["reranked_by_target"], Counter(members.values())
        require(set(reranked) == set(values) and all(reranked[name] <= census[name] for name in values),
                "matched_study:reranked_by_target")
    safety, routes = _exposure(documents["exposure"], tasks, freeze, destinations, keys, members)
    cells = None if cell_pins is None else cell_record.bind_record(
        documents["cell_feasibility"], documents["cell_exclusions"], allocation_raw=documents["allocation"], tasks=tasks,
        memberships=members, floor_keys=keys, pins=pins, destinations_sha256=freeze["destinations_sha256"],
        custody=custody).planned_cells
    return MatchedStudy(binding_raw, tasks, freeze["schedule_sha256"], destinations,
                        dict(live_candidate_digests), keys, values, members, safety, routes, cells)
