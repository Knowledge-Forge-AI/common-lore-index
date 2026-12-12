"""Use one local Docker endpoint for the admitted rank container's controller wire."""

from dataclasses import dataclass
from collections.abc import Callable
from hashlib import sha256
from math import isfinite
from pathlib import Path
import re
from subprocess import SubprocessError
from time import monotonic, sleep

from retrieval_semantic_bridge_transport import READY_PREFIX
from retrieval_semantic_experiment_bridge import ADMISSION_ACK_PREFIX
from retrieval_w5_matched_inputs import require_match
from w5_native_rank_command_io import bounded_command


@dataclass(frozen=True, slots=True)
class NativeRankTransport:
    deadline: float
    require_rank: Callable
    observe_rank_identity: Callable
    await_frame: Callable
    invoke: Callable


def _stderr_kind(raw):
    if type(raw) is not bytes:
        return "stderr_type"
    markers = (
        (b"w5_role_source_preimport_refused", "source_preimport"),
        (b"not a plain file", "libpq_passfile_type"),
        (b"password file", "libpq_passfile"),
        (b"ModuleNotFoundError:", "python_import"),
        (b"PermissionError:", "python_permission"),
        (b"FileNotFoundError:", "python_missing_file"),
        (b"psycopg.OperationalError:", "postgres_connection"),
        (b"Error response from daemon:", "daemon_response"),
        (b"OCI runtime exec failed", "oci_exec"),
    )
    known = next((kind for literal, kind in markers if literal in raw), None)
    if known is not None:
        return known
    lines = raw.splitlines()
    guest_tags = [match[1] for line in lines if (match := re.fullmatch(rb"w5_rank_guest_failed:(w5_[a-z0-9_]{1,78})", line))]
    if len(guest_tags) == 1:
        return "guest_" + guest_tags[0].decode("ascii")
    if READY_PREFIX.encode("ascii") in raw or ADMISSION_ACK_PREFIX.encode("ascii") in raw:
        return "controller_frame_on_stderr"
    categories = {
        b"AssertionError": "assertion", b"AttributeError": "attribute", b"ImportError": "import",
        b"KeyError": "key", b"OperationalError": "operational", b"RuntimeError": "runtime",
        b"SyntaxError": "syntax", b"TypeError": "type", b"ValueError": "value", b"SystemExit": "system_exit",
        b"DeprecationWarning": "deprecation_warning", b"RuntimeWarning": "runtime_warning",
        b"SyntaxWarning": "syntax_warning", b"UserWarning": "user_warning",
    }
    category = "unclassified"
    for line in reversed(raw.splitlines()):
        match = re.search(rb"(?:^|[.:] )(?:(?:[a-zA-Z0-9_]+\.)*)([A-Za-z]+(?:Error|Warning|Exit))(?=[: ]|$)", line)
        if match is not None and match[1] in categories:
            category = categories[match[1]]
            break
    public_site = rb'^  File "(/source/(?:entry|installed|tools)/[a-zA-Z0-9_./-]+\.py)", line ([0-9]{1,6})(?:,|$)'
    sites = [match.groups() for line in raw.splitlines() if (match := re.match(public_site, line)) is not None]
    if sites:
        path, line = sites[-1]
        return f"{category}_site_{sha256(path).hexdigest()[:12]}_line_{int(line)}"
    return f"{category}_length_{len(raw)}_sha_{sha256(raw).hexdigest()[:12]}"


def refuse_rank_failure(identifier, *, docker, socket, exit_code, timeout, run=bounded_command):
    """Read bounded logs for the exact owned rank and emit a sanitized refusal."""
    require_match(type(identifier) is str and re.fullmatch(r"[a-f0-9]{64}", identifier) is not None
                  and isinstance(docker, Path) and docker.is_absolute() and isinstance(socket, Path)
                  and socket.is_absolute() and socket != Path("/") and ".." not in socket.parts
                  and not any(value in str(socket) for value in ("\n", "\r", "\0")),
                  "w5_rank_transport_endpoint")
    require_match(type(exit_code) is int and 0 <= exit_code <= 255 and type(timeout) in (int, float)
                  and isfinite(timeout), "w5_rank_transport_exit_observation")
    reason = f"w5_rank_transport_exit_{exit_code}"
    require_match(timeout > 0, reason + "_logs_deadline")
    argv = (str(docker), "--host", "unix://" + str(socket), "logs", identifier)
    try:
        log = run(argv, None, timeout=min(5.0, timeout), limit=65536)
    except (OSError, RuntimeError, ValueError, SubprocessError):
        require_match(False, reason + "_logs_unavailable")
    require_match(log.returncode == 0 and type(log.stderr) is bytes and type(log.stdout) is bytes
                  and len(log.stderr) <= 65536 and len(log.stdout) <= 65536, reason + "_logs_unavailable")
    detail = _stderr_kind(log.stderr) if log.stderr else "empty_stderr"
    require_match(False, reason + "_" + detail)


