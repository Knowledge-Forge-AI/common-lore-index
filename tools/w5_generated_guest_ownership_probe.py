"""Measure synthetic role directory ownership inside a read-only guest."""

import json
import os
from pathlib import Path
import stat
import sys


MOUNTS = {
    "rank": ("/attempt", "/evaluator", "/rank-authority", "/postgres-config"),
    "grade": ("/grader", "/assessment", "/grade-authority", "/postgres-config"),
}


def inspect_role_owners(role, uid, gid):
    if (os.getuid(), os.getgid()) != (uid, gid) or not uid or not gid or not set(os.getgroups()) <= {gid}:
        raise ValueError("w5_guest_ownership_probe_process")
    if not (os.statvfs("/").f_flag & os.ST_RDONLY) or Path("/var/run/docker.sock").exists():
        raise ValueError("w5_guest_ownership_probe_root")
    owners = {}
    for name in MOUNTS[role]:
        path = Path(name)
        observed = path.lstat()
        if (not stat.S_ISDIR(observed.st_mode) or path.resolve(strict=True) != path
                or (observed.st_uid, observed.st_gid, stat.S_IMODE(observed.st_mode)) != (uid, gid, 0o700)
                or not os.statvfs(path).f_flag & os.ST_RDONLY):
            raise ValueError("w5_guest_ownership_probe_mount")
        owners[name] = [observed.st_dev, observed.st_ino]
    return {"schema": "cloe-w5-generated-guest-owners-v1", "role": role, "uid": uid, "gid": gid, "owners": owners}


def main():
    if not sys.flags.isolated or not sys.dont_write_bytecode or sys.flags.optimize or len(sys.argv) != 4:
        raise ValueError("w5_guest_ownership_probe_argv")
    role, uid, gid = sys.argv[1:]
    print(json.dumps(inspect_role_owners(role, int(uid), int(gid)), sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
