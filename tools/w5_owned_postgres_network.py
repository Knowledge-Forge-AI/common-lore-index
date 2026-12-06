"""Pin the disposable database's Linux network namespace for a setup child."""

from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path

from retrieval_w5_matched_inputs import require_match
from w5_native_postgres_admission import verify_database_container
from w5_native_postgres_supervision import _process_start


@dataclass(frozen=True, slots=True)
class OwnedNetwork:
    descriptor: int
    device: int
    inode: int

    def matches_current(self, proc_root=Path("/proc")) -> bool:
        current = (proc_root / "self/ns/net").stat()
        descriptor = os.fstat(self.descriptor)
        return (current.st_dev, current.st_ino) == (descriptor.st_dev, descriptor.st_ino) == (self.device, self.inode)


@contextmanager
def owned_postgres_network(database, *, inspect, proc_root=Path("/proc")):
    """Keep the exact network descriptor valid and reject a shared host namespace."""
    def inspect_pid():
        row = inspect(database.identifier)
        require_match(type(row.get("RestartCount")) is int, "w5_owned_postgres_network_restart_count")
        verify_database_container(
            row, identifier=database.identifier, image=database.image, phase=database.phase,
            command=database.command, environment=database.environment, running=True,
        )
        return row["State"]["Pid"]

    pid = inspect_pid()
    proc = os.open(proc_root / str(pid), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        birth = _process_start(proc, pid, database.identifier)
        descriptor = os.open("ns/net", os.O_RDONLY | os.O_CLOEXEC, dir_fd=proc)
        try:
            info = os.fstat(descriptor)
            route = OwnedNetwork(descriptor, info.st_dev, info.st_ino)
            require_match(not route.matches_current(proc_root), "w5_owned_postgres_network_is_host")

            def verify():
                current = os.stat("ns/net", dir_fd=proc)
                require_match(inspect_pid() == pid and _process_start(proc, pid, database.identifier) == birth
                              and (current.st_dev, current.st_ino) == (route.device, route.inode),
                              "w5_owned_postgres_network_drift")
                return True

            verify()
            yield route, verify
            verify()
        finally:
            os.close(descriptor)
    finally:
        os.close(proc)
