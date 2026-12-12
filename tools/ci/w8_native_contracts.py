"""Structured contract for the hosted native AMD64 W8 Local and Server kit job.

The job is maintained as ``tools/ci/w8_native_amd64_job.yml`` and must equal the
job in the public release-qualification workflow.  Like ``d12-native-amd64`` it
needs only the source-and-export policy job and no later job consumes it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ci.workflow_model import Workflow, parse_yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
W8_NATIVE_AMD64_JOB_ID = "w8-native-amd64"
W8_JOB_FRAGMENT_PATH = REPO_ROOT / "tools/ci/w8_native_amd64_job.yml"
W8_RUNNER = "ubuntu-24.04"
# Bounded inner waits: Local 900 s, database readiness 60 s, Server 1,800 s; preparation takes the rest.
W8_TIMEOUT_MINUTES = 90
W8_NEEDS = ["source-and-export-policy"]
W8_PERMISSIONS = {"contents": "read"}
W8_RETENTION_DAYS = 14
W8_EVIDENCE_PATH = "${{ runner.temp }}/w8-native-amd64-evidence"
W8_ARTIFACT_NAME = "cloe-w8-native-amd64-${{ github.run_id }}-a${{ github.run_attempt }}-${{ github.sha }}"
W8_PINNED_ACTIONS: dict[str, str] = {
    "actions/checkout": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
    "actions/setup-python": "actions/setup-python@5fda3b95a4ea91299a34e894583c3862153e4b97",
    "actions/setup-go": "actions/setup-go@b7ad1dad31e06c5925ef5d2fc7ad053ef454303e",
    "actions/upload-artifact": "actions/upload-artifact@043fb46d1a93c77aae656e7c1c64a875d1fc6a0a",
}
# Ordered (step id, required command marker); each id must be unique and appear in this order.
W8_STEP_ORDER: tuple[tuple[str, str], ...] = (
    ("bind", "CANDIDATE_TREE=$(git rev-parse 'HEAD^{tree}')"),
    ("preflight", "python3 -B tools/ci/w8_native_amd64.py preflight"),
    ("kits", "python3 -B tools/ci/w8_native_kits.py build"),
    ("images", "python3 -B tools/ci/w8_native_amd64.py prepare"),
    ("local", "python3 -B tools/ci/w8_native_amd64.py local"),
    ("server", "python3 -B tools/ci/w8_native_amd64.py server"),
)
W8_SERVER_CONDITION = "${{ always() && steps.kits.outcome == 'success' && steps.images.outcome == 'success' }}"
W8_FORBIDDEN_RUN_MARKERS: tuple[str, ...] = (
    "tools/run_tests.py", "docker pull", "${{", "--privileged", "setup-qemu", "buildx", "binfmt_misc/register",
    "secrets.", "GITHUB_TOKEN", "--smoke-image-reference",
)
W8_FORBIDDEN_JOB_KEYS = ("strategy", "continue-on-error", "services", "container", "environment", "outputs")


def load_w8_job_fragment(path: Path = W8_JOB_FRAGMENT_PATH) -> dict[str, Any]:
    parsed = parse_yaml(path.read_text(encoding="utf-8"))
    jobs = parsed.get("jobs") if isinstance(parsed, dict) else None
    if isinstance(jobs, dict) and set(jobs) == {W8_NATIVE_AMD64_JOB_ID}:
        return dict(jobs)
    raise ValueError(f"{path}: invalid {W8_NATIVE_AMD64_JOB_ID} job fragment")


def w8_job_text(path: Path = W8_JOB_FRAGMENT_PATH) -> str:
    """The fragment's job lines, ready to splice into workflow text before another job."""
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip() != "jobs:"]
    return "\n".join(lines) + "\n\n"


def _steps(job: dict[str, Any]) -> list[dict[str, Any]]:
    return [step for step in job.get("steps") or () if isinstance(step, dict)]


