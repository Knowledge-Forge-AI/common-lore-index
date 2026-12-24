"""Generated W2 successor documents using the reviewed public route allocation.

``generated_matched`` is binding v2 (eight documents, custody record v1) over allocation v1, as attempt 1 pinned it.
``generated_matched_v3`` is binding v3 (W2-RERUN-4): the same documents over allocation v2 (ADR 0243) plus a generated
feasible cell feasibility record and the canonical empty exclusions, with custody record v3 (W2-SUPP-4). Its ``pins``
are the custody pins a real study sets at P1 and P2; ``pinned()`` applies them for a block and ``verify`` runs inside
it. Record v1 is generated at the ``BASE_*`` pins, as attempt 1 sealed it.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path
from typing import Any

from common_lore_index.retrieval.query_contracts import EvaluationLocator
from common_lore_index_test_support.retrieval_evaluation_fixture import binding_id_for_alias
from retrieval_evaluation_matched_binding import (
    APPROVED_CALIBRATION_TERMINAL, APPROVED_DELIVERY_CALIBRATION, APPROVED_DELIVERY_RULE,
    BINDING_SCHEMA, BINDING_V3_SCHEMA, CATALOG_SCHEMA, FREEZE_SCHEMA, _EXPOSURES, _VIEW_CONTENT, MatchedStudy, authenticate_matched_study,
)
import retrieval_evaluation_matched_custody as custody_module
from retrieval_evaluation_matched_custody import (
    APPROVED_PROTOCOL_SHA256, BASE_COUNCIL_CASES_SHA256, BASE_COUNCIL_PAIRS_SHA256, BASE_DISPOSITION_SHA256,
    BASE_PENDING_LEDGER_SHA256, CUSTODY_SCHEMA, CUSTODY_V3_SCHEMA, SCREEN_PARAMETERS,
)
from retrieval_evaluation_matched_custody_supplement import SUPPLEMENT_AUTHOR_ROLES
from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, LEGACY_ALLOCATION_PATH
from retrieval_evaluation_mixed_request_projection import project_mixed_tasks
from retrieval_evaluation_schema import EvaluationTask, GoldTarget
from retrieval_evaluation_w2_cohort_rows import SAFETY_ARMS
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json

ATTEMPT = "generated-matched-w2"


@dataclass(frozen=True)
class GeneratedMatched:
    documents: dict[str, bytes]
    destinations: dict[tuple[str, int], str]
    sources: dict[str, bytes]
    pins: dict[str, Any] = field(default_factory=dict)

    @contextmanager
    def pinned(self) -> Iterator[None]:
        """Set ``pins`` on the custody module for the block, then restore the shipped values."""
        saved = {name: getattr(custody_module, name) for name in self.pins}
        try:
            for name, value in self.pins.items():
                setattr(custody_module, name, value)
            yield
        finally:
            for name, value in saved.items():
                setattr(custody_module, name, value)

    @property
    def binding(self) -> bytes:
        schema = BINDING_V3_SCHEMA if "cell_feasibility" in self.documents else BINDING_SCHEMA
        return canonical_bytes({"schema": schema, "documents": {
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
        with self.pinned():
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


def generated_custody(
    *, allocation_sha256: str, catalog_sha256: str, cases_sha256: str, freshness_sha256: str,
    cells: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """A custody record v1 (v3 with ``cells``, which then holds every v3 section) with the spec's public pins and
    counts and generated digests everywhere else; v1 is at the ``BASE_*`` pins, v3 at the live ``APPROVED_*`` ones."""
    def generated(name: str) -> str:
        return digest_bytes(f"generated {name}".encode())

    members = {f"generated-member-{index}": {"model_effort": f"generated-model-{index} high",
                                             "journal_sha256": generated(f"journal {index}")} for index in (1, 2, 3)}
    parties = [
        *({"role": "council_member", "kind": "model_provider", "identifier": name} for name in members),
        {"role": "prompter", "kind": "custodian", "identifier": "generated-prompter"},
        {"role": "cohort-author", "kind": "dispatch_run", "identifier": generated("cohort author run")},
        {"role": "direct-author", "kind": "dispatch_run", "identifier": generated("direct author run")},
        {"role": "cohort-author-review", "kind": "dispatch_run", "identifier": generated("cohort review run")},
        *({"role": role, "kind": "dispatch_run", "identifier": generated(f"{role} run")}
          for role in (SUPPLEMENT_AUTHOR_ROLES if cells else ())),
    ]
    v3 = cells is not None
    return {
        "schema": CUSTODY_V3_SCHEMA if v3 else CUSTODY_SCHEMA, **(cells or {}),
        "construction": {
            "protocol_sha256": APPROVED_PROTOCOL_SHA256, "allocation_sha256": allocation_sha256,
            "pending_ledger_sha256": custody_module.APPROVED_PENDING_LEDGER_SHA256 if v3 else BASE_PENDING_LEDGER_SHA256,
            "council_disposition_sha256": custody_module.APPROVED_DISPOSITION_SHA256 if v3 else BASE_DISPOSITION_SHA256,
            **{field: generated(field) for field in (
                "inventory_sha256", "history_sha256", "label_map_sha256", "source_attestation_sha256",
                "pair_ledger_sha256", "overlap_receipt_sha256", "selection_sha256", "source_projection_sha256",
            )},
            "census": {"candidates": 24, "historical": 36, "historical_pairs": 864, "internal_pairs": 276,
                       "pairs": 1140, "eligible": 23, "selected": 12},
        },
        "screen": {
            "parameters": SCREEN_PARAMETERS, "screen_inputs_sha256": generated("screen inputs"),
            "tool_sha256s": {name: generated(f"{name} tool") for name in (
                "source_attestation", "council_intake", "selection",
            )},
            "body_measured": 825, "identity_screened": 88, "no_source_records": 227,
            "procedure": "council_exhaustive", "audit": None,
        },
        "council": {
            "members": members, "settle_confidence": 0.95, "referral_threshold": 0.05, "round1_settled": 1096,
            "round2_settled": 44, "referred": 0, "overlap_pairs": 2,
            "council_pairs_sha256": BASE_COUNCIL_PAIRS_SHA256, "council_cases_sha256": BASE_COUNCIL_CASES_SHA256,
            "prompter_review_sha256": generated("prompter review"),
        },
        "case_exposure": {
            "parties": sorted(({**party, "tunes_retrieval": False} for party in parties),
                              key=lambda party: canonical_bytes(party, ascii_only=True)),
            "implementation_dispatch_access": False, "closed_at": "seal",
        },
        "cohort": {"catalog_sha256": catalog_sha256, "cases_sha256": cases_sha256,
                   "freshness_sha256": freshness_sha256},
    }


def generated_calibration(criteria: bytes) -> bytes:
    """The calibration provenance document for the in-tree criteria with the pinned calibration anchors."""
    approved = strict_json(criteria)
    return canonical_bytes({
        "schema": "cloe-w2-verified-calibration-provenance-v1", "catalog_sha256": approved["catalog_sha256"],
        "freeze_sha256": approved["freeze_sha256"], "policy_digest": approved["policy_digest"],
        "criteria_sha256": digest_bytes(criteria), "terminal_sha256": APPROVED_CALIBRATION_TERMINAL,
        "baseline_attempt_id": approved["baseline_attempt_id"], "delivery_rule_sha256": APPROVED_DELIVERY_RULE,
        "delivery_calibration_sha256": APPROVED_DELIVERY_CALIBRATION,
    })


def generated_exposure(
    tasks: tuple[EvaluationTask, ...], catalog: bytes, destinations: dict[tuple[str, int], str],
    allocation: dict[str, Any],
) -> bytes:
    """A generated live-exposure witness over ``tasks`` with the allocation's planned floor cells.

    The negative-control case is safety-applicable on exactly its four ``SAFETY_ARMS`` routes; its two graph routes
    carry the witness's inapplicability reason (the W2-BUILD-5A constraint, applied by W2-BUILD-7).
    """
    cells = {item["id"]: item["cell"] for item in allocation["targets"]}
    mapping = digest_bytes(canonical_bytes(_EXPOSURES))
    floor_cells = {
        (task.task_id, cells[identifier]["arm_id"]): cells[identifier]
        for task, case in zip(tasks, allocation["planned_cases"], strict=True) for identifier in case["required_floors"]
    }
    return canonical_bytes({
        "schema": "cloe-w2-matched-exposure-v1", "catalog_sha256": digest_bytes(catalog), "mapping_sha256": mapping,
        "routes": [{
            "task_id": task.task_id, "generation": task.generation, "arm": arm, "requested_mode": task.requested_mode,
            "intended_match_surface": task.intended_match_surface, "comparator_exposure": _EXPOSURES[arm],
            "safety_applicable": task.grading_rule == "safety_refusal" and arm in SAFETY_ARMS,
            "view_sha256": destinations[arm, task.generation],
            "safety_inapplicability_reason": (
                "metadata_graph_route" if task.grading_rule == "safety_refusal" and arm not in SAFETY_ARMS else None),
            "expected_floor_cell": floor_cells.get((task.task_id, arm)),
            "selected_bindings": task.selected_bindings, "view_kind": _VIEW_CONTENT[_EXPOSURES[arm]][0],
            "visible_field_families": _VIEW_CONTENT[_EXPOSURES[arm]][1],
            "eligible_source_sha256s": [digest_bytes(f"generated-source/{task.task_id}/{arm}".encode())],
            "denied_routes": ["private_body", "unselected_cache"], "canary_leaks": 0,
            "denied_reads_verified": True, "access_evidence_sha256": digest_bytes(b"generated denied-read evidence"),
        } for task, arm in product(tasks, W3_DEFAULT_ARMS)],
    })


def generated_matched(allocation_path: Path = LEGACY_ALLOCATION_PATH) -> GeneratedMatched:
    specs = Path(__file__).resolve().parents[5] / "docs/specs"
    allocation_raw = allocation_path.read_bytes()
    allocation = strict_json(allocation_raw)
    criteria = (specs / "cloe-v010-w2-accepted-calibration-criteria-v2.json").read_bytes()
    approved = strict_json(criteria)
    cells = {item["id"]: item["cell"] for item in allocation["targets"]}
    catalog_sha, policy = approved["catalog_sha256"], approved["policy_digest"]
    calibration = generated_calibration(criteria)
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
    exposure = generated_exposure(tasks, catalog, destinations, allocation)
    custody = canonical_bytes(generated_custody(
        allocation_sha256=digest_bytes(allocation_raw), catalog_sha256=digest_bytes(catalog), cases_sha256=case_pin,
        freshness_sha256=digest_bytes(freshness),
    ), ascii_only=True)
    return GeneratedMatched({
        "criteria": criteria, "calibration": calibration, "allocation": allocation_raw, "catalog": catalog,
        "freeze": freeze, "freshness": freshness, "exposure": exposure, "custody": custody,
    }, destinations, sources)


def generated_matched_v3() -> GeneratedMatched:
    """Binding v3 over the same generated documents: a feasible record, the empty exclusions and custody v2."""
    base = generated_matched(ALLOCATION_PATH)
    documents = dict(base.documents)
    allocation = strict_json(documents["allocation"])
    freeze = strict_json(documents["freeze"])
    custody = strict_json(documents["custody"])
    catalog = strict_json(documents["catalog"])
    tasks = tuple(EvaluationTask.from_mapping(task) for task in catalog["tasks"])
    rows = cells_fixture.record_rows(tasks, allocation, [f"generated-candidate-{index:02d}" for index in range(12)])
    record = cells_fixture.record_bytes(rows, iteration=1, planned=cells_fixture.planned_census(allocation), digests={
        "selection_sha256": custody["construction"]["selection_sha256"], "catalog_sha256": freeze["catalog_sha256"],
        "destinations_sha256": freeze["destinations_sha256"], "exposure_sha256": digest_bytes(documents["exposure"]),
        "prior_exclusions_sha256": digest_bytes(EMPTY_EXCLUSIONS)})
    sections = cells_fixture.custody_cells(record, EMPTY_EXCLUSIONS, iterations=1,
                                           eligible=custody["construction"]["census"]["eligible"],
                                           counts=strict_json(record)["census"], prompter="generated-prompter")
    sections["supplement"] = cells_fixture.generated_supplement(
        list(custody["council"]["members"]), [target["id"] for target in allocation["targets"]])
    v3 = generated_custody(allocation_sha256=digest_bytes(documents["allocation"]),
                           catalog_sha256=freeze["catalog_sha256"], cases_sha256=freeze["cases_sha256"],
                           freshness_sha256=digest_bytes(documents["freshness"]), cells=sections)
    documents["custody"] = canonical_bytes(v3, ascii_only=True)
    return GeneratedMatched({**documents, "cell_feasibility": record, "cell_exclusions": EMPTY_EXCLUSIONS},
                            base.destinations, base.sources, cells_fixture.v3_pins(v3))
