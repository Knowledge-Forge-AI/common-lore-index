"""Create and supervise roles with the exact frozen native container profiles."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
from secrets import token_hex

from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_native_role_inspection import (
    ROLE_MOUNTS, check_owned_role, check_role_backings, role_tmpfs,
)
from w5_native_role_lifecycle import RoleExit, run_owned_role


class RoleCreationUnverified(RuntimeError):
    """Carry the preassigned name when the engine outcome is unknown."""

    def __init__(self, name: str, role: str, phase: str) -> None:
        super().__init__("w5_host_creation_outcome_unverified")
        self.name = name
        self.role = role
        self.phase = phase


@dataclass(frozen=True, slots=True)
class HostRuntime:
    image: str
    phase: str
    uid: int
    gid: int
    database: str

    def validate(self) -> None:
        require_match(re.fullmatch(r"sha256:[0-9a-f]{64}", self.image) is not None
                      and re.fullmatch(r"[a-z0-9-]{1,70}", self.phase) is not None
                      and type(self.uid) is int and self.uid > 0 and type(self.gid) is int and self.gid > 0
                      and re.fullmatch(r"[0-9a-f]{64}", self.database) is not None, "w5_host_runtime")


def role_create_arguments(
    runtime: HostRuntime, role: str, command: tuple[str, ...], mounts: Mapping[str, Path],
) -> tuple[str, ...]:
    runtime.validate()
    require_match(role in ROLE_MOUNTS and command[:2] == ("-I", "-B"), "w5_host_role_command")
    readable, writable = ROLE_MOUNTS[role]
    require_match(set(mounts) == readable | writable, "w5_host_mount_census")
    require_match(all(not any(character in str(path) for character in (",", '"', "\n", "\r"))
                      for path in mounts.values()), "w5_host_mount_argument")
    arguments = [
        "--pull", "never", "--platform", "linux/arm64", "--read-only", "--cap-drop", "ALL", "--ipc", "none",
        "--security-opt", "no-new-privileges=true",
        "--env", "HOME=/nonexistent", "--user", f"{runtime.uid}:{runtime.gid}", "--workdir", "/",
        "--label", f"org.common-lore-index.phase={runtime.phase}",
        "--entrypoint", "/usr/local/bin/python3",
        "--network", "none" if role == "model" else "container:" + runtime.database,
    ]
    for target, options in role_tmpfs(role).items():
        arguments.extend(("--tmpfs", f"{target}:{options}"))
    for target, source in sorted(mounts.items()):
        recursion = "readonly,bind-recursive=readonly" if target in readable else "bind-recursive=disabled"
        arguments.extend(("--mount", f"type=bind,src={source},dst={target},bind-propagation=rprivate,{recursion}"))
    return (*arguments, runtime.image, *command)


def bind_host_role_launcher(
    runtime: HostRuntime, *, rank: Mapping[str, Path], grade: Mapping[str, Path], model: Mapping[str, Path],
    verify_database: Callable[[str], bool], create: Callable[[tuple[str, ...]], str],
    inspect: Callable, start: Callable, wait: Callable, stop: Callable, remove: Callable, census: Callable,
    observe_rank_failure: Callable[[RoleExit], None] | None = None,
):
    """Keep the initial tri-role owners fixed until the last role exits."""
    runtime.validate()
    mounts = {"rank": dict(rank), "grade": dict(grade), "model": dict(model)}
    frozen = check_role_backings(**mounts)
    require_match(len({backings["/source"].identity for backings in frozen.values()}) == len(mounts),
                  "w5_host_shared_role_source")

    def launch(
        role: str, command: tuple[str, ...], *, approved_command_sha256: str,
        interrupt: Callable[[str], bool] | None = None,
    ):
        require_match(sha256(canonical_bytes(command)).hexdigest() == digest_value(approved_command_sha256),
                      "w5_host_command_approval")
        require_match(role in mounts and check_role_backings(**mounts) == frozen, "w5_host_backing_drift")
        database = None if role == "model" else runtime.database
        if database is not None:
            require_match(verify_database(database) is True, "w5_host_database_owner")
        create_args = role_create_arguments(runtime, role, command, mounts[role])
        name = f"cloe-w5-{role}-{token_hex(16)}"
        try:
            identifier = create(("--name", name, *create_args))
            require_match(type(identifier) is str and re.fullmatch(r"[0-9a-f]{64}", identifier) is not None,
                          "w5_host_creation_identifier")
        except BaseException as error:
            candidate = RoleCreationUnverified(name, role, runtime.phase)
            if isinstance(error, Exception):
                raise candidate from error
            setattr(error, "w5_unverified_role", candidate)
            raise

        def inspect_created(selected):
            row = inspect(selected)
            require_match(row.get("Name") == "/" + name, "w5_host_role_name")
            return row

        def preflight(observed) -> None:
            require_match(check_role_backings(**mounts) == frozen, "w5_host_backing_drift")
            if database is not None:
                require_match(database != identifier and verify_database(database) is True, "w5_host_database_owner")
            require_match(observed["Config"]["WorkingDir"] == "/", "w5_host_role_workdir")
            check_owned_role(
                observed, role=role, identifier=identifier, image=runtime.image, phase=runtime.phase,
                uid=runtime.uid, gid=runtime.gid, command=command, mounts=mounts[role], database=database,
                expected_backings=frozen[role],
            )

        return run_owned_role(
            identifier, image=runtime.image, phase=runtime.phase, inspect=inspect_created, preflight=preflight,
            start=start, wait=wait, stop=stop, remove=remove, census=census, candidate_name=name, interrupt=interrupt,
            observe_failed_exit=observe_rank_failure if role == "rank" else None,
        )

    return launch
