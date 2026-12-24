"""Acquire and verify every W8 native AMD64 kit input from the exact candidate and public pins.

Nothing here reads a private path. Candidate bytes come from ``git archive`` of the
checked-out commit, the v0.0.5 preview from its pinned Git commit and package
input census, the locked wheels from the repository's hash locks and the
psycopg-c sdist from the exact URL, size and digest the canonical SDK recipe
already pins.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
from typing import Any, Callable, Mapping, Sequence
import urllib.request

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ci.psycopg_bootstrap import lock_entry
from installed_experience_pins import (
    CANDIDATE_INPUT_FILES, CANDIDATE_INPUT_TREES, MESSAGE_SHA256, PREVIEW005_PACKAGE_INPUTS,
    PREVIEW005_SOURCE_COMMIT, RELEASED_CLOE_INPUT_PATHS,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
BUILD_LOCK = "tools/ci/psycopg_build.lock"
PROJECT_LOCK = "tools/ci/project_dependencies.lock"
SDK_DOCKERFILE = "tools/test_sandbox/Dockerfile"
SERVER_FIXTURE = "tools/ci/w8_server_public_fixture.json"
LOCAL_FIXTURE_ROOT = "src/test/fixtures/installed_experience/tiny-v1"
LOCAL_FIXTURE_FILES = ("code/tinypkg/__init__.py", "code/tinypkg/ledger.py", "docs/guide.md", "messages/ledger.eml")
KIT_SOURCE_PATHS = ("tools/w8_native_kit", SERVER_FIXTURE, "src/main/go", LOCAL_FIXTURE_ROOT)
# The canonical SDK recipe pins this opaque sdist (tools/test_sandbox/Dockerfile); a unit test binds both.
PSYCOPG_C_URL = ("https://files.pythonhosted.org/packages/58/53/"
                 "bf15aa48cd6f0ad0039b9f48681d2e76e8564d413af47b13fab50dd03555/psycopg_c-3.3.6.tar.gz")
PSYCOPG_C_SIZE = 698245
PSYCOPG_C_SHA256 = "29c568426ad61c1b702c7d73505c43ca2c9fc5d97a8431d8d9049e731e319ff8"
LOCKED_WHEELS = {
    "packaging": BUILD_LOCK, "setuptools": BUILD_LOCK, "wheel": BUILD_LOCK,
    "psycopg": PROJECT_LOCK, "typing-extensions": PROJECT_LOCK,
}
Runner = Callable[..., subprocess.CompletedProcess[Any]]


class KitInputError(RuntimeError):
    """An input is missing, drifted or was not acquired exactly as pinned."""


def require(condition: object, reason: str) -> None:
    if not condition:
        raise KitInputError(reason)


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def git(repo: Path, *args: str, timeout: float = 120) -> bytes:
    return subprocess.run(("git", "--no-replace-objects", "-C", str(repo), *args), check=True,
                          capture_output=True, timeout=timeout).stdout


def candidate_identity(repo: Path, env: Mapping[str, str], *, hosted: bool) -> dict[str, Any]:
    """Bind the clean checkout; in hosted mode it must equal the workflow's merge identity."""
    head = git(repo, "rev-parse", "HEAD").decode().strip()
    tree = git(repo, "rev-parse", "HEAD^{tree}").decode().strip()
    parents = git(repo, "show", "-s", "--format=%P", "HEAD").decode().split()
    require(not git(repo, "status", "--porcelain", "--untracked-files=normal").strip(), "dirty_checkout")
    if hosted:
        require(env.get("GITHUB_SHA") == head == env.get("CANDIDATE_SHA"), "candidate_sha_binding")
        require(env.get("CANDIDATE_TREE") == tree, "candidate_tree_binding")
        require(len(parents) == 2 and parents == [env.get("CANDIDATE_BASE_PARENT"),
                                                 env.get("CANDIDATE_HEAD_PARENT")], "candidate_parent_binding")
    epoch = int(git(repo, "show", "-s", "--format=%ct", "HEAD").decode().strip())
    return {"candidate": head, "tree": tree, "parents": parents, "source_date_epoch": epoch}


