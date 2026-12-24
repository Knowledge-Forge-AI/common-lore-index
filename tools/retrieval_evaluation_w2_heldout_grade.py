"""W2 matched held-out grade and score (W2-BUILD-11, run-order step 9): one supervised grade role, then the scorecard.

Ported, non-mechanically, from ``draft-w2-owned-post-rank-grade.py`` and ``draft-w2-owned-grade-and-assess.py``. The
drafts staged an operator approval, a copied grade-release implementation and a catalog overlay, then ran a long-lived
container driven by ``exec``. Here the release set from step 8 (``retrieval_evaluation_w2_grade_release``) is the
approval: ``launch_grade`` reads ``release.json`` by the maintainer's release digest, and every other member by a digest
the release or the maintainer names. The grade role is created through ``StudyEngine`` with ``--network none`` and
run once by the W2-BUILD-10 supervisor; it calls ``grade_matched_attempt``. The custodian's custody root holds the eight
binding documents and is mounted read-only into the role only.

``launch_grade`` runs these steps in order:

1. reads the release, the rank exit, the teardown receipt and both control receipts by digest, and requires them to
   name the same exit, binding and live checkout (commit, tree, closure);
2. checks every root and role mount (plain, existing, disjoint), the entry, ``--network none``, an empty grade root and
   no grade exit or scorecard in the exit root;
3. reads the persisted rank inputs against the release's anchors, with the admitted closure equal to the live closure,
   and reads the completed attempt back against the exit;
4. runs exactly one grade role, which the supervisor removes in every case before an empty label census;
5. reads the grade root back after cleanup: exactly ``claim.json`` (the release bytes) and ``terminal.json`` (the
   role-reported digest, status ``completed``);
6. scores with ``assess_matched_release`` from the binding's custody documents, the rank journal and stdout, and the
   control receipts, and publishes ``<attempt>.scorecard.json`` and then ``<attempt>.grade-exit.json`` exclusively.

A refusal before step 4 leaves the release and grade root unused. A role that reached ``grade_verified_ranking``'s
claim uses up the release's grade root even when it refuses, because the shared grade publishes ``claim.json`` and a
failed ``terminal.json``; a new release over a new grade root is then needed. No exit is written on any refusal.
Refusals are bounded ``w2_grade_launch:<code>``, ``w2_rank_supervisor:<code>`` or the role's own bounded code.
"""

from collections.abc import Callable, Mapping
import os
from pathlib import Path

from retrieval_body_study_files import MAX_MEMBER_BYTES, publish_member, read_member
from retrieval_evaluation_matched_acceptance import MatchedAcceptancePins, assess_matched_release
from retrieval_evaluation_matched_binding import SOURCE_MEMBER, matched_document_pins
from retrieval_evaluation_matched_grade import _FIELDS, RELEASE_SCHEMA, TERMINAL_SCHEMA
from retrieval_evaluation_mixed_grade import read_grade_release
from retrieval_evaluation_w2_grade_exit import grade_exit, read_result_frame, read_teardown, scorecard
from retrieval_evaluation_w2_grade_release import (
    SETUP_COST_MEMBER, STALE_CONTROLS_MEMBER, TEARDOWN_MEMBER, admitted, check_role, engine_for, grade_mode_recipe,
    read_back, read_controls,
)
from retrieval_evaluation_w2_grade_role import RANK_EXIT_MEMBER, RELEASE_MEMBER
from retrieval_evaluation_w2_rank_exit import read_rank_exit
from retrieval_evaluation_w2_rank_launch import Checkout, RoleSpec
from retrieval_evaluation_w2_rank_supervisor import supervise_rank_role
from retrieval_evaluation_w2_seal_inputs import closure_sha256
from retrieval_supplement_primitives import MAX_JSON_BYTES, digest_bytes, fail, require, strict_json

GRADE_TERMINAL_MAX = 4 * 1024 * 1024
JOURNAL_MAX = 16 * 1024 * 1024