def _step_violations(prefix: str, steps: list[dict[str, Any]]) -> list[str]:
    violations: list[str] = []
    for step in steps:
        uses = str(step.get("uses", ""))
        if uses and uses not in W8_PINNED_ACTIONS.values():
            violations.append(f"{prefix}action {uses!r} is not one of the pinned W8 actions")
        run = str(step.get("run", ""))
        violations.extend(f"{prefix}run step must not contain {marker!r}"
                          for marker in W8_FORBIDDEN_RUN_MARKERS if marker in run)
    ids = [str(step.get("id", "")) for step in steps]
    positions: list[int] = []
    for step_id, marker in W8_STEP_ORDER:
        if ids.count(step_id) != 1:
            violations.append(f"{prefix}step id {step_id!r} must appear exactly once")
            continue
        index = ids.index(step_id)
        positions.append(index)
        if marker not in str(steps[index].get("run", "")):
            violations.append(f"{prefix}step {step_id!r} must run {marker!r}")
    if positions != sorted(positions):
        violations.append(f"{prefix}steps must run bind, preflight, kits, images, local, server in order")
    for step_id in ("kits", "images", "local", "preflight"):
        if step_id in ids and "if" in steps[ids.index(step_id)]:
            violations.append(f"{prefix}step {step_id!r} must run only after every earlier step succeeds")
    if "server" in ids and steps[ids.index("server")].get("if") != W8_SERVER_CONDITION:
        violations.append(f"{prefix}server step must run after kits and images even when local fails")
    checkout = [step for step in steps if str(step.get("uses", "")).startswith("actions/checkout@")]
    if len(checkout) != 1 or checkout[0].get("with") != {"fetch-depth": 0, "persist-credentials": False}:
        violations.append(f"{prefix}checkout must fetch full history without persisted credentials")
    go = [step for step in steps if str(step.get("uses", "")).startswith("actions/setup-go@")]
    if len(go) != 1 or go[0].get("with") != {"go-version-file": "src/main/go/go.mod", "cache": False}:
        violations.append(f"{prefix}setup-go must use src/main/go/go.mod without a cache")
    return violations


def _upload_violations(prefix: str, steps: list[dict[str, Any]]) -> list[str]:
    uploads = [(index, step) for index, step in enumerate(steps)
               if str(step.get("uses", "")).startswith("actions/upload-artifact@")]
    if len(uploads) != 1 or uploads[0][0] != len(steps) - 1:
        return [f"{prefix}exactly one artifact upload must be the final step"]
    upload = uploads[0][1]
    expected = {"name": W8_ARTIFACT_NAME, "path": W8_EVIDENCE_PATH, "if-no-files-found": "error",
                "retention-days": W8_RETENTION_DAYS}
    violations = [] if upload.get("with") == expected else [
        f"{prefix}upload must keep the same-attempt name, evidence path, error-on-empty and 14-day retention"]
    if upload.get("if") != "${{ always() }}":
        violations.append(f"{prefix}upload must run always() so refusal receipts are retained")
    return violations


def validate_w8_native_amd64_job(workflow: Workflow, *, fragment_path: Path | None = W8_JOB_FRAGMENT_PATH) -> list[str]:
    """Return every violation of the W8 native AMD64 job contract; absence is a violation."""
    prefix = f"{workflow.path.name}: {W8_NATIVE_AMD64_JOB_ID}: "
    job = workflow.jobs.get(W8_NATIVE_AMD64_JOB_ID)
    if not isinstance(job, dict):
        return [prefix + "job is missing"]
    violations: list[str] = []
    expected = {"name": W8_NATIVE_AMD64_JOB_ID, "runs-on": W8_RUNNER, "timeout-minutes": W8_TIMEOUT_MINUTES,
                "needs": W8_NEEDS, "permissions": W8_PERMISSIONS}
    violations.extend(f"{prefix}{key} must be {value!r}" for key, value in expected.items() if job.get(key) != value)
    violations.extend(f"{prefix}{key} is forbidden" for key in W8_FORBIDDEN_JOB_KEYS if key in job)
    if "if" in job:
        violations.append(prefix + "job must run on every release-qualification campaign")
    steps = _steps(job)
    violations.extend(_step_violations(prefix, steps))
    violations.extend(_upload_violations(prefix, steps))
    for name, other in workflow.jobs.items():
        needs = other.get("needs") if isinstance(other, dict) else None
        if W8_NATIVE_AMD64_JOB_ID in ([needs] if isinstance(needs, str) else list(needs or ())):
            violations.append(f"{prefix}job {name!r} must not consume the W8 native job")
    if fragment_path is not None and load_w8_job_fragment(fragment_path)[W8_NATIVE_AMD64_JOB_ID] != job:
        violations.append(prefix + "job must equal the maintained tools/ci/w8_native_amd64_job.yml fragment")
    return violations
