"""Compose the reviewed W5 role bindings without crossing rank and grade custody.

A non-complete rank terminal arrives as ``RankTerminalEvidence`` (W5 recovery spec sections 3.2 to 3.4, phase R3b):
it is bound to the rank plan and the independently observed terminal digest, and its record is returned with no
grade step. No transition, observer admission, grade authorization or grade plan is reached on that path.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager

from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_grade_process import GraderRuntimeWitness, MatchedGradePlan
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from w5_native_rank_exit_witness import RankTerminalEvidence


def run_separate_roles(
    *,
    owned_runtime: AbstractContextManager,
    bind_rank: Callable[[], MatchedLaunchPlan],
    start_and_close_rank: Callable[[MatchedLaunchPlan], RankExitEvidence | RankTerminalEvidence],
    verify_post_rank_cleanup: Callable[[], bool],
    observe_terminal_sha256: Callable[[], str],
    prepare_grade_database: Callable[[MatchedLaunchPlan, RankExitEvidence, str], None],
    observe_grade_database_sha256: Callable[[], str],
    await_grade_authorization: Callable[[RankExitEvidence, str, str], str],
    load_grade_plan: Callable[[], bytes],
    bind_grade: Callable[..., MatchedGradePlan],
    resolve_grade_runtime: Callable[[], GraderRuntimeWitness],
    reviewed_grade_owner: tuple[int, int],
    run_owned_grade: Callable[[MatchedGradePlan], bytes],
) -> bytes:
    """Release grade only after rank exit, database observer admission and separate verification."""
    result = None
    with owned_runtime:
        rank = bind_rank()
        require_match(type(rank) is MatchedLaunchPlan and rank.split_runtime is not None, "owner_split_rank_plan")
        observed = start_and_close_rank(rank)
        if isinstance(observed, RankTerminalEvidence):
            require_match(type(observed) is RankTerminalEvidence and observed.plan_sha256 == rank.identity()
                          and observed.terminal_sha256 == digest_value(observe_terminal_sha256()),
                          "owner_rank_terminal_witness")
            return observed.record()
        require_match(type(observed) is RankExitEvidence, "owner_rank_exit_shape")
        require_match(verify_post_rank_cleanup() is True, "owner_rank_cleanup")
        terminal = digest_value(observe_terminal_sha256())
        observed.verify(rank.identity(), terminal)
        prepare_grade_database(rank, observed, terminal)
        database = digest_value(observe_grade_database_sha256())
        authorization = digest_value(await_grade_authorization(observed, terminal, database))
        require_match(verify_post_rank_cleanup() is True, "owner_rank_cleanup_before_grade")
        require_match(digest_value(observe_grade_database_sha256()) == database, "owner_grade_database_drift")
        wire = load_grade_plan()
        require_match(type(wire) is bytes, "owner_grade_approval_shape")
        grade = bind_grade(
            wire,
            independently_approved_grade_sha256=authorization,
            rank_plan=rank, observed_exit=observed, reviewed_runtime=resolve_grade_runtime(),
            reviewed_grade_owner=reviewed_grade_owner,
        )
        require_match(verify_post_rank_cleanup() is True, "owner_rank_cleanup_before_grade")
        require_match(digest_value(observe_grade_database_sha256()) == database, "owner_grade_database_drift")
        result = run_owned_grade(grade)
    require_match(type(result) is bytes, "owner_runtime_incomplete")
    return result
