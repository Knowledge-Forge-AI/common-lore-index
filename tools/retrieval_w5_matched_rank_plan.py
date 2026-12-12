"""Decode an independently pinned rank authorization without grade imports."""

from dataclasses import fields
from pathlib import Path
from typing import Any, Literal

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness

PLAN_LIMIT = 16 * 1024
RANK_PLAN_MEMBER = "rank-plan.json"


def plan_fields(value: object, definition: type, label: str) -> dict[str, Any]:
    return check_keys(value, (field.name for field in fields(definition)), label)


def decode_plan_fields(raw: bytes, definition: type, label: str) -> dict[str, Any]:
    value = strict_json(raw, maximum_bytes=PLAN_LIMIT)
    require_match(canonical_bytes(value) == raw, label + "_wire_noncanonical")
    return plan_fields(value, definition, label)


def plan_owner(value: object) -> tuple[int, int]:
    if (type(value) is not list or len(value) != 2 or any(type(part) is not int for part in value)
            or value[0] < 0 or value[1] <= 0):
        raise ValueError("matched_input:plan_owner_shape")
    return value[0], value[1]


def split_runtime_fields(value: object) -> SplitRuntimeAuthority:
    row = plan_fields(value, SplitRuntimeAuthority, "split_runtime")
    return SplitRuntimeAuthority(
        PostgresAuthority(**plan_fields(row["rank"], PostgresAuthority, "rank_authority")),
        PostgresAuthority(**plan_fields(row["grade"], PostgresAuthority, "grade_authority")),
        row["release_artifact_sha256"],
    )


def _decode_rank(raw: bytes, mode: Literal["synthetic", "held_out"]) -> MatchedLaunchPlan:
    row = decode_plan_fields(raw, MatchedLaunchPlan, "rank_plan")
    require_match(row["mode"] == mode, "rank_plan_mode")
    row["commitment"] = InputCommitment(**plan_fields(row["commitment"], InputCommitment, "rank_commitment"))
    row["runtime"] = MatchedRuntimeWitness(**plan_fields(row["runtime"], MatchedRuntimeWitness, "rank_runtime"))
    for label in ("attempt_owner", "evaluator_owner", "authority_owner", "grade_authority_owner"):
        row[label] = plan_owner(row[label])
    if row["split_runtime"] is not None:
        row["split_runtime"] = split_runtime_fields(row["split_runtime"])
    plan = MatchedLaunchPlan(**row)
    require_match(plan.split_runtime is not None, "launch_split_authority_required")
    return plan


def ranking_plan_identity(raw: bytes, *, mode: Literal["synthetic", "held_out"]) -> str:
    """Derive the canonical identity of the observed, typed rank plan."""
    return _decode_rank(raw, mode).identity()


def decode_ranking_plan(
    raw: bytes, *, expected_plan_sha256: str, mode: Literal["synthetic", "held_out"],
) -> MatchedLaunchPlan:
    plan = _decode_rank(raw, mode)
    require_match(plan.identity() == digest_value(expected_plan_sha256), "rank_plan_binding")
    return plan


def read_ranking_plan(
    root: Path, *, expected_plan_sha256: str, mode: Literal["synthetic", "held_out"],
) -> MatchedLaunchPlan:
    return decode_ranking_plan(read_member(root, RANK_PLAN_MEMBER, max_bytes=PLAN_LIMIT),
                               expected_plan_sha256=expected_plan_sha256, mode=mode)
