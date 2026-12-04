"""Run one admitted installed Rust qualification in the current hosted job."""

import argparse
from dataclasses import fields
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

PLAN_SCHEMA = "cloe-rust-installed-native-runner-plan-v1"
HEX40 = re.compile("[a-f0-9]{40}")
HEX64 = re.compile("[a-f0-9]{64}")
MAX_PLAN_BYTES = 16 * 1024
MAX_D12_BYTES = 8 * 1024 * 1024


def _bounded(path: Path, limit: int) -> bytes:
    if not path.is_absolute() or path.resolve() != path or not path.is_file():
        raise ValueError("installed qualification requires canonical files")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if not 0 < len(raw) <= limit:
        raise ValueError("installed qualification file size")
    return raw


def _object(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError("installed qualification duplicate plan field")
        values[key] = value
    return values


def _closed(value, names):
    if type(value) is not dict or set(value) != set(names):
        raise ValueError("installed qualification plan fields")
    return value


def _plan(path: Path, digest: str) -> dict:
    raw = _bounded(path, MAX_PLAN_BYTES)
    if not HEX64.fullmatch(digest) or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("installed qualification plan digest")
    plan = _closed(json.loads(raw, object_pairs_hook=_object), (
        "schema", "candidate", "pins", "paths", "ps", "d12", "component_report",
        "payload_manifest", "server_kit", "artifact_dir", "process_limits", "docker_timeout",
    ))
    if plan["schema"] != PLAN_SCHEMA:
        raise ValueError("installed qualification plan schema")
    return plan


def _canonical(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or path != path.resolve():
        raise ValueError("installed qualification plan path")
    return path


def _candidate(plan: dict, environment: dict[str, str], repo: Path, git: Path) -> dict:
    candidate = _closed(plan["candidate"], ("repository", "run_id", "attempt", "base", "staging", "merge", "tree"))
    if (type(candidate["attempt"]) is not int or candidate["attempt"] != 1
            or not all(type(candidate[key]) is str and HEX40.fullmatch(candidate[key])
                       for key in ("base", "staging", "merge", "tree"))
            or type(candidate["run_id"]) is not str or not re.fullmatch("[1-9][0-9]{0,19}", candidate["run_id"])
            or type(candidate["repository"]) is not str
            or not re.fullmatch("[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", candidate["repository"])
            or environment.get("GITHUB_ACTIONS") != "true" or environment.get("GITHUB_EVENT_NAME") != "pull_request"
            or environment.get("GITHUB_REPOSITORY") != candidate["repository"]
            or environment.get("GITHUB_RUN_ID") != candidate["run_id"]
            or environment.get("GITHUB_RUN_ATTEMPT") != "1" or environment.get("GITHUB_SHA") != candidate["merge"]
            or _canonical(environment.get("GITHUB_WORKSPACE", "")) != repo):
        raise ValueError("installed qualification hosted attempt binding")
    actual = subprocess.check_output(
        [str(git), "--no-replace-objects", "-C", str(repo), "rev-parse", "--verify", "HEAD"],
        env={"LC_ALL": "C", "PATH": str(git.parent), "GIT_OPTIONAL_LOCKS": "0"}, timeout=10, text=True,
        stderr=subprocess.DEVNULL,
    ).strip()
    if actual != candidate["merge"]:
        raise ValueError("installed qualification checkout head")
    shape = subprocess.check_output(
        [str(git), "--no-replace-objects", "-C", str(repo), "show", "-s", "--format=%T %P", actual],
        env={"LC_ALL": "C", "PATH": str(git.parent), "GIT_OPTIONAL_LOCKS": "0"}, timeout=10, text=True,
        stderr=subprocess.DEVNULL,
    ).strip().split()
    if shape != [candidate["tree"], candidate["base"], candidate["staging"]]:
        raise ValueError("installed qualification checkout tree or parents")
    status = subprocess.check_output(
        [str(git), "--no-replace-objects", "-C", str(repo), "status", "--porcelain=v1", "--untracked-files=all"],
        env={"LC_ALL": "C", "PATH": str(git.parent), "GIT_OPTIONAL_LOCKS": "0"}, timeout=10, text=True,
        stderr=subprocess.DEVNULL,
    )
    if status:
        raise ValueError("installed qualification checkout dirty")
    return candidate


def execute(plan_path: Path, plan_digest: str, environment: dict[str, str]) -> Path:
    plan = _plan(plan_path, plan_digest)
    paths = {key: _canonical(value) for key, value in _closed(plan["paths"], (
        "source", "python", "repo", "installed", "wheel", "profile", "docker", "psql", "git", "work",
    )).items()}
    if paths["source"] != paths["repo"] / "tools/rc010_w6_installed_guest_probe.py":
        raise ValueError("installed qualification probe path")
    raw_candidate = _candidate(plan, environment, paths["repo"], paths["git"])
    runner = _canonical(environment.get("RUNNER_TEMP", ""))
    if not runner.is_dir() or runner.is_relative_to(paths["repo"]):
        raise ValueError("installed qualification runner directory")
    related = {key: _canonical(plan[key]) for key in ("d12", "component_report", "payload_manifest", "artifact_dir")}
    kit = _closed(plan["server_kit"], ("path", "sha256"))
    kit_path = _canonical(kit["path"])
    owned = (paths["work"], paths["installed"], paths["profile"], related["artifact_dir"])
    if (not all(path != runner and path.is_relative_to(runner)
                for path in (*owned, paths["wheel"], *related.values(), kit_path))
            or any(left.is_relative_to(right) or right.is_relative_to(left)
                   for index, left in enumerate(owned) for right in owned[index + 1:])
            or related["artifact_dir"].exists() or not related["artifact_dir"].parent.is_dir()):
        raise ValueError("installed qualification runner path custody")

    # The selected worktree's tools and product source are the import roots
    # for the standalone hosted adapter. Do this only after checkout binding.
    sys.path[:0] = [str(paths["repo"] / name) for name in ("tools", "src/main/python")]
    from rc010_w6_hosted_installed_evidence import MEMBER, HostedCandidate, InstalledPins, MAX_BYTES
    from rc010_w6_hosted_probe_lifecycle import ProbePaths
    from rc010_w6_hosted_process_adapter import ProcessLimits
    from rc010_w6_hosted_profile_handoff import verify_profile_handoff
    from rc010_w6_hosted_runner_adapters_v2 import run_on_native_runner
    from rc010_w6_offline_launcher_install import LauncherPins, PRODUCT, provision
    from rc010_w6_wheel_payload_identity import authenticate
    from retrieval_supplement_primitives import strict_json

    candidate = HostedCandidate(**raw_candidate)
    pins = InstalledPins(**_closed(plan["pins"], (field.name for field in fields(InstalledPins))))
    budget = ProcessLimits(**_closed(plan["process_limits"], (field.name for field in fields(ProcessLimits))))
    manifest = _bounded(related["payload_manifest"], 1024 * 1024)
    d12 = strict_json(_bounded(related["d12"], MAX_D12_BYTES), maximum_bytes=MAX_D12_BYTES)
    if paths["wheel"] != paths["installed"] / "wheels" / Path(PRODUCT).name:
        raise ValueError("installed qualification wheel location")
    verify_profile_handoff(candidate, pins, d12=d12, component_report=related["component_report"],
                           profile=paths["profile"])
    provisioned = provision(
        kit_path, paths["installed"], paths["python"], manifest,
        LauncherPins(candidate.staging, candidate.tree, kit["sha256"], pins.package_payload_sha256),
    )
    wheel_sha = authenticate(paths["wheel"], manifest, pins.package_payload_sha256, candidate.tree)
    if wheel_sha != provisioned["wheel_sha256"]:
        raise ValueError("installed qualification provisioned wheel drift")
    outcome = run_on_native_runner(
        candidate, pins, ProbePaths(**paths), wheel_sha, ps=_canonical(plan["ps"]),
        d12=d12, component_report=related["component_report"], process_limits=budget,
        docker_timeout=plan["docker_timeout"],
    )
    if outcome.status != "envelope_ready" or not outcome.envelope or len(outcome.envelope) > MAX_BYTES:
        raise RuntimeError("installed qualification did not produce admissible evidence")
    directory = related["artifact_dir"]
    directory.mkdir(mode=0o700, exist_ok=False)
    artifact = directory / MEMBER
    descriptor = os.open(artifact, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(outcome.envelope)
    return artifact


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--plan-sha256", required=True)
    args = parser.parse_args()
    execute(args.plan, args.plan_sha256, dict(os.environ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
