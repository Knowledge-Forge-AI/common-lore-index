"""Provision the operational held-out run inside the disposable PostgreSQL owner.

Provisional infrastructure (ADR 0233): the owned cluster is bootstrapped with a setup-only publisher login and
separate ``NOLOGIN`` rank and grade roles, fresh role roots are allocated, and the catalog is published through
one ``CatalogPublisher`` seam. The publisher login is retired before the rank offer. Both study guests stay
stopped: the caller's Docker-quiet gate brackets this step, rank is admitted only after the lease binds the
maintainer-approved plan, and grade controls are released only after the maintainer's grade approval.
On every exit ``close_scope`` drops the study catalog and logins and queries their absence directly.

``require_available`` runs before the primary slot is spent. It verifies the launch manifest's provisioning
record against the reviewed v2 envelope (input commitment, publication inputs, role sources, release archive and
wheel, and the shared model identity check), the private empty role root and the phase, requires a bound catalog
publisher and a bound role-program stager (``w5_heldout_role_programs``), and runs the stager's ``verify`` over
every pinned origin member. In ``provision_rank`` the stager installs the rank capsule and the model after the
bootstrap and before publication and rank binding; the published recipe and profile must carry the pinned graphs
and fixed projection parameters (``w5_heldout_publication_inputs``) before the publisher is retired. The grade
program is staged only after the maintainer's grade approval matched (the deferred grade release).
After provisioning, the rank disclosure (rank observation v4) is checked to reproduce the issued plan and its
command template through the maintainer's own computation before the observation is published; the grade
disclosure (grade observation v3) is checked the same way against the issued grade plan.

CALLER6: ``require_available`` also verifies the PostgreSQL runtime archive at the record's ``archive_path``
against the ``oci_archive`` pin, the owner plan's image, account and environment, and the loaded image's
inspection (``w5_heldout_release_identity.verify_runtime_archive``, through the bound ``inspect_image``), before
the role-program stager's ``verify`` (which checks the release wheel directly). In the grade disclosure, after the
transition and before the grade approval is requested, the owner runs one fresh read-only query on the supervised
study route for the ranking login's state (``observe_rank_retirement``) and binds the two booleans to the
maintainer-approved retirement digest the caller passes to ``bind_guest_controls``; a false boolean or a failed
query refuses there, after the spend, so the scope closes and no grade plan or pending control is written.
Cohort-neutral: no test support and no qualification module is imported.
"""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from functools import partial
import os
from pathlib import Path
import re
from secrets import token_hex
from time import monotonic, sleep
from types import MappingProxyType
from typing import Any

from retrieval_supplement_primitives import digest_json
from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from w5_docker_role_launcher import DatabaseAttachment
from w5_generated_postgres_bootstrap import BOOTSTRAP_ROUTE, GeneratedCredentials, prepare_generated_postgres
from w5_generated_rank_admission import admit_generated_rank, retire_generated_publisher
from w5_generated_role_roots import allocate_generated_role_roots
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_model_admission import bind_heldout_model_admission, require_reviewed_model
from w5_heldout_native_owner import HeldOutDatabasePlan, HeldOutGuestControls, HeldOutRankOffer
from w5_heldout_operational_caller import OperationalProvisioner
from w5_heldout_grade_disclosure import GradeDisclosure, disclose_grade, witness_retirement
from w5_heldout_grade_plan import compute_grade_plan
from w5_heldout_operational_provisioning import OperationalProvisioning, verify_reviewed_provisioning
from w5_heldout_prepare_primary import PreparedPrimary
from w5_heldout_publication_inputs import check_published_files, publication_inputs_record
from w5_heldout_rank_disclosure import RankDisclosure, disclose_rank
from w5_heldout_rank_plan import compute_rank_plan
from w5_heldout_release_identity import verify_runtime_archive
from w5_heldout_reviewed_runtime import ReviewedRuntime
from w5_heldout_role_programs import OperationalRoleStager
from w5_heldout_role_provision import HeldOutPublication, HeldOutRoleWorld, bind_heldout_role_provisioner
from w5_heldout_role_staging import ObservedGuestOwnership, bind_heldout_grade_release, stage_heldout_rank
from w5_heldout_study_scope import StudyScopeCloser, await_admin_ready
from w5_native_control_issuer import PublicationFiles
from w5_native_postgres_supervision import bind_postgres_supervision
from w5_postgres_grade_transition import StudyDatabase, verify_admin_route
from retrieval_w5_matched_authority import SplitRuntimeAuthority
from retrieval_w5_matched_rank_plan import ranking_plan_identity


@dataclass(frozen=True, slots=True)
class OperationalCatalog:
    """What the catalog publisher staged: the evaluator commitment, role grants and publication files."""

    commitment: InputCommitment
    database_roles: Mapping[str, Any]
    files: PublicationFiles


