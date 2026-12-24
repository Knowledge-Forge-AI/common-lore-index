"""Prepare and review generated publications inside one disposable owner."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from common_lore_index.ops.config_local import (
    load_graph_registry_config_home,
    local_graph_binding,
)
from retrieval_supplement_primitives import digest_bytes, digest_json
from retrieval_w5_matched_inputs import require_match
from w5_generated_sqlite_lease import hold_generated_sqlite_snapshot
from w5_heldout_authority_channel import HeldOutApprovalPins
from w5_heldout_native_owner import (
    HeldOutDatabasePlan,
    HeldOutRankObservation,
    _prepare_custodied_primary,
    _run_custodied_guests,
)
from w5_heldout_reviewed_runtime import RUNTIME_SCHEMA_V1, bind_reviewed_runtime
from w5_heldout_study_scope import run_in_study_scope
from w5_native_database_owner import run_owned_database
from w5_native_qualification_authority import require_native_qualification_commitment
from w5_native_qualification_model_admission import (
    bind_native_qualification_model_admission,
)
from w5_native_qualification_provision import (
    bind_native_qualification_provisioner,
    prepare_qualification_publication,
)
from w5_postgres_grade_transition import StudyDatabase
from w5_retirement_attachment_draft import Endpoint, observe_endpoint


@dataclass(frozen=True, slots=True)
class QualificationScope:
    source: tuple[str, str]
    owner_plan_sha256: str
    cohort_sha256: str
    catalog_identity: str


@dataclass(frozen=True, slots=True)
class PublicationObservation:
    scope: QualificationScope
    database_route: StudyDatabase
    endpoint: Endpoint
    recipe_sha256: str
    catalog_sha256: str


@dataclass(frozen=True, slots=True)
class QualificationApproval:
    decision_raw: bytes
    expected_decision: str
    runtime_envelope: bytes
    review_receipt: bytes
    review_result: bytes
    ledger: Path
    approval_root: Path
    approve_rank: Callable[[HeldOutRankObservation], HeldOutApprovalPins]
    approve_model: Callable[[str, str], bool]
    approve_grade: Callable[[str, str, str], str]
    verify_outer_authority: Callable | None = None


def run_generated_native_qualification(
    *, fixture, root, source, confirm_preparation, approve_runtime, database_plan: HeldOutDatabasePlan,
    engine, publisher, catalog_identity, programs, release, measure_guest_owners,
    model_bootstrap, model_pins, worker_source_closure, attempt_id,
    docker, socket, wait_timeout, controller_timeout, close_scope, evidence_root=None, expected_measurement_sha256=None,
):
    """Review measured generated publications before reservation and rank admission.

    ``close_scope`` drops and directly queries the study catalog and logins on every exit, while the
    database container still runs. ``evidence_root`` is the outer envelope's one writable bind, where the
    sequential supervisor persists the rank journal before teardown (W5 recovery spec section 3.3).

    W5REC-R7: the scope's cohort is the fixture's own generated commitment (one of the two the authority accepts),
    and ``expected_measurement_sha256``, when given, is issued in the rank plan (spec sections 3.1 and 8.3).
    """
    require_native_qualification_commitment(fixture.inputs.commitment)
    require_match(type(database_plan) is HeldOutDatabasePlan and database_plan.phase == attempt_id, "w5_qualification_phase")
    scope = QualificationScope(source, digest_json(asdict(database_plan)), digest_json(asdict(fixture.inputs.commitment)),
                               catalog_identity)
    require_match(confirm_preparation(scope) is True, "w5_qualification_preparation")
    config = load_graph_registry_config_home(fixture.mounts["rank"]["/publications"] / "sqlite-local")
    graph, = config.graphs

    def after_database_start(database):
        return run_in_study_scope(database, lambda: qualify(database), close_scope=close_scope)

    def qualify(database):
        publication = prepare_qualification_publication(
            fixture=fixture, root=root, database=database, inspect=engine["inspect"],
            publisher=publisher, catalog_identity=catalog_identity,
        )

        def observe():
            return observe_endpoint(database, inspect=engine["inspect"], port=database_plan.postgres_port,
                                    postgres_uid=database_plan.postgres_uid)

        with hold_generated_sqlite_snapshot(
            fixture.sqlite_database, local_graph_binding(graph), guest_uid=database_plan.guest_uid,
            guest_gid=database_plan.guest_gid, expected_run=fixture.sqlite_run, expected_generation=fixture.sqlite_generation,
        ) as verify_snapshot:
            observation = PublicationObservation(
                scope, publication.route, observe(), digest_bytes(publication.files.recipe),
                digest_bytes(publication.files.catalog),
            )
            approval = approve_runtime(observation)
            require_match(type(approval) is QualificationApproval, "w5_qualification_approval")
            require_match(observe() == observation.endpoint and verify_snapshot() is True, "w5_qualification_publication_drift")
            reviewed = bind_reviewed_runtime(
                approval.runtime_envelope, approval.review_receipt, expected_cohort=scope.cohort_sha256, source=source,
            )
            # Qualification stays on the v1 envelope, whose recipe pin the publication observation must meet.
            require_match(reviewed.schema == RUNTIME_SCHEMA_V1, "w5_qualification_runtime_schema")
            require_match(reviewed.pins["publication_recipe"] == observation.recipe_sha256, "w5_qualification_publication_pin")
            prepared, custody = _prepare_custodied_primary(
                ledger=approval.ledger, decision_raw=approval.decision_raw, expected_decision=approval.expected_decision,
                runtime_envelope=approval.runtime_envelope, review_receipt=approval.review_receipt,
                review_result=approval.review_result, expected_cohort=scope.cohort_sha256, source=source,
                database_plan=database_plan, approval_root=approval.approval_root,
            )
            issue_admission = bind_native_qualification_model_admission(
                attempt_id=attempt_id, worker_source_closure=worker_source_closure,
                confirm_model_authorization=approval.approve_model,
            )
            provision, bind_controls = bind_native_qualification_provisioner(
                fixture=fixture, database_plan=database_plan, publication=publication, catalog_identity=catalog_identity,
                programs=programs, release=release, measure_guest_owners=measure_guest_owners, approve_grade=approval.approve_grade,
                model_bootstrap=model_bootstrap, model_pins=model_pins, worker_source_closure=worker_source_closure,
                attempt_id=attempt_id, issue_admission=issue_admission,
                expected_measurement_sha256=expected_measurement_sha256,
            )
            offer = provision(prepared, database)
            require_match(observe() == observation.endpoint and verify_snapshot() is True, "w5_qualification_publication_drift")
            result = _run_custodied_guests(
                prepared=prepared, custody=custody, offer=offer, ledger=approval.ledger, approval_root=approval.approval_root,
                database=database, database_plan=database_plan, engine=engine, approve_rank=approval.approve_rank,
                bind_guest_controls=bind_controls, docker=docker, socket=socket,
                wait_timeout=wait_timeout, controller_timeout=controller_timeout,
                verify_outer_authority=approval.verify_outer_authority, evidence_root=evidence_root,
            )
            require_match(verify_snapshot() is True, "w5_qualification_sqlite_snapshot")
            return result

    return run_owned_database(
        engine=engine, image=database_plan.image, phase=database_plan.phase, args=database_plan.command,
        approved_args_sha256=database_plan.command_sha256, environment=database_plan.environment,
        await_ready=lambda _database: None, run_rehearsal=after_database_start,
    )
