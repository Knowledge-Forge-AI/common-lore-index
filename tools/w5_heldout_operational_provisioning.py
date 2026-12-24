"""Bind the launch manifest's provisioning record to this checkout and the reviewed runtime envelope.

The record names the reviewed operational inputs the provisioner stages: the private role root, the role and
model bootstrap digests, the role source manifests, the release archive and wheel, the model pins, the worker
source closure and the owner-measurement probe. v2 adds the catalog publisher's inputs: the sealed cohort
commitment (which must equal the envelope's ``input_commitment`` pin), the private ``cohort_inputs`` directory
(stat only before the spend: never listed or read), a private empty publisher work root and the absolute
``nsenter`` and ``psql`` paths. v3 (CALLER5) adds ``artifacts``: the private ``capsules_root`` and ``model_root``
origins the operational role-program stager (``w5_heldout_role_programs``) installs from, and the digests of the
two role runtime receipts and the rank auxiliary. v4 (CALLER6, finding c) adds ``release.archive_path`` and
``release.wheel_path``: the absolute PostgreSQL runtime archive and release wheel files the run uses (regular,
opened without following a link, not group- or other-writable, outside any qualification home). Their bytes are
verified against the ``oci_archive`` and ``release_wheel`` pins directly (``w5_heldout_release_identity``), by the
provisioner and the role-program stager, before the spend. v5 (W5 recovery R3a, ADR 0244, spec section 3.3) adds
``evidence_root``: the fresh, empty, private directory the sequential supervisor persists the rank journal and its
event chain into before teardown, outside every other root and any qualification home; the caller re-reads only
those copies after teardown. ``load_operational_provisioning`` checks its shape, hashes the
bootstrap and probe bytes of this clean checkout against it and reads the publication program's digests there.
``verify_reviewed_provisioning`` requires a v2 envelope, compares every reviewed input with the envelope pins
(including ``publication_inputs``, recomputed from the commitment and the program) and runs the shared model
identity check; both run before the primary slot is spent, and any mismatch refuses with its own code. The
record never carries catalog bytes, a rank-plan digest or a grade-plan digest. Cohort-neutral: no test support
and no qualification module is imported.
"""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields as dataclass_fields
import os
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_public_text_sources import closure_identity
from retrieval_supplement_primitives import check_keys, digest_json
from retrieval_w5_matched_inputs import InputCommitment, digest_value, require_match
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_model_admission import require_reviewed_model
from w5_heldout_native_owner import HeldOutDatabasePlan
from w5_heldout_operational_caller import _refuse_qualification_home
from w5_heldout_publication_inputs import publication_inputs_sha256, read_publication_program
from w5_heldout_release_identity import open_release_file
from w5_heldout_reviewed_runtime import RUNTIME_SCHEMA_V2, ReviewedRuntime
from w5_heldout_role_staging import ReleaseInputs
from w5_native_control_issuer import RoleProgram
from w5_native_model_runner import ModelInputPins

PROVISIONING_SCHEMA = "cloe-w5-heldout-operational-provisioning-v5"
_FIELDS = ("schema", "attempt_id", "catalog_identity", "roles_root", "programs", "release", "model",
           "worker_source_closure", "ownership_probe_sha256", "input_commitment", "cohort_inputs", "work_root",
           "publisher", "artifacts", "evidence_root")
_ARTIFACT_FIELDS = ("capsules_root", "model_root", "rank_runtime_receipt_sha256", "grade_runtime_receipt_sha256",
                    "rank_auxiliary_sha256")
_PUBLISHER_FIELDS = ("nsenter", "psql")
_PROGRAM_FIELDS = ("bootstrap_sha256", "rank_source_manifest_sha256", "grade_source_manifest_sha256")
_RELEASE_FIELDS = ("archive_sha256", "wheel_sha256", "archive_path", "wheel_path")
_MODEL_FIELDS = ("bootstrap_sha256", "source_manifest_sha256", "requirements_sha256", "artifact_profile_sha256")
# Reviewed checkout members whose exact bytes the provisioner hands to guests or probes.
ROLE_BOOTSTRAP = "tools/w5_role_source_bootstrap.py"
MODEL_BOOTSTRAP = "tools/w5_model_worker_preimport.py"
OWNERSHIP_PROBE = "tools/w5_generated_guest_ownership_probe.py"
_SOURCE_LIMIT = 256 * 1024


