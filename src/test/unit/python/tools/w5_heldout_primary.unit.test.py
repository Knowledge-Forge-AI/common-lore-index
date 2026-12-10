"""Generated evidence for the primary held-out host admission boundary."""

from pathlib import Path
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from types import SimpleNamespace

import pytest

from retrieval_body_study_contracts import BodyStudyRefusal
from retrieval_public_text_sources import closure_identity
from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_bytes, digest_json
from retrieval_w5_matched_authority import PostgresAuthority, RankExitEvidence, SplitRuntimeAuthority
from retrieval_w5_matched_inputs import InputCommitment
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from w5_docker_native_study import _verify_held_out_rank
from retrieval_w5_matched_grade_process import GraderRuntimeWitness
from retrieval_w5_matched_publications import GradeConfigurationBinding
from w5_heldout_pre_guest_bindings import bind_pre_guest_approvals
from w5_native_control_issuer import PublicationFiles, RoleProgram, issue_grade_controls, issue_rank_controls
from w5_native_custody_base import ConfigurationGrant
from w5_postgres_grade_transition import StudyDatabase
from w5_restored_runtime_role_bindings import bind_grade_plan
from w5_retirement_attachment_draft import Endpoint
from w5_retirement_runtime_authority_draft import endpoint_sha256
from w5_heldout_prepare_primary import PreparedPrimary, prepare_primary
from w5_native_model_runner import ModelInputPins
from w5_role_command_envelope import (
    reviewed_command_shape_sha256, role_command_template, role_command_template_sha256,
)

_SOURCE = ("a" * 40, "b" * 40)
_COHORT = digest_bytes(b"fixture cohort")
_PIN_NAMES = (
    "protocol", "input_commitment", "rank_source", "grade_source", "rank_command_shape",
    "grade_command_shape", "release_wheel", "oci_archive", "model", "model_bootstrap", "model_requirements",
    "model_source_manifest", "worker_closure",
    "publication_recipe", "owner_plan",
)


def _envelope():
    return {
        "schema": "cloe-w5-heldout-runtime-v1", "commit": _SOURCE[0], "tree": _SOURCE[1],
        "cohort_sha256": _COHORT, "pins": {name: digest_bytes(name.encode()) for name in _PIN_NAMES},
    }


def _review(envelope):
    return {
        "schema": "cloe-w5-heldout-runtime-review-v1", "runtime_envelope_sha256": digest_bytes(envelope),
        "review_result_sha256": digest_bytes(b"fixture review result"), "verdict": "pass",
    }


def _prepare(ledger: Path, envelope, review=None, *, pinned_ledger=None):
    result = ledger.stat() if pinned_ledger is None else pinned_ledger.stat()
    envelope_raw = canonical_bytes(envelope)
    review_raw = canonical_bytes(_review(envelope_raw) if review is None else review)
    decision_raw = canonical_bytes({
        "schema": "cloe-w5-heldout-primary-activation-v1",
        "runtime_envelope_sha256": digest_bytes(envelope_raw), "review_receipt_sha256": digest_bytes(review_raw),
        "cohort_sha256": _COHORT, "ledger_device": result.st_dev, "ledger_inode": result.st_ino, "max_attempts": 1,
    })
    return prepare_primary(
        ledger, decision_raw=decision_raw, expected_decision=digest_bytes(decision_raw),
        runtime_envelope=envelope_raw, review_receipt=review_raw, expected_cohort=_COHORT, source=_SOURCE,
    )


def test_exact_runtime_spends_one_slot_and_refuses_reissue(tmp_path):
    ledger = tmp_path / "ledger"
    ledger.mkdir(mode=0o700)
    envelope = _envelope()
    prepared = _prepare(ledger, envelope)
    member, = ledger.iterdir()
    assert digest_bytes(member.read_bytes()) == prepared.reservation_sha256
    assert prepared.runtime.pins == envelope["pins"]
    review = _review(canonical_bytes(envelope)) | {"review_result_sha256": digest_bytes(b"second review")}
    with pytest.raises(BodyStudyRefusal, match="io:destination_exists"):
        _prepare(ledger, envelope, review)
    assert digest_bytes(member.read_bytes()) == prepared.reservation_sha256
    assert prepared.activation.cohort_sha256 == _COHORT


