"""Decode the separate, independently issued grade authorization."""

from pathlib import Path

from retrieval_body_study_files import read_member
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_grade_process import GraderRuntimeWitness, MatchedGradePlan
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_publications import GradeConfigurationBinding
from retrieval_w5_matched_rank_plan import PLAN_LIMIT, decode_plan_fields, plan_fields, plan_owner, split_runtime_fields

GRADE_PLAN_MEMBER = "grade-plan.json"


def decode_grading_plan(
    raw: bytes, *, expected_plan_sha256: str, expected_ranking_sha256: str,
) -> MatchedGradePlan:
    row = decode_plan_fields(raw, MatchedGradePlan, "grade_plan")
    row["runtime"] = GraderRuntimeWitness(**plan_fields(row["runtime"], GraderRuntimeWitness, "grade_runtime"))
    for label in ("grade_owner", "authority_owner"):
        row[label] = plan_owner(row[label])
    binding = plan_fields(row["grade_binding"], GradeConfigurationBinding, "grade_configuration_binding")
    binding["split_runtime"] = split_runtime_fields(binding["split_runtime"])
    row["grade_binding"] = GradeConfigurationBinding(**binding)
    row["rank_exit"] = RankExitEvidence(**plan_fields(row["rank_exit"], RankExitEvidence, "grade_rank_exit"))
    plan = MatchedGradePlan(**row)
    require_match(plan.identity() == digest_value(expected_plan_sha256), "grade_plan_binding")
    require_match(plan.ranking_plan_sha256 == digest_value(expected_ranking_sha256), "grade_plan_rank_binding")
    return plan


def read_grading_plan(root: Path, *, expected_plan_sha256: str, expected_ranking_sha256: str) -> MatchedGradePlan:
    return decode_grading_plan(read_member(root, GRADE_PLAN_MEMBER, max_bytes=PLAN_LIMIT),
                               expected_plan_sha256=expected_plan_sha256, expected_ranking_sha256=expected_ranking_sha256)
