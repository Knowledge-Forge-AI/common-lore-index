"""Prototype the supervisor-owned enrollment derivation with generated inputs."""

from dataclasses import dataclass
from hashlib import sha256

from retrieval_public_text_study_schema import StudyNames
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_enrolled_retirement import bind_retirement


@dataclass(frozen=True, slots=True)
class ApprovedScope:
    launch_sha256: str
    attachment_sha256: str
    catalog_identity: str
    database: str
    supervisor: str
    server_version_number: int


def verify_scope(
    approval: ApprovedScope, *, route, plan: MatchedLaunchPlan, catalog_identity: str,
    observed_attachment_sha256: str,
) -> None:
    """Refuse substituted inputs before rank or the database connection opens."""
    require_match(plan.mode == "held_out" and plan.split_runtime is not None
                  and plan.identity() == digest_value(approval.launch_sha256), "w5_issuer_launch")
    require_match(digest_value(observed_attachment_sha256) == digest_value(approval.attachment_sha256),
                  "w5_issuer_attachment")
    require_match((route.database, route.supervisor, route.server_version_number)
                  == (approval.database, approval.supervisor, approval.server_version_number), "w5_issuer_route")
    require_match(catalog_identity == approval.catalog_identity, "w5_issuer_catalog")


def derive_enrollment(
    approval: ApprovedScope, *, route, plan: MatchedLaunchPlan,
    rank_exit: RankExitEvidence, observed_terminal_sha256: str,
    observed_attachment_sha256: str, supplied_enrollment: bytes | None = None,
) -> tuple[bytes, str]:
    """Consume an approval already verified in the supervisor's control root."""
    verify_scope(approval, route=route, plan=plan, catalog_identity=approval.catalog_identity,
                 observed_attachment_sha256=observed_attachment_sha256)
    rank_exit.verify(approval.launch_sha256, observed_terminal_sha256)
    names = StudyNames(approval.catalog_identity)
    assert plan.split_runtime is not None
    rank, grade = plan.split_runtime.rank, plan.split_runtime.grade
    raw = canonical_bytes({
        "schema": "cloe-w5-enrolled-writer-retirement-v1", "database": approval.database,
        "supervisor": approval.supervisor, "server_version_number": approval.server_version_number,
        "catalog_identity": approval.catalog_identity, "study_owner": names.owner,
        "batch_table": names.batch_table, "entry_table": names.entry_table,
        "rank": rank.login, "grade": grade.login,
        "rank_configuration_sha256": rank.configuration_sha256,
        "grade_configuration_sha256": grade.configuration_sha256,
        "launch_plan_sha256": approval.launch_sha256,
        "rank_terminal_sha256": digest_value(observed_terminal_sha256),
        "operator_decision_sha256": plan.operator_decision_sha256,
    })
    digest = sha256(raw).hexdigest()
    if supplied_enrollment is not None:
        require_match(supplied_enrollment == raw, "w5_issuer_enrollment_substitution")
    bind_retirement(raw, digest, route=route, plan=plan, rank_exit=rank_exit,
                    terminal_sha256=observed_terminal_sha256, catalog_identity=approval.catalog_identity)
    return raw, digest
