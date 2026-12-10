"""Supply the held-out owner's rank offer and approved guest controls from one provisioned role world.

Cohort-neutral: the qualification owner injects its cohort-gated stagers and the operational provisioner the
held_out ones. The rank login is admitted only after the lease binds the approved rank plan.
"""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
from typing import Any

from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import InputCommitment, require_match
from w5_docker_role_launcher import DatabaseAttachment
from w5_generated_publication_ownership import give_generated_publications_to_guest
from w5_heldout_native_owner import HeldOutGuestControls, HeldOutRankOffer
from w5_heldout_role_staging import bind_heldout_grade_release, stage_heldout_rank
from w5_native_control_issuer import PublicationFiles
from w5_native_role_host import HostRuntime
from w5_postgres_grade_transition import StudyDatabase


@dataclass(frozen=True, slots=True)
class HeldOutPublication:
    database: DatabaseAttachment
    route: StudyDatabase
    files: PublicationFiles
    admit_rank: Callable[[], None]


@dataclass(frozen=True, slots=True)
class HeldOutRoleWorld:
    """The provisioned role roots, evaluator commitment, database role grants and catalog publication."""

    mounts: Mapping[str, Mapping[str, Path]]
    commitment: InputCommitment
    database_roles: Mapping[str, Any]
    publication: HeldOutPublication


def bind_heldout_role_provisioner(
    *, database_plan, catalog_identity, programs, release, measure_guest_owners, model_bootstrap, model_pins,
    worker_source_closure, attempt_id, stage_rank=stage_heldout_rank, bind_grade_release=bind_heldout_grade_release,
) -> tuple[Callable[..., HeldOutRankOffer], Callable[..., HeldOutGuestControls]]:
    """Stage rank controls from a provisioned world; bind grade and model release only after the lease."""
    require_match(set(programs) == {"rank", "grade"} and programs["rank"].bootstrap == programs["grade"].bootstrap,
                  "w5_heldout_role_programs")
    programs = MappingProxyType(dict(programs))
    ownership = {"guest_uid": database_plan.guest_uid, "guest_gid": database_plan.guest_gid}
    provisioned = None
    admitted = False

    def provision(prepared, database, world: HeldOutRoleWorld) -> HeldOutRankOffer:
        nonlocal provisioned
        require_match(provisioned is None, "w5_heldout_role_provision_replay")
        require_match(type(world) is HeldOutRoleWorld and world.publication.database == database,
                      "w5_heldout_role_publication_database")
        publication = world.publication
        runtime = HostRuntime(database_plan.sdk_image, database_plan.phase, database_plan.guest_uid,
                              database_plan.guest_gid, database.identifier)
        runtime.validate()
        give_generated_publications_to_guest(world.mounts["rank"]["/publications"], **ownership)
        owners = measure_guest_owners(runtime, world.mounts)
        rank, template = stage_rank(
            mounts=world.mounts, commitment=world.commitment, database_roles=world.database_roles,
            files=publication.files, program=programs["rank"], owners=owners, release=release,
            prepared_primary=prepared, **ownership,
        )
        provisioned = prepared, database, rank, world, owners
        return HeldOutRankOffer(
            publication.route, world.mounts, canonical_bytes(asdict(rank)), template,
            rank.commitment, rank.runtime, catalog_identity,
        )

    def bind_controls(prepared, lease, *, approve_grade, issue_admission) -> HeldOutGuestControls:
        nonlocal admitted
        require_match(provisioned is not None and not admitted, "w5_heldout_role_controls_order")
        assert provisioned is not None
        prior, database, rank, world, owners = provisioned
        require_match(prepared is prior and lease.database == database and lease.rank_plan == rank
                      and lease.rank_approval_sha256 == rank.identity(), "w5_heldout_role_lease_binding")
        authorize, load_plan, load_template = bind_grade_release(
            mounts=world.mounts, commitment=world.commitment, database_roles=world.database_roles,
            files=world.publication.files, program=programs["grade"], owners=owners, rank=rank,
            rank_approval_sha256=lease.rank_approval_sha256, approve_grade=approve_grade, prepared_primary=prepared,
            **ownership,
        )
        admitted = True
        world.publication.admit_rank()
        return HeldOutGuestControls(
            sha256(programs["rank"].bootstrap).hexdigest(), model_bootstrap, model_pins,
            MappingProxyType(dict(worker_source_closure)), attempt_id,
            lambda ready, request: issue_admission(rank, ready, request), authorize, load_plan, load_template,
            programs["grade"].source_manifest_sha256, owners.grader,
        )

    return provision, bind_controls