@dataclass(frozen=True, slots=True)
class RoleArtifacts:
    """Private origins of the pinned role programs and model, and the per-role control digests (bare hex)."""

    capsules_root: Path
    model_root: Path
    runtime_receipt_sha256: Mapping[str, str]
    rank_auxiliary_sha256: str


@dataclass(frozen=True, slots=True)
class OperationalProvisioning:
    """Reviewed operational inputs the provisioner stages; the reviewed envelope pins each downstream."""

    roles_root: Path
    catalog_identity: str
    programs: Mapping[str, RoleProgram]
    release: ReleaseInputs
    model_bootstrap: bytes
    model_pins: ModelInputPins
    worker_source_closure: Mapping[str, str]
    attempt_id: str
    input_commitment: InputCommitment
    cohort_inputs: Path
    cohort_inputs_identity: tuple[int, int]
    work_root: Path
    nsenter: Path
    psql: Path
    artifacts: RoleArtifacts
    publication_program: Mapping[str, str]
    archive_path: Path
    wheel_path: Path
    evidence_root: Path


@dataclass(frozen=True, slots=True)
class LoadedProvisioning:
    """The bound provisioning and its owner-measurement probe."""

    provisioning: OperationalProvisioning
    ownership_probe: bytes
    ownership_probe_sha256: str


def _pin(value: object, code: str) -> str:
    """A ``sha256:``-prefixed record digest, returned bare."""
    require_match(type(value) is str and str(value).startswith("sha256:"), code)
    return digest_value(str(value).removeprefix("sha256:"))


def _closure(value: object) -> Mapping[str, str]:
    require_match(isinstance(value, dict) and 0 < len(value) <= 4096, "w5_heldout_provisioning_worker_closure")
    assert isinstance(value, dict)
    for name, digest in value.items():
        path = PurePosixPath(name) if type(name) is str else None
        require_match(path is not None and not path.is_absolute() and str(path) == name
                      and ".." not in path.parts, "w5_heldout_provisioning_worker_closure")
        _pin(digest, "w5_heldout_provisioning_worker_closure")
    return MappingProxyType(dict(sorted(value.items())))


def _roles_root(value: object, avoid: tuple[Path, ...]) -> Path:
    require_match(type(value) is str and Path(str(value)).is_absolute(), "w5_heldout_provisioning_roles_root")
    root = Path(str(value))
    _refuse_qualification_home(root)
    backing = private_authority_backing(root)
    require_match(not any(backing.overlaps(private_authority_backing(path)) for path in avoid),
                  "w5_heldout_provisioning_roles_root_overlap")
    return root


def _private_root(value: object, avoid: tuple[Path, ...], code: str) -> tuple[Path, tuple[int, int]]:
    """A private directory outside every other root and any qualification home; stat only, never listed."""
    require_match(type(value) is str and Path(str(value)).is_absolute(), code)
    root = Path(str(value))
    _refuse_qualification_home(root)
    backing = private_authority_backing(root)
    require_match(not any(backing.overlaps(private_authority_backing(path)) for path in avoid), code + "_overlap")
    return root, backing.identity


def _tool(value: object, name: str) -> Path:
    require_match(type(value) is str and Path(str(value)).is_absolute() and Path(str(value)).name == name,
                  "w5_heldout_provisioning_publisher")
    return Path(str(value))


def _release_file(value: object, code: str) -> Path:
    """An absolute release file outside any qualification home; its bytes are checked against the pins later."""
    require_match(type(value) is str and Path(str(value)).is_absolute(), code)
    path = Path(str(value))
    _refuse_qualification_home(path)
    open_release_file(path, code).close()
    return path


