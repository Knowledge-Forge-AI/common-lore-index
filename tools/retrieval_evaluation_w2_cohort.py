"""W2 catalog and sealer (ADR 0240 decisions 1 and 3; W2 successor build spec, W2-BUILD-5).

- **``build_catalog``** (run-order step 2, after selection). The council disposition must be the pinned one and its
  ``pairs_sha256`` the pinned council pair-file digest before anything else is read; pair ledger v2 must carry the
  same pin. Reduce, select and the projection receipt are recomputed and must equal the supplied documents byte for
  byte, so no step-2 document is trusted by digest alone. Every inventory row must hold the confirmed row contract
  (``retrieval_evaluation_w2_cohort_rows``), and the selected rows map to the catalog against the allocation's slots
  and cells (``retrieval_evaluation_w2_cohort_tasks``), which must pass the binding's task and allocation checks. The step
  receipt binds the catalog chain to the live checkout and closure.
- **``seal``** (step 5, after the witness). It first requires that the binding it writes is binding v3
  (``w2_seal:binding_version``; binding v1 and v2 are never sealed again). After the same pins it rebuilds pair
  ledger v2 from the attestation, label map and disposition, recomputes the step-2 chain and the catalog, and
  requires the catalog, setup and witness receipts to name the live commit, tree and ``matched_closure`` digest. It
  then checks step 4b's final record and the earlier iterations' records (``retrieval_evaluation_w2_seal_cells``),
  builds the freeze, freshness, custody record v3 and binding v3, authenticates all ten documents with
  ``authenticate_matched_study`` and only then returns them; the CLI writes nothing before that.
- **Custody record v3** (W2-SUPP-4). The sealer writes v3 only (``w2_seal:custody_version`` guards the constant), and
  checks every supplement pin before it reads an input (``retrieval_evaluation_w2_seal_supplement.require_pins``). Its
  extra inputs are the documents ``base_pending_ledger``, ``base_disposition``, ``pairs_index``, ``supplement_pairs``
  and ``prior_selection``, and the custodian's ``--supplement-journal NAME PATH`` (three), ``--supplement-review``,
  ``--maintainer-review`` with ``--maintainer`` (both or neither), ``--historical-index``, ``--brief``,
  ``--probe-lines``, ``--probe-receipt`` (every receipt of both sets), and attempt 2's ``--attempt2-result``,
  ``--attempt2-cells`` and ``--attempt2-exclusions``. The ``council`` section is the base council: ``--member-journal``
  and ``--prompter-review`` are the base council's (``--supplement-review`` must differ from it; W2-SUPP-5).
- **Chain and exclusions** (W2-RERUN-4). ``cell_exclusions``, the exclusions document the selection consumed, is a
  chain input. A v1 selection requires the canonical empty document; a v2 selection's ``cell_exclusions_sha256``
  must name it (``w2_selection:exclusions``). The selection is then recomputed with selection v2 and must be equal
  byte for byte.

Full authentication happens only at seal: at step 2 the freeze, exposure and custody record do not exist yet. Pins
are read from ``retrieval_evaluation_matched_custody`` and ``retrieval_evaluation_matched_binding`` at call time.
The CLI takes explicit paths only (the checkout is this module's repository), refuses an existing, duplicate or
nested output before any read, writes outputs exclusively with mode 0600 and prints digests, counts, the commit and
the tree; never a path, member name, prompter identifier or attempt identifier.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import combinations
import os
from pathlib import Path
import sys
from typing import Any

import retrieval_evaluation_matched_binding as binding
import retrieval_evaluation_w2_cell_record as cell_record
import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES, parser, read_input, run_bounded, write_exclusive
from retrieval_evaluation_w2_cohort_tasks import catalog_bytes
import retrieval_evaluation_w2_seal_cells as seal_cells
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_seal_supplement as seal_supplement
from retrieval_evaluation_w2_seal_inputs import (
    MAX_JOURNAL_BYTES,
    destinations_sha256,
    dispatch_run_parties,
    member_journals,
    read_custody_file,
    read_destinations,
    read_step_receipt,
    step_receipt,
)
from retrieval_evaluation_w2_seal_records import (
    cases_sha256,
    custody_record,
    freeze_bytes,
    freshness_record,
    rebuild_pair_ledger,
)
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS, select_v2
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_source_attestation import read_pending_ledger
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, fail, require, strict_json

CATALOG_FIELDS: tuple[str, ...] = ("pending_ledger", "pair_ledger", "disposition", "inventory", "history", "overlap",
                                   "selection", "projection", "allocation", "criteria", "cell_exclusions")
SEAL_FIELDS: tuple[str, ...] = (*CATALOG_FIELDS, "label_map", "attestation", "calibration", "catalog",
                                "catalog_receipt", "destinations", "setup_receipt", "exposure", "witness_receipt",
                                "cell_feasibility", *seal_supplement.SUPPLEMENT_DOCUMENTS)
SEAL_BINDING_SCHEMA = binding.BINDING_V3_SCHEMA
SEAL_CUSTODY_SCHEMA = custody.CUSTODY_V3_SCHEMA


@dataclass(frozen=True)
class Chain:
    """Authenticated step-2 documents and their derived catalog."""

    documents: dict[str, bytes]
    catalog: bytes
    tasks: tuple[EvaluationTask, ...]
    selected: list[str]
    criteria: dict[str, Any]


def _json(raw: bytes) -> Any:
    return strict_json(raw, maximum_bytes=MAX_JSON_BYTES)


def council_pairs_pin(disposition: bytes, pair_ledger: bytes) -> None:
    """The pinned disposition and pair-file digest, refused before any downstream document is written."""
    require(digest_bytes(disposition) == custody.APPROVED_DISPOSITION_SHA256, "w2_cohort:disposition_pin")
    pin = custody.APPROVED_COUNCIL_PAIRS_SHA256
    parsed, ledger = _json(disposition), _json(pair_ledger)
    require(isinstance(parsed, dict) and parsed.get("pairs_sha256") == pin and isinstance(ledger, dict)
            and ledger.get("council_pairs_sha256") == pin, "w2_cohort:council_pairs_pin")


def consumed_exclusions(selection_raw: bytes, exclusions_raw: bytes) -> str:
    """The consumed document's digest: the canonical empty document for a v1 selection, the named one for v2."""
    parsed = _json(selection_raw)
    if not isinstance(parsed, dict):
        fail("w2_cohort:selection_mismatch")
    named = parsed.get("cell_exclusions_sha256")
    require(exclusions_raw == EMPTY_EXCLUSIONS if named is None else named == digest_bytes(exclusions_raw),
            "w2_selection:exclusions")
    return digest_bytes(exclusions_raw)