def bind_rank_transport(
    identifier, *, docker, socket, deadline, inspect, image, phase, run=bounded_command, clock=monotonic, pause=sleep,
):
    require_match(type(identifier) is str and re.fullmatch(r"[0-9a-f]{64}", identifier) is not None
                  and isinstance(docker, Path) and docker.is_absolute() and isinstance(socket, Path)
                  and socket.is_absolute() and socket != Path("/") and ".." not in socket.parts
                  and not any(value in str(socket) for value in ("\n", "\r", "\0")),
                  "w5_rank_transport_endpoint")
    require_match(type(deadline) in (int, float) and isfinite(deadline) and deadline > clock(), "w5_rank_transport_deadline")
    prefix = (str(docker), "--host", "unix://" + str(socket))
    row = inspect(identifier)
    name = row.get("Name")
    require_match(type(name) is str and re.fullmatch(r"/cloe-w5-rank-[a-f0-9]{32}", name) is not None,
                  "w5_rank_transport_name")

    exit_observed = False

    def report_exit(state):
        nonlocal exit_observed
        code = state.get("ExitCode")
        if (exit_observed or state.get("Status") != "exited" or state.get("Running") is not False
                or type(code) is not int or not 0 <= code <= 255):
            return
        exit_observed = True
        refuse_rank_failure(identifier, docker=docker, socket=socket, exit_code=code,
                            timeout=deadline - clock(), run=run)

    def observe(*, running):
        current = inspect(identifier)
        require_match(current.get("Id") == identifier and current.get("Image") == image and current.get("Name") == name
                      and (current["Config"]["Labels"] or {}).get("org.common-lore-index.phase") == phase,
                      "w5_rank_transport_ownership")
        if running:
            state = current["State"]
            if state["Running"] is not True or state["Status"] != "running":
                report_exit(state)
                require_match(False, "w5_rank_transport_not_running")
        return identifier

    require_rank = lambda: observe(running=True)
    observe_rank_identity = lambda: observe(running=False)
    require_rank()

    def call(args, data, maximum, expected_deadline, operation):
        remaining = deadline - clock()
        require_match(expected_deadline == deadline and remaining > 0, "w5_rank_transport_deadline")
        result = run((*prefix, *args), data, timeout=min(15.0, remaining), limit=maximum)
        reason = "w5_rank_transport_" + operation
        if result.stderr:
            status = "command_failed" if result.returncode != 0 else "stderr"
            require_match(False, f"{reason}_{status}_{_stderr_kind(result.stderr)}")
        require_match(result.returncode == 0, reason + "_command_failed_empty_stderr")
        require_match(type(result.stdout) is bytes and len(result.stdout) <= maximum, reason + "_stdout_shape")
        return result.stdout

    def await_frame(marker, expected_deadline):
        require_match(marker in (READY_PREFIX, ADMISSION_ACK_PREFIX), "w5_rank_transport_marker")
        wanted = marker.encode("ascii")
        while clock() < deadline:
            require_rank()
            operation = "ready_logs" if marker == READY_PREFIX else "ack_logs"
            output = call(("logs", identifier), None, 65536, expected_deadline, operation)
            frames = tuple(line for line in output.splitlines() if line.startswith(wanted))
            require_match(len(frames) <= 1, "w5_rank_transport_duplicate_frame")
            if frames:
                return frames[0]
            pause(min(0.05, max(0.0, deadline - clock())))
        raise TimeoutError("w5_rank_transport_frame_timeout")

    def invoke(argv, data, maximum, expected_deadline):
        target = ("docker", "exec", identifier) if data is None else ("docker", "exec", "-i", identifier)
        require_match(type(argv) is tuple and len(argv) > len(target) and argv[:len(target)] == target,
                      "w5_rank_transport_exec_target")
        require_rank()
        return call(argv[1:], data, maximum, expected_deadline, "exec")

    return NativeRankTransport(deadline, require_rank, observe_rank_identity, await_frame, invoke)
