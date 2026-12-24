"""Connect the owning Linux supervisor to its disposable PostgreSQL Unix socket."""

from contextlib import contextmanager
import os
from pathlib import Path
import stat

import psycopg

from retrieval_w5_matched_inputs import require_match
from w5_native_postgres_admission import verify_database_container


def _proc_bytes(process_fd, name):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=process_fd)
    with os.fdopen(fd, "rb") as stream:
        raw = stream.read(4097)
    require_match(len(raw) <= 4096, "w5_postgres_supervisor_proc_bound")
    return raw


def _process_start(process_fd, pid, identifier):
    raw = _proc_bytes(process_fd, "stat")
    prefix, separator, fields = raw.rpartition(b") ")
    parts = fields.split()
    require_match(separator and prefix == f"{pid} (postgres".encode()
                  and len(parts) >= 20 and parts[0] not in (b"Z", b"X") and parts[19].isdigit(),
                  "w5_postgres_supervisor_process")
    owned_segments = {identifier.encode(), f"docker-{identifier}.scope".encode()}
    rows = _proc_bytes(process_fd, "cgroup").splitlines()
    require_match(any(owned_segments.intersection(row.split(b":", maxsplit=2)[-1].split(b"/")) for row in rows),
                  "w5_postgres_supervisor_container_process")
    return int(parts[19])


def bind_postgres_supervision(
    *, database, inspect, route, port, postgres_uid, connect=psycopg.connect, proc_root=Path("/proc"),
    verify_approved_endpoint=None,
):
    """Keep admin SQL inside the owned container's Unix-socket route."""
    require_match(type(port) is int and 0 < port < 65536
                  and type(postgres_uid) is int and postgres_uid > 0, "w5_postgres_supervisor_endpoint")
    check_active_endpoint = None

    def verify():
        row = inspect(database.identifier)
        require_match(type(row.get("RestartCount")) is int, "w5_postgres_supervisor_restart_count")
        verify_database_container(
            row, identifier=database.identifier, image=database.image, phase=database.phase, command=database.command,
            environment=database.environment, running=True,
        )
        return row["State"]["Pid"]

    @contextmanager
    def connect_admin():
        nonlocal check_active_endpoint
        require_match(check_active_endpoint is None, "w5_postgres_supervisor_connection_overlap")
        pid = verify()
        proc_fd = os.open(proc_root / str(pid), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            socket = f"root/tmp/.s.PGSQL.{port}"

            def socket_identity():
                info = os.stat(socket, dir_fd=proc_fd, follow_symlinks=False)
                require_match(stat.S_ISSOCK(info.st_mode) and info.st_uid == postgres_uid,
                              "w5_postgres_supervisor_socket")
                return info.st_dev, info.st_ino, info.st_uid, info.st_ctime_ns

            birth = _process_start(proc_fd, pid, database.identifier)
            identity = socket_identity()

            def recheck():
                require_match(verify() == pid and _process_start(proc_fd, pid, database.identifier) == birth
                              and socket_identity() == identity,
                              "w5_postgres_supervisor_endpoint_drift")

            def check_approval():
                if verify_approved_endpoint is not None:
                    require_match(verify_approved_endpoint(pid, birth, identity) is True,
                                  "w5_postgres_supervisor_approval_endpoint")

            recheck()
            check_approval()
            require_match(not any(name.startswith("PG") for name in os.environ), "w5_postgres_supervisor_pg_environment")
            host = f"/proc/self/fd/{proc_fd}/root/tmp"
            with connect(host=host, hostaddr="", port=port, dbname=route.database, user=route.supervisor,
                         passfile=os.devnull, connect_timeout=5, sslmode="disable", gssencmode="disable",
                         autocommit=True) as connection:
                recheck()
                check_approval()
                info = connection.info
                require_match((info.host, info.hostaddr, info.port, info.dbname, info.user)
                              == (host, "", port, route.database, route.supervisor),
                              "w5_postgres_supervisor_connected_route")
                check_active_endpoint = recheck
                try:
                    yield connection
                    recheck()
                finally:
                    check_active_endpoint = None
        finally:
            os.close(proc_fd)

    def verify_owned_database():
        endpoint_check = check_active_endpoint
        require_match(endpoint_check is not None, "w5_postgres_supervisor_no_active_endpoint")
        assert endpoint_check is not None
        endpoint_check()
        return True

    return connect_admin, verify_owned_database