def _source(repo: Path, member: str, expected: str, code: str) -> bytes:
    try:
        return read_member(repo, member, max_bytes=_SOURCE_LIMIT, expected_sha256="sha256:" + expected)
    except (OSError, ValueError):
        require_match(False, code)
        raise AssertionError("unreachable") from None


def load_operational_provisioning(
    record: object, *, plan: HeldOutDatabasePlan, repo: Path, avoid: tuple[Path, ...],
) -> LoadedProvisioning:
    """Bind the record to the owner plan and this checkout's reviewed bootstrap and probe bytes."""
    require_match(type(plan) is HeldOutDatabasePlan and isinstance(repo, Path) and repo.is_absolute(),
                  "w5_heldout_provisioning_scope")
    fields: dict[str, Any] = check_keys(record, _FIELDS, "w5_heldout_provisioning")
    require_match(fields["schema"] == PROVISIONING_SCHEMA, "w5_heldout_provisioning_schema")
    require_match(fields["attempt_id"] == plan.phase, "w5_heldout_provisioning_phase")
    catalog = "sha256:" + _pin(fields["catalog_identity"], "w5_heldout_provisioning_catalog_identity")
    roles_root = _roles_root(fields["roles_root"], avoid)
    commitment = InputCommitment(**check_keys(fields["input_commitment"],
                                              tuple(field.name for field in dataclass_fields(InputCommitment)),
                                              "w5_heldout_provisioning_input_commitment"))
    cohort_inputs, cohort_identity = _private_root(fields["cohort_inputs"], (*avoid, roles_root),
                                                   "w5_heldout_provisioning_cohort_inputs")
    work_root, _work = _private_root(fields["work_root"], (*avoid, roles_root, cohort_inputs),
                                     "w5_heldout_provisioning_work_root")
    require_match(not os.listdir(work_root), "w5_heldout_provisioning_work_root")
    artifacts = check_keys(fields["artifacts"], _ARTIFACT_FIELDS, "w5_heldout_provisioning_artifacts")
    capsules_root, _capsules = _private_root(artifacts["capsules_root"], (*avoid, roles_root, cohort_inputs, work_root),
                                             "w5_heldout_provisioning_capsules_root")
    model_root, _model = _private_root(artifacts["model_root"],
                                       (*avoid, roles_root, cohort_inputs, work_root, capsules_root),
                                       "w5_heldout_provisioning_model_root")
    evidence_root, _evidence = _private_root(
        fields["evidence_root"], (*avoid, roles_root, cohort_inputs, work_root, capsules_root, model_root),
        "w5_heldout_provisioning_evidence_root")
    require_match(not os.listdir(evidence_root), "w5_heldout_provisioning_evidence_root")
    role_artifacts = RoleArtifacts(
        capsules_root, model_root,
        MappingProxyType({role: _pin(artifacts[f"{role}_runtime_receipt_sha256"], "w5_heldout_provisioning_artifacts")
                          for role in ("rank", "grade")}),
        _pin(artifacts["rank_auxiliary_sha256"], "w5_heldout_provisioning_artifacts"),
    )
    publisher = check_keys(fields["publisher"], _PUBLISHER_FIELDS, "w5_heldout_provisioning_publisher")
    programs = check_keys(fields["programs"], _PROGRAM_FIELDS, "w5_heldout_provisioning_programs")
    release = check_keys(fields["release"], _RELEASE_FIELDS, "w5_heldout_provisioning_release")
    model = check_keys(fields["model"], _MODEL_FIELDS, "w5_heldout_provisioning_model")
    closure = _closure(fields["worker_source_closure"])
    role_bootstrap = _source(repo, ROLE_BOOTSTRAP, _pin(programs["bootstrap_sha256"], "w5_heldout_provisioning_programs"),
                             "w5_heldout_provisioning_role_bootstrap")
    model_bootstrap = _source(repo, MODEL_BOOTSTRAP, _pin(model["bootstrap_sha256"], "w5_heldout_provisioning_model"),
                              "w5_heldout_provisioning_model_bootstrap")
    probe_sha256 = _pin(fields["ownership_probe_sha256"], "w5_heldout_provisioning_ownership_probe")
    probe = _source(repo, OWNERSHIP_PROBE, probe_sha256, "w5_heldout_provisioning_ownership_probe")
    pins = ModelInputPins(*(_pin(model[name], "w5_heldout_provisioning_model") for name in _MODEL_FIELDS))
    worker_source = _pin(closure_identity("worker", dict(closure)), "w5_heldout_provisioning_worker_closure")
    provisioning = OperationalProvisioning(
        roles_root, catalog,
        MappingProxyType({role: RoleProgram(role_bootstrap, _pin(programs[f"{role}_source_manifest_sha256"],
                                                                 "w5_heldout_provisioning_programs"))
                          for role in ("rank", "grade")}),
        ReleaseInputs(_pin(release["archive_sha256"], "w5_heldout_provisioning_release"),
                      _pin(release["wheel_sha256"], "w5_heldout_provisioning_release"),
                      worker_source, pins.artifact_profile, pins.requirements),
        model_bootstrap, pins, closure, plan.phase, commitment, cohort_inputs, cohort_identity, work_root,
        _tool(publisher["nsenter"], "nsenter"), _tool(publisher["psql"], "psql"), role_artifacts,
        read_publication_program(repo),
        _release_file(release["archive_path"], "w5_heldout_provisioning_release_archive"),
        _release_file(release["wheel_path"], "w5_heldout_provisioning_release_wheel"),
        evidence_root,
    )
    return LoadedProvisioning(provisioning, probe, probe_sha256)


