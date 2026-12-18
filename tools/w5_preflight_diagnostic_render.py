"""Container profiles of the W5 preflight diagnostic and the checks of each created container (ADR 0244; spec 5.1).

- **W_x** is the model role's exact profile from the frozen ``role_create_arguments("model", ...)``, rendered with an
  empty placeholder directory at ``/response``, in which exactly that one ``--mount`` element is replaced by the
  response volume (R5b2 open item "W_x rendering"). ``check_diagnostic_worker`` first verifies the two volume rows
  exactly, then rewrites only them into the placeholder's bind shape and calls the frozen ``check_owned_role``
  unchanged, so the ``/response`` volume is the only difference from the model role.
- **P** (both stages) has the role hardening, read-only binds, one writable ``/output``, a ``/scratch`` tmpfs and
  ``--network container:<diagnostic database>`` (R5b2 ruling S2). It mounts no response volume.
- **V_x** has the role hardening, runs as the worker's uid:gid with ``--network none``, and mounts only its own
  response volume besides its binds.
- The **init container** per volume runs as ``0:0`` with ``--cap-drop ALL --cap-add CHOWN``, a read-only root, no
  network and only the volume; ``INIT_PROGRAM`` sets the volume root's mode and owner and verifies both.

Every guest here runs from the envelope's ``guest_image`` (``HostRuntime.image`` is that pin, O2 finding B1); the
PostgreSQL database runs from ``database_image`` through the frozen database owner. Each inspected ``Image`` is compared
with the pin in the form the envelope's ``image_store`` reports (finding m18). Frozen role-host modules are imported,
never edited. Host-side; standard library plus those modules.
"""

from collections.abc import Mapping
import copy
import hashlib
from pathlib import Path
import re
from typing import Any

from retrieval_w5_matched_inputs import require_match
from w5_native_role_host import HostRuntime, role_create_arguments
from w5_native_role_inspection import BASE_ENV, MESSAGE_QUEUE_MASK, Backing, check_owned_role
from w5_preflight_diagnostic_engine import RESPONSE_TARGET, VOLUME_NAME, volume_mount

GUEST_MOUNTS = {
    "measurement": (frozenset({"/source", "/controls", "/evaluator", "/publications", "/postgres-config", "/input"}),
                    frozenset({"/output"})),
    "verifier": (frozenset({"/source", "/request"}), frozenset({"/output"})),
}
SCRATCH = "rw,nosuid,nodev,noexec,size=512m,mode=1777"
ENTRYPOINT = "/usr/local/bin/python3"
INIT_PROGRAM = (
    "import os,stat,sys\n"
    "uid,gid=int(sys.argv[1]),int(sys.argv[2])\n"
    "path='/response'\n"
    "assert uid>0 and gid>0 and not os.listdir(path)\n"
    "os.chmod(path,0o700)\n"
    "os.chown(path,uid,gid)\n"
    "info=os.lstat(path)\n"
    "assert stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode)==0o700\n"
    "assert (info.st_uid,info.st_gid)==(uid,gid)\n"
)


def init_program_sha256() -> str:
    """The envelope's ``init_program_sha256``."""
    return hashlib.sha256(INIT_PROGRAM.encode("ascii")).hexdigest()


def _hardening(runtime: HostRuntime, user: str) -> list[str]:
    return ["--pull", "never", "--platform", "linux/arm64", "--read-only", "--cap-drop", "ALL", "--ipc", "none",
            "--security-opt", "no-new-privileges=true", "--env", "HOME=/nonexistent", "--user", user, "--workdir", "/",
            "--label", f"org.common-lore-index.phase={runtime.phase}", "--entrypoint", ENTRYPOINT]


def _binds(kind: str, mounts: Mapping[str, Path]) -> list[str]:
    readable, writable = GUEST_MOUNTS[kind]
    require_match(set(mounts) == readable | writable
                  and all(isinstance(path, Path) and path.is_absolute()
                          and not any(character in str(path) for character in (",", '"', "\n", "\r"))
                          for path in mounts.values()), "w5_diagnostic_render_mounts")
    arguments: list[str] = []
    for target, source in sorted(mounts.items()):
        recursion = "readonly,bind-recursive=readonly" if target in readable else "bind-recursive=disabled"
        arguments.extend(("--mount", f"type=bind,src={source},dst={target},bind-propagation=rprivate,{recursion}"))
    return arguments


def _command(command: tuple[str, ...]) -> tuple[str, ...]:
    require_match(type(command) is tuple and len(command) >= 2 and command[:2] == ("-I", "-B")
                  and all(type(part) is str for part in command), "w5_diagnostic_render_command")
    return command


