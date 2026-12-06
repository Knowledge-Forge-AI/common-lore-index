"""Issue the maintained rank-exit witness after native cleanup and terminal readback."""

from collections.abc import Callable
from dataclasses import fields
from hashlib import sha256
from pathlib import Path
from typing import Protocol

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRankingTerminal
from w5_host_evidence_backing import host_evidence_identity


class NativeRoleExit(Protocol):
    identifier: str
    image: str
    phase: str
    exit_code: int
    oom_killed: bool
    interrupted: bool


def issue_rank_exit_evidence(
    exit: NativeRoleExit, *, approved_container: tuple[str, str, str], plan: MatchedLaunchPlan,
    approved_plan_sha256: str, authority: Path, host_authority_owner: tuple[int, int], guest_uid: int,
    verify_rank_and_worker_cleanup: Callable[[], bool], observe_journal_sha256: Callable[[], str],
) -> RankExitEvidence:
    require_match((exit.identifier, exit.image, exit.phase) == approved_container
                  and type(exit.exit_code) is int and exit.exit_code == 0
                  and exit.oom_killed is False and exit.interrupted is False, "w5_native_rank_exit")
    require_match(type(plan) is MatchedLaunchPlan and plan.identity() == digest_value(approved_plan_sha256)
                  and plan.split_runtime is not None, "w5_native_rank_exit_plan")

    def verify_closed_custody() -> None:
        require_match(verify_rank_and_worker_cleanup() is True, "w5_native_rank_process_cleanup")
        require_match(host_evidence_identity(authority, guest_uid) == host_authority_owner,
                      "w5_native_rank_authority_backing")

    verify_closed_custody()
    maximum = 8192
    raw = read_member(authority, f"terminal-{approved_plan_sha256}.json", max_bytes=maximum)
    terminal = check_keys(strict_json(raw, maximum_bytes=maximum), ("schema", "mode", "stage", "report"),
                          "w5_native_rank_terminal")
    require_match(raw == canonical_bytes(terminal)
                  and terminal["schema"] == "cloe-w5-matched-ranking-terminal-v1"
                  and terminal["mode"] == plan.mode and terminal["stage"] == "cleanup",
                  "w5_native_rank_terminal")
    report = check_keys(terminal["report"], tuple(item.name for item in fields(MatchedRankingTerminal)),
                        "w5_native_rank_report")
    require_match(report["plan_sha256"] == approved_plan_sha256 and report["status"] == "ranking_complete"
                  and report["cleanup"] == "proven"
                  and all(type(report[key]) is int and report[key] == value for key, value in (
                      ("planned_slots", 72), ("ranked_slots", 64), ("refused_slots", 8),
                  )), "w5_native_rank_report")
    require_match(digest_value(report["journal_sha256"]) == digest_value(observe_journal_sha256()),
                  "w5_native_rank_journal_digest")
    verify_closed_custody()
    return RankExitEvidence(approved_plan_sha256, sha256(raw).hexdigest(), exit.exit_code, True)
