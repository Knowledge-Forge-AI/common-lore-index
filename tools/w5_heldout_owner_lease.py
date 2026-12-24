"""Make the native held-out lease from one owned provisional database."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from w5_docker_role_launcher import DatabaseAttachment
from w5_heldout_pre_guest_bindings import bind_pre_guest_approvals
from w5_heldout_prepare_primary import PreparedPrimary
from w5_native_role_host import HostRuntime
from w5_native_role_inspection import check_role_backings
from w5_postgres_grade_transition import StudyDatabase
from w5_retirement_attachment_draft import Endpoint
from w5_retirement_runtime_authority_draft import ApprovedRetirementRuntime
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template_sha256


@dataclass(frozen=True, slots=True)
class HeldOutOwnerLease:
    runtime: HostRuntime
    database: DatabaseAttachment
    database_sha256: str
    database_route: StudyDatabase
    postgres_port: int
    postgres_uid: int
    role_roots: Mapping[str, Mapping[str, Path]]
    rank_plan: MatchedLaunchPlan
    rank_approval_sha256: str
    rank_template: tuple[str, ...]
    owner_plan_sha256: str


def bind_heldout_owner_lease(
    prepared: PreparedPrimary,
    *,
    runtime: HostRuntime,
    database: DatabaseAttachment,
    database_route: StudyDatabase,
    postgres_port: int,
    postgres_uid: int,
    role_roots: Mapping[str, Mapping[str, Path]],
    owner_plan_sha256: str,
    rank_raw: bytes,
    rank_template: tuple[str, ...],
    expected_rank: str,
    commitment: InputCommitment,
    observed_runtime: MatchedRuntimeWitness,
    retirement_raw: bytes,
    expected_retirement: str,
    retirement_scope_raw: bytes,
    endpoint: Endpoint,
    observe_endpoint: Callable[[], Endpoint],
    catalog_identity: str,
) -> tuple[HeldOutOwnerLease, ApprovedRetirementRuntime]:
    """Check separate authorization pins without launching a guest."""
    runtime.validate()
    attachment = database.identity()
    require_match(runtime.database == database.identifier and runtime.phase == database.phase
                  and attachment == endpoint.attachment_sha256, "w5_heldout_lease_database")
    require_match(type(postgres_port) is int and 0 < postgres_port < 65536
                  and type(postgres_uid) is int and postgres_uid > 0
                  and endpoint.socket[2] == postgres_uid, "w5_heldout_lease_endpoint")
    owner_plan = digest_value(owner_plan_sha256)
    require_match("sha256:" + owner_plan == prepared.runtime.pins["owner_plan"], "w5_heldout_lease_owner_plan")
    require_match(set(role_roots) == {"rank", "grade", "model"}, "w5_heldout_lease_roles")
    mounts = MappingProxyType({role: MappingProxyType(dict(paths)) for role, paths in role_roots.items()})
    backings = check_role_backings(rank=mounts["rank"], grade=mounts["grade"], model=mounts["model"])
    require_match(len({role["/source"].identity for role in backings.values()}) == 3,
                  "w5_heldout_lease_shared_source")
    require_match(reviewed_command_shape_sha256(rank_template, "rank") == prepared.runtime.pins["rank_command_shape"]
                  and role_command_template_sha256(rank_template) == observed_runtime.command_sha256,
                  "w5_heldout_lease_rank_template")
    rank, retirement = bind_pre_guest_approvals(
        prepared, rank_raw=rank_raw, expected_rank=expected_rank, commitment=commitment,
        observed_runtime=observed_runtime, retirement_raw=retirement_raw, expected_retirement=expected_retirement,
        retirement_scope_raw=retirement_scope_raw, endpoint=endpoint, observe_endpoint=observe_endpoint,
        route=database_route, catalog_identity=catalog_identity,
    )
    return HeldOutOwnerLease(
        runtime, database, attachment, database_route, postgres_port, postgres_uid, mounts,
        rank, digest_value(expected_rank), rank_template, owner_plan,
    ), retirement