def _member(root: Path, name: str, expected: str | None, code: str, maximum: int = MAX_JSON_BYTES) -> bytes:
    try:
        return read_member(root, name, max_bytes=maximum, expected_sha256=expected)
    except (OSError, ValueError):
        fail(code)


def _grade_root_readback(grade_root: Path, release_raw: bytes, frame: Mapping[str, object]) -> bytes:
    try:
        listing = sorted(os.listdir(grade_root))
    except OSError:
        fail("w2_grade_launch:readback")
    require(listing == ["claim.json", "terminal.json"], "w2_grade_launch:readback")
    require(_member(grade_root, "claim.json", None, "w2_grade_launch:readback") == release_raw,
            "w2_grade_launch:readback")
    terminal = _member(grade_root, "terminal.json", None, "w2_grade_launch:readback", GRADE_TERMINAL_MAX)
    require(digest_bytes(terminal) == frame["grade_terminal_sha256"], "w2_grade_launch:terminal_report")
    try:
        record = strict_json(terminal, maximum_bytes=GRADE_TERMINAL_MAX)
    except ValueError:
        fail("w2_grade_launch:readback")
    require(type(record) is dict and record.get("schema") == TERMINAL_SCHEMA and record.get("status") == "completed",
            "w2_grade_launch:readback")
    return terminal