def archive(repo: Path, commit: str, paths: Sequence[str], destination: Path) -> list[str]:
    """Extract ``git archive`` of exact paths; only regular files and directories are accepted."""
    raw = git(repo, "archive", "--format=tar", commit, "--", *paths, timeout=300)
    destination.mkdir(parents=True, exist_ok=False)
    names: list[str] = []
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as stream:
        for member in stream.getmembers():
            path = PurePosixPath(member.name)
            require(not path.is_absolute() and ".." not in path.parts, "archive_path")
            require(member.isfile() or member.isdir(), "archive_member_type")
            if member.isfile():
                names.append(path.as_posix())
        stream.extractall(destination, filter="data")
    return sorted(names)


def input_digest(root: Path, names: Sequence[str]) -> tuple[str, int]:
    """SHA-256 of canonical ``{path: sha256}``, the installed-candidate census rule."""
    inputs = {name: sha256((root / name).read_bytes()) for name in names}
    return sha256(json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()), len(inputs)


def candidate_input_names(names: Sequence[str]) -> list[str]:
    return sorted(name for name in names if name in CANDIDATE_INPUT_FILES or name.startswith(CANDIDATE_INPUT_TREES))


def candidate_source(repo: Path, commit: str, destination: Path) -> dict[str, Any]:
    trees = tuple(tree.rstrip("/") for tree in CANDIDATE_INPUT_TREES)
    names = candidate_input_names(archive(repo, commit, (*CANDIDATE_INPUT_FILES, *trees), destination))
    digest, count = input_digest(destination, names)
    return {"root": destination, "input_sha256": digest, "input_count": count}


def preview_source(repo: Path, destination: Path) -> dict[str, Any]:
    names = archive(repo, PREVIEW005_SOURCE_COMMIT, RELEASED_CLOE_INPUT_PATHS, destination)
    digest, count = input_digest(destination, names)
    require((digest, count) == PREVIEW005_PACKAGE_INPUTS, "preview_package_inputs")
    epoch = int(git(repo, "show", "-s", "--format=%ct", PREVIEW005_SOURCE_COMMIT).decode().strip())
    return {"root": destination, "commit": PREVIEW005_SOURCE_COMMIT, "input_sha256": digest,
            "input_count": count, "source_date_epoch": epoch}


def locked_requirement(repo: Path, name: str) -> tuple[str, str, frozenset[str]]:
    entry = lock_entry((repo / LOCKED_WHEELS.get(name, PROJECT_LOCK)).read_text(encoding="utf-8"), name)
    head = entry.split()[0]
    version = head.split("==", 1)[1]
    hashes = frozenset(part.split(":", 1)[1] for part in entry.split() if part.startswith("--hash=sha256:"))
    require(head == f"{name}=={version}" and hashes, f"lock_entry:{name}")
    return entry, version, hashes


def wheel_filename(name: str, version: str) -> str:
    return f"{name.replace('-', '_')}-{version}-py3-none-any.whl"


def download_locked(repo: Path, python: str, destination: Path, run: Runner = subprocess.run) -> dict[str, Any]:
    """Download the five locked pure wheels by hash; each file must be a lock-listed digest."""
    destination.mkdir(parents=True, exist_ok=False)
    entries = {name: locked_requirement(repo, name) for name in LOCKED_WHEELS}
    requirements = destination.parent / "w8-locked-wheels.txt"
    requirements.write_text("".join(entry for entry, _, _ in entries.values()), encoding="utf-8")
    completed = run([python, "-m", "pip", "download", "--no-deps", "--only-binary", ":all:", "--require-hashes",
                     "--no-cache-dir", "--disable-pip-version-check", "--dest", str(destination),
                     "--requirement", str(requirements)], check=False, capture_output=True, text=True, timeout=600)
    require(completed.returncode == 0, "locked_wheel_download")
    expected = {wheel_filename(name, version): (name, version, hashes) for name, (_, version, hashes) in entries.items()}
    require({path.name for path in destination.iterdir()} == set(expected), "locked_wheel_census")
    result = {}
    for filename, (name, version, hashes) in sorted(expected.items()):
        path = destination / filename
        require(path.is_file() and not path.is_symlink(), f"locked_wheel_file:{name}")
        digest = sha256(path.read_bytes())
        require(digest in hashes, f"locked_wheel_digest:{name}")
        result[name] = {"file": filename, "version": version, "sha256": digest, "lock": LOCKED_WHEELS[name]}
    return result


