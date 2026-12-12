"""Bound an installed Rust probe and prove its owned process group exited."""

from dataclasses import dataclass
import math
import os
from pathlib import Path
import signal
import subprocess
import time

from rc010_w6_hosted_probe_lifecycle import ProbeExit


@dataclass(frozen=True, slots=True)
class ProcessLimits:
    work_seconds: float
    term_seconds: float
    kill_seconds: float


def _quiescent(ps: Path, group: int, timeout: float) -> bool:
    census = subprocess.run(
        [str(ps), "-A", "-o", "pid=,pgid=,stat="], env={"LC_ALL": "C"},
        stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True, timeout=timeout,
    ).stdout
    for row in census.splitlines():
        if not row.strip():
            continue
        pid, pgid, state = row.split()
        if not pid.isdecimal() or not pgid.isdecimal() or not state:
            raise RuntimeError("invalid process group census")
        if int(pgid) == group and state[0] not in {"Z", "X"}:
            return False
    return True


def _await_group(
    pid: int, ps: Path, deadline: float, *, wait_for_descendants: bool, exited: bool,
) -> tuple[bool, bool]:
    """Observe without reaping the group leader, preserving the PID binding."""
    waitid = getattr(os, "waitid")
    while (remaining := deadline - time.monotonic()) > 0:
        if not exited:
            status = waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT | os.WNOHANG)
            exited = status is not None and status.si_pid == pid
        if exited:
            try:
                quiescent = _quiescent(ps, pid, min(2.0, remaining))
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                quiescent = False
            if quiescent or not wait_for_descendants:
                return exited, quiescent
        time.sleep(min(0.05, max(0, deadline - time.monotonic())))
    return exited, False


def _signal_group(pid: int, signum: signal.Signals) -> None:
    try:
        os.killpg(pid, signum)
    except ProcessLookupError:
        pass


def run_owned_probe(
    argv: list[str],
    *,
    ps: Path,
    work: Path,
    environment: dict[str, str],
    limits: ProcessLimits,
) -> ProbeExit:
    """Run a trusted non-daemonizing probe with a fresh process group.

    The caller supplies canonical approved executable paths and a curated
    environment. This is a process group boundary, so the probe and its
    dependencies must preserve that group. Docker daemon requests have a
    separate custody lifecycle.
    """
    values = (limits.work_seconds, limits.term_seconds, limits.kill_seconds)
    if not all(type(value) in (float, int) and math.isfinite(value) and value > 0 for value in values):
        raise ValueError("invalid probe process deadline")
    if not argv or not all(path.is_absolute() and path == path.resolve() for path in (Path(argv[0]), ps, work)):
        raise ValueError("probe process paths must be canonical")
    if not all(hasattr(os, name) for name in ("waitid", "WNOWAIT", "killpg")):
        raise RuntimeError("owned process observation unavailable")
    output_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    with (
        os.fdopen(os.open(work / "probe.stdout.log", output_flags, 0o600), "wb") as stdout,
        os.fdopen(os.open(work / "probe.stderr.log", output_flags, 0o600), "wb") as stderr,
    ):
        proc = subprocess.Popen(argv, cwd=work, env=environment, stdin=subprocess.DEVNULL,
                                stdout=stdout, stderr=stderr, start_new_session=True)
    observations = (
        (None, limits.work_seconds),
        (signal.SIGTERM, limits.term_seconds),
        (signal.SIGKILL, limits.kill_seconds),
    )
    exited, clean, timed_out = False, False, False
    for signum, seconds in observations:
        if signum is not None:
            _signal_group(proc.pid, signum)
        exited, clean = _await_group(proc.pid, ps, time.monotonic() + seconds,
                                    wait_for_descendants=signum is not None, exited=exited)
        if clean:
            code = proc.wait(timeout=0)
            if signum is not None and code == 0:
                code = -int(signum)
            return ProbeExit(code, group_quiesced=True, timed_out=timed_out)
        if signum is None:
            timed_out = not exited
    if exited:
        proc.wait(timeout=0)
    return ProbeExit(-int(signal.SIGKILL), group_quiesced=False, timed_out=timed_out)
