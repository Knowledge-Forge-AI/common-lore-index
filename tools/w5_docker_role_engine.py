"""Bind W5 host callbacks to one explicitly selected local Docker endpoint."""

from pathlib import Path
import re
import subprocess

from retrieval_supplement_primitives import strict_json
from retrieval_w5_matched_inputs import require_match


OBJECT_ID = re.compile(r"[a-f0-9]{64}\Z")
RESPONSE_LIMIT = 1024 * 1024
GUEST_NAME = re.compile(r"cloe-w5-(rank|grade|model)-[a-f0-9]{32}\Z")
# The owner probe is never named as a study guest, so Docker inspection shows no rank or grade start before binding.
OWNER_PROBE_NAME = re.compile(r"cloe-w5-owner-probe-(rank|grade)-[a-f0-9]{32}\Z")


def bind_role_engine(docker, socket, *, verify_database, wait_timeout, run=subprocess.run, database_owner=False,
                     owner_probe=False):
    """Return scoped callbacks for the existing serial role owner.

    ``create`` accepts only study guest names, or with ``owner_probe`` only owner-probe names, never both.
    """
    require_match(isinstance(docker, Path), "w5_engine_binary")
    require_match(type(owner_probe) is bool and not (owner_probe and database_owner), "w5_engine_scope")
    names = OWNER_PROBE_NAME if owner_probe else GUEST_NAME
    require_match(docker.is_absolute() and isinstance(socket, Path) and socket.is_absolute(),
                  "w5_engine_local_endpoint")
    require_match(socket != Path("/") and ".." not in socket.parts
                  and not any(value in str(socket) for value in ("\n", "\r", "\0")), "w5_engine_local_endpoint")
    require_match(type(wait_timeout) is int and wait_timeout > 0, "w5_engine_wait_timeout")
    prefix = (str(docker), "--host", "unix://" + str(socket))

    def identifier(value):
        require_match(type(value) is str and OBJECT_ID.fullmatch(value) is not None, "w5_engine_identifier")
        return value

    def invoke(operation, *args, timeout=35):
        try:
            result = run((*prefix, *args), stdin=subprocess.DEVNULL, capture_output=True,
                         timeout=timeout, check=False)
        except (OSError, subprocess.SubprocessError):
            raise RuntimeError(f"w5_engine_{operation}_transport") from None
        if result.returncode != 0:
            raise RuntimeError(f"w5_engine_{operation}_failed")
        data = result.stdout
        require_match(type(data) is bytes and len(data) <= RESPONSE_LIMIT, f"w5_engine_{operation}_response")
        return data

    def lines(raw, operation):
        try:
            return raw.decode("ascii").splitlines()
        except UnicodeError:
            raise ValueError(f"w5_engine_{operation}_response") from None

    def exact_id(raw, operation):
        rows = lines(raw, operation)
        require_match(len(rows) == 1, f"w5_engine_{operation}_response")
        return identifier(rows[0])

    def create(args):
        require_match(type(args) is tuple and len(args) > 3 and args[0] == "--name" and type(args[1]) is str
                      and names.fullmatch(args[1]) is not None
                      and args[2:4] == ("--pull", "never"), "w5_engine_create_arguments")
        return exact_id(invoke("create", "container", "create", *args), "create")

    def create_database(args):
        require_match(type(args) is tuple and len(args) > 7 and args[0] == "--name"
                      and re.fullmatch(r"cloe-w5-database-[a-f0-9]{32}", args[1]) is not None
                      and args[2] == "--label" and args[4:6] == ("--pull", "never"),
                      "w5_engine_database_create_arguments")
        return exact_id(invoke("create", "container", "create", *args), "create")

    def inspect(value):
        selected = identifier(value)
        raw = invoke("inspect", "container", "inspect", selected)
        try:
            rows = strict_json(raw, maximum_bytes=RESPONSE_LIMIT)
        except ValueError:
            raise ValueError("w5_engine_inspect_response") from None
        require_match(type(rows) is list and len(rows) == 1 and type(rows[0]) is dict
                      and rows[0].get("Id") == selected, "w5_engine_inspect_response")
        return rows[0]

    def uses_exact_id(operation, value, *flags, timeout=35):
        selected = identifier(value)
        observed = exact_id(invoke(operation, "container", operation, *flags, selected, timeout=timeout),
                            operation)
        require_match(observed == selected, f"w5_engine_{operation}_identity")

    def wait(value):
        rows = lines(invoke("wait", "container", "wait", identifier(value), timeout=wait_timeout), "wait")
        require_match(len(rows) == 1 and re.fullmatch(r"0|[1-9][0-9]{0,2}", rows[0]) is not None
                      and int(rows[0]) <= 255, "w5_engine_wait_response")
        return int(rows[0])

    def census():
        rows = lines(invoke("list", "container", "ls", "--all", "--no-trunc", "--quiet"), "list")
        result = {identifier(row) for row in rows}
        require_match(len(result) == len(rows), "w5_engine_list_duplicate")
        return result

    callbacks = {
        "verify_database": verify_database, "create": create,
        "inspect": inspect, "wait": wait, "census": census,
        "start": lambda value: uses_exact_id("start", value),
        "stop": lambda value: uses_exact_id("stop", value, "--timeout", "10"),
        "remove": lambda value: uses_exact_id("rm", value),
    }
    if database_owner:
        callbacks["create_database"] = create_database
    return callbacks
