"""Run the pinned generated publisher in the disposable database network."""

import os
from pathlib import Path
import signal
import stat
import subprocess
from hashlib import sha256

from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_owned_postgres_network import owned_postgres_network


def run_generated_postgres_publisher(
    *, database, inspect, nsenter: Path, command: tuple[str, ...], command_sha256: str, work_root: Path,
    passfile: Path, timeout: int, proc_root=Path("/proc"), spawn=subprocess.Popen,
):
    """Run a one-shot trusted setup command and keep its credentials out of argv."""
    require_match(nsenter.is_absolute() and nsenter.name == "nsenter"
                  and type(command) is tuple and len(command) >= 3 and all(type(arg) is str for arg in command)
                  and Path(command[0]).is_absolute() and command[1:3] == ("-I", "-B")
                  and sha256(canonical_bytes(command)).hexdigest() == digest_value(command_sha256)
                  and type(timeout) is int and 0 < timeout <= 300, "w5_generated_pg_publisher_command")
    require_match(work_root.resolve(strict=True) == work_root and work_root.is_dir()
                  and passfile.resolve(strict=True) == passfile and passfile.is_relative_to(work_root) and passfile.is_file(),
                  "w5_generated_pg_publisher_work_root")
    security = passfile.lstat()
    working = work_root.lstat()
    require_match(stat.S_ISDIR(working.st_mode) and stat.S_IMODE(working.st_mode) == 0o700 and working.st_uid == os.geteuid()
                  and stat.S_ISREG(security.st_mode) and security.st_uid == os.geteuid()
                  and stat.S_IMODE(security.st_mode) == 0o600 and security.st_nlink == 1,
                  "w5_generated_pg_publisher_passfile")
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/nonexistent",
        "LANG": "C.UTF-8", "PGPASSFILE": str(passfile),
    }
    with owned_postgres_network(database, inspect=inspect, proc_root=proc_root) as (route, verify):
        verify()
        argv = (str(nsenter), f"--net=/proc/self/fd/{route.descriptor}", "--", *command,
                str(route.descriptor), str(route.device), str(route.inode))
        child = spawn(argv, cwd=work_root, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, pass_fds=(route.descriptor,), start_new_session=True)
        try:
            code = child.wait(timeout=timeout)
        except BaseException:
            # A failed wait is handled inside the owner lease; the outer daemon
            # owner must still prove full rundown if this group cannot be reaped.
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait(timeout=5)
            raise
        require_match(type(code) is int and code == 0, "w5_generated_pg_publisher_failed")
        verify()
