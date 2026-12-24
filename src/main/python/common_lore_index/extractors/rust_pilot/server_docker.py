"""Use an isolated Docker client configuration and one local Unix socket."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import grp
import os
import platform
from pathlib import Path
import stat
from tempfile import TemporaryDirectory

from common_lore_index.extractors.rust_pilot.bounded_exec import ExecResult, run_bounded
from common_lore_index.extractors.rust_pilot.docker_boundary import (
    SETTLEMENT_BUDGET,
    DockerBoundary,
    DockerRefused,
    _single,
)
from common_lore_index.extractors.rust_pilot.server_guest import rust_server_guest


def _trusted_owner(metadata: os.stat_result) -> bool:
    return metadata.st_uid in {0, os.geteuid()}


def _trusted_group_directory(path: Path, metadata: os.stat_result) -> bool:
    # The native macOS application and runtime roots are managed by
    # root and the system's administrator groups.
    if platform.system() != "Darwin" or metadata.st_uid != 0:
        return False
    group = grp.getgrgid(metadata.st_gid).gr_name
    return group in {"admin", "wheel"} or (
        group == "daemon" and path.resolve() == Path("/private/var/run")
    )


def _require_trusted_ancestors(path: Path) -> None:
    for parent in path.parents:
        metadata = parent.lstat()
        if not _trusted_owner(metadata):
            raise OSError
        if stat.S_ISLNK(metadata.st_mode):
            continue
        if not stat.S_ISDIR(metadata.st_mode):
            raise OSError
        if metadata.st_mode & stat.S_ISVTX:
            continue
        if metadata.st_mode & 0o002:
            raise OSError
        if metadata.st_mode & 0o020 and not _trusted_group_directory(parent, metadata):
            raise OSError


def _trusted_path(requested: Path) -> Path:
    if not requested.is_absolute() or not _trusted_owner(requested.lstat()):
        raise OSError
    path = requested.resolve(strict=True)
    _require_trusted_ancestors(requested)
    _require_trusted_ancestors(path)
    return path


@dataclass(frozen=True, slots=True)
class LocalDockerSocket:
    path: Path

    def validated_path(self) -> Path:
        try:
            path = _trusted_path(self.path)
            metadata = path.lstat()
            if (
                any(ord(char) < 32 or char in "?#%:" or ord(char) == 127 for char in str(path))
                or not _trusted_owner(metadata)
                or not stat.S_ISSOCK(metadata.st_mode)
                or metadata.st_mode & 0o002
            ):
                raise OSError
        except (OSError, RuntimeError, KeyError):
            raise DockerRefused("local_docker_socket_required") from None
        return path


def server_docker_boundary(
    docker_cli: str, socket: LocalDockerSocket, sdk_image_id: str, platform: str,
) -> tuple[DockerBoundary, str]:
    """Bind exact vectors to a trusted executable and a local endpoint."""
    if type(socket) is not LocalDockerSocket:
        raise DockerRefused("local_docker_socket_required")
    guest = rust_server_guest(platform)
    if sdk_image_id != guest.manifest_digest:
        raise DockerRefused("unadmitted_rust_server_guest")
    path = socket.validated_path()
    try:
        requested = Path(docker_cli)
        cli = _trusted_path(requested)
        metadata = cli.stat()
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid not in {0, os.geteuid()}
            or metadata.st_mode & 0o022
            or not os.access(cli, os.X_OK)
        ):
            raise OSError
    except (OSError, RuntimeError, KeyError):
        raise DockerRefused("trusted_docker_client_required") from None

    socket_identity = path.stat()

    def run(
        argv: Sequence[str], stdin: bytes, stdout_limit: int, deadline: float,
        on_deadline: Callable[[float], None] | None, /, *, hard_end: float | None = None,
    ) -> ExecResult:
        try:
            current = cli.stat()
            if (
                _trusted_path(requested) != cli
                or not os.path.samestat(current, metadata)
                or current.st_mode != metadata.st_mode
                or current.st_uid != metadata.st_uid
                or socket.validated_path() != path
                or not os.path.samestat(path.stat(), socket_identity)
            ):
                raise OSError
        except (OSError, RuntimeError, KeyError):
            raise DockerRefused("local_docker_endpoint_changed") from None
        with TemporaryDirectory(prefix="cloe-rust-docker-") as config_dir:
            command = [argv[0], "--config", config_dir, "--host", f"unix://{path}", *argv[1:]]
            return run_bounded(
                command, stdin=stdin, stdout_limit=stdout_limit, deadline=deadline,
                on_deadline=on_deadline, settle=SETTLEMENT_BUDGET, hard_end=hard_end,
                env={},
            )

    # Multicall clients select Docker from the validated invocation basename.
    boundary = DockerBoundary(str(requested), runner=run)
    inspected = boundary.run(["image", "inspect", guest.image_reference])
    if not inspected.clean:
        raise DockerRefused("image_unavailable")
    facts = _single(inspected.stdout)
    image_id = facts.get("Id")
    if (
        type(image_id) is not str
        or image_id not in {guest.manifest_digest, guest.config_digest}
        or f'{facts.get("Os")}/{facts.get("Architecture")}' != guest.platform
    ):
        raise DockerRefused("image_mismatch")
    return boundary, image_id
