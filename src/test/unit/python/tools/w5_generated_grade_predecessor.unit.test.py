"""Prove grade follows only the rank mode its caller established, synthetic or held_out."""

import os
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Literal
from unittest.mock import patch

import pytest

from retrieval_body_study_files import publish_member
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json, strict_json
from retrieval_w5_matched_authority import PostgresAuthority, RankExitEvidence, SplitRuntimeAuthority
from retrieval_w5_matched_design import DRY_COHORT
from retrieval_w5_matched_inputs import InputCommitment
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRankingTerminal, MatchedRuntimeWitness
from retrieval_w5_matched_publications import GradeConfigurationBinding
from w5_generated_grade_predecessor import read_generated_grade_predecessor
from w5_generated_role_config import CONFIG_MEMBER, CREDENTIAL_MEMBER, RoleConfiguration
from w5_generated_role_staging import (
    ObservedGuestOwnership, bind_generated_grade_release, bind_native_qualification_grade_release,
)
from w5_heldout_prepare_primary import prepare_primary
from w5_host_evidence_backing import host_evidence_identity
from w5_native_control_issuer import PublicationFiles, RoleProgram
from w5_native_custody_base import ConfigurationEvidence, RankCustodyEvidence
from w5_native_qualification_authority import native_qualification_commitment
from w5_rank_custody_envelope import publish_rank_custody
import w5_heldout_role_staging as staging
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template

PAIR = "9" * 64
FILES = PublicationFiles(b"fixture recipe", b"fixture SQLite", b"fixture profile", b"fixture catalog", "a" * 64)
RANK_CONFIG = RoleConfiguration(PostgresAuthority(digest_json(((CONFIG_MEMBER, "b" * 64),))[7:], "rank_generated"),
                                "b" * 64, "c" * 64)
GRADE_CONFIG = RoleConfiguration(PostgresAuthority(digest_json(((CONFIG_MEMBER, "d" * 64),))[7:], "grade_generated"),
                                 "d" * 64, "e" * 64)
SPLIT = SplitRuntimeAuthority(RANK_CONFIG.authority, GRADE_CONFIG.authority, "f" * 64)
RUNTIME = MatchedRuntimeWitness("1" * 64, "2" * 64, "3" * 64, "4" * 64, "5" * 64, "6" * 64,
                                sha256(FILES.recipe).hexdigest())
OWNERS = ObservedGuestOwnership((1000, 3), (1000, 4), (1000, 5), (1000, 6), (1000, 1), (1000, 2), (1000, 8), (1000, 7))
GRADE_SOURCE = b"fixture grade source manifest"
GRADE_PROGRAM = RoleProgram(b"generated grade bootstrap", sha256(GRADE_SOURCE).hexdigest())
_COHORT = digest_bytes(b"fixture cohort")
_SOURCE = ("a" * 40, "b" * 40)
Mode = Literal["synthetic", "held_out"]
_PIN_NAMES = (
    "protocol", "input_commitment", "rank_source", "grade_source", "rank_command_shape", "grade_command_shape",
    "release_wheel", "oci_archive", "model", "model_bootstrap", "model_requirements", "model_source_manifest",
    "worker_closure", "publication_recipe", "owner_plan",
)


def _commitment(mode: Mode) -> InputCommitment:
    if mode == "held_out":
        return native_qualification_commitment()
    return InputCommitment(DRY_COHORT, "6" * 64, "7" * 64, "8" * 64, "9" * 64)


def _plan(mode: Mode, decision: str = "7" * 64, protocol: str = "8" * 64) -> MatchedLaunchPlan:
    plan = MatchedLaunchPlan(_commitment(mode), mode, decision, protocol, RUNTIME, OWNERS.attempt, OWNERS.evaluator,
                             OWNERS.rank_authority, OWNERS.grade_authority, split_runtime=SPLIT)
    plan.identity()
    return plan


def _private(root: Path, name: str) -> Path:
    path = root / name
    path.mkdir(mode=0o700)
    return path


