"""Verify the native qualification publisher's source before importing its entry point."""

from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys


ENTRY = "tools/w5_native_qualification_publisher_entry.py"
SOURCE_PREFIXES = {"installed", "resources", "support", "tools"}
MEMBER_LIMIT = 8 * 1024 * 1024
MANIFEST_LIMIT = 1024 * 1024
CAPSULE_LIMIT = 64 * 1024 * 1024
SHA = re.compile(r"[0-9a-f]{64}")
COMPONENT = re.compile(r"[a-zA-Z0-9_.-]{1,128}")


def require(condition, code):
    if not condition:
        raise ValueError(code)


def read(path, maximum):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 <= before.st_size <= maximum,
                "w5_publisher_capsule_member")
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
        require((len(raw), before.st_ctime_ns, before.st_mtime_ns) == (after.st_size, after.st_ctime_ns, after.st_mtime_ns)
                and len(raw) == before.st_size, "w5_publisher_capsule_drift")
    return raw


def _member(name):
    path = PurePosixPath(name)
    return (path.as_posix() == name and len(path.parts) >= 2 and path.parts[0] in SOURCE_PREFIXES
            and all(part not in (".", "..") and COMPONENT.fullmatch(part) is not None for part in path.parts))


def verify_publisher_source(root, manifest_path, expected, entry=ENTRY):
    require(SHA.fullmatch(expected) is not None and root.is_absolute() and root.resolve(strict=True) == root
            and manifest_path.parent == root.parent and manifest_path.resolve(strict=True) == manifest_path,
            "w5_publisher_capsule_scope")
    raw = read(manifest_path, MANIFEST_LIMIT)
    require(sha256(raw).hexdigest() == expected, "w5_publisher_capsule_manifest_digest")
    members = json.loads(raw)
    require(type(members) is dict and entry in members and 0 < len(members) <= 8192
            and raw == json.dumps(members, sort_keys=True, separators=(",", ":")).encode()
            and all(_member(name) and type(pin) is str and SHA.fullmatch(pin) is not None
                    for name, pin in members.items()), "w5_publisher_capsule_inventory")
    expected_directories = {parent.as_posix() for name in members for parent in PurePosixPath(name).parents if parent != PurePosixPath(".")}
    seen_members = set()
    seen_directories = set()
    total = 0
    for where, folders, files in os.walk(root, followlinks=False):
        directory = Path(where)
        for folder in folders:
            path = directory / folder
            relative = path.relative_to(root).as_posix()
            require(relative in expected_directories and not path.is_symlink() and path.is_dir(),
                    "w5_publisher_capsule_directory")
            seen_directories.add(relative)
        for name in files:
            path = directory / name
            relative = path.relative_to(root).as_posix()
            require(relative in members, "w5_publisher_capsule_member")
            data = read(path, min(MEMBER_LIMIT, CAPSULE_LIMIT - total))
            require(sha256(data).hexdigest() == members[relative], "w5_publisher_capsule_digest")
            total += len(data)
            seen_members.add(relative)
    require(seen_members == set(members) and seen_directories == expected_directories, "w5_publisher_capsule_census")


def import_publisher(root):
    sys.path[:0] = [str(root / name) for name in ("tools", "installed", "support")]
    import w5_native_qualification_publisher_entry

    return w5_native_qualification_publisher_entry


def main():
    require(sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize and len(sys.argv) == 8,
            "w5_publisher_capsule_process")
    root, manifest = map(Path, sys.argv[1:3])
    require(all(os.statvfs(path).f_flag & os.ST_RDONLY for path in (root, manifest)), "w5_publisher_capsule_mount")
    verify_publisher_source(root, manifest, sys.argv[3])
    sys.argv = [str(root / ENTRY), *sys.argv[4:]]
    import_publisher(root).main()


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError):
        sys.stderr.write("w5_generated_publisher_refused\n")
        raise SystemExit(2) from None
