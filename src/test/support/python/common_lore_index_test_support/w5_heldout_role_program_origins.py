"""Fabricated role-program and model origins for the operational stager tests; no Docker, no network.

The rank origin is built by the real ``build_operational_rank_capsule`` over a synthetic checkout: the in-tree rank
entry template, role bootstrap and flat worker source files copied from this checkout, one tracked helper module,
and a synthetic role-source map whose rank census also names the installed members of a fabricated release wheel.
The grade origin is a small hand-built capsule with the same installed members. Both pass the in-tree
``verify_source`` reader, and the wheel passes ``w5_heldout_release_identity``. The model artifacts use the tiny
pin seam of ``retrieval_semantic_generator_artifacts``: ``patched_model_profile`` substitutes a tiny document for
the frozen one in the stager and the generated model staging, and keeps the frozen requirements text, so the
shared reviewed-model identity check (which derives requirements from the frozen profile) still binds.
"""

import base64
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import shutil
from typing import Any
from unittest.mock import patch
from zipfile import ZipFile

from retrieval_public_text_sources import worker_closure
from retrieval_semantic_generator_worker_contracts import WORKER_SOURCE_FILES
from retrieval_supplement_primitives import canonical_bytes
import retrieval_semantic_generator_artifacts as artifacts
import w5_generated_model_staging
import w5_heldout_role_programs
import w5_rank_entry_render as render

TOOLS = Path(render.__file__).resolve().parent
PINS_PATH = Path(artifacts.__file__).with_name(artifacts.PINS_FILENAME)
FROZEN_REQUIREMENTS = artifacts.derive_offline_requirements()
PRIVATE_MARKERS = ("OPERATIONAL_FIXTURE_PRIVATE_MARKER",)
DIST = "common_lore_index-0.1.0"
# Fabricated release wheel payload: a package module, one data-scheme member and the dist-info metadata.
WHEEL_MEMBERS = {
    "common_lore_index/__init__.py": b"FIXTURE_PACKAGE = 1\n",
    f"{DIST}.data/data/share/common-lore-index/fixture.sql": b"SELECT 1;\n",
    f"{DIST}.dist-info/METADATA": b"Name: common-lore-index\nVersion: 0.1.0\n",
}
RANK_HELPER = b"ROLE = 'rank'\n"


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


def record_hash(raw: bytes) -> str:
    return "sha256=" + base64.urlsafe_b64encode(sha256(raw).digest()).rstrip(b"=").decode("ascii")


def write_wheel(path: Path, members: Mapping[str, bytes] = WHEEL_MEMBERS, *, record: bytes | None = None) -> bytes:
    """Write a wheel whose RECORD binds every member; return the RECORD bytes."""
    if record is None:
        rows = [f"{name},{record_hash(raw)},{len(raw)}" for name, raw in members.items()]
        record = ("\n".join([*rows, f"{DIST}.dist-info/RECORD,,"]) + "\n").encode()
    with ZipFile(path, "w") as archive:
        for name, raw in members.items():
            archive.writestr(name, raw)
        archive.writestr(f"{DIST}.dist-info/RECORD", record)
    path.chmod(0o600)
    return record


def installed_members(record: bytes, members: Mapping[str, bytes] = WHEEL_MEMBERS) -> dict[str, bytes]:
    """The installed tree the release wheel unpacks to, keyed as capsule ``installed/`` members."""
    installed = {}
    for name, raw in members.items():
        relative = name.split("/", 2)[2] if name.startswith(f"{DIST}.data/data/") else name
        installed["installed/" + relative] = raw
    installed[f"installed/{DIST}.dist-info/RECORD"] = record
    return installed


def synthetic_checkout(root: Path) -> Path:
    """The files the operational rank render reads, copied from this checkout, plus one tracked helper."""
    repo = root / "checkout"
    (repo / "tools" / "w5_role_templates").mkdir(parents=True)
    for name in (*(f"tools/{name}" for name in WORKER_SOURCE_FILES), render.TEMPLATE, render.BOOTSTRAP):
        shutil.copyfile(TOOLS.parent / name, repo / name)
    (repo / "tools" / "rank_helper.py").write_bytes(RANK_HELPER)
    return repo


