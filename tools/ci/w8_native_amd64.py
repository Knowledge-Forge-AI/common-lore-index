#!/usr/bin/env python3
"""Run the W8 native AMD64 Local and Server kits on a hosted x86-64 runner and seal their receipts.

Subcommands, in workflow order: ``preflight`` (native host and engine, no
emulation; always writes a receipt), ``prepare`` (pinned images, canonical SDK,
inert donor payloads, post-preparation Docker baseline), ``local`` and
``server``. Every receipt binds the exact merge candidate and run attempt.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import sys
from typing import Any, Callable, Mapping, Sequence

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ci import w8_native_amd64_containers as docker
from ci.w8_native_kit_inputs import sha256
from ci.w8_native_kits import LOCAL_KIT, extract_kit

REPO_ROOT = Path(__file__).resolve().parents[2]
IMAGE_POLICY = "tools/ci/debian_stable_slim.json"
SDK_CANDIDATE = "tools/ci/d12_hosted_candidate.json"
SDK_DOCKERFILE = "tools/test_sandbox/Dockerfile"
PAYLOAD_PINS = "src/main/python/common_lore_index/runtime/python_payload.py"
IMAGES = {"postgres": ("docker.io/library/postgres", "postgres:16.15-trixie"),
          "python312": ("docker.io/library/python", "python:3.12-slim-trixie")}
LOCAL_SCHEMA = "cloe-w8-native-amd64-local-receipt-v1"
TRUE_FIELDS = ("backup_replayed_by_both", "candidate_origin_verified", "decoy_unchanged", "fresh_mcp_empty_wal",
               "fresh_mcp_main_bytes_unchanged", "hash_locked_name_resolution", "local_only",
               "original_bytes_restored", "source_blind")


class Refused(RuntimeError):
    """A native, identity, kit or cleanup requirement was not met."""


def require(condition: object, reason: str) -> None:
    if not condition:
        raise Refused(reason)


def reason_of(error: BaseException) -> str:
    """A bounded refusal reason: the message of an expected refusal, otherwise only the exception type."""
    return str(error) if isinstance(error, (Refused, docker.ContainerError)) else type(error).__name__


def write_json(directory: Path, name: str, value: object) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    with open(target, "x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, sort_keys=True, indent=2) + "\n")
    return target


def identity(env: Mapping[str, str]) -> dict[str, str]:
    keys = {"candidate": "CANDIDATE_SHA", "tree": "CANDIDATE_TREE", "base_parent": "CANDIDATE_BASE_PARENT",
            "head_parent": "CANDIDATE_HEAD_PARENT", "github_sha": "GITHUB_SHA", "run_id": "GITHUB_RUN_ID",
            "run_attempt": "GITHUB_RUN_ATTEMPT", "repository": "GITHUB_REPOSITORY", "job": "GITHUB_JOB"}
    return {name: env.get(key, "") for name, key in keys.items()}


def binfmt_handlers(root: Path = Path("/proc/sys/fs/binfmt_misc")) -> list[str]:
    if not root.is_dir():
        return []
    return sorted(path.name for path in root.iterdir() if path.name not in {"register", "status"})


def observe_host(env: Mapping[str, str], engine_arch: str, handlers: Sequence[str]) -> dict[str, Any]:
    return {"uname_machine": os.uname().machine, "platform_machine": platform.machine(),
            "system": platform.system(), "runner_os": env.get("RUNNER_OS", ""),
            "runner_arch": env.get("RUNNER_ARCH", ""), "engine_architecture": engine_arch,
            "binfmt_handlers": list(handlers)}


def host_refusal(observed: Mapping[str, Any]) -> str | None:
    """The first unmet native x86-64 requirement, or ``None`` when the host is native and unemulated."""
    checks = (
        (observed["uname_machine"] == observed["platform_machine"] == "x86_64", "host_not_native_x86_64"),
        (observed["system"] == "Linux" and observed["runner_os"] == "Linux", "host_not_linux"),
        (observed["runner_arch"] == "X64", "runner_not_x64"),
        (observed["engine_architecture"] in docker.ENGINE_ARCHES, "engine_not_native_amd64"),
        (not any(name.startswith("qemu-x86_64") for name in observed["binfmt_handlers"]),
         "x86_64_emulation_registered"),
    )
    return next((reason for passed, reason in checks if not passed), None)


def _engine(state: Path) -> docker.Engine:
    config = state / "docker-config"
    config.mkdir(parents=True, mode=0o700, exist_ok=True)
    found = shutil.which("docker")
    require(found, "docker_unavailable")
    assert found is not None
    return docker.Engine(found, config)


def preflight(state: Path, evidence: Path, env: Mapping[str, str]) -> dict[str, Any]:
    try:
        engine_arch = docker.engine_platform(_engine(state))["architecture"]
    except (Refused, docker.ContainerError) as error:
        engine_arch = f"unavailable:{error}"
    observed = observe_host(env, engine_arch, binfmt_handlers())
    reason = host_refusal(observed)
    receipt = {"stage": "preflight", "status": "refused" if reason else "passed", "identity": identity(env),
               "observed": observed} | ({"reason": reason} if reason else {})
    write_json(evidence, "preflight-receipt.json", receipt)
    require(reason is None, str(reason))
    return receipt


def image_pins(repo: Path) -> dict[str, dict[str, Any]]:
    policy = json.loads((repo / IMAGE_POLICY).read_text(encoding="utf-8"))["derivatives"]
    pins = {role: dict(policy[family]["platforms"]["amd64"]) for role, (_, family) in IMAGES.items()}
    payload = (repo / PAYLOAD_PINS).read_text(encoding="utf-8")
    match = re.search(r'^PYTHON_31216_AMD64_CONFIG = "(sha256:[0-9a-f]{64})"$', payload, re.MULTILINE)
    require(match and match.group(1) == pins["python312"]["config"], "python_payload_config")
    return pins


def prepare(repo: Path, state: Path, evidence: Path) -> dict[str, Any]:
    engine = _engine(state)
    engine_platform = docker.engine_platform(engine)
    pins = image_pins(repo)
    images = {role: docker.ensure_image(engine, IMAGES[role][0], pins[role]) for role in IMAGES}
    import test_sandbox
    import test_sandbox_images

    dockerfile = repo / SDK_DOCKERFILE
    recipe = test_sandbox_images.sandbox_recipe(test_sandbox_images.sandbox_recipe_inputs(dockerfile))
    expected = json.loads((repo / SDK_CANDIDATE).read_text(encoding="utf-8"))["sdk_sandbox"]["sdk_recipe_sha256"]
    require(recipe == expected, "sdk_recipe")
    sdk_id = test_sandbox.ensure_sandbox_image(dockerfile=dockerfile)
    sdk = engine.inspect("image", "inspect", sdk_id)
    require(sdk["Id"] == sdk_id and (sdk["Os"], sdk["Architecture"]) == ("linux", "amd64"), "sdk_platform")
    donors = state / "donors"
    donors.mkdir(mode=0o755)
    projected = docker.project_donors(engine, images, donors)
    record = {"engine": engine_platform, "images": images, "sdk": {"image_id": sdk_id, "recipe_sha256": recipe,
                                                                  "architecture": sdk["Architecture"]},
              "donors": projected, "inventory_baseline": docker.inventory(engine)}
    write_json(state, "prepare.json", record)
    summary = {role: {key: row[key] for key in ("regular_bytes", "members_sha256")} | {"count": len(row["members"])}
               for role, row in projected["toolchain"].items()}
    write_json(evidence, "prepare-receipt.json", {key: value for key, value in record.items() if key != "donors"}
               | {"stage": "prepare", "status": "passed", "donor_payloads": summary})
    return record


def load_prepared(state: Path) -> dict[str, Any]:
    prepared: dict[str, Any] = json.loads((state / "prepare.json").read_text(encoding="utf-8"))
    return prepared


def verified_kit(evidence: Path, state: Path, name: str, target: str) -> tuple[Path, dict[str, Any], str]:
    record = json.loads((evidence / "kits/kit-inputs.json").read_text(encoding="utf-8"))
    archive = evidence / "kits" / name
    digest = sha256(archive.read_bytes())
    require(digest == record["kits"][name]["sha256"], "kit_digest")
    root = state / target
    manifest = extract_kit(archive, root)
    require(manifest["candidate"] == record["candidate"], "kit_candidate")
    return root, manifest, digest


def worker_result(stdout: bytes, version: str) -> dict[str, Any]:
    lines = [line for line in stdout.decode("utf-8", errors="replace").splitlines() if line.startswith("{")]
    require(lines, "worker_output_missing")
    result: dict[str, Any] = json.loads(lines[-1])
    require(result.get("architecture") == "x86_64" and result.get("python") == "3.12.16", "worker_native")
    require(result.get("version") == version and result.get("candidate_refresh_generation") == 2, "worker_version")
    require(all(result.get(field) is True for field in TRUE_FIELDS), "worker_assertions")
    return result


def local(repo: Path, state: Path, evidence: Path, env: Mapping[str, str]) -> dict[str, Any]:
    del repo
    prepared = load_prepared(state)
    engine = _engine(state)
    receipt: dict[str, Any] = {"schema": LOCAL_SCHEMA, "identity": identity(env), "status": "refused",
                               "exit_status": None, "engine": docker.engine_platform(engine)}
    owner = docker.OwnedContainers(engine, "local")
    try:
        root, manifest, receipt["kit_sha256"] = verified_kit(evidence, state, LOCAL_KIT, "local-kit")
        receipt["input_digests"] = {name: row["sha256"] for name, row in manifest["members"].items()}
        receipt["kit_manifest_sha256"] = sha256((root / "manifest.json").read_bytes())
        image = receipt["image"] = prepared["images"]["python312"]
        try:
            container = receipt["container_id"] = owner.create(
                "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--user", "65534:65534", "--tmpfs", "/tmp:rw,exec,nosuid,nodev,mode=1777,size=1g",
                "--env", "HOME=/tmp", "--env", "LANG=C.UTF-8",
                "--mount", f"type=bind,src={root},dst=/proof,readonly", "--entrypoint", "python3",
                image["config"], "-I", "-B", "/proof/worker.py", "/tmp/minimum", "/proof/inputs", "x86_64")
            row = owner.inspect(container)
            host = row["HostConfig"]
            require(row["Image"] == image["config"] and host["NetworkMode"] == "none" and host["ReadonlyRootfs"]
                    and host["CapDrop"] == ["ALL"] and "no-new-privileges" in host["SecurityOpt"]
                    and row["Config"]["User"] == "65534:65534"
                    and [(m["Destination"], m["RW"]) for m in row["Mounts"]] == [("/proof", False)],
                    "local_hardening")
            engine.call("start", container)
            receipt["exit_status"] = int(engine.text("wait", container, timeout=900))
        finally:
            logs = owner.remove_all()
            receipt["container_removed"] = True
            receipt["inventory_matches_baseline"] = docker.inventory(engine) == prepared["inventory_baseline"]
            stdout, stderr = logs.get(receipt.get("container_id", ""), (b"", b""))
            receipt["stdout"], receipt["stderr"] = docker.bounded(stdout, ()), docker.bounded(stderr, ())
        require(receipt["inventory_matches_baseline"], "local_inventory_drift")
        require(receipt["exit_status"] == 0, "local_worker_exit")
        pins = json.loads((root / "inputs/pins.json").read_text(encoding="utf-8"))
        worker = receipt["worker"] = worker_result(stdout, pins["common-lore-index"][0])
        receipt["native_architecture"], receipt["interpreter_sha256"] = worker["architecture"], worker[
            "interpreter_sha256"]
        receipt["status"] = "passed"
    except Exception as error:  # every failure, including a wait timeout, is recorded before it propagates
        receipt["reason"] = reason_of(error)
        raise
    finally:
        write_json(evidence, "local-receipt.json", receipt)
    return receipt


def guarded(name: str, evidence: Path, action: Callable[[], dict[str, Any]], env: Mapping[str, str]) -> int:
    try:
        action()
    except Exception as error:  # every failure must leave one bounded refusal receipt
        reason = reason_of(error)
        receipt = evidence / f"{name}-receipt.json"
        if not receipt.exists():
            write_json(evidence, receipt.name, {"stage": name, "status": "refused", "reason": reason,
                                                "identity": identity(env)})
        print(f"w8 native amd64 {name} refused: {reason}", file=sys.stderr)
        return 2
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("preflight", "prepare", "local", "server"))
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    env, repo, state, evidence = os.environ, args.repo_root.resolve(), args.state_dir, args.evidence_dir
    evidence.mkdir(parents=True, exist_ok=True)
    state.mkdir(parents=True, exist_ok=True)
    if args.command == "preflight":
        return guarded("preflight", evidence, lambda: preflight(state, evidence, env), env)
    if args.command == "prepare":
        return guarded("prepare", evidence, lambda: prepare(repo, state, evidence), env)
    if args.command == "local":
        return guarded("local", evidence, lambda: local(repo, state, evidence, env), env)
    from ci.w8_native_amd64_server import server

    return guarded("server", evidence, lambda: server(repo, state, evidence, env), env)


if __name__ == "__main__":
    raise SystemExit(main())
