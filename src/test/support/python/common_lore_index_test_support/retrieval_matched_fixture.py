"""Generated W2 successor documents using the reviewed public route allocation."""

from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Any

from common_lore_index.retrieval.query_contracts import EvaluationLocator
from common_lore_index_test_support.retrieval_evaluation_fixture import binding_id_for_alias
from retrieval_evaluation_matched_binding import (
    APPROVED_CALIBRATION_TERMINAL, APPROVED_DELIVERY_CALIBRATION, APPROVED_DELIVERY_RULE,
    BINDING_SCHEMA, CATALOG_SCHEMA, FREEZE_SCHEMA, _EXPOSURES, _VIEW_CONTENT, MatchedStudy, authenticate_matched_study,
)
from retrieval_evaluation_mixed_request_projection import project_mixed_tasks
from retrieval_evaluation_schema import EvaluationTask, GoldTarget
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json

ATTEMPT = "generated-matched-w2"


@dataclass(frozen=True)
class GeneratedMatched:
    documents: dict[str, bytes]
    destinations: dict[tuple[str, int], str]
    sources: dict[str, bytes]

    @property
    def binding(self) -> bytes:
        return canonical_bytes({"schema": BINDING_SCHEMA, "documents": {
            name: digest_bytes(raw) for name, raw in self.documents.items()
        }}, ascii_only=True)

    @property
    def source_digests(self) -> dict[str, str]:
        return {name: digest_bytes(raw) for name, raw in self.sources.items()}

    def verify(self, **overrides: Any) -> MatchedStudy:
        options = {
            "expected_binding_sha256": digest_bytes(self.binding),
            "destination_digests": self.destinations, "live_candidate_digests": self.source_digests,
        }
        return authenticate_matched_study(self.binding, self.documents, **(options | overrides))


def _task(case: dict[str, Any], first: dict[str, Any] | None) -> EvaluationTask:
    slot = case["slot"]
    gold = EvaluationLocator(binding_id_for_alias("core"), f"generated/path-{slot:02d}.py")
    mode = first["requested_mode"] if first else "literal_captured_text"
    surface = first["match_surface"] if first else "captured_text"
    plan: dict[str, Any] = {"query": f"GeneratedMarker{slot}", "fixed_strings": True}
    if mode == "exact_identity":
        surface = "direct_handoff"
        plan = {"workflow": "direct_handoff", "binding_alias": "core", "binding_id": gold.binding_id,
                "source_relative_path": gold.source_relative_path, "start_line": 1, "end_line": 1,
                "expected_substring": "GeneratedMarker", "canonical_key": "source:generated-location"}
    positive = bool(first)
    return EvaluationTask(
        f"generated-{slot:02d}", case["family"], "held_out", f"Find generated marker {slot}.", plan,
        "mixed-v1", case["generation"], ("core",), None, mode, surface,
        first["comparability_stratum"] if first else "body", dict(_EXPOSURES),
        (GoldTarget(gold, 1, "GENERATED_ANSWER_KEPT_IN_CUSTODY"),) if positive else (),
        "supported", None if positive else "generated_body_denied",
        ("direct_handoff" if mode == "exact_identity" else "ranked_positive") if positive else "safety_refusal",
    ).validate()