def chain(documents: dict[str, bytes]) -> Chain:
    """Recompute reduce, select, the projection receipt and the catalog from the pinned step-2 inputs."""
    require(set(CATALOG_FIELDS) <= set(documents), "w2_cohort:inputs")
    council_pairs_pin(documents["disposition"], documents["pair_ledger"])
    overlap = selection.reduce(
        documents["pending_ledger"], documents["pair_ledger"], documents["inventory"], documents["history"],
        expected_pending_ledger=custody.APPROVED_PENDING_LEDGER_SHA256,
        expected_protocol=custody.APPROVED_PROTOCOL_SHA256, expected_disposition=custody.APPROVED_DISPOSITION_SHA256)
    require(overlap == documents["overlap"], "w2_cohort:overlap_mismatch")
    chosen = select_v2(documents["inventory"], overlap, documents["allocation"], expected_overlap=digest_bytes(overlap),
                       expected_allocation=binding.APPROVED_ALLOCATION_SHA256,
                       exclusions_raw=documents["cell_exclusions"],
                       expected_exclusions=consumed_exclusions(documents["selection"], documents["cell_exclusions"]))
    require(chosen == documents["selection"], "w2_cohort:selection_mismatch")
    projection = selection.projection_receipt(documents["inventory"], chosen, expected_selection=digest_bytes(chosen))
    require(projection == documents["projection"], "w2_cohort:projection_mismatch")
    require(digest_bytes(documents["criteria"]) == binding.APPROVED_CRITERIA_SHA256, "w2_cohort:criteria_pin")
    criteria = _json(documents["criteria"])
    rows = selection.inventory_rows(documents["inventory"])
    selected = _json(chosen)["selected"]
    catalog = catalog_bytes(rows, selected, _json(documents["allocation"]))
    tasks = binding._tasks(catalog)
    binding._allocation(documents["allocation"], criteria, binding.APPROVED_CRITERIA_SHA256, tasks)
    return Chain(dict(documents), catalog, tasks, selected, criteria)


