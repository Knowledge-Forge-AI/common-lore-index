"""Prove the host custody primitives and loaded-source provenance of the in-tree qualification host.

Split from w5_native_qualification_attempt.unit.test.py with the code it owns (``w5_native_qualification_host_custody``);
the attempt module re-exports every name unchanged.
"""

import importlib.util
from pathlib import Path
import subprocess
from types import ModuleType

import pytest

import w5_native_qualification_attempt as attempt_module
import w5_native_qualification_host_custody as custody
from w5_native_qualification_host_custody import git, git_blob_id, head_blobs, sha, verify_loaded_sources

REEXPORTED = ("HOST_CLOSURE", "HOST_CLOSURE_FIELDS", "HOST_CLOSURE_SCHEMA", "LOADED_SOURCE_ROOTS", "enc", "git",
              "git_blob_id", "head_blobs", "load", "parse_host_closure", "read_host_closure", "require_host", "sha",
              "verify_loaded_sources")


def test_the_attempt_module_re_exports_the_custody_primitives_unchanged() -> None:
    assert all(getattr(attempt_module, name) is getattr(custody, name) for name in REEXPORTED)
    with pytest.raises(ValueError, match="^matched_input:w5_qualification_host_example$"):
        custody.require_host(False, "example")


def _repository(path: Path, files: dict[str, bytes]) -> Path:
    path.mkdir(parents=True)
    for name, raw in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_bytes(raw)
    for command in (("init", "-q"), ("add", "-A"),
                    ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "init")):
        subprocess.run(["git", *command], cwd=path, check=True, capture_output=True)
    return path.resolve()



def test_head_blobs_are_git_object_identities(tmp_path: Path) -> None:
    repo = _repository(tmp_path / "repo", {"tools/a.py": b"A = 1\n", "docs/b.md": b"b"})
    blobs = head_blobs(repo)
    assert blobs == {"tools/a.py": git_blob_id(b"A = 1\n")}
    assert git(repo, "hash-object", "tools/a.py").decode().strip() == git_blob_id(b"A = 1\n")


def _module(name: str, path: Path) -> ModuleType:
    module = ModuleType(name)
    module.__file__ = str(path)
    return module


@pytest.fixture
def loaded(tmp_path: Path):
    root = tmp_path.resolve()
    repo, prefix = root / "repo", root / "prefix"
    (repo / "tools").mkdir(parents=True)
    (prefix / "lib").mkdir(parents=True)
    (repo / "tools/host.py").write_bytes(b"HOST = 1\n")
    (prefix / "lib/json.py").write_bytes(b"")
    modules = {"host": _module("host", repo / "tools/host.py"), "json": _module("json", prefix / "lib/json.py"),
               "sys": ModuleType("sys")}
    blobs = {"tools/host.py": git_blob_id(b"HOST = 1\n")}

    def verify(**changes):
        arguments = dict(modules=modules, dont_write_bytecode=True, blobs=blobs, prefixes={prefix},
                         pins={"tools/host.py": sha(b"HOST = 1\n")})
        return verify_loaded_sources(repo, **(arguments | changes))
    return repo, prefix, modules, verify


def test_loaded_sources_accept_head_repository_modules_and_interpreter_modules(loaded) -> None:
    *_, verify = loaded
    assert verify() == 1


def test_loaded_sources_refuse_drift_bytecode_foreign_origins_and_shadows(loaded) -> None:
    repo, prefix, modules, verify = loaded
    with pytest.raises(ValueError, match="w5_qualification_host_bytecode_writes"):
        verify(dont_write_bytecode=False)
    with pytest.raises(ValueError, match="w5_qualification_host_loaded_source_pins$"):
        verify(pins={})
    with pytest.raises(ValueError, match="loaded_source_unpinned:tools/host.py$"):
        verify(pins={"tools/other.py": sha(b"HOST = 1\n")})
    with pytest.raises(ValueError, match="loaded_source_pin:tools/host.py$"):
        verify(pins={"tools/host.py": sha(b"HOST = 2\n")})
    with pytest.raises(ValueError, match="loaded_source_head:tools/host.py"):
        verify(blobs={"tools/host.py": git_blob_id(b"HOST = 2\n")})
    with pytest.raises(ValueError, match="loaded_source_head:tools/host.py"):
        verify(blobs={})
    cache = Path(importlib.util.cache_from_source(str(repo / "tools/host.py")))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(b"")
    with pytest.raises(ValueError, match="loaded_source_bytecode:tools/host.py"):
        verify()
    cache.unlink()
    foreign = repo.parent / "scratch/tools/retrieval_files.py"
    foreign.parent.mkdir(parents=True)
    foreign.write_bytes(b"")
    with pytest.raises(ValueError, match="loaded_source_origin:retrieval_files"):
        verify(modules=modules | {"retrieval_files": _module("retrieval_files", foreign)})
    (repo / "src/test/unit").mkdir(parents=True)
    (repo / "src/test/unit/owner.py").write_bytes(b"")
    with pytest.raises(ValueError, match="loaded_source_origin:owner"):
        verify(modules=modules | {"owner": _module("owner", repo / "src/test/unit/owner.py")})
    (prefix / "lib/host.py").write_bytes(b"")
    with pytest.raises(ValueError, match="loaded_source_shadow:host"):
        verify(modules={"host": _module("host", prefix / "lib/host.py")})
    with pytest.raises(ValueError, match="loaded_source_empty"):
        verify(modules={"json": modules["json"]})


def test_loaded_sources_refuse_a_non_canonical_module_path(loaded) -> None:
    repo, _prefix, modules, verify = loaded
    alias = repo.parent / "alias"
    alias.symlink_to(repo)
    with pytest.raises(ValueError, match="loaded_source_path:host"):
        verify(modules=modules | {"host": _module("host", alias / "tools/host.py")})
