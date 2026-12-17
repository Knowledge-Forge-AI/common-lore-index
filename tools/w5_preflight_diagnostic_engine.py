"""The closed engine call set of the W5 preflight diagnostic controller (ADR 0244; recovery spec 5.1, 5.6).

The controller holds Docker engine authority, so its guarantees about response volumes are behavioural. This module
is the only diagnostic module that runs the engine, and its operations are a closed set (``OPERATIONS``):

- ``create(kind, args)``: one container of a closed ``KINDS``; the module reserves the name
  ``cloe-w5-diag-<kind>-<32 hex>``. Only an ``init_x``, ``worker_x`` or ``verifier_x`` create may carry a response
  volume, exactly once, as ``type=volume,src=<x's volume>,dst=/response,volume-nocopy=true``. The database
  must have ``--network none``; P must join a container's namespace; every other kind has ``--network none``.
  Every kind but the database may use only the renderers' closed option set, each value as a separate token (no
  ``--flag=value`` form), ``--cap-drop ALL``, ``--security-opt no-new-privileges=true`` and no ``--cap-add`` except
  ``CHOWN`` on an init container;
- ``create_database``: the database create that ``run_owned_database`` calls, with a reserved diagnostic name;
- ``start``, ``wait``, ``stop``, ``inspect``, ``remove`` and ``ids``: by exact 64-hex id;
- ``volume_create(mode)`` and ``volume_remove(name)``: the response volumes, ``cloe-w5-diag-response-<mode>-<32 hex>``;
- ``census()``: the names, only, of every container and volume whose name starts with ``cloe-w5-diag-``.

There is no operation that copies from, exports, lists the content of or inspects a volume (spec G.10, reading R4).
Every subprocess has bounded output and an exact argv; nothing else in the diagnostic calls ``subprocess``.
"""

from collections.abc import Callable, Mapping
import hashlib
import json
from pathlib import Path
import re
from secrets import token_hex
import subprocess
from types import MappingProxyType
from typing import Any

from retrieval_supplement_primitives import strict_json
from retrieval_w5_matched_inputs import require_match

PREFIX = "cloe-w5-diag-"
MODES = ("document", "query")
KINDS = ("database", "measurement-requests", "measurement-measure", "init-document", "init-query",
         "worker-document", "worker-query", "verifier-document", "verifier-query")
OPERATIONS = ("create", "create_database", "start", "wait", "stop", "inspect", "remove", "ids", "volume_create",
              "volume_remove", "census")
VOLUME_KINDS = {"init-document": "document", "init-query": "query", "worker-document": "document",
                "worker-query": "query", "verifier-document": "document", "verifier-query": "query"}
RESPONSE_TARGET = "/response"
RESPONSE_LIMIT = 1024 * 1024
OBJECT_ID = re.compile(r"\A[0-9a-f]{64}\Z")
CONTAINER_NAME = re.compile(r"\Acloe-w5-diag-(" + "|".join(KINDS) + r")-[0-9a-f]{32}\Z")
VOLUME_NAME = re.compile(r"\Acloe-w5-diag-response-(document|query)-[0-9a-f]{32}\Z")
_FORBIDDEN = frozenset({"--volume", "-v", "--volumes-from", "--privileged", "--publish", "-p", "--publish-all",
                        "-P", "--device", "--pid", "--userns", "--uts", "--link", "--add-host"})
# The option set the diagnostic renderers (and the frozen ``role_create_arguments`` W_x reuses) emit, as separate
# tokens. Any other option, and every ``--flag=value`` form, refuses before the engine for every kind but the database,
# whose options are the envelope-pinned ``database_args_sha256`` and are inspected by the frozen database owner.
_VALUE_OPTIONS = frozenset({"--pull", "--platform", "--cap-drop", "--cap-add", "--ipc", "--security-opt", "--env",
                            "--user", "--workdir", "--label", "--entrypoint", "--network", "--tmpfs", "--mount"})
_SWITCH_OPTIONS = frozenset({"--read-only"})
_ASSIGNED_OPTION = re.compile(r"\A-{1,2}[A-Za-z][A-Za-z0-9-]*=")


def call_set_sha256() -> str:
    """The envelope's ``engine_call_set_sha256``: the closed operations, kinds and volume attachments."""
    value = {"operations": list(OPERATIONS), "kinds": list(KINDS), "volume_kinds": dict(sorted(VOLUME_KINDS.items())),
             "target": RESPONSE_TARGET, "prefix": PREFIX}
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def volume_mount(name: str) -> str:
    require_match(type(name) is str and VOLUME_NAME.fullmatch(name) is not None, "w5_diagnostic_engine_volume")
    return f"type=volume,src={name},dst={RESPONSE_TARGET},volume-nocopy=true"