@dataclass(frozen=True)
class Checkout:
    commit: str
    tree: str
    closure: dict[str, str]

    @property
    def closure_sha256(self) -> str:
        return seal_inputs.closure_sha256(self.closure)


def live_checkout() -> Checkout:
    """The clean checkout this module runs from and its live W2 matched closure."""
    commit, tree = seal_inputs.checkout_identity(seal_inputs.REPO)
    return Checkout(commit, tree, seal_inputs.closure_digests(seal_inputs.REPO))


def build_catalog(documents: dict[str, bytes]) -> tuple[bytes, bytes, Checkout]:
    """The catalog and its ``catalog`` step receipt over the live checkout."""
    result = chain(documents)
    checkout = live_checkout()
    receipt = step_receipt("catalog", checkout.commit, checkout.tree, checkout.closure_sha256, _catalog_outputs(result))
    return result.catalog, receipt, checkout


def _catalog_outputs(result: Chain) -> dict[str, str]:
    names = {"pair_ledger": "pair_ledger_sha256", "overlap": "overlap_receipt_sha256", "selection": "selection_sha256",
             "projection": "source_projection_sha256"}
    return {**{field: digest_bytes(result.documents[name]) for name, field in names.items()},
            "catalog_sha256": digest_bytes(result.catalog)}


@dataclass(frozen=True)
class Custodian:
    """The custodian's explicit inputs that are files read and hashed by the sealer, and bounded text."""

    member_journals: Sequence[tuple[str, object]]
    dispatch_runs: Sequence[tuple[str, object]]
    prompter_review: object
    prompter: str
    attempt_id: str = field(repr=False)
    prior_cells: Sequence[object] = ()
    prior_binding: object = None
    prior_scorecard: object = None
    outcome_runs: Sequence[tuple[str, object]] = ()
    supplement_journals: Sequence[tuple[str, object]] = ()
    supplement_review: object = None
    maintainer_review: object = None
    maintainer: str | None = field(default=None, repr=False)
    historical_index: object = None
    brief: object = None
    probe_lines: object = None
    probe_receipts: Sequence[object] = ()
    attempt2_result: object = None
    attempt2_cells: object = None
    attempt2_exclusions: object = None


@dataclass(frozen=True)
class Sealed:
    freeze: bytes
    freshness: bytes
    custody: bytes
    binding: bytes
    checkout: Checkout
    summary: dict[str, Any]


