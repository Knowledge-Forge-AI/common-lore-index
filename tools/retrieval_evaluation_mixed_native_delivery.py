"""Receive and measure the native comparator's stdout at the process boundary."""

from dataclasses import dataclass, field
import os
from pathlib import Path
import selectors
import signal
import subprocess
import time

from common_lore_index.retrieval.query_contracts import QueryEnvelope
from retrieval_evaluation_mixed_terminal import (
    NATIVE_STDOUT_DELIVERY_LIMIT_BYTES, verify_native_stdout_frame,
)
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_value, fail, require, strict_json

_CAPTURE_LIMIT = 64 * 1024


@dataclass(frozen=True, slots=True)
class NativeDeliveryReceipt:
    command_sha256: str
    stdout: bytes = field(repr=False)

    @property
    def stdout_sha256(self) -> str:
        return digest_bytes(self.stdout)

    @property
    def within_limit(self) -> bool:
        return len(self.stdout) <= NATIVE_STDOUT_DELIVERY_LIMIT_BYTES


def native_command_sha256(argv: tuple[str, ...], cwd: Path) -> str:
    """Bind the planned argument vector and its canonical working directory."""
    require(type(argv) is tuple and bool(argv)
            and all(type(arg) is str and "\0" not in arg for arg in argv), "mixed_native_delivery:argv")
    executable = Path(argv[0])
    require(executable.is_absolute() and ".." not in executable.parts, "mixed_native_delivery:executable")
    require(isinstance(cwd, Path) and cwd.is_absolute() and cwd.resolve() == cwd and cwd.is_dir(),
            "mixed_native_delivery:cwd")
    return digest_bytes(canonical_bytes({"argv": list(argv), "cwd": str(cwd)}))


def _observe_exit(producer: subprocess.Popen[bytes], deadline: float) -> None:
    """Keep the leader unreaped until the producer's process group has been closed."""
    waitid = getattr(os, "waitid", None)
    require(callable(waitid), "mixed_native_delivery:exit_observation_unavailable")
    assert callable(waitid)
    while waitid(os.P_PID, producer.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
        remaining = deadline - time.monotonic()
        require(remaining > 0, "mixed_native_delivery:timeout")
        time.sleep(min(remaining, 0.01))


def _group_has_live_members(group: int) -> bool:
    """Check the still-reserved group after Darwin refuses a zombie-only signal."""
    try:
        listing = subprocess.check_output(
            ("/bin/ps", "-A", "-o", "pgid=,state="), stderr=subprocess.DEVNULL, timeout=1,
        )
        for row in listing.splitlines():
            pgid, state = row.split()
            if int(pgid) == group and not state.startswith(b"Z"):
                return True
    except (OSError, ValueError, subprocess.SubprocessError):
        return True
    return False


def _close_group(producer: subprocess.Popen[bytes]) -> int:
    if producer.returncode is not None:
        return producer.returncode
    group_verified = True
    try:
        os.killpg(producer.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except OSError:
        group_verified = not _group_has_live_members(producer.pid)
        if not group_verified:
            try:
                producer.kill()
            except ProcessLookupError:
                pass
    status = producer.wait(timeout=2)
    require(group_verified, "mixed_native_delivery:group_cleanup_unverified")
    return status


def _capture_stdout(argv: tuple[str, ...], cwd: Path, timeout_seconds: float) -> bytes:
    deadline = time.monotonic() + timeout_seconds
    try:
        producer = subprocess.Popen(
            argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, start_new_session=True,
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"},
        )
    except OSError:
        fail("mixed_native_delivery:launch")
    assert producer.stdout is not None
    stdout = bytearray()
    try:
        with selectors.DefaultSelector() as ready:
            ready.register(producer.stdout, selectors.EVENT_READ)
            while ready.get_map():
                remaining = deadline - time.monotonic()
                require(remaining > 0 and ready.select(remaining), "mixed_native_delivery:timeout")
                chunk = os.read(producer.stdout.fileno(), min(65536, _CAPTURE_LIMIT + 1 - len(stdout)))
                if not chunk:
                    ready.unregister(producer.stdout)
                stdout.extend(chunk)
                require(len(stdout) <= _CAPTURE_LIMIT, "mixed_native_delivery:truncated")
        _observe_exit(producer, deadline)
        status = _close_group(producer)
    except BaseException as error:
        if producer.returncode is None:
            try:
                _close_group(producer)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                error.add_note("Mixed native producer cleanup could not be verified")
        raise
    finally:
        producer.stdout.close()
    require(status == 0, "mixed_native_delivery:producer_failed")
    return bytes(stdout)


def receive_native_delivery(
    argv: tuple[str, ...], cwd: Path, *, expected_command_sha256: str, timeout_seconds: float,
) -> NativeDeliveryReceipt:
    """Receive one canonical envelope, keeping policy overage distinct from transport failure."""
    require(type(timeout_seconds) in (int, float) and 0 < timeout_seconds <= 120,
            "mixed_native_delivery:timeout_bound")
    command_sha256 = native_command_sha256(argv, cwd)
    require(command_sha256 == digest_value(expected_command_sha256, "mixed_native_delivery_command"),
            "mixed_native_delivery:command")
    stdout = _capture_stdout(argv, cwd, timeout_seconds)
    require(stdout.endswith(b"\n") and stdout.count(b"\n") == 1, "mixed_native_delivery:framing")
    payload = strict_json(stdout[:-1], maximum_bytes=_CAPTURE_LIMIT)
    require(isinstance(payload, dict), "mixed_native_delivery:envelope")
    try:
        envelope = QueryEnvelope.from_mapping(payload)
    except (KeyError, OverflowError, TypeError, ValueError):
        fail("mixed_native_delivery:envelope")
    require(envelope.scope.backend == "native_filesystem", "mixed_native_delivery:backend")
    verify_native_stdout_frame(stdout, envelope.to_dict())
    return NativeDeliveryReceipt(command_sha256, stdout)
