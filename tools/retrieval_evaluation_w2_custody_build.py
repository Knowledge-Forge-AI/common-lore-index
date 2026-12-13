"""W2 custody steps 1 to 5 (W2-BUILD-12): intake, select, setup, witness and seal.

Each step reads only explicit paths, refuses before any write unless its prerequisite approvals are supplied and every
consumed document matches its approved digest, writes each output exclusively, and returns only digests and
aggregates.

- **Pins.** Every step uses the custody pins in ``retrieval_evaluation_matched_custody`` (pending ledger, protocol,
  disposition and council cases) and the binding's allocation and criteria pins, the same pins the seal checks. The
  W2-BUILD-2 and W2-BUILD-3 CLIs carry copies of the same values.
- **Step 1, ``intake``.** Attestation and intake in one process. It refuses fewer than 12 eligible candidates
  (``w2_custody:eligible_census``) before writing, then writes the attestation and the pair ledger. It prints the
  feasibility-gate aggregates and tool digests, which the custodian compares with the retained step-F aggregates.
- **Step 2, ``select``.** Reduce, select, project and the catalog in one process, so the projection receipt never
  crosses a process boundary. Every document is recomputed and the catalog chain is checked before the first write;
  the projection into the new source root is the first write and is compared with its receipt before any output
  document is written.
  It prints the selection aggregates, ``selection_sha256`` and ``catalog_sha256``.
- **Step 3, ``setup``.** Builds the 12 destinations from the projection whose receipt names the approved selection.
  It prints exactly ``setup_record_sha256`` and ``destinations_sha256`` (the freeze rule).
- **PostgreSQL password.** Steps that reach PostgreSQL export ``PGPASSWORD`` for their own process: from
  ``--pg-password-file`` (step 3) or from the setup homes' password file after reopening
  (``retrieval_evaluation_w2_rank_routes.export_store_password``, steps 4 and 6), because the graph readback takes no
  password file.
- **Step 4, ``witness``.** Reopens the approved setup and witnesses the approved catalog. It prints exactly
  ``exposure_sha256`` and ``witness_evidence_sha256``.
- **Step 5, ``seal``.** Writes the eight bound documents as ``<name>.json`` into an empty mode-0700 custody root and
  ``binding.json`` last, so a partial root has no binding. It prints exactly ``binding_sha256``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import json
from pathlib import Path
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_evaluation_matched_binding import APPROVED_ALLOCATION_SHA256, matched_document_pins
import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_w2_bounded_cli import directory, read_input, write_exclusive
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_council_intake as council_intake
from retrieval_evaluation_w2_custody_approvals import approved_bytes, approved_value, require_approvals
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_source_attestation as source_attestation
from retrieval_evaluation_w2_rank_routes import export_store_password
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
from retrieval_evaluation_w2_setup import build_setup, open_setup, setup_receipt
from retrieval_evaluation_w2_view_witness import witness, witness_receipt
from retrieval_supplement_primitives import MAX_JSON_BYTES, SupplementError, digest_bytes, require, strict_json

ELIGIBLE_FLOOR = len(selection.SLOTS)
CUSTODY_DOCUMENTS = ("criteria", "calibration", "allocation", "catalog", "freeze", "freshness", "exposure", "custody")
BINDING_MEMBER = "binding.json"


def _attribute(name: str) -> str:
    return name.replace("-", "_")


def step_arguments(argv: Sequence[str], step: str, *, paths: Sequence[str] = (), texts: Sequence[str] = (),
               many_paths: Sequence[str] = (), many_texts: Sequence[str] = (),
               outputs: Sequence[str] = ()) -> tuple[Any, dict[str, dict[str, str]]]:
    """Parse, refuse an existing or overlapping output, then require exactly the step's approvals."""
    arguments = custody_io.step_parser(paths=(*paths, *outputs), texts=texts, many_paths=many_paths,
                                       many_texts=many_texts).parse_args(list(argv))
    custody_io.outputs_absent([getattr(arguments, _attribute(name)) for name in outputs])
    return arguments, require_approvals(arguments.approval, step)


def _inputs(arguments: Any, names: Sequence[str]) -> dict[str, bytes]:
    return {_attribute(name): read_input(getattr(arguments, _attribute(name))) for name in names}


