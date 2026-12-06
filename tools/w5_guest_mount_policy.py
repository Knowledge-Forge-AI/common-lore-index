"""Refuse unexpected writable or nested mounts from inside the native role view."""

import os
from pathlib import PurePosixPath
import re
import stat as stat_module


KERNEL_WRITABLE = {
    "/proc": "proc",
    "/dev": "tmpfs",
    "/dev/pts": "devpts",
    "/proc/interrupts": "tmpfs",
    "/proc/keys": "tmpfs",
    "/proc/timer_list": "tmpfs",
}
MASKED_KERNEL_FILES = frozenset({"/proc/interrupts", "/proc/keys", "/proc/timer_list"})


def verify_guest_mounts(mountinfo, readable, writable, *, can_write=os.access, stat_path=os.stat):
    """Require exact role paths and verify any writable kernel mounts are inaccessible."""
    mounts = {}
    for line in mountinfo.splitlines():
        fields, filesystem = line.split(" - ", 1)
        columns = fields.split()
        path = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), columns[4])
        options = set(columns[5].split(","))
        if path in mounts or len(options & {"ro", "rw"}) != 1:
            raise ValueError("w5_guest_mount_census")
        mounts[path] = ("rw" in options, filesystem.split()[0])
    for target in {"/", "/dev/mqueue", *readable, *writable}:
        if target not in mounts or mounts[target][0] is not (target in writable):
            raise ValueError("w5_guest_mount_rights")
    if mounts["/dev/mqueue"][1] != "tmpfs" or "/dev/shm" in mounts:
        raise ValueError("w5_guest_mount_ipc")
    roles = {PurePosixPath(target) for target in (*readable, *writable)}
    for target, (write_enabled, filesystem) in mounts.items():
        if any(parent in roles for parent in PurePosixPath(target).parents):
            raise ValueError("w5_guest_nested_mount")
        if write_enabled and target not in writable:
            if KERNEL_WRITABLE.get(target) != filesystem:
                raise ValueError("w5_guest_unexpected_writable_mount")
            if target in MASKED_KERNEL_FILES:
                observed = stat_path(target)
                if not stat_module.S_ISCHR(observed.st_mode) or observed.st_rdev != stat_path("/dev/null").st_rdev:
                    raise ValueError("w5_guest_kernel_mask")
            elif can_write(target, os.W_OK):
                raise ValueError("w5_guest_unexpected_writable_mount")
