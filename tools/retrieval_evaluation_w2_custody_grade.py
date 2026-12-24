"""W2 custody steps 8 and 9 (W2-BUILD-12): release and grade.

- **Step 8, ``release``.** The custodian has already removed the setup work root, the control root and the request
  root and dropped the four setup and four control databases (runbook). ``release`` verifies that with ``teardown``,
  whose database census is bound to the custodian's endpoint (``psql -XAt`` with the password from a mode-0600 file),
  then runs ``grade_release`` with the teardown receipt it just built, the approved rank exit, the sealed binding and
  the two control receipts the step 6 approval names. Exactly three removed roots and eight dropped databases are
  accepted. It prints exactly ``release_sha256``, ``teardown_sha256``, ``setup_cost_sha256`` and
  ``stale_controls_sha256``.
- **Step 9, ``grade``.** Runs the caller's anchor guard, ``launch_grade`` with the four digests the step 8 approval
  names, then the guard again, also when the launch refuses. It prints exactly ``grade_exit_sha256`` and ``scorecard_sha256``.

``grade_role()`` is the shipped grade role; it is a module function so a generated rehearsal can replace it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_evaluation_w2_bounded_cli import read_input
from retrieval_evaluation_w2_custody_approvals import approved_bytes
from retrieval_evaluation_w2_custody_build import BINDING_MEMBER, field_of, step_arguments
import retrieval_evaluation_w2_custody_io as custody_io
from retrieval_evaluation_w2_grade_release import grade_release, shipped_grade_role, teardown
from retrieval_evaluation_w2_heldout_grade import launch_grade
from retrieval_evaluation_w2_rank_launch import RoleSpec
from retrieval_supplement_primitives import MAX_JSON_BYTES, digest_bytes, require

REMOVED_ROOTS = 3
DROPPED_DATABASES = 8
RELEASE_ROOTS = ("custody-root", "inputs-root", "attempts-root", "release-root", "grade-root")


def grade_role() -> RoleSpec:
    """The grade role both step 8 and step 9 run."""
    return shipped_grade_role()


def _roots(arguments: Any, names: Sequence[str]) -> dict[str, Path]:
    roots = {name: custody_io.plain_root(getattr(arguments, name.replace("-", "_"))) for name in names}
    require(custody_io.disjoint([*roots.values(), custody_io.REPO]), "w2_custody:roots")
    return roots


def _removed(paths: Sequence[Path]) -> tuple[Path, ...]:
    removed = tuple(custody_io.plain_root(path, exists=False) for path in paths)
    require(len(removed) == REMOVED_ROOTS and custody_io.disjoint(list(removed)), "w2_custody:teardown_roots")
    return removed


def release(argv: Sequence[str]) -> dict[str, Any]:
    """Step 8: verify the teardown, then publish the matched grade release."""
    arguments, approvals = step_arguments(
        argv, "release", paths=(*RELEASE_ROOTS, "rank-exit", "setup-cost", "stale-controls", "docker",
                                *custody_io.POSTGRES_PATHS),
        texts=("census-database", *custody_io.POSTGRES_TEXTS), many_paths=("removed-root",),
        many_texts=("dropped-database",))
    roots = _roots(arguments, RELEASE_ROOTS)
    removed = _removed(arguments.removed_root)
    databases = tuple(arguments.dropped_database)
    require(len(databases) == DROPPED_DATABASES == len(set(databases)), "w2_custody:teardown_databases")
    census = custody_io.database_census(arguments, database=arguments.census_database)
    rank_exit = approved_bytes(approvals, "rank", "rank_exit_sha256", read_input(arguments.rank_exit))
    setup_cost = approved_bytes(approvals, "admit", "setup_cost_sha256", read_input(arguments.setup_cost))
    stale = approved_bytes(approvals, "admit", "stale_controls_sha256", read_input(arguments.stale_controls))
    require(field_of(rank_exit, "grant_sha256") == approvals["rank"]["grant_sha256"], "w2_approval:digests")
    binding_sha256 = approvals["seal"]["binding_sha256"]
    binding = read_member(roots["custody-root"], BINDING_MEMBER, max_bytes=MAX_JSON_BYTES,
                          expected_sha256=binding_sha256)
    docker = custody_io.docker_cli(arguments.docker)
    checkout = custody_io.live_checkout()
    torn = teardown(rank_exit_raw=rank_exit, expected_rank_exit_sha256=approvals["rank"]["rank_exit_sha256"],
                    run_docker=docker, removed_roots=removed, databases=databases, database_census=census,
                    checkout=checkout)
    raw = grade_release(
        rank_exit_raw=rank_exit, expected_rank_exit_sha256=approvals["rank"]["rank_exit_sha256"], teardown_raw=torn,
        expected_teardown_sha256=digest_bytes(torn), binding_raw=binding, expected_binding_sha256=binding_sha256,
        setup_cost_raw=setup_cost, expected_setup_cost_sha256=approvals["admit"]["setup_cost_sha256"],
        stale_controls_raw=stale, expected_stale_controls_sha256=approvals["admit"]["stale_controls_sha256"],
        inputs_root=roots["inputs-root"], attempts_root=roots["attempts-root"], release_root=roots["release-root"],
        grade_root=roots["grade-root"], role=grade_role(), run_docker=docker, checkout=checkout)
    return {"release_sha256": digest_bytes(raw), "setup_cost_sha256": digest_bytes(setup_cost),
            "stale_controls_sha256": digest_bytes(stale), "teardown_sha256": digest_bytes(torn)}


GRADE_ROOTS = (*RELEASE_ROOTS, "exit-root")


def grade(argv: Sequence[str]) -> dict[str, Any]:
    """Step 9: anchor guard, one supervised grade and the scorecard, anchor guard."""
    arguments, approvals = step_arguments(argv, "grade", paths=(*GRADE_ROOTS, "docker", "anchor-guard"))
    roots = _roots(arguments, GRADE_ROOTS)
    approved = approvals["release"]
    custody_io.anchor_guard(arguments.anchor_guard, "before", "grade")
    try:
        raw = launch_grade(
            release_root=roots["release-root"], expected_release_sha256=approved["release_sha256"],
            expected_teardown_sha256=approved["teardown_sha256"],
            expected_setup_cost_sha256=approved["setup_cost_sha256"],
            expected_stale_controls_sha256=approved["stale_controls_sha256"], inputs_root=roots["inputs-root"],
            attempts_root=roots["attempts-root"], custody_root=roots["custody-root"], grade_root=roots["grade-root"],
            exit_root=roots["exit-root"], role=grade_role(), run_docker=custody_io.docker_cli(arguments.docker),
            checkout=custody_io.live_checkout())
    finally:
        custody_io.anchor_guard(arguments.anchor_guard, "after", "grade")
    scorecard = field_of(raw, "scorecard_sha256")
    require(type(scorecard) is str, "w2_custody:grade_exit")
    return {"grade_exit_sha256": digest_bytes(raw), "scorecard_sha256": scorecard}


STEPS: Mapping[str, Callable[[Sequence[str]], dict[str, Any]]] = {"release": release, "grade": grade}