def field_of(raw: bytes, name: str) -> object:
    """One top-level field of a JSON object document, or ``None``."""
    try:
        document = strict_json(raw)
    except SupplementError:
        return None
    return document.get(name) if isinstance(document, dict) else None


def _checkout_pin() -> tuple[str, str, str]:
    checkout = custody_io.live_checkout()
    return checkout.commit, checkout.tree, seal_inputs.closure_sha256(checkout.closure_digests)


def _attestation_inputs(arguments: Any) -> source_attestation.AttestationInputs:
    return source_attestation.AttestationInputs(
        read_input(arguments.pending_ledger), read_input(arguments.inventory), read_input(arguments.history),
        read_input(arguments.screen_inputs), directory(arguments.body_root),
        custody.APPROVED_PENDING_LEDGER_SHA256, custody.APPROVED_PROTOCOL_SHA256)


def intake(argv: Sequence[str]) -> dict[str, Any]:
    """Step 1: attestation and intake; refuses fewer than 12 eligible; prints the step-F aggregates."""
    arguments, _ = step_arguments(argv, "intake", paths=(*source_attestation.ATTESTATION_OPTIONS, "disposition", "label-map"),
                              outputs=("attestation-output", "pair-ledger-output"))
    inputs = _attestation_inputs(arguments)
    label_map, disposition = read_input(arguments.label_map), read_input(arguments.disposition)
    attested = source_attestation.attest(inputs)
    result = council_intake.intake(inputs, attestation=attested.raw, disposition=disposition, label_map=label_map,
                                   expected_disposition_sha256=custody.APPROVED_DISPOSITION_SHA256,
                                   expected_council_cases_sha256=custody.APPROVED_COUNCIL_CASES_SHA256)
    require(result.eligible >= ELIGIBLE_FLOOR, "w2_custody:eligible_census")
    write_exclusive(arguments.attestation_output, attested.raw)
    write_exclusive(arguments.pair_ledger_output, result.raw)
    return {
        **source_attestation.status_counts(attested), "attestation_tool_sha256": source_attestation.tool_sha256(),
        "eligible": result.eligible, "intake_tool_sha256": council_intake.tool_sha256(),
        "label_map_sha256": digest_bytes(label_map), "pair_ledger_sha256": digest_bytes(result.raw),
        "screen_inputs_sha256": digest_bytes(inputs.screen_inputs), "semantic_eligible": result.semantic_eligible,
        "source_attestation_sha256": result.source_attestation_sha256,
    }


SELECT_INPUTS = ("pending-ledger", "pair-ledger", "disposition", "inventory", "history", "allocation", "criteria")
SELECT_OUTPUTS = ("overlap-output", "selection-output", "projection-output", "source-root", "catalog-output",
                  "catalog-receipt-output")


def select(argv: Sequence[str]) -> dict[str, Any]:
    """Step 2: reduce, select, project and catalog, all checked before the first write."""
    arguments, approvals = step_arguments(argv, "select", paths=SELECT_INPUTS, outputs=SELECT_OUTPUTS)
    custody_io.plain_root(arguments.source_root, exists=False)
    documents = _inputs(arguments, SELECT_INPUTS)
    pair_ledger = approved_bytes(approvals, "intake", "pair_ledger_sha256", documents["pair_ledger"])
    approved_value(approvals, "intake", "source_attestation_sha256",
                   field_of(pair_ledger, "source_attestation_sha256"))
    overlap = selection.reduce(documents["pending_ledger"], pair_ledger, documents["inventory"], documents["history"],
                               expected_pending_ledger=custody.APPROVED_PENDING_LEDGER_SHA256,
                               expected_protocol=custody.APPROVED_PROTOCOL_SHA256,
                               expected_disposition=custody.APPROVED_DISPOSITION_SHA256)
    chosen = selection.select(documents["inventory"], overlap, documents["allocation"],
                              expected_overlap=digest_bytes(overlap), expected_allocation=APPROVED_ALLOCATION_SHA256)
    receipt = selection.projection_receipt(documents["inventory"], chosen, expected_selection=digest_bytes(chosen))
    # Until W2-RERUN-5 makes the consumed exclusions a select input, select is iteration 1: the canonical empty document.
    catalog, catalog_receipt, checkout = cohort.build_catalog(
        {**documents, "overlap": overlap, "selection": chosen, "projection": receipt,
         "cell_exclusions": EMPTY_EXCLUSIONS})
    projected = selection.project(documents["inventory"], chosen, expected_selection=digest_bytes(chosen),
                                  target=arguments.source_root)
    require(projected == receipt, "w2_custody:projection")
    write_exclusive(arguments.overlap_output, overlap)
    write_exclusive(arguments.selection_output, chosen)
    write_exclusive(arguments.projection_output, projected)
    write_exclusive(arguments.catalog_output, catalog)
    write_exclusive(arguments.catalog_receipt_output, catalog_receipt)
    projection = json.loads(projected)
    return {
        "allocation_sha256": digest_bytes(documents["allocation"]), "catalog_sha256": digest_bytes(catalog),
        "catalog_receipt_sha256": digest_bytes(catalog_receipt), "closure_sha256": checkout.closure_sha256,
        "commit": checkout.commit, "eligible": len(json.loads(overlap)["eligible"]),
        "generation_counts": projection["generation_counts"], "overlap_receipt_sha256": digest_bytes(overlap),
        "pair_ledger_sha256": digest_bytes(pair_ledger), "selected": len(json.loads(chosen)["selected"]),
        "selection_sha256": digest_bytes(chosen), "source_commitment_sha256": projection["source_commitment_sha256"],
        "source_projection_sha256": digest_bytes(projected), "tree": checkout.tree,
    }