def worker_arguments(runtime: HostRuntime, command: tuple[str, ...], mounts: Mapping[str, Path], *,
                     placeholder: Path, volume: str) -> tuple[str, ...]:
    """The model role's argv with exactly the ``/response`` bind element replaced by the volume."""
    require_match(RESPONSE_TARGET not in mounts and VOLUME_NAME.fullmatch(volume) is not None,
                  "w5_diagnostic_render_worker")
    frozen = role_create_arguments(runtime, "model", command, {**mounts, RESPONSE_TARGET: placeholder})
    bind = f"type=bind,src={placeholder},dst={RESPONSE_TARGET},bind-propagation=rprivate,bind-recursive=disabled"
    positions = [index for index, value in enumerate(frozen) if value == bind]
    require_match(len(positions) == 1 and frozen[positions[0] - 1] == "--mount", "w5_diagnostic_render_worker")
    position, = positions
    return (*frozen[:position], volume_mount(volume), *frozen[position + 1:])


def measurement_arguments(runtime: HostRuntime, command: tuple[str, ...], mounts: Mapping[str, Path], *,
                          database: str) -> tuple[str, ...]:
    """P: the diagnostic database's namespace only, no response volume (R5b2 ruling S2)."""
    require_match(re.fullmatch(r"[0-9a-f]{64}", database) is not None, "w5_diagnostic_render_database")
    runtime.validate()
    arguments = _hardening(runtime, f"{runtime.uid}:{runtime.gid}")
    arguments += ["--network", "container:" + database, "--tmpfs", f"/dev/mqueue:{MESSAGE_QUEUE_MASK}",
                  "--tmpfs", f"/scratch:{SCRATCH}"]
    return (*arguments, *_binds("measurement", mounts), runtime.image, *_command(command))


def verifier_arguments(runtime: HostRuntime, command: tuple[str, ...], mounts: Mapping[str, Path], *,
                       volume: str) -> tuple[str, ...]:
    """V_x: the worker's uid:gid, no network, its binds and only its own response volume."""
    runtime.validate()
    arguments = _hardening(runtime, f"{runtime.uid}:{runtime.gid}")
    arguments += ["--network", "none", "--tmpfs", f"/dev/mqueue:{MESSAGE_QUEUE_MASK}"]
    return (*arguments, *_binds("verifier", mounts), "--mount", volume_mount(volume), runtime.image,
            *_command(command))


def init_arguments(runtime: HostRuntime, *, volume: str) -> tuple[str, ...]:
    """The one-use init container: root, CHOWN only, no network, read-only root, only the volume."""
    runtime.validate()
    arguments = _hardening(runtime, "0:0")
    position = arguments.index("--ipc")
    arguments[position:position] = ["--cap-add", "CHOWN"]
    arguments += ["--network", "none", "--mount", volume_mount(volume)]
    return (*arguments, runtime.image, "-I", "-B", "-c", INIT_PROGRAM, str(runtime.uid), str(runtime.gid))


def _volume_rows(inspected: Mapping[str, Any], volume: str) -> tuple[int, int]:
    """The exact rows of one volume attachment in both inspection views; returns their positions."""
    configured = [index for index, row in enumerate(inspected["HostConfig"]["Mounts"])
                  if row.get("Target") == RESPONSE_TARGET]
    found = [index for index, row in enumerate(inspected["Mounts"]) if row.get("Destination") == RESPONSE_TARGET]
    require_match(len(configured) == len(found) == 1, "w5_diagnostic_volume_rows")
    host = inspected["HostConfig"]["Mounts"][configured[0]]
    row = inspected["Mounts"][found[0]]
    require_match(host.get("Type") == "volume" and host.get("Source") == volume
                  and not host.get("ReadOnly", False) and host.get("VolumeOptions", {}).get("NoCopy") is True
                  and set(host) <= {"Type", "Source", "Target", "ReadOnly", "VolumeOptions"}
                  and set(host.get("VolumeOptions", {})) <= {"NoCopy"}, "w5_diagnostic_volume_configuration")
    require_match(row.get("Type") == "volume" and row.get("Name") == volume and row.get("Driver") == "local"
                  and row.get("RW") is True and type(row.get("Source")) is str
                  and row.get("Propagation", "") == "", "w5_diagnostic_volume_attachment")
    return configured[0], found[0]


