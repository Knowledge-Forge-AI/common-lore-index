"""Observe exit and removal of an exact, previously inspected W5 role."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, NoReturn


@dataclass(frozen=True)
class RoleExit:
    identifier: str
    image: str
    phase: str
    exit_code: int
    oom_killed: bool
    interrupted: bool

    @property
    def permits_terminal_verification(self) -> bool:
        return self.exit_code == 0 and not (self.oom_killed or self.interrupted)


class RoleOwnershipUnverified(ValueError):
    """Retain the exact creation candidate for owner-verified reconciliation."""

    def __init__(self, identifier: str, image: str, phase: str, name: str | None = None) -> None:
        super().__init__("w5_role_lifecycle_initial_ownership_unverified")
        self.identifier = identifier
        self.image = image
        self.phase = phase
        self.name = name


class RoleCleanupUnverified(RuntimeError):
    """Retain the verified creation candidate when later removal is uncertain."""

    def __init__(self, identifier: str, image: str, phase: str, name: str | None) -> None:
        super().__init__("w5_role_lifecycle_cleanup_unverified")
        self.identifier = identifier
        self.image = image
        self.phase = phase
        self.name = name


def retain_unverified(first: BaseException, candidate: RoleOwnershipUnverified) -> NoReturn:
    """Preserve the cancellation type and retain its local recovery candidate."""
    if isinstance(first, Exception):
        raise candidate from first
    setattr(first, "w5_unverified_role", candidate)
    raise first


def run_owned_role(
    identifier: str,
    *,
    image: str,
    phase: str,
    inspect: Callable[[str], Mapping[str, Any]],
    preflight: Callable[[Mapping[str, Any]], None],
    start: Callable[[str], None],
    wait: Callable[[str], int],
    stop: Callable[[str], None],
    remove: Callable[[str], None],
    census: Callable[[], set[str]],
    candidate_name: str | None = None,
    interrupt: Callable[[str], bool] | None = None,
    observe_failed_exit: Callable[[RoleExit], None] | None = None,
) -> RoleExit:
    """Require ownership before each mutation and cleanup before returning."""

    def owned() -> Mapping[str, Any]:
        row = inspect(identifier)
        if (row["Id"], row["Image"], (row["Config"]["Labels"] or {}).get("org.common-lore-index.phase")) != (
            identifier, image, phase,
        ):
            raise ValueError("w5_role_lifecycle_identity")
        return row

    def cleanup() -> None:
        if owned()["State"]["Running"] is True:
            stop(identifier)
        if owned()["State"]["Running"] is not False:
            raise ValueError("w5_role_lifecycle_still_running")
        remove(identifier)
        if identifier in census():
            raise ValueError("w5_role_lifecycle_cleanup")

    try:
        initial = owned()
        if initial["State"]["Status"] != "created" or initial["State"]["Running"] is not False:
            raise ValueError("w5_role_lifecycle_initial_state")
    except BaseException as first:
        retain_unverified(first, RoleOwnershipUnverified(identifier, image, phase, candidate_name))
    try:
        host = initial["HostConfig"]
        if host["AutoRemove"] is not False or host["RestartPolicy"]["Name"] not in ("no", ""):
            raise ValueError("w5_role_lifecycle_configuration")
        preflight(initial)
        start(identifier)
        interrupted = False
        if interrupt is not None:
            owned()
            interrupted = interrupt(identifier)
            if type(interrupted) is not bool:
                raise ValueError("w5_role_lifecycle_interruption")
        code = wait(identifier)
        final = owned()
        state = final["State"]
        if (type(code) is not int or type(state["ExitCode"]) is not int or state["Status"] != "exited"
                or state["Running"] is not False or state.get("Dead") is not False or state.get("Error") != ""
                or type(state.get("Pid")) is not int or state["Pid"] != 0
                or state["ExitCode"] != code or type(state["OOMKilled"]) is not bool
                or type(final["RestartCount"]) is not int or final["RestartCount"] != 0):
            raise ValueError("w5_role_lifecycle_exit")
        result = RoleExit(identifier, image, phase, code, state["OOMKilled"], interrupted)
        if observe_failed_exit is not None and not result.permits_terminal_verification:
            observe_failed_exit(result)
    except BaseException as first:
        try:
            cleanup()
        except BaseException as second:
            group = BaseExceptionGroup("W5 role and cleanup both failed", [first, second])
            setattr(group, "w5_unverified_role", RoleCleanupUnverified(identifier, image, phase, candidate_name))
            raise group from None
        raise
    try:
        cleanup()
    except BaseException as failure:
        retained = RoleCleanupUnverified(identifier, image, phase, candidate_name)
        if isinstance(failure, Exception):
            raise retained from failure
        setattr(failure, "w5_unverified_role", retained)
        raise
    return result
