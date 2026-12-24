"""Verify the database container before start and again before role attachment."""

from collections.abc import Mapping, Sequence
import re
from typing import Any


LABEL = "org.common-lore-index.phase"
TEMPORARY_FILESYSTEMS = {
    "/var/lib/postgresql/data": {"rw", "nosuid", "nodev", "size=64m"},
    "/tmp": {"rw", "nosuid", "nodev", "mode=1777", "size=768m"},
}


def require(condition: bool, field: str) -> None:
    if not condition:
        raise ValueError(f"w5_postgres_{field}")


def verify_database_container(
    row: Mapping[str, Any],
    *,
    identifier: str,
    image: str,
    phase: str,
    command: Sequence[str],
    environment: Sequence[str],
    running: bool,
) -> None:
    """Verify the same pinned object is safe to start or share as an owned namespace."""
    config, host, state = (row[name] for name in ("Config", "HostConfig", "State"))
    require(re.fullmatch(r"[0-9a-f]{64}", identifier) is not None and row["Id"] == identifier
            and re.fullmatch(r"sha256:[0-9a-f]{64}", image) is not None and row["Image"] == image
            and bool(phase) and config["Labels"].get(LABEL) == phase, "identity")
    require(config["User"] == "postgres" and config["Entrypoint"] == ["/bin/sh"]
            and tuple(config["Cmd"]) == tuple(command) and tuple(command[:1]) == ("-c",)
            and len(command) == 2 and not config.get("Healthcheck"), "command")
    require(sorted(config["Env"]) == sorted(environment)
            and len({entry.partition("=")[0] for entry in environment}) == len(environment), "environment")
    require(host["NetworkMode"] == "none" and not host["PortBindings"] and host["PublishAllPorts"] is False
            and not host.get("Links") and not host.get("ExtraHosts")
            and not row["NetworkSettings"]["Ports"]
            and set(row["NetworkSettings"]["Networks"]) <= {"none"}, "transport")
    require(host["ReadonlyRootfs"] is True and host["Privileged"] is False
            and set(host["CapDrop"]) == {"ALL"} and not host.get("CapAdd")
            and set(host["SecurityOpt"]) in ({"no-new-privileges=true"}, {"no-new-privileges:true"})
            and all(host.get(ns) != "host" for ns in ("PidMode", "IpcMode", "UTSMode", "UsernsMode"))
            and not any(host.get(field) for field in ("Devices", "DeviceRequests", "DeviceCgroupRules"))
            and row.get("AppArmorProfile") != "unconfined", "containment")
    require(not any(host.get(field) for field in ("Binds", "Mounts", "VolumesFrom"))
            and {target: set(options.split(",")) for target, options in host["Tmpfs"].items()}
            == TEMPORARY_FILESYSTEMS
            and all(mount["Type"] == "tmpfs" and mount["Destination"] in TEMPORARY_FILESYSTEMS
                    for mount in row["Mounts"]), "temporary_storage")
    require(host["AutoRemove"] is False and host["RestartPolicy"]["Name"] in ("", "no")
            and row["RestartCount"] == 0 and state["Running"] is running
            and state["Status"] == ("running" if running else "created")
            and type(state["Pid"]) is int and (state["Pid"] > 0 if running else state["Pid"] == 0), "lifecycle")