def _flag_values(args: tuple[str, ...], flag: str) -> list[str]:
    return [args[position + 1] for position, value in enumerate(args[:-1]) if value == flag]


def _options(args: tuple[str, ...]) -> tuple[str, ...]:
    """The option prefix before the image: only the closed option set, each value a separate token."""
    position = 0
    while position < len(args) and args[position].startswith("-"):
        option = args[position]
        if option in _SWITCH_OPTIONS:
            position += 1
        else:
            require_match(option in _VALUE_OPTIONS and position + 1 < len(args), "w5_diagnostic_engine_create_options")
            position += 2
    require_match(position < len(args), "w5_diagnostic_engine_create_options")
    return args[:position]


def check_create_arguments(kind: str, args: tuple[str, ...]) -> None:
    """The static part of the closed call set: which kind may name which volume, its network and its options."""
    require_match(kind in KINDS and type(args) is tuple and len(args) > 4 and all(type(arg) is str for arg in args)
                  and args[:2] == ("--pull", "never"), "w5_diagnostic_engine_create_arguments")
    if kind != "database":
        options = _options(args)
        require_match(not any(_ASSIGNED_OPTION.match(arg) for arg in options)
                      and _flag_values(options, "--cap-add") == (["CHOWN"] if kind.startswith("init-") else [])
                      and _flag_values(options, "--cap-drop") == ["ALL"]
                      and _flag_values(options, "--security-opt") == ["no-new-privileges=true"],
                      "w5_diagnostic_engine_create_options")
        args = options
    mounts = _flag_values(args, "--mount")
    volumes = [value for value in mounts if value.startswith("type=volume,")]
    require_match(all(value.startswith(("type=bind,", "type=volume,")) for value in mounts),
                  "w5_diagnostic_engine_create_arguments")
    if kind in VOLUME_KINDS:
        require_match(len(volumes) == 1, "w5_diagnostic_engine_volume_attachment")
        fields = volumes[0].split(",")
        source = fields[1].removeprefix("src=") if len(fields) == 4 else ""
        match = VOLUME_NAME.fullmatch(source)
        require_match(match is not None and match[1] == VOLUME_KINDS[kind] and volumes[0] == volume_mount(source),
                      "w5_diagnostic_engine_volume_attachment")
    else:
        require_match(not volumes and not any(RESPONSE_TARGET in value for value in mounts),
                      "w5_diagnostic_engine_volume_attachment")
    networks = _flag_values(args, "--network")
    require_match(len(networks) == 1, "w5_diagnostic_engine_network")
    if kind.startswith("measurement-"):
        require_match(networks[0].startswith("container:")
                      and OBJECT_ID.fullmatch(networks[0].removeprefix("container:")) is not None,
                      "w5_diagnostic_engine_network")
    else:
        require_match(networks[0] == "none", "w5_diagnostic_engine_network")
    require_match(not _FORBIDDEN & set(args), "w5_diagnostic_engine_create_arguments")


