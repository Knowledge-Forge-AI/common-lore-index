"""Bind the outer rehearsal lifecycle to the explicit local Docker endpoint."""

import json
from pathlib import Path
import re
import subprocess

from w5_generated_supervisor_envelope import PHASE, _QUALIFICATION_PHASE


SOCKET = "unix:///var/run/docker.sock"
ID = re.compile(r"[0-9a-f]{64}")
CENSUS = ("container", "ls", "--all", "--quiet", "--no-trunc",
          "--filter", "label=org.common-lore-index.phase=" + PHASE)


def bind_outer_engine(docker: Path, *, run=subprocess.run):
    """Expose fixed local operations and leave all starts to the owner lifecycle."""
    return _bind_outer_engine(docker, PHASE, run)


def bind_qualification_outer_engine(docker: Path, *, run=subprocess.run):
    """Scope the engine census to the synthetic qualification owner."""
    return _bind_outer_engine(docker, _QUALIFICATION_PHASE, run)


def _bind_outer_engine(docker, phase, run):
    census_args = (*CENSUS[:-1], "label=org.common-lore-index.phase=" + phase)
    if not docker.is_absolute():
        raise ValueError("outer Docker executable must be absolute")

    def invoke(*arguments, timeout=30, maximum=1024 * 1024):
        try:
            result = run((docker, "--host", SOCKET, *arguments), stdin=subprocess.DEVNULL, capture_output=True,
                         timeout=timeout, check=False)
        except (OSError, subprocess.SubprocessError):
            raise RuntimeError("generated outer engine transport failed") from None
        if result.returncode != 0 or type(result.stdout) is not bytes or len(result.stdout) > maximum:
            raise RuntimeError("generated outer engine command failed")
        return result.stdout

    def identifier(value):
        if type(value) is not str or ID.fullmatch(value) is None:
            raise ValueError("invalid generated supervisor identifier")
        return value

    def census():
        return {identifier(value) for value in invoke(*census_args, maximum=8192).decode("ascii").splitlines()}

    def create(arguments):
        name = arguments[1] if type(arguments) is tuple and arguments[:1] == ("--name",) and len(arguments) > 2 else ""
        if re.fullmatch(r"cloe-w5-supervisor-[0-9a-f]{32}", name) is None:
            raise ValueError("invalid generated supervisor creation")
        return identifier(invoke("container", "create", *arguments, maximum=256).decode("ascii").strip())

    def inspect(value):
        [row] = json.loads(invoke("container", "inspect", identifier(value)))
        if type(row) is not dict:
            raise ValueError("unexpected generated supervisor inspection")
        return row

    def wait(value, *, timeout):
        return int(invoke("container", "wait", identifier(value), timeout=timeout, maximum=32).strip())

    def absent(value):
        target = identifier(value)
        rows = invoke("container", "ls", "--all", "--quiet", "--no-trunc", "--filter", "id=" + target, maximum=8192)
        return target not in {identifier(value) for value in rows.decode("ascii").splitlines()}

    operations = {
        "census": census, "create": create, "inspect": inspect, "wait": wait, "absent": absent,
        "start": lambda value: invoke("container", "start", identifier(value), maximum=256),
        "stop": lambda value: invoke("container", "stop", "--time", "10", identifier(value), maximum=256),
        "logs": lambda value: invoke("container", "logs", identifier(value), maximum=8192),
        "remove_force": lambda value: invoke("container", "rm", "--force", "--volumes", identifier(value), maximum=256),
    }
    if phase == _QUALIFICATION_PHASE:
        def legacy_census():
            return {identifier(value) for value in invoke(*CENSUS, maximum=8192).decode("ascii").splitlines()}

        operations["legacy_census"] = legacy_census

        def image_environment(image):
            if type(image) is not str or re.fullmatch(r"sha256:[0-9a-f]{64}", image) is None:
                raise ValueError("invalid generated qualification image")
            [row] = json.loads(invoke("image", "inspect", image, maximum=65536))
            config = row["Config"]
            if (row["Id"] != image or (row["Os"], row["Architecture"]) != ("linux", "arm64")
                    or config.get("Volumes") or config.get("User") not in ("", None)):
                raise ValueError("invalid generated qualification image configuration")
            return tuple(config["Env"])

        operations["image_environment"] = image_environment
        def deliver_approval_pin(value, bundle, grant, stage, pin, *, timeout):
            if (any(type(value) is not str or ID.fullmatch(value) is None for value in (bundle, grant))
                    or stage not in ("publication", "activation", "rank", "model", "grade")
                    or type(timeout) not in (int, float) or not 0 < timeout <= 10
                    or type(pin) is not str or re.fullmatch(r"sha256:[0-9a-f]{64}", pin) is None):
                raise ValueError("invalid generated qualification approval command")
            output = invoke("container", "exec", identifier(value), "/usr/local/bin/python",
                            "-I", "-B", "/inputs/startup.py", bundle, grant, "deliver-pin", stage, pin,
                            maximum=256, timeout=timeout)
            return output == b""

        operations["deliver_approval_pin"] = deliver_approval_pin
    return operations
