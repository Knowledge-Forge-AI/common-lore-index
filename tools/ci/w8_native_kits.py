#!/usr/bin/env python3
"""Build the W8 Local and Server proof kits deterministically from the exact checked-out candidate.

``build`` refuses a dirty checkout, builds the candidate wheel directly and again
from its sdist (their payloads must match; the sdist-rebuilt wheel is retained),
rebuilds the v0.0.5 preview from its pinned commit, cross-builds the x86-64 Go
helper offline, acquires the locked wheels and psycopg-c sdist by hash and
writes two sorted USTAR archives plus ``kit-inputs.json`` recording every digest.
Any failure leaves ``kits-receipt.json`` beside the output directory instead.
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
from typing import Any, Mapping, Sequence

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ci import w8_native_kit_inputs as inputs
from ci.w8_native_kit_inputs import KitInputError, canonical, require, sha256
from installed_experience_pins import CANDIDATE_WHEEL_PREFIX, RELEASED_CLOE_WHEEL_PREFIX
from rc010_w6_wheel_payload_identity import WHEEL, payload

SCHEMA = "cloe-w8-native-amd64-kit-inputs-v1"
LOCAL_KIT = "cloe-w8-linux-local-proof.tar.gz"
SERVER_KIT = "cloe-w8-linux-server-proof.tar.gz"
HARNESS_PACKAGE = "w8_native_kit/server"
HARNESS_MODULES = ("check.py", "measurements.py", "recovery.py", "run.py", "server_index.py",
                   "source_blind.py", "workflow.py")
ELF_MACHINE = {"x86_64": 62, "aarch64": 183}
GO_ARCH = {"x86_64": "amd64", "aarch64": "arm64"}
BOOTSTRAP = ("packaging", "psycopg", "setuptools", "typing-extensions", "wheel")
NATIVE_RUNTIME_OWNERS = ("tools/ci/psycopg_bootstrap.py", "tools/ci/psycopg_pg_config_custody.py",
                         "tools/ci/psycopg_build.lock", "tools/ci/project_dependencies.lock",
                         "tools/native_apt_prerequisites.py")
Members = dict[str, tuple[bytes, int]]


def tar_gz(members: Mapping[str, tuple[bytes, int]]) -> bytes:
    """Sorted USTAR, regular files only, fixed owner and times, gzip ``mtime=0``."""
    output = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as stream:
            for name, (data, mode) in sorted(members.items()):
                path = PurePosixPath(name)
                require(not path.is_absolute() and ".." not in path.parts and path.as_posix() == name, "kit_path")
                require(mode in (0o644, 0o755), "kit_mode")
                item = tarfile.TarInfo(name)
                item.size, item.mode, item.mtime = len(data), mode, 0
                item.uid = item.gid = 0
                item.uname = item.gname = ""
                stream.addfile(item, io.BytesIO(data))
    return output.getvalue()


def with_manifest(members: Members, header: Mapping[str, Any]) -> Members:
    rows = {name: {"sha256": sha256(data), "size": len(data), "mode": mode} for name, (data, mode) in members.items()}
    return members | {"manifest.json": (canonical(dict(header) | {"members": rows}), 0o644)}


def extract_kit(archive_path: Path, destination: Path) -> dict[str, Any]:
    """Verify an archive against its manifest before use and extract it traversable by UID 65534."""
    with tarfile.open(archive_path, mode="r:gz") as stream:
        entries = stream.getmembers()
        require(all(entry.isfile() for entry in entries), "kit_member_type")
        manifest_member = stream.extractfile("manifest.json")
        require(manifest_member is not None, "kit_manifest")
        assert manifest_member is not None
        manifest = json.loads(manifest_member.read())
        require({entry.name for entry in entries} == set(manifest["members"]) | {"manifest.json"}
                and len(entries) == len(manifest["members"]) + 1, "kit_member_census")
        destination.mkdir(mode=0o755)
        stream.extractall(destination, filter="data")
    for name, row in manifest["members"].items():
        path = destination / name
        require(path.is_file() and not path.is_symlink() and sha256(path.read_bytes()) == row["sha256"]
                and path.stat().st_size == row["size"], f"kit_member_digest:{name}")
        path.chmod(row["mode"])
    for directory in (destination, *(p for p in destination.rglob("*") if p.is_dir())):
        directory.chmod(0o755)
    (destination / "manifest.json").chmod(0o644)
    return dict(manifest)


def _run(args: Sequence[str | Path], *, cwd: Path, env: Mapping[str, str], timeout: float = 900) -> str:
    completed = subprocess.run([str(item) for item in args], cwd=cwd, env=dict(env), capture_output=True,
                               text=True, timeout=timeout, check=False)
    if completed.returncode:
        raise KitInputError(f"command failed: {Path(str(args[0])).name} {args[1:4]}: {completed.stderr[-1500:]}")
    return completed.stdout


def build_venv(repo: Path, python: str, work: Path, wheels: Path) -> Path:
    venv = work / "build-venv"
    _run([python, "-m", "venv", venv], cwd=work, env=inputs.environment())
    _run([venv / "bin/python", "-m", "pip", "install", "--no-index", "--no-deps", "--require-hashes",
          "--no-cache-dir", "--find-links", wheels, "--requirement", repo / inputs.BUILD_LOCK],
         cwd=work, env=inputs.environment())
    return venv / "bin/python"


def _one_wheel(directory: Path, prefix: str) -> Path:
    found = sorted(directory.glob("*.whl"))
    require(len(found) == 1 and found[0].name.startswith(prefix), "wheel_census")
    return found[0]


def _wheel(python: Path, source: Path, output: Path, epoch: int, prefix: str) -> Path:
    output.mkdir()
    _run([python, "-m", "pip", "wheel", "--no-index", "--no-deps", "--no-build-isolation", "--no-cache-dir",
          "--wheel-dir", output, source], cwd=output.parent,
         env=inputs.environment(SOURCE_DATE_EPOCH=str(epoch), PIP_NO_INDEX="1"))
    return _one_wheel(output, prefix)


def build_candidate(python: Path, source: Path, work: Path, epoch: int) -> dict[str, Any]:
    work.mkdir()
    direct = _wheel(python, source, work / "direct", epoch, CANDIDATE_WHEEL_PREFIX)
    sdists = work / "sdist"
    sdists.mkdir()
    _run([python, "-c", "import sys; from setuptools.build_meta import build_sdist; build_sdist(sys.argv[1])",
          sdists], cwd=source, env=inputs.environment(SOURCE_DATE_EPOCH=str(epoch)))
    sdist_files = sorted(sdists.iterdir())
    require(len(sdist_files) == 1 and sdist_files[0].name.endswith(".tar.gz"), "candidate_sdist_census")
    sdist = sdist_files[0]
    rebuilt = _wheel(python, sdist, work / "rebuilt", epoch, CANDIDATE_WHEEL_PREFIX)
    require(direct.name == rebuilt.name == WHEEL, "candidate_wheel_name")
    members = payload(rebuilt)
    require(payload(direct) == members, "candidate_direct_sdist_payload")
    return {"wheel": rebuilt, "sdist": sdist, "payload_sha256": sha256(canonical(members)),
            "direct_wheel_sha256": sha256(direct.read_bytes()), "sdist_sha256": sha256(sdist.read_bytes())}


def build_go_helper(go: str, source: Path, output: Path, machine: str = "x86_64") -> dict[str, Any]:
    work = output.parent / "go-work"
    for name in ("cache", "mod", "tmp"):
        (work / name).mkdir(parents=True)
    env = inputs.environment(GOOS="linux", GOARCH=GO_ARCH[machine], GOAMD64="v1", CGO_ENABLED="0",
                             GOTOOLCHAIN="local", GOENV="off", GOWORK="off", GOFLAGS="-mod=readonly",
                             GOPROXY="off", GOSUMDB="off", GOCACHE=str(work / "cache"),
                             GOMODCACHE=str(work / "mod"), GOTMPDIR=str(work / "tmp"))
    _run([go, "build", "-trimpath", "-buildvcs=false", "-o", output, "./cmd/cloe-go-extract"], cwd=source, env=env)
    data = output.read_bytes()
    require(data.startswith(b"\x7fELF\x02\x01") and int.from_bytes(data[18:20], "little") == ELF_MACHINE[machine],
            "go_helper_elf")
    details = _run([go, "version", "-m", output], cwd=source, env=env)
    require(f"GOARCH={GO_ARCH[machine]}" in details and "CGO_ENABLED=0" in details, "go_helper_settings")
    shutil.rmtree(work)
    return {"sha256": sha256(data), "bytes": len(data), "elf_machine": ELF_MACHINE[machine],
            "go_version": _run([go, "version"], cwd=source, env=env).strip(), "build_settings_sha256":
            sha256("\n".join(line for line in details.splitlines()[1:]).encode())}


def local_kit(head: Path, candidate: Mapping[str, Any], wheel: Path, preview: Path,
              locked: Mapping[str, Any], wheels: Path) -> Members:
    typing = locked["typing-extensions"]
    version = WHEEL.split("-")[1]
    prior_version = preview.name.split("-")[1]
    members: Members = {
        "worker.py": ((head / "tools/w8_native_kit/local/worker.py").read_bytes(), 0o644),
        "inputs/repomap.cloe.toml": ((head / "tools/w8_native_kit/local/repomap.cloe.toml").read_bytes(), 0o644),
        f"inputs/{wheel.name}": (wheel.read_bytes(), 0o644),
        f"inputs/{preview.name}": (preview.read_bytes(), 0o644),
        f"inputs/{typing['file']}": ((wheels / typing["file"]).read_bytes(), 0o644),
        "inputs/pins.json": (canonical({"common-lore-index": [version, wheel.name, sha256(wheel.read_bytes())],
                                        "typing-extensions": [typing["version"], typing["file"], typing["sha256"]]}),
                             0o644),
        "inputs/predecessor.json": (canonical([prior_version, preview.name, sha256(preview.read_bytes())]), 0o644),
        **{name: (data, 0o644) for name, data in inputs.local_fixture(head).items()},
    }
    require(prior_version != version, "preview_version_distinct")
    return with_manifest(members, {"schema": "cloe-w8-local-kit-v1", "candidate": candidate["candidate"],
                                   "candidate_tree": candidate["tree"],
                                   "predecessor": inputs.PREVIEW005_SOURCE_COMMIT,
                                   "invocation": "python3 -I -B /proof/worker.py /tmp/minimum /proof/inputs x86_64"})


def server_kit(repo: Path, head: Path, candidate: Mapping[str, Any], wheel: Path, helper: Path,
               locked: Mapping[str, Any], psycopg_c: Mapping[str, Any], artifacts: Path) -> Members:
    version = WHEEL.split("-")[1]
    wheel_sha = sha256(wheel.read_bytes())
    typing = locked["typing-extensions"]
    census_raw = (head / inputs.SERVER_FIXTURE).read_bytes()
    bootstrap = {locked[name]["file"]: (artifacts / locked[name]["file"]).read_bytes() for name in BOOTSTRAP}
    bootstrap[psycopg_c["file"]] = (artifacts / psycopg_c["file"]).read_bytes()
    index = {"candidate": candidate["candidate"], "native_only": "Linux x86_64 with verified native prerequisites",
             "packages": [{"name": "common-lore-index", "path": f"/version/{wheel.name}", "sha256": wheel_sha,
                           "version": version},
                          {"name": "typing-extensions", "path": f"/artifacts/{typing['file']}",
                           "sha256": typing["sha256"], "version": typing["version"]}],
             "public_upload": False, "server_bootstrap": "existing hash-locked dynamic Psycopg and system libpq route"}
    receipt = {"candidate": candidate["candidate"], "wheel": wheel.name, "wheel_sha256": wheel_sha,
               "public_fixture_sha256": sha256(census_raw),
               "helper_sha256_by_machine": {"x86_64": sha256(helper.read_bytes())},
               "bootstrap_inputs": {name: sha256(data) for name, data in sorted(bootstrap.items())}}
    package = head / "tools" / HARNESS_PACKAGE
    members: Members = {
        **{f"harness/{HARNESS_PACKAGE}/{name}": ((package / name).read_bytes(), 0o644) for name in HARNESS_MODULES},
        "harness/measurement-criteria.json": ((package / "measurement-criteria.json").read_bytes(), 0o644),
        "harness/public-fixture.json": (census_raw, 0o644),
        "harness/index-inputs.json": (canonical(index), 0o644),
        "harness/input_receipt.json": (canonical(receipt), 0o644),
        f"version/{wheel.name}": (wheel.read_bytes(), 0o644),
        **{f"artifacts/{name}": (data, 0o644) for name, data in bootstrap.items()},
        **{name: (data, 0o644) for name, data in inputs.server_fixture(repo, census_raw).items()},
        "helpers/x86_64/cloe-go-extract": (helper.read_bytes(), 0o755),
    }
    owners = {name: sha256(inputs.git(repo, "show", f"{candidate['candidate']}:{name}"))
              for name in NATIVE_RUNTIME_OWNERS}
    go_tree = inputs.git(repo, "rev-parse", f"{candidate['candidate']}:src/main/go").decode().strip()
    return with_manifest(members, {"schema": "cloe-w8-server-kit-v1", "candidate": candidate["candidate"],
                                   "candidate_tree": candidate["tree"], "wheel_sha256": wheel_sha,
                                   "native_runtime_owners": owners, "go_source_tree": go_tree,
                                   "entrypoint": "/usr/local/bin/python3.12 /harness/"
                                                 f"{HARNESS_PACKAGE}/run.py x86_64"})


def build(repo: Path, work: Path, out: Path, *, python: str, go: str, hosted: bool) -> dict[str, Any]:
    require(not work.exists() and not out.exists(), "fresh_directories")
    work.mkdir(parents=True)
    out.mkdir(parents=True)
    candidate = inputs.candidate_identity(repo, os.environ, hosted=hosted)
    require(inputs.sdk_pins_psycopg_c(repo), "sdk_psycopg_c_pin")
    head = work / "head"
    inputs.archive(repo, candidate["candidate"], inputs.KIT_SOURCE_PATHS, head)
    artifacts = work / "artifacts"
    locked = inputs.download_locked(repo, python, artifacts)
    psycopg_c = inputs.fetch_psycopg_c(repo, artifacts)
    builder = build_venv(repo, python, work, artifacts)
    source = inputs.candidate_source(repo, candidate["candidate"], work / "candidate-source")
    built = build_candidate(builder, source["root"], work / "candidate", candidate["source_date_epoch"])
    preview_src = inputs.preview_source(repo, work / "preview-source")
    (work / "preview").mkdir()
    preview = _wheel(builder, preview_src["root"], work / "preview" / "wheel", preview_src["source_date_epoch"],
                     RELEASED_CLOE_WHEEL_PREFIX)
    helper = work / "cloe-go-extract"
    go_record = build_go_helper(go, head / "src/main/go", helper)
    kits = {LOCAL_KIT: local_kit(head, candidate, built["wheel"], preview, locked, artifacts),
            SERVER_KIT: server_kit(repo, head, candidate, built["wheel"], helper, locked, psycopg_c, artifacts)}
    recorded = {}
    for name, members in kits.items():
        data = tar_gz(members)
        (out / name).write_bytes(data)
        recorded[name] = {"sha256": sha256(data), "bytes": len(data), "members": len(members),
                          "manifest_sha256": sha256(members["manifest.json"][0])}
    record = {"schema": SCHEMA, **{key: candidate[key] for key in ("candidate", "tree", "parents")},
              "candidate_source_date_epoch": candidate["source_date_epoch"],
              "candidate_inputs": {"sha256": source["input_sha256"], "count": source["input_count"]},
              "candidate_wheel": {"file": WHEEL, "sha256": sha256(built["wheel"].read_bytes()),
                                  "payload_sha256": built["payload_sha256"], "origin": "sdist-rebuilt",
                                  "direct_wheel_sha256": built["direct_wheel_sha256"],
                                  "sdist": built["sdist"].name, "sdist_sha256": built["sdist_sha256"]},
              "preview": {key: preview_src[key] for key in ("commit", "input_sha256", "input_count",
                                                            "source_date_epoch")}
              | {"wheel": preview.name, "wheel_sha256": sha256(preview.read_bytes())},
              "locked_wheels": locked, "psycopg_c": psycopg_c, "go_helper": go_record,
              "kits": recorded, "builder_python": _run([builder, "-c", "import sys; print(sys.version)"],
                                                       cwd=work, env=inputs.environment()).strip()}
    (out / "kit-inputs.json").write_bytes(canonical(record))
    return record


IDENTITY_ENV = {"candidate": "CANDIDATE_SHA", "tree": "CANDIDATE_TREE", "run_id": "GITHUB_RUN_ID",
                "run_attempt": "GITHUB_RUN_ATTEMPT"}


def refusal_receipt(out: Path, error: BaseException, env: Mapping[str, str]) -> Path:
    """Write the bounded kits refusal receipt beside ``out``; known refusals keep their message (tail)."""
    known = isinstance(error, (KitInputError, OSError, ValueError, subprocess.SubprocessError))
    reason = f"{type(error).__name__}: {str(error)[-2000:]}" if known else type(error).__name__
    out.parent.mkdir(parents=True, exist_ok=True)
    target = out.parent / "kits-receipt.json"
    receipt = {"stage": "kits", "status": "refused", "reason": reason,
               "identity": {name: env.get(key, "") for name, key in IDENTITY_ENV.items()}}
    with open(target, "x", encoding="utf-8") as stream:
        stream.write(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    return target


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("build")
    command.add_argument("--repo-root", type=Path, required=True)
    command.add_argument("--work-dir", type=Path, required=True)
    command.add_argument("--out-dir", type=Path, required=True)
    command.add_argument("--python", default=sys.executable)
    command.add_argument("--go", default="go")
    command.add_argument("--local-checkout", action="store_true", help="skip hosted merge-identity binding")
    args = parser.parse_args(argv)
    try:
        record = build(args.repo_root.resolve(), args.work_dir, args.out_dir, python=args.python, go=args.go,
                       hosted=not args.local_checkout)
    except Exception as error:  # every failure must leave one bounded refusal receipt
        refusal_receipt(args.out_dir, error, os.environ)
        print(f"w8 kit build refused: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    print(json.dumps(record["kits"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
