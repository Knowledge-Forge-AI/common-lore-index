"""W2 custody step 4b, ``cells``: cell feasibility and gold reachability on the live setup (W2-RERUN-5; ADR 0241).

``cells`` runs after ``witness`` in every iteration ``k`` of attempt 2 (run-order R4b.k). It requires exactly the
``select``, ``setup`` and ``witness`` approvals, and its own approval record names ``cell_feasibility_sha256`` and
``cell_exclusions_sha256``.

**Order** (the W2 rerun spec's "Step 4b"):

1. **Approvals and digests, before any live read.** The setup record and destinations are the approved setup's; the
   selection and catalog are the approved ``select``'s; the exposure is the approved ``witness``'s; the projection
   receipt names the approved selection and is the one the setup record names; the inventory is the one the selection
   names; and the criteria and allocation are the binding's pins (``APPROVED_CRITERIA_SHA256`` and
   ``APPROVED_ALLOCATION_SHA256``), because ``cell_probe.probe_routes`` checks the allocation only against the
   criteria bytes it is given and takes its census from that allocation (ADR 0243): this pin alone keeps allocation
   v1 out of step 4b. Every mismatch refuses ``w2_approval:digests``. The consumed exclusions
   (``--cell-exclusions``, the canonical empty document when absent) must follow ``--iteration``
   (``w2_cell_feasibility:iteration``) and be the document the selection names (``cohort.consumed_exclusions``,
   ``w2_selection:exclusions``).
2. ``open_setup`` reopens the approved setup and recomputes every destination; a recomputed destination unequal to
   the approved one refuses ``w2_cell_feasibility:setup``. ``open_setup``'s other refusals keep their own codes, as
   in ``witness``. The store password is then exported for this process.
3. to 6. ``cell_feasibility.assess`` over the projected sources: the nonce, the 72-route probe, reachability,
   contributors and attribution (``w2_cell_feasibility:{nonce,probe,reachability}``,
   ``w2_cell_exclusions:{not_sticky,no_progress,shape}``).
7. The record is written to ``--record-output``. Only an ``infeasible`` verdict writes the next exclusions document to
   ``--exclusions-output``; a ``feasible`` one writes none.

**Output.** One line: ``cell_feasibility_sha256``, ``cell_exclusions_sha256`` (the next document when ``infeasible``,
the consumed one when ``feasible``), ``iteration``, ``verdict`` and ``census``. Its census counts go beyond the two
approved digests, as the spec's step 7 requires. Nothing printed or written names a path, a query or case text.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

import retrieval_evaluation_matched_binding as binding
from retrieval_evaluation_w2_bounded_cli import write_exclusive
import retrieval_evaluation_w2_cell_feasibility as cell_feasibility
import retrieval_evaluation_w2_cohort as cohort
from retrieval_evaluation_w2_custody_approvals import approved_bytes, approved_value
from retrieval_evaluation_w2_custody_build import (
    _inputs,
    approved_setup,
    consumed_exclusions,
    field_of,
    step_arguments,
)
import retrieval_evaluation_w2_custody_io as custody_io
from retrieval_evaluation_w2_rank_routes import export_store_password
import retrieval_evaluation_w2_seal_inputs as seal_inputs
from retrieval_evaluation_w2_setup import SetupResult, open_setup, read_projected_sources, read_setup_record
from retrieval_supplement_primitives import SupplementError, digest_bytes, fail, require

CELLS_INPUTS: tuple[str, ...] = ("destinations", "setup-record", "catalog", "criteria", "allocation", "projection",
                                 "selection", "inventory", "exposure")
CELLS_OUTPUTS: tuple[str, ...] = ("record-output", "exclusions-output")
SETUP = "w2_cell_feasibility:setup"
_REOPEN_DESTINATIONS = "w2_setup:reopen_destinations"


def approved_documents(documents: Mapping[str, bytes], approvals: Mapping[str, Mapping[str, str]]) -> None:
    """Every consumed document against its approval or pin (``w2_approval:digests``), before any live read."""
    approved_setup(approvals, setup_record_raw=documents["setup_record"], destinations_raw=documents["destinations"])
    approved_bytes(approvals, "select", "selection_sha256", documents["selection"])
    approved_bytes(approvals, "select", "catalog_sha256", documents["catalog"])
    approved_bytes(approvals, "witness", "exposure_sha256", documents["exposure"])
    projection = documents["projection"]
    approved_value(approvals, "select", "selection_sha256", field_of(projection, "selection_sha256"))
    require(digest_bytes(projection) == read_setup_record(documents["setup_record"])["source_projection_sha256"]
            and field_of(documents["selection"], "inventory_sha256") == digest_bytes(documents["inventory"])
            and digest_bytes(documents["criteria"]) == binding.APPROVED_CRITERIA_SHA256
            and digest_bytes(documents["allocation"]) == binding.APPROVED_ALLOCATION_SHA256, "w2_approval:digests")


def reopen(arguments: Any, documents: Mapping[str, bytes], psql: str, approved_destinations: str) -> SetupResult:
    """``open_setup`` with its live destination recompute refusing ``w2_cell_feasibility:setup``."""
    try:
        reopened = open_setup(work_root=custody_io.plain_root(arguments.work_root), psql_command=psql,
                              destinations_raw=documents["destinations"], setup_record_raw=documents["setup_record"])
    except SupplementError as error:
        if str(error) == _REOPEN_DESTINATIONS:
            fail(SETUP)
        raise
    require(seal_inputs.destinations_sha256(dict(reopened.destinations)) == approved_destinations, SETUP)
    return reopened


def cells_step(argv: Sequence[str]) -> dict[str, Any]:
    """Step 4b: the feasibility record, and the next exclusions when infeasible; prints digests, verdict and census."""
    arguments, approvals = step_arguments(
        argv, "cells", paths=(*CELLS_INPUTS, "work-root", "source-root", "psql"), texts=("iteration",),
        optional_paths=("cell-exclusions",), outputs=CELLS_OUTPUTS)
    custody_io.plain_root(arguments.work_root)
    source_root = custody_io.plain_root(arguments.source_root)
    psql = custody_io.executable(arguments.psql, "w2_custody:psql")
    documents = _inputs(arguments, CELLS_INPUTS)
    approved_documents(documents, approvals)
    consumed = consumed_exclusions(arguments, approvals, code="w2_cell_exclusions:shape")
    cohort.consumed_exclusions(documents["selection"], consumed)
    reopened = reopen(arguments, documents, psql, approvals["setup"]["destinations_sha256"])
    export_store_password(reopened)
    sources = read_projected_sources(source_root, documents["projection"],
                                     expected_projection_sha256=digest_bytes(documents["projection"]))
    result = cell_feasibility.assess(
        setup=reopened, catalog_raw=documents["catalog"], allocation_raw=documents["allocation"],
        criteria_raw=documents["criteria"], exposure_raw=documents["exposure"], inventory_raw=documents["inventory"],
        selection_raw=documents["selection"], expected_selection=digest_bytes(documents["selection"]),
        documents=sources, consumed_raw=consumed, iteration=arguments.iteration)
    write_exclusive(arguments.record_output, result.record)
    if result.exclusions is not None:
        write_exclusive(arguments.exclusions_output, result.exclusions)
    return {"cell_feasibility_sha256": result.cell_feasibility_sha256,
            "cell_exclusions_sha256": result.cell_exclusions_sha256,
            "census": dict(result.census), "iteration": arguments.iteration, "verdict": result.verdict}


STEPS: Mapping[str, Callable[[Sequence[str]], dict[str, Any]]] = {"cells": cells_step}