def synthetic_map(installed: Mapping[str, bytes], *, entry_sha256: str = "0" * 64) -> bytes:
    """A role-source map whose rank census is the entry, the tracked helper and the installed members."""
    helper = {"sha256": sha(RANK_HELPER), "tracked_origin": "tools/rank_helper.py"}
    rank: dict[str, dict[str, str]] = {render.ENTRY: {"artifact_source": "rendered_entry", "sha256": entry_sha256},
                                       "tools/rank_helper.py": helper}
    rank |= {name: {"artifact_source": "release_wheel", "sha256": sha(raw)} for name, raw in installed.items()}
    manifest = canonical_bytes({member: "sha256:" + row["sha256"] for member, row in rank.items()})
    roles = {"rank": rank, "grade": {"tools/rank_helper.py": helper}, "owner": {"tools/rank_helper.py": helper},
             "model": {"rank_helper.py": helper}}
    pins = dict.fromkeys(("grade", "owner", "model"), "0" * 64) | {"rank": sha(manifest)}
    value = {"base_head": "0" * 40, "manifest_sha256": pins, "roles": roles, "schema": "cloe-w5-role-source-map-v1"}
    return json.dumps(value, indent=2, sort_keys=True).encode() + b"\n"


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
    """The origins' envelope pins (``sha256:``-prefixed), the record's control digests and release files."""

    pins: dict[str, str]
    rank_receipt_sha256: str
    grade_receipt_sha256: str
    rank_auxiliary_sha256: str
    document: dict[str, Any]
    worker_source_closure: dict[str, str]
    checkout: Path
    map_raw: bytes
    wheel_path: Path
    installed: Path

    def artifacts_record(self, capsules_root: Path, model_root: Path) -> dict[str, str]:
        return {"capsules_root": str(capsules_root), "model_root": str(model_root),
                "rank_runtime_receipt_sha256": "sha256:" + self.rank_receipt_sha256,
                "grade_runtime_receipt_sha256": "sha256:" + self.grade_receipt_sha256,
                "rank_auxiliary_sha256": "sha256:" + self.rank_auxiliary_sha256}

    def release_record(self, archive_path: Path) -> dict[str, str]:
        return {"archive_sha256": self.pins["oci_archive"], "wheel_sha256": self.pins["release_wheel"],
                "archive_path": str(archive_path), "wheel_path": str(self.wheel_path)}

    def rank_source(self) -> w5_heldout_role_programs.RankSourceInputs:
        return w5_heldout_role_programs.RankSourceInputs(self.checkout, self.map_raw, sha(self.map_raw))


def build_role_program_origins(
    capsules_root: Path, model_root: Path, *, attempt_id: str, oci_archive: str, work_root: Path,
) -> RoleProgramOrigins:
    """Write the rank and grade capsules, the worker and tiny artifacts, a synthetic checkout and a wheel."""
    work_root = work_root.resolve()
    work_root.mkdir(mode=0o700, exist_ok=True)
    document = tiny_document(model_root / "artifacts")
    profile = artifacts._verify_artifact_directory_with_document(model_root / "artifacts", document)
    model = profile.source_identity_sha256.removeprefix("sha256:")
    requirements = sha(FROZEN_REQUIREMENTS.encode())
    wheel_path = work_root / f"{DIST}-py3-none-any.whl"
    installed = installed_members(write_wheel(wheel_path))
    release_wheel = sha(wheel_path.read_bytes())
    installed_root = work_root / "installed"
    _write(installed_root, {name.removeprefix("installed/"): raw for name, raw in installed.items()})
    receipts = {
        "rank": canonical_bytes({"artifact_profile_sha256": model, "release_wheel_sha256": release_wheel,
                                 "requirements_sha256": requirements, "role": "rank",
                                 "runtime_archive_sha256": oci_archive}),
        "grade": canonical_bytes({"artifact_profile_sha256": None, "release_wheel_sha256": release_wheel,
                                  "requirements_sha256": None, "role": "grade", "runtime_archive_sha256": oci_archive}),
    }
    checkout = synthetic_checkout(work_root)
    map_raw = synthetic_map(installed)
    report = render.build_operational_rank_capsule(
        checkout, map_raw, expected_map_sha256=sha(map_raw), installed=installed_root,
        runtime_receipt=receipts["rank"], output=capsules_root.resolve() / "rank", attempt_id=attempt_id,
        private_markers=PRIVATE_MARKERS,
    )
    grade = {"entry/grade.py": f"RECEIPT = '{sha(receipts['grade'])}'\n".encode(),
             "tools/grade_helper.py": b"ROLE = 'grade'\n"} | installed
    grade_manifest = _manifest(grade)
    _write(capsules_root / "grade" / "source", grade)
    _write(capsules_root / "grade" / "controls", {"role-source-manifest.json": grade_manifest,
                                                  "role-runtime.json": receipts["grade"]})
    worker = {"retrieval_semantic_generator_worker.py": b"WORKER = 'fixture'\n", "worker_helper.py": b"HELPER = 1\n"}
    worker_manifest = _manifest(worker)
    _write(model_root / "source", worker)
    (model_root / "worker-source-manifest.json").write_bytes(worker_manifest)
    pins = {"rank_source": "sha256:" + report["source_manifest_sha256"],
            "rank_command_shape": report["rank_command_shape"], "grade_source": "sha256:" + sha(grade_manifest),
            "model_source_manifest": "sha256:" + sha(worker_manifest), "model": "sha256:" + model,
            "model_requirements": "sha256:" + requirements, "oci_archive": "sha256:" + oci_archive,
            "release_wheel": "sha256:" + release_wheel}
    closure = dict(worker_closure(checkout).digests)
    return RoleProgramOrigins(pins, sha(receipts["rank"]), sha(receipts["grade"]), report["rank_auxiliary_sha256"],
                              document, closure, checkout, map_raw, wheel_path, installed_root)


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