def check_diagnostic_worker(
    inspected: Mapping[str, Any], *, volume: str, placeholder: Path, identifier: str, runtime: HostRuntime,
    command: tuple[str, ...], mounts: Mapping[str, Path], expected_backings: Mapping[str, Backing],
) -> None:
    """The ``check_owned_role`` variant: the volume rows exactly, then the frozen check on the bind-shaped view."""
    configured, found = _volume_rows(inspected, volume)
    view = copy.deepcopy(dict(inspected))
    view["HostConfig"]["Mounts"][configured] = {
        "Type": "bind", "Source": str(placeholder), "Target": RESPONSE_TARGET,
        "BindOptions": {"Propagation": "rprivate", "NonRecursive": True},
    }
    view["Mounts"][found] = {"Type": "bind", "Source": str(placeholder), "Destination": RESPONSE_TARGET, "RW": True}
    check_owned_role(view, role="model", identifier=identifier, image=runtime.image, phase=runtime.phase,
                     uid=runtime.uid, gid=runtime.gid, command=command, mounts={**mounts, RESPONSE_TARGET: placeholder},
                     database=None, expected_backings=expected_backings)


def check_diagnostic_guest(
    inspected: Mapping[str, Any], *, kind: str, identifier: str, runtime: HostRuntime, command: tuple[str, ...],
    mounts: Mapping[str, Path], network: str, volume: str | None,
) -> None:
    """The created P, V_x or init container: identity, hardening, network, environment and exact mounts."""
    require_match(kind in ("measurement", "verifier", "init"), "w5_diagnostic_guest_kind")
    config, host, state = (inspected[name] for name in ("Config", "HostConfig", "State"))
    user = "0:0" if kind == "init" else f"{runtime.uid}:{runtime.gid}"
    require_match(inspected["Id"] == identifier and inspected["Image"] == runtime.image
                  and (config["Labels"] or {}).get("org.common-lore-index.phase") == runtime.phase
                  and config["User"] == user and config["Tty"] is False and config["WorkingDir"] == "/"
                  and state["Status"] == "created" and state["Running"] is False, "w5_diagnostic_guest_identity")
    require_match(config["Entrypoint"] == [ENTRYPOINT] and tuple(config["Cmd"]) == command
                  and command[:2] == ("-I", "-B"), "w5_diagnostic_guest_command")
    capabilities = {value.removeprefix("CAP_") for value in host.get("CapAdd") or ()}
    require_match(host["ReadonlyRootfs"] is True and host["Privileged"] is False and set(host["CapDrop"]) == {"ALL"}
                  and capabilities == ({"CHOWN"} if kind == "init" else set())
                  and set(host["SecurityOpt"]) in ({"no-new-privileges=true"}, {"no-new-privileges:true"})
                  and host["IpcMode"] == "none"
                  and all(host.get(name) in (None, "", "private") for name in ("PidMode", "UTSMode", "UsernsMode"))
                  and not any(host.get(name) for name in ("Devices", "DeviceRequests", "DeviceCgroupRules", "GroupAdd",
                                                          "VolumesFrom", "Binds", "PortBindings", "Links", "ExtraHosts"))
                  and not host.get("PublishAllPorts"), "w5_diagnostic_guest_containment")
    require_match(host["NetworkMode"] == network, "w5_diagnostic_guest_network")
    tmpfs = {"/dev/mqueue": MESSAGE_QUEUE_MASK} if kind != "init" else {}
    if kind == "measurement":
        tmpfs["/scratch"] = SCRATCH
    require_match((host.get("Tmpfs") or {}) == tmpfs, "w5_diagnostic_guest_tmpfs")
    environment = tuple(line.split("=", 1) for line in config["Env"])
    require_match(all(len(field) == 2 for field in environment) and set(dict(environment)) <= BASE_ENV
                  and dict(environment).get("HOME") == "/nonexistent", "w5_diagnostic_guest_environment")
    readable, writable = GUEST_MOUNTS.get(kind, (frozenset(), frozenset()))
    configured = [row for row in host["Mounts"] if row.get("Target") != RESPONSE_TARGET]
    found = [row for row in inspected["Mounts"] if row.get("Destination") != RESPONSE_TARGET]
    if volume is None:
        require_match(len(configured) == len(host["Mounts"]) and len(found) == len(inspected["Mounts"]),
                      "w5_diagnostic_guest_volume")
    else:
        _volume_rows(inspected, volume)
    require_match(set(mounts) == readable | writable and len(configured) == len(found) == len(mounts)
                  and all(row["Type"] == "bind" for row in (*configured, *found))
                  and {row["Target"]: (row["Source"], row.get("ReadOnly", False), row["BindOptions"])
                       for row in configured}
                  == {target: (str(source), target in readable,
                               {"Propagation": "rprivate",
                                "ReadOnlyForceRecursive" if target in readable else "NonRecursive": True})
                      for target, source in mounts.items()}
                  and {row["Destination"]: (row["Source"], row["RW"]) for row in found}
                  == {target: (str(source), target in writable) for target, source in mounts.items()},
                  "w5_diagnostic_guest_mounts")