def seal(documents: dict[str, bytes], custodian: Custodian) -> Sealed:
    """Build the freeze, freshness, custody record v3 and binding v3 and authenticate all ten documents."""
    require(SEAL_BINDING_SCHEMA == binding.BINDING_V3_SCHEMA, "w2_seal:binding_version")
    require(SEAL_CUSTODY_SCHEMA == custody.CUSTODY_V3_SCHEMA, "w2_seal:custody_version")
    seal_supplement.require_pins()
    require(set(documents) == set(SEAL_FIELDS), "w2_cohort:inputs")
    council_pairs_pin(documents["disposition"], documents["pair_ledger"])
    checkout = live_checkout()
    ledger = read_pending_ledger(documents["pending_ledger"], expected_sha256=custody.APPROVED_PENDING_LEDGER_SHA256,
                                 expected_protocol_sha256=custody.APPROVED_PROTOCOL_SHA256)
    rebuilt, attestation, council = rebuild_pair_ledger(ledger, attestation=documents["attestation"],
                                                        disposition=documents["disposition"],
                                                        label_map=documents["label_map"])
    require(rebuilt == documents["pair_ledger"], "w2_seal:pair_ledger_mismatch")
    result = chain(documents)
    require(result.catalog == documents["catalog"], "w2_seal:catalog_mismatch")
    live = checkout.commit, checkout.tree, checkout.closure_sha256

    def receipt(name: str) -> dict[str, str]:
        return read_step_receipt(documents[f"{name}_receipt"], name, commit=live[0], tree=live[1], closure=live[2])

    require(receipt("catalog") == _catalog_outputs(result), "w2_seal:receipt_outputs")
    destinations = read_destinations(documents["destinations"])
    destination_pin = destinations_sha256(destinations)
    require(receipt("setup") == {"destinations_sha256": destination_pin}, "w2_seal:receipt_outputs")
    require(receipt("witness") == {"catalog_sha256": digest_bytes(result.catalog), "destinations_sha256": destination_pin,
                                   "exposure_sha256": digest_bytes(documents["exposure"])}, "w2_seal:receipt_outputs")
    catalog_sha = digest_bytes(result.catalog)
    keys, _, members = binding._allocation(documents["allocation"], result.criteria, binding.APPROVED_CRITERIA_SHA256,
                                           result.tasks)
    final = seal_cells.final_record(documents["cell_feasibility"], allocation_raw=documents["allocation"],
                                    tasks=result.tasks, memberships=members, floor_keys=keys,
                                    consumed_raw=documents["cell_exclusions"], digests={
        "selection_sha256": digest_bytes(documents["selection"]), "catalog_sha256": catalog_sha,
        "destinations_sha256": destination_pin, "exposure_sha256": digest_bytes(documents["exposure"]),
        "prior_exclusions_sha256": digest_bytes(documents["cell_exclusions"])})
    by_arm = seal_cells.prior_chain(seal_cells.read_prior_records(custodian.prior_cells), documents["cell_exclusions"],
                                    allocation_raw=documents["allocation"],
                                    planned=cell_record.planned_by_index(result.tasks, members), floor_keys=keys)
    members_journals = member_journals(custodian.member_journals, council.council)
    dispatch = dispatch_run_parties(custodian.dispatch_runs)
    supplement = seal_supplement.supplement_section(
        documents, ledger=ledger, council=council, custodian=custodian,
        base_journals={member["journal_sha256"] for member in members_journals.values()},
        task_ids=[task.task_id for task in result.tasks], selected=result.selected, memberships=members,
        floors=list(keys.values()))
    attempt_1 = seal_cells.prior_attempts(custodian.prior_binding, custodian.prior_scorecard)
    cells = {
        "cell_feasibility": {
            "record_sha256": final.sha256, "exclusions_sha256": digest_bytes(documents["cell_exclusions"]),
            "iterations": final.iteration, "census": final.census, "excluded_by_arm": by_arm,
            "eligible_after_exclusions": seal_cells.eligible_after_exclusions(_json(documents["overlap"]),
                                                                              documents["cell_exclusions"])},
        "prior_attempts": [*attempt_1, seal_supplement.attempt_2(custodian, attempt_1[0])],
        "outcome_exposure": seal_cells.outcome_exposure(custodian.outcome_runs, custodian.prompter, dispatch),
    }
    cases = cases_sha256(result.tasks)
    freeze = freeze_bytes(result.tasks, catalog_sha256=catalog_sha, allocation_sha256=binding.APPROVED_ALLOCATION_SHA256,
                          criteria_sha256=binding.APPROVED_CRITERIA_SHA256,
                          policy_digest=result.criteria["policy_digest"], attempt_id=custodian.attempt_id,
                          destinations=destinations, destinations_sha256=destination_pin, closure=checkout.closure)
    freshness = freshness_record(_json(documents["pair_ledger"]), _json(documents["overlap"]), result.selected,
                                 catalog_sha256=catalog_sha, prior_catalog_sha256=result.criteria["catalog_sha256"],
                                 cases_sha256=cases)
    names = {"inventory": "inventory_sha256", "history": "history_sha256", "label_map": "label_map_sha256",
             "attestation": "source_attestation_sha256", "pair_ledger": "pair_ledger_sha256",
             "overlap": "overlap_receipt_sha256", "selection": "selection_sha256",
             "projection": "source_projection_sha256", "pending_ledger": "pending_ledger_sha256",
             "disposition": "council_disposition_sha256"}
    construction = {**{field: digest_bytes(documents[name]) for name, field in names.items()},
                    "protocol_sha256": ledger.protocol_sha256, "allocation_sha256": digest_bytes(documents["allocation"])}
    record = custody_record(
        construction=construction, eligible=len(_json(documents["overlap"])["eligible"]), attestation=attestation,
        base_disposition=documents["base_disposition"], members=members_journals, prompter=custodian.prompter,
        prompter_review_sha256=seal_supplement.council_review(custodian, supplement),
        dispatch_parties=dispatch,
        cohort={"catalog_sha256": catalog_sha, "cases_sha256": cases, "freshness_sha256": digest_bytes(freshness)},
        cells=cells, supplement=supplement, maintainer=custodian.maintainer)
    bound = {"criteria": documents["criteria"], "calibration": documents["calibration"],
             "allocation": documents["allocation"], "catalog": result.catalog, "freeze": freeze,
             "freshness": freshness, "exposure": documents["exposure"], "custody": record,
             "cell_feasibility": documents["cell_feasibility"], "cell_exclusions": documents["cell_exclusions"]}
    raw = canonical_bytes({"schema": SEAL_BINDING_SCHEMA,
                           "documents": {name: digest_bytes(value) for name, value in bound.items()}}, ascii_only=True)
    study = binding.authenticate_matched_study(raw, bound, expected_binding_sha256=digest_bytes(raw),
                                               destination_digests=destinations,
                                               live_candidate_digests=checkout.closure)
    summary = {
        "binding_sha256": digest_bytes(raw), "cases_sha256": cases, "catalog_sha256": catalog_sha,
        "cell_exclusions_sha256": digest_bytes(documents["cell_exclusions"]), "cell_feasibility_sha256": final.sha256,
        "custody_sha256": digest_bytes(record), "destinations_sha256": destination_pin,
        "exposure_sha256": digest_bytes(documents["exposure"]), "freeze_sha256": digest_bytes(freeze),
        "freshness_sha256": digest_bytes(freshness), "parties": len(_json(record)["case_exposure"]["parties"]),
        "schedule_sha256": study.schedule_sha256, "tasks": len(study.tasks),
    }
    return Sealed(freeze, freshness, record, raw, checkout, summary)


