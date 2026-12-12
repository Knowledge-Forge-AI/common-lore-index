"""Unit tests for the deterministic W8 native AMD64 Local and Server kit builders."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[6]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ci import w8_native_kit_inputs as inputs
from ci import w8_native_kits as kits
from ci.w8_native_kit_inputs import KitInputError
from common_lore_index_test_support.installed_candidate import input_digest as candidate_digest
from common_lore_index_test_support.installed_candidate import input_names
from installed_experience_pins import PREVIEW005_SOURCE_COMMIT


def _has_commit(commit: str) -> bool:
    probe = subprocess.run(("git", "-C", str(REPO_ROOT), "cat-file", "-e", f"{commit}^{{commit}}"),
                           capture_output=True, check=False)
    return probe.returncode == 0


def _members() -> dict[str, tuple[bytes, int]]:
    return {"worker.py": (b"print('w')\n", 0o644), "inputs/b.bin": (b"\x00" * 9, 0o644),
            "helpers/x86_64/tool": (b"\x7fELF", 0o755)}


def _git(root: Path, *args: str) -> str:
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
           "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    return subprocess.run(("git", "-C", str(root), *args), check=True, capture_output=True, text=True,
                          env=env).stdout.strip()


def test_tar_gz_is_byte_deterministic_sorted_and_owner_free() -> None:
    members = _members()
    first = kits.tar_gz(members)
    assert first == kits.tar_gz(dict(reversed(list(members.items()))))
    assert gzip.decompress(first)  # gzip header carries mtime 0 and no file name
    assert first[4:8] == b"\x00\x00\x00\x00"
    with tarfile.open(fileobj=io.BytesIO(first), mode="r:gz") as stream:
        entries = stream.getmembers()
    assert [entry.name for entry in entries] == sorted(members)
    assert all(entry.isfile() and entry.mtime == 0 and entry.uid == entry.gid == 0 and entry.uname == ""
               for entry in entries)
    assert {entry.name: entry.mode for entry in entries} == {name: mode for name, (_, mode) in members.items()}


@pytest.mark.parametrize("name, mode, reason", [
    ("/abs", 0o644, "kit_path"), ("a/../b", 0o644, "kit_path"), ("a//b", 0o644, "kit_path"),
    ("a", 0o600, "kit_mode"), ("a", 0o4755, "kit_mode"),
])
def test_tar_gz_refuses_unsafe_paths_and_modes(name: str, mode: int, reason: str) -> None:
    with pytest.raises(KitInputError, match=reason):
        kits.tar_gz({name: (b"x", mode)})


def test_extract_kit_verifies_manifest_and_leaves_a_tree_readable_by_nobody(tmp_path: Path) -> None:
    members = kits.with_manifest(_members(), {"schema": "test"})
    archive = tmp_path / "kit.tar.gz"
    archive.write_bytes(kits.tar_gz(members))
    manifest = kits.extract_kit(archive, tmp_path / "kit")
    assert manifest["schema"] == "test"
    assert manifest["members"]["inputs/b.bin"] == {"sha256": hashlib.sha256(b"\x00" * 9).hexdigest(),
                                                   "size": 9, "mode": 0o644}
    assert (tmp_path / "kit/helpers/x86_64/tool").stat().st_mode & 0o777 == 0o755
    assert (tmp_path / "kit/worker.py").stat().st_mode & 0o777 == 0o644
    assert all(path.stat().st_mode & 0o777 == 0o755 for path in (tmp_path / "kit").rglob("*") if path.is_dir())
    assert (tmp_path / "kit").stat().st_mode & 0o777 == 0o755


def _raw_tar(entries: list[tuple[tarfile.TarInfo, bytes]]) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as stream:
        for info, data in entries:
            stream.addfile(info, io.BytesIO(data) if info.isfile() else None)
    return output.getvalue()


def _file(name: str, data: bytes) -> tuple[tarfile.TarInfo, bytes]:
    info = tarfile.TarInfo(name)
    info.size, info.mode = len(data), 0o644
    return info, data


def test_extract_kit_refuses_extra_members_symlinks_and_digest_drift(tmp_path: Path) -> None:
    manifest = json.dumps({"members": {"a": {"sha256": hashlib.sha256(b"a").hexdigest(), "size": 1,
                                             "mode": 0o644}}}).encode()
    link = tarfile.TarInfo("b")
    link.type, link.linkname = tarfile.SYMTYPE, "a"
    cases = {
        "kit_member_census": [_file("manifest.json", manifest), _file("a", b"a"), _file("extra", b"x")],
        "kit_member_type": [_file("manifest.json", manifest), _file("a", b"a"), (link, b"")],
        "kit_member_digest:a": [_file("manifest.json", manifest), _file("a", b"z")],
    }
    for index, (reason, entries) in enumerate(cases.items()):
        archive = tmp_path / f"bad-{index}.tar.gz"
        archive.write_bytes(_raw_tar(entries))
        with pytest.raises(KitInputError, match=reason):
            kits.extract_kit(archive, tmp_path / f"out-{index}")


def test_candidate_census_and_digest_match_the_installed_candidate_rule(tmp_path: Path) -> None:
    listed = ["pyproject.toml", "README.md", "src/main/python/common_lore_index/__init__.py", "docs/x.md",
              "src/main/resources/rdbms/changelog.yaml", "tools/run_tests.py"]
    assert inputs.candidate_input_names(listed) == input_names(listed)
    for name in listed:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(name, encoding="utf-8")
    names = input_names(listed)
    assert inputs.input_digest(tmp_path, names) == candidate_digest(tmp_path, names)


def test_psycopg_c_pin_is_the_canonical_sdk_recipe_pin_and_the_project_lock_hash() -> None:
    assert inputs.sdk_pins_psycopg_c(REPO_ROOT)
    _, version, hashes = inputs.locked_requirement(REPO_ROOT, "psycopg-c")
    assert version == "3.3.6" and inputs.PSYCOPG_C_SHA256 in hashes
    entry, version, hashes = inputs.locked_requirement(REPO_ROOT, "typing-extensions")
    assert version == "4.16.0" and entry.startswith("typing-extensions==4.16.0 ")
    assert {name: inputs.locked_requirement(REPO_ROOT, name)[1] for name in ("packaging", "setuptools", "wheel")} \
        == {"packaging": "26.3", "setuptools": "83.0.0", "wheel": "0.48.0"}


class _Response(io.BytesIO):
    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def test_psycopg_c_fetch_refuses_wrong_or_oversized_bytes(tmp_path: Path) -> None:
    for data in (b"x" * inputs.PSYCOPG_C_SIZE, b"x" * (inputs.PSYCOPG_C_SIZE + 5)):
        with pytest.raises(KitInputError, match="psycopg_c_digest"):
            inputs.fetch_psycopg_c(REPO_ROOT, tmp_path, opener=lambda *_a, data=data, **_k: _Response(data))
    assert list(tmp_path.iterdir()) == []


def test_locked_download_admits_only_the_exact_lock_listed_files(tmp_path: Path, monkeypatch: Any) -> None:
    payloads = {name: f"{name}-bytes".encode() for name in inputs.LOCKED_WHEELS}
    fake = {name: (f"{name}==1.0", "1.0", frozenset({hashlib.sha256(data).hexdigest()}))
            for name, data in payloads.items()}
    monkeypatch.setattr(inputs, "locked_requirement", lambda _repo, name: fake[name])

    def runner(extra: dict[str, bytes]) -> Any:
        def run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            dest = Path(args[args.index("--dest") + 1])
            for name, data in payloads.items():
                (dest / inputs.wheel_filename(name, "1.0")).write_bytes(data)
            for name, data in extra.items():
                (dest / name).write_bytes(data)
            return subprocess.CompletedProcess(args, 0, "", "")
        return run

    record = inputs.download_locked(REPO_ROOT, "python3", tmp_path / "ok", run=runner({}))
    assert record["typing-extensions"]["file"] == "typing_extensions-1.0-py3-none-any.whl"
    with pytest.raises(KitInputError, match="locked_wheel_census"):
        inputs.download_locked(REPO_ROOT, "python3", tmp_path / "extra", run=runner({"evil-1.0.whl": b"x"}))
    payloads["wheel"] = b"drifted"
    with pytest.raises(KitInputError, match="locked_wheel_digest:wheel"):
        inputs.download_locked(REPO_ROOT, "python3", tmp_path / "drift", run=runner({}))


def _fake_go(machine_bytes: bytes, settings: str) -> Any:
    def run(args: list[Any], **_: object) -> str:
        if args[1] == "build":
            Path(args[args.index("-o") + 1]).write_bytes(b"\x7fELF\x02\x01" + b"\x00" * 12 + machine_bytes + b"\x00")
            return ""
        if args[1:3] == ["version", "-m"]:
            return f"helper: go1.25\n\tbuild\t{settings}\n"
        return "go version go1.25 linux/amd64\n"
    return run


def test_go_helper_must_be_a_static_x86_64_elf(tmp_path: Path, monkeypatch: Any) -> None:
    good = "GOARCH=amd64\n\tbuild\tCGO_ENABLED=0"
    monkeypatch.setattr(kits, "_run", _fake_go((62).to_bytes(2, "little"), good))
    record = kits.build_go_helper("go", tmp_path, tmp_path / "out-ok")
    assert record["elf_machine"] == 62 and not (tmp_path / "go-work").exists()
    monkeypatch.setattr(kits, "_run", _fake_go((183).to_bytes(2, "little"), good))
    (tmp_path / "a").mkdir()
    with pytest.raises(KitInputError, match="go_helper_elf"):
        kits.build_go_helper("go", tmp_path, tmp_path / "a/out")
    monkeypatch.setattr(kits, "_run", _fake_go((62).to_bytes(2, "little"), "GOARCH=amd64\n\tbuild\tCGO_ENABLED=1"))
    (tmp_path / "b").mkdir()
    with pytest.raises(KitInputError, match="go_helper_settings"):
        kits.build_go_helper("go", tmp_path, tmp_path / "b/out")


def test_build_candidate_creates_and_uses_its_candidate_directory(tmp_path: Path, monkeypatch: Any) -> None:
    source = tmp_path / "source"
    source.mkdir()
    work = tmp_path / "work" / "candidate"
    (tmp_path / "work").mkdir()
    cwds: list[Path] = []

    def run(args: list[Any], *, cwd: Path, env: Any, timeout: float = 900) -> str:
        cwds.append(cwd)
        if "wheel" in args:
            output = Path(args[args.index("--wheel-dir") + 1])
            (output / kits.WHEEL).write_bytes(b"wheel")
        else:
            (Path(args[-1]) / "candidate.tar.gz").write_bytes(b"sdist")
        return ""

    monkeypatch.setattr(kits, "_run", run)
    monkeypatch.setattr(kits, "payload", lambda wheel: {"member": "a"})
    built = kits.build_candidate(tmp_path / "python", source, work, 1)
    assert work.is_dir()
    assert built["wheel"] == work / "rebuilt" / kits.WHEEL
    assert built["sdist"] == work / "sdist" / "candidate.tar.gz"
    assert cwds == [work, source, work]
    with pytest.raises(FileExistsError):
        kits.build_candidate(tmp_path / "python", source, work, 1)


def test_candidate_identity_binds_the_hosted_merge_and_refuses_dirty_or_unbound(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "a").write_text("a", encoding="utf-8")
    _git(repo, "add", "a")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "checkout", "-q", "-b", "topic")
    (repo / "b").write_text("b", encoding="utf-8")
    _git(repo, "add", "b")
    _git(repo, "commit", "-q", "-m", "topic")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge", "topic")
    head, tree = _git(repo, "rev-parse", "HEAD"), _git(repo, "rev-parse", "HEAD^{tree}")
    env = {"GITHUB_SHA": head, "CANDIDATE_SHA": head, "CANDIDATE_TREE": tree,
           "CANDIDATE_BASE_PARENT": _git(repo, "rev-parse", "HEAD^1"),
           "CANDIDATE_HEAD_PARENT": _git(repo, "rev-parse", "HEAD^2")}
    bound = inputs.candidate_identity(repo, env, hosted=True)
    assert bound["candidate"] == head and bound["tree"] == tree and len(bound["parents"]) == 2
    for key, reason in (("CANDIDATE_TREE", "candidate_tree_binding"), ("GITHUB_SHA", "candidate_sha_binding"),
                        ("CANDIDATE_HEAD_PARENT", "candidate_parent_binding")):
        with pytest.raises(KitInputError, match=reason):
            inputs.candidate_identity(repo, env | {key: "0" * 40}, hosted=True)
    (repo / "untracked").write_text("x", encoding="utf-8")
    with pytest.raises(KitInputError, match="dirty_checkout"):
        inputs.candidate_identity(repo, env, hosted=True)


def test_local_fixture_is_the_committed_tiny_fixture_with_its_pinned_message() -> None:
    files = inputs.local_fixture(REPO_ROOT)
    assert sorted(files) == sorted(f"inputs/fixture/{name}" for name in inputs.LOCAL_FIXTURE_FILES)


def test_local_fixture_config_template_is_the_generated_multi_graph_home() -> None:
    from common_lore_index_test_support.sqlite_local_fixtures import multi_graph_toml, sqlite_home_toml

    root = Path("/tmp/minimum/material")
    expected = sqlite_home_toml(multi_graph_toml("tiny", [(alias, root / alias)
                                                          for alias in ("code", "docs", "messages")]))
    assert (REPO_ROOT / "tools/w8_native_kit/local/repomap.cloe.toml").read_text(encoding="utf-8") == expected


def test_kit_layout_packages_every_server_harness_module() -> None:
    package = REPO_ROOT / "tools" / kits.HARNESS_PACKAGE
    assert sorted(path.name for path in package.glob("*.py") if path.name != "__init__.py") \
        == sorted(kits.HARNESS_MODULES)
    assert (package / "measurement-criteria.json").is_file()
    assert kits.LOCAL_KIT != kits.SERVER_KIT and kits.ELF_MACHINE["x86_64"] == 62


@pytest.mark.skipif(not _has_commit(PREVIEW005_SOURCE_COMMIT), reason="preview commit absent from a shallow clone")
def test_server_fixture_census_replays_from_public_commits() -> None:
    census_raw = (REPO_ROOT / inputs.SERVER_FIXTURE).read_bytes()
    files = inputs.server_fixture(REPO_ROOT, census_raw)
    census = json.loads(census_raw)
    assert len(files) == 78
    assert sum(len(data) for name, data in files.items() if name.startswith("fixture/generation-1/")) == 409505
    assert sum(len(data) for name, data in files.items() if name.startswith("fixture/generation-2/")) == 409520
    drifted = json.loads(census_raw)
    drifted["generation_receipts"]["generation-2"]["members"][0]["sha256"] = "0" * 64
    with pytest.raises(KitInputError, match="server_fixture_digest"):
        inputs.server_fixture(REPO_ROOT, json.dumps(drifted).encode())
    assert census["sources"]["release_tag"] == PREVIEW005_SOURCE_COMMIT


@pytest.mark.skipif(not _has_commit(PREVIEW005_SOURCE_COMMIT), reason="preview commit absent from a shallow clone")
def test_preview_source_is_the_pinned_package_census_and_refuses_drift(tmp_path: Path, monkeypatch: Any) -> None:
    record = inputs.preview_source(REPO_ROOT, tmp_path / "ok")
    assert (record["input_sha256"], record["input_count"]) == inputs.PREVIEW005_PACKAGE_INPUTS
    assert record["commit"] == PREVIEW005_SOURCE_COMMIT and record["source_date_epoch"] > 0
    monkeypatch.setattr(inputs, "PREVIEW005_PACKAGE_INPUTS", ("0" * 64, 874))
    with pytest.raises(KitInputError, match="preview_package_inputs"):
        inputs.preview_source(REPO_ROOT, tmp_path / "drift")


@pytest.mark.parametrize("error", [KitInputError("preview_package_inputs"), KeyError("missing"),
                                   json.JSONDecodeError("bad", "{", 0)])
def test_every_build_failure_leaves_one_kits_refusal_receipt(tmp_path: Path, monkeypatch: Any,
                                                             error: Exception) -> None:
    def fail(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise error

    monkeypatch.setattr(kits, "build", fail)
    monkeypatch.setenv("CANDIDATE_SHA", "c" * 40)
    out = tmp_path / "evidence" / "kits"
    argv = ["build", "--repo-root", str(tmp_path), "--work-dir", str(tmp_path / "work"), "--out-dir", str(out)]
    assert kits.main(argv) == 2
    receipt = json.loads((tmp_path / "evidence" / "kits-receipt.json").read_text(encoding="utf-8"))
    assert receipt["stage"] == "kits" and receipt["status"] == "refused"
    assert receipt["identity"]["candidate"] == "c" * 40
    expected = "KitInputError: preview_package_inputs" if isinstance(error, KitInputError) else type(error).__name__
    assert receipt["reason"].startswith(expected)
    assert not out.exists()
