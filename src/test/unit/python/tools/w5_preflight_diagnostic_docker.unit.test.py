"""W5 recovery R5b3: an opt-in smoke test of the response-volume steps on a real Docker engine (plan-review F8).

Skipped unless ``CLOE_W5_DIAG_DOCKER_IMAGE`` names a local ``sha256:`` image id with ``/usr/local/bin/python3``
(``CLOE_W5_DIAG_DOCKER`` and ``CLOE_W5_DIAG_DOCKER_SOCKET`` override the CLI and the socket). It uses no cohort data.
Through the closed engine call set it creates a response volume, runs the init container, checks the created
container with ``check_diagnostic_guest`` on the engine's real inspection, removes it, then creates a verifier-shaped
container on the same volume and checks the volume rows. It removes every container and volume it created and
requires the ``cloe-w5-diag-`` census to be empty at the end, also on failure.
"""

import os
from pathlib import Path
import re

import pytest

from w5_native_role_host import HostRuntime
from w5_native_role_lifecycle import run_owned_role
from w5_preflight_diagnostic_controller import GuestOwner, guest_root
from w5_preflight_diagnostic_engine import bind_diagnostic_engine
from w5_preflight_diagnostic_render import check_diagnostic_guest, init_arguments, verifier_arguments

IMAGE = os.environ.get("CLOE_W5_DIAG_DOCKER_IMAGE", "")
DOCKER = Path(os.environ.get("CLOE_W5_DIAG_DOCKER", "/usr/local/bin/docker"))
SOCKET = Path(os.environ.get("CLOE_W5_DIAG_DOCKER_SOCKET", str(Path.home() / ".orbstack/run/docker.sock")))
PHASE = "w5-diagnostic-smoke"

pytestmark = pytest.mark.skipif(re.fullmatch(r"sha256:[0-9a-f]{64}", IMAGE) is None,
                                reason="opt-in: set CLOE_W5_DIAG_DOCKER_IMAGE to a local image id")


@pytest.fixture
def engine():
    bound = bind_diagnostic_engine(DOCKER, SOCKET, phase=PHASE, wait_timeout=120)
    assert bound["census"]() == (frozenset(), frozenset()), "stale cloe-w5-diag- resources; clean up first"
    created: list[str] = []

    def volume_create(mode: str) -> str:
        name = bound["volume_create"](mode)
        created.append(name)
        return name

    yield bound, volume_create
    for name in created:
        try:
            bound["volume_remove"](name)
        except Exception:
            pass
    assert bound["census"]() == (frozenset(), frozenset())


def _run(bound, kind: str, args: tuple[str, ...], check) -> None:
    _name, identifier = bound["create"](kind, args)
    exit_ = run_owned_role(identifier, image=IMAGE, phase=PHASE, inspect=bound["inspect"],
                           preflight=lambda row: check(row, identifier), start=bound["start"], wait=bound["wait"],
                           stop=bound["stop"], remove=bound["remove"], census=bound["ids"])
    assert exit_.permits_terminal_verification, exit_


def test_the_init_container_and_a_verifier_shape_on_a_real_engine(engine, tmp_path: Path) -> None:
    bound, volume_create = engine
    uid, gid = 1000, 1000
    runtime = HostRuntime(IMAGE, PHASE, uid, gid, "d" * 64)
    volume = volume_create("query")
    init = init_arguments(runtime, volume=volume)
    _run(bound, "init-query", init, lambda row, identifier: check_diagnostic_guest(
        row, kind="init", identifier=identifier, runtime=runtime, command=init[init.index("-I"):], mounts={},
        network="none", volume=volume))
    # A verifier-shaped container as the worker's uid:gid: the volume root is now its own 0700 directory.
    base = tmp_path.resolve()
    owner = GuestOwner(os.getuid(), os.getgid())
    mounts = {name: guest_root(base, name.strip("/"), owner) for name in ("/source", "/request", "/output")}
    for path in mounts.values():
        path.chmod(0o777 if path.name == "output" else 0o755)
    command = ("-I", "-B", "-c", "import os,stat;info=os.stat('/response');"
               f"assert (info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))==({uid},{gid},0o700);"
               "os.mkdir('/response/probe');os.rmdir('/response/probe')")
    args = verifier_arguments(runtime, command, mounts, volume=volume)
    _run(bound, "verifier-query", args, lambda row, identifier: _accept_bind_owner(row, identifier, runtime,
                                                                                    command, mounts, volume))


def _accept_bind_owner(row, identifier, runtime, command, mounts, volume) -> None:
    check_diagnostic_guest(row, kind="verifier", identifier=identifier, runtime=runtime, command=command,
                           mounts=mounts, network="none", volume=volume)
