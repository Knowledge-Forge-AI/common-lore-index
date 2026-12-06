"""Generated evidence for the primary held-out host admission boundary."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from types import SimpleNamespace

import pytest

from retrieval_body_study_contracts import BodyStudyRefusal
from retrieval_public_text_sources import closure_identity
from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_bytes, digest_json
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from retrieval_w5_matched_inputs import InputCommitment
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from w5_docker_native_study import _reviewed_command_shape_sha256, _verify_held_out_rank
from w5_heldout_prepare_primary import prepare_primary
from w5_native_model_runner import ModelInputPins
from w5_role_command_envelope import role_command_template_sha256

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
    assert _reviewed_command_shape_sha256(first, role) == _reviewed_command_shape_sha256(second, role)
    assert role_command_template_sha256(first) != role_command_template_sha256(second)
    assert _reviewed_command_shape_sha256(first, role) != _reviewed_command_shape_sha256(
        _template(role, source="4" * 64), role,
    )
    with pytest.raises(ValueError, match="w5_docker_heldout_command_shape"):
        _reviewed_command_shape_sha256(first[:-1], role)


def test_native_rank_must_match_spent_approval_and_reviewed_pins(tmp_path):
    tmp_path.chmod(0o700)
    template = _template("rank")
    envelope = _envelope()
    pins = envelope["pins"]
    closure = {"tools/model_worker.py": digest_bytes(b"fixture worker")}
    pins["worker_closure"] = closure_identity("worker", closure)
    commitment = InputCommitment("generated-preflight", "a" * 64, "b" * 64, "c" * 64, "d" * 64)
    pins["input_commitment"] = digest_json(asdict(commitment))
    pins["rank_command_shape"] = _reviewed_command_shape_sha256(template, "rank")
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
