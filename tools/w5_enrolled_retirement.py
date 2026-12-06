"""Bind a prospective writer-retirement instruction to the exact W5 enrollment."""

from dataclasses import dataclass
from hashlib import sha256

from retrieval_public_text_study_schema import StudyNames
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan


@dataclass(frozen=True, slots=True)
class Enrollment:
    database: str
    supervisor: str
    server_version_number: int
    catalog_identity: str
    study_owner: str
    batch_table: str
    entry_table: str
    rank: str
    grade: str
    rank_configuration_sha256: str
    grade_configuration_sha256: str


def bind_retirement(
    approved_raw: bytes, expected_sha256: str, *, route, plan: MatchedLaunchPlan,
    rank_exit: RankExitEvidence, terminal_sha256: str, catalog_identity: str,
) -> Enrollment:
    """Require an externally pinned enrollment before treating the route as writable."""
    require_match(type(approved_raw) is bytes and 0 < len(approved_raw) <= 65536
                  and sha256(approved_raw).hexdigest() == digest_value(expected_sha256), "w5_retirement_enrollment_digest")
    require_match(type(plan) is MatchedLaunchPlan and plan.split_runtime is not None
                  and type(rank_exit) is RankExitEvidence, "w5_retirement_plan_shape")
    plan_identity = plan.identity()
    rank_exit.verify(plan_identity, terminal_sha256)
    names = StudyNames(catalog_identity)
    assert plan.split_runtime is not None
    rank, grade = plan.split_runtime.rank, plan.split_runtime.grade
    require_match(len({route.supervisor, names.owner, rank.login, grade.login}) == 4,
                  "w5_retirement_role_separation")
    # The route has its own SQL/session check on every transaction. This
    # commitment binds which route and principals that check must observe.
    expected = {
        "schema": "cloe-w5-enrolled-writer-retirement-v1", "database": route.database,
        "supervisor": route.supervisor, "server_version_number": route.server_version_number,
        "catalog_identity": catalog_identity, "study_owner": names.owner,
        "batch_table": names.batch_table, "entry_table": names.entry_table,
        "rank": rank.login, "grade": grade.login,
        "rank_configuration_sha256": rank.configuration_sha256,
        "grade_configuration_sha256": grade.configuration_sha256,
        "launch_plan_sha256": plan_identity, "rank_terminal_sha256": digest_value(terminal_sha256),
        "operator_decision_sha256": plan.operator_decision_sha256,
    }
    actual = check_keys(strict_json(approved_raw, maximum_bytes=65536), expected, "w5_retirement_enrollment")
    require_match(canonical_bytes(actual) == approved_raw and approved_raw == canonical_bytes(expected),
                  "w5_retirement_enrollment_scope")
    return Enrollment(**{field: expected[field] for field in Enrollment.__dataclass_fields__})
