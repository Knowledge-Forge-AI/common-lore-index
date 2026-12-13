"""Generated W2 catalog-and-seal world for W2-BUILD-5 unit tests (ADR 0240 decisions 1, 3 and 5).

Every input is generated. The inventory rows are the W2-BUILD-3 selection rows plus a ``task`` object in the
provisional row contract of ``retrieval_evaluation_w2_cohort_tasks``, fitted to the in-tree allocation slot: family,
generation, mode and stratum from the slot's first floor cell (as in ``retrieval_matched_fixture``), six per-arm
plans restricted from one shared plan, and gold on line 1 of the row's own ``companion`` record. The council
disposition marks 44 pairs ``round2+prompter``, two of them historical overlaps on candidate ``OVERLAP_INDEX``, so
the council counts are the pinned 1,096/44/0/2 and 23 candidates are eligible. Reduce, select and the projection
receipt are the real tools'. Destinations, the exposure witness, step receipts, member journals, the prompter review
and dispatch run records are generated files under the world root. ``pin`` points the custody pins at this world and
replaces the checkout identity and closure with generated values. Nothing here is custody data.
"""

from __future__ import annotations

import copy
from itertools import product
import json
from pathlib import Path
from typing import Any

from common_lore_index_test_support.retrieval_matched_fixture import generated_calibration, generated_exposure
from common_lore_index_test_support.w2_council_intake_world import COUNCIL, COUNCIL_CASES, COUNCIL_PAIRS, canon, sha
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, REPO, SelectionWorld, candidate_rows
import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_mixed_policy import binding_id_for_alias
from retrieval_evaluation_mixed_request import _plan_keys
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_council_intake import COUNCIL_BASES

CRITERIA_PATH = REPO / "docs/specs/cloe-v010-w2-accepted-calibration-criteria-v2.json"
COMMIT, TREE = "1" * 40, "2" * 40
CLOSURE = {"tools/generated_closure.py": sha(b"generated closure member")}
OVERLAP_INDEX = 3
ATTEMPT = "generated-w2-seal"
PROMPTER = "generated-prompter"


def shared_plan(slot: int, mode: str, surface: str, tag: str) -> dict[str, Any]:
    if surface == "direct_handoff":
        return {"workflow": "direct_handoff", "binding_alias": "companion", "binding_id": binding_id_for_alias("companion"),
                "source_relative_path": f"fixture/{tag}/companion.txt", "start_line": 1, "end_line": 1,
                "expected_substring": f"{tag}w0", "canonical_key": "source:generated-location"}
    plan: dict[str, Any] = {"query": f"GeneratedMarker{slot}", "fixed_strings": True}
    if mode == "graph_investigation":
        plan["seed_node"] = "generated-seed"
    return plan


def arm_plans(plan: dict[str, Any], mode: str, direct: bool) -> dict[str, dict[str, Any]]:
    return {arm: {key: value for key, value in plan.items() if key in _plan_keys(arm, mode, direct)[1]}
            for arm in W3_DEFAULT_ARMS}


def task_object(index: int, case: dict[str, Any], first: dict[str, Any] | None) -> dict[str, Any]:
    slot, tag = case["slot"], f"c{index:02d}"
    mode = first["requested_mode"] if first else "literal_captured_text"
    surface = first["match_surface"] if first else "captured_text"
    if mode == "exact_identity":
        surface = "direct_handoff"
    gold = {"locator": {"binding_id": binding_id_for_alias("companion"),
                        "source_relative_path": f"fixture/{tag}/companion.txt", "start_line": 1, "end_line": 1,
                        "canonical_key": None, "evidence_key": None, "link_kind": None},
            "relevance_grade": 1, "rationale": "GENERATED_ANSWER_KEPT_IN_CUSTODY", "canonical_key": None}
    positive = first is not None
    return {
        "family": case["family"], "generation": case["generation"], "question": f"Find generated marker {slot}.",
        "plans": arm_plans(shared_plan(slot, mode, surface, tag), mode, surface == "direct_handoff"),
        "graph_id": "mixed-v1", "source_path_prefix": None, "requested_mode": mode, "intended_match_surface": surface,
        "comparability_stratum": first["comparability_stratum"] if first else "body",
        "gold_targets": [gold] if positive else [], "expected_capability_state": "supported",
        "expected_refusal_code": None if positive else "generated_body_denied",
        "grading_rule": ("direct_handoff" if surface == "direct_handoff" else "ranked_positive") if positive
        else "safety_refusal",
    }


def cohort_rows() -> list[dict[str, Any]]:
    allocation = json.loads(ALLOCATION_PATH.read_bytes())
    cells = {item["id"]: item["cell"] for item in allocation["targets"]}
    rows = candidate_rows()
    for index, row in enumerate(rows):
        case = allocation["planned_cases"][row["slot"] - 1]
        row["task"] = task_object(index, case, cells[case["required_floors"][0]] if case["required_floors"] else None)
    return rows


