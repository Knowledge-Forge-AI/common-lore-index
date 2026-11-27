"""Read the authority-owned terminal before making ranking evidence available to grading."""

from dataclasses import fields
from hashlib import sha256
from pathlib import Path

from retrieval_body_study_files import read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_supplement_primitives import check_keys, strict_json
from retrieval_w5_matched_attempt import ClosedRanking
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRankingTerminal, ranking_reservation
from retrieval_w5_matched_publications import GradeConfigurationBinding, MatchedPublications
from retrieval_w5_matched_ranking_readback import reopen_closed_ranking

_TERMINAL_BYTES = 8192


def reopen_released_ranking(
    plan: MatchedLaunchPlan, *, expected_plan_sha256: str, expected_terminal_sha256: str,
    authority_root: Path, attempt_root: Path, publications: MatchedPublications,
    grade_binding: GradeConfigurationBinding | None = None,
) -> ClosedRanking:
    """Require exact terminal authority and verified cleanup before opening the rank journal."""
    require_match(type(plan) is MatchedLaunchPlan and plan.identity() == digest_value(expected_plan_sha256),
                  "grade_launch_binding")
    require_match(plan.split_runtime is not None or plan.mode == "synthetic", "grade_split_authority_required")
    if plan.split_runtime is not None:
        require_match(type(grade_binding) is GradeConfigurationBinding
                      and grade_binding.split_runtime == plan.split_runtime, "grade_rank_authority")
    elif plan.rank_config_sha256 is not None or grade_binding is not None:
        require_match(type(grade_binding) is GradeConfigurationBinding and grade_binding.split_runtime is None
                      and grade_binding.rank_config_sha256 == plan.rank_config_sha256, "grade_rank_configuration")
    require_match(root_identity(authority_root) == plan.authority_owner
                  and root_identity(attempt_root) == plan.attempt_owner, "grade_launch_custody")
    raw = read_member(
        authority_root, f"terminal-{expected_plan_sha256}.json", max_bytes=_TERMINAL_BYTES,
        expected_sha256="sha256:" + digest_value(expected_terminal_sha256),
    )
    terminal = check_keys(strict_json(raw, maximum_bytes=_TERMINAL_BYTES), ("schema", "mode", "stage", "report"),
                          "matched_terminal")
    require_match(terminal["schema"] == "cloe-w5-matched-ranking-terminal-v1"
                  and terminal["mode"] == plan.mode and terminal["stage"] == "cleanup", "grade_terminal_scope")
    report = check_keys(terminal["report"], (item.name for item in fields(MatchedRankingTerminal)), "matched_terminal_report")
    require_match(
        report["plan_sha256"] == expected_plan_sha256 and report["status"] == "ranking_complete"
        and report["cleanup"] == "proven"
        and all(type(report[key]) is int and report[key] == value
                for key, value in (("planned_slots", 72), ("ranked_slots", 64), ("refused_slots", 8))),
        "grade_terminal_incomplete",
    )
    owner = report["journal_owner"]
    require_match(type(owner) is list and len(owner) == 2 and all(type(item) is int for item in owner),
                  "grade_terminal_owner")
    require_match(publications.inputs.commitment == plan.commitment, "grade_launch_cohort")
    reservation = ranking_reservation(plan, expected_plan_sha256)
    read_member(
        authority_root, f"reservation-{expected_plan_sha256}.json", max_bytes=len(reservation),
        expected_sha256="sha256:" + sha256(reservation).hexdigest(),
    )
    journal = reopen_closed_ranking(
        attempt_root / "ranking", publications, journal_sha256=digest_value(report["journal_sha256"]),
        expected_owner=(owner[0], owner[1]), launch_plan_sha256=expected_plan_sha256, grade_binding=grade_binding,
    )
    require_match(root_identity(authority_root) == plan.authority_owner, "grade_launch_custody")
    return journal