def launch_grade(
    *,
    release_root: Path,
    expected_release_sha256: str,
    expected_teardown_sha256: str,
    expected_setup_cost_sha256: str,
    expected_stale_controls_sha256: str,
    inputs_root: Path,
    attempts_root: Path,
    custody_root: Path,
    grade_root: Path,
    exit_root: Path,
    role: RoleSpec,
    run_docker: Callable[..., bytes],
    checkout: Checkout,
    timeout_seconds: float = 900.0,
) -> bytes:
    """Step 9: grade once in one supervised role, read back after cleanup, score, and publish the grade exit."""
    release_raw = _member(release_root, RELEASE_MEMBER, None, "w2_grade_launch:release")
    release = read_grade_release(release_raw, expected_release_sha256, RELEASE_SCHEMA, _FIELDS)
    release_sha256 = digest_bytes(release_raw)
    rank_exit_raw = _member(release_root, RANK_EXIT_MEMBER, None, "w2_grade_launch:rank_exit")
    exit_record = read_rank_exit(rank_exit_raw, release["rank_exit_sha256"])
    require(exit_record["binding_sha256"] == release["matched_binding_sha256"]
            and all(exit_record[key] == release[key] for key in ("attempt_id", "admission_sha256", "schedule_sha256",
                                                                 "destinations_sha256", "rank_terminal_sha256",
                                                                 "rank_journal_sha256", "native_stdout_sha256")),
            "w2_grade_launch:rank_exit")
    teardown_raw = _member(release_root, TEARDOWN_MEMBER, None, "w2_grade_launch:teardown")
    torn = read_teardown(teardown_raw, expected_teardown_sha256)
    require(torn["rank_exit_sha256"] == release["rank_exit_sha256"]
            and all(torn[key] == exit_record[key] for key in ("binding_sha256", "attempt_id", "commit", "tree",
                                                              "closure_sha256")), "w2_grade_launch:teardown")
    require((checkout.commit, checkout.tree) == (exit_record["commit"], exit_record["tree"])
            and closure_sha256(checkout.closure_digests) == exit_record["closure_sha256"], "w2_grade_launch:checkout")
    setup_raw = _member(release_root, SETUP_COST_MEMBER, None, "w2_grade_launch:controls")
    stale_raw = _member(release_root, STALE_CONTROLS_MEMBER, None, "w2_grade_launch:controls")
    read_controls(setup_cost_raw=setup_raw, expected_setup_cost_sha256=expected_setup_cost_sha256,
                  stale_controls_raw=stale_raw, expected_stale_controls_sha256=expected_stale_controls_sha256,
                  rank_exit=exit_record, closure=checkout.closure_digests, code="w2_grade_launch")
    roots = {"inputs": inputs_root, "attempts": attempts_root, "custody": custody_root, "grade": grade_root,
             "release": release_root}
    check_role(role, (*roots.values(), exit_root), "w2_grade_launch")
    attempt = release["attempt_id"]
    names = (f"{attempt}.scorecard.json", f"{attempt}.grade-exit.json")
    require(not os.listdir(grade_root), "w2_grade_launch:grade_root")
    require(not any(os.path.lexists(exit_root / name) for name in names), "w2_grade_launch:exit_exists")
    admission = admitted(inputs_root, release, release["matched_binding_sha256"], checkout, "w2_grade_launch")
    read_back(admission, attempts_root, exit_record, "w2_grade_launch")
    recipe = grade_mode_recipe(role, sdk_image=exit_record["role"]["sdk_image"], roots=roots,
                               release_sha256=release_sha256)
    entry_sha256 = digest_bytes(_member(role.entry.parent, role.entry.name, None, "w2_grade_launch:role_entry",
                                        MAX_MEMBER_BYTES))
    engine = engine_for(run_docker, exit_record["role"]["sdk_image"])
    outcome = supervise_rank_role(engine, recipe, timeout_seconds=timeout_seconds, read_frame=read_result_frame)
    frame = outcome.frame
    require(frame["attempt_id"] == attempt and frame["release_sha256"] == release_sha256,
            "w2_grade_launch:role_report")
    terminal = _grade_root_readback(grade_root, release_raw, frame)
    binding_raw = admission.source_files[SOURCE_MEMBER]
    pins = matched_document_pins(binding_raw, release["matched_binding_sha256"])
    documents = {name: _member(custody_root, name + ".json", pins[name], "w2_grade_launch:custody")
                 for name in ("criteria", "allocation", "freeze", "custody")}
    directory = attempts_root / attempt
    assessment = assess_matched_release(
        grade_raw=terminal, release_raw=release_raw,
        journal_raw=_member(directory, "observations.jsonl", release["rank_journal_sha256"],
                            "w2_grade_launch:readback", JOURNAL_MAX),
        criteria_raw=documents["criteria"], allocation_raw=documents["allocation"], setup_raw=setup_raw,
        stale_raw=stale_raw,
        native_stdout_raw=_member(directory, "native.stdout.jsonl", release["native_stdout_sha256"],
                                  "w2_grade_launch:readback", MAX_MEMBER_BYTES),
        binding_raw=binding_raw, freeze_raw=documents["freeze"], schedule_raw=admission.schedule,
        custody_raw=documents["custody"],
        pins=MatchedAcceptancePins(release["matched_binding_sha256"], digest_bytes(terminal), release_sha256,
                                   digest_bytes(setup_raw), digest_bytes(stale_raw)),
    )
    card = scorecard(release_sha256=release_sha256, grade_terminal_sha256=digest_bytes(terminal),
                     assessment=assessment)
    raw = grade_exit(
        release_sha256=release_sha256, rank_exit_sha256=release["rank_exit_sha256"],
        teardown_sha256=digest_bytes(teardown_raw), setup_cost_sha256=digest_bytes(setup_raw),
        stale_controls_sha256=digest_bytes(stale_raw), matched_binding_sha256=release["matched_binding_sha256"],
        attempt_id=attempt, grade_terminal_sha256=digest_bytes(terminal), scorecard_sha256=digest_bytes(card),
        commit=checkout.commit, tree=checkout.tree, closure_sha256=closure_sha256(checkout.closure_digests),
        role={"sdk_image": exit_record["role"]["sdk_image"], "recipe_sha256": recipe.sha256,
              "entry_sha256": entry_sha256, "container_id": outcome.container_id, "exit_code": outcome.exit_code,
              "oom_killed": outcome.oom_killed, "stderr_sha256": outcome.stderr_sha256},
    )
    try:
        publish_member(exit_root, names[0], card)
        publish_member(exit_root, names[1], raw)
    except (OSError, ValueError):
        fail("w2_grade_launch:exit_publish")
    return raw
