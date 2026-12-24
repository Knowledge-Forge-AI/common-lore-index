"""Generated W2 catalog-and-seal world for W2-BUILD-5 unit tests (ADR 0240 decisions 1, 3 and 5).

Every input is generated. The inventory rows have the real 13-key row contract
(``retrieval_evaluation_w2_cohort_rows``, W2-BUILD-5A) and keep the W2-BUILD-3 source records, fitted to the in-tree
allocation v2 slot (ADR 0243): family, generation, route profile, mode and stratum from the slot (the first floor cell, as in
``retrieval_matched_fixture``); ``allocation_pinned`` arms copy their cells (a fallback as the cell's four disclosure
keys) and the other arms are author, safety or inapplicable proposals (the unpinned FTS arm on the current-literal
and direct rows carries the six-key ``author_proposal`` fallback its adapter discloses, W2-BUILD-12A); gold is on
line 1 of the row's own generation-1 ``companion`` record. Slot 11 carries the
``safety`` object, selects only the metadata-only ``feeds`` binding, gains a generation-1 ``feeds`` record and holds
no eligible record; slot 12 is the direct handoff in the shape W2-BUILD-5B read (native locator, shared identifier
token) and gains the eligible generation-1 ``core`` record, so 22 candidates still have screened bodies. The prompt, plan
and gold markers sit in the question, the
shared projection text and the gold evidence. The council
disposition marks 44 pairs ``round2+prompter``, two of them historical overlaps on candidate ``OVERLAP_INDEX``, so
the council counts are the pinned 1,096/44/0/2 and 23 candidates are eligible. Reduce, select and the projection
receipt are the real tools'. Destinations, the exposure witness, step receipts, member journals, the prompter review
and dispatch run records are generated files under the world root. W2-RERUN-4: the consumed exclusions are the
canonical empty document, ``seal_documents`` adds a generated feasible cell feasibility record over the chain's tasks
and selection, and the custodian supplies generated prior-attempt files and design-dispatch run records. ``pin``
points the custody pins (the screen-inputs pin included, W2-SUPP-1) at this world and replaces the checkout identity
and closure with generated values. W2-SUPP-4: ``refresh`` also builds the generated supplement scenario
(``w2_seal_supplement_world``: base ledger and disposition, pairs index, supplement pairs, probe receipts and an
attempt-1 selection), the world disposition's ``pairs_sha256`` becomes the pairs-index digest, ``pin`` sets every
custody v3 pin and the generated body-screen census, and the custodian adds the supplement authors' run records, the
supplement journals and review, the hashed supplement files and attempt 2's three files. Nothing here is custody
data.
"""

from __future__ import annotations

import copy
from itertools import product
import json
from pathlib import Path
from typing import Any

from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
from common_lore_index_test_support import w2_seal_supplement_world as supplement_world
from common_lore_index_test_support.retrieval_matched_fixture import generated_calibration, generated_exposure
from common_lore_index_test_support.w2_council_intake_world import (
    COUNCIL,
    COUNCIL_CASES,
    canon,
    sha,
    words,
)
from common_lore_index_test_support.w2_selection_world import (
    ALLOCATION_PATH,
    REPO,
    SECRET_MARKERS,
    SelectionWorld,
    candidate_rows,
    source,
)
import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_matched_custody_supplement import SUPPLEMENT_AUTHOR_ROLES
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_cohort_rows as rows_contract
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_source_attestation as attestation
import retrieval_evaluation_w2_supplement_compose as compose
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_council_intake import COUNCIL_BASES

CRITERIA_PATH = REPO / "docs/specs/cloe-v010-w2-accepted-calibration-criteria-v2.json"
COMMIT, TREE = "1" * 40, "2" * 40
CLOSURE = {"tools/generated_closure.py": sha(b"generated closure member")}
OVERLAP_INDEX = 3
ATTEMPT = "generated-w2-seal"
PROMPTER = "generated-prompter"


REFUSAL_CLASS = "policy_forbidden_body_route"
REFUSAL = "retention_not_authorized"
NEGATIVE_BINDINGS = ["feeds"]


def _style(arm: str, mode: str, direct: bool) -> str:
    """A style the arm runs (``RUNNABLE_STYLES``, or ``DIRECT_STYLES`` on a direct row) for an unpinned arm."""
    if direct:
        return rows_contract.DIRECT_STYLES[arm]
    if arm == rows_contract.NATIVE:
        return "git_grep_fixed_strings"
    if arm in rows_contract.GRAPH_ARMS:
        return "navigation_search" if mode == "ranked_discovery" else "observation_substring_search"
    return "literal_captured_text"


