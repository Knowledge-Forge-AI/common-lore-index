"""Committed, pinned allowances for recorded cohort-history exceptions.

Cohort rationales and cohort membership are immutable
(``validate_cohort_transition``). ADR 0245 records the historical exceptions
that cannot be removed without rewriting sealed history. Each exception is data
in this module, never an environment switch: a change is permitted only when
the compared pair crosses the recorded commit and the observed changes equal
the recorded set exactly. Rationale changes are pinned by cohort id and old
and new rationale digests; member moves by path, old cohort id and new
cohort id.

ADR 0245 also records quality findings in files that sealed-study results
bind byte-identically, so the files cannot be edited. Such findings are
excused from a root's profile result only while the file's sha256 and its
observed (check, code) findings equal the recorded pin exactly.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Any, Callable, Mapping

from ci.python_retention_history_git import GitRunner, HistoryValidationError, _run_git

RationaleChanges = Mapping[str, tuple[str, str]]
RationalePermit = Callable[[RationaleChanges], bool]
MemberMoves = Mapping[str, tuple[str, str]]
MovePermit = Callable[[MemberMoves], bool]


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


@dataclass(frozen=True, slots=True)
class MoveAllowance:
    """One recorded commit transition that moved admitted cohort members."""

    commit: str
    parent: str
    adr: str
    moves: Mapping[str, tuple[str, str]]


_W2_SUPP1 = "zzzzzzzzzzzz.cloe_rc010_w2_supp1"
_W2_SUPP2B = "zzzzzzzzzzzz.cloe_rc010_w2_supp2b"

MOVE_ALLOWANCES: tuple[MoveAllowance, ...] = (
    MoveAllowance(
        commit="22e85faeecb9bb279f203620f0dcaf91951e5bc8",
        parent="231e7fa3fcc723998a881f9491c2061bbb3024d4",
        adr="docs/adr/2026/12/0245-retention-inventory-rationale-allowance.md",
        moves={
            "src/test/unit/python/tools/retrieval_evaluation_w2_replacement_receipt.unit.test.py": (
                f"{_W2_SUPP1}.test_owners", f"{_W2_SUPP2B}.test_owners",
            ),
            "tools/retrieval_evaluation_w2_replacement_receipt.py": (
                f"{_W2_SUPP1}.tools", f"{_W2_SUPP2B}.tools",
            ),
        },
    ),
)


@dataclass(frozen=True, slots=True)
class RatchetAllowance:
    """One sealed-closure file whose exact bytes carry recorded quality findings."""

    path: str
    sha256: str
    findings: tuple[tuple[str, str], ...]
    adr: str


RATCHET_ALLOWANCES: tuple[RatchetAllowance, ...] = (
    RatchetAllowance(
        path="tools/retrieval_evaluation_w2_cohort.py",
        sha256="83a138d2ee0eb0f4c4bcce772a6879d3ff39beeef3c75ed7ae042e1fd01d8ff0",
        findings=(("ruff", "F401"), ("ruff", "F401")),
        adr="docs/adr/2026/12/0245-retention-inventory-rationale-allowance.md",
    ),
)
_PROFILE_CHECKS = ("ruff", "mypy", "file_length")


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
        return any(
            _digests_match(allowance, changes)
            and _crosses(repo_root, allowance.commit, older_commit, candidate_commit, runner)
            for allowance in ALLOWANCES
        )

    return permit


def _crosses(
    repo_root: Path, commit: str, older_commit: str, candidate_commit: str, runner: GitRunner
) -> bool:
    """Return whether the candidate contains the recorded commit and the older one does not."""
    if not _present(repo_root, commit, runner):
        return False
    return _contains(repo_root, commit, candidate_commit, runner) and not _contains(
        repo_root, commit, older_commit, runner
    )


def lineage_move_permit(newer_commit: str) -> MovePermit:
    """Permit a lineage-step member move only on the exact recorded commit."""

    def permit(moves: MemberMoves) -> bool:
        return any(
            allowance.commit == newer_commit and dict(moves) == dict(allowance.moves)
            for allowance in MOVE_ALLOWANCES
        )

    return permit


def candidate_move_permit(
    repo_root: Path, older_commit: str, candidate_commit: str, runner: GitRunner
) -> MovePermit:
    """Permit a checked-versus-candidate member move only across the recorded commit.

    Git is consulted only after the observed moves equal a recorded set.
    """

    def permit(moves: MemberMoves) -> bool:
        return any(
            dict(moves) == dict(allowance.moves)
            and _crosses(repo_root, allowance.commit, older_commit, candidate_commit, runner)
            for allowance in MOVE_ALLOWANCES
        )

    return permit


def _finding_code(check: str, finding: Mapping[str, Any]) -> str:
    return "file-length" if check == "file_length" else str(finding.get("code", ""))


def _file_sha256(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def excuse_pinned_findings(result: dict[str, Any], repo_root: Path) -> dict[str, Any]:
    """Excuse one root profile result's findings that a recorded allowance pins exactly.

    A pinned file's findings are excused only when the file is analyzed, its
    sha256 equals the pin and its observed (check, code) multiset equals the
    pin; otherwise nothing of that file is excused. Excused findings move to
    ``excused_findings`` and each check's status and count are recomputed from
    what remains. Incomplete or failed tool runs are returned unchanged.
    """
    checks = result.get("checks")
    if (
        result.get("tool_failure") or not isinstance(checks, dict) or set(checks) != set(_PROFILE_CHECKS)
        or any(not isinstance(check, dict) or check.get("completed") is not True
               or not isinstance(check.get("findings"), list) for check in checks.values())
    ):
        return result
    analyzed = set(result.get("analyzed_paths") or ())
    excused: set[tuple[str, int]] = set()
    for allowance in RATCHET_ALLOWANCES:
        if allowance.path not in analyzed:
            continue
        own = [(name, index) for name in _PROFILE_CHECKS
               for index, finding in enumerate(checks[name]["findings"])
               if isinstance(finding, dict) and finding.get("path") == allowance.path]
        observed = sorted((name, _finding_code(name, checks[name]["findings"][index])) for name, index in own)
        if observed == sorted(allowance.findings) and _file_sha256(
            repo_root / allowance.path
        ) == allowance.sha256:
            excused.update(own)
    if not excused:
        return result
    updated: dict[str, Any] = {}
    for name in _PROFILE_CHECKS:
        check = checks[name]
        kept = [f for index, f in enumerate(check["findings"]) if (name, index) not in excused]
        dropped = [f for index, f in enumerate(check["findings"]) if (name, index) in excused]
        updated[name] = dict(check, findings=kept, count=len(kept), status="failed" if kept else "passed")
        if dropped:
            updated[name]["excused_findings"] = dropped
    passed = all(check["status"] == "passed" for check in updated.values())
    return dict(result, checks=updated, status="passed" if passed else "failed")


__all__ = [
    "ALLOWANCES",
    "MOVE_ALLOWANCES",
    "MemberMoves",
    "MoveAllowance",
    "MovePermit",
    "RATCHET_ALLOWANCES",
    "RatchetAllowance",
    "RationaleAllowance",
    "RationaleChanges",
    "RationalePermit",
    "candidate_move_permit",
    "candidate_permit",
    "excuse_pinned_findings",
    "lineage_move_permit",
    "lineage_permit",
    "rationale_digest",
]