def _option(name: str) -> str:
    return name.replace("_", "-")


CATALOG_OUTPUTS: tuple[str, ...] = ("catalog-output", "receipt-output")
SEAL_OUTPUTS: tuple[str, ...] = ("freeze-output", "freshness-output", "custody-output", "binding-output")


def _outputs(paths: Sequence[Path]) -> None:
    """No output may exist, and the outputs must be pairwise distinct and not nested, before any input is read."""
    require(not any(os.path.lexists(path) for path in paths), "w2_cohort:output_exists")
    resolved = [path.resolve() for path in paths]
    require(all(left != right and left not in right.parents and right not in left.parents
                for left, right in combinations(resolved, 2)), "w2_cohort:output_overlap")


def _run(program: str, argv: Sequence[str], options: Sequence[str], outputs: Sequence[str],
         extra: Callable[[Any], None], act: Callable[[Any, dict[str, bytes]], dict[str, Any]]) -> dict[str, Any]:
    arguments_parser = parser(program, (*(_option(name) for name in options), *outputs))
    extra(arguments_parser)
    arguments = arguments_parser.parse_args(argv)
    _outputs([getattr(arguments, name.replace("-", "_")) for name in outputs])
    return act(arguments, {name: read_input(getattr(arguments, name)) for name in options})