def setup(argv: Sequence[str]) -> dict[str, Any]:
    """Step 3: build the destinations; prints the setup record and destination census digests."""
    arguments, approvals = step_arguments(
        argv, "setup", paths=("source-root", "projection", "work-root", *custody_io.POSTGRES_PATHS),
        texts=custody_io.POSTGRES_TEXTS, many_texts=("database",),
        outputs=("destinations-output", "setup-record-output", "setup-receipt-output"))
    source_root = custody_io.plain_root(arguments.source_root)
    work_root = custody_io.plain_root(arguments.work_root, exists=False)
    require(custody_io.disjoint([source_root, work_root]), "w2_custody:roots")
    endpoint = custody_io.postgres(arguments, arguments.database)
    custody_io.export_password(endpoint)
    projection = read_input(arguments.projection)
    approved_value(approvals, "select", "selection_sha256", field_of(projection, "selection_sha256"))
    commit, tree, closure = _checkout_pin()
    result = build_setup(source_root=source_root, projection_receipt_raw=projection,
                         expected_projection_sha256=digest_bytes(projection), work_root=work_root, postgres=endpoint)
    record, destinations = result.setup_record(), result.destinations_document()
    write_exclusive(arguments.destinations_output, destinations)
    write_exclusive(arguments.setup_record_output, record)
    write_exclusive(arguments.setup_receipt_output, setup_receipt(result, commit=commit, tree=tree, closure=closure))
    return {"destinations_sha256": seal_inputs.destinations_sha256(result.destinations),
            "setup_record_sha256": digest_bytes(record)}


def approved_setup(approvals: Mapping[str, Mapping[str, str]], *, setup_record_raw: bytes,
                   destinations_raw: bytes) -> dict[tuple[str, int], str]:
    """The setup record and destinations document as the step 3 approval names them; returns the destinations."""
    approved_bytes(approvals, "setup", "setup_record_sha256", setup_record_raw)
    destinations = seal_inputs.read_destinations(destinations_raw)
    approved_value(approvals, "setup", "destinations_sha256", seal_inputs.destinations_sha256(destinations))
    return destinations


WITNESS_INPUTS = ("destinations", "setup-record", "catalog", "criteria", "allocation", "projection")