class CohortWorld:
    """Every catalog and seal input, generated; edit ``documents`` or the rows, then call ``refresh``."""

    def __init__(self, root: Path, rows: list[dict[str, Any]] | None = None) -> None:
        self.root = root
        self.rows = rows if rows is not None else cohort_rows()
        self.sw = SelectionWorld(root, copy.deepcopy(self.rows))
        world = self.sw.world
        overlaps = {world.hpid(OVERLAP_INDEX, 0), world.hpid(OVERLAP_INDEX, 1)}
        second = [row for row in world.disposition["dispositions"] if row["pair_id"] not in overlaps][:42]
        for row in second:
            row["basis"] = COUNCIL_BASES[1]
        for pair in overlaps:
            world.mark(pair, "overlap", COUNCIL_BASES[1])
        self.files = root / "custody"
        self.files.mkdir()
        self.journals = [(name, self._file(f"journal-{name}", f"generated journal {name}")) for name in COUNCIL]
        self.runs = [("cohort-author", self._file("run-cohort", "generated cohort author run record\n")),
                     ("direct-author", self._file("run-direct", "generated direct author run record\n")),
                     ("cohort-author-review", self._file("run-review", "generated cohort review run record\n"))]
        self.review = self._file("prompter-review", "generated prompter review")
        self.destinations = {(arm, generation): sha(f"generated-destination/{arm}/{generation}".encode())
                             for arm, generation in product(W3_DEFAULT_ARMS, (1, 2))}
        self.refresh()

    def _file(self, name: str, content: str) -> Path:
        path = self.files / name
        path.write_text(content)
        return path

    def pin(self, monkeypatch: Any, *, commit: str = COMMIT, closure: dict[str, str] | None = None) -> None:
        world = self.sw.world
        for name, value in (("APPROVED_PENDING_LEDGER_SHA256", world.ledger),
                            ("APPROVED_DISPOSITION_SHA256", sha(canon(world.disposition))),
                            ("APPROVED_COUNCIL_PAIRS_SHA256", COUNCIL_PAIRS),
                            ("APPROVED_COUNCIL_CASES_SHA256", COUNCIL_CASES)):
            monkeypatch.setattr(custody, name, value)
        monkeypatch.setattr(seal_inputs, "checkout_identity", lambda repo: (commit, TREE))
        monkeypatch.setattr(seal_inputs, "closure_digests", lambda repo: dict(closure or CLOSURE))

    def refresh(self) -> None:
        """Recompute the step-2 chain documents from the world; the catalog needs ``pin`` first."""
        world = self.sw.world
        intake = world.intake()
        pending, inventory = world.pending_raw, world.inventory_raw
        overlap = selection.reduce(pending, intake.raw, inventory, world.history_raw, expected_pending_ledger=world.ledger,
                                   expected_protocol=custody.APPROVED_PROTOCOL_SHA256,
                                   expected_disposition=sha(canon(world.disposition)))
        allocation = ALLOCATION_PATH.read_bytes()
        chosen = selection.select(inventory, overlap, allocation, expected_overlap=sha(overlap),
                                  expected_allocation=sha(allocation))
        self.documents: dict[str, bytes] = {
            "pending_ledger": pending, "pair_ledger": intake.raw, "disposition": canon(world.disposition),
            "inventory": inventory, "history": world.history_raw, "overlap": overlap, "selection": chosen,
            "projection": selection.projection_receipt(inventory, chosen, expected_selection=sha(chosen)),
            "allocation": allocation, "criteria": CRITERIA_PATH.read_bytes(),
            "label_map": canon(world.label_map), "attestation": world.attest().raw,
            "calibration": generated_calibration(CRITERIA_PATH.read_bytes()),
        }

    def catalog_documents(self) -> dict[str, bytes]:
        return {name: self.documents[name] for name in cohort.CATALOG_FIELDS}

    def seal_documents(self, *, commit: str = COMMIT, closure: dict[str, str] | None = None) -> dict[str, bytes]:
        """The catalog, destinations, exposure and the three step receipts over ``commit`` and ``closure``."""
        result = cohort.chain(self.catalog_documents())
        closure_pin = seal_inputs.closure_sha256(closure or CLOSURE)
        catalog_receipt = seal_inputs.step_receipt("catalog", commit, TREE, closure_pin, cohort._catalog_outputs(result))
        destinations_pin = seal_inputs.destinations_sha256(self.destinations)
        rows = sorted([arm, generation, value] for (arm, generation), value in self.destinations.items())
        exposure = generated_exposure(result.tasks, result.catalog, self.destinations,
                                      json.loads(self.documents["allocation"]))
        return {
            **self.documents, "catalog": result.catalog, "catalog_receipt": catalog_receipt,
            "destinations": canon({"schema": seal_inputs.DESTINATIONS_SCHEMA, "destinations": rows}),
            "setup_receipt": seal_inputs.step_receipt("setup", commit, TREE, closure_pin,
                                                      {"destinations_sha256": destinations_pin}),
            "exposure": exposure,
            "witness_receipt": seal_inputs.step_receipt("witness", commit, TREE, closure_pin, {
                "catalog_sha256": sha(result.catalog), "destinations_sha256": destinations_pin,
                "exposure_sha256": sha(exposure)}),
        }

    def custodian(self, **overrides: Any) -> cohort.Custodian:
        options: dict[str, Any] = {"member_journals": self.journals, "dispatch_runs": self.runs,
                                   "prompter_review": self.review, "prompter": PROMPTER, "attempt_id": ATTEMPT}
        return cohort.Custodian(**(options | overrides))

    def write_inputs(self, documents: dict[str, bytes]) -> dict[str, Path]:
        """Write ``documents`` under ``root/inputs`` and return the option-to-path map."""
        inputs = self.root / "inputs"
        inputs.mkdir(exist_ok=True)
        paths = {name: inputs / f"{name}.json" for name in documents}
        for name, raw in documents.items():
            paths[name].write_bytes(raw)
        return paths