def bind_diagnostic_engine(
    docker: Path, socket: Path, *, phase: str, wait_timeout: int, run: Callable[..., Any] = subprocess.run,
) -> Mapping[str, Callable[..., Any]]:
    """Return the closed callbacks; every argv starts with the explicit local endpoint."""
    require_match(isinstance(docker, Path) and docker.is_absolute() and isinstance(socket, Path)
                  and socket.is_absolute() and ".." not in socket.parts
                  and not any(value in str(socket) for value in ("\n", "\r", "\0")), "w5_diagnostic_engine_endpoint")
    require_match(type(phase) is str and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,69}", phase) is not None
                  and type(wait_timeout) is int and 0 < wait_timeout <= 3600, "w5_diagnostic_engine_scope")
    prefix = (str(docker), "--host", "unix://" + str(socket))

    def invoke(operation: str, *args: str, timeout: int = 35) -> bytes:
        try:
            result = run((*prefix, *args), stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                         check=False)
        except (OSError, subprocess.SubprocessError):
            raise RuntimeError(f"w5_diagnostic_engine_{operation}_transport") from None
        if result.returncode != 0:
            raise RuntimeError(f"w5_diagnostic_engine_{operation}_failed")
        data = result.stdout
        require_match(type(data) is bytes and len(data) <= RESPONSE_LIMIT, f"w5_diagnostic_engine_{operation}_response")
        return data

    def rows(raw: bytes, operation: str) -> list[str]:
        try:
            return raw.decode("ascii").splitlines()
        except UnicodeError:
            raise ValueError(f"matched_input:w5_diagnostic_engine_{operation}_response") from None

    def one(raw: bytes, operation: str, pattern: re.Pattern[str]) -> str:
        values = rows(raw, operation)
        require_match(len(values) == 1 and pattern.fullmatch(values[0]) is not None,
                      f"w5_diagnostic_engine_{operation}_response")
        return values[0]

    def identifier(value: object) -> str:
        require_match(type(value) is str and OBJECT_ID.fullmatch(value) is not None, "w5_diagnostic_engine_identifier")
        return str(value)

    def create(kind: str, args: tuple[str, ...]) -> tuple[str, str]:
        check_create_arguments(kind, args)
        name = f"{PREFIX}{kind}-{token_hex(16)}"
        return name, one(invoke("create", "container", "create", "--name", name, *args), "create", OBJECT_ID)

    def create_database(args: tuple[str, ...]) -> str:
        require_match(type(args) is tuple and len(args) > 7 and args[0] == "--name"
                      and CONTAINER_NAME.fullmatch(args[1]) is not None and args[1].startswith(PREFIX + "database-")
                      and args[2] == "--label" and args[4:6] == ("--pull", "never"),
                      "w5_diagnostic_engine_database_arguments")
        check_create_arguments("database", args[4:])
        return one(invoke("create", "container", "create", *args), "create", OBJECT_ID)

    def inspect(value: str) -> Mapping[str, Any]:
        selected = identifier(value)
        raw = invoke("inspect", "container", "inspect", selected)
        try:
            found = strict_json(raw, maximum_bytes=RESPONSE_LIMIT)
        except ValueError:
            raise ValueError("matched_input:w5_diagnostic_engine_inspect_response") from None
        require_match(type(found) is list and len(found) == 1 and type(found[0]) is dict
                      and found[0].get("Id") == selected, "w5_diagnostic_engine_inspect_response")
        return found[0]

    def exact(operation: str, value: str, *flags: str) -> None:
        selected = identifier(value)
        observed = one(invoke(operation, "container", operation, *flags, selected), operation, OBJECT_ID)
        require_match(observed == selected, f"w5_diagnostic_engine_{operation}_identity")

    def wait(value: str) -> int:
        found = rows(invoke("wait", "container", "wait", identifier(value), timeout=wait_timeout), "wait")
        require_match(len(found) == 1 and re.fullmatch(r"0|[1-9][0-9]{0,2}", found[0]) is not None
                      and int(found[0]) <= 255, "w5_diagnostic_engine_wait_response")
        return int(found[0])

    def ids() -> set[str]:
        found = rows(invoke("list", "container", "ls", "--all", "--no-trunc", "--quiet"), "list")
        result = {identifier(row) for row in found}
        require_match(len(result) == len(found), "w5_diagnostic_engine_list_duplicate")
        return result

    def volume_create(mode: str) -> str:
        require_match(mode in MODES, "w5_diagnostic_engine_volume")
        name = f"{PREFIX}response-{mode}-{token_hex(16)}"
        observed = one(invoke("volume", "volume", "create", "--driver", "local", "--label",
                              f"org.common-lore-index.phase={phase}", name), "volume", VOLUME_NAME)
        require_match(observed == name, "w5_diagnostic_engine_volume_identity")
        return name

    def volume_remove(name: str) -> None:
        volume_mount(name)
        observed = one(invoke("volume", "volume", "rm", name), "volume", VOLUME_NAME)
        require_match(observed == name, "w5_diagnostic_engine_volume_identity")

    def census() -> tuple[frozenset[str], frozenset[str]]:
        """Names only; the engine's name filter is a substring match, so the prefix is re-checked here."""
        containers = rows(invoke("census", "container", "ls", "--all", "--no-trunc", "--filter", f"name={PREFIX}",
                                 "--format", "{{.Names}}"), "census")
        volumes = rows(invoke("census", "volume", "ls", "--quiet", "--filter", f"name={PREFIX}"), "census")
        return (frozenset(name.lstrip("/") for name in containers if name.lstrip("/").startswith(PREFIX)),
                frozenset(name for name in volumes if name.startswith(PREFIX)))

    callbacks: dict[str, Callable[..., Any]] = {
        "create": create, "create_database": create_database,
        "start": lambda value: exact("start", value), "wait": wait,
        "stop": lambda value: exact("stop", value, "--timeout", "10"), "inspect": inspect,
        "remove": lambda value: exact("rm", value), "ids": ids,
        "volume_create": volume_create, "volume_remove": volume_remove, "census": census,
    }
    require_match(tuple(callbacks) == OPERATIONS, "w5_diagnostic_engine_call_set")
    return MappingProxyType(callbacks)


def reserve_database_name() -> str:
    """``run_owned_database``'s ``reserve_name`` for the diagnostic database."""
    return f"{PREFIX}database-{token_hex(16)}"
