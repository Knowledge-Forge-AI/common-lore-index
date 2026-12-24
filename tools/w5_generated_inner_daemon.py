"""Own the nested engine used by one generated native rehearsal."""

from contextlib import contextmanager
import os
from pathlib import Path
import platform
import socket
import stat
import subprocess
import time

from w5_generated_runtime_archive_load import DATA_ROOT, SOCKET


SUPERVISOR = SOCKET.parent
ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/var/empty"}


def daemon_arguments(dockerd):
    return (
        dockerd, f"--host=unix://{SOCKET}", f"--data-root={DATA_ROOT}", "--storage-driver=overlay2",
        f"--pidfile={SUPERVISOR / 'dockerd.pid'}", "--iptables=false", "--ip6tables=false",
        "--ip-masq=false", "--bridge=none", "--log-level=error",
    )


def verify_supervisor(data_root):
    if (platform.machine() != "aarch64" or os.geteuid() != 0 or os.path.lexists("/var/run/docker.sock")
            or {name for _, name in socket.if_nameindex()} != {"lo"}
            or not data_root.is_mount() or any(data_root.iterdir()) or SUPERVISOR.exists()):
        raise ValueError("generated rehearsal supervisor boundary mismatch")
    matching = []
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        before, after = line.split(" - ", maxsplit=1)
        if before.split()[4] == str(data_root):
            matching.append(after.split()[0])
    if matching != ["tmpfs"]:
        raise ValueError("generated rehearsal engine data root is not a private tmpfs")


def await_inner_engine(docker, child, *, now=time.monotonic, pause=time.sleep, run=subprocess.run):
    deadline = now() + 25
    while child.poll() is None and now() < deadline:
        if SOCKET.exists() and stat.S_ISSOCK(SOCKET.lstat().st_mode):
            try:
                result = run(
                    (docker, "--host", f"unix://{SOCKET}", "info", "--format", "{{.Driver}} {{.DockerRootDir}}"),
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=ENV,
                    timeout=3, check=False,
                )
            except subprocess.TimeoutExpired:
                pass
            else:
                if result.returncode == 0:
                    if result.stdout.strip() != f"overlay2 {DATA_ROOT}".encode():
                        raise ValueError("generated rehearsal engine driver or data root mismatch")
                    return
        pause(0.2)
    raise RuntimeError("generated rehearsal engine did not become ready")


def shutdown(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=15)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)
            raise RuntimeError("generated rehearsal engine required forced cleanup") from None


@contextmanager
def owned_inner_engine(*, docker: Path, dockerd: Path, diagnostic: Path):
    """End the exact child on every path and surface forced cleanup."""
    if not docker.is_absolute() or not dockerd.is_absolute() or not diagnostic.is_absolute():
        raise ValueError("generated rehearsal engine path is not absolute")
    verify_supervisor(Path(DATA_ROOT))
    SUPERVISOR.mkdir(mode=0o700)
    descriptor = os.open(diagnostic, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as log:
        child = subprocess.Popen(
            daemon_arguments(dockerd), stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=ENV,
        )
        try:
            await_inner_engine(docker, child)
            yield SOCKET
            if child.poll() is not None:
                raise RuntimeError("generated rehearsal engine exited before cleanup")
        finally:
            shutdown(child)
