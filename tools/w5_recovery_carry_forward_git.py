"""Git reads and verified tree extraction for the W5 carry-forward check (W5 recovery spec section 8.1).

Every revision is resolved to a full commit id before use. Diffs use ``--no-renames``, so a rename is a deletion
plus an addition (R8 reading). ``extract`` writes ``git archive`` output with the ``data`` tar filter and then
requires the extracted tree to equal ``git ls-tree -r`` exactly: the same paths, each regular file's bytes hashing
to its blob id with the executable bit of its mode, and each symlink's target equal to its blob. A tree that an
attribute (``export-ignore``, ``export-subst``, an end-of-line conversion) altered is refused, not repaired.

Frozen functions never run in the checker's own process: ``run_frozen`` starts the driver
``w5_recovery_carry_forward_frozen.py`` under ``python -I -B`` with an extracted code tree and a target tree, so the
code that computes a closure is the extracted revision's, never the checkout's.
"""

from __future__ import annotations

from hashlib import sha1
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile

_DRIVER = Path(__file__).resolve().with_name("w5_recovery_carry_forward_frozen.py")
_TIMEOUT = 900


class CheckRefused(Exception):
    """A usage or environment refusal: the check cannot be evaluated (exit 2)."""


class Git:
    """Read-only Git access to one repository."""

    def __init__(self, repo: Path):
        self.repo = repo

    def run(self, *args: str, check: bool = True) -> bytes:
        done = subprocess.run(("git", "-C", str(self.repo), *args), capture_output=True, timeout=_TIMEOUT)
        if check and done.returncode != 0:
            raise CheckRefused(f"git_failed:{args[0]}")
        return done.stdout

    def commit(self, revision: str) -> str:
        done = subprocess.run(("git", "-C", str(self.repo), "rev-parse", "--verify", "--quiet",
                               f"{revision}^{{commit}}"), capture_output=True, timeout=_TIMEOUT)
        if done.returncode != 0:
            raise CheckRefused(f"unknown_revision:{revision}")
        return done.stdout.decode().strip()

    def tree(self, commit: str) -> str:
        return self.run("rev-parse", "--verify", f"{commit}^{{tree}}").decode().strip()

    def is_ancestor(self, ancestor: str, head: str) -> bool:
        done = subprocess.run(("git", "-C", str(self.repo), "merge-base", "--is-ancestor", ancestor, head),
                              capture_output=True, timeout=_TIMEOUT)
        if done.returncode not in (0, 1):
            raise CheckRefused("git_failed:merge-base")
        return done.returncode == 0

    def name_status(self, base: str, head: str, *pathspec: str) -> dict[str, str]:
        """``{path: status letter}`` of ``git diff --name-status --no-renames base head``."""
        raw = self.run("diff", "--name-status", "--no-renames", "-z", base, head, "--", *pathspec)
        fields = raw.split(b"\0")
        if fields and fields[-1] == b"":
            fields.pop()
        if len(fields) % 2:
            raise CheckRefused("git_diff_shape")
        return {fields[i + 1].decode(): fields[i].decode() for i in range(0, len(fields), 2)}

    def name_only(self, base: str, head: str, *pathspec: str) -> list[str]:
        raw = self.run("diff", "--name-only", "--no-renames", "-z", base, head, "--", *pathspec)
        return [item.decode() for item in raw.split(b"\0") if item]

    def ls_tree(self, commit: str) -> dict[str, tuple[str, str, str]]:
        """``{path: (mode, type, object id)}`` for every entry of ``commit``'s tree, recursively."""
        out = {}
        for line in self.run("ls-tree", "-r", "-z", commit).split(b"\0"):
            if line:
                meta, path = line.split(b"\t", 1)
                mode, kind, oid = meta.decode().split()
                out[path.decode()] = (mode, kind, oid)
        return out

    def blob(self, commit: str, path: str) -> bytes | None:
        done = subprocess.run(("git", "-C", str(self.repo), "cat-file", "blob", f"{commit}:{path}"),
                              capture_output=True, timeout=_TIMEOUT)
        return done.stdout if done.returncode == 0 else None

    def clean(self) -> bool:
        return self.run("status", "--porcelain", "--untracked-files=normal") == b""

    def extract(self, commit: str, destination: Path) -> dict[str, tuple[str, str, str]]:
        """Archive ``commit`` into the empty ``destination`` and verify it against ``ls-tree``; return the listing."""
        destination.mkdir(parents=True)
        listing = self.ls_tree(commit)
        if any(kind != "blob" for _mode, kind, _oid in listing.values()):
            raise CheckRefused("tree_non_blob_entry")
        archive = subprocess.Popen(("git", "-C", str(self.repo), "archive", "--format=tar", commit),
                                   stdout=subprocess.PIPE)
        assert archive.stdout is not None
        with tarfile.open(fileobj=archive.stdout, mode="r|") as stream:
            stream.extractall(destination, filter="data")
        if archive.wait(timeout=_TIMEOUT) != 0:
            raise CheckRefused("git_failed:archive")
        verify_extraction(destination, listing)
        return listing


def blob_id(raw: bytes) -> str:
    return sha1(b"blob %d\0" % len(raw) + raw).hexdigest()


def verify_extraction(root: Path, listing: dict[str, tuple[str, str, str]]) -> None:
    """The extracted tree holds exactly the listed files, each with its blob bytes and mode class."""
    found = set()
    for directory, dirnames, filenames in os.walk(root):
        for name in filenames + [item for item in dirnames if (Path(directory) / item).is_symlink()]:
            found.add((Path(directory) / name).relative_to(root).as_posix())
    if found != set(listing):
        raise CheckRefused("extraction_paths")
    for path, (mode, _kind, oid) in listing.items():
        target = root / path
        if mode == "120000":
            ok = target.is_symlink() and blob_id(os.readlink(target).encode()) == oid
        else:
            info = target.lstat()
            ok = (stat.S_ISREG(info.st_mode) and blob_id(target.read_bytes()) == oid
                  and bool(info.st_mode & stat.S_IXUSR) == (mode == "100755"))
        if not ok:
            raise CheckRefused(f"extraction_mismatch:{path}")


def run_frozen(code_tree: Path, target_tree: Path, kind: str, argument: object = None) -> object:
    """Run one frozen computation of ``code_tree``'s copy on ``target_tree`` in an isolated child; JSON result."""
    done = subprocess.run((sys.executable, "-I", "-B", str(_DRIVER), str(code_tree), str(target_tree), kind,
                           json.dumps(argument)), capture_output=True, timeout=_TIMEOUT,
                          env={"PATH": os.environ.get("PATH", ""), "LC_ALL": "C.UTF-8"}, cwd=target_tree)
    if done.returncode != 0:
        detail = done.stderr.decode(errors="replace").strip().splitlines()[-1:] or ["no output"]
        return {"error": detail[0][:300]}
    return json.loads(done.stdout)
