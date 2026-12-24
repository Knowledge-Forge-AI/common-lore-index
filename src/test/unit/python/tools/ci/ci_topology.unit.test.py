"""Topology contracts and verified hermetic gate copy set validation."""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[6]
TOOLS_ROOT = ROOT / "tools"
TOOLS_CI = TOOLS_ROOT / "ci"
if str(TOOLS_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOLS_ROOT))

from ci import ci_topology
from ci.ci_topology import check_topology
from ci.ci_topology_contracts import (
    MAIN_SYSTEM_GATE_WORKFLOW,
    STAGING_GATE_WORKFLOW,
    TRUSTED_GATE_COPY_SET,
    check_trusted_gate_copy_set,
)
from ci.ci_topology_gates import _check_main_system_gate, _check_staging_gate
from ci.qualification_native_contracts import (
    project_public_qualification_workflow,
    validate_d12_native_amd64_job,
    validate_d12_system_hold_step,
)
from ci.workflow_model import Workflow, load_workflow
from src.test.unit.python.tools.ci.d12_hosted_workflow_fixture import (
    PUBLIC_RELEASE_QUALIFICATION_WORKFLOW_TEXT,
    write_public_qualification_workflow_tree,
)

WORKFLOWS_DIR = ROOT / ".github/workflows"
STAGING_WORKFLOW_PATH = WORKFLOWS_DIR / STAGING_GATE_WORKFLOW
MAIN_WORKFLOW_PATH = WORKFLOWS_DIR / MAIN_SYSTEM_GATE_WORKFLOW
RELEASE_WORKFLOW_PATH = WORKFLOWS_DIR / "repomap-release-qualification.yml"


def test_production_gate_workflows_satisfy_topology_contracts() -> None:
    if not STAGING_WORKFLOW_PATH.exists():
        assert check_topology(ROOT) == ()
        release_wf = load_workflow(RELEASE_WORKFLOW_PATH)
        assert _check_staging_gate(release_wf) == []
        assert _check_main_system_gate(release_wf) == []
        return

    staging_wf = load_workflow(STAGING_WORKFLOW_PATH)
    staging_violations = _check_staging_gate(staging_wf)
    assert staging_violations == [], f"staging gate violations: {staging_violations}"

    main_wf = load_workflow(MAIN_WORKFLOW_PATH)
    main_violations = _check_main_system_gate(main_wf)
    assert main_violations == [], f"main system gate violations: {main_violations}"


def test_retired_workflows_remain_absent() -> None:
    if STAGING_WORKFLOW_PATH.exists():
        pytest.skip("withheld in private workspace: standalone gate workflows present")
    for retired in (
        "repomap-main-source-policy.yml",
        "repomap-main-system-gate.yml",
        "repomap-staging-gate.yml",
        "repomap-static-analysis.yml",
        "repomap-unit-tests.yml",
    ):
        assert not (WORKFLOWS_DIR / retired).exists(), f"Retired workflow {retired} must not exist"


def test_candidate_bindings_and_gate_request_present_in_release_workflow() -> None:
    if not RELEASE_WORKFLOW_PATH.exists():
        pytest.skip("withheld in private workspace: release-qualification workflow absent")
    workflow = load_workflow(RELEASE_WORKFLOW_PATH)
    commands = "\n".join(workflow.run_commands())
    assert "git rev-parse HEAD" in commands
    assert "git rev-parse 'HEAD^{tree}'" in commands
    assert "git rev-parse 'HEAD^1'" in commands
    assert "git rev-parse 'HEAD^2'" in commands
    assert "export CANDIDATE_SHA CANDIDATE_TREE CANDIDATE_BASE_PARENT CANDIDATE_HEAD_PARENT" in commands
    assert "repomap-ci-gate-request-v1" in commands
    assert "gate-request.json" in commands


@pytest.mark.parametrize(
    ("workflow_path", "gate_name"),
    [
        (STAGING_WORKFLOW_PATH, "repomap-staging-gate.yml"),
        (MAIN_WORKFLOW_PATH, "repomap-main-system-gate.yml"),
    ],
)
def test_trusted_gate_copy_set_is_exact_in_both_workflows(
    workflow_path: Path, gate_name: str
) -> None:
    if not workflow_path.exists():
        pytest.skip(f"withheld in public projection: {gate_name} absent")
    workflow = load_workflow(workflow_path)
    steps = workflow.steps()
    preserve_step = next(
        (step for step in steps if "Preserve the trusted gate contract" in str(step.get("name", ""))),
        None,
    )
    assert preserve_step is not None, f"{gate_name} missing preserve step"
    text = str(preserve_step.get("run", ""))

    assert 'mkdir -p "${RUNNER_TEMP}/ci"' in text
    last_pos = -1
    for src, dst in TRUSTED_GATE_COPY_SET:
        cmd = f"cp {src} {dst}"
        assert cmd in text, f"{gate_name} missing copy command: {cmd}"
        pos = text.find(cmd)
        assert pos > last_pos, f"{gate_name} copy command out of order: {cmd}"
        last_pos = pos


