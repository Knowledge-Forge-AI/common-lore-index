"""Allocate fresh backing directories from the maintained native role profiles."""

import os
from pathlib import Path
import stat
from types import MappingProxyType

from retrieval_w5_matched_inputs import require_match
from w5_native_role_inspection import ROLE_MOUNTS, SHARED_RANK_GRADE_ROOTS, check_role_backings


def allocate_generated_role_roots(root: Path, *, guest_uid: int, guest_gid: int):
    """Bind every mount target once under the owned synthetic rehearsal root."""
    require_match(type(guest_uid) is int and guest_uid > 0 and type(guest_gid) is int and guest_gid > 0
                  and root.is_absolute() and root.resolve(strict=True) == root,
                  "w5_generated_role_root_path")
    base = root.lstat()
    require_match(stat.S_ISDIR(base.st_mode) and stat.S_IMODE(base.st_mode) == 0o700
                  and base.st_uid == os.geteuid() and not any(root.iterdir()), "w5_generated_role_root_private")

    def check_parent():
        info = root.lstat()
        require_match((info.st_dev, info.st_ino, info.st_uid, info.st_mode)
                      == (base.st_dev, base.st_ino, base.st_uid, base.st_mode), "w5_generated_role_root_drift")

    initialized = {}
    mounts = {}
    for role, (readable, writable) in ROLE_MOUNTS.items():
        owned = {}
        for target in sorted(readable | writable):
            group = "shared" if role in ("rank", "grade") and target in SHARED_RANK_GRADE_ROOTS else role
            path = root / (group + "-" + target[1:].replace("/", "-"))
            if path not in initialized:
                check_parent()
                path.mkdir(mode=0o700)
                descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    info = os.fstat(descriptor)
                    if (info.st_uid, info.st_gid) != (guest_uid, guest_gid):
                        os.fchown(descriptor, guest_uid, guest_gid)
                    info = os.fstat(descriptor)
                    require_match((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (guest_uid, guest_gid, 0o700),
                                  "w5_generated_role_root_owner")
                    initialized[path] = info.st_dev, info.st_ino
                finally:
                    os.close(descriptor)
            owned[target] = path
        mounts[role] = MappingProxyType(owned)
    check_parent()
    measured = check_role_backings(**mounts)
    require_match(all(measured[role][target].identity == initialized[path]
                      for role, paths in mounts.items() for target, path in paths.items()),
                  "w5_generated_role_root_drift")
    require_match(len({measured[role]["/source"].identity for role in mounts}) == len(mounts)
                  and set(root.iterdir()) == set(initialized), "w5_generated_role_root_census")
    return MappingProxyType(mounts)