@pytest.mark.parametrize("change,match", [
    ({"commit": "c" * 40}, "source_changed"),
    ({"cohort_sha256": digest_bytes(b"different cohort")}, "cohort_changed"),
    ({"pins": {}}, "missing_fields"),
    ({"fixture_control": "interrupt"}, "unknown_fields"),
])
def test_runtime_substitution_has_no_side_effect(tmp_path, change, match):
    tmp_path.chmod(0o700)
    with pytest.raises(SupplementError, match=match):
        _prepare(tmp_path, _envelope() | change)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("change,match", [
    ({"schema": "cloe-w5-generated-review-v1"}, "wire"),
    ({"verdict": "needs-revision"}, "review_verdict"),
    ({"runtime_envelope_sha256": digest_bytes(b"some other runtime")}, "review_target"),
])
def test_review_must_accept_this_runtime(tmp_path, change, match):
    tmp_path.chmod(0o700)
    envelope = _envelope()
    with pytest.raises(SupplementError, match=match):
        _prepare(tmp_path, envelope, _review(canonical_bytes(envelope)) | change)
    assert not list(tmp_path.iterdir())


def test_replacement_ledger_refuses_before_writing_either_root(tmp_path):
    admitted, other = tmp_path / "admitted", tmp_path / "other"
    admitted.mkdir(mode=0o700)
    other.mkdir(mode=0o700)
    with pytest.raises(BodyStudyRefusal, match="io:pinned_root_changed"):
        _prepare(other, _envelope(), pinned_ledger=admitted)
    assert not list(admitted.iterdir()) and not list(other.iterdir())


def test_prepared_primary_can_be_handed_to_only_one_local_launcher(tmp_path):
    tmp_path.chmod(0o700)
    prepared = _prepare(tmp_path, _envelope())
    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(lambda _: prepared.claim_launch(), range(8)))
    assert outcomes.count(True) == 1


def _template(role, *, policy="1" * 64, source="2" * 64):
    return ("-I", "-B", "-c", "fixture bootstrap", role, "sha256:" + source, "--policy-sha256", policy,
            "--mode", "held_out", "--plan-sha256", "<approved-plan>", "--credential-file",
            "/postgres-config/" + role)


@pytest.mark.parametrize("role", ["rank", "grade"])
def test_frozen_command_shape_excludes_only_the_postapproval_policy(role):
    first = _template(role)
    second = _template(role, policy="3" * 64)
    assert reviewed_command_shape_sha256(first, role) == reviewed_command_shape_sha256(second, role)
    assert role_command_template_sha256(first) != role_command_template_sha256(second)
    assert reviewed_command_shape_sha256(first, role) != reviewed_command_shape_sha256(
        _template(role, source="4" * 64), role,
    )
    with pytest.raises(ValueError, match="w5_docker_heldout_command_shape"):
        reviewed_command_shape_sha256(first[:-1], role)


