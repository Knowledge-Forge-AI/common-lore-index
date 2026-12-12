"""Validate the observed physical boundary for each W5 matched-study role."""

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
import re

from retrieval_w5_matched_inputs import require_match


ROLE_MOUNTS = {
    "rank": (frozenset({"/source", "/controls", "/evaluator", "/postgres-config", "/worker-authority", "/publications"}),
             frozenset({"/attempt", "/rank-authority", "/sandbox-scratch/test-scratch"})),
    "model": (frozenset({"/source", "/control", "/model", "/request", "/admission"}),
              frozenset({"/response"})),
    "grade": (frozenset({"/source", "/controls", "/attempt", "/rank-authority", "/grader",
                          "/postgres-config", "/evaluator", "/publications"}),
              frozenset({"/assessment", "/grade-authority"})),
}
BASE_ENV = {"HOME", "LANG", "PATH", "PYTHON_VERSION", "PYTHON_SHA256", "GPG_KEY", "CGO_ENABLED"}
CONTAINER_ID = re.compile(r"[0-9a-f]{64}")
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
SHARED_RANK_GRADE_ROOTS = frozenset({"/attempt", "/evaluator", "/publications", "/rank-authority"})
MESSAGE_QUEUE_MASK = "ro,nosuid,nodev,noexec,size=4k"
MODEL_SCRATCH = "rw,exec,nosuid,nodev,size=768m,mode=1777"


def role_tmpfs(role):
    mounts = {"/dev/mqueue": MESSAGE_QUEUE_MASK}
    if role == "model":
        mounts["/scratch"] = MODEL_SCRATCH
    return mounts


@dataclass(frozen=True)
class Backing:
    identity: tuple[int, int]
    ancestors: frozenset[tuple[int, int]]

    def overlaps(self, other: "Backing") -> bool:
        return (self.identity == other.identity or self.identity in other.ancestors
                or other.identity in self.ancestors)


def measure_role_backings(role: str, mounts: Mapping[str, Path]) -> dict[str, Backing]:
    readable, writable = ROLE_MOUNTS[role]
    require_match(set(mounts) == readable | writable, "w5_role_mount_census")

    def identity(path: Path) -> tuple[int, int]:
        metadata = path.stat()
        return metadata.st_dev, metadata.st_ino

    backings = {}
    for target, path in mounts.items():
        require_match(path.is_absolute() and path.resolve(strict=True) == path and path.is_dir(),
                      "w5_role_host_source")
        backings[target] = Backing(identity(path), frozenset(identity(parent) for parent in path.parents))
    for first, second in combinations(backings.values(), 2):
        require_match(not first.overlaps(second), "w5_role_intra_role_backing")
    return backings


def check_role_backings(
    rank: Mapping[str, Path], grade: Mapping[str, Path], model: Mapping[str, Path],
) -> dict[str, dict[str, Backing]]:
    """Bind shared rank evidence and keep unrelated and model roots physically separate."""
    role_maps = {"rank": rank, "grade": grade, "model": model}
    by_role = {role: measure_role_backings(role, paths) for role, paths in role_maps.items()}
    for target in SHARED_RANK_GRADE_ROOTS:
        require_match(by_role["rank"][target].identity == by_role["grade"][target].identity,
                      "w5_role_shared_evidence_backing")
    for (left, left_roots), (right, right_roots) in combinations(by_role.items(), 2):
        for left_target, first in left_roots.items():
            for right_target, second in right_roots.items():
                shared_targets = {"/source"}
                if {left, right} == {"rank", "grade"}:
                    shared_targets |= SHARED_RANK_GRADE_ROOTS
                if left_target == right_target and left_target in shared_targets and first.identity == second.identity:
                    continue
                require_match(not first.overlaps(second), "w5_role_cross_role_backing")
    return by_role


def check_owned_role(inspected: Mapping, *, role: str, identifier: str, image: str, phase: str,
                     uid: int, gid: int, command: tuple[str, ...], mounts: Mapping[str, Path],
                     database: str | None, expected_backings: Mapping[str, Backing]) -> None:
    """Check the exact stopped owner container before admitting its workload."""
    require_match(role in ROLE_MOUNTS and CONTAINER_ID.fullmatch(identifier) is not None
                  and IMAGE_ID.fullmatch(image) is not None, "w5_role_identity_shape")
    config, host, status = (inspected[name] for name in ("Config", "HostConfig", "State"))
    require_match(inspected["Id"] == identifier and inspected["Image"] == image
                  and (config["Labels"] or {}).get("org.common-lore-index.phase") == phase
                  and config["User"] == f"{uid}:{gid}" and uid > 0 and gid > 0
                  and status["Status"] == "created" and status["Running"] is False
                  and config["Tty"] is False,
                  "w5_role_owner_and_state")
    require_match(config["Entrypoint"] == ["/usr/local/bin/python3"] and tuple(config["Cmd"]) == command
                  and command[:2] == ("-I", "-B"), "w5_role_command")
    require_match(host["ReadonlyRootfs"] is True and host["Privileged"] is False
                  and set(host["CapDrop"]) == {"ALL"} and not host.get("CapAdd")
                  and set(host["SecurityOpt"]) in ({"no-new-privileges=true"}, {"no-new-privileges:true"})
                  and inspected.get("AppArmorProfile") != "unconfined"
                  and host["IpcMode"] == "none"
                  and all(host.get(name) in (None, "", "private") for name in ("PidMode", "UTSMode", "UsernsMode"))
                  and not any(host.get(name) for name in (
                      "Devices", "DeviceRequests", "DeviceCgroupRules", "GroupAdd", "VolumesFrom", "Binds",
                  )) and host["Tmpfs"] == role_tmpfs(role),
                  "w5_role_process_containment")
    require_match((database is None and role == "model") or
                  (role != "model" and database is not None and CONTAINER_ID.fullmatch(database) is not None),
                  "w5_role_database_binding")
    require_match(host["NetworkMode"] == ("none" if database is None else f"container:{database}")
                  and not host.get("PortBindings") and not host.get("PublishAllPorts")
                  and not host.get("Links") and not host.get("ExtraHosts"), "w5_role_network")
    environment = tuple(line.split("=", 1) for line in config["Env"])
    require_match(all(len(field) == 2 for field in environment)
                  and len(dict(environment)) == len(environment) and set(dict(environment)) <= BASE_ENV
                  and dict(environment).get("HOME", "/nonexistent") == "/nonexistent", "w5_role_environment")
    readable, writable = ROLE_MOUNTS[role]
    require_match(measure_role_backings(role, mounts) == expected_backings, "w5_role_backing_drift")
    settings = host["Mounts"]
    require_match(len(settings) == len(mounts) and all(item["Type"] == "bind" for item in settings)
                  and {item["Target"]: (item["Source"], item.get("ReadOnly", False), item["BindOptions"])
                       for item in settings}
                  == {target: (str(source), target in readable,
                               {"Propagation": "rprivate",
                                "ReadOnlyForceRecursive" if target in readable else "NonRecursive": True})
                      for target, source in mounts.items()}, "w5_role_recursive_mount_policy")
    found = inspected["Mounts"]
    require_match(len(found) == len(mounts) and all(row["Type"] == "bind" for row in found)
                  and all(type(row["RW"]) is bool for row in found)
                  and {row["Destination"]: (row["Source"], row["RW"]) for row in found}
                  == {target: (str(source), target in writable) for target, source in mounts.items()},
                  "w5_role_mount_binding")
