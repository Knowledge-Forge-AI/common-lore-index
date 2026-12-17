"""The section 5.4 ledger state machine of the W5 preflight diagnostic, on R4b's and R4c's validators (ADR 0244).

``diagnostic_preconditions`` is what the diagnostic entry point checks before it starts, and again before it records:

- the reservation ledger holds ``primary-<P>.json`` and no ``successor-`` slot;
- the recovery ledger loads under every R4b and R4c rule, so its O0 records, their supersessions and disposition-1
  (which must name the latest O0 record of each kind) are all re-validated;
- it holds disposition-1, no decision and no disposition later than disposition-1 (O6, or O9, which needs a decision);
- every earlier diagnostic exists (the loader requires indexes 1..n-1) and n is at most four.

Generated diagnostics meet the same preconditions on ledgers from ``w5_generated_recovery_ledger``; there is no bypass.
``record_diagnostic`` re-checks them and writes ``w5r-diagnostic-<n>-<Dn>.json`` through the validating writer, which
also refuses a diagnostic after the decision or out of order. Terminal dispositions (O6) are written by the operator
through the same writer (section 7.4.2); nothing here writes one.
"""

from collections.abc import Mapping
import os
from pathlib import Path
from typing import Any

from retrieval_w5_matched_inputs import require_match
from w5_heldout_authority_channel import private_authority_backing
from w5_recovery_ledger import bind_recovery_root, load_recovery_ledger, refuse_qualification_home, write_recovery_record
from w5_recovery_records import (
    ATTEMPT_2_DISPOSITION, MAX_DIAGNOSTICS, TERMINAL_DISPOSITION, diagnostic_name, reservation_slot,
)


def _reservation_census(root: Path, identity: tuple[int, int], cohort_sha256: str) -> None:
    require_match(isinstance(root, Path), "w5_diagnostic_reservation_root")
    refuse_qualification_home(root)
    require_match(private_authority_backing(root).identity == identity, "w5_diagnostic_reservation_drift")
    names = os.listdir(root)
    require_match(reservation_slot(cohort_sha256) in names, "w5_diagnostic_primary_missing")
    require_match(not any(name.startswith("successor-") for name in names), "w5_diagnostic_successor_present")


def diagnostic_preconditions(
    *, reservation_root: Path, reservation_identity: tuple[int, int], recovery_root: Path,
    recovery_identity: tuple[int, int], cohort_sha256: str,
) -> int:
    """Check every section 5.4 precondition and return n, the index the next diagnostic takes."""
    _reservation_census(reservation_root, reservation_identity, cohort_sha256)
    backing = bind_recovery_root(recovery_root, others=(reservation_root,))
    require_match(backing.identity == recovery_identity, "w5_recovery_root_drift")
    ledger = load_recovery_ledger(recovery_root, identity=recovery_identity, cohort_sha256=cohort_sha256)
    require_match(ledger.disposition_1 is not None, "w5_recovery_disposition_1_missing")
    require_match(ledger.decision is None, "w5_recovery_diagnostic_after_decision")
    require_match(TERMINAL_DISPOSITION not in ledger.members and ATTEMPT_2_DISPOSITION not in ledger.members,
                  "w5_recovery_closed")
    index = len(ledger.diagnostics) + 1
    require_match(index <= MAX_DIAGNOSTICS, "w5_diagnostic_cap_reached")
    return index


def record_diagnostic(
    record: Mapping[str, Any], *, reservation_root: Path, reservation_identity: tuple[int, int], recovery_root: Path,
    recovery_identity: tuple[int, int], cohort_sha256: str,
) -> str:
    """Write diagnostic n once the run is over: the preconditions again, then the validating writer; return its hex."""
    index = diagnostic_preconditions(
        reservation_root=reservation_root, reservation_identity=reservation_identity, recovery_root=recovery_root,
        recovery_identity=recovery_identity, cohort_sha256=cohort_sha256,
    )
    require_match(isinstance(record, Mapping) and record.get("index") == index, "w5_diagnostic_index")
    return write_recovery_record(recovery_root, diagnostic_name(index, cohort_sha256), record,
                                 identity=recovery_identity, cohort_sha256=cohort_sha256)
