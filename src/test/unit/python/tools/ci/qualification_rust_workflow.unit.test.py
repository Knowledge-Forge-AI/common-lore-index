"""Executable workflow owners for the exact AMD Rust qualification projection."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Callable

import pytest

from ci.qualification_native_contracts import load_native_amd64_job_fragment, validate_d12_native_amd64_job
from ci.qualification_rust_contracts import (
    INSTALLED_RUN, INSTALLED_UPLOAD, NATIVE_PREPARATION_UPLOAD, validate_rust_qualification_job,
)
from ci.workflow_model import Workflow, load_workflow

ROOT = Path(__file__).resolve().parents[6]
WORKFLOW = ROOT / ".github/workflows/repomap-release-qualification.yml"


def _workflow(transform: Callable[[list[dict[str, Any]]], None] | None = None) -> Workflow:
    original = load_workflow(WORKFLOW)
    document = copy.deepcopy(original.document)
    steps = document["jobs"]["d12-native-amd64"]["steps"]
    if transform is not None:
        transform(steps)
    return Workflow(original.path, document)


def _fragment(transform: Callable[[list[dict[str, Any]]], None] | None = None) -> Workflow:
    jobs = copy.deepcopy(load_native_amd64_job_fragment())
    if transform is not None:
        transform(jobs["d12-native-amd64"]["steps"])
    return Workflow(WORKFLOW, {"jobs": jobs})


def _named(steps: list[dict[str, Any]], name: str) -> dict[str, Any]:
    [step] = [step for step in steps if step.get("name") == name]
    return step


def _indices(steps: list[dict[str, Any]]) -> tuple[int, int, int]:
    return (
        next(i for i, step in enumerate(steps) if step.get("name") == "Upload native D12 qualification evidence"),
        next(i for i, step in enumerate(steps) if step.get("name") == "Run Rust parser component qualification"),
        next(i for i, step in enumerate(steps) if step.get("name") == "Upload Rust parser component evidence"),
    )


def test_actual_public_workflow_has_one_ordered_always_gated_rust_pair() -> None:
    workflow = _workflow()
    assert validate_rust_qualification_job(workflow) == []
    d12, run, upload = _indices(workflow.jobs["d12-native-amd64"]["steps"])
    assert d12 < run < upload


def test_rust_workflow_provides_the_historical_checkpoint_ancestry() -> None:
    workflow = _workflow()
    checkout = workflow.jobs["d12-native-amd64"]["steps"][0]
    assert checkout["with"]["fetch-depth"] == 0
    for depth in (1, 2, None, False, "0"):
        def shallow(steps: list[dict[str, Any]], value: object = depth) -> None:
            steps[0]["with"]["fetch-depth"] = value
        assert any("history" in error for error in validate_rust_qualification_job(_workflow(shallow)))


@pytest.mark.parametrize("mutation", [
    lambda steps: steps.append(copy.deepcopy(next(step for step in steps if step.get("name") == "Run Rust parser component qualification"))),
    lambda steps: steps.append(copy.deepcopy(next(step for step in steps if step.get("name") == "Upload Rust parser component evidence"))),
    lambda steps: steps.remove(next(step for step in steps if step.get("name") == "Run Rust parser component qualification")),
    lambda steps: steps.remove(next(step for step in steps if step.get("name") == "Upload Rust parser component evidence")),
])
def test_step_multiplicity_is_closed(mutation: Callable[[list[dict[str, Any]]], None]) -> None:
    assert validate_rust_qualification_job(_workflow(mutation))


def test_run_and_upload_order_and_continue_on_error_are_closed() -> None:
    def reorder(steps: list[dict[str, Any]]) -> None:
        d12, run, upload = _indices(steps)
        steps[run], steps[upload] = steps[upload], steps[run]
        after_d12, after_run, after_upload = _indices(steps)
        assert after_d12 == d12 and after_d12 < after_upload < after_run

    assert validate_rust_qualification_job(_workflow(reorder))

    for name in ("Run Rust parser component qualification", "Upload Rust parser component evidence"):
        def weaken(steps: list[dict[str, Any]], step_name: str = name) -> None:
            next(step for step in steps if step.get("name") == step_name)["continue-on-error"] = True
        assert validate_rust_qualification_job(_workflow(weaken))


def test_shell_command_multiplicity_and_environment_bypass_are_refused() -> None:
    def duplicate_command(steps: list[dict[str, Any]]) -> None:
        step = next(step for step in steps if step.get("name") == "Run Rust parser component qualification")
        step["run"] = str(step["run"]) + "\n" + str(step["run"])
    assert validate_rust_qualification_job(_workflow(duplicate_command))

    def env_override(steps: list[dict[str, Any]]) -> None:
        step = next(step for step in steps if step.get("name") == "Run Rust parser component qualification")
        step["env"] = {"PYTHONPATH": "$" + "{GITHUB_WORKSPACE}/unreviewed"}
    assert validate_rust_qualification_job(_workflow(env_override))


def test_d12_and_rust_uploads_cannot_cross_claim_each_other() -> None:
    def cross_claim(steps: list[dict[str, Any]]) -> None:
        d12, _run, rust = _indices(steps)
        d12_with = dict(steps[d12]["with"])
        rust_with = dict(steps[rust]["with"])
        steps[d12]["with"] = {**d12_with, "name": rust_with["name"], "path": rust_with["path"]}
        steps[rust]["with"] = {**rust_with, "name": d12_with["name"], "path": d12_with["path"]}

    workflow = _workflow(cross_claim)
    rust_violations = validate_rust_qualification_job(workflow)
    d12_violations = validate_d12_native_amd64_job(workflow)
    assert rust_violations or d12_violations


def test_extra_artifact_upload_is_not_silently_accepted() -> None:
    def extra(steps: list[dict[str, Any]]) -> None:
        steps.append({
            "name": "Unreviewed upload", "if": "always()",
            "uses": "actions/upload-artifact@043fb46d1a93c77aae656e7c1c64a875d1fc6a0a",
            "with": {"name": "other", "path": "other"},
        })
    assert validate_rust_qualification_job(_workflow(extra))


@pytest.mark.parametrize(("name", "field", "value"), [
    (INSTALLED_RUN["name"], "if", "always()"),
    (INSTALLED_RUN["name"], "env", {"W6_SUPPLY_ROOT": "unverified"}),
    (INSTALLED_RUN["name"], "continue-on-error", True),
    (INSTALLED_UPLOAD["name"], "if", "always()"),
    (INSTALLED_UPLOAD["name"], "with", {"path": "private-work"}),
])
def test_installed_gate_and_success_only_receipt_are_closed(name: str, field: str, value: object) -> None:
    def mutate(steps: list[dict[str, Any]]) -> None:
        _named(steps, name)[field] = value

    for workflow in (_workflow(mutate), _fragment(mutate)):
        assert any("ordered projection" in finding for finding in validate_rust_qualification_job(workflow))


def test_maintained_fragment_satisfies_the_rust_and_upload_projection() -> None:
    fragment = _fragment()
    assert validate_rust_qualification_job(fragment) == []
    assert validate_d12_native_amd64_job(fragment) == []
    steps = fragment.jobs["d12-native-amd64"]["steps"]
    assert steps[-3:] == [INSTALLED_RUN, INSTALLED_UPLOAD, NATIVE_PREPARATION_UPLOAD]
    assert sum(str(step.get("uses", "")).startswith("actions/upload-artifact@") for step in steps) == 4


NATIVE_SUCCESS_OR_SKIPPED = ("$" + "{{ always() && (steps.native-preparation.outcome == 'success' || "
                             "steps.native-preparation.outcome == 'skipped') }}")


@pytest.mark.parametrize(("name", "expected"), [
    ("Seal native D12 qualification evidence", "d12-native-amd64 seal step must run with if: always()"),
    ("Upload native D12 qualification evidence", "d12-native-amd64 upload step must run with if: always()"),
    ("Run Rust parser component qualification",
     "d12-native-amd64 Rust run must be always-gated without continue-on-error"),
    ("Upload Rust parser component evidence",
     "d12-native-amd64 Rust upload must be always-gated without continue-on-error"),
])
def test_native_preparation_outcome_cannot_narrow_receipt_gates(name: str, expected: str) -> None:
    def narrow(steps: list[dict[str, Any]]) -> None:
        _named(steps, name)["if"] = NATIVE_SUCCESS_OR_SKIPPED

    for workflow in (_workflow(narrow), _fragment(narrow)):
        findings = validate_d12_native_amd64_job(workflow) + validate_rust_qualification_job(workflow)
        assert findings == ["repomap-release-qualification.yml: " + expected]


def _drop_native_upload(steps: list[dict[str, Any]]) -> None:
    steps.remove(NATIVE_PREPARATION_UPLOAD)


def _duplicate_native_upload(steps: list[dict[str, Any]]) -> None:
    steps.append(copy.deepcopy(NATIVE_PREPARATION_UPLOAD))


def _hoist_native_upload(steps: list[dict[str, Any]]) -> None:
    steps.remove(NATIVE_PREPARATION_UPLOAD)
    steps.insert(steps.index(INSTALLED_RUN), copy.deepcopy(NATIVE_PREPARATION_UPLOAD))


def _set_native_upload(field: str, value: object) -> Callable[[list[dict[str, Any]]], None]:
    def mutate(steps: list[dict[str, Any]]) -> None:
        _named(steps, NATIVE_PREPARATION_UPLOAD["name"])[field] = value
    return mutate


@pytest.mark.parametrize(("mutation", "expected"), [
    (_drop_native_upload, {"native image preparation upload must be the exact final step",
                           "AMD job must retain exactly four uploads"}),
    (_duplicate_native_upload, {"native image preparation upload must be the exact final step",
                                "AMD job must retain exactly four uploads"}),
    (_hoist_native_upload, {"native image preparation upload must be the exact final step",
                            "installed Rust run and receipt upload differ from the ordered projection"}),
    (_set_native_upload("if", "$" + "{{ always() && steps.native-preparation.outcome == 'success' }}"),
     {"native image preparation upload must be the exact final step"}),
    (_set_native_upload("if", "$" + "{{ always() && (steps.native-preparation.outcome == 'success' || "
                              "steps.native-preparation.outcome == 'failure') }}"),
     {"native image preparation upload must be the exact final step"}),
    (_set_native_upload("continue-on-error", True), {"native image preparation upload must be the exact final step"}),
    (_set_native_upload("with", {**NATIVE_PREPARATION_UPLOAD["with"], "if-no-files-found": "ignore"}),
     {"native image preparation upload must be the exact final step"}),
])
def test_native_preparation_receipt_upload_is_closed(
        mutation: Callable[[list[dict[str, Any]]], None], expected: set[str]) -> None:
    for workflow in (_workflow(mutation), _fragment(mutation)):
        findings = validate_rust_qualification_job(workflow)
        assert {finding.removeprefix("repomap-release-qualification.yml: d12-native-amd64 ")
                for finding in findings} == expected


@pytest.mark.parametrize("nesting", ["work_in_report", "report_in_work", "same"])
def test_work_and_uploaded_report_paths_cannot_overlap(tmp_path: Path, nesting: str) -> None:
    from ci.qualification_rust_shape import check_work_report_paths
    from common_lore_index.extractors.contracts.vocabulary import ContractError
    work, report = tmp_path / "work", tmp_path / "report"
    if nesting == "work_in_report":
        work = report / "private-work"
    elif nesting == "report_in_work":
        report = work / "reports"
    else:
        report = work
    with pytest.raises(ContractError, match="qualification_paths_overlap"):
        check_work_report_paths(work, report)
    check_work_report_paths(tmp_path / "separate-work", tmp_path / "separate-report")


def test_one_absolute_command_cutoff_never_resets_or_extends(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from ci import qualification_rust_shape as contracts
    from common_lore_index.extractors.contracts.vocabulary import ContractError
    clock = [100.0]
    monkeypatch.setattr(contracts.time, "monotonic", lambda: clock[0])
    cutoff = contracts.command_work_deadline()
    assert cutoff == 1300.0
    clock[0] = 200.0
    assert contracts.command_work_deadline(cutoff) == cutoff
    contracts.require_work_deadline(cutoff)
    clock[0] = cutoff
    with pytest.raises(ContractError, match="internal_deadline_exceeded"):
        contracts.require_work_deadline(cutoff)