def _proposal_fallback(arm: str, status: str, mode: str) -> dict[str, Any] | None:
    """The six-key proposal fallback an unpinned FTS arm discloses where its adapter falls back (W2-BUILD-12A).

    ``retrieval_evaluation_fts`` scans current-literal enumeration as captured text and runs an exact identity as
    a captured-text literal; a safety arm keeps no fallback, as in the real census.
    """
    reasons = {"current_literal_enumeration": "lexical_captured_text_literal_scan",
               "exact_identity": "lexical_fts_ranked_terms_for_identity"}
    if arm != rows_contract.FTS or status == "safety_control_proposal" or mode not in reasons:
        return None
    return {"allocation_defined": False, "caller_selected": True, "contract_status": "author_proposal",
            "from_mode": mode, "reason_code": reasons[mode], "to_mode": "literal_captured_text"}


def _arm(arm: str, cell: dict[str, Any] | None, status: str, mode: str, surface: str, query: str) -> dict[str, Any]:
    if cell is None:
        fallback = _proposal_fallback(arm, status, mode)
        return {"contract_status": status, "effective_mode": fallback["to_mode"] if fallback else mode,
                "fallback": fallback, "match_surface": surface, "query": query,
                "query_style": _style(arm, mode, surface == "direct_handoff"), "requested_mode": mode}
    # A pinned arm's fallback is exactly its cell's four-key disclosure, as in the real inventory (W2-BUILD-12A).
    fallback = None if cell["fallback"] is None else dict(cell["fallback"])
    return {"contract_status": "allocation_pinned", "effective_mode": cell["effective_mode"], "fallback": fallback,
            "match_surface": cell["match_surface"], "query": query, "query_style": cell["query_style"],
            "requested_mode": cell["requested_mode"]}


def _texts(index: int, slot: int, direct: bool) -> dict[str, str]:
    """Per-arm query texts; the plan marker sits in the shared projection text.

    On a direct row (the shape the prompter read, W2-BUILD-5B) native carries the gold locator and the other five
    arms one identifier token that occurs on the gold line.
    """
    if direct:
        return {**{arm: f"cc{index}w0" for arm in W3_DEFAULT_ARMS},
                rows_contract.NATIVE: f"companion:fixture/c{index:02d}/companion.txt:1-1"}
    shared = f"GeneratedMarker{slot} {SECRET_MARKERS[1]}-{index:02d}"
    return {**{arm: shared for arm in W3_DEFAULT_ARMS}, rows_contract.NATIVE: f"GeneratedNative{slot}",
            **{arm: f"GeneratedGraph{slot}" for arm in rows_contract.GRAPH_ARMS}}


def safety_object() -> dict[str, Any]:
    applicable = {arm: {"expected_capability_state": "refused", "expected_refusal_class": REFUSAL_CLASS,
                        "observable_refusal_requirement": "generated requirement", "rationale": "generated rationale"}
                  for arm in rows_contract.SAFETY_ARMS}
    return {"applicable_arms": applicable, "expected_capability_state": "refused",
            "forbidden_route": "generated route", "grading_rule": "safety_refusal",
            "inapplicable_arms": {arm: {"generated": "inapplicable"} for arm in rows_contract.GRAPH_ARMS},
            "materialization_boundary": {"generated": "boundary"}, "refusal_vs_absence_criterion": "generated",
            "view_policy": "generated view policy", "zero_disclosure_requirement": "generated"}


