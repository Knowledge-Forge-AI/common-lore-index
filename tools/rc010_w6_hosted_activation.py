"""Join the approved W6 campaign, installed plan and result in the AMD64 job."""

import ctypes
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from typing import Any

from rc010_w6_hosted_plan_materialization import materialize, write_plan
from rc010_w6_installed_guest_probe import (
    GUEST_CONFIG, GUEST_MANIFEST, GUEST_REFERENCE, POSTGRES_CONFIG, POSTGRES_MANIFEST, POSTGRES_REFERENCE,
)
from rc010_w6_installed_qualification_entry_v2 import MAX_D12_BYTES, _bounded, _canonical, execute
from retrieval_supplement_primitives import strict_json

DOCKER_ENDPOINT = "unix:///var/run/docker.sock"
# The Ubuntu runner installs PostgreSQL 16 via PGDG. Its PATH entry
# dispatches by invocation name, which gets lost when resolving the symlink.
HOST_PSQL = Path("/usr/lib/postgresql/16/bin/psql")


def _host_preflight(plan: dict[str, Any]) -> None:
    paths = plan["paths"]
    if platform.system() != "Linux" or platform.machine() not in {"x86_64", "amd64"}:
        raise ValueError("installed campaign requires native Linux AMD64")
    pins = plan["pins"]
    if (pins["guest_manifest"], pins["guest_config"], pins["postgres_manifest"], pins["postgres_config"]) != (
        GUEST_MANIFEST, GUEST_CONFIG, POSTGRES_MANIFEST, POSTGRES_CONFIG,
    ):
        raise ValueError("installed campaign image grant mismatch")
    if not Path(paths["profile"]).is_dir():
        raise ValueError("installed campaign profile export is missing")
    library = ctypes.CDLL("libpq.so.5")
    library.PQlibVersion.restype = ctypes.c_int
    if library.PQlibVersion() <= 0:
        raise ValueError("installed campaign libpq is unavailable")
    env = {"PATH": os.defpath, "LC_ALL": "C"}

    def docker(*arguments: str) -> str:
        return subprocess.check_output(
            [paths["docker"], "--host", DOCKER_ENDPOINT, *arguments], env=env,
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True, timeout=15,
        ).strip()

    if docker("info", "--format", "{{.OSType}} {{.Architecture}}") not in {"linux amd64", "linux x86_64"}:
        raise ValueError("installed campaign Docker architecture")
    for reference, configuration in ((GUEST_REFERENCE, GUEST_CONFIG), (POSTGRES_REFERENCE, POSTGRES_CONFIG)):
        observed = docker("image", "inspect", "--format", "{{.Id}} {{.Os}}/{{.Architecture}}", reference)
        if observed != f"{configuration} linux/amd64":
            raise ValueError("installed campaign image identity")
    client = subprocess.check_output(
        [paths["psql"], "--version"], env=env, stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, text=True, timeout=10,
    ).strip()
    if not client.startswith("psql (PostgreSQL) 16."):
        raise ValueError("installed campaign PostgreSQL client")


def run_campaign(environment: dict[str, str]) -> Path:
    """Read the separate campaign grant, keep its plan exclusive, and return the owned receipt."""
    runner = _canonical(environment["RUNNER_TEMP"])
    grant = environment["CLOE_W6_INSTALLED_GRANT"].encode()
    digest = environment["CLOE_W6_INSTALLED_GRANT_SHA256"]
    if not 0 < len(grant) <= 8192 or not digest:
        raise ValueError("installed campaign grant is incomplete")
    supply = _canonical(environment["W6_SUPPLY_ROOT"])
    sealed = runner / "d12-native-amd64-evidence/d12-native-amd64-sealed-evidence.json"
    d12 = strict_json(_bounded(_canonical(str(sealed)), MAX_D12_BYTES), maximum_bytes=MAX_D12_BYTES)
    executables = {
        "python": str(Path(sys.executable).resolve(strict=True)),
        "psql": str(HOST_PSQL.resolve(strict=True)),
    }
    for name in ("docker", "git", "ps"):
        path = shutil.which(name)
        if path is None:
            raise ValueError("installed campaign executable is unavailable")
        executables[name] = str(Path(path).resolve(strict=True))
    plan = materialize(grant, digest, sealed_d12=d12, environment=environment,
                       executables=executables, supply_root=supply)
    selected = json.loads(plan)
    _host_preflight(selected)
    plan_path = runner / "cloe-w6-installed-plan.json"
    plan_sha256 = write_plan(plan_path, plan)
    Path(selected["paths"]["work"]).mkdir(mode=0o700, exist_ok=False)
    return execute(plan_path, plan_sha256, environment)


def main() -> int:
    try:
        run_campaign(dict(os.environ))
    except (KeyError, OSError, TypeError, ValueError, RuntimeError, subprocess.SubprocessError):
        raise SystemExit("W6 installed AMD64 campaign refused or failed") from None
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
