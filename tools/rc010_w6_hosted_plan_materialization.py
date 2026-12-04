"""Bind the admitted Rust qualification request to its actual GitHub merge."""

from dataclasses import asdict, fields
from hashlib import sha256
import json
import os
import stat
from pathlib import Path

from ci.d12_hosted_evidence import validate_sealed_d12_evidence
from rc010_w6_hosted_installed_evidence import InstalledPins
from rc010_w6_hosted_process_adapter import ProcessLimits
from rc010_w6_installed_qualification_entry_v2 import PLAN_SCHEMA, _candidate, _canonical, _closed
from rc010_w6_hosted_supply_intake import MAX_KIT_BYTES, MAX_MANIFEST_BYTES
from rc010_w6_hosted_supply_workflow import runner_directory
from rc010_w6_offline_launcher_install import PRODUCT
from retrieval_supplement_primitives import strict_json

GRANT_SCHEMA = "cloe-rust-installed-hosted-grant-v1"


def materialize(
    grant_bytes: bytes,
    admitted_grant_sha256: str,
    *,
    sealed_d12: dict,
    environment: dict[str, str],
    executables: dict[str, str],
    supply_root: Path,
) -> bytes:
    """Allow the runner to fill runtime identities without choosing its authority."""
    if sha256(grant_bytes).hexdigest() != admitted_grant_sha256:
        raise ValueError("installed_grant_digest")
    grant = _closed(strict_json(grant_bytes, maximum_bytes=8192), (
        "schema", "repository", "pull_request", "workflow_ordinal", "attempt", "base", "staging", "tree",
        "pins", "server_kit_sha256", "process_limits", "docker_timeout",
    ))
    pr_number = grant["pull_request"]
    ordinal = grant["workflow_ordinal"]
    if (grant["schema"] != GRANT_SCHEMA or type(pr_number) is not int or pr_number < 1
            or type(ordinal) is not int or ordinal < 1
            or environment.get("GITHUB_RUN_NUMBER") != str(ordinal)
            or type(grant["attempt"]) is not int or grant["attempt"] != 1
            or environment.get("GITHUB_REF") != f"refs/pull/{pr_number}/merge"):
        raise ValueError("installed_grant_event")
    if validate_sealed_d12_evidence(sealed_d12, require_positive_qualification=True):
        raise ValueError("installed_grant_d12")
    actual = sealed_d12["pr_binding"]
    if (actual["repository"], actual["run_attempt"], actual["candidate_base_parent"],
            actual["candidate_head_parent"], actual["candidate_tree"]) != (
            grant["repository"], grant["attempt"], grant["base"], grant["staging"], grant["tree"]):
        raise ValueError("installed_grant_candidate")
    candidate = {
        "repository": grant["repository"], "run_id": actual["run_id"], "attempt": grant["attempt"],
        "base": grant["base"], "staging": grant["staging"], "tree": grant["tree"], "merge": actual["candidate_sha"],
    }
    repo = _canonical(environment.get("GITHUB_WORKSPACE", ""))
    runner = _canonical(environment.get("RUNNER_TEMP", ""))
    if not runner.is_dir() or runner == repo or runner.is_relative_to(repo):
        raise ValueError("installed_grant_runner_root")
    tools = {name: str(_canonical(value)) for name, value in
             _closed(executables, ("python", "docker", "psql", "git", "ps")).items()}
    _candidate({"candidate": candidate}, environment, repo, Path(tools["git"]))
    pins = InstalledPins(**_closed(grant["pins"], (field.name for field in fields(InstalledPins))))
    limits = ProcessLimits(**_closed(grant["process_limits"], (field.name for field in fields(ProcessLimits))))
    supply = verified_supply(supply_root, runner, grant["server_kit_sha256"], pins.package_payload_sha256)
    installed = runner / "cloe-w6-installed-runtime"
    plan = {
        "schema": PLAN_SCHEMA, "candidate": candidate, "pins": asdict(pins),
        "server_kit": {"path": str(supply / "server-kit.tar.gz"), "sha256": grant["server_kit_sha256"]},
        "payload_manifest": str(supply / "wheel-payload.json"),
        "d12": str(runner / "d12-native-amd64-evidence/d12-native-amd64-sealed-evidence.json"),
        "component_report": str(runner / "rust-pilot-amd64-report/rust-pilot-qualification.json"),
        "artifact_dir": str(runner / "cloe-rust-installed-amd64-report"),
        "process_limits": asdict(limits), "docker_timeout": grant["docker_timeout"],
        "ps": tools.pop("ps"),
        "paths": tools | {
            "source": str(repo / "tools/rc010_w6_installed_guest_probe.py"), "repo": str(repo),
            "installed": str(installed), "wheel": str(installed / "wheels" / Path(PRODUCT).name),
            "profile": str(runner / "cloe-rust-installed-profile"), "work": str(runner / "cloe-rust-installed-work"),
        },
    }
    return (json.dumps(plan, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def verified_supply(root: Path, runner: Path, kit_sha256: str, manifest_sha256: str) -> Path:
    """Consume only the current intake directory and the independently pinned files."""
    supply = runner_directory(root, runner) / "verified"
    if supply.resolve(strict=True) != supply or not supply.is_dir():
        raise ValueError("installed_grant_supply_directory")
    ownership = supply.stat(follow_symlinks=False)
    if ownership.st_uid != os.geteuid() or ownership.st_mode & 0o077:
        raise ValueError("installed_grant_supply_directory")
    pins = {"server-kit.tar.gz": (kit_sha256, MAX_KIT_BYTES),
            "wheel-payload.json": (manifest_sha256, MAX_MANIFEST_BYTES)}
    if {entry.name for entry in supply.iterdir()} != pins.keys():
        raise ValueError("installed_grant_supply_census")
    for name, (expected, maximum) in pins.items():
        path = supply / name
        if path.resolve(strict=True) != path:
            raise ValueError("installed_grant_supply_path")
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
            info = os.fstat(file.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077 or not 0 < info.st_size <= maximum):
                raise ValueError("installed_grant_supply_file")
            data = file.read(maximum + 1)
        if len(data) != info.st_size or sha256(data).hexdigest() != expected:
            raise ValueError("installed_grant_supply_digest")
    return supply


def write_plan(destination: Path, plan_bytes: bytes) -> str:
    """Record the concrete runtime plan without replacing a previous attempt."""
    destination = _canonical(str(destination))
    descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(plan_bytes)
    return sha256(plan_bytes).hexdigest()
