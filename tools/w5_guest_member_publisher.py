"""Publish a private control directly to its exact unprivileged guest owner."""

from hashlib import sha256
import os
import re
from secrets import token_hex
import stat

from retrieval_w5_matched_inputs import require_match


def bind_guest_member_publisher(root, *, guest_uid, guest_gid, maximum):
    """Write a bounded direct member without exposing an intermediate owner."""
    require_match(type(guest_uid) is int and guest_uid > 0 and type(guest_gid) is int and guest_gid > 0
                  and type(maximum) is int and 0 < maximum <= 16 * 1024 * 1024
                  and root.is_absolute() and root.resolve(strict=True) == root, "w5_guest_publish_scope")
    baseline = root.lstat()
    require_match(stat.S_ISDIR(baseline.st_mode) and stat.S_IMODE(baseline.st_mode) == 0o700
                  and (baseline.st_uid, baseline.st_gid) == (guest_uid, guest_gid),
                  "w5_guest_publish_backing")

    def verify_root(info):
        require_match((info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode)
                      == (baseline.st_dev, baseline.st_ino, baseline.st_uid, baseline.st_gid, baseline.st_mode),
                      "w5_guest_publish_backing")

    def publish(name, data):
        require_match(type(name) is str and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,127}", name) is not None
                      and type(data) is bytes and 0 < len(data) <= maximum, "w5_guest_publish_member")
        parent = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            verify_root(os.fstat(parent))
            temporary = ".w5-control-" + token_hex(16)
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    info = os.fstat(stream.fileno())
                    if (info.st_uid, info.st_gid) != (guest_uid, guest_gid):
                        os.fchown(stream.fileno(), guest_uid, guest_gid)
                    os.fsync(stream.fileno())
                    info = os.fstat(stream.fileno())
                    require_match((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_size, info.st_nlink)
                                  == (guest_uid, guest_gid, 0o600, len(data), 1), "w5_guest_publish_file")
                verify_root(root.lstat())
                os.link(temporary, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
                final = os.stat(name, dir_fd=parent, follow_symlinks=False)
                require_match((final.st_dev, final.st_ino) == (info.st_dev, info.st_ino),
                              "w5_guest_publish_file")
                verify_root(root.lstat())
            finally:
                os.unlink(temporary, dir_fd=parent)
        finally:
            os.close(parent)
        return sha256(data).hexdigest()

    return publish