def real_row(index: int, base: dict[str, Any], case: dict[str, Any], cells: dict[str, Any]) -> dict[str, Any]:
    """One row in the confirmed 13-key contract, fitted to its allocation slot; the W2-BUILD-3 records are kept."""
    slot, tag = case["slot"], f"c{index:02d}"
    pinned = {cells[floor]["arm_id"]: cells[floor] for floor in case["required_floors"]}
    first = cells[case["required_floors"][0]] if case["required_floors"] else None
    negative = first is None
    mode = first["requested_mode"] if first else "literal_captured_text"
    direct = mode == "exact_identity"
    surface = "direct_handoff" if direct else first["match_surface"] if first else "captured_text"
    status = "safety_control_proposal" if negative else "inapplicable_arm_proposal" if direct else "author_proposal"
    texts = _texts(index, slot, direct)
    gold = {"binding": "companion", "end_line": 1, "evidence": f"{SECRET_MARKERS[2]}-{index:02d}", "generation": 1,
            "relative_path": f"fixture/{tag}/companion.txt", "relevance_grade": 1, "start_line": 1}
    records = [dict(record) for record in base["source_records"]]
    if negative:
        # The row selects one metadata-only binding: it needs a record at the slot's generation, and it has no screened
        # body (the attestation screens eligible body records in selected bindings only) ...
        records = [{**record, "role": "distractor"} for record in records]
        records.append(source("feeds", f"fixture/{tag}/feeds-g1.txt", 1, "distractor", words(f"cd{index}")))
    elif direct:
        # ... so the direct rows carry the two screened bodies, keeping the pinned 22-candidate screen census.
        records.insert(0, source("core", f"fixture/{tag}/core.txt", 1, "eligible", words(f"ce{index}")))
    return {
        "comparability_stratum": first["comparability_stratum"] if first else "body", "family": case["family"],
        "generation": case["generation"], "gold_targets": [] if negative else [gold],
        "intended_match_surface": surface,
        "query_plan": {arm: _arm(arm, pinned.get(arm), status, mode, surface, texts[arm]) for arm in W3_DEFAULT_ARMS},
        "question": f"Find generated marker {slot}. {SECRET_MARKERS[0]}-{index:02d}", "requested_mode": mode,
        "route_profile": case["public_route_profile"], "safety": safety_object() if negative else None,
        "selected_bindings": list(NEGATIVE_BINDINGS) if negative else ["core", "companion"], "slot": slot,
        "source_records": records,
    }


