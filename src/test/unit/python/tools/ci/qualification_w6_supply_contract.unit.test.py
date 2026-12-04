"""The W6 artifact path fails closed before native qualification."""

from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from ci.qualification_native_contracts import load_native_amd64_job_fragment, validate_d12_native_amd64_job
from ci.workflow_model import Workflow
from rc010_w6_hosted_supply_intake import SupplyArtifact
from rc010_w6_hosted_supply_workflow import require_current_event, runner_temp_path


def _contract(job: dict[str, Any]) -> list[str]:
    workflow = Workflow(Path("qualification.yml"), {"jobs": {"d12-native-amd64": job}})
    return validate_d12_native_amd64_job(workflow)


def test_maintained_fragment_requires_exact_readonly_artifact_route() -> None:
    baseline = load_native_amd64_job_fragment()["d12-native-amd64"]
    assert _contract(baseline) == []
    for mutation in ("permission", "repository", "no-metadata", "no-route"):
        job = deepcopy(baseline)
        [download] = [step for step in job["steps"] if "artifact-ids" in step.get("with", {})]
        index = job["steps"].index(download)
        if mutation == "permission":
            job["permissions"]["actions"] = "write"
        elif mutation == "repository":
            download["with"]["repository"] = "other/example"
        elif mutation == "no-metadata":
            del job["steps"][index - 1]
        else:
            del job["steps"][index - 1:index + 2]
            del job["permissions"]
        assert any("exact read-only W6 artifact route" in item for item in _contract(job)), mutation


@pytest.mark.parametrize(("event", "attempt", "run_id"), [
    ("push", "1", "90"),
    ("pull_request", "2", "90"),
    ("pull_request", "1", "8"),
    ("pull_request", "1", ""),
])
def test_runtime_rejects_event_attempt_current_and_malformed_run(
    monkeypatch: pytest.MonkeyPatch, event: str, attempt: str, run_id: str,
) -> None:
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", attempt)
    monkeypatch.setenv("GITHUB_RUN_ID", run_id)
    approval = SupplyArtifact("example/repo", "8", "9", "a" * 64, "b" * 64, "c" * 64)
    with pytest.raises(ValueError, match="unsupported workflow"):
        require_current_event(approval)


def test_runner_temp_refuses_checkout_and_relative_paths(tmp_path: Path) -> None:
    scratch = tmp_path.resolve()
    workspace = scratch / "checkout"
    workspace.mkdir()
    unrelated = scratch / "runner"
    unrelated.mkdir()
    assert runner_temp_path(str(unrelated), str(workspace)) == unrelated
    for invalid in (str(workspace), "", ".", str(unrelated) + "\n"):
        with pytest.raises(ValueError):
            runner_temp_path(invalid, str(workspace))