def test_native_rank_must_match_spent_approval_and_reviewed_pins(tmp_path):
    tmp_path.chmod(0o700)
    template = _template("rank")
    envelope = _envelope()
    pins = envelope["pins"]
    closure = {"tools/model_worker.py": digest_bytes(b"fixture worker")}
    pins["worker_closure"] = closure_identity("worker", closure)
    commitment = InputCommitment("generated-preflight", "a" * 64, "b" * 64, "c" * 64, "d" * 64)
    pins["input_commitment"] = digest_json(asdict(commitment))
    pins["rank_command_shape"] = reviewed_command_shape_sha256(template, "rank")
    pins["rank_source"] = template[5]
    prepared = _prepare(tmp_path, envelope)
    template = _template("rank", policy=prepared.activation.decision_sha256.removeprefix("sha256:"))
    unprefixed = {name: pin.removeprefix("sha256:") for name, pin in pins.items()}
    runtime = MatchedRuntimeWitness(
        unprefixed["rank_source"], role_command_template_sha256(template), unprefixed["worker_closure"],
        unprefixed["model"], unprefixed["model_requirements"], unprefixed["oci_archive"],
        unprefixed["publication_recipe"],
    )
    authority = SplitRuntimeAuthority(
        PostgresAuthority("b" * 64, "fixture_rank"), PostgresAuthority("c" * 64, "fixture_grade"),
        unprefixed["release_wheel"],
    )
    rank = MatchedLaunchPlan(
        commitment, "held_out", prepared.activation.decision_sha256.removeprefix("sha256:"),
        unprefixed["protocol"], runtime, (1000, 1), (1000, 2), (1000, 3), (1000, 4),
        split_runtime=authority,
    )
    lease = SimpleNamespace(
        rank_plan=rank, rank_approval_sha256=rank.identity(), rank_template=template,
        owner_plan_sha256=unprefixed["owner_plan"],
    )
    model = ModelInputPins(unprefixed["model_bootstrap"], unprefixed["model_source_manifest"], runtime.requirements_sha256,
                           runtime.artifact_profile_sha256)
    grade_source = unprefixed["grade_source"]
    _verify_held_out_rank(prepared, lease, model, grade_source, closure)
    with pytest.raises(ValueError, match="w5_docker_heldout_rank_pins"):
        _verify_held_out_rank(prepared, lease, replace(model, requirements="e" * 64), grade_source, closure)
    with pytest.raises(ValueError, match="w5_docker_heldout_rank_pins"):
        _verify_held_out_rank(prepared, lease, replace(model, bootstrap="e" * 64), grade_source, closure)
    with pytest.raises(ValueError, match="w5_docker_heldout_rank_pins"):
        _verify_held_out_rank(prepared, lease, replace(model, source_manifest="e" * 64), grade_source, closure)
    with pytest.raises(ValueError, match="w5_docker_heldout_rank_pins"):
        _verify_held_out_rank(prepared, lease, model, grade_source, {})
    lease.rank_plan = replace(rank, runtime=replace(runtime, requirements_sha256="e" * 64))
    lease.rank_approval_sha256 = lease.rank_plan.identity()
    with pytest.raises(ValueError, match="w5_docker_heldout_rank_pins"):
        _verify_held_out_rank(prepared, lease, replace(model, requirements="e" * 64), grade_source, closure)
    lease.rank_plan, lease.rank_approval_sha256 = rank, rank.identity()
    lease.rank_template = _template("rank", policy="3" * 64)
    with pytest.raises(ValueError, match="w5_docker_heldout_rank_pins"):
        _verify_held_out_rank(prepared, lease, model, grade_source, closure)
    lease.rank_template = template
    lease.rank_plan = replace(rank, operator_decision_sha256="f" * 64)
    lease.rank_approval_sha256 = lease.rank_plan.identity()
    with pytest.raises(ValueError, match="w5_docker_heldout_rank_authority"):
        _verify_held_out_rank(prepared, lease, model, grade_source, closure)


class _ForgedPrepared(PreparedPrimary):
    """Statically a PreparedPrimary; the exact-type gate must still refuse it."""


