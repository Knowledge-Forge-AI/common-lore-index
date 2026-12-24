"""Supply the held-out owner's two callbacks using only the built-in cohort."""

from collections.abc import Callable

from retrieval_w5_matched_inputs import require_match
from w5_generated_owned_postgres_setup import (
    prepare_owned_native_qualification_postgres,
)
from w5_generated_role_staging import (
    bind_native_qualification_grade_release,
    stage_native_qualification_rank,
)
from w5_heldout_native_owner import HeldOutGuestControls, HeldOutRankOffer
from w5_heldout_role_provision import HeldOutPublication, HeldOutRoleWorld, bind_heldout_role_provisioner
from w5_native_qualification_authority import require_native_qualification_commitment

# The qualification publication is the shared held-out publication record.
OwnedQualificationPublication = HeldOutPublication


def prepare_qualification_publication(*, fixture, root, database, inspect, publisher, catalog_identity):
    route, files, admit_rank = prepare_owned_native_qualification_postgres(
        fixture=fixture, root=root, database=database, inspect=inspect, publisher=publisher,
        catalog_identity=catalog_identity,
    )
    return HeldOutPublication(database, route, files, admit_rank)


def bind_native_qualification_provisioner(
    *, fixture, database_plan, publication: HeldOutPublication, catalog_identity,
    programs, release, measure_guest_owners, approve_grade, model_bootstrap, model_pins,
    worker_source_closure, attempt_id, issue_admission, expected_measurement_sha256=None,
) -> tuple[Callable[..., HeldOutRankOffer], Callable[..., HeldOutGuestControls]]:
    """Publish generated fixtures early and admit the rank login only after the lease.

    ``expected_measurement_sha256`` (W5REC-R7) is passed to the rank staging only when given, so a plan without it
    is issued exactly as before.
    """
    require_native_qualification_commitment(fixture.inputs.commitment)
    require_match(type(publication) is HeldOutPublication, "w5_qualification_publication_database")

    def stage(*, mounts, commitment, database_roles, **arguments):
        require_match(commitment == fixture.inputs.commitment, "w5_native_qualification_commitment")
        if expected_measurement_sha256 is not None:
            arguments["expected_measurement_sha256"] = expected_measurement_sha256
        return stage_native_qualification_rank(fixture=fixture, **arguments)

    def release_grade(*, mounts, commitment, database_roles, **arguments):
        require_match(commitment == fixture.inputs.commitment, "w5_native_qualification_commitment")
        return bind_native_qualification_grade_release(fixture=fixture, **arguments)

    provision, bind_controls = bind_heldout_role_provisioner(
        database_plan=database_plan, catalog_identity=catalog_identity, programs=programs, release=release,
        measure_guest_owners=measure_guest_owners, model_bootstrap=model_bootstrap, model_pins=model_pins,
        worker_source_closure=worker_source_closure, attempt_id=attempt_id, stage_rank=stage,
        bind_grade_release=release_grade,
    )
    world = HeldOutRoleWorld(fixture.mounts, fixture.inputs.commitment, fixture.database_roles, publication)

    def provision_rank(prepared, database):
        return provision(prepared, database, world)

    def bind_guest_controls(prepared, lease):
        return bind_controls(prepared, lease, approve_grade=approve_grade, issue_admission=issue_admission)

    return provision_rank, bind_guest_controls
