"""Render the pinned outer supervisor command without invoking Docker.

The generated qualification envelope (W5 recovery R3a, spec section 3.3) has exactly one writable host member,
``rank-evidence``: a fresh, empty, private host directory bound read-write at the fixed ``/rank-evidence``, outside
``/inputs``, where the inner sequential supervisor persists the rank journal before teardown. No role guest mounts it.
Every other member stays a recursively read-only ``/inputs`` bind, and the generated-execution envelope is unchanged.
"""

import os
import re
import stat
from pathlib import Path

MEMBERS = {
    "bundle": ("bundle.json", False),
    "grant": ("grant.json", False),
    "startup": ("startup.py", False),
    "sdk": ("sdk.tar", False),
    "postgres": ("postgres.tar", False),
    "wheel": ("common_lore_index-0.1.0-py3-none-any.whl", False),
    "owner": ("owner", True),
    "publisher": ("publisher", True),
    "guest": ("guest", True),
    "worker": ("worker", True),
    "artifacts": ("artifacts", True),
}
TMPFS = (
    "/var/lib/docker:rw,exec,nosuid,nodev,size=4g",
    "/run:rw,nosuid,nodev,mode=0755,size=64m",
    "/work:rw,nosuid,nodev,mode=0700,size=2g",
    "/tmp:rw,exec,nosuid,nodev,mode=1777,size=768m",
)
PHASE = "rc010-w5-generated-execution1"
_QUALIFICATION_PHASE = "rc010-w5-native-qualification1"
_QUALIFICATION_MEMBERS = MEMBERS | {"approval": ("approval", True)}
# The qualification envelope's only writable member: input key and fixed container target.
RANK_EVIDENCE = "rank-evidence"
RANK_EVIDENCE_TARGET = "/rank-evidence"
_QUALIFICATION_WRITABLE = {RANK_EVIDENCE: RANK_EVIDENCE_TARGET}


def render_supervisor(*, root, inputs, image, bundle_sha256, grant_sha256, name):
    """Close the host mount and executable surface before the create command is reviewed."""
    return _render_supervisor(
        root=root, inputs=inputs, image=image, bundle_sha256=bundle_sha256, grant_sha256=grant_sha256,
        name=name, phase=PHASE, members=MEMBERS,
    )


def render_qualification_supervisor(*, root, inputs, image, bundle_sha256, grant_sha256, name):
    """Render the generated qualification with a private outer authority mount."""
    _check_approval_root(inputs)
    if any(inputs["approval"].iterdir()):
        raise ValueError("generated qualification approval mount occupied")
    _check_private_root(inputs.get(RANK_EVIDENCE), "invalid qualification rank evidence mount")
    if any(inputs[RANK_EVIDENCE].iterdir()):
        raise ValueError("generated qualification rank evidence mount occupied")
    return _render_supervisor(
        root=root, inputs=inputs, image=image, bundle_sha256=bundle_sha256, grant_sha256=grant_sha256,
        name=name, phase=_QUALIFICATION_PHASE, members=_QUALIFICATION_MEMBERS, writable=_QUALIFICATION_WRITABLE,
    )


def _check_approval_root(inputs):
    _check_private_root(inputs.get("approval"), "invalid qualification approval mount")


def _check_private_root(root, message):
    if not isinstance(root, Path) or root.resolve(strict=True) != root:
        raise ValueError(message)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.geteuid():
        raise ValueError(message)


def _render_supervisor(*, root, inputs, image, bundle_sha256, grant_sha256, name, phase, members, writable=None):
    writable = writable or {}
    if (root.resolve(strict=True) != root or not root.is_dir() or set(inputs) != set(members) | set(writable)
            or re.fullmatch(r"cloe-w5-supervisor-[0-9a-f]{32}", name) is None
            or re.fullmatch(r"sha256:[0-9a-f]{64}", image) is None
            or any(re.fullmatch(r"[0-9a-f]{64}", pin) is None for pin in (bundle_sha256, grant_sha256))):
        raise ValueError("invalid generated supervisor envelope")
    arguments = [
        "--name", name, "--label", "org.common-lore-index.phase=" + phase, "--pull", "never",
        "--platform", "linux/arm64", "--network", "none", "--privileged", "--cgroupns", "host",
        "--read-only", "--restart", "no", "--log-driver", "json-file",
    ]
    for specification in TMPFS:
        arguments.extend(("--tmpfs", specification))
    tracked: list[Path] = []
    for key, (target, directory) in (members | {key: (target, True) for key, target in writable.items()}).items():
        path = inputs[key]
        if (not path.is_absolute() or not path.is_relative_to(root) or path.resolve(strict=True) != path
                or any(character in str(path) for character in ',\r\n\0"')):
            raise ValueError("generated supervisor input escaped its run root")
        info = path.lstat()
        if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1):
            raise ValueError("generated supervisor input type or link mismatch")
        if any(path == other or path.is_relative_to(other) or other.is_relative_to(path) for other in tracked):
            raise ValueError("overlapping generated supervisor source mounts")
        tracked.append(path)
        if key in writable:
            arguments.extend(("--mount", f"type=bind,src={path},dst={target},bind-propagation=rprivate"))
            continue
        arguments.extend(("--mount", f"type=bind,src={path},dst=/inputs/{target},readonly,bind-propagation=rprivate,bind-recursive=readonly"))
    arguments.extend(("--entrypoint", "/usr/local/bin/python", image, "-I", "-B", "/inputs/startup.py",
                      bundle_sha256, grant_sha256))
    return tuple(arguments)


