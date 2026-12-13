"""Bounded custody I/O for the W2 held-out CLIs (ADR 0240 decision 3).

A custody CLI takes explicit paths, reads regular files without following a final link, creates its output
exclusively with mode 0600 and never replaces an existing path. It prints one canonical ASCII JSON line of
commitments and counts. Any failure becomes one bounded refusal line on standard error with exit status 2: a fixed
refusal code, or ``held:<exception type>`` for any other exception. No path, label, argument or message text is
echoed. Tool digests are taken over the whole module set a tool consists of, so a change to any part changes them.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
import os
from pathlib import Path
import stat
import sys
from typing import Any, NoReturn

from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_bytes, require

MAX_JSON_BYTES = 32 * 1024 * 1024


def source_set_sha256(*files: str) -> str:
    """Digest of the canonical ``{file name: sha256}`` map of the given module files."""
    names = {Path(name).name: digest_bytes(Path(name).read_bytes()) for name in files}
    require(len(names) == len(files), "tool_source_set")
    return digest_bytes(canonical_bytes(names, ascii_only=True))


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise SupplementError("usage")


def parser(program: str, options: Sequence[str]) -> argparse.ArgumentParser:
    """An argument parser of required path options whose errors are a bounded ``usage`` refusal."""
    result = _Parser(prog=program, add_help=False, allow_abbrev=False)
    for option in options:
        result.add_argument(f"--{option}", required=True, type=Path)
    return result


def read_input(path: Path) -> bytes:
    """Read one regular input file without following a final link, bounded by the JSON limit."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        status = os.fstat(descriptor)
        require(stat.S_ISREG(status.st_mode) and status.st_size <= MAX_JSON_BYTES, "input_file")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(MAX_JSON_BYTES + 1)
    finally:
        os.close(descriptor)
    require(len(raw) <= MAX_JSON_BYTES, "input_file")
    return raw


def directory(path: Path) -> Path:
    """The resolved directory ``path`` names; the path itself must not be a link."""
    require(not path.is_symlink(), "input_directory")
    resolved = path.resolve(strict=True)
    require(resolved.is_dir(), "input_directory")
    return resolved


def write_exclusive(path: Path, raw: bytes) -> None:
    """Create ``path`` with mode 0600 and write ``raw``; an existing path is never replaced."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        view = memoryview(raw)
        while view:
            view = view[os.write(descriptor, view):]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def run_bounded(program: str, action: Callable[[], dict[str, Any]]) -> int:
    """Run ``action``; print its aggregate as one canonical line, or a bounded refusal code, and return the status."""
    try:
        summary = action()
    except SupplementError as error:
        code = str(error)
    except Exception as error:  # noqa: BLE001 - every other failure becomes a bounded code with no message text
        code = f"held:{type(error).__name__}"
    else:
        sys.stdout.write(canonical_bytes(summary, ascii_only=True).decode("ascii") + "\n")
        return 0
    sys.stderr.write(f"{program} refused: {code}\n")
    return 2
