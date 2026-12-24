"""The W6 artifact path fails closed before native qualification."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

import pytest

import rc010_w6_hosted_activation as activation
from ci.qualification_native_contracts import load_native_amd64_job_fragment, validate_d12_native_amd64_job
from ci.qualification_w6_supply_contract import (
    NATIVE_PREPARATION, NATIVE_PREPARATION_VIOLATION, STEPS, W6_ROUTE_VIOLATION,
)
from ci.workflow_model import Workflow
from rc010_w6_hosted_installed_evidence import HostedCandidate, InstalledPins
from rc010_w6_hosted_probe_lifecycle import ProbeExit, ProbePaths, run_probe
from rc010_w6_hosted_supply_intake import SupplyArtifact
import rc010_w6_hosted_supply_workflow as supply_workflow
from rc010_w6_hosted_supply_workflow import RefuseRedirect, fetch_metadata, require_current_event, runner_temp_path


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


def _move_native(job: dict[str, Any], before: str) -> None:
    job["steps"].remove(NATIVE_PREPARATION)
    target = next(i for i, step in enumerate(job["steps"]) if step.get("name") == before)
    job["steps"].insert(target, deepcopy(NATIVE_PREPARATION))


def _move_native_after_prepare(job: dict[str, Any]) -> None:
    job["steps"].remove(NATIVE_PREPARATION)
    target = next(i for i, step in enumerate(job["steps"]) if step.get("name") == "Prepare native D12 qualification")
    job["steps"].insert(target + 1, deepcopy(NATIVE_PREPARATION))


def _native(job: dict[str, Any]) -> dict[str, Any]:
    [step] = [step for step in job["steps"] if step.get("id") == "native-preparation"]
    return step


BOTH = {W6_ROUTE_VIOLATION, NATIVE_PREPARATION_VIOLATION}


@pytest.mark.parametrize(("mutation", "expected"), [
    (lambda job: job["steps"].remove(NATIVE_PREPARATION), BOTH),
    (lambda job: _move_native(job, "Verify Rust installed-input artifact metadata"), BOTH),
    (_move_native_after_prepare, BOTH),
    (lambda job: job["steps"].append(deepcopy(NATIVE_PREPARATION)), {NATIVE_PREPARATION_VIOLATION}),
    (lambda job: _native(job)["env"].pop("W6_SUPPLY_ROOT"), {NATIVE_PREPARATION_VIOLATION}),
    (lambda job: _native(job).__setitem__("continue-on-error", True), {NATIVE_PREPARATION_VIOLATION}),
    (lambda job: _native(job).__setitem__("if", "always()"), {NATIVE_PREPARATION_VIOLATION}),
    (lambda job: _native(job).__setitem__("run", NATIVE_PREPARATION["run"] + " --skip-pull"),
     {NATIVE_PREPARATION_VIOLATION}),
])
def test_native_image_preparation_is_exact_and_immediately_before_d12_prepare(
    mutation: Any, expected: set[str],
) -> None:
    baseline = load_native_amd64_job_fragment()["d12-native-amd64"]
    prepare = next(i for i, step in enumerate(baseline["steps"]) if step.get("name") == "Prepare native D12 qualification")
    assert baseline["steps"][prepare - 4:prepare] == [*STEPS, NATIVE_PREPARATION]
    job = deepcopy(baseline)
    mutation(job)
    findings = _contract(job)
    assert {item.removeprefix("qualification.yml: ") for item in findings} == expected, findings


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


_APPROVAL = SupplyArtifact("example/repo", "8", "9", "a" * 64, "b" * 64, "c" * 64)
# Synthetic tokens are assembled at runtime so no token-shaped literal is committed.
_CLASSIC_TOKEN = "ghs_" + "a1B2" * 9
_STATELESS_TOKEN = "ghs_123456_" + ".".join(["aZ09-_" * 30] * 3)


class _FakeOpener:
    """Record the opener construction and request; never touch the network."""

    def __init__(self) -> None:
        self.handlers: tuple[Any, ...] | None = None
        self.requests: list[tuple[Any, Any]] = []

    def build(self, *handlers: Any) -> "_FakeOpener":
        self.handlers = handlers
        return self

    def open(self, request: Any, timeout: Any = None) -> Any:
        self.requests.append((request, timeout))
        return _FakeResponse()


class _FakeResponse:
    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self, _: int) -> bytes:
        return b'{"id": 9}'


def _fetch_with_fake(monkeypatch: pytest.MonkeyPatch, token: str) -> tuple[dict[str, Any], _FakeOpener]:
    opener = _FakeOpener()
    monkeypatch.setattr(supply_workflow, "build_opener", opener.build)
    return fetch_metadata(_APPROVAL, token), opener


@pytest.mark.parametrize("token", [_CLASSIC_TOKEN, _STATELESS_TOKEN, "a" * 4096], ids=["classic", "stateless", "max"])
def test_fetch_metadata_accepts_classic_and_stateless_tokens(monkeypatch: pytest.MonkeyPatch, token: str) -> None:
    assert len(_CLASSIC_TOKEN) == 40 and len(_STATELESS_TOKEN) > 500
    metadata, opener = _fetch_with_fake(monkeypatch, token)
    assert metadata == {"id": 9}
    assert opener.handlers == (RefuseRedirect,)
    [(request, timeout)] = opener.requests
    assert timeout == 15
    assert request.get_header("Authorization") == f"Bearer {token}"
    assert request.full_url == "https://api.github.com/repos/example/repo/actions/artifacts/9"


@pytest.mark.parametrize("token", [
    "", _CLASSIC_TOKEN + " x", _CLASSIC_TOKEN + "\r", _CLASSIC_TOKEN + "\n", _CLASSIC_TOKEN + "\r\nX-Injected: 1",
    _CLASSIC_TOKEN + ":x", _CLASSIC_TOKEN + "/x", _CLASSIC_TOKEN + "é", "a" * 4097,
], ids=["empty", "space", "cr", "lf", "crlf-header", "colon", "slash", "non-ascii", "too-long"])
def test_fetch_metadata_refuses_malformed_tokens_before_any_request(
    monkeypatch: pytest.MonkeyPatch, token: str,
) -> None:
    opener = _FakeOpener()
    monkeypatch.setattr(supply_workflow, "build_opener", opener.build)
    with pytest.raises(ValueError, match="missing or malformed GitHub token") as refused:
        fetch_metadata(_APPROVAL, token)
    assert opener.handlers is None and opener.requests == []
    if token:
        assert token not in str(refused.value)


def test_ci175_stateless_installation_token_refusal_regression(monkeypatch: pytest.MonkeyPatch) -> None:
    # CI175 refused every hosted run because the prior pattern rejected '.' and '-'.
    assert re.fullmatch(r"[A-Za-z0-9_]+", _STATELESS_TOKEN) is None
    metadata, opener = _fetch_with_fake(monkeypatch, _STATELESS_TOKEN)
    assert metadata == {"id": 9} and len(opener.requests) == 1


@pytest.mark.parametrize(("grant", "digest"), [("", ""), ("{}", ""), ("", "a" * 64)])
def test_incomplete_activation_stops_before_reading_inputs(
    tmp_path: Path, grant: str, digest: str,
) -> None:
    with pytest.raises(ValueError, match="grant is incomplete"):
        activation.run_campaign({
            "RUNNER_TEMP": str(tmp_path.resolve()), "CLOE_W6_INSTALLED_GRANT": grant,
            "CLOE_W6_INSTALLED_GRANT_SHA256": digest,
        })


def test_activation_provisions_before_persisting_exact_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = tmp_path.resolve()
    ev = runner / "d12-native-amd64-evidence"
    ev.mkdir()
    (ev / "d12-native-amd64-sealed-evidence.json").write_text("{}")
    supply = runner / "verified"
    supply.mkdir()
    candidate = runner / "cloe-w6-installed-plan.json"
    work = runner / "cloe-rust-installed-work"
    receipt = runner / "rust-installed-guest-receipt.json"
    projected = {"paths": {"work": str(work)}}
    raw_plan = json.dumps(projected).encode()
    env = {
        "RUNNER_TEMP": str(runner), "W6_SUPPLY_ROOT": str(supply),
        "CLOE_W6_INSTALLED_GRANT": "{}", "CLOE_W6_INSTALLED_GRANT_SHA256": "frozen",
    }
    host_psql = runner / "pg16" / "bin" / "psql"
    host_psql.parent.mkdir(parents=True)
    host_psql.touch()
    pg_wrapper = runner / "pg_wrapper"
    pg_wrapper.touch()
    wrapper_link = runner / "psql"
    wrapper_link.symlink_to(pg_wrapper)
    monkeypatch.setattr(activation, "HOST_PSQL", host_psql)
    monkeypatch.setattr(
        activation.shutil, "which", lambda name: str(wrapper_link) if name == "psql" else activation.sys.executable,
    )

    def materialize(grant: bytes, digest: str, **context: object) -> bytes:
        assert (grant, digest) == (b"{}", "frozen")
        assert context["supply_root"] == supply
        assert context["environment"] == env
        assert context["executables"] == {
            name: str(host_psql if name == "psql" else Path(activation.sys.executable).resolve())
            for name in ("python", "psql", "docker", "git", "ps")
        }
        return raw_plan

    def refuse(plan: object) -> None:
        assert plan == projected
        raise ValueError("provisioning failed")

    monkeypatch.setattr(activation, "materialize", materialize)
    monkeypatch.setattr(activation, "_host_preflight", refuse)
    with pytest.raises(ValueError, match="provisioning failed"):
        activation.run_campaign(env)
    assert not candidate.exists()
    assert not work.exists()

    def execute(path: Path, digest: str, environment: dict[str, str]) -> Path:
        assert path == candidate
        assert path.read_bytes() == raw_plan
        assert digest == sha256(path.read_bytes()).hexdigest()
        assert environment == env
        assert work.stat().st_mode & 0o777 == 0o700
        _prove_probe_receives_fresh_work(runner, work, host_psql)
        return receipt

    monkeypatch.setattr(activation, "_host_preflight", lambda _: None)
    monkeypatch.setattr(activation, "execute", execute)
    assert activation.run_campaign(env) == receipt


def _prove_probe_receives_fresh_work(runner: Path, work: Path, psql: Path) -> None:
    source = runner / "generated-probe.py"
    wheel = runner / "generated.whl"
    source.touch()
    wheel.touch()
    empty = sha256(b"").hexdigest()
    candidate = HostedCandidate("example/repo", "1", 1, "a" * 40, "b" * 40, "c" * 40, "d" * 40)
    pins = InstalledPins(empty, "e" * 64, "sha256:" + "f" * 64, "1" * 64,
                         "2" * 64, "sha256:" + "3" * 64, "4" * 64)
    paths = ProbePaths(
        source, source, runner / "checkout", runner / "installed", wheel,
        runner / "profile", source, psql, source, work,
    )

    def invoke(argv: list[str]) -> ProbeExit:
        assert argv[argv.index("--psql") + 1] == str(psql)
        assert argv[argv.index("--receipt") + 1] == str(work / "probe-result.json")
        assert (work / "runner-custody-intent.json").stat().st_mode & 0o777 == 0o600
        return ProbeExit(1, group_quiesced=True)

    outcome = run_probe(candidate, pins, paths, empty, docker=lambda *_: "", invoke=invoke)
    assert outcome.status == "probe_failed"
    assert outcome.baseline_restored_at_observation and outcome.labels_clear_at_observation
    assert outcome.envelope is None