def verify_reviewed_provisioning(provisioning: OperationalProvisioning, reviewed: ReviewedRuntime) -> None:
    """Refuse any reviewed input that differs from the envelope pins, each with its own code."""
    require_match(type(provisioning) is OperationalProvisioning and type(reviewed) is ReviewedRuntime,
                  "w5_heldout_provisioning_review_scope")
    pins = reviewed.pins
    require_match(reviewed.schema == RUNTIME_SCHEMA_V2, "w5_heldout_provisioning_runtime_schema")
    require_match(pins.get("input_commitment") == digest_json(asdict(provisioning.input_commitment)),
                  "w5_heldout_provisioning_input_commitment")
    # D1: the envelope pins the recipe's inputs; this checkout's publication program and the commitment meet it.
    require_match(pins.get("publication_inputs") == publication_inputs_sha256(provisioning.input_commitment,
                                                                              provisioning.publication_program),
                  "w5_heldout_provisioning_publication_inputs")
    checks = (
        ("rank_source", provisioning.programs["rank"].source_manifest_sha256, "w5_heldout_provisioning_rank_source"),
        ("grade_source", provisioning.programs["grade"].source_manifest_sha256,
         "w5_heldout_provisioning_grade_source"),
        ("oci_archive", provisioning.release.archive_sha256, "w5_heldout_provisioning_oci_archive"),
        ("release_wheel", provisioning.release.wheel_sha256, "w5_heldout_provisioning_release_wheel"),
    )
    for name, value, code in checks:
        require_match(pins.get(name) == "sha256:" + digest_value(value), code)
    require_reviewed_model(pins, model_bootstrap=provisioning.model_bootstrap, model_pins=provisioning.model_pins,
                           worker_source_closure=provisioning.worker_source_closure)
    release = provisioning.release
    require_match((release.worker_source_sha256, release.artifact_profile_sha256, release.requirements_sha256)
                  == (digest_value(closure_identity("worker", dict(provisioning.worker_source_closure))
                                   .removeprefix("sha256:")),
                      provisioning.model_pins.artifact_profile, provisioning.model_pins.requirements),
                  "w5_heldout_provisioning_release_model")
