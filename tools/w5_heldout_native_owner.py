"""Keep a reviewed held-out run inside the disposable database owner."""

from collections.abc import Callable, Mapping
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from retrieval_supplement_primitives import digest_bytes, digest_json
from retrieval_w5_matched_inputs import InputCommitment, require_match
from retrieval_w5_matched_launch import MatchedRuntimeWitness
from w5_docker_native_study import run_docker_native_study
from w5_docker_role_launcher import DatabaseAttachment
from w5_heldout_authority_channel import (
    HeldOutApprovalPins,
    bind_authority_backings,
    private_authority_backing,
    read_rank_approval,
)
from w5_heldout_owner_lease import HeldOutOwnerLease, bind_heldout_owner_lease
from w5_heldout_prepare_primary import PreparedPrimary, prepare_primary
from w5_heldout_reviewed_runtime import bind_reviewed_runtime
from w5_heldout_study_scope import ScopeClosure, run_in_study_scope
from w5_native_database_owner import run_owned_database
from w5_native_model_runner import ModelInputPins
from w5_native_role_host import HostRuntime
from w5_postgres_grade_transition import StudyDatabase
from w5_retirement_attachment_draft import Endpoint, observe_endpoint


@dataclass(frozen=True, slots=True)
class HeldOutDatabasePlan:
    image: str
    phase: str
    command: tuple[str, ...]
    command_sha256: str
    environment: tuple[str, ...]
    postgres_port: int
    postgres_uid: int
    sdk_image: str
    guest_uid: int
    guest_gid: int


@dataclass(frozen=True, slots=True)
class HeldOutRankOffer:
    database_route: StudyDatabase
    role_roots: Mapping[str, Mapping[str, Path]]
    rank_raw: bytes
    rank_template: tuple[str, ...]
    commitment: InputCommitment
    observed_runtime: MatchedRuntimeWitness
    catalog_identity: str


@dataclass(frozen=True, slots=True)
class HeldOutRankObservation:
    rank_raw: bytes
    endpoint: Endpoint
    database_route: StudyDatabase
    catalog_identity: str
    guest_backings: tuple[tuple[str, str, tuple[int, int]], ...]


@dataclass(frozen=True, slots=True)
class HeldOutGuestControls:
    role_bootstrap_sha256: str
    model_bootstrap: bytes
    model_pins: ModelInputPins
    worker_source_closure: Mapping[str, str]
    attempt_id: str
    issue_admission: Callable[..., Any]
    await_grade_authorization: Callable[..., Any]
    load_grade_plan: Callable[..., Any]
    load_grade_template: Callable[..., Any]
    reviewed_grade_source: str
    reviewed_grade_owner: tuple[int, int]


