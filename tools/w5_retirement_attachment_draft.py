"""Observe an approved PostgreSQL attachment without opening an SQL connection."""

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from retrieval_w5_matched_inputs import digest_value, require_match
from w5_native_postgres_admission import verify_database_container
from w5_native_postgres_supervision import _process_start


@dataclass(frozen=True, slots=True)
class Endpoint:
    attachment_sha256: str
    pid: int
    process_start: int
    socket: tuple[int, int, int, int]


def observe_endpoint(database, *, inspect, port: int, postgres_uid: int, proc_root: Path = Path("/proc")) -> Endpoint:
    """Read the active process and Unix socket belonging to the owned container."""
    require_match(type(port) is int and 0 < port < 65536
                  and type(postgres_uid) is int and postgres_uid > 0, "w5_retirement_attachment_endpoint")

    def inspect_pid():
        row = inspect(database.identifier)
        require_match(type(row.get("RestartCount")) is int, "w5_postgres_supervisor_restart_count")
        verify_database_container(
            row, identifier=database.identifier, image=database.image, phase=database.phase,
            command=database.command, environment=database.environment, running=True,
        )
        return row["State"]["Pid"]

    pid = inspect_pid()
    proc_fd = os.open(proc_root / str(pid), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        def socket_identity():
            info = os.stat(f"root/tmp/.s.PGSQL.{port}", dir_fd=proc_fd, follow_symlinks=False)
            require_match(stat.S_ISSOCK(info.st_mode) and info.st_uid == postgres_uid, "w5_postgres_supervisor_socket")
            return info.st_dev, info.st_ino, info.st_uid, info.st_ctime_ns

        birth = _process_start(proc_fd, pid, database.identifier)
        identity = socket_identity()
        require_match(inspect_pid() == pid and _process_start(proc_fd, pid, database.identifier) == birth
                      and socket_identity() == identity, "w5_postgres_supervisor_endpoint_drift")
        return Endpoint(digest_value(database.identity()), pid, birth, identity)
    finally:
        os.close(proc_fd)


def verify_attachment(expected: Endpoint, current: Endpoint) -> str:
    """Recheck the snapshot taken by the owner before approval was issued."""
    require_match(type(expected) is Endpoint and type(current) is Endpoint and current == expected,
                  "w5_retirement_attachment_drift")
    return digest_value(current.attachment_sha256)
