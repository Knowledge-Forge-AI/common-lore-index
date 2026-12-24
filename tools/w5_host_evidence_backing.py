"""Measure a host backing owned by the exact unprivileged guest UID."""

from pathlib import Path
import stat

from retrieval_w5_matched_inputs import require_match


def host_evidence_identity(root: Path, guest_uid: int) -> tuple[int, int]:
    require_match(type(guest_uid) is int and guest_uid > 0 and isinstance(root, Path) and root.is_absolute()
                  and root.resolve(strict=True) == root, "w5_host_evidence_path")
    info = root.lstat()
    require_match(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
                  and info.st_uid == guest_uid, "w5_host_evidence_owner")
    return info.st_dev, info.st_ino