def run_heldout_primary_owner(
    *,
    ledger: Path, decision_raw: bytes, expected_decision: str, runtime_envelope: bytes,
    review_receipt: bytes, review_result: bytes, expected_cohort: str, source: tuple[str, str],
    database_plan: HeldOutDatabasePlan, engine: Mapping[str, Callable[..., Any]],
    await_database_ready: Callable[[DatabaseAttachment], None],
    provision_rank: Callable[[PreparedPrimary, DatabaseAttachment], HeldOutRankOffer],
    approval_root: Path, approve_rank: Callable[[HeldOutRankObservation], HeldOutApprovalPins],
    bind_guest_controls: Callable[[PreparedPrimary, HeldOutOwnerLease], HeldOutGuestControls],
    close_scope: Callable[[DatabaseAttachment], ScopeClosure],
    docker: Path, socket: Path, wait_timeout: int, controller_timeout: int, evidence_root: Path | None = None,
):
    """Spend once, provision the database, close its study scope directly and return after verified teardown.

    ``evidence_root`` reaches the sequential supervisor, which persists the rank journal there before teardown.
    """
    prepared, custody = _prepare_custodied_primary(
        ledger=ledger, decision_raw=decision_raw, expected_decision=expected_decision,
        runtime_envelope=runtime_envelope, review_receipt=review_receipt, review_result=review_result,
        expected_cohort=expected_cohort, source=source, database_plan=database_plan, approval_root=approval_root,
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


def _prepare_custodied_primary(
    *, ledger, decision_raw, expected_decision, runtime_envelope, review_receipt,
    review_result, expected_cohort, source, database_plan, approval_root,
):
    """Authenticate the owner and reserve against the private host roots."""
    require_match(type(database_plan) is HeldOutDatabasePlan, "w5_heldout_owner_plan_type")
    owner_identity = digest_json(asdict(database_plan))
    reviewed = bind_reviewed_runtime(runtime_envelope, review_receipt, expected_cohort=expected_cohort, source=source)
    require_match(owner_identity == reviewed.pins["owner_plan"], "w5_heldout_owner_plan")
    require_match(digest_bytes(review_result) == reviewed.review_result_sha256, "w5_heldout_owner_review_artifact")
    custody = private_authority_backing(approval_root)
    require_match(not custody.overlaps(private_authority_backing(ledger)), "w5_authority_ledger_overlap")
    prepared = prepare_primary(
        ledger, decision_raw=decision_raw, expected_decision=expected_decision,
        runtime_envelope=runtime_envelope, review_receipt=review_receipt,
        expected_cohort=expected_cohort, source=source,
    )
    return prepared, custody


def _run_custodied_guests(
    *, prepared, custody, offer, ledger, approval_root, database, database_plan, engine,
    approve_rank, bind_guest_controls, docker, socket, wait_timeout, controller_timeout,
    verify_outer_authority=None, evidence_root=None,
):
    """Bind approved guest controls inside an already owned disposable database."""
    require_match(type(offer) is HeldOutRankOffer, "w5_heldout_owner_rank_offer")
    mounts = MappingProxyType({role: MappingProxyType(dict(paths)) for role, paths in offer.role_roots.items()})

    def observe_authority_backings():
        return bind_authority_backings(
            ledger, approval_root, mounts, ledger_identity=prepared.activation.ledger_identity,
        )

    outer_backings = None if verify_outer_authority is None else verify_outer_authority(mounts)
    backings = observe_authority_backings()
    require_match(backings.custody == custody, "w5_heldout_owner_authority_drift")

    def observe_owned_endpoint() -> Endpoint:
        return observe_endpoint(
            database, inspect=engine["inspect"], port=database_plan.postgres_port,
            postgres_uid=database_plan.postgres_uid,
        )

    endpoint = observe_owned_endpoint()
    pins = approve_rank(HeldOutRankObservation(
        offer.rank_raw, endpoint, offer.database_route, offer.catalog_identity, backings.guest_identities,
    ))
    require_match(type(pins) is HeldOutApprovalPins, "w5_heldout_owner_rank_approval")
    require_match(observe_authority_backings() == backings, "w5_heldout_owner_authority_drift")
    approval = read_rank_approval(
        approval_root, measured=backings.custody, expected_rank=pins.rank_sha256,
        expected_retirement=pins.retirement_sha256,
    )
    runtime = HostRuntime(
        database_plan.sdk_image, database_plan.phase, database_plan.guest_uid,
        database_plan.guest_gid, database.identifier,
    )
    lease, retirement = bind_heldout_owner_lease(
        prepared, runtime=runtime, database=database, database_route=offer.database_route,
        postgres_port=database_plan.postgres_port, postgres_uid=database_plan.postgres_uid,
        role_roots=mounts, owner_plan_sha256=digest_json(asdict(database_plan)).removeprefix("sha256:"),
        rank_raw=offer.rank_raw, rank_template=offer.rank_template, expected_rank=approval.rank_sha256,
        commitment=offer.commitment, observed_runtime=offer.observed_runtime,
        retirement_raw=approval.retirement_raw, expected_retirement=approval.retirement_sha256,
        retirement_scope_raw=approval.retirement_scope_raw, endpoint=endpoint,
        observe_endpoint=observe_owned_endpoint, catalog_identity=offer.catalog_identity,
    )
    controls = bind_guest_controls(prepared, lease)
    require_match(type(controls) is HeldOutGuestControls, "w5_heldout_owner_controls")
    require_match(observe_authority_backings() == backings, "w5_heldout_owner_authority_drift")
    if verify_outer_authority is not None:
        require_match(verify_outer_authority(mounts) == outer_backings, "w5_qualification_outer_backing_drift")
    return run_docker_native_study(
        owned_runtime=nullcontext(lease), docker=docker, socket=socket,
        bootstrap_sha256=controls.role_bootstrap_sha256,
        model_bootstrap=controls.model_bootstrap, model_pins=controls.model_pins,
        wait_timeout=wait_timeout, controller_timeout=controller_timeout,
        worker_source_closure=controls.worker_source_closure, attempt_id=controls.attempt_id,
        issue_admission=controls.issue_admission, catalog_identity=offer.catalog_identity,
        await_grade_authorization=controls.await_grade_authorization, load_grade_plan=controls.load_grade_plan,
        load_grade_template=controls.load_grade_template, reviewed_grade_source=controls.reviewed_grade_source,
        reviewed_grade_owner=controls.reviewed_grade_owner, retirement_runtime=retirement,
        prepared_primary=prepared, evidence_root=evidence_root,
    )