@pytest.mark.parametrize(
    "workflow_path",
    [STAGING_WORKFLOW_PATH, MAIN_WORKFLOW_PATH],
)
def test_trusted_copy_set_provenance_and_ordering(workflow_path: Path) -> None:
    if not workflow_path.exists():
        pytest.skip(f"withheld in public projection: {workflow_path.name} absent")
    workflow: Workflow = load_workflow(workflow_path)
    steps = workflow.steps()

    trusted_checkout_idx = next(
        i for i, step in enumerate(steps)
        if str(step.get("uses", "")).startswith("actions/checkout@")
        and step.get("with", {}).get("ref") == "${{ github.sha }}"
    )
    preserve_idx = next(
        i for i, step in enumerate(steps)
        if "Preserve the trusted gate contract" in str(step.get("name", ""))
    )
    candidate_checkout_idx = next(
        i for i, step in enumerate(steps)
        if str(step.get("uses", "")).startswith("actions/checkout@")
        and str(step.get("with", {}).get("ref", "")).startswith("refs/pull/")
    )

    assert trusted_checkout_idx < preserve_idx < candidate_checkout_idx


def test_check_trusted_gate_copy_set_detects_missing_directory() -> None:
    steps: list[Mapping[str, object]] = [
        {"run": "cp tools/ci/gate_contract.py \"${RUNNER_TEMP}/gate_contract.py\""}
    ]
    violations = check_trusted_gate_copy_set("test.yml", steps, 0)
    assert any("must create ci directory" in v for v in violations)


@pytest.mark.parametrize("missing_src,missing_dst", TRUSTED_GATE_COPY_SET)
def test_check_trusted_gate_copy_set_detects_missing_command(
    missing_src: str, missing_dst: str
) -> None:
    lines = ['mkdir -p "${RUNNER_TEMP}/ci"']
    for src, dst in TRUSTED_GATE_COPY_SET:
        if src != missing_src:
            lines.append(f"cp {src} {dst}")
    steps: list[Mapping[str, object]] = [{"run": "\n".join(lines)}]

    violations = check_trusted_gate_copy_set("test.yml", steps, 0)
    expected = f"missing copy command: cp {missing_src} {missing_dst}"
    assert any(expected in v for v in violations), violations


def test_check_trusted_gate_copy_set_detects_reversed_order() -> None:
    lines = ['mkdir -p "${RUNNER_TEMP}/ci"']
    for src, dst in reversed(TRUSTED_GATE_COPY_SET):
        lines.append(f"cp {src} {dst}")
    steps: list[Mapping[str, object]] = [{"run": "\n".join(lines)}]

    violations = check_trusted_gate_copy_set("test.yml", steps, 0)
    assert any("order is invalid" in v for v in violations), violations


def test_check_trusted_gate_copy_set_empty_when_no_preserve_step() -> None:
    assert check_trusted_gate_copy_set("test.yml", [], None) == []


@pytest.mark.parametrize("extra", (
    'cp candidate.py "${RUNNER_TEMP}/ci/gate_contract_bindings.py"',
    'cp tools/ci/*.py "${RUNNER_TEMP}/ci/"',
))
def test_trusted_copy_set_rejects_extra_or_overwriting_commands(extra: str) -> None:
    lines = ['mkdir -p "${RUNNER_TEMP}/ci"']
    lines.extend(f"cp {source} {destination}" for source, destination in TRUSTED_GATE_COPY_SET)
    steps: list[Mapping[str, object]] = [{"run": "\n".join([*lines, extra])}]
    assert any("exact declared copy set" in item
               for item in check_trusted_gate_copy_set("test.yml", steps, 0))


