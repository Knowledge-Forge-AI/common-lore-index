"""Supply the held-out owner's two callbacks using only the built-in cohort."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from hashlib import sha256
from types import MappingProxyType

from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import require_match
from w5_docker_role_launcher import DatabaseAttachment
from w5_generated_owned_postgres_setup import (
    prepare_owned_native_qualification_postgres,
)
from w5_generated_publication_ownership import give_generated_publications_to_guest
from w5_generated_role_staging import (
    bind_native_qualification_grade_release,
    stage_native_qualification_rank,
)
from w5_heldout_native_owner import HeldOutGuestControls, HeldOutRankOffer
from w5_native_control_issuer import PublicationFiles
from w5_native_qualification_authority import require_native_qualification_commitment
from w5_native_role_host import HostRuntime
from w5_postgres_grade_transition import StudyDatabase


@dataclass(frozen=True, slots=True)
class OwnedQualificationPublication:
    database: DatabaseAttachment
    route: StudyDatabase
    files: PublicationFiles
    admit_rank: Callable[[], None]


def prepare_qualification_publication(*, fixture, root, database, inspect, publisher, catalog_identity):
    route, files, admit_rank = prepare_owned_native_qualification_postgres(
        fixture=fixture, root=root, database=database, inspect=inspect, publisher=publisher,
        catalog_identity=catalog_identity,
    )
    return OwnedQualificationPublication(database, route, files, admit_rank)


def bind_native_qualification_provisioner(
    *, fixture, database_plan, publication: OwnedQualificationPublication, catalog_identity,
    programs, release, measure_guest_owners, approve_grade, model_bootstrap, model_pins,
    worker_source_closure, attempt_id, issue_admission,
) -> tuple[Callable[..., HeldOutRankOffer], Callable[..., HeldOutGuestControls]]:
    """Publish generated fixtures early and admit the rank login only after the lease."""
    require_native_qualification_commitment(fixture.inputs.commitment)
    require_match(set(programs) == {"rank", "grade"} and programs["rank"].bootstrap == programs["grade"].bootstrap,
                  "w5_qualification_provision_programs")
    programs = MappingProxyType(dict(programs))
    ownership = {"guest_uid": database_plan.guest_uid, "guest_gid": database_plan.guest_gid}
    provisioned = None
    admitted = False

    def provision(prepared, database):
        nonlocal provisioned
        require_match(provisioned is None, "w5_qualification_provision_replay")
        require_match(publication.database == database, "w5_qualification_publication_database")
        route, files, admit_rank = publication.route, publication.files, publication.admit_rank
        runtime = HostRuntime(database_plan.sdk_image, database_plan.phase, database_plan.guest_uid,
                              database_plan.guest_gid, database.identifier)
        runtime.validate()
        give_generated_publications_to_guest(fixture.mounts["rank"]["/publications"], **ownership)
        owners = measure_guest_owners(runtime, fixture.mounts)
        rank, template = stage_native_qualification_rank(
            fixture=fixture, files=files, program=programs["rank"], owners=owners,
            release=release, prepared_primary=prepared, **ownership,
        )
        provisioned = prepared, database, rank, files, owners, admit_rank
        return HeldOutRankOffer(
            route, fixture.mounts, canonical_bytes(asdict(rank)), template,
            rank.commitment, rank.runtime, catalog_identity,
        )

    def bind_controls(prepared, lease):
        nonlocal admitted
        require_match(provisioned is not None and not admitted, "w5_qualification_controls_order")
        assert provisioned is not None
        prior, database, rank, files, owners, admit_rank = provisioned
        require_match(prepared is prior and lease.database == database and lease.rank_plan == rank
                      and lease.rank_approval_sha256 == rank.identity(), "w5_qualification_lease_binding")
        authorize, load_plan, load_template = bind_native_qualification_grade_release(
            fixture=fixture, files=files, program=programs["grade"], owners=owners, rank=rank,
            rank_approval_sha256=lease.rank_approval_sha256, approve_grade=approve_grade, prepared_primary=prepared,
            **ownership,
        )
        admitted = True
        admit_rank()
        return HeldOutGuestControls(
            sha256(programs["rank"].bootstrap).hexdigest(), model_bootstrap, model_pins,
            MappingProxyType(dict(worker_source_closure)), attempt_id,
            lambda ready, request: issue_admission(rank, ready, request), authorize, load_plan, load_template,
            programs["grade"].source_manifest_sha256, owners.grader,
        )

    return provision, bind_controls