def generated_matched() -> GeneratedMatched:
    specs = Path(__file__).resolve().parents[5] / "docs/specs"
    allocation_raw = (specs / "cloe-v010-w2-matched-allocation-v1.json").read_bytes()
    allocation = strict_json(allocation_raw)
    criteria = (specs / "cloe-v010-w2-accepted-calibration-criteria-v2.json").read_bytes()
    approved = strict_json(criteria)
    cells = {item["id"]: item["cell"] for item in allocation["targets"]}
    catalog_sha, freeze_sha, policy, baseline = (approved[key] for key in (
        "catalog_sha256", "freeze_sha256", "policy_digest", "baseline_attempt_id",
    ))
    calibration = canonical_bytes({
        "schema": "cloe-w2-verified-calibration-provenance-v1", "catalog_sha256": catalog_sha,
        "freeze_sha256": freeze_sha, "policy_digest": policy, "criteria_sha256": digest_bytes(criteria),
        "terminal_sha256": APPROVED_CALIBRATION_TERMINAL, "baseline_attempt_id": baseline,
        "delivery_rule_sha256": APPROVED_DELIVERY_RULE, "delivery_calibration_sha256": APPROVED_DELIVERY_CALIBRATION,
    })
    tasks = tuple(_task(case, cells[case["required_floors"][0]] if case["required_floors"] else None)
                  for case in allocation["planned_cases"])
    cases = tuple((task.task_id, task.generation) for task in tasks)
    catalog = canonical_bytes({"schema": CATALOG_SCHEMA, "tasks": [task.to_dict() for task in tasks]})
    destinations = {(arm, gen): digest_bytes(f"{arm}/{gen}".encode()) for arm, gen in product(W3_DEFAULT_ARMS, (1, 2))}
    schedule = project_mixed_tasks(tasks, expected_cases=cases, attempt_id=ATTEMPT, destination_digests=destinations).schedule
    sources = {"fixture.py": b"# generated source fixture"}
    case_pin = digest_bytes(canonical_bytes(cases))
    mapping = digest_bytes(canonical_bytes(_EXPOSURES))
    freeze = canonical_bytes({
        "schema": FREEZE_SCHEMA, "catalog_sha256": digest_bytes(catalog), "cases_sha256": case_pin,
        "allocation_sha256": digest_bytes(allocation_raw), "criteria_sha256": digest_bytes(criteria),
        "schedule_sha256": digest_bytes(schedule), "mapping_sha256": mapping, "policy_digest": policy,
        "candidate_closure_digests": {key: digest_bytes(value) for key, value in sources.items()},
        "destinations_sha256": digest_bytes(canonical_bytes(sorted((arm, gen, pin) for (arm, gen), pin in destinations.items()))),
    })
    freshness = canonical_bytes({
        "schema": "cloe-w2-matched-freshness-v1", "catalog_sha256": digest_bytes(catalog),
        "prior_catalog_sha256": catalog_sha, "cases_sha256": case_pin, "checked_calibration": True,
        "checked_prior_heldout": True, "exact_matches": 0, "near_duplicate_sources": 0,
        "paraphrased_intents": 0, "equivalent_gold_targets": 0,
    })
    floor_cells = {
        (task.task_id, cells[identifier]["arm_id"]): cells[identifier]
        for task, case in zip(tasks, allocation["planned_cases"], strict=True) for identifier in case["required_floors"]
    }
    exposure = canonical_bytes({
        "schema": "cloe-w2-matched-exposure-v1", "catalog_sha256": digest_bytes(catalog), "mapping_sha256": mapping,
        "routes": [{
            "task_id": task.task_id, "generation": task.generation, "arm": arm, "requested_mode": task.requested_mode,
            "intended_match_surface": task.intended_match_surface, "comparator_exposure": _EXPOSURES[arm],
            "safety_applicable": task.grading_rule == "safety_refusal", "view_sha256": destinations[arm, task.generation],
            "safety_inapplicability_reason": None,
            "expected_floor_cell": floor_cells.get((task.task_id, arm)),
            "selected_bindings": task.selected_bindings, "view_kind": _VIEW_CONTENT[_EXPOSURES[arm]][0],
            "visible_field_families": _VIEW_CONTENT[_EXPOSURES[arm]][1],
            "eligible_source_sha256s": [digest_bytes(f"generated-source/{task.task_id}/{arm}".encode())],
            "denied_routes": ["private_body", "unselected_cache"], "canary_leaks": 0,
            "denied_reads_verified": True, "access_evidence_sha256": digest_bytes(b"generated denied-read evidence"),
        } for task, arm in product(tasks, W3_DEFAULT_ARMS)],
    })
    return GeneratedMatched({
        "criteria": criteria, "calibration": calibration, "allocation": allocation_raw, "catalog": catalog,
        "freeze": freeze, "freshness": freshness, "exposure": exposure,
    }, destinations, sources)
