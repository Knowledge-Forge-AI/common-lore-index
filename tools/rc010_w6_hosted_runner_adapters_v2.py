"""Bind the installed Rust runner to its native host and local daemon."""

import math
import os
from collections.abc import Mapping
from pathlib import Path
import platform
import subprocess

from rc010_w6_hosted_installed_evidence import HostedCandidate, InstalledPins
from rc010_w6_hosted_probe_lifecycle import ProbeOutcome, ProbePaths, run_probe
from rc010_w6_hosted_process_adapter import ProcessLimits, run_owned_probe
from rc010_w6_hosted_profile_handoff import verify_profile_handoff

DOCKER_ENDPOINT = "unix:///var/run/docker.sock"


def _runtime_env(paths: ProbePaths) -> dict[str, str]:
    directories = dict.fromkeys(tool.parent for tool in (
        paths.docker, paths.psql, paths.git, paths.python,
    ))
    return {"HOME": str(paths.installed), "LC_ALL": "C", "PATH": os.pathsep.join(map(str, directories))}


def _docker_command(
    docker: Path, environment: dict[str, str], timeout: float, *args: str,
) -> str:
    result = subprocess.run(
        [str(docker), "--host", DOCKER_ENDPOINT, *args], env=environment,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, check=False, timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError("installed runner Docker command failed")
    return result.stdout.strip()


def run_on_native_runner(
    candidate: HostedCandidate,
    pins: InstalledPins,
    paths: ProbePaths,
    admitted_wheel_sha256: str,
    *,
    d12: Mapping[str, object],
    component_report: Path,
    ps: Path,
    process_limits: ProcessLimits,
    docker_timeout: float,
) -> ProbeOutcome:
    """Use the same daemon for admission, the installed fixture and cleanup."""
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise RuntimeError("installed runner requires native Linux AMD64")
    if type(docker_timeout) not in (int, float) or not math.isfinite(docker_timeout) or docker_timeout <= 0:
        raise ValueError("invalid installed runner Docker deadline")
    if not paths.docker.is_absolute() or paths.docker.resolve() != paths.docker:
        raise ValueError("invalid installed runner Docker path")
    verify_profile_handoff(candidate, pins, d12=d12, component_report=component_report, profile=paths.profile)
    environment = _runtime_env(paths)

    def docker(*args: str) -> str:
        return _docker_command(paths.docker, environment, docker_timeout, *args)

    def invoke(argv: list[str]):
        return run_owned_probe(argv, ps=ps, work=paths.work, environment=environment, limits=process_limits)

    if docker("info", "--format", "{{.OSType}} {{.Architecture}}") not in ("linux x86_64", "linux amd64"):
        raise RuntimeError("installed runner requires native Linux AMD64 daemon")
    return run_probe(candidate, pins, paths, admitted_wheel_sha256, docker=docker, invoke=invoke)
