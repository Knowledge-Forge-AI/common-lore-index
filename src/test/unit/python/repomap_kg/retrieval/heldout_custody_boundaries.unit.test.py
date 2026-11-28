"""Pure held-out receipt and retained-input custody boundary tests."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from common_lore_index_test_support.retrieval_evaluation_fixture import MIXED_V1_FIXTURE_ROOT
from common_lore_index_test_support.retrieval_evaluation_retained_fixture import (
    proposal as _proposal, receipt as _receipt, retained_attempt,
)
from retrieval_evaluation_admission import validate_admitted_input_manifest
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_mixed_heldout_grade import RANK_EXIT_SCHEMA, _validate_rank_exit
from retrieval_evaluation_mixed_request_projection import project_mixed_requests
from retrieval_supplement_primitives import canonical_bytes
from retrieval_evaluation_heldout import (
    HeldOutAdmissionPrerequisite,
    validate_held_out_admission,
)
from retrieval_evaluation_schema import (
    FreezeManifest,
    TaskCatalog,
    load_freeze_manifest,
    load_task_catalog,
)


def _digest(value: bytes) -> str:
    return "sha256:" + hashlib.sha256(value).hexdigest()


def _fixture_catalog_and_freeze() -> tuple[TaskCatalog, FreezeManifest]:
    return (
        load_task_catalog(MIXED_V1_FIXTURE_ROOT / "tasks" / "catalog-v1.json"),
        load_freeze_manifest(MIXED_V1_FIXTURE_ROOT / "freeze-v1.json"),
    )


def test_parent_receipt_accepts_immutable_proposal_and_completed_journal(tmp_path: Path) -> None:
    catalog, freeze = _fixture_catalog_and_freeze()
    directory, artifacts, closure, report = retained_attempt(
        tmp_path, freeze=freeze, catalog=catalog
    )
    proposal = _proposal(report, freeze=freeze, catalog=catalog)
    receipt = _receipt(proposal, freeze, catalog, artifacts, closure)
    assert (
        HeldOutAdmissionPrerequisite.from_mapping(receipt.to_dict()).to_dict()
        == receipt.to_dict()
    )

    with pytest.raises(ValueError, match="held_out_execution_forbidden_in_milestone"):
        validate_held_out_admission(
            receipt,
            proposal,
            catalog,
            freeze,
            live_candidate_digests=closure,
            calibration_directory=directory,
        )

    validate_held_out_admission(
        receipt,
        proposal,
        catalog,
        freeze,
        live_candidate_digests=closure,
        calibration_directory=directory,
        allow_held_out_in_current_milestone=True,
    )

    accepted_mapping = {**proposal, "status": "parent_accepted"}
    with pytest.raises(ValueError, match="criteria proposal status"):
        validate_held_out_admission(
            receipt,
            accepted_mapping,
            catalog,
            freeze,
            live_candidate_digests=closure,
            calibration_directory=directory,
            allow_held_out_in_current_milestone=True,
        )


def test_historical_reprojection_cannot_qualify_as_retained_calibration(
    tmp_path: Path,
) -> None:
    catalog, freeze = _fixture_catalog_and_freeze()
    directory, artifacts, closure, report = retained_attempt(
        tmp_path, freeze=freeze, catalog=catalog
    )
    proposal = _proposal(report, freeze=freeze, catalog=catalog)
    proposal["baseline_execution_purpose"] = "historical_journal_reprojection"
    receipt = _receipt(proposal, freeze, catalog, artifacts, closure)

    with pytest.raises(ValueError, match="historical"):
        validate_held_out_admission(
            receipt,
            proposal,
            catalog,
            freeze,
            live_candidate_digests=closure,
            calibration_directory=directory,
            allow_held_out_in_current_milestone=True,
        )


def test_criteria_must_derive_from_retained_report(tmp_path: Path) -> None:
    catalog, freeze = _fixture_catalog_and_freeze()
    directory, artifacts, closure, report = retained_attempt(
        tmp_path, freeze=freeze, catalog=catalog
    )
    proposal = _proposal(report, freeze=freeze, catalog=catalog)
    proposal["target_future_phase"] = "forged-future-phase"
    receipt = _receipt(proposal, freeze, catalog, artifacts, closure)

    with pytest.raises(ValueError, match="derive from the retained report"):
        validate_held_out_admission(
            receipt,
            proposal,
            catalog,
            freeze,
            live_candidate_digests=closure,
            calibration_directory=directory,
            allow_held_out_in_current_milestone=True,
        )


def test_retained_population_must_include_every_query_observation(tmp_path: Path) -> None:
    catalog, freeze = _fixture_catalog_and_freeze()
    directory, artifacts, closure, report = retained_attempt(
        tmp_path, freeze=freeze, catalog=catalog, truncate_observations=True
    )
    proposal = _proposal(report, freeze=freeze, catalog=catalog)
    receipt = _receipt(proposal, freeze, catalog, artifacts, closure)

    with pytest.raises(ValueError, match="W3 population"):
        validate_held_out_admission(
            receipt,
            proposal,
            catalog,
            freeze,
            live_candidate_digests=closure,
            calibration_directory=directory,
            allow_held_out_in_current_milestone=True,
        )


def test_receipt_rejects_tampered_completed_artifact(tmp_path: Path) -> None:
    catalog, freeze = _fixture_catalog_and_freeze()
    directory, artifacts, closure, report = retained_attempt(
        tmp_path, freeze=freeze, catalog=catalog
    )
    proposal = _proposal(report, freeze=freeze, catalog=catalog)
    receipt = _receipt(proposal, freeze, catalog, artifacts, closure)
    (directory / "report.json").write_bytes(b"{}\n")

    with pytest.raises(ValueError, match="terminal .* mismatch|terminal digest mismatch"):
        validate_held_out_admission(
            receipt,
            proposal,
            catalog,
            freeze,
            live_candidate_digests=closure,
            calibration_directory=directory,
            allow_held_out_in_current_milestone=True,
        )


def test_live_fixture_inputs_must_match_admitted_manifest(tmp_path: Path) -> None:
    fixture_root = tmp_path / "fixture"
    fixture_root.mkdir()
    input_path = fixture_root / "input.json"
    input_path.write_bytes(b"original\n")
    source = {"tools/synthetic.py": b"source\n"}
    closure = {path: _digest(data) for path, data in source.items()}
    declaration = {
        "attempt_id": "input-custody",
        "candidate_closure_digests": closure,
    }
    journal = admit_attempt(
        tmp_path / "attempts", declaration, source, input_files={"input.json": b"original\n"}
    )

    validate_admitted_input_manifest(journal, fixture_root=fixture_root)
    input_path.write_bytes(b"changed\n")
    with pytest.raises(ValueError, match="differ from the admitted"):
        validate_admitted_input_manifest(journal, fixture_root=fixture_root)
    input_path.unlink()
    with pytest.raises(ValueError, match="differ from the admitted"):
        validate_admitted_input_manifest(journal, fixture_root=fixture_root)


@pytest.mark.parametrize(
    ("updates", "error"),
    (
        ({"exit_code": False}, "rank_exit"),
        ({"exit_code": 1}, "rank_exit"),
        ({"rank_role_cleanup_proven": False}, "rank_exit"),
        ({"schedule_sha256": _digest(b"another schedule")}, "rank_exit_binding"),
        ({"attempt_id": "other-attempt"}, "rank_exit_binding"),
        ({"admission_sha256": _digest(b"another admission")}, "rank_exit_binding"),
        ({"rank_terminal_sha256": _digest(b"another terminal")}, "rank_exit_binding"),
    ),
)
def test_mixed_grade_requires_closed_exact_rank_attempt(updates: dict[str, object], error: str) -> None:
    receipt: dict[str, object] = {
        "schema": RANK_EXIT_SCHEMA,
        "attempt_id": "generated",
        "admission_sha256": _digest(b"admission"),
        "schedule_sha256": _digest(b"schedule"),
        "rank_terminal_sha256": _digest(b"terminal"),
        "exit_code": 0,
        "rank_role_cleanup_proven": True,
    }
    genuine = canonical_bytes(receipt)
    release = receipt | {"rank_exit_sha256": _digest(genuine)}
    _validate_rank_exit(genuine, release)
    raw = canonical_bytes(receipt | updates)
    with pytest.raises(ValueError, match="mixed_heldout:rank_exit_digest"):
        _validate_rank_exit(raw, release)
    with pytest.raises(ValueError, match=f"mixed_heldout:{error}$"):
        _validate_rank_exit(raw, release | {"rank_exit_sha256": _digest(raw)})


def test_custodian_projection_requires_independent_catalog_digest() -> None:
    with pytest.raises(ValueError, match="mixed_projection:catalog_digest"):
        project_mixed_requests(
            b"changed catalog bytes", expected_catalog_sha256=_digest(b"original catalog"),
            expected_cases=(), attempt_id="generated", destination_digests={},
        )
