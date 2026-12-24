"""Join the installed Rust guest result to an independently selected hosted attempt."""

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import stat
from zipfile import BadZipFile, ZipFile

from ci.d12_hosted_evidence import validate_sealed_d12_evidence
from rc010_w6_wheel_payload_identity import authenticate
from retrieval_supplement_primitives import strict_json

MEMBER = "rust-installed-guest-receipt.json"
MAX_BYTES = 128 * 1024
HEX40 = re.compile(r"[a-f0-9]{40}")
HEX64 = re.compile(r"[a-f0-9]{64}")
DECIMAL_ID = re.compile(r"[1-9][0-9]{0,19}")


class InstalledEvidenceError(ValueError):
    """Public-safe evidence refusal."""


def require(condition: object, reason: str) -> None:
    if not condition:
        raise InstalledEvidenceError(reason)


@dataclass(frozen=True, slots=True)
class HostedCandidate:
    repository: str
    run_id: str
    attempt: int
    base: str
    staging: str
    merge: str
    tree: str

    def artifact_name(self) -> str:
        return f"cloe-rust-installed-amd64-{self.run_id}-a{self.attempt}-{self.merge}"


@dataclass(frozen=True, slots=True)
class ArtifactOrigin:
    """Facts checked by the caller against the GitHub artifact and run APIs."""

    repository: str
    run_id: str
    name: str
    digest: str
    expired: bool


@dataclass(frozen=True, slots=True)
class InstalledPins:
    """Frozen local selections for the probe, images and portable wheel."""

    probe_sha256: str
    guest_manifest: str
    guest_config: str
    profile_sha256: str
    postgres_manifest: str
    postgres_config: str
    package_payload_sha256: str


def _verified_member(archive: bytes, expected_digest: str) -> bytes:
    require(type(archive) is bytes and 0 < len(archive) <= MAX_BYTES, "installed_artifact_archive_size")
    require(expected_digest == "sha256:" + sha256(archive).hexdigest(), "installed_artifact_archive_digest")
    try:
        with ZipFile(BytesIO(archive)) as wrapped:
            records = wrapped.infolist()
            require(len(records) == 1 and records[0].filename == MEMBER and not wrapped.comment,
                    "installed_artifact_member_census")
            item = records[0]
            kind = stat.S_IFMT(item.external_attr >> 16)
            require(not item.is_dir() and not item.flag_bits & 1 and kind in (0, stat.S_IFREG)
                    and 0 < item.file_size <= MAX_BYTES, "installed_artifact_member_shape")
            member = wrapped.read(item)
    except (BadZipFile, RuntimeError, OSError, NotImplementedError):
        raise InstalledEvidenceError("installed_artifact_archive") from None
    return member


def verify_installed_guest(
    target: HostedCandidate, pins: InstalledPins, *,
    d12: Mapping[str, object], raw_archive: bytes, origin: ArtifactOrigin,
    wheel: Path, package_payload_manifest: bytes,
) -> dict[str, object]:
    """Validate exact candidate, ABI, installed outcomes, cleanup, and physical wheel."""
    require(type(target) is HostedCandidate and type(pins) is InstalledPins and type(origin) is ArtifactOrigin,
            "installed_evidence_input_shape")
    require(type(target.attempt) is int and target.attempt == 1 and type(target.run_id) is str
            and DECIMAL_ID.fullmatch(target.run_id) and type(target.repository) is str and bool(target.repository)
            and all(type(value) is str and HEX40.fullmatch(value)
                    for value in (target.base, target.staging, target.merge, target.tree)),
            "installed_candidate_shape")
    require(not validate_sealed_d12_evidence(d12, require_positive_qualification=True), "installed_d12_evidence")
    pr = d12["pr_binding"]
    if not isinstance(pr, dict):
        raise InstalledEvidenceError("installed_same_attempt")
    require((pr["repository"], pr["run_id"], pr["run_attempt"], pr["candidate_base_parent"],
             pr["candidate_head_parent"], pr["candidate_sha"], pr["candidate_tree"])
            == (target.repository, target.run_id, target.attempt, target.base, target.staging, target.merge, target.tree),
            "installed_same_attempt")
    require((origin.repository, origin.run_id, origin.name, origin.expired)
            == (target.repository, target.run_id, target.artifact_name(), False)
            and origin.expired is False, "installed_artifact_origin")
    member = _verified_member(raw_archive, origin.digest)
    try:
        envelope = strict_json(member, maximum_bytes=MAX_BYTES)
    except (TypeError, ValueError, RecursionError):
        raise InstalledEvidenceError("installed_artifact_json") from None
    require(type(envelope) is dict and set(envelope) == {"schema", "probe_sha256", "receipt"}
            and envelope["schema"] == "cloe-rust-installed-hosted-envelope-v1"
            and HEX64.fullmatch(pins.probe_sha256) and envelope["probe_sha256"] == pins.probe_sha256,
            "installed_probe_binding")
    receipt = envelope["receipt"]
    expected = {
        "schema": "cloe-rust-server-installed-guest-qualification-v1", "status": "passed",
        "candidate_head": target.merge, "candidate_tree": target.tree, "candidate_source_parent": target.staging,
        "platform": "linux/amd64", "guest_manifest": pins.guest_manifest, "guest_config": pins.guest_config,
        "guest_python": "3.13.18", "profile_sha256": pins.profile_sha256,
        "postgres_version": "16.15", "postgres_manifest": pins.postgres_manifest, "observed_spans": [1, 2],
    }
    require(type(receipt) is dict and all(receipt.get(key) == value for key, value in expected.items())
            and type(receipt.get("observed_spans")) is list
            and all(type(item) is int for item in receipt["observed_spans"])
            and receipt.get("guest_machine") in ("x86_64", "amd64")
            and receipt.get("postgres_image_id") in (pins.postgres_manifest, pins.postgres_config),
            "installed_native_identity")
    outcomes = (
        "owned_cleanup", "refusal_preserved_current", "stale_run_refused", "deleted_item_absent",
        "portable_history_refused", "missing_credentials_refused", "ambient_route_refused",
        "read_status_readback", "configured_home_maintenance", "graph_identity_persisted",
    )
    require(all(receipt.get(key) is True for key in outcomes), "installed_observations")
    counts = {"accepted_publications": 3, "container_image_volume_network_residue": 0,
              "image_pulls": 0, "application_builds": 0, "wheel_transfers": 0}
    require(set(receipt) == set(expected) | set(outcomes) | set(counts) | {"guest_machine", "postgres_image_id", "wheel_sha256"},
            "installed_receipt_census")
    require(all(type(receipt.get(key)) is int and receipt[key] == count for key, count in counts.items()),
            "installed_accounting")
    wheel_sha = authenticate(wheel, package_payload_manifest, pins.package_payload_sha256, target.tree)
    require(receipt.get("wheel_sha256") == wheel_sha, "installed_physical_wheel")
    return {"run_id": target.run_id, "run_attempt": target.attempt, "candidate_sha": target.merge,
            "candidate_tree": target.tree, "guest_manifest": pins.guest_manifest,
            "artifact_sha256": origin.digest.removeprefix("sha256:"), "wheel_sha256": wheel_sha,
            "installed_amd64_guest_qualified": True}
