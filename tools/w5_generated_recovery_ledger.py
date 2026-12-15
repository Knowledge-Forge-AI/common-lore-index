"""Generated reservation and recovery ledgers for generated diagnostics (ADR 0244; recovery spec section 5.4).

NATIVE10-C, R5b and R6 tests and R7's wiring meet the section 5.4 preconditions in generated form: a fresh
reservation ledger holding ``primary-<Pg>.json`` (written by the existing ``reserve_primary``), and a fresh
recovery ledger holding three O0 records, any superseding records, and disposition-1, every one written through
the validating writer. Values are deterministic digests of the generated cohort. There is no precondition bypass.
"""

from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path

from retrieval_w5_matched_inputs import require_match
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_primary_reservation import reserve_primary
from w5_recovery_ledger import refuse_qualification_home, write_recovery_record
from w5_recovery_records import (
    ATTEMPT_1_RECORD, CANDIDATE_COMMIT, DISPOSITION_1, EXPOSURE_CLASSES, INCOMPLETE_TECHNICAL, LAUNCHER,
    MAX_SUPERSESSIONS, O0_KINDS, O0_SCHEMAS, PROVENANCE, DISPOSITION_SCHEMA, o0_name, reservation_slot,
)


@dataclass(frozen=True, slots=True)
class GeneratedLedgers:
    reservation_identity: tuple[int, int]
    recovery_identity: tuple[int, int]
    primary_sha256: str
    o0_sha256: Mapping[str, str]
    disposition_1_sha256: str | None


def _value(cohort_sha256: str, label: str) -> str:
    return hashlib.sha256(f"cloe-w5-generated-recovery-ledger\n{label}\n{cohort_sha256}\n".encode("ascii")).hexdigest()


def _o0_record(kind: str, cohort_sha256: str, plan: str) -> dict[str, object]:
    terminal = _value(cohort_sha256, "terminal")
    body: dict[str, object]
    if kind == LAUNCHER:
        body = {"launcher_sha256": _value(cohort_sha256, "launcher"),
                "run_record_sha256": _value(cohort_sha256, "run-record"),
                "exported_members": [{"member": f"shared-rank-authority/terminal-{plan}.json", "sha256": terminal}],
                "supervisor_removed": True, "residual_journal": "none"}
    elif kind == PROVENANCE:
        body = {"approval_pin_sha256": plan, "terminal_name_sha256": plan, "report_plan_sha256": plan,
                "matched": True, "run_record_names_approved_image": True, "run_record_names_approved_wheel": True}
    else:
        body = {"scanned_member_sha256s": sorted([terminal, _value(cohort_sha256, "outbox")]),
                "class_counts": dict.fromkeys(EXPOSURE_CLASSES, 0)}
    return {"schema": O0_SCHEMAS[kind], **body}


def _fresh(root: Path) -> tuple[int, int]:
    require_match(isinstance(root, Path), "w5_generated_recovery_root")
    refuse_qualification_home(root)
    backing = private_authority_backing(root)
    require_match(not os.listdir(root), "w5_generated_recovery_root_not_empty")
    return backing.identity


def build_generated_ledgers(
    reservation_root: Path, recovery_root: Path, *, cohort_sha256: str,
    supersessions: Mapping[str, int] | None = None, disposition_1: bool = True,
) -> GeneratedLedgers:
    """Populate two fresh, private, separate roots; ``supersessions`` maps an O0 kind to its count (0 to 3)."""
    counts = dict(supersessions or {})
    require_match(set(counts) <= set(O0_KINDS) and all(type(value) is int and 0 <= value <= MAX_SUPERSESSIONS
                                                       for value in counts.values()), "w5_generated_supersessions")
    reservation, recovery = _fresh(reservation_root), _fresh(recovery_root)
    require_match(not private_authority_backing(reservation_root).overlaps(private_authority_backing(recovery_root)),
                  "w5_generated_recovery_root_overlap")
    primary = reserve_primary(
        reservation_root, ledger_identity=reservation, cohort_sha256=cohort_sha256,
        decision_sha256="sha256:" + _value(cohort_sha256, "decision"),
        runtime_sha256="sha256:" + _value(cohort_sha256, "runtime"),
    )
    require_match(sorted(os.listdir(reservation_root)) == [reservation_slot(cohort_sha256)],
                  "w5_generated_reservation_census")
    plan = _value(cohort_sha256, "plan")
    latest: dict[str, str] = {}
    for kind in O0_KINDS:
        record = _o0_record(kind, cohort_sha256, plan)
        latest[kind] = write_recovery_record(recovery_root, o0_name(kind, cohort_sha256), record,
                                             identity=recovery, cohort_sha256=cohort_sha256)
        for index in range(1, counts.get(kind, 0) + 1):
            superseding = {**record, "supersedes_sha256": latest[kind], "reason": f"generated correction {index}"}
            latest[kind] = write_recovery_record(recovery_root, o0_name(kind, cohort_sha256, index), superseding,
                                                 identity=recovery, cohort_sha256=cohort_sha256)
    first = None
    if disposition_1:
        refs = {kind: {"name": o0_name(kind, cohort_sha256, counts.get(kind, 0)), "sha256": latest[kind]}
                for kind in O0_KINDS}
        first = write_recovery_record(recovery_root, DISPOSITION_1, {
            "schema": DISPOSITION_SCHEMA, "reservation_slot": reservation_slot(cohort_sha256),
            "candidate_commit": CANDIDATE_COMMIT, "attempt_record": ATTEMPT_1_RECORD,
            "classification": INCOMPLETE_TECHNICAL, "exposure": "none", "o0_records": refs,
        }, identity=recovery, cohort_sha256=cohort_sha256)
    return GeneratedLedgers(reservation, recovery, primary, latest, first)