CatalogPublisher = Callable[..., OperationalCatalog]
_REQUEST = re.compile(r"sha256:[0-9a-f]{64}\Z")


def observe_rank_retirement(connection, rank_login: str) -> tuple[bool, bool]:
    """One read-only query: is the ranking login present once and unable to log in, and has it no session left."""
    row = connection.execute("""
        SELECT (SELECT pg_catalog.count(*) FROM pg_catalog.pg_roles WHERE rolname = %s) = 1
               AND NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = %s AND rolcanlogin),
               NOT EXISTS (SELECT FROM pg_catalog.pg_stat_activity WHERE usename = %s)
    """, (rank_login, rank_login, rank_login)).fetchone()
    require_match(type(row) is tuple and len(row) == 2 and all(type(value) is bool for value in row),
                  "w5_heldout_operational_retirement_query")
    return row[0], row[1]


def _require_roles_root(path: Path) -> None:
    require_match(isinstance(path, Path), "w5_heldout_operational_roles_root")
    private_authority_backing(path)
    require_match(not os.listdir(path), "w5_heldout_operational_roles_root")


def bind_operational_provisioner(
    *, database_plan: HeldOutDatabasePlan, engine: Mapping[str, Callable[..., Any]],
    provisioning: OperationalProvisioning | None, publish_catalog: CatalogPublisher | None,
    measure_guest_owners: Callable[..., Any] | None, role_programs: OperationalRoleStager | None = None,
    inspect_image: Callable[[str], bytes] | None = None, supervise=bind_postgres_supervision, timeout: int = 20,
    now: Callable[[], float] = monotonic, pause: Callable[[float], None] = sleep,
    expected_measurement_sha256: str | None = None,
) -> OperationalProvisioner:
    """Bind the operational provisioner; every unavailable input refuses before the primary slot is spent.

    The successor passes its recovery decision's expected measurement digest; the issued and recomputed rank plans
    then carry it (W5 recovery spec 7.6, ruling H5).
    """
    require_match(type(database_plan) is HeldOutDatabasePlan, "w5_heldout_operational_plan")
    plan = database_plan
    state: dict[str, Any] = {}
    close_scope = StudyScopeCloser(engine["inspect"], plan.postgres_port, plan.postgres_uid, timeout=timeout,
                                   supervise=supervise, now=now, pause=pause)

    def measure(runtime, mounts) -> ObservedGuestOwnership:
        # Called by the role provisioner inside ``provision_rank``, after publication and publisher retirement.
        require_match("world" in state and "owners" not in state and runtime.database == state["database"],
                      "w5_heldout_operational_owner_order")
        assert measure_guest_owners is not None
        owners = measure_guest_owners(runtime, mounts)
        require_match(type(owners) is ObservedGuestOwnership, "w5_heldout_operational_owners")
        state["owners"] = owners
        return owners

    def observed_owners() -> ObservedGuestOwnership:
        require_match("owners" in state, "w5_heldout_operational_owner_order")
        return state["owners"]

    def require_available(reviewed: ReviewedRuntime) -> None:
        """Verify the provisioning record and every staged origin against the reviewed envelope, before the spend."""
        require_match(type(provisioning) is OperationalProvisioning and callable(measure_guest_owners),
                      "w5_heldout_operational_provisioning_unavailable")
        assert provisioning is not None
        require_match(type(reviewed) is ReviewedRuntime and "reviewed" not in state,
                      "w5_heldout_operational_reviewed_runtime")
        verify_reviewed_provisioning(provisioning, reviewed)
        require_match(callable(inspect_image), "w5_heldout_operational_release_identity_unavailable")
        assert inspect_image is not None
        verify_runtime_archive(provisioning.archive_path, reviewed.pins["oci_archive"], plan, inspect_image)
        _require_roles_root(provisioning.roles_root)
        require_match(provisioning.attempt_id == plan.phase, "w5_heldout_operational_phase")
        require_match(publish_catalog is not None, "w5_heldout_operational_catalog_publisher_unavailable")
        # The rank and grade program trees and the model artifacts must be staged on the fresh role roots before
        # rank controls are issued; without a stager the issuer would refuse after the spend.
        require_match(type(role_programs) is OperationalRoleStager, "w5_heldout_operational_role_programs_unavailable")
        assert role_programs is not None
        role_programs.verify(reviewed)
        state["reviewed"] = reviewed
        if "binders" not in state:
            state["binders"] = bind_heldout_role_provisioner(
                database_plan=plan, catalog_identity=provisioning.catalog_identity, programs=provisioning.programs,
                release=provisioning.release, measure_guest_owners=measure,
                model_bootstrap=provisioning.model_bootstrap, model_pins=provisioning.model_pins,
                worker_source_closure=provisioning.worker_source_closure, attempt_id=provisioning.attempt_id,
                bind_grade_release=grade_release,
                stage_rank=partial(stage_heldout_rank, expected_measurement_sha256=expected_measurement_sha256),
            )

    def grade_release(**kwargs):
        """The held_out grade release with the deferred grade program and the owner-side grade disclosure."""
        assert role_programs is not None
        deferred = role_programs.grade_program(mounts=kwargs["mounts"], guest_uid=plan.guest_uid,
                                               guest_gid=plan.guest_gid)
        return bind_heldout_grade_release(**kwargs, deferred_program=deferred, disclose=disclose)

    def disclose(*, plan_sha256: str, configuration, **digests: str) -> None:
        """Check the grade disclosure reproduces the issued grade plan before the caller publishes it."""
        require_match("disclosure" in state and "grade" not in state, "w5_heldout_operational_owner_order")
        assert provisioning is not None
        require_match("retirement" in state and "study" in state, "w5_heldout_operational_owner_order")
        prepared, _offer = state["offer"]
        open_study, verify_study, route = state["study"]
        # The ranking login the maintainer's rank plan names (its split runtime), as ``compute_grade_plan`` reads it.
        rank_login = state["disclosure"].rank.login
        # A fresh read after the transition: the witness binds what the host saw to the approved retirement.
        with open_study() as connection:
            verify_admin_route(connection, route, verify_study)
            login_disabled, sessions_exhausted = observe_rank_retirement(connection, rank_login)
        retirement = witness_retirement(
            retirement_sha256=state["retirement"], terminal_sha256=digests["terminal_sha256"], rank_login=rank_login,
            login_disabled=login_disabled, sessions_exhausted=sessions_exhausted,
        )
        disclosure = disclose_grade(configuration=configuration, ranking_retirement=retirement, **digests)
        computed, _template = compute_grade_plan(
            prepared.runtime, state["disclosure"], state["owners"], disclosure,
            decision_sha256=prepared.activation.decision_sha256,
            role_bootstrap=provisioning.programs["grade"].bootstrap,
            publication_program=provisioning.publication_program, retirement_sha256=state["retirement"],
            expected_measurement_sha256=expected_measurement_sha256,
        )
        require_match(computed.identity() == plan_sha256, "w5_heldout_operational_grade_disclosure")
        state["grade"] = disclosure

    def grade_disclosure() -> GradeDisclosure:
        require_match("grade" in state, "w5_heldout_operational_owner_order")
        return state["grade"]

    def await_database_ready(database: DatabaseAttachment) -> None:
        await_admin_ready(database, inspect=engine["inspect"], port=plan.postgres_port,
                          postgres_uid=plan.postgres_uid, timeout=timeout, supervise=supervise, now=now, pause=pause)

    def supervised(database: DatabaseAttachment, route: StudyDatabase):
        return supervise(database=database, inspect=engine["inspect"], route=route, port=plan.postgres_port,
                         postgres_uid=plan.postgres_uid)

    def provision_rank(prepared: PreparedPrimary, database: DatabaseAttachment) -> HeldOutRankOffer:
        """Stage evaluator inputs only here, after the primary slot was reserved and its route rechecked."""
        require_match("binders" in state and "world" not in state and type(prepared) is PreparedPrimary,
                      "w5_heldout_operational_provision_order")
        assert provisioning is not None and publish_catalog is not None and role_programs is not None
        # The reservation re-bound the runtime; it must be the envelope the provisioning record was verified against.
        require_match(prepared.runtime == state["reviewed"], "w5_heldout_operational_reviewed_runtime")
        state["database"] = database.identifier
        credentials = GeneratedCredentials(publisher=token_hex(24), rank=token_hex(24), grade=token_hex(24))
        open_admin, verify_admin = supervised(database, BOOTSTRAP_ROUTE)
        with open_admin() as connection:
            verify_admin_route(connection, BOOTSTRAP_ROUTE, verify_admin)
            route = prepare_generated_postgres(connection, credentials=credentials, verify_owned_database=verify_admin)
        mounts = allocate_generated_role_roots(provisioning.roles_root, guest_uid=plan.guest_uid,
                                               guest_gid=plan.guest_gid)
        role_programs.stage_rank_and_model(mounts=mounts, guest_uid=plan.guest_uid, guest_gid=plan.guest_gid)
        open_study, verify_study = supervised(database, route)
        catalog = publish_catalog(prepared=prepared, database=database, route=route, mounts=mounts,
                                  credentials=credentials, catalog_identity=provisioning.catalog_identity,
                                  guest_uid=plan.guest_uid, guest_gid=plan.guest_gid)
        require_match(type(catalog) is OperationalCatalog and type(catalog.commitment) is InputCommitment
                      and digest_json(asdict(catalog.commitment)) == prepared.runtime.pins["input_commitment"]
                      and set(catalog.database_roles) == {"rank", "grade"}
                      and type(catalog.files) is PublicationFiles, "w5_heldout_operational_catalog")
        # Spent, but no guest exists yet: a recipe or profile off the reviewed inputs refuses before the rank offer.
        # Its per-run result digests are reported in the rank observation and bound by the approved rank plan.
        try:
            check_published_files(catalog.files, publication_inputs_record(catalog.commitment,
                                                                          provisioning.publication_program))
        except ValueError:
            require_match(False, "w5_heldout_operational_publication_inputs")
        with open_study() as connection:
            retire_generated_publisher(connection, route=route, verify_owned_database=verify_study, now=now,
                                       pause=pause)

        def admit_rank() -> None:
            with open_study() as connection:
                admit_generated_rank(connection, route=route, catalog_identity=provisioning.catalog_identity,
                                     verify_owned_database=verify_study)

        world = HeldOutRoleWorld(mounts, catalog.commitment, MappingProxyType(dict(catalog.database_roles)),
                                 HeldOutPublication(database, route, catalog.files, admit_rank))
        state["world"] = world
        state["study"] = open_study, verify_study, route
        provision, _bind = state["binders"]
        offer = provision(prepared, database, world)
        state["offer"] = prepared, offer
        return offer

    def rank_disclosure() -> RankDisclosure:
        """The v4 values, checked to reproduce the issued plan before the caller publishes them."""
        require_match("offer" in state and "owners" in state and "disclosure" not in state,
                      "w5_heldout_operational_owner_order")
        assert provisioning is not None
        prepared, offer = state["offer"]
        world: HeldOutRoleWorld = state["world"]
        roles = world.database_roles
        disclosure = disclose_rank(
            commitment=world.commitment, files=world.publication.files,
            configuration=roles["rank"].configuration_grant(state["owners"].rank_configuration),
            split=SplitRuntimeAuthority(roles["rank"].authority, roles["grade"].authority,
                                        provisioning.release.wheel_sha256),
        )
        # The maintainer's computation must reproduce the issued plan from the envelope and v3 digests alone.
        computed, template = compute_rank_plan(
            prepared.runtime, disclosure, state["owners"], decision_sha256=prepared.activation.decision_sha256,
            rank_bootstrap=provisioning.programs["rank"].bootstrap,
            publication_program=provisioning.publication_program,
            expected_measurement_sha256=expected_measurement_sha256,
        )
        require_match(type(offer) is HeldOutRankOffer and template == offer.rank_template
                      and computed.identity() == ranking_plan_identity(offer.rank_raw, mode="held_out"),
                      "w5_heldout_operational_rank_disclosure")
        state["disclosure"] = disclosure
        return disclosure

    def bind_guest_controls(prepared: PreparedPrimary, lease, grade_approval,
                            retirement_sha256: str) -> HeldOutGuestControls:
        """Release model and grade only through the maintainer-approved rank plan and grade reply.

        ``retirement_sha256`` is the retirement digest the maintainer approved with the rank plan; the grade
        disclosure binds the ranking login's observed retirement to it.
        """
        require_match("world" in state and "retirement" not in state, "w5_heldout_operational_provision_order")
        assert provisioning is not None
        state["retirement"] = digest_value(str(retirement_sha256).removeprefix("sha256:"))
        world: HeldOutRoleWorld = state["world"]

        def verify_commitment(commitment: InputCommitment) -> None:
            require_match(commitment == world.commitment, "w5_heldout_operational_commitment")

        # Model release rests on the reviewed model pins plus the maintainer's approved rank pins; there is no
        # per-request maintainer model reply. Before the model stage the shared identity check compares the staged
        # model bootstrap, pins and worker closure with the reserved runtime's envelope again, and the admission
        # requires the rank plan the lease bound and a well-formed request digest. ``matched_worker_admission_bytes``
        # binds the request's artifact profile to the plan runtime, whose ``model`` pin the rank witness checked.
        require_reviewed_model(prepared.runtime.pins, model_bootstrap=provisioning.model_bootstrap,
                               model_pins=provisioning.model_pins,
                               worker_source_closure=provisioning.worker_source_closure)
        issue_admission = bind_heldout_model_admission(
            attempt_id=provisioning.attempt_id, worker_source_closure=provisioning.worker_source_closure,
            confirm_model_authorization=lambda rank_pin, request: (
                rank_pin == lease.rank_approval_sha256 and type(request) is str
                and _REQUEST.fullmatch(request) is not None),
            verify_commitment=verify_commitment,
        )
        _provision, bind_controls = state["binders"]
        return bind_controls(prepared, lease, approve_grade=grade_approval, issue_admission=issue_admission)

    return OperationalProvisioner(require_available, await_database_ready, provision_rank, bind_guest_controls,
                                  close_scope, observed_owners, rank_disclosure, grade_disclosure)
