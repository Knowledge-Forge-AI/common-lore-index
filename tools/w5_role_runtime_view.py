"""Read the actual guest command and the independently pinned host runtime receipt."""

from dataclasses import dataclass
import os
from pathlib import Path

from retrieval_body_study_files import read_member
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_rank_plan import PLAN_LIMIT, decode_plan_fields
from w5_role_command_envelope import PLACEHOLDER, role_command_template_sha256
from w5_role_entry_controls import decode_entry_args


RUNTIME_RECEIPT_MEMBER = "role-runtime.json"
PROC_COMMAND_LIMIT = 128 * 1024


@dataclass(frozen=True, slots=True)
class HostRuntimeReceipt:
    role: str
    runtime_archive_sha256: str
    release_wheel_sha256: str
    artifact_profile_sha256: str | None
    requirements_sha256: str | None


def read_native_command(proc_command=Path("/proc/self/cmdline")):
    """Match the command boundary used by the native custody observers."""
    with proc_command.open("rb") as stream:
        raw = stream.read(PROC_COMMAND_LIMIT + 1)
    require_match(0 < len(raw) <= PROC_COMMAND_LIMIT and raw.endswith(b"\0"), "w5_guest_native_command")
    fields = raw[:-1].split(b"\0")
    require_match(bool(fields[0]) and all(fields[1:]), "w5_guest_native_command")
    return tuple(os.fsdecode(arg) for arg in fields[1:])


def bind_runtime_view(root, role, argv, command, *, bootstrap_sha256, runtime_receipt_sha256):
    """Use real argv/source and reread the capsule-pinned host attestation on demand."""
    args = decode_entry_args(role, argv, command, bootstrap_sha256)
    normalized = (*command[:11], PLACEHOLDER, *command[12:])
    command_pin = role_command_template_sha256(normalized)
    source_pin = digest_value(args.source_sha256[7:])
    expected_receipt = "sha256:" + digest_value(runtime_receipt_sha256)

    def read():
        raw = read_member(root, RUNTIME_RECEIPT_MEMBER, max_bytes=PLAN_LIMIT, expected_sha256=expected_receipt)
        receipt = HostRuntimeReceipt(**decode_plan_fields(raw, HostRuntimeReceipt, "w5_guest_runtime_receipt"))
        require_match(receipt.role == role
                      and (receipt.artifact_profile_sha256 is not None) == (role == "rank")
                      and (receipt.requirements_sha256 is not None) == (role == "rank"), "w5_guest_runtime_role")
        for pin in (receipt.runtime_archive_sha256, receipt.release_wheel_sha256,
                    receipt.artifact_profile_sha256, receipt.requirements_sha256):
            if pin is not None:
                require_match(digest_value(pin) == pin, "w5_guest_runtime_digest")
        require_match(receipt.runtime_archive_sha256 is not None and receipt.release_wheel_sha256 is not None,
                      "w5_guest_runtime_digest")
        return receipt

    return source_pin, command_pin, read
