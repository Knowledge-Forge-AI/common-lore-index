"""Fabricated role-program and model origins for the operational stager tests; no Docker, no network.

The capsules pass the in-tree ``verify_source`` and ``verify_capsule`` readers. The model artifacts use the tiny
pin seam of ``retrieval_semantic_generator_artifacts``: ``patched_model_profile`` substitutes a tiny document for
the frozen one in the stager and the generated model staging, and keeps the frozen requirements text, so the
shared reviewed-model identity check (which derives requirements from the frozen profile) still binds.
"""

from collections.abc import Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

from retrieval_supplement_primitives import canonical_bytes
import retrieval_semantic_generator_artifacts as artifacts
import w5_generated_model_staging
import w5_heldout_role_programs

PINS_PATH = Path(artifacts.__file__).with_name(artifacts.PINS_FILENAME)
FROZEN_REQUIREMENTS = artifacts.derive_offline_requirements()


def sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _manifest(members: Mapping[str, bytes]) -> bytes:
    return json.dumps({name: "sha256:" + sha(raw) for name, raw in members.items()}, sort_keys=True,
                      separators=(",", ":")).encode()


def _write(root: Path, members: Mapping[str, bytes]) -> None:
    for name, raw in members.items():
        path = root / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_bytes(raw)


def tiny_document(root: Path) -> dict[str, Any]:
    """Write a one-wheel, one-file artifact tree under ``root`` and return its tiny pin document."""
    pins = json.loads(PINS_PATH.read_text(encoding="utf-8"))
    wheel, model_file = dict(pins["packages"][0]), dict(pins["model"]["files"][0])
    wheel_bytes, model_bytes = b"tiny wheel fixture\n", b"tiny model fixture\n"
    wheel.update(sha256=sha(wheel_bytes), size=len(wheel_bytes))
    model_file.update(sha256=sha(model_bytes), size=len(model_bytes))
    pins["packages"], pins["model"]["files"] = [wheel], [model_file]
    pins["artifact_bytes_verified"] = len(wheel_bytes) + len(model_bytes)
    _write(root, {"wheels/" + wheel["filename"]: wheel_bytes, model_file["path"]: model_bytes})
    return pins


@dataclass(frozen=True)
class RoleProgramOrigins:
    """The origins' envelope pins (``sha256:``-prefixed) and the record's control digests."""

    pins: dict[str, str]
    rank_receipt_sha256: str
    grade_receipt_sha256: str
    rank_auxiliary_sha256: str
    document: dict[str, Any]

    def artifacts_record(self, capsules_root: Path, model_root: Path) -> dict[str, str]:
        return {"capsules_root": str(capsules_root), "model_root": str(model_root),
                "rank_runtime_receipt_sha256": "sha256:" + self.rank_receipt_sha256,
                "grade_runtime_receipt_sha256": "sha256:" + self.grade_receipt_sha256,
                "rank_auxiliary_sha256": "sha256:" + self.rank_auxiliary_sha256}


def build_role_program_origins(
    capsules_root: Path, model_root: Path, *, attempt_id: str, worker_source_closure: Mapping[str, str],
    oci_archive: str, release_wheel: str,
) -> RoleProgramOrigins:
    """Write rank and grade capsules under ``capsules_root`` and the worker and tiny artifacts under ``model_root``."""
    document = tiny_document(model_root / "artifacts")
    profile = artifacts._verify_artifact_directory_with_document(model_root / "artifacts", document)
    model = profile.source_identity_sha256.removeprefix("sha256:")
    requirements = sha(FROZEN_REQUIREMENTS.encode())
    receipts = {
        "rank": canonical_bytes({"artifact_profile_sha256": model, "release_wheel_sha256": release_wheel,
                                 "requirements_sha256": requirements, "role": "rank",
                                 "runtime_archive_sha256": oci_archive}),
        "grade": canonical_bytes({"artifact_profile_sha256": None, "release_wheel_sha256": release_wheel,
                                  "requirements_sha256": None, "role": "grade", "runtime_archive_sha256": oci_archive}),
    }
    auxiliary = canonical_bytes({"attempt_id": attempt_id, "private_markers": [],
                                 "worker_source_closure": dict(worker_source_closure)})
    entries = {
        "rank": f"RECEIPT = '{sha(receipts['rank'])}'\nAUXILIARY = '{sha(auxiliary)}'\n".encode(),
        "grade": f"RECEIPT = '{sha(receipts['grade'])}'\n".encode(),
    }
    sources = {}
    for role in ("rank", "grade"):
        members = {f"entry/{role}.py": entries[role], f"tools/{role}_helper.py": f"ROLE = '{role}'\n".encode()}
        manifest = _manifest(members)
        _write(capsules_root / role / "source", members)
        controls = {"role-source-manifest.json": manifest, "role-runtime.json": receipts[role]}
        if role == "rank":
            controls["rank-auxiliary.json"] = auxiliary
        _write(capsules_root / role / "controls", controls)
        sources[role] = "sha256:" + sha(manifest)
    worker = {"retrieval_semantic_generator_worker.py": b"WORKER = 'fixture'\n", "worker_helper.py": b"HELPER = 1\n"}
    worker_manifest = _manifest(worker)
    _write(model_root / "source", worker)
    (model_root / "worker-source-manifest.json").write_bytes(worker_manifest)
    pins = {"rank_source": sources["rank"], "grade_source": sources["grade"],
            "model_source_manifest": "sha256:" + sha(worker_manifest), "model": "sha256:" + model,
            "model_requirements": "sha256:" + requirements}
    return RoleProgramOrigins(pins, sha(receipts["rank"]), sha(receipts["grade"]), sha(auxiliary), document)


@contextmanager
def patched_model_profile(document: Mapping[str, Any]) -> Iterator[None]:
    """Verify artifact trees against the tiny document; derive the frozen requirements text."""

    def verify(root: Path):
        return artifacts._verify_artifact_directory_with_document(root, document)

    with ExitStack() as stack:
        for module in (w5_heldout_role_programs, w5_generated_model_staging):
            stack.enter_context(patch.object(module, "verify_artifact_directory", verify))
            stack.enter_context(patch.object(module, "derive_offline_requirements",
                                             lambda profile=None: FROZEN_REQUIREMENTS))
        yield
