"""Prepare the installed-probe artifact after its owned run closes."""

from collections.abc import Mapping
from hashlib import sha256
import json

from rc010_w6_hosted_installed_evidence import (
    HEX64, MAX_BYTES, HostedCandidate, InstalledEvidenceError, InstalledPins, require,
)
from retrieval_supplement_primitives import strict_json


def _record(raw: bytes) -> dict:
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "installed_raw_size")
    try:
        record = strict_json(raw, maximum_bytes=MAX_BYTES)
    except (ValueError, TypeError, RecursionError):
        raise InstalledEvidenceError("installed_raw_json") from None
    require(type(record) is dict, "installed_raw_shape")
    return record


def seal_hosted_receipt(
    candidate: HostedCandidate,
    pins: InstalledPins,
    *,
    probe: bytes,
    admitted_wheel_sha256: str,
    intent: bytes,
    result: bytes,
    probe_exit: int,
    outer_cleanup_verified: bool,
) -> bytes:
    """Join the runner-owned intent and success receipt to the authorized inputs.

    The runner provides the execution outcome and its cleanup observation.
    The independent post-download verifier still validates the full result.
    """
    require(type(probe_exit) is int and probe_exit == 0, "installed_process_exit")
    require(outer_cleanup_verified is True, "installed_outer_cleanup")
    require(sha256(probe).hexdigest() == pins.probe_sha256, "installed_probe_binding")
    require(type(admitted_wheel_sha256) is str and HEX64.fullmatch(admitted_wheel_sha256),
            "installed_admitted_wheel")
    bindings: Mapping[str, str] = {
        "candidate_head": candidate.merge,
        "candidate_tree": candidate.tree,
        "candidate_source_parent": candidate.staging,
        "platform": "linux/amd64",
        "guest_manifest": pins.guest_manifest,
        "guest_config": pins.guest_config,
        "profile_sha256": pins.profile_sha256,
        "wheel_sha256": admitted_wheel_sha256,
        "postgres_image_id": pins.postgres_config,
        "postgres_manifest": pins.postgres_manifest,
    }
    require(_record(intent) == dict(bindings, schema="cloe-rust-server-installed-guest-qualification-intent-v1"),
            "installed_intent_binding")
    receipt = _record(result)
    require(receipt.get("schema") == "cloe-rust-server-installed-guest-qualification-v1"
            and receipt.get("status") == "passed" and receipt.get("owned_cleanup") is True
            and all(receipt.get(key) == expected for key, expected in bindings.items()),
            "installed_result_binding")
    payload = json.dumps({
        "schema": "cloe-rust-installed-hosted-envelope-v1",
        "probe_sha256": pins.probe_sha256,
        "receipt": receipt,
    }, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"
    require(len(payload) <= MAX_BYTES, "installed_envelope_size")
    return payload
