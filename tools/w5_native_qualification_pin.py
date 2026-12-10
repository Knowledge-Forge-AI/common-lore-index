"""Exchange a single publication approval digest outside the mounted approval files."""

import os
from pathlib import Path
import re
import stat
from time import monotonic, sleep

_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_STAGES = ("publication", "activation", "rank", "model", "grade")


def _member(stage):
    if type(stage) is not str or stage not in _STAGES:
        raise ValueError("w5_qualification_pin_stage")
    return stage + "-approval.sha256"
CONTROL_ROOT = Path("/work/qualification-control")


def _open_root(root):
    descriptor = os.open(root, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
    info = os.fstat(descriptor)
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        os.close(descriptor)
        raise ValueError("w5_qualification_pin_directory")
    return descriptor


def deliver_pin(pin, *, stage="publication", root=CONTROL_ROOT):
    """Write one digest from the exact outer Docker exec target without replacement."""
    if type(pin) is not str or _DIGEST.fullmatch(pin) is None:
        raise ValueError("w5_qualification_pin_digest")
    name = _member(stage)
    temporary = name + ".pending"
    directory = _open_root(root)
    try:
        descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600,
                             dir_fd=directory)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(pin.encode("ascii"))
            os.link(temporary, name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        finally:
            os.unlink(temporary, dir_fd=directory)
    finally:
        os.close(directory)


def await_pin(*, timeout, stage="publication", root=CONTROL_ROOT, clock=monotonic, pause=sleep):
    """Wait for a regular, private digest file on the pinned supervisor control root."""
    if type(timeout) is not int or not 0 < timeout <= 300:
        raise ValueError("w5_qualification_pin_timeout")
    name = _member(stage)
    directory = _open_root(root)
    try:
        deadline = clock() + timeout
        while clock() < deadline:
            try:
                descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            except FileNotFoundError:
                pause(min(0.05, max(0, deadline - clock())))
                continue
            with os.fdopen(descriptor, "rb") as stream:
                info = os.fstat(stream.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink not in (1, 2) or info.st_uid != os.geteuid()
                        or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size != 71):
                    raise ValueError("w5_qualification_pin_file")
                # Wait for the exclusive writer to drop its staging name.
                raw = stream.read(72) if info.st_nlink == 1 else b""
            if not raw:
                pause(min(0.05, max(0, deadline - clock())))
                continue
            try:
                pin = raw.decode("ascii")
            except UnicodeDecodeError:
                raise ValueError("w5_qualification_pin_digest") from None
            if _DIGEST.fullmatch(pin) is None:
                raise ValueError("w5_qualification_pin_digest")
            return pin
        raise TimeoutError("w5_qualification_pin_timeout")
    finally:
        os.close(directory)
