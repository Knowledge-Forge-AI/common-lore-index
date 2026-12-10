"""Record bounded Linux command accounting for the disposable W8 Server fixture."""

from __future__ import annotations

import os
from pathlib import Path
import signal
import stat
import subprocess
from tempfile import TemporaryFile
from time import perf_counter, sleep
from typing import IO, Any, Mapping, Sequence


class CommandMeasurements:
    def __init__(self, root: Path, criteria: Mapping[str, Any]) -> None:
        self.root = root
        self.temp = root / "command-tmp"
        self.temp.mkdir(mode=0o700)
        self.criteria = criteria
        self.commands: dict[str, dict[str, Any]] = {}
        self.peak_temp_logical_bytes = 0
        self.poll_count = 0

    def sample(self) -> int:
        total = 0
        for path in self.temp.rglob("*"):
            try:
                record = path.lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISREG(record.st_mode):
                total += record.st_size
        self.peak_temp_logical_bytes = max(self.peak_temp_logical_bytes, total)
        self.poll_count += 1
        return total

    def start(self, label: str, argv: Sequence[str | Path], env: Mapping[str, str]) -> MeasuredCommand:
        assert label not in self.commands
        return MeasuredCommand(self, label, argv, env)

    def finish(self) -> dict[str, Any]:
        assert sorted(self.commands) == self.criteria["expected_operations"]
        leftover = sorted(path.name for path in self.temp.iterdir())
        final = self.sample()
        assert not leftover and final == 0
        assert self.peak_temp_logical_bytes <= self.criteria["sampled_temp_limit_bytes"]
        for label, row in self.commands.items():
            if label in {"first-refresh", "second-refresh-with-reads"}:
                limit = self.criteria["refresh_limit_seconds"]
            elif label in {"first-build", "second-build"}:
                limit = self.criteria["lexical_build_limit_seconds"]
            else:
                limit = self.criteria["interactive_limit_seconds"]
            assert row["elapsed_seconds"] <= limit, (label, row["elapsed_seconds"], limit)
            assert 0 < row["peak_command_rss_bytes"] <= self.criteria["command_peak_rss_limit_bytes"]
            assert row["user_cpu_seconds"] + row["system_cpu_seconds"] > 0
        return {
            "event": "cloe-w7-installed-server-command-accounting",
            "operations": self.commands,
            "sampled_temp_logical_bytes_peak": self.peak_temp_logical_bytes,
            "sampled_temp_logical_bytes_final": final,
            "temporary_directory_empty": True,
            "sample_count": self.poll_count,
            "criteria_met": True,
        }


class MeasuredCommand:
    def __init__(self, owner: CommandMeasurements, label: str, argv: Sequence[str | Path],
                 env: Mapping[str, str]) -> None:
        self.owner = owner
        self.label = label
        self.exit: int | None = None
        self.output: IO[bytes] = TemporaryFile(dir=owner.root)
        self.error: IO[bytes] = TemporaryFile(dir=owner.root)
        child_env = dict(env) | {"TMPDIR": str(owner.temp), "TMP": str(owner.temp), "TEMP": str(owner.temp)}
        self.owner.sample()
        self.started = perf_counter()
        try:
            self.child = subprocess.Popen(
                [str(item) for item in argv], env=child_env, cwd=owner.root, stdout=self.output,
                stderr=self.error, start_new_session=True,
            )
        except BaseException:
            self.output.close()
            self.error.close()
            raise

    @property
    def pid(self) -> int:
        return self.child.pid

    def poll(self) -> int | None:
        if self.exit is not None:
            return self.exit
        self.owner.sample()
        pid, status, usage = os.wait4(self.pid, os.WNOHANG)
        if pid:
            assert pid == self.pid
            self.exit = os.waitstatus_to_exitcode(status)
            self.child.returncode = self.exit
            self.owner.commands[self.label] = {
                "exit": self.exit,
                "elapsed_seconds": round(perf_counter() - self.started, 6),
                "user_cpu_seconds": usage.ru_utime,
                "system_cpu_seconds": usage.ru_stime,
                "peak_command_rss_bytes": usage.ru_maxrss * 1024,
            }
        return self.exit

    def collect(self, timeout: float) -> tuple[bytes, bytes]:
        deadline = perf_counter() + timeout
        try:
            while self.poll() is None:
                if perf_counter() >= deadline:
                    os.killpg(self.pid, signal.SIGKILL)
                    self.child.wait(timeout=5)
                    raise RuntimeError(f"{self.label} exceeded its accounting watchdog")
                sleep(self.owner.criteria["sample_interval_seconds"])
            self.output.seek(0)
            self.error.seek(0)
            return self.output.read(), self.error.read()
        finally:
            self.output.close()
            self.error.close()