def test_release_qualification_workflow_contains_native_d12_unit_bootstrap_and_system_hold() -> None:
    wf = load_workflow(RELEASE_WORKFLOW_PATH)
    assert validate_d12_native_amd64_job(wf) == []
    assert validate_d12_system_hold_step(wf) == []
    unit_steps = wf.job_steps("unit-tests")
    commands = [str(step.get("run", "")) for step in unit_steps]
    bootstrap_cmd = "python tools/ci/psycopg_bootstrap.py --python python"
    lock_cmd = "python -m pip install --require-hashes --no-deps --requirement tools/ci/project_dependencies.lock"
    assert bootstrap_cmd in commands
    assert lock_cmd in commands
    assert commands.index(bootstrap_cmd) < commands.index(lock_cmd)
    lock_step = next(step for step in unit_steps if step.get("run") == lock_cmd)
    assert lock_step.get("env") == {"PIP_ONLY_BINARY": ":all:"}


def test_projected_public_release_qualification_topology_requires_four_runners_and_native_contracts(
    tmp_path: Path,
) -> None:
    repo_dir = tmp_path / "repo"
    projected = project_public_qualification_workflow(PUBLIC_RELEASE_QUALIFICATION_WORKFLOW_TEXT)
    write_public_qualification_workflow_tree(repo_dir, projected)
    assert check_topology(repo_dir) == ()


def test_only_exact_project_pages_workflow_is_exempt_from_release_topology(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_dir = tmp_path / "repo"
    projected = project_public_qualification_workflow(PUBLIC_RELEASE_QUALIFICATION_WORKFLOW_TEXT)
    write_public_qualification_workflow_tree(repo_dir, projected)
    pages = repo_dir / ".github" / "workflows" / "project-pages.yml"
    approved = b"name: Pages\non:\n  push:\n    branches: [main]\njobs:\n  pages:\n    runs-on: ubuntu-latest\n"
    monkeypatch.setattr(ci_topology, "_PROJECT_PAGES_SHA256", hashlib.sha256(approved).hexdigest())
    pages.write_bytes(approved)
    assert check_topology(repo_dir) == ()

    pages.write_bytes(approved.replace(b"[main]", b"[staging]"))
    assert any("project-pages.yml: unexpected workflow file" in item for item in check_topology(repo_dir))

    impostor = pages.with_name("duplicate-pages.yml")
    pages.rename(impostor)
    impostor.write_bytes(approved)
    assert any("duplicate-pages.yml: unexpected workflow file" in item for item in check_topology(repo_dir))


def test_unprojected_three_runner_public_workflow_is_rejected_by_connected_topology(
    tmp_path: Path,
) -> None:
    repo_dir = tmp_path / "repo"
    write_public_qualification_workflow_tree(repo_dir, PUBLIC_RELEASE_QUALIFICATION_WORKFLOW_TEXT)
    violations = check_topology(repo_dir)
    assert any("d12-native-amd64" in item for item in violations)
    assert "the canonical test runner count differs from the topology, found 3" in violations
    assert "the native D12 preflight runner marker must appear exactly once, found 0" in violations


def test_public_workflow_rejects_disabled_cancel_in_progress_or_missing_system_hold(
    tmp_path: Path,
) -> None:
    projected = project_public_qualification_workflow(PUBLIC_RELEASE_QUALIFICATION_WORKFLOW_TEXT)
    no_cancel_dir = tmp_path / "no-cancel"
    write_public_qualification_workflow_tree(
        no_cancel_dir,
        projected.replace("cancel-in-progress: true", "cancel-in-progress: false"),
    )
    assert any("cancel-in-progress" in item for item in check_topology(no_cancel_dir))

    no_hold_dir = tmp_path / "no-hold"
    without_hold = "\n".join(
        line
        for line in projected.splitlines()
        if "d12-system-hold" not in line and "d12_hosted_qualification.py system-hold" not in line
    )
    write_public_qualification_workflow_tree(no_hold_dir, without_hold)
    assert any("d12-system-hold" in item for item in check_topology(no_hold_dir))


def test_public_workflow_rejects_the_retired_sixty_minute_unit_timeout(tmp_path: Path) -> None:
    projected = project_public_qualification_workflow(PUBLIC_RELEASE_QUALIFICATION_WORKFLOW_TEXT)
    unit_block = "  unit-tests:\n    name: unit-tests\n    needs: [source-and-export-policy]\n"
    old_timeout = unit_block + "    runs-on: ubuntu-latest\n    timeout-minutes: 120\n"
    assert projected.count(old_timeout) == 1
    retired_dir = tmp_path / "retired-unit-timeout"
    write_public_qualification_workflow_tree(
        retired_dir,
        projected.replace(old_timeout, unit_block + "    runs-on: ubuntu-latest\n    timeout-minutes: 60\n"),
    )
    assert (
        "repomap-release-qualification.yml: unit lane timeout must be 120 minutes"
        in check_topology(retired_dir)
    )
