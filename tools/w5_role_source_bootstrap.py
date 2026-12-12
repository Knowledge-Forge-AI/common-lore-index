"""Verify the fixed rank or grade source envelope before importing any role code."""

from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys


ENTRIES = {"rank": "entry/rank.py", "grade": "entry/grade.py"}
PREFIXES = {"entry", "installed", "tools"}
COMPONENT = re.compile(r"[A-Za-z0-9_.-]+")
PIN = re.compile(r"sha256:[0-9a-f]{64}")
MANIFEST_LIMIT = 1024 * 1024
MEMBER_LIMIT = 8 * 1024 * 1024
MEMBER_COUNT = 8192
CAPSULE_LIMIT = 96 * 1024 * 1024


def require(condition, code):
    if not condition:
        raise ValueError(code)


def digest(raw):
    return "sha256:" + sha256(raw).hexdigest()


def read(path, maximum):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 <= before.st_size <= maximum,
                "w5_role_capsule_member")
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
        require(before.st_size == len(raw) == after.st_size and before.st_mtime_ns == after.st_mtime_ns,
                "w5_role_capsule_file_drift")
        return raw


def valid_member(name):
    if type(name) is not str:
        return False
    path = PurePosixPath(name)
    return (path.as_posix() == name and 2 <= len(path.parts) <= 16 and path.parts[0] in PREFIXES
            and all(part not in (".", "..") and COMPONENT.fullmatch(part) for part in path.parts))


def verify_source(source, manifest_raw, expected, role):
    require(role in ENTRIES and type(expected) is str and PIN.fullmatch(expected)
            and len(manifest_raw) <= MANIFEST_LIMIT and digest(manifest_raw) == expected, "w5_role_capsule_manifest")
    values = json.loads(manifest_raw)
    entry = ENTRIES[role]
    require(type(values) is dict and 0 < len(values) <= MEMBER_COUNT and entry in values
            and manifest_raw == json.dumps(values, sort_keys=True, separators=(",", ":")).encode()
            and all(valid_member(name) and type(pin) is str and PIN.fullmatch(pin) for name, pin in values.items()),
            "w5_role_capsule_manifest_format")
    require({name for name in values if name.startswith("entry/")} == {entry}, "w5_role_capsule_entry")
    require(source.is_absolute() and source.resolve(strict=True) == source and source.is_dir(), "w5_role_capsule_root")
    seen = set()
    seen_directories = set()
    expected_directories = {parent.as_posix() for name in values for parent in PurePosixPath(name).parents
                            if parent.as_posix() != "."}
    total = 0
    program = None
    for folder, directories, files in os.walk(source, followlinks=False):
        root = Path(folder)
        for name in directories:
            directory = root / name
            relative = directory.relative_to(source).as_posix()
            require(relative in expected_directories and directory.resolve(strict=True) == directory and directory.is_dir(),
                    "w5_role_capsule_directory")
            seen_directories.add(relative)
        for name in files:
            path = root / name
            relative = path.relative_to(source).as_posix()
            require(relative in values, "w5_role_capsule_extra_file")
            raw = read(path, min(MEMBER_LIMIT, CAPSULE_LIMIT - total))
            total += len(raw)
            require(digest(raw) == values[relative], "w5_role_capsule_source_drift")
            seen.add(relative)
            if relative == entry:
                program = raw
    require(seen == set(values) and seen_directories == expected_directories and program is not None,
            "w5_role_capsule_census")
    return entry, program


def main():
    source, controls = Path("/source"), Path("/controls")
    try:
        require(sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize and os.geteuid() > 0
                and os.getgid() > 0 and set(os.getgroups()) <= {os.getgid()} and len(sys.argv) >= 3
                and not Path("/var/run/docker.sock").exists(), "w5_role_capsule_process")
        require(all(os.statvfs(path).f_flag & os.ST_RDONLY for path in (source, controls)), "w5_role_capsule_mounts")
        entry, program = verify_source(source, read(controls / "role-source-manifest.json", MANIFEST_LIMIT),
                                       sys.argv[2], sys.argv[1])
    except (OSError, ValueError, TypeError):
        sys.stderr.write("w5_role_source_preimport_refused\n")
        return 2
    filename = str(source / entry)
    sys.path[:0] = [str(source / name) for name in ("tools", "installed") if (source / name).is_dir()]
    sys.argv = [filename, *sys.argv[3:]]
    exec(compile(program, filename, "exec"), {"__name__": "__main__", "__file__": filename})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
