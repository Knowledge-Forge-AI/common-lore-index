"""Bind the optional W6 runner intake to one read-only GitHub artifact."""

import argparse
from dataclasses import asdict
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import shutil
import stat
from tempfile import mkdtemp
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from rc010_w6_hosted_supply_intake import (
    DIGEST, ID, MAX_ARCHIVE_BYTES, REPOSITORY, ObservedArtifact, SupplyArtifact, stage_supply,
)

CONFIG = "CLOE_W6_SUPPLY_CONFIGURATION"
MAX_METADATA = 64 * 1024


def approved_config(raw: str, repository: str) -> SupplyArtifact:
    def unique(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError("duplicate authority key")
        return result

    if (len(raw) > 4096 or not REPOSITORY.fullmatch(repository)
            or any(segment in {".", ".."} for segment in repository.split("/"))):
        raise ValueError("invalid supply authority")
    approved = SupplyArtifact(**json.loads(raw, object_pairs_hook=unique))
    if (approved.repository != repository
            or not all(ID.fullmatch(value) for value in (approved.run_id, approved.artifact_id))
            or not all(DIGEST.fullmatch(value) for value in (
                approved.archive_sha256, approved.kit_sha256, approved.payload_sha256,
            ))):
        raise ValueError("invalid supply authority")
    return approved


def observation(approved: SupplyArtifact, metadata: dict, repository_id: str) -> ObservedArtifact:
    run = metadata["workflow_run"]
    if (not ID.fullmatch(repository_id) or type(run["repository_id"]) is not int
            or type(run["head_repository_id"]) is not int
            or run["repository_id"] != int(repository_id)
            or run["head_repository_id"] != int(repository_id)
            or type(metadata["id"]) is not int or type(run["id"]) is not int
            or type(metadata["size_in_bytes"]) is not int
            or not 0 < metadata["size_in_bytes"] <= MAX_ARCHIVE_BYTES
            or metadata["expired"] is not False
            or str(metadata["id"]) != approved.artifact_id
            or str(run["id"]) != approved.run_id
            or metadata["digest"] != f"sha256:{approved.archive_sha256}"):
        raise ValueError("artifact metadata differs from authority")
    return ObservedArtifact(approved.repository, str(run["id"]), str(metadata["id"]), metadata["digest"], False)


class RefuseRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_metadata(approved: SupplyArtifact, token: str) -> dict:
    if not token or not re.fullmatch(r"[A-Za-z0-9_.-]{1,4096}", token):
        raise ValueError("missing or malformed GitHub token")
    url = f"https://api.github.com/repos/{approved.repository}/actions/artifacts/{approved.artifact_id}"
    request = Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2026-03-10",
    })
    with build_opener(RefuseRedirect).open(request, timeout=15) as response:
        raw = response.read(MAX_METADATA + 1)
    if len(raw) > MAX_METADATA:
        raise ValueError("artifact metadata exceeds limit")
    return json.loads(raw)


def canonical_path(raw: str) -> Path:
    path = Path(raw)
    if ("\n" in raw or "\r" in raw or not path.is_absolute() or path.resolve(strict=True) != path):
        raise ValueError("noncanonical runner path")
    return path


def runner_temp_path(raw: str, workspace_raw: str) -> Path:
    runner_temp = canonical_path(raw)
    workspace = canonical_path(workspace_raw)
    if not runner_temp.is_dir() or not workspace.is_dir() or runner_temp.is_relative_to(workspace):
        raise ValueError("invalid runner temp")
    return runner_temp


def require_current_event(approved: SupplyArtifact) -> None:
    run_id = os.environ["GITHUB_RUN_ID"]
    if (os.environ["GITHUB_EVENT_NAME"] != "pull_request" or os.environ["GITHUB_RUN_ATTEMPT"] != "1"
            or not ID.fullmatch(run_id) or approved.run_id == run_id):
        raise ValueError("unsupported workflow event, attempt or source run")


def runner_directory(path: Path, runner_temp: Path) -> Path:
    if (canonical_path(str(path)).parent != runner_temp or not path.is_dir()
            or not path.name.startswith("cloe-w6-supply-")):
        raise ValueError("invalid runner supply directory")
    return path


def prepare(approved: SupplyArtifact, runner_temp: Path) -> None:
    require_current_event(approved)
    output_path = canonical_path(os.environ["GITHUB_OUTPUT"])
    if not output_path.is_relative_to(runner_temp) or not output_path.is_file():
        raise ValueError("invalid GitHub output path")
    with os.fdopen(os.open(output_path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK), "wb") as output:
        if not stat.S_ISREG(os.fstat(output.fileno()).st_mode):
            raise ValueError("invalid GitHub output file")
        observed = observation(approved, fetch_metadata(approved, os.environ["GH_TOKEN"]),
                               os.environ["GITHUB_REPOSITORY_ID"])
        path = Path(mkdtemp(prefix="cloe-w6-supply-", dir=runner_temp))
        try:
            (path / "download").mkdir(mode=0o700)
            state = os.open(path / "observed.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(state, "wb") as handle:
                handle.write(observed_bytes(observed))
            output.write(f"run-id={approved.run_id}\nartifact-id={approved.artifact_id}\nroot={path}\n".encode())
            output.flush()
        except (OSError, ValueError):
            shutil.rmtree(path)
            raise


def observed_bytes(observed: ObservedArtifact) -> bytes:
    return json.dumps(asdict(observed), sort_keys=True, separators=(",", ":")).encode()


def read_observation(path: Path) -> ObservedArtifact:
    canonical_path(str(path))
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as state:
        info = os.fstat(state.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError("invalid artifact observation file")
        raw = state.read(4097)
    if not 0 < len(raw) <= 4096:
        raise ValueError("invalid artifact observation size")
    observed = ObservedArtifact(**json.loads(raw))
    if observed_bytes(observed) != raw:
        raise ValueError("noncanonical artifact observation")
    return observed


def stage(approved: SupplyArtifact, runner_temp: Path, path: Path) -> None:
    require_current_event(approved)
    root = runner_directory(path, runner_temp)
    download = canonical_path(str(root / "download"))
    if not download.is_dir():
        raise ValueError("invalid artifact download directory")
    candidates = list(download.iterdir())
    if len(candidates) != 1:
        raise ValueError("expected exactly one raw archive")
    observed = read_observation(root / "observed.json")
    stage_supply(approved, observed, candidates[0], root / "verified")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="operation", required=True)
    subcommands.add_parser("prepare")
    subcommands.add_parser("stage").add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        approved = approved_config(os.environ[CONFIG], os.environ["GITHUB_REPOSITORY"])
        runner_temp = runner_temp_path(os.environ["RUNNER_TEMP"], os.environ["GITHUB_WORKSPACE"])
        if args.operation == "prepare":
            prepare(approved, runner_temp)
        else:
            stage(approved, runner_temp, args.root)
    except (HTTPException, KeyError, OSError, TypeError, ValueError, URLError):
        raise SystemExit("W6 hosted artifact admission refused") from None


if __name__ == "__main__":
    main()
