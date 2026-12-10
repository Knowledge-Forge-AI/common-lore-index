"""Publish a closed rank's terminal, journal and custody as the rank guest would; fabricated values only.

Moved from ``w5_generated_grade_predecessor.unit.test.py`` so the held-out grade-plan tests reuse it.
"""

from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from retrieval_body_study_files import publish_member
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRankingTerminal
from w5_native_custody_base import ConfigurationEvidence, RankCustodyEvidence
from w5_rank_custody_envelope import publish_rank_custody


def write_rank_evidence(authority: Path, attempt: Path, rank: MatchedLaunchPlan, *, pair: str,
                        terminal_mode: str | None = None) -> tuple[RankExitEvidence, str]:
    """Return the rank exit evidence for the written terminal and the rank custody digest."""
    assert rank.split_runtime is not None
    rank_sha, commitment = rank.identity(), rank.commitment
    journal = canonical_bytes({
        "schema": "cloe-w5-matched-ranking-v1", "evaluation_sha256": commitment.evaluation_sha256,
        "cases_sha256": commitment.cases_sha256, "grading_sha256": commitment.grading_sha256,
        "publication_pair_sha256": pair, "event_seal": "e" * 64, "preflight": "ready", "postflight": "verified",
        "slots": [],
    })
    publish_member(attempt, "ranking/matched-ranking.json", journal)
    report = MatchedRankingTerminal(rank_sha, 1, "ranking_complete", "proven", 72, 72, 0, sha256(journal).hexdigest(),
                                    rank.attempt_owner)
    terminal = canonical_bytes({"schema": "cloe-w5-matched-ranking-terminal-v1", "mode": terminal_mode or rank.mode,
                                "stage": "cleanup", "report": asdict(report)})
    publish_member(authority, f"terminal-{rank_sha}.json", terminal)
    custody = RankCustodyEvidence(
        rank_sha, (rank.attempt_owner, rank.evaluator_owner, (1000, 9), rank.authority_owner),
        ConfigurationEvidence((1000, 10), "c" * 64, ("b" * 64,), rank.split_runtime.rank.configuration_sha256),
    )
    custody_sha = publish_rank_custody(authority, custody)
    return RankExitEvidence(rank_sha, sha256(terminal).hexdigest(), 0, True), custody_sha