def fetch_psycopg_c(repo: Path, destination: Path,
                    opener: Callable[..., Any] = urllib.request.urlopen) -> dict[str, Any]:
    """Fetch the opaque psycopg-c sdist; it is never built or evaluated here."""
    _, version, hashes = locked_requirement(repo, "psycopg-c")
    require(version == "3.3.6" and PSYCOPG_C_SHA256 in hashes, "psycopg_c_lock")
    with opener(PSYCOPG_C_URL, timeout=120) as response:
        data = response.read(PSYCOPG_C_SIZE + 1)
    require(len(data) == PSYCOPG_C_SIZE and sha256(data) == PSYCOPG_C_SHA256, "psycopg_c_digest")
    target = destination / PSYCOPG_C_URL.rsplit("/", 1)[1]
    with open(target, "xb") as stream:
        stream.write(data)
    return {"file": target.name, "url": PSYCOPG_C_URL, "bytes": PSYCOPG_C_SIZE, "sha256": PSYCOPG_C_SHA256}


def server_fixture(repo: Path, census_raw: bytes) -> dict[str, bytes]:
    """Replay both 39-file generations from public Git objects and their committed census."""
    census = json.loads(census_raw)
    release = census["sources"]["release_tag"]
    require(release == PREVIEW005_SOURCE_COMMIT, "server_fixture_release")
    overrides = census["sources"]["generation_overrides"]
    files: dict[str, bytes] = {}
    for generation, row in sorted(census["generation_receipts"].items()):
        require(row["files"] == len(row["members"]) == 39, "server_fixture_count")
        total = 0
        for member in row["members"]:
            parts = PurePosixPath(member["path"]).parts
            require(parts[0] == generation and len(parts) > 2 and ".." not in parts, "server_fixture_path")
            relative = PurePosixPath(*parts[2:]).as_posix()
            commit = overrides.get(generation, {}).get(relative, release)
            raw = git(repo, "show", f"{commit}:{relative}")
            require(sha256(raw) == member["sha256"] and len(raw) == member["bytes"], "server_fixture_digest")
            files[f"fixture/{member['path']}"] = raw
            total += len(raw)
        require(total == row["bytes"], "server_fixture_bytes")
    return files


def local_fixture(source: Path) -> dict[str, bytes]:
    root = source / LOCAL_FIXTURE_ROOT
    files = {f"inputs/fixture/{name}": (root / name).read_bytes() for name in LOCAL_FIXTURE_FILES}
    require(sha256(files["inputs/fixture/messages/ledger.eml"]) == MESSAGE_SHA256, "local_fixture_message")
    require(sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
            == sorted(LOCAL_FIXTURE_FILES), "local_fixture_census")
    return files


def sdk_pins_psycopg_c(repo: Path) -> bool:
    text = (repo / SDK_DOCKERFILE).read_text(encoding="utf-8")
    return PSYCOPG_C_URL in text and f"len(data) == {PSYCOPG_C_SIZE}" in text and PSYCOPG_C_SHA256 in text


def environment(**extra: str) -> dict[str, str]:
    keep = {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "TMPDIR") if key in os.environ}
    return keep | {"PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_NO_INPUT": "1", "PYTHONNOUSERSITE": "1"} | extra
