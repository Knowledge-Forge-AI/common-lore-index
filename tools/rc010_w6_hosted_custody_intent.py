"""Runner-owned labels recorded before the installed Rust probe starts."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import secrets

HEX40 = re.compile("[0-9a-f]{40}")
HEX64 = re.compile("[0-9a-f]{64}")
TOKEN = re.compile("[0-9a-f]{32}")
RUN_ID = re.compile("[1-9][0-9]{0,19}")
CONFIG = re.compile("sha256:[0-9a-f]{64}")


def label_prefix(candidate_tree: str, token: str) -> str:
    if not HEX40.fullmatch(candidate_tree) or not TOKEN.fullmatch(token):
        raise ValueError("invalid installed probe ownership identity")
    return f"org.common-lore-index.phase=rc010-rust-amd64-{candidate_tree[:12]}-{token}"


@dataclass(frozen=True, slots=True)
class RunnerBinding:
    run_id: str
    attempt: int
    candidate_merge: str
    candidate_tree: str
    probe_sha256: str
    guest_config: str
    postgres_config: str


def persist_custody_intent(path: Path, binding: RunnerBinding) -> str:
    """Persist the labels and allowed image config IDs before any create."""
    if not path.is_absolute() or path != path.resolve():
        raise ValueError("custody intent path must be canonical")
    if (not RUN_ID.fullmatch(binding.run_id) or type(binding.attempt) is not int or binding.attempt != 1
            or not HEX40.fullmatch(binding.candidate_merge) or not HEX64.fullmatch(binding.probe_sha256)
            or not CONFIG.fullmatch(binding.guest_config) or not CONFIG.fullmatch(binding.postgres_config)
            or binding.guest_config == binding.postgres_config):
        raise ValueError("invalid installed probe runner binding")
    token = secrets.token_hex(16)
    prefix = label_prefix(binding.candidate_tree, token)
    payload = {
        "schema": "cloe-rust-installed-runner-custody-intent-v1",
        "run_id": binding.run_id,
        "attempt": binding.attempt,
        "candidate_merge": binding.candidate_merge,
        "candidate_tree": binding.candidate_tree,
        "probe_sha256": binding.probe_sha256,
        "containers": {
            "guest": {"label": f"{prefix}-guest", "image_id": binding.guest_config},
            "postgres": {"label": f"{prefix}-postgres", "image_id": binding.postgres_config},
        },
    }
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    return token
