"""Spend attempt 2's successor slot and keep its run inside the disposable database owner (W5 recovery spec 7.6).

W5REC-R6. Attempt 2's reservation is ``successor-1-<S1>.json`` (``w5_recovery_records.successor_slot``). It is
written in the same reservation ledger as attempt 1's ``primary-<P>.json``, by exclusive create, with schema
``cloe-w5-successor-reservation-v1``. It records the primary reservation's fields, plus index 1 and the recovery
decision's digest. Everything after the spend is the primary owner's unchanged code path. This module reuses
``w5_heldout_native_owner._run_custodied_guests``, ``run_owned_database`` and ``run_in_study_scope`` without editing
them, so attempt 2 differs from attempt 1 only in the slot it spends and in the plan's expected measurement digest.
"""

from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path
import re
from typing import Any

from retrieval_body_study_contracts import refuse
from retrieval_body_study_files import publish_pinned_root_member
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json, is_digest
from retrieval_w5_matched_inputs import require_match
from w5_docker_role_launcher import DatabaseAttachment
from w5_heldout_activation_decision import bind_primary_activation
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_native_owner import HeldOutDatabasePlan, _run_custodied_guests
from w5_heldout_prepare_primary import PreparedPrimary
from w5_heldout_primary_reservation import _PROTOCOL
from w5_heldout_reviewed_runtime import bind_reviewed_runtime
from w5_heldout_study_scope import run_in_study_scope
from w5_native_database_owner import run_owned_database
from w5_recovery_records import successor_slot

SUCCESSOR_RESERVATION_SCHEMA = "cloe-w5-successor-reservation-v1"
_HEX = re.compile(r"[0-9a-f]{64}\Z")


def reserve_successor(
    ledger: Path, *, ledger_identity: tuple[int, int], cohort_sha256: str, decision_sha256: str,
    runtime_sha256: str, recovery_decision_sha256: str,
) -> str:
    """Record attempt 2 before staging or reading any cohort inputs; the exclusive create spends the slot once."""
    for value in (cohort_sha256, decision_sha256, runtime_sha256):
        refuse(is_digest(value), "w5_successor:invalid_sha256")
    refuse(type(recovery_decision_sha256) is str and _HEX.fullmatch(recovery_decision_sha256) is not None,
           "w5_successor:invalid_sha256")
    record = canonical_bytes({
        "schema": SUCCESSOR_RESERVATION_SCHEMA, "protocol": _PROTOCOL, "cohort_sha256": cohort_sha256,
        "decision_sha256": decision_sha256, "runtime_sha256": runtime_sha256, "index": 1,
        "recovery_decision_sha256": recovery_decision_sha256,
    })
    publish_pinned_root_member(ledger, successor_slot(cohort_sha256), record, expected_identity=ledger_identity)
    return digest_bytes(record)


def prepare_successor(
    ledger: Path, *, decision_raw: bytes, expected_decision: str, runtime_envelope: bytes, review_receipt: bytes,
    expected_cohort: str, source: tuple[str, str], recovery_decision_sha256: str,
) -> PreparedPrimary:
    """``prepare_primary`` for attempt 2: the bound activation, runtime pins and the successor reservation digest."""
    activation = bind_primary_activation(
        decision_raw, expected_decision=expected_decision, runtime_envelope=runtime_envelope,
        review_receipt=review_receipt, expected_cohort=expected_cohort,
    )
    runtime = bind_reviewed_runtime(runtime_envelope, review_receipt, expected_cohort=activation.cohort_sha256,
                                    source=source)
    reservation = reserve_successor(
        ledger, ledger_identity=activation.ledger_identity, cohort_sha256=activation.cohort_sha256,
        decision_sha256=activation.decision_sha256, runtime_sha256=activation.runtime_envelope_sha256,
        recovery_decision_sha256=recovery_decision_sha256,
    )
    return PreparedPrimary(activation, runtime, reservation)


def run_heldout_successor_owner(
    *, ledger: Path, decision_raw: bytes, expected_decision: str, runtime_envelope: bytes, review_receipt: bytes,
    review_result: bytes, expected_cohort: str, source: tuple[str, str], database_plan: HeldOutDatabasePlan,
    engine: Mapping[str, Callable[..., Any]], await_database_ready: Callable[[DatabaseAttachment], None],
    provision_rank: Callable[..., Any], approval_root: Path, approve_rank: Callable[..., Any],
    bind_guest_controls: Callable[..., Any], close_scope: Callable[..., Any], docker: Path, socket: Path,
    wait_timeout: int, controller_timeout: int, recovery_decision_sha256: str, evidence_root: Path | None = None,
):
    """``run_heldout_primary_owner`` for attempt 2: authenticate, spend the successor slot, then run unchanged."""
    require_match(type(database_plan) is HeldOutDatabasePlan, "w5_heldout_owner_plan_type")
    reviewed = bind_reviewed_runtime(runtime_envelope, review_receipt, expected_cohort=expected_cohort, source=source)
    require_match(digest_json(asdict(database_plan)) == reviewed.pins["owner_plan"], "w5_heldout_owner_plan")
    require_match(digest_bytes(review_result) == reviewed.review_result_sha256, "w5_heldout_owner_review_artifact")
    custody = private_authority_backing(approval_root)
    require_match(not custody.overlaps(private_authority_backing(ledger)), "w5_authority_ledger_overlap")
    prepared = prepare_successor(
        ledger, decision_raw=decision_raw, expected_decision=expected_decision, runtime_envelope=runtime_envelope,
        review_receipt=review_receipt, expected_cohort=expected_cohort, source=source,
        recovery_decision_sha256=recovery_decision_sha256,
    )

    def run_guests(database: DatabaseAttachment):
        def body():
            offer = provision_rank(prepared, database)
            return _run_custodied_guests(
                prepared=prepared, custody=custody, offer=offer, ledger=ledger, approval_root=approval_root,
                database=database, database_plan=database_plan, engine=engine, approve_rank=approve_rank,
                bind_guest_controls=bind_guest_controls, docker=docker, socket=socket, wait_timeout=wait_timeout,
                controller_timeout=controller_timeout, evidence_root=evidence_root,
            )

        return run_in_study_scope(database, body, close_scope=close_scope)

    return run_owned_database(
        engine=engine, image=database_plan.image, phase=database_plan.phase, args=database_plan.command,
        approved_args_sha256=database_plan.command_sha256, environment=database_plan.environment,
        await_ready=await_database_ready, run_rehearsal=run_guests,
    )