def _seal_options(arguments_parser: Any) -> None:
    arguments_parser.add_argument("--member-journal", nargs=2, action="append", required=True)
    arguments_parser.add_argument("--dispatch-run", nargs=2, action="append", required=True)
    arguments_parser.add_argument("--prompter-review", required=True, type=Path)
    arguments_parser.add_argument("--prompter", required=True)
    arguments_parser.add_argument("--attempt-id", required=True)
    arguments_parser.add_argument("--prior-cells", action="append", default=[], type=Path)
    arguments_parser.add_argument("--prior-binding", required=True, type=Path)
    arguments_parser.add_argument("--prior-scorecard", required=True, type=Path)
    arguments_parser.add_argument("--outcome-run", nargs=2, action="append", required=True)
    arguments_parser.add_argument("--supplement-journal", nargs=2, action="append", required=True)
    for name in ("supplement-review", "historical-index", "brief", "probe-lines", "attempt2-result", "attempt2-cells",
                 "attempt2-exclusions"):
        arguments_parser.add_argument(f"--{name}", required=True, type=Path)
    arguments_parser.add_argument("--maintainer-review", type=Path)
    arguments_parser.add_argument("--maintainer")
    arguments_parser.add_argument("--probe-receipt", action="append", required=True, type=Path)


def main(argv: Sequence[str] | None = None) -> int:
    """``catalog`` or ``seal`` from explicit paths; outputs are written exclusively; only digests are printed."""
    program = "retrieval_evaluation_w2_cohort"
    words = list(argv) if argv is not None else sys.argv[1:]

    def catalog(arguments: Any, documents: dict[str, bytes]) -> dict[str, Any]:
        raw, receipt, checkout = build_catalog(documents)
        write_exclusive(arguments.catalog_output, raw)
        write_exclusive(arguments.receipt_output, receipt)
        return {"catalog_receipt_sha256": digest_bytes(receipt), **_json(receipt)["outputs"],
                "closure_sha256": checkout.closure_sha256, "commit": checkout.commit, "tasks": 12,
                "tree": checkout.tree}

    def sealed(arguments: Any, documents: dict[str, bytes]) -> dict[str, Any]:
        custodian = Custodian(
            [(name, Path(path)) for name, path in arguments.member_journal],
            [(role, Path(path)) for role, path in arguments.dispatch_run], arguments.prompter_review,
            arguments.prompter, arguments.attempt_id, arguments.prior_cells, arguments.prior_binding,
            arguments.prior_scorecard, [(role, Path(path)) for role, path in arguments.outcome_run],
            [(name, Path(path)) for name, path in arguments.supplement_journal], arguments.supplement_review,
            arguments.maintainer_review, arguments.maintainer, arguments.historical_index, arguments.brief,
            arguments.probe_lines, arguments.probe_receipt, arguments.attempt2_result, arguments.attempt2_cells,
            arguments.attempt2_exclusions)
        result = seal(documents, custodian)
        for name, raw in (("freeze_output", result.freeze), ("freshness_output", result.freshness),
                          ("custody_output", result.custody), ("binding_output", result.binding)):
            write_exclusive(getattr(arguments, name), raw)
        return {**result.summary, "closure_sha256": result.checkout.closure_sha256, "commit": result.checkout.commit,
                "tree": result.checkout.tree}

    def action() -> dict[str, Any]:
        require(bool(words) and words[0] in ("catalog", "seal"), "usage")
        if words[0] == "catalog":
            return _run(program, words[1:], CATALOG_FIELDS, CATALOG_OUTPUTS, lambda _: None, catalog)
        return _run(program, words[1:], SEAL_FIELDS, SEAL_OUTPUTS, _seal_options, sealed)

    return run_bounded(program, action)


if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
