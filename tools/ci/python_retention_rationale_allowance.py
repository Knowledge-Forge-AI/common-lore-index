"""Committed, digest-pinned allowances for recorded cohort-rationale changes.

Cohort rationales are immutable (``validate_cohort_transition``). ADR 0245
records one historical exception that cannot be removed without rewriting
sealed history. The exception is data in this module, never an environment
switch: a rationale change is permitted only when the compared pair crosses
the recorded commit and the changed cohort ids, with their old and new
rationale digests, equal the recorded set exactly.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Callable, Mapping

from ci.python_retention_history_git import GitRunner, HistoryValidationError, _run_git

RationaleChanges = Mapping[str, tuple[str, str]]
RationalePermit = Callable[[RationaleChanges], bool]


@dataclass(frozen=True, slots=True)
class RationaleAllowance:
    """One recorded commit transition that changed admitted cohort rationales."""

    commit: str
    parent: str
    adr: str
    changes: Mapping[str, tuple[str, str]]


_SUPP1_OLD = "97517185ca942010889bc00709e62f047629254bd920eade01eb69fffbff958d"
_SUPP1_NEW = "eaf5d961a046e9255bb6df23b110236dba34f8f0401fec12772ea2a1b927b75f"

ALLOWANCES: tuple[RationaleAllowance, ...] = (
    RationaleAllowance(
        commit="22e85faeecb9bb279f203620f0dcaf91951e5bc8",
        parent="231e7fa3fcc723998a881f9491c2061bbb3024d4",
        adr="docs/adr/2026/12/0245-retention-inventory-rationale-allowance.md",
        changes={
            "zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_owners": (_SUPP1_OLD, _SUPP1_NEW),
            "zzzzzzzzzzzz.cloe_rc010_w2_supp1.test_support": (_SUPP1_OLD, _SUPP1_NEW),
            "zzzzzzzzzzzz.cloe_rc010_w2_supp1.tools": (_SUPP1_OLD, _SUPP1_NEW),
        },
    ),
)


def rationale_digest(text: str) -> str:
    """Return the sha256 hex digest of one rationale string as UTF-8."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _digests_match(allowance: RationaleAllowance, changes: RationaleChanges) -> bool:
    observed = {
        cohort_id: (rationale_digest(old), rationale_digest(new))
        for cohort_id, (old, new) in changes.items()
    }
    return observed == dict(allowance.changes)


def lineage_permit(newer_commit: str) -> RationalePermit:
    """Permit a lineage-step change only on the exact recorded commit."""

    def permit(changes: RationaleChanges) -> bool:
        return any(
            allowance.commit == newer_commit and _digests_match(allowance, changes)
            for allowance in ALLOWANCES
        )

    return permit


def _contains(repo_root: Path, ancestor: str, descendant: str, runner: GitRunner) -> bool:
    completed = _run_git(
        repo_root, ["merge-base", "--is-ancestor", ancestor, descendant], runner
    )
    if completed.returncode not in {0, 1}:
        raise HistoryValidationError(
            "unsupported history: rationale allowance ancestry cannot be inspected"
        )
    return completed.returncode == 0


def _present(repo_root: Path, commit: str, runner: GitRunner) -> bool:
    completed = _run_git(repo_root, ["cat-file", "-e", f"{commit}^{{commit}}"], runner)
    return completed.returncode == 0


def candidate_permit(
    repo_root: Path, older_commit: str, candidate_commit: str, runner: GitRunner
) -> RationalePermit:
    """Permit a checked-versus-candidate change only across the recorded commit.

    The comparison crosses the allowance when the candidate contains the
    recorded commit and the older checked commit does not. Git is consulted
    only after the digests already match, so ordinary comparisons never pay
    for ancestry inspection.
    """

    def permit(changes: RationaleChanges) -> bool:
        for allowance in ALLOWANCES:
            if not _digests_match(allowance, changes):
                continue
            if not _present(repo_root, allowance.commit, runner):
                continue
            if _contains(repo_root, allowance.commit, candidate_commit, runner) and not _contains(
                repo_root, allowance.commit, older_commit, runner
            ):
                return True
        return False

    return permit


__all__ = [
    "ALLOWANCES",
    "RationaleAllowance",
    "RationaleChanges",
    "RationalePermit",
    "candidate_permit",
    "lineage_permit",
    "rationale_digest",
]
