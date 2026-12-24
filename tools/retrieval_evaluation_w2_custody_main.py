"""W2 custodian CLI (W2-BUILD-12): one subcommand per run-order step, gated by the maintainer's approval records.

Usage: ``retrieval_evaluation_w2_custody_main.py <step> [--approval PATH ...] --option VALUE ...`` with ``<step>`` one
of ``intake``, ``select``, ``setup``, ``witness``, ``cells``, ``seal``, ``admit``, ``grant``, ``rank``, ``release``
and ``grade`` (run-order steps 1 to 9 with step 4b, ``cells``, from ``retrieval_evaluation_w2_custody_cells``; step 7
is ``grant`` then ``rank``; ``select`` to ``cells`` repeat per iteration), or the read-only ``diagnose``
(``retrieval_evaluation_w2_reach_diagnosis``, run-order RD; it gates its own ``select``, ``setup`` and ``witness``
approvals and is not a row of the approval table, the prerequisite table or ``STEPS``). The runbook is
``docs/ops/w2-successor-heldout.md``.

- **Interpreter.** ``main`` refuses unless optimization is off, bytecode writing is off, the working directory is
  outside the checkout and the product was imported from the checkout (``w2_custody:{interpreter,cwd,
  import_root}``).
- **Approvals.** Each step requires exactly its prerequisite approval records
  (``retrieval_evaluation_w2_custody_approvals``); the CLI never writes one.
- **Output.** One canonical ASCII JSON line of digests and aggregates, which for steps 3 to 9 is exactly the digest
  set that step's approval names (prompter ruling (d)), except that ``cells`` also prints its iteration, verdict and
  census (the W2 rerun spec's step 4b, part 7); or ``retrieval_evaluation_w2_custody_main refused: <code>``
  on stderr with exit status 2. No output names a path or case content.

``RankTeardown`` and ``execute_study`` are the mechanical port of ``draft-w2-execution-controller.py``
(``sha256:f523a9b9…``): the in-process order of steps 6 to 9 (setup and observation, rank release, rank, teardown
verified with no owned role left, grade release, grade and score). The CLI runs those steps as separate processes
with an approval between each, so it does not call ``execute_study``; the generated rehearsal drives the CLI steps
through it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
import os
import sys
from typing import Any, TypeVar

from retrieval_evaluation_w2_bounded_cli import run_bounded
from retrieval_evaluation_w2_custody_approvals import APPROVAL_FIELDS
import retrieval_evaluation_w2_custody_build as custody_build
import retrieval_evaluation_w2_custody_cells as custody_cells
import retrieval_evaluation_w2_custody_grade as custody_grade
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_custody_rank as custody_rank
import retrieval_evaluation_w2_reach_diagnosis as reach_diagnosis
from retrieval_supplement_primitives import digest_value, require

PROGRAM = custody_io.PROGRAM
_ALL_STEPS: Mapping[str, Callable[[Sequence[str]], dict[str, Any]]] = {
    **custody_build.STEPS, **custody_cells.STEPS, **custody_rank.STEPS, **custody_grade.STEPS,
}
STEPS: Mapping[str, Callable[[Sequence[str]], dict[str, Any]]] = {name: _ALL_STEPS[name] for name in APPROVAL_FIELDS}
READ_ONLY_STEPS: Mapping[str, Callable[[Sequence[str]], dict[str, Any]]] = reach_diagnosis.STEPS


_Observation = TypeVar("_Observation")
_RankRelease = TypeVar("_RankRelease")
_RankEvidence = TypeVar("_RankEvidence")
_GradeRelease = TypeVar("_GradeRelease")
_Scorecard = TypeVar("_Scorecard")


@dataclass(frozen=True)
class RankTeardown:
    rank_terminal_sha256: str
    rank_exit_sha256: str
    owned_role_count: int


def execute_study(
    *,
    setup: Callable[[], AbstractContextManager[Callable[[], _Observation]]],
    require_rank_release: Callable[[_Observation], _RankRelease],
    run_rank: Callable[[Callable[[], _Observation], _RankRelease], _RankEvidence],
    verify_teardown: Callable[[_RankEvidence], RankTeardown],
    require_grade_release: Callable[[_RankEvidence, RankTeardown], _GradeRelease],
    grade_and_score: Callable[[_RankEvidence, RankTeardown, _GradeRelease], _Scorecard],
) -> _Scorecard:
    """Own the lifecycle ordering. Callers supply exact verified role adapters and operator grants."""
    with setup() as observe:
        release = require_rank_release(observe())
        rank = run_rank(observe, release)
    teardown = verify_teardown(rank)
    digest_value(teardown.rank_terminal_sha256, "w2_controller:rank_terminal")
    digest_value(teardown.rank_exit_sha256, "w2_controller:rank_exit")
    require(type(teardown.owned_role_count) is int and teardown.owned_role_count == 0,
            "w2_controller:rank_resources_remain")
    grade_release = require_grade_release(rank, teardown)
    return grade_and_score(rank, teardown, grade_release)


def main(argv: Sequence[str] | None = None) -> int:
    """Run one step under the interpreter guards and print its bounded output."""
    words = list(sys.argv[1:] if argv is None else argv)

    def action() -> dict[str, Any]:
        custody_io.check_interpreter()
        steps = {**STEPS, **READ_ONLY_STEPS}
        require(bool(words) and words[0] in steps, "usage")
        return steps[words[0]](words[1:])

    return run_bounded(PROGRAM, action)


if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