def _write_rank_evidence(root: Path, rank: MatchedLaunchPlan, *, terminal_mode: str | None = None):
    """Publish the closed rank's terminal, journal and custody as the rank guest would."""
    authority, attempt = _private(root, "rank-authority"), _private(root, "attempt")
    rank_sha, commitment = rank.identity(), rank.commitment
    journal = canonical_bytes({
        "schema": "cloe-w5-matched-ranking-v1", "evaluation_sha256": commitment.evaluation_sha256,
        "cases_sha256": commitment.cases_sha256, "grading_sha256": commitment.grading_sha256,
        "publication_pair_sha256": PAIR, "event_seal": "e" * 64, "preflight": "ready", "postflight": "verified",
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
        ConfigurationEvidence((1000, 10), "c" * 64, ("b" * 64,), SPLIT.rank.configuration_sha256),
    )
    custody_sha = publish_rank_custody(authority, custody)
    return authority, attempt, RankExitEvidence(rank_sha, sha256(terminal).hexdigest(), 0, True), custody_sha


def _read(authority: Path, attempt: Path, rank, rank_exit, **mode):
    uid = os.getuid()
    return read_generated_grade_predecessor(
        authority=authority, attempt=attempt, host_authority_owner=host_evidence_identity(authority, uid),
        host_attempt_owner=host_evidence_identity(attempt, uid), guest_uid=uid, rank=rank, rank_exit=rank_exit,
        **mode,
    )


@pytest.mark.parametrize("mode", ("synthetic", "held_out"))
def test_predecessor_reads_the_closed_rank_of_the_established_mode(tmp_path: Path, mode: Mode) -> None:
    rank = _plan(mode)
    authority, attempt, rank_exit, custody_sha = _write_rank_evidence(tmp_path.resolve(), rank)
    predecessor = _read(authority, attempt, rank, rank_exit, mode=mode)
    assert predecessor.binding == GradeConfigurationBinding(SPLIT.rank.configuration_sha256,
                                                            SPLIT.grade.configuration_sha256, PAIR, SPLIT)
    assert predecessor.rank_custody_sha256 == custody_sha


@pytest.mark.parametrize(("plan_mode", "mode"), (
    ("synthetic", "held_out"), ("held_out", "synthetic"), ("held_out", "sealed"), ("held_out", None),
))
def test_predecessor_refuses_a_mode_other_than_the_rank_before_reading(tmp_path: Path, plan_mode: Mode, mode) -> None:
    rank = _plan(plan_mode)
    absent = tmp_path.resolve() / "absent"
    rank_exit = RankExitEvidence(rank.identity(), "0" * 64, 0, True)
    with pytest.raises(ValueError, match="w5_grade_predecessor_plan"):
        read_generated_grade_predecessor(
            authority=absent, attempt=absent, host_authority_owner=(0, 0), host_attempt_owner=(0, 0),
            guest_uid=os.getuid(), rank=rank, rank_exit=rank_exit, mode=mode,
        )
    assert not absent.exists()


def test_predecessor_requires_an_explicit_mode_and_a_matching_terminal(tmp_path: Path) -> None:
    rank = _plan("held_out")
    authority, attempt, rank_exit, _ = _write_rank_evidence(tmp_path.resolve(), rank, terminal_mode="synthetic")
    with pytest.raises(TypeError):
        _read(authority, attempt, rank, rank_exit)
    with pytest.raises(ValueError, match="w5_grade_predecessor_terminal"):
        _read(authority, attempt, rank, rank_exit, mode="held_out")


def _prepared(root: Path, rank_runtime: MatchedRuntimeWitness):
    """Review pins covering the held_out grade controls, as the activation would record them."""
    ledger = _private(root, "ledger")
    template = role_command_template(
        role="grade", bootstrap=GRADE_PROGRAM.bootstrap, bootstrap_sha256=sha256(GRADE_PROGRAM.bootstrap).hexdigest(),
        source_sha256="sha256:" + GRADE_PROGRAM.source_manifest_sha256, policy_sha256="0" * 64, mode="held_out",
        credential=CREDENTIAL_MEMBER,
    )
    pins = {name: digest_bytes(name.encode()) for name in _PIN_NAMES} | {
        "input_commitment": digest_json(asdict(native_qualification_commitment())),
        "rank_source": "sha256:" + rank_runtime.source_sha256, "grade_source": "sha256:" + GRADE_PROGRAM.source_manifest_sha256,
        "grade_command_shape": reviewed_command_shape_sha256(template, "grade"),
        "release_wheel": "sha256:" + SPLIT.release_artifact_sha256, "oci_archive": "sha256:" + rank_runtime.runtime_archive_sha256,
        "model": "sha256:" + rank_runtime.artifact_profile_sha256, "model_requirements": "sha256:" + rank_runtime.requirements_sha256,
        "worker_closure": "sha256:" + rank_runtime.worker_source_sha256,
        "publication_recipe": "sha256:" + rank_runtime.publication_recipe_sha256,
    }
    envelope = canonical_bytes({"schema": "cloe-w5-heldout-runtime-v1", "commit": _SOURCE[0], "tree": _SOURCE[1],
                                "cohort_sha256": _COHORT, "pins": pins})
    review = canonical_bytes({
        "schema": "cloe-w5-heldout-runtime-review-v1", "runtime_envelope_sha256": digest_bytes(envelope),
        "review_result_sha256": digest_bytes(b"fixture review result"), "verdict": "pass",
    })
    info = ledger.stat()
    decision = canonical_bytes({
        "schema": "cloe-w5-heldout-primary-activation-v1", "runtime_envelope_sha256": digest_bytes(envelope),
        "review_receipt_sha256": digest_bytes(review), "cohort_sha256": _COHORT,
        "ledger_device": info.st_dev, "ledger_inode": info.st_ino, "max_attempts": 1,
    })
    return prepare_primary(ledger, decision_raw=decision, expected_decision=digest_bytes(decision),
                           runtime_envelope=envelope, review_receipt=review, expected_cohort=_COHORT, source=_SOURCE)


def _release(root: Path, mode: Mode):
    prepared = _prepared(root, RUNTIME) if mode == "held_out" else None
    if prepared is None:
        rank = _plan(mode)
    else:
        rank = _plan(mode, prepared.activation.decision_sha256[7:], prepared.runtime.pins["protocol"][7:])
    authority, attempt, rank_exit, _ = _write_rank_evidence(root, rank)
    controls = _private(root, "grade-controls")
    (controls / "role-source-manifest.json").write_bytes(GRADE_SOURCE)
    if controls.lstat().st_gid == 0:
        os.chown(controls, -1, os.getgid())
    fixture = SimpleNamespace(
        inputs=SimpleNamespace(commitment=rank.commitment), database_roles={"grade": GRADE_CONFIG},
        mounts={"rank": {"/rank-authority": authority, "/attempt": attempt}, "grade": {"/controls": controls}},
    )
    approvals: list[tuple[str, str, str]] = []

    def approve_grade(expected: str, terminal: str, database: str) -> str:
        approvals.append((expected, terminal, database))
        return expected

    common = dict(fixture=fixture, files=FILES, program=GRADE_PROGRAM, owners=OWNERS, rank=rank,
                  rank_approval_sha256=rank.identity(), approve_grade=approve_grade,
                  guest_uid=os.getuid(), guest_gid=controls.lstat().st_gid)
    return rank, rank_exit, prepared, controls, approvals, common


@pytest.mark.parametrize("mode", ("synthetic", "held_out"))
def test_grade_release_follows_the_rank_mode_its_caller_established(tmp_path: Path, mode: Mode) -> None:
    rank, rank_exit, prepared, controls, approvals, common = _release(tmp_path.resolve(), mode)
    database = "a" * 64
    if prepared is not None:
        # The generated rehearsal binding derives synthetic and so still refuses a held_out rank.
        refused, _, _ = bind_generated_grade_release(**common)
        with pytest.raises(ValueError, match="w5_grade_predecessor_plan"):
            refused(rank_exit, rank_exit.ranking_terminal_sha256, database)
        assert sorted(path.name for path in controls.iterdir()) == ["role-source-manifest.json"] and not approvals
        authorize, load_plan, load_template = bind_native_qualification_grade_release(prepared_primary=prepared, **common)
    else:
        authorize, load_plan, load_template = bind_generated_grade_release(**common)
    expected = authorize(rank_exit, rank_exit.ranking_terminal_sha256, database)
    assert approvals == [(expected, rank_exit.ranking_terminal_sha256, database)]
    plan = strict_json(load_plan())
    assert plan["ranking_plan_sha256"] == rank.identity() and plan["ranking_terminal_sha256"] == rank_exit.ranking_terminal_sha256
    assert load_template()[9] == mode
    assert {"grade-plan.json", "rank-plan.json", "rank-exit.json", "entry-policy.json"} <= {
        path.name for path in controls.iterdir()}
    with pytest.raises(ValueError, match="w5_generated_grade_release_replay"):
        authorize(rank_exit, rank_exit.ranking_terminal_sha256, database)


def _bind(mode: Mode, common, prepared):
    if mode == "held_out":
        return bind_native_qualification_grade_release(prepared_primary=prepared, **common)
    return bind_generated_grade_release(**common)


def _substitute(expected: str, *_: str) -> str:
    return "0" * 64


def _refuse(*_: str) -> str:
    raise ValueError("matched_input:w5_fixture_grade_refused")


@pytest.mark.parametrize("mode", ("synthetic", "held_out"))
@pytest.mark.parametrize(("approval", "code"), (
    (_refuse, "w5_fixture_grade_refused"), (_substitute, "w5_generated_grade_release_approval"),
))
def test_no_grade_control_is_written_before_the_grade_approval_matches(tmp_path: Path, mode: Mode, approval, code):
    _rank, rank_exit, prepared, controls, _approvals, common = _release(tmp_path.resolve(), mode)
    authorize, load_plan, _ = _bind(mode, common | {"approve_grade": approval}, prepared)
    # Failure before observer creation: the release is bound but never asked for, so only program members exist.
    assert sorted(path.name for path in controls.iterdir()) == ["role-source-manifest.json"]
    with pytest.raises(ValueError, match=code):
        authorize(rank_exit, rank_exit.ranking_terminal_sha256, "a" * 64)
    # Failure after observer admission: the issued plan was never approved, so nothing was released.
    assert sorted(path.name for path in controls.iterdir()) == ["role-source-manifest.json"]
    with pytest.raises(ValueError, match="w5_generated_grade_release_unapproved"):
        load_plan()


def test_a_partial_release_write_never_leaves_a_grade_plan(tmp_path: Path) -> None:
    _rank, rank_exit, prepared, controls, approvals, common = _release(tmp_path.resolve(), "held_out")
    real = staging.bind_guest_member_publisher
    written: list[str] = []

    def failing(*args, **kwargs):
        publish = real(*args, **kwargs)

        def write(name: str, raw: bytes) -> None:
            if len(written) == 2:
                raise OSError("fixture write failure")
            written.append(name)
            publish(name, raw)

        return write

    with patch.object(staging, "bind_guest_member_publisher", failing):
        authorize, load_plan, _ = _bind("held_out", common, prepared)
    with pytest.raises(OSError, match="fixture write failure"):
        authorize(rank_exit, rank_exit.ranking_terminal_sha256, "a" * 64)
    assert len(approvals) == 1 and len(written) == 2 and "grade-plan.json" not in written
    assert not (controls / "grade-plan.json").exists()
    with pytest.raises(ValueError, match="w5_generated_grade_release_unapproved"):
        load_plan()
