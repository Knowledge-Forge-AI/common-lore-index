"""Give the exact generated publication backings to the read-only guest roles."""

import os
from pathlib import Path
import stat

from retrieval_w5_matched_inputs import require_match
from w5_host_evidence_backing import host_evidence_identity


def give_generated_publications_to_guest(root: Path, *, guest_uid: int, guest_gid: int):
    """Validate the complete generated tree before changing any backing metadata."""
    root_identity = host_evidence_identity(root, guest_uid)
    required = {"sqlite-local", "sqlite-attempts", "postgres-attempts"}
    require_match(type(guest_gid) is int and guest_gid > 0 and root.lstat().st_gid == guest_gid
                  and {item.name for item in root.iterdir()} == required, "w5_generated_publication_guest_root")
    maximum_bytes = 256 * 1024 * 1024
    maximum_members = 8192
    total = 0
    staged = []
    for directory, folders, files in os.walk(root, followlinks=False):
        parent = Path(directory)
        members = [(name, True) for name in folders] + [(name, False) for name in files]
        for name, is_dir in members:
            path = parent / name
            info = path.lstat()
            safe_type = stat.S_ISDIR(info.st_mode) if is_dir else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            require_match(safe_type and info.st_dev == root_identity[0] and info.st_uid in (os.geteuid(), guest_uid),
                          "w5_generated_publication_guest_member")
            total += 0 if is_dir else info.st_size
            staged.append((path, info, is_dir))
            require_match(total <= maximum_bytes and len(staged) <= maximum_members, "w5_generated_publication_guest_bound")
    require_match(all((root / name).is_dir() for name in required), "w5_generated_publication_guest_root")

    for path, expected, is_dir in reversed(staged):
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        if is_dir:
            flags |= os.O_DIRECTORY
        descriptor = os.open(path, flags)
        try:
            info = os.fstat(descriptor)
            require_match((info.st_dev, info.st_ino, info.st_uid, info.st_size)
                          == (expected.st_dev, expected.st_ino, expected.st_uid, expected.st_size),
                          "w5_generated_publication_guest_drift")
            mode = 0o700 if is_dir else 0o600
            if (info.st_uid, info.st_gid) != (guest_uid, guest_gid):
                os.fchown(descriptor, guest_uid, guest_gid)
            if stat.S_IMODE(info.st_mode) != mode:
                os.fchmod(descriptor, mode)
            final = os.fstat(descriptor)
            require_match((final.st_uid, final.st_gid, stat.S_IMODE(final.st_mode)) == (guest_uid, guest_gid, mode),
                          "w5_generated_publication_guest_member")
        finally:
            os.close(descriptor)
    require_match(host_evidence_identity(root, guest_uid) == root_identity, "w5_generated_publication_guest_drift")
    return len(staged)
