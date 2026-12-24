"""Bounded Git grep process and locator decoding for retrieval observations."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import os
from pathlib import Path
import selectors
import shutil
import signal
import subprocess
import time

from common_lore_index.retrieval.query_contracts import EvaluationLocator

DEFAULT_GIT_GREP_TIMEOUT_SECONDS = 5.0
DEFAULT_MAX_STDOUT_BYTES = 1024 * 1024


def resolve_git_executable() -> str:
    """Resolve the git executable in the current environment."""
    return shutil.which("git") or "/usr/bin/git"


def probe_git_version(git_executable: str | None = None) -> str:
    """Return the version string of the resolved git executable."""
    exe = git_executable or resolve_git_executable()
    try:
        completed = subprocess.run(
            [exe, "--version"], capture_output=True, text=True, timeout=3.0, check=False
        )
        return completed.stdout.strip() or "git-unknown"
    except Exception:
        return "git-unavailable"


def build_git_grep_argv(
    pattern: str,
    selected_paths: Sequence[str],
    *,
    git_executable: str = "/usr/bin/git",
    fixed_strings: bool = True,
    ignore_case: bool = False,
) -> tuple[str, ...]:
    """Construct safe single-thread git grep --no-index argv with explicit -e terminator."""
    if not isinstance(pattern, str) or not pattern:
        raise ValueError("pattern must be a non-empty string")
    if not selected_paths:
        raise ValueError("selected_paths must be non-empty")
    mode_flag = "-F" if fixed_strings else "-E"
    extra_flags: tuple[str, ...] = ("-i",) if ignore_case else ()
    return (
        git_executable, "--no-pager", "-c", "core.attributesFile=/dev/null",
        "grep", "--no-index", "--threads=1", mode_flag, "-n", "-I", "-z",
        "--no-color", "--no-textconv", *extra_flags, "-e", pattern, "--",
        *tuple(selected_paths),
    )


def classify_git_grep_exit(returncode: int, stderr_text: str) -> str:
    """Classify git grep exit code into completed_match, completed_no_match, or failed."""
    if returncode == 0:
        return "completed_match"
    if returncode == 1 and not stderr_text.strip():
        return "completed_no_match"
    return "failed"


def parse_git_grep_z_output(
    raw_stdout: bytes,
    *,
    path_to_binding: Mapping[str, tuple[str, str]],
) -> tuple[EvaluationLocator, ...]:
    """Parse NUL-delimited git grep -n -z output (path\\0line\\0text\\n) sequentially."""
    if not raw_stdout:
        return ()
    locators: list[EvaluationLocator] = []
    pos = 0
    total_len = len(raw_stdout)
    while pos < total_len:
        if raw_stdout[pos : pos + 1] == b"\n":
            pos += 1
            continue
        nul1 = raw_stdout.find(b"\x00", pos)
        if nul1 == -1:
            raise ValueError("malformed git grep -z output: missing path NUL delimiter")
        nul2 = raw_stdout.find(b"\x00", nul1 + 1)
        if nul2 == -1:
            raise ValueError("malformed git grep -z output: missing line-number NUL delimiter")
        nl = raw_stdout.find(b"\n", nul2 + 1)
        next_pos = total_len if nl == -1 else nl + 1

        rel_view_path = raw_stdout[pos:nul1].decode("utf-8", errors="strict")
        try:
            line_no = int(raw_stdout[nul1 + 1 : nul2].decode("ascii"))
        except ValueError as error:
            raise ValueError("malformed git grep -z output: non-integer line number") from error
        mapped = path_to_binding.get(rel_view_path)
        if mapped is None:
            raise ValueError(f"git grep output referenced unmapped path: {rel_view_path!r}")
        binding_id, source_rel_path = mapped
        locators.append(
            EvaluationLocator(
                binding_id=binding_id,
                source_relative_path=source_rel_path,
                start_line=line_no,
                end_line=line_no,
            ).validate()
        )
        pos = next_pos
    return tuple(locators)


@dataclass(frozen=True)
class GitGrepRunResult:
    """Result of one bounded git grep --no-index child process invocation."""

    status: str
    returncode: int
    stdout_bytes: bytes
    stderr_text: str
    elapsed_ns: int
    argv: tuple[str, ...]


def _kill_and_reap_process_group(proc: subprocess.Popen[bytes]) -> None:
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            break
        except OSError:
            try:
                proc.kill()
            except OSError:
                break
        try:
            proc.wait(timeout=0.2)
            break
        except subprocess.TimeoutExpired:
            continue
    for pipe in (proc.stdout, proc.stderr):
        if pipe is not None:
            pipe.close()


def run_git_grep_process(
    argv: Sequence[str],
    *,
    cwd: Path,
    timeout_seconds: float = DEFAULT_GIT_GREP_TIMEOUT_SECONDS,
    max_stdout_bytes: int = DEFAULT_MAX_STDOUT_BYTES,
) -> GitGrepRunResult:
    """Execute git grep in a new process group with streaming stdout cap and timeout cleanup."""
    clean_env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_ATTR_NOSYSTEM": "1",
        "LC_ALL": "C.UTF-8", "LANG": "C.UTF-8",
    }
    t0, deadline = time.perf_counter_ns(), time.monotonic() + timeout_seconds
    proc = subprocess.Popen(
        list(argv), cwd=str(cwd), stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=clean_env, start_new_session=True,
    )
    assert proc.stdout is not None and proc.stderr is not None
    stdout_buf, stderr_buf = bytearray(), bytearray()
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout, selectors.EVENT_READ, "stdout")
            sel.register(proc.stderr, selectors.EVENT_READ, "stderr")
            while sel.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    _kill_and_reap_process_group(proc)
                    return GitGrepRunResult("failed_timeout", -1, bytes(stdout_buf), "timeout expired", time.perf_counter_ns() - t0, tuple(argv))
                for key, _ in sel.select(timeout=min(0.1, remaining)):
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        sel.unregister(key.fileobj)
                    elif key.data == "stdout":
                        stdout_buf.extend(chunk)
                        if len(stdout_buf) > max_stdout_bytes:
                            _kill_and_reap_process_group(proc)
                            return GitGrepRunResult(
                                "failed_stdout_overflow", -2, bytes(stdout_buf[:max_stdout_bytes]),
                                "stdout cap exceeded", time.perf_counter_ns() - t0, tuple(argv),
                            )
                    elif len(stderr_buf) < 262144:
                        stderr_buf.extend(chunk[: 262144 - len(stderr_buf)])
        try:
            proc.wait(timeout=max(0.01, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            _kill_and_reap_process_group(proc)
            return GitGrepRunResult("failed_timeout", -1, bytes(stdout_buf), "timeout expired", time.perf_counter_ns() - t0, tuple(argv))
    except BaseException:
        _kill_and_reap_process_group(proc)
        raise
    finally:
        for pipe in (proc.stdout, proc.stderr):
            if pipe is not None:
                pipe.close()
    rc = proc.returncode if proc.returncode is not None else -1
    stderr_text = bytes(stderr_buf).decode("utf-8", errors="replace")
    return GitGrepRunResult(classify_git_grep_exit(rc, stderr_text), rc, bytes(stdout_buf), stderr_text, time.perf_counter_ns() - t0, tuple(argv))
