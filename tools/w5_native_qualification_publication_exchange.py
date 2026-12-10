"""Exchange the generated publication before admitting the runtime reservation."""

from pathlib import Path

from w5_native_qualification_pin import CONTROL_ROOT, await_pin
from w5_native_qualification_transport import copy_runtime_handoff, publication_frame

APPROVAL_MOUNT = Path("/inputs/approval")


def publication_exchange(observation, *, private_approval, emit, timeout):
    """Emit one observation and accept only its pinned reply in supervisor custody."""
    CONTROL_ROOT.mkdir(mode=0o700)
    private_approval.mkdir(mode=0o700)
    emit(publication_frame(observation) + b"\n")
    approval_pin = await_pin(timeout=timeout)
    return copy_runtime_handoff(
        APPROVAL_MOUNT, private_approval, observation=observation, expected_approval_sha256=approval_pin,
    )