def _plain_sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def test_heldout_control_issuance_requires_pinned_stages(tmp_path):
    root = tmp_path
    ledger, ranking, grading = (root / name for name in ("ledger", "rank", "grade"))
    for directory in (ledger, ranking, grading):
        directory.mkdir(mode=0o700)
    rank_source, grade_source = b"fixture rank source", b"fixture grade source"
    (ranking / "role-source-manifest.json").write_bytes(rank_source)
    (grading / "role-source-manifest.json").write_bytes(grade_source)
    files = PublicationFiles(b"fixture recipe", b"fixture SQLite", b"fixture profile", b"fixture catalog", "a" * 64)
    rank_config = ConfigurationGrant((1000, 1), (("postgres.json", "b" * 64),), "rank-pass", "c" * 64)
    grade_config = ConfigurationGrant((1000, 2), (("postgres.json", "d" * 64),), "grade-pass", "e" * 64)
    rank_role = PostgresAuthority(digest_json(rank_config.members).removeprefix("sha256:"), "fixture_rank")
    grade_role = PostgresAuthority(digest_json(grade_config.members).removeprefix("sha256:"), "fixture_grade")
    split = SplitRuntimeAuthority(rank_role, grade_role, "f" * 64)
    runtime = MatchedRuntimeWitness(_plain_sha(rank_source), "1" * 64, "2" * 64, "3" * 64, "4" * 64, "5" * 64,
                                    sha256(files.recipe).hexdigest())
    commitment = InputCommitment("generated-control-issuer", "6" * 64, "7" * 64, "8" * 64, "9" * 64)
    rank_program = RoleProgram(b"generated rank bootstrap", _plain_sha(rank_source))
    grade_program = RoleProgram(b"generated grade bootstrap", _plain_sha(grade_source))
    envelope = _envelope()
    envelope["pins"].update(
        oci_archive="sha256:" + runtime.runtime_archive_sha256,
        release_wheel="sha256:" + split.release_artifact_sha256,
        input_commitment=digest_json(asdict(commitment)),
        publication_recipe=digest_bytes(files.recipe),
        model="sha256:" + runtime.artifact_profile_sha256,
        model_requirements="sha256:" + runtime.requirements_sha256,
        worker_closure="sha256:" + runtime.worker_source_sha256,
    )
    for role, program, config in (("rank", rank_program, rank_config), ("grade", grade_program, grade_config)):
        source_pin = "sha256:" + program.source_manifest_sha256
        template = role_command_template(
            role=role, bootstrap=program.bootstrap, bootstrap_sha256=_plain_sha(program.bootstrap),
            source_sha256=source_pin, policy_sha256="0" * 64, mode="held_out",
            credential=config.credential_name,
        )
        envelope["pins"][f"{role}_source"] = source_pin
        envelope["pins"][f"{role}_command_shape"] = reviewed_command_shape_sha256(template, role)
    prepared = _prepare(ledger, envelope)
    decision = prepared.activation.decision_sha256.removeprefix("sha256:")
    protocol = prepared.runtime.pins["protocol"].removeprefix("sha256:")
    rank_writes: dict[str, bytes] = {}
    grade_writes: dict[str, bytes] = {}
    rank_args = dict(
        root=ranking, publish=rank_writes.__setitem__, files=files,
        program=rank_program, configuration=rank_config,
        commitment=commitment, split=split, decision=decision, protocol=protocol, runtime=runtime,
        attempt_owner=(1000, 3), evaluator_owner=(1000, 4), authority_owner=(1000, 5),
        grade_authority_owner=(1000, 6),
    )

    def refused(action, expected):
        try:
            action()
        except ValueError as error:
            assert expected in str(error), str(error)
        else:
            raise AssertionError(f"expected refusal {expected}")

    refused(lambda: issue_rank_controls(**rank_args), "launch_cohort_mode")
    refused(lambda: issue_rank_controls(**(rank_args | {"decision": "0" * 64}), prepared_primary=prepared),
            "w5_control_issuer_heldout_approval")
    refused(lambda: issue_rank_controls(
        **(rank_args | {"commitment": replace(commitment, cases_sha256="0" * 64)}), prepared_primary=prepared,
    ), "w5_control_issuer_reviewed_controls")
    retagged = replace(runtime, artifact_profile_sha256="0" * 64)
    refused(lambda: issue_rank_controls(**(rank_args | {"runtime": retagged}), prepared_primary=prepared),
            "w5_reviewed_runtime:rank_witness_pins")
    assert not rank_writes
    rank, rank_command = issue_rank_controls(**rank_args, prepared_primary=prepared)
    assert rank.mode == rank_command[9] == "held_out" and "rank-plan.json" in rank_writes
    route = StudyDatabase("fixture_db", "fixture_admin", 160015)
    endpoint = Endpoint("a" * 64, 100, 200, (1, 2, 3, 4))
    catalog = digest_bytes(b"fixture catalog identity")
    retirement_scope = canonical_bytes({
        "schema": "cloe-w5-retirement-scope-v1", "launch_sha256": rank.identity(),
        "attachment_sha256": endpoint.attachment_sha256, "catalog_identity": catalog,
        "database": route.database, "supervisor": route.supervisor,
        "server_version_number": route.server_version_number,
    })
    retirement = canonical_bytes({
        "schema": "cloe-w5-retirement-runtime-v1", "scope_sha256": _plain_sha(retirement_scope),
        "endpoint_sha256": endpoint_sha256(endpoint),
    })
    rank_stage = dict(
        rank_raw=rank_writes["rank-plan.json"], expected_rank=rank.identity(), commitment=commitment,
        observed_runtime=rank.runtime, retirement_raw=retirement, expected_retirement=_plain_sha(retirement),
        retirement_scope_raw=retirement_scope, endpoint=endpoint, observe_endpoint=lambda: endpoint,
        route=route, catalog_identity=catalog,
    )
    refused(lambda: bind_pre_guest_approvals(prepared, **(rank_stage | {"expected_retirement": "0" * 64})),
            "w5_runtime_retirement_approval_pin")
    refused(lambda: bind_pre_guest_approvals(prepared, **(rank_stage | {"observed_runtime": retagged})),
            "w5_reviewed_runtime:rank_witness_pins")
    forged = _ForgedPrepared(prepared.activation, prepared.runtime, prepared.reservation_sha256)
    refused(lambda: bind_pre_guest_approvals(forged, **rank_stage), "w5_pre_guest_prepared")
    admitted_rank, retirement_runtime = bind_pre_guest_approvals(prepared, **rank_stage)
    assert admitted_rank == rank and retirement_runtime.endpoint == endpoint
    terminal = "2" * 64
    rank_exit = RankExitEvidence(rank.identity(), terminal, 0, True)
    grade_args = dict(
        root=grading, publish=grade_writes.__setitem__, rank=rank, rank_exit=rank_exit,
        already_admitted_rank_sha256=rank.identity(), observed_terminal_sha256=terminal, files=files,
        program=grade_program, configuration=grade_config,
        rank_custody_sha256="3" * 64, assessment_owner=(1000, 7), grade_owner=(1000, 8),
        grade_binding=GradeConfigurationBinding(rank_role.configuration_sha256, grade_role.configuration_sha256,
                                                "4" * 64, split),
        runtime=GraderRuntimeWitness(_plain_sha(grade_source), "5" * 64, rank.runtime.runtime_archive_sha256),
    )
    refused(lambda: issue_grade_controls(**grade_args), "w5_control_issuer_grade_runtime")
    refused(lambda: issue_grade_controls(
        **(grade_args | {"program": replace(grade_program, bootstrap=b"substitute bootstrap")}),
        prepared_primary=prepared,
    ), "w5_control_issuer_reviewed_controls")
    altered_rank = replace(rank, runtime=replace(rank.runtime, artifact_profile_sha256="0" * 64))
    altered_rank_pin = altered_rank.identity()
    altered_grade = grade_args | {
        "rank": altered_rank,
        "already_admitted_rank_sha256": altered_rank_pin,
        "rank_exit": replace(rank_exit, ranking_plan_sha256=altered_rank_pin),
    }
    refused(lambda: issue_grade_controls(**altered_grade, prepared_primary=prepared),
            "w5_reviewed_runtime:rank_witness_pins")
    assert not grade_writes
    grade, grade_command = issue_grade_controls(**grade_args, prepared_primary=prepared)
    assert grade_command[9] == "held_out" and grade.ranking_plan_sha256 == rank.identity()
    assert "grade-plan.json" in grade_writes
    grade_stage = dict(rank_plan=admitted_rank, observed_exit=rank_exit, reviewed_runtime=grade.runtime,
                       reviewed_grade_owner=grade.grade_owner)
    refused(lambda: bind_grade_plan(grade_writes["grade-plan.json"], independently_approved_grade_sha256="0" * 64,
                                    **grade_stage), "grade_plan_binding")
    assert bind_grade_plan(grade_writes["grade-plan.json"], independently_approved_grade_sha256=grade.identity(),
                           **grade_stage) == grade
