"""Read the completed generated rank evidence needed to prepare grade controls."""

from dataclasses import dataclass
from hashlib import sha256
from typing import Literal

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from retrieval_w5_matched_publications import GradeConfigurationBinding
from w5_host_evidence_backing import host_evidence_identity
from w5_rank_custody_envelope import MAXIMUM as CUSTODY_LIMIT, decode as decode_custody


@dataclass(frozen=True, slots=True)
class GradePredecessor:
    binding: GradeConfigurationBinding
    rank_custody_sha256: str


def read_generated_grade_predecessor(
    *, authority, attempt, host_authority_owner, host_attempt_owner, guest_uid, rank, rank_exit,
    mode: Literal["synthetic", "held_out"],
):
    """Pin grade to the publication pair and custody witnesses from one closed rank of the caller's mode."""
    require_match(mode in ("synthetic", "held_out") and type(rank) is MatchedLaunchPlan and rank.mode == mode
                  and rank.split_runtime is not None and type(rank_exit) is RankExitEvidence,
                  "w5_grade_predecessor_plan")
    rank_sha = rank.identity()
    rank_exit.verify(rank_sha, rank_exit.ranking_terminal_sha256)

    def verify_roots():
        require_match(host_evidence_identity(authority, guest_uid) == host_authority_owner
                      and host_evidence_identity(attempt, guest_uid) == host_attempt_owner,
                      "w5_grade_predecessor_host_backing")

    verify_roots()
    terminal = read_member(authority, f"terminal-{rank_sha}.json", max_bytes=8192,
                           expected_sha256="sha256:" + rank_exit.ranking_terminal_sha256)
    terminal_row = check_keys(strict_json(terminal, maximum_bytes=8192), ("schema", "mode", "stage", "report"),
                              "w5_grade_predecessor_terminal")
    report = terminal_row["report"]
    require_match(terminal == canonical_bytes(terminal_row)
                  and terminal_row["schema"] == "cloe-w5-matched-ranking-terminal-v1"
                  and terminal_row["mode"] == rank.mode and terminal_row["stage"] == "cleanup"
                  and type(report) is dict and report.get("plan_sha256") == rank_sha
                  and report.get("status") == "ranking_complete" and report.get("cleanup") == "proven",
                  "w5_grade_predecessor_terminal")
    journal = read_member(attempt, "ranking/matched-ranking.json", max_bytes=1024 * 1024,
                          expected_sha256="sha256:" + digest_value(report.get("journal_sha256")))
    row = check_keys(strict_json(journal, maximum_bytes=1024 * 1024), (
        "schema", "evaluation_sha256", "cases_sha256", "grading_sha256",
        "publication_pair_sha256", "event_seal", "preflight", "postflight", "slots",
    ), "w5_grade_predecessor_journal")
    commitment = rank.commitment
    require_match(row["schema"] == "cloe-w5-matched-ranking-v1"
                  and row["preflight"] == "ready" and row["postflight"] == "verified"
                  and (row["evaluation_sha256"], row["cases_sha256"], row["grading_sha256"])
                  == (commitment.evaluation_sha256, commitment.cases_sha256, commitment.grading_sha256),
                  "w5_grade_predecessor_journal")
    custody_raw = read_member(authority, f"native-custody-{rank_sha}.json", max_bytes=CUSTODY_LIMIT)
    custody = decode_custody(custody_raw, plan_sha256=rank_sha)
    attempt_owner, evaluator_owner, _, authority_owner = custody.evidence_owners
    split = rank.split_runtime
    require_match((attempt_owner, evaluator_owner, authority_owner)
                  == (rank.attempt_owner, rank.evaluator_owner, rank.authority_owner)
                  and custody.configuration.configuration_sha256 == split.rank.configuration_sha256,
                  "w5_grade_predecessor_custody")
    verify_roots()
    verify_custody = read_member(authority, f"native-custody-{rank_sha}.json", max_bytes=CUSTODY_LIMIT)
    require_match(verify_custody == custody_raw, "w5_grade_predecessor_custody_drift")
    binding = GradeConfigurationBinding(split.rank.configuration_sha256, split.grade.configuration_sha256,
                                        digest_value(row["publication_pair_sha256"]), split)
    return GradePredecessor(binding, sha256(custody_raw).hexdigest())