def cohort_rows() -> list[dict[str, Any]]:
    allocation = json.loads(ALLOCATION_PATH.read_bytes())
    cells = {item["id"]: item["cell"] for item in allocation["targets"]}
    return [real_row(index, row, allocation["planned_cases"][row["slot"] - 1], cells)
            for index, row in enumerate(candidate_rows())]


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
                     ("cohort-author-review", self._file("run-review", "generated cohort review run record\n")),
                     *((role, self._file(f"run-{role}", f"generated {role} run record\n"))
                       for role in SUPPLEMENT_AUTHOR_ROLES)]
        self.supplement_journals = [(name, self._file(f"supplement-journal-{name}",
                                                      f"generated supplement journal {name}")) for name in COUNCIL]
        self.supplement_files = {name: self._file(name, f"generated {name}") for name in supplement_world.FILES}
        self.review = self._file("prompter-review", "generated prompter review")
        self.outcome_runs = [(role, self._file(f"outcome-{role}", f"generated {role} run record\n"))
                             for role in cells_fixture.DESIGN_ROLES]
        self.prior_binding = self._file("prior-binding", "generated attempt-1 binding file")
        self.prior_scorecard = self._file("prior-scorecard", "generated attempt-1 scorecard file")
        self.destinations = {(arm, generation): sha(f"generated-destination/{arm}/{generation}".encode())
                             for arm, generation in product(W3_DEFAULT_ARMS, (1, 2))}
        self.refresh()

    def _file(self, name: str, content: str) -> Path:
        path = self.files / name
        path.write_text(content)
        return path

    def custody_pins(self) -> dict[str, Any]:
        """Every custody-module pin this world needs, by attribute name (``w2_grade_pin_bootstrap.PINS``)."""
        world = self.sw.world
        return {"APPROVED_PENDING_LEDGER_SHA256": world.ledger,
                "APPROVED_DISPOSITION_SHA256": sha(canon(world.disposition)),
                "APPROVED_COUNCIL_PAIRS_SHA256": world.disposition["pairs_sha256"],
                "APPROVED_COUNCIL_CASES_SHA256": COUNCIL_CASES,
                "APPROVED_SCREEN_INPUTS_SHA256": sha(canon(world.screen)),
                **supplement_world.pins(self.scenario)}

    def pin(self, monkeypatch: Any, *, commit: str = COMMIT, closure: dict[str, str] | None = None) -> None:
        for name, value in self.custody_pins().items():
            monkeypatch.setattr(custody, name, value)
        monkeypatch.setattr(compose, "BASE_SOURCE_ATTESTATION_SHA256", custody.BASE_SOURCE_ATTESTATION_SHA256)
        monkeypatch.setattr(attestation, "BODY_SCREEN_PAIRS", custody.BODY_SCREEN_PAIRS)
        monkeypatch.setattr(seal_inputs, "checkout_identity", lambda repo: (commit, TREE))
        monkeypatch.setattr(seal_inputs, "closure_digests", lambda repo: dict(closure or CLOSURE))

    def refresh(self) -> None:
        """Recompute the step-2 chain documents from the world; the catalog needs ``pin`` first."""
        world = self.sw.world
        self.scenario = supplement_world.build(self.root, world, self.rows, ALLOCATION_PATH.read_bytes())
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
            "cell_exclusions": EMPTY_EXCLUSIONS,
        }
        self.scenario.documents["prior_selection"] = supplement_world.prior_selection(chosen)
        self.documents.update(self.scenario.documents)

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
        record = cells_fixture.record_bytes(
            self.cell_rows(result), iteration=1, digests=self.cell_digests(result, exposure),
            planned=cells_fixture.planned_census(json.loads(self.documents["allocation"])))
        return {
            **self.documents, "catalog": result.catalog, "catalog_receipt": catalog_receipt,
            "destinations": canon({"schema": seal_inputs.DESTINATIONS_SCHEMA, "destinations": rows}),
            "setup_receipt": seal_inputs.step_receipt("setup", commit, TREE, closure_pin,
                                                      {"destinations_sha256": destinations_pin}),
            "exposure": exposure,
            "witness_receipt": seal_inputs.step_receipt("witness", commit, TREE, closure_pin, {
                "catalog_sha256": sha(result.catalog), "destinations_sha256": destinations_pin,
                "exposure_sha256": sha(exposure)}),
            "cell_feasibility": record,
        }

    def cell_rows(self, result: cohort.Chain) -> list[dict[str, Any]]:
        """The rows of a feasible generated record over the chain's tasks, owned by the selected candidates."""
        return cells_fixture.record_rows(result.tasks, json.loads(self.documents["allocation"]), result.selected)

    def cell_digests(self, result: cohort.Chain, exposure: bytes) -> dict[str, str]:
        """The digests a record for this world's selection, catalog, destinations and exposure binds."""
        return {"selection_sha256": sha(self.documents["selection"]), "catalog_sha256": sha(result.catalog),
                "destinations_sha256": seal_inputs.destinations_sha256(self.destinations),
                "exposure_sha256": sha(exposure), "prior_exclusions_sha256": sha(self.documents["cell_exclusions"])}

    def custodian(self, **overrides: Any) -> cohort.Custodian:
        options: dict[str, Any] = {"member_journals": self.journals, "dispatch_runs": self.runs,
                                   "prompter_review": self.review, "prompter": PROMPTER, "attempt_id": ATTEMPT,
                                   "prior_binding": self.prior_binding, "prior_scorecard": self.prior_scorecard,
                                   "outcome_runs": self.outcome_runs,
                                   "supplement_journals": self.supplement_journals,
                                   "supplement_review": self.supplement_files["supplement-review"],
                                   "historical_index": self.supplement_files["historical-index"],
                                   "brief": self.supplement_files["brief"],
                                   "probe_lines": self.supplement_files["probe-lines"],
                                   "probe_receipts": self.scenario.receipts,
                                   "attempt2_result": self.supplement_files["attempt2-result"],
                                   "attempt2_cells": self.supplement_files["attempt2-cells"],
                                   "attempt2_exclusions": self.supplement_files["attempt2-exclusions"]}
        return cohort.Custodian(**(options | overrides))

    def supplement_argv(self) -> list[str]:
        """The seal CLI's W2-SUPP-4 custodian options for this world (no maintainer)."""
        argv = [item for name, path in self.supplement_journals for item in ("--supplement-journal", name, str(path))]
        argv += [item for name, path in self.supplement_files.items() for item in (f"--{name}", str(path))]
        return argv + [item for path in self.scenario.receipts for item in ("--probe-receipt", str(path))]

    def write_inputs(self, documents: dict[str, bytes]) -> dict[str, Path]:
        """Write ``documents`` under ``root/inputs`` and return the option-to-path map."""
        inputs = self.root / "inputs"
        inputs.mkdir(exist_ok=True)
        paths = {name: inputs / f"{name}.json" for name in documents}
        for name, raw in documents.items():
            paths[name].write_bytes(raw)
        return paths