def verify_supervisor(row, *, name, identifier, image, inputs, bundle_sha256, grant_sha256, status):
    """Compare the owned object to its exact outer isolation plan."""
    return _verify_supervisor(
        row, name=name, identifier=identifier, image=image, inputs=inputs, bundle_sha256=bundle_sha256,
        grant_sha256=grant_sha256, status=status, phase=PHASE, members=MEMBERS,
    )


def verify_qualification_supervisor(row, *, name, identifier, image, inputs, bundle_sha256, grant_sha256, status, environment):
    """Verify the measured container still has the exact qualification authority mount."""
    _check_approval_root(inputs)
    host, config = row["HostConfig"], row["Config"]
    if (config.get("User") != "" or config.get("Volumes") or config.get("OpenStdin") is not False
            or config.get("Tty") is not False or tuple(config["Env"]) != environment
            or any(host.get(key) for key in ("Devices", "DeviceRequests", "DeviceCgroupRules"))):
        raise ValueError("generated qualification supervisor extra authority")
    top_mounts = row["Mounts"]
    expected_binds = {"/inputs/" + target: str(inputs[key]) for key, (target, _) in _QUALIFICATION_MEMBERS.items()}
    expected_writable = {target: str(inputs[key]) for key, target in _QUALIFICATION_WRITABLE.items()}
    observed_binds = {m["Destination"]: m["Source"] for m in top_mounts
                      if m["Type"] == "bind" and m["RW"] is False}
    observed_writable = {m["Destination"]: m["Source"] for m in top_mounts if m["Type"] == "bind" and m["RW"] is True}
    allowed_tmpfs = {spec.split(":", 1)[0] for spec in TMPFS}
    if (observed_binds != expected_binds or observed_writable != expected_writable
            or len({m["Destination"] for m in top_mounts}) != len(top_mounts)
            or any(m["Destination"] not in expected_binds | expected_writable or type(m["RW"]) is not bool
                   if m["Type"] == "bind"
                   else m["Type"] != "tmpfs" or m["Destination"] not in allowed_tmpfs for m in top_mounts)):
        raise ValueError("generated qualification supervisor realized mounts")
    return _verify_supervisor(
        row, name=name, identifier=identifier, image=image, inputs=inputs, bundle_sha256=bundle_sha256,
        grant_sha256=grant_sha256, status=status, phase=_QUALIFICATION_PHASE, members=_QUALIFICATION_MEMBERS,
        writable=_QUALIFICATION_WRITABLE,
    )


def _verify_supervisor(row, *, name, identifier, image, inputs, bundle_sha256, grant_sha256, status, phase, members,
                       writable=None):
    host, config, state = (row[key] for key in ("HostConfig", "Config", "State"))
    writable_mounts = {target: str(inputs[key]) for key, target in (writable or {}).items()}
    expected_mounts = {"/inputs/" + target: str(inputs[key]) for key, (target, _) in members.items()} | writable_mounts
    actual_mounts = host["Mounts"]
    observed = {item["Target"]: item["Source"] for item in actual_mounts}
    if (re.fullmatch(r"[0-9a-f]{64}", identifier) is None or row["Id"] != identifier or row["Name"] != "/" + name
            or row["Image"] != image or config["Labels"].get("org.common-lore-index.phase") != phase
            or config["Entrypoint"] != ["/usr/local/bin/python"]
            or config["Cmd"] != ["-I", "-B", "/inputs/startup.py", bundle_sha256, grant_sha256]
            or status not in ("created", "running", "exited") or state["Status"] != status
            or state["Running"] is not (status == "running") or type(state["Pid"]) is not int
            or (state["Pid"] <= 0 if status == "running" else state["Pid"] != 0)
            or row["RestartCount"] != 0):
        raise ValueError("generated supervisor identity or lifecycle mismatch")
    if (host["NetworkMode"] != "none" or host["PortBindings"] or host["PublishAllPorts"] is not False
            or host["Privileged"] is not True or host["ReadonlyRootfs"] is not True or host["CgroupnsMode"] != "host"
            or host["AutoRemove"] is not False or host["RestartPolicy"]["Name"] not in ("", "no")
            or host.get("Binds") or host.get("VolumesFrom") or host.get("PidMode") == "host"
            or host.get("IpcMode") == "host" or host["LogConfig"]["Type"] != "json-file"):
        raise ValueError("generated supervisor isolation mismatch")
    expected_tmpfs = {entry.split(":", 1)[0]: set(entry.split(":", 1)[1].split(",")) for entry in TMPFS}
    if ({target: set(options.split(",")) for target, options in host["Tmpfs"].items()} != expected_tmpfs
            or observed != expected_mounts or len(actual_mounts) != len(expected_mounts)
            or any(entry["Type"] != "bind" or (entry.get("ReadOnly", False) is not False
                                               or entry.get("BindOptions") != {"Propagation": "rprivate"}
                                               if entry["Target"] in writable_mounts else entry["ReadOnly"] is not True
                                               or entry["BindOptions"] != {"Propagation": "rprivate", "ReadOnlyForceRecursive": True})
                   for entry in actual_mounts)):
        raise ValueError("generated supervisor mount mismatch")