def witness_step(argv: Sequence[str]) -> dict[str, Any]:
    """Step 4: witness the approved setup and catalog; prints the exposure and evidence digests."""
    arguments, approvals = step_arguments(
        argv, "witness", paths=(*WITNESS_INPUTS, "work-root", "source-root", "psql"),
        outputs=("exposure-output", "evidence-output", "witness-receipt-output"))
    work_root, source_root = custody_io.plain_root(arguments.work_root), custody_io.plain_root(arguments.source_root)
    documents = _inputs(arguments, WITNESS_INPUTS)
    approved_setup(approvals, setup_record_raw=documents["setup_record"], destinations_raw=documents["destinations"])
    catalog = approved_bytes(approvals, "select", "catalog_sha256", documents["catalog"])
    commit, tree, closure = _checkout_pin()
    reopened = open_setup(work_root=work_root, psql_command=custody_io.executable(arguments.psql, "w2_custody:psql"),
                          destinations_raw=documents["destinations"], setup_record_raw=documents["setup_record"])
    export_store_password(reopened)
    result = witness(setup=reopened, destinations_raw=documents["destinations"],
                     setup_record_raw=documents["setup_record"], catalog_raw=catalog,
                     expected_catalog_sha256=approvals["select"]["catalog_sha256"], criteria_raw=documents["criteria"],
                     allocation_raw=documents["allocation"], source_root=source_root,
                     projection_receipt_raw=documents["projection"])
    write_exclusive(arguments.exposure_output, result.exposure)
    write_exclusive(arguments.evidence_output, result.evidence)
    write_exclusive(arguments.witness_receipt_output,
                    witness_receipt(result, commit=commit, tree=tree, closure=closure))
    return {"exposure_sha256": digest_bytes(result.exposure), "witness_evidence_sha256": digest_bytes(result.evidence)}


SEAL_INPUTS = tuple(name.replace("_", "-") for name in cohort.SEAL_FIELDS)
_SEAL_APPROVED: tuple[tuple[str, str, str], ...] = (
    ("pair_ledger", "intake", "pair_ledger_sha256"), ("attestation", "intake", "source_attestation_sha256"),
    ("selection", "select", "selection_sha256"), ("catalog", "select", "catalog_sha256"),
    ("exposure", "witness", "exposure_sha256"))


def _pairs(values: Sequence[str], code: str) -> list[tuple[str, Path]]:
    pairs = [value.partition("=") for value in values]
    require(all(sep == "=" and name and path for name, sep, path in pairs), code)
    return [(name, Path(path)) for name, _, path in pairs]


def seal_step(argv: Sequence[str]) -> dict[str, Any]:
    """Step 5: authenticate and seal; the custody root receives the eight documents, then ``binding.json``."""
    arguments, approvals = step_arguments(
        argv, "seal", paths=(*SEAL_INPUTS, "prompter-review"), texts=("prompter", "attempt-id"),
        many_texts=("member-journal", "dispatch-run"), outputs=("custody-root",))
    root = custody_io.plain_root(arguments.custody_root, exists=False)
    documents = _inputs(arguments, SEAL_INPUTS)
    for name, step, field in _SEAL_APPROVED:
        approved_bytes(approvals, step, field, documents[name])
    approved_value(approvals, "setup", "destinations_sha256",
                   seal_inputs.destinations_sha256(seal_inputs.read_destinations(documents["destinations"])))
    custodian = cohort.Custodian(_pairs(arguments.member_journal, "usage"), _pairs(arguments.dispatch_run, "usage"),
                                 arguments.prompter_review, arguments.prompter, arguments.attempt_id)
    sealed = cohort.seal(documents, custodian)
    bound = {"criteria": documents["criteria"], "calibration": documents["calibration"],
             "allocation": documents["allocation"], "catalog": documents["catalog"], "freeze": sealed.freeze,
             "freshness": sealed.freshness, "exposure": documents["exposure"], "custody": sealed.custody}
    pins = json.loads(sealed.binding)["documents"]
    require(set(pins) == set(CUSTODY_DOCUMENTS)
            and all(pins[name] == digest_bytes(raw) for name, raw in bound.items()), "w2_custody:seal")
    root.mkdir(mode=0o700)
    for name in CUSTODY_DOCUMENTS:
        write_exclusive(root / f"{name}.json", bound[name])
    write_exclusive(root / BINDING_MEMBER, sealed.binding)
    return {"binding_sha256": digest_bytes(sealed.binding)}


def read_custody_root(root: Path, binding_sha256: str) -> tuple[bytes, dict[str, bytes]]:
    """The binding and its eight documents from a sealed custody root, each against its pin."""
    binding_raw = read_member(root, BINDING_MEMBER, max_bytes=MAX_JSON_BYTES, expected_sha256=binding_sha256)
    pins = matched_document_pins(binding_raw, binding_sha256)
    return binding_raw, {name: read_member(root, f"{name}.json", max_bytes=MAX_JSON_BYTES, expected_sha256=pins[name])
                         for name in CUSTODY_DOCUMENTS}


STEPS: Mapping[str, Callable[[Sequence[str]], dict[str, Any]]] = {
    "intake": intake, "select": select, "setup": setup, "witness": witness_step, "seal": seal_step,
}
