"""Pure held-out receipt and retained-input custody boundary tests."""

from __future__ import annotations

from dataclasses import replace
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from common_lore_index_test_support.retrieval_evaluation_fixture import MIXED_V1_FIXTURE_ROOT
from common_lore_index_test_support.retrieval_evaluation_retained_fixture import (
    proposal as _proposal, receipt as _receipt, retained_attempt,
)
from retrieval_evaluation_admission import (
    admit_evaluation, candidate_source_files, runtime_profile, validate_admitted_input_manifest,
)
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_mixed_heldout_grade import RANK_EXIT_SCHEMA, _validate_rank_exit
from retrieval_evaluation_mixed_request_projection import project_mixed_requests, project_public_calibration_catalog
from retrieval_evaluation_public_calibration import execute_public_calibration
from retrieval_evaluation_public_calibration_inputs import (
    PROJECTION_MEMBER, SCHEMA as PUBLIC_CALIBRATION_SCHEMA, PublicCalibrationAnchors,
    read_public_calibration_catalog, read_public_calibration_fixture, stage_public_calibration_fixture,
)
from retrieval_evaluation_w3 import declare_w3_calibration_attempt
from retrieval_supplement_primitives import canonical_bytes
from retrieval_evaluation_heldout import (
    HeldOutAdmissionPrerequisite,
    validate_held_out_admission,
)
from retrieval_evaluation_schema import (
    FREEZE_MANIFEST_SCHEMA_VERSION, TASK_CATALOG_SCHEMA_VERSION, TASK_FAMILIES, EvaluationTask, FreezeManifest,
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



def _generated_public_calibration_rows(split: str = "calibration") -> list[dict[str, object]]:
    id_prefix = "generated" if split == "calibration" else split
    return [
        EvaluationTask(
            task_id=f"{id_prefix}-{family_index:02d}-{index:02d}", family=family, split=split,
            question="Find an absent generated marker.", permitted_query_plan={"query": "GeneratedMissing"},
            graph_id="mixed-v1", generation=1 + index % 2, selected_bindings=("core",),
            source_path_prefix=None, requested_mode="literal_captured_text", intended_match_surface="captured_text",
            comparability_stratum="body", comparator_exposure={
                "native": "authorized_bodies", "graph": "metadata",
                "reference": "projected_authorized_bodies", "lexical": "projected_authorized_bodies",
            }, gold_targets=(),
            expected_capability_state="available", expected_refusal_code=None, grading_rule="absent_answer",
        ).to_dict()
        for family_index, (family, (_, calibration_count, held_count)) in enumerate(TASK_FAMILIES.items())
        for index in range(calibration_count if split == "calibration" else held_count)
    ]


def test_public_calibration_fixture_archives_only_the_frozen_public_members(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "source"
    output = tmp_path / "isolated/public/input/mounted/fixture"
    source.mkdir(mode=0o700)
    output.mkdir(mode=0o700, parents=True)
    (source / "tasks").mkdir()
    (source / "tasks/catalog-v1.json").write_bytes(b"sealed-data-canary")
    public = b"generated public words"
    (source / "public.txt").write_bytes(public)
    full = TaskCatalog.from_mapping({
        "schema_version": TASK_CATALOG_SCHEMA_VERSION, "fixture_id": "generated",
        "tasks": _generated_public_calibration_rows() + _generated_public_calibration_rows("held_out"),
    })
    catalog_digest = full.catalog_digest()
    freeze = FreezeManifest(
        FREEZE_MANIFEST_SCHEMA_VERSION, "generated", catalog_digest,
        {"public.txt": _digest(public)}, {"public.txt": {"sha256": _digest(public)}},
        {"public.txt": {"sha256": _digest(public)}}, "generated", _digest(b"policy"),
    )
    freeze_raw = canonical_bytes(freeze.to_dict(), ascii_only=True)
    projection_raw = project_public_calibration_catalog(
        canonical_bytes(full.to_dict(), ascii_only=True), expected_catalog_sha256=catalog_digest,
    )
    assert b"held_out-" not in projection_raw
    anchors = PublicCalibrationAnchors(_digest(projection_raw), catalog_digest, _digest(freeze_raw))
    stage_public_calibration_fixture(
        source, output, freeze_raw=freeze_raw, projection_raw=projection_raw, anchors=anchors,
    )
    assert {path.relative_to(output).as_posix() for path in output.rglob("*") if path.is_file()} == {
        "public.txt", "freeze-v1.json", PROJECTION_MEMBER,
    }
    catalog, bundle = read_public_calibration_fixture(output, anchors=anchors)
    assert len(catalog.calibration_tasks()) == 24 and catalog.catalog_digest() == catalog_digest
    assert bundle.freeze_digest() == freeze.freeze_digest()
    assert catalog.calibration_tasks() == full.calibration_tasks()
    declaration = declare_w3_calibration_attempt(catalog, bundle)
    assert {
        "tools/retrieval_body_study_contracts.py", "tools/retrieval_body_study_files.py",
        "tools/retrieval_body_study_journal_io.py", "tools/retrieval_supplement_primitives.py",
    } <= declaration.candidate_closure_digests.keys()
    attempts = tmp_path / "attempts"
    attempts.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="full custodian catalog"):
        validate_held_out_admission(None, None, cast(TaskCatalog, catalog), bundle, live_candidate_digests={})
    with pytest.raises(ValueError, match="full custodian catalog"):
        admit_evaluation(
            replace(declaration, split="held_out"), catalog, bundle,
            attempt_root=attempts, pg_port=55433, supported_arms=declaration.arms,
        )

    wrong = tmp_path / "wrong"
    wrong.mkdir(mode=0o700)
    unsafe = replace(freeze, committed_fixture_files={"tasks/catalog-v1.json": _digest(b"sealed-data-canary")})
    unsafe_raw = canonical_bytes(unsafe.to_dict(), ascii_only=True)
    with pytest.raises(ValueError, match="public_calibration:unexpected_source_member"):
        stage_public_calibration_fixture(
            source, wrong, freeze_raw=unsafe_raw, projection_raw=projection_raw,
            anchors=replace(anchors, freeze_sha256=_digest(unsafe_raw)),
        )
    assert not any(wrong.iterdir())

    (output / "tasks/catalog-v1.json").write_bytes(b"unapproved archive member")
    runtime = runtime_profile(55433)
    sources = candidate_source_files(MIXED_V1_FIXTURE_ROOT.parents[4])
    with monkeypatch.context() as patch:
        patch.setattr("retrieval_evaluation_admission.MIXED_V1_FIXTURE_ROOT", output)
        patch.setattr("retrieval_evaluation_admission.candidate_source_files", lambda _: sources)
        patch.setattr("retrieval_evaluation_admission.runtime_profile", lambda _: runtime)
        with pytest.raises(ValueError, match="public_calibration:fixture_census"):
            admit_evaluation(
                declaration, catalog, bundle, attempt_root=attempts, pg_port=55433, supported_arms=declaration.arms,
            )
    assert not any(attempts.iterdir())
    with pytest.raises(ValueError, match="public_calibration:fixture_census"):
        read_public_calibration_fixture(output, anchors=anchors)
    (output / "tasks/catalog-v1.json").unlink()
    work = tmp_path / "work"
    work.mkdir(mode=0o700)
    with monkeypatch.context() as patch:
        patch.setattr("retrieval_evaluation_public_calibration.MIXED_V1_FIXTURE_ROOT", output)
        patch.setattr(os, "statvfs", lambda _: SimpleNamespace(f_flag=os.ST_RDONLY))
        with pytest.raises(ValueError, match="public_calibration:candidate_closure"):
            execute_public_calibration(
                anchors=anchors, expected_candidate_closure_sha256=_digest(b"wrong closure"),
                attempt_id="generated", work_dir=work, attempt_root=attempts,
                pg_host="127.0.0.1", pg_port=55433, pg_database="generated", pg_user="generated",
            )
    assert not any(attempts.iterdir()) and not any(work.iterdir())
    (output / "public.txt").unlink()
    (output / "public.txt").symlink_to(source / "public.txt")
    with pytest.raises(ValueError, match="public_calibration:fixture_symlink"):
        read_public_calibration_fixture(output, anchors=anchors)


def test_public_calibration_refuses_a_reserved_case_even_with_a_matching_projection_digest() -> None:
    rows = _generated_public_calibration_rows()
    rows[0]["split"] = "held_out"
    catalog_digest = _digest(b"approved catalog commitment")
    raw = canonical_bytes({
        "schema": PUBLIC_CALIBRATION_SCHEMA, "catalog_sha256": catalog_digest, "tasks": rows,
    }, ascii_only=True)
    with pytest.raises(ValueError, match="public_calibration:split"):
        read_public_calibration_catalog(
            raw, expected_projection_sha256=_digest(raw), expected_catalog_sha256=catalog_digest,
        )



def test_public_calibration_execution_requires_a_read_only_fixture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    work, attempts, fixture = (tmp_path / name for name in ("work", "attempts", "fixture"))
    for directory in (work, attempts, fixture):
        directory.mkdir(mode=0o700)
    monkeypatch.setattr("retrieval_evaluation_public_calibration.MIXED_V1_FIXTURE_ROOT", fixture)
    digest = _digest(b"generated")
    with pytest.raises(ValueError, match="public_calibration:fixture_not_read_only"):
        execute_public_calibration(
            anchors=PublicCalibrationAnchors(digest, digest, digest), expected_candidate_closure_sha256=digest,
            attempt_id="generated", work_dir=work, attempt_root=attempts,
            pg_host="127.0.0.1", pg_port=55433, pg_database="generated", pg_user="generated",
        )
    assert not any(attempts.iterdir())
