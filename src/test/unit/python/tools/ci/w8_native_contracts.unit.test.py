"""Unit tests for the hosted native AMD64 W8 job contract and its maintained fragment."""

from __future__ import annotations

import copy
from pathlib import Path
import sys
from typing import Any, Callable

import pytest

REPO_ROOT = Path(__file__).resolve().parents[6]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ci.qualification_native_contracts import project_public_qualification_workflow
from ci.w8_native_contracts import (
    W8_NATIVE_AMD64_JOB_ID,
    load_w8_job_fragment,
    validate_w8_native_amd64_job,
    w8_job_text,
)
from ci.workflow_model import Workflow, load_workflow
from src.test.unit.python.tools.ci.d12_hosted_workflow_fixture import PUBLIC_RELEASE_QUALIFICATION_WORKFLOW_TEXT

WORKFLOW = REPO_ROOT / ".github/workflows/repomap-release-qualification.yml"


def _workflow(job: dict[str, Any] | None, **other_jobs: Any) -> Workflow:
    jobs = {"source-and-export-policy": {"runs-on": "ubuntu-latest"}, **other_jobs}
    if job is not None:
        jobs[W8_NATIVE_AMD64_JOB_ID] = job
    return Workflow(Path("repomap-release-qualification.yml"), {"jobs": jobs})


def _job() -> dict[str, Any]:
    return copy.deepcopy(load_w8_job_fragment()[W8_NATIVE_AMD64_JOB_ID])


def _step(job: dict[str, Any], step_id: str) -> dict[str, Any]:
    return next(step for step in job["steps"] if step.get("id") == step_id)


def test_maintained_fragment_is_valid_and_equals_the_public_workflow_job() -> None:
    assert validate_w8_native_amd64_job(_workflow(_job())) == []
    if not WORKFLOW.exists():
        pytest.skip("withheld in public projection: release qualification workflow absent")
    workflow = load_workflow(WORKFLOW)
    assert validate_w8_native_amd64_job(workflow) == []
    assert workflow.jobs[W8_NATIVE_AMD64_JOB_ID] == _job()
    names = list(workflow.jobs)
    assert names.index(W8_NATIVE_AMD64_JOB_ID) == names.index("d12-native-amd64") + 1


def test_projection_inserts_the_w8_job_into_text_and_structured_workflows(tmp_path: Path) -> None:
    projected = project_public_qualification_workflow(PUBLIC_RELEASE_QUALIFICATION_WORKFLOW_TEXT)
    assert projected.count("  w8-native-amd64:\n") == 1 and w8_job_text() in projected
    path = tmp_path / "repomap-release-qualification.yml"
    path.write_text(projected, encoding="utf-8")
    assert validate_w8_native_amd64_job(load_workflow(path)) == []
    base = tmp_path / "base" / "repomap-release-qualification.yml"
    base.parent.mkdir()
    base.write_text(PUBLIC_RELEASE_QUALIFICATION_WORKFLOW_TEXT, encoding="utf-8")
    structured = project_public_qualification_workflow(load_workflow(base))
    assert structured.jobs[W8_NATIVE_AMD64_JOB_ID] == _job()
    assert validate_w8_native_amd64_job(structured) == []


def test_absence_is_a_violation() -> None:
    assert validate_w8_native_amd64_job(_workflow(None)) == [
        "repomap-release-qualification.yml: w8-native-amd64: job is missing"]


def _set(key: str, value: Any) -> Callable[[dict[str, Any]], None]:
    return lambda job: job.__setitem__(key, value)


def _step_set(step_id: str, key: str, value: Any) -> Callable[[dict[str, Any]], None]:
    return lambda job: _step(job, step_id).__setitem__(key, value)


def _append_run(step_id: str, text: str) -> Callable[[dict[str, Any]], None]:
    return lambda job: _step(job, step_id).__setitem__("run", _step(job, step_id)["run"] + text)


def _swap(first: str, second: str) -> Callable[[dict[str, Any]], None]:
    def mutate(job: dict[str, Any]) -> None:
        steps = job["steps"]
        a, b = steps.index(_step(job, first)), steps.index(_step(job, second))
        steps[a], steps[b] = steps[b], steps[a]
    return mutate


def _upload(job: dict[str, Any]) -> dict[str, Any]:
    return job["steps"][-1]


MUTATIONS: dict[str, tuple[Callable[[dict[str, Any]], None], str]] = {
    "runner": (_set("runs-on", "ubuntu-24.04-arm"), "runs-on must be 'ubuntu-24.04'"),
    "timeout": (_set("timeout-minutes", 360), "timeout-minutes must be 90"),
    "needs": (_set("needs", ["unit-tests"]), "needs must be"),
    "permissions": (_set("permissions", {"contents": "read", "actions": "write"}), "permissions must be"),
    "strategy": (_set("strategy", {"fail-fast": False}), "strategy is forbidden"),
    "continue": (_set("continue-on-error", True), "continue-on-error is forbidden"),
    "job-if": (_set("if", "${{ vars.X != '' }}"), "every release-qualification campaign"),
    "unpinned": (_step_set("preflight", "uses", "actions/setup-python@v5"), "not one of the pinned W8 actions"),
    "run-tests": (_append_run("local", "python3 tools/run_tests.py --suite unit\n"), "'tools/run_tests.py'"),
    "docker-pull": (_append_run("images", "docker pull postgres\n"), "'docker pull'"),
    "inline-expression": (_append_run("kits", "echo ${{ github.sha }}\n"), "'${{'"),
    "order": (_swap("local", "images"), "in order"),
    "missing-server": (lambda job: job["steps"].remove(_step(job, "server")), "'server' must appear exactly once"),
    "server-gate": (_step_set("server", "if", "${{ success() }}"), "server step must run after kits and images"),
    "local-gate": (_step_set("local", "if", "${{ always() }}"), "'local' must run only after"),
    "upload-not-always": (lambda job: _upload(job).__setitem__("if", "${{ success() }}"), "must run always()"),
    "upload-retention": (lambda job: _upload(job)["with"].__setitem__("retention-days", 90), "14-day retention"),
    "upload-empty-ok": (lambda job: _upload(job)["with"].__setitem__("if-no-files-found", "warn"), "error-on-empty"),
    "checkout-credentials": (lambda job: job["steps"][0]["with"].__setitem__("persist-credentials", True),
                             "without persisted credentials"),
    "go-cache": (lambda job: next(s for s in job["steps"] if "setup-go" in str(s.get("uses")))["with"]
                 .__setitem__("cache", True), "setup-go must use"),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_mutations_are_refused(name: str) -> None:
    mutate, expected = MUTATIONS[name]
    job = _job()
    mutate(job)
    violations = validate_w8_native_amd64_job(_workflow(job), fragment_path=None)
    assert any(expected in violation for violation in violations), violations
    assert any("maintained tools/ci/w8_native_amd64_job.yml fragment" in violation
               for violation in validate_w8_native_amd64_job(_workflow(job)))


def test_no_job_may_consume_the_w8_native_job() -> None:
    consumer = {"runs-on": "ubuntu-latest", "needs": ["w8-native-amd64"]}
    violations = validate_w8_native_amd64_job(_workflow(_job(), **{"staging-integration-gate": consumer}))
    assert violations == ["repomap-release-qualification.yml: w8-native-amd64: "
                          "job 'staging-integration-gate' must not consume the W8 native job"]
