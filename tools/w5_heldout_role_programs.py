"""Stage the envelope-pinned rank and grade programs and the model onto the operational role roots (G3).

The launch manifest's provisioning record (v3) names two private origins the maintainer prepared before the run:
``capsules_root`` holds ``rank/{controls,source}`` and ``grade/{controls,source}`` (rendered role capsules), and
``model_root`` holds the worker ``source/``, its ``worker-source-manifest.json`` and the offline ``artifacts/``.
The record also pins the two ``role-runtime.json`` receipts and ``rank-auxiliary.json`` by digest.

``verify`` runs before the primary slot is spent and refuses, each with its own code, unless every origin member
matches the reviewed envelope: the role source manifests equal ``rank_source`` and ``grade_source`` and verify
their trees; each runtime receipt names ``oci_archive`` and ``release_wheel`` (and, for rank, ``model`` and
``model_requirements``); the rank auxiliary names this attempt and the record's worker closure; each rendered
entry embeds its receipt (and the auxiliary) digest exactly once; the worker capsule matches
``model_source_manifest``; and the artifact profile and its derived requirements match ``model`` and
``model_requirements``.

``stage_rank_and_model`` re-verifies the origins, stages the rank capsule and the model through the generated
path's primitives (``stage_generated_role_capsule``, ``stage_generated_model``; nothing is copied here), and
re-reads every staged control member against its pin. ``grade_program`` is the deferred grade program: the grade
controls are issued against the verified origin's ``controls/`` (only digests are read there), and its ``stage``
installs the grade capsule on the grade roots only after the maintainer's grade approval matched, again verified
before and after. Any mismatch refuses.

CALLER6 adds three checks to ``verify`` and every re-verification, and one failure rule:

- Operational rank render (finding a). The rank origin must be the in-tree operational render
  (``w5_rank_entry_render.operational_rank_source``) of the reviewed role-source map: the bound ``RankSourceInputs``
  carry this checkout and its map bytes, whose digest the entrypoint takes from the envelope-pinned publication
  program. Rendered from the origin's own runtime receipt and auxiliary, the entry and the operational manifest
  must equal the origin's, the template's bootstrap must be the record's role bootstrap, and the envelope's
  ``rank_command_shape`` must be the shape that ``rank_source`` implies, so an envelope that updates
  ``rank_source`` alone refuses before the spend rather than at rank binding.
- Release wheel (finding c). Every ``installed/`` member of both role manifests must be a payload member of the
  record's ``wheel_path``, whose bytes must hash to ``release_wheel`` (``w5_heldout_release_identity``).
- Grade staging cleanup (finding b). The grade roots must be empty when the deferred grade program starts. If
  staging or its re-verification then fails, every entry this stage wrote under the grade ``/source`` and
  ``/controls`` roots is removed (fd-relative, never following a link; the measured root directories stay), the
  roots are required empty and the original refusal is re-raised; ``stage`` never runs twice, and the grade
  release then writes no pending control. If cleanup itself fails the refusal is
  ``w5_heldout_role_programs_grade_residue``. Removing guest-owned members needs a host that may unlink them (root,
  or the guest uid); the unit tests run with the guest uid equal to the test's own, so the cross-uid case is a
  NATIVE8 item.

Cohort-neutral: no test support and no qualification module is imported.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import stat
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_semantic_generator_artifacts import derive_offline_requirements, verify_artifact_directory
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_generated_capsule_staging import stage_generated_role_capsule
from w5_generated_model_staging import stage_generated_model
from w5_heldout_operational_provisioning import OperationalProvisioning, RoleArtifacts
from w5_heldout_release_identity import WheelPayload, read_release_wheel, require_installed_members
from w5_heldout_reviewed_runtime import ReviewedRuntime
from w5_model_worker_preimport import verify_capsule
from w5_rank_entry_render import operational_rank_source, rank_command_shape
from w5_role_source_bootstrap import ENTRIES, MANIFEST_LIMIT, MEMBER_LIMIT, verify_source

SOURCE_MANIFEST = "role-source-manifest.json"
RUNTIME_RECEIPT = "role-runtime.json"
RANK_AUXILIARY = "rank-auxiliary.json"
WORKER_MANIFEST = "worker-source-manifest.json"
_RECEIPT_FIELDS = ("role", "runtime_archive_sha256", "release_wheel_sha256", "artifact_profile_sha256",
                   "requirements_sha256")
_AUXILIARY_FIELDS = ("attempt_id", "private_markers", "worker_source_closure")


@dataclass(frozen=True, slots=True)
class DeferredGradeProgram:
    """Grade issuance reads only ``issue_root``; ``stage`` runs only after the grade approval matched."""

    issue_root: Path
    stage: Callable[..., None]


@dataclass(frozen=True, slots=True)
class RankSourceInputs:
    """The checkout the operational rank render is checked against: its root, map bytes and their reviewed digest."""

    repo: Path
    map_raw: bytes
    map_sha256: str


@dataclass(frozen=True, slots=True)
class OperationalRoleStager:
    verify: Callable[[ReviewedRuntime], None]
    stage_rank_and_model: Callable[..., None]
    grade_program: Callable[..., DeferredGradeProgram]


def _pin(pins: Mapping[str, str], name: str) -> str:
    return digest_value(pins[name].removeprefix("sha256:"))


def _read(root: Path, name: str, digest: str, code: str, *, limit: int = MANIFEST_LIMIT) -> bytes:
    try:
        return read_member(root, name, max_bytes=limit, expected_sha256="sha256:" + digest_value(digest))
    except (OSError, ValueError):
        require_match(False, code)
        raise AssertionError("unreachable") from None


def _check(condition_or_call: Callable[[], Any], code: str) -> Any:
    try:
        return condition_or_call()
    except (OSError, ValueError):
        require_match(False, code)
        raise AssertionError("unreachable") from None


def _receipt(raw: bytes, role: str, pins: Mapping[str, str]) -> None:
    receipt = _check(lambda: check_keys(strict_json(raw, maximum_bytes=MANIFEST_LIMIT), _RECEIPT_FIELDS,
                                        "w5_heldout_role_programs_receipt"), "w5_heldout_role_programs_receipt")
    model = (_pin(pins, "model"), _pin(pins, "model_requirements")) if role == "rank" else (None, None)
    require_match(raw == canonical_bytes(receipt) and receipt["role"] == role
                  and receipt["runtime_archive_sha256"] == _pin(pins, "oci_archive")
                  and receipt["release_wheel_sha256"] == _pin(pins, "release_wheel")
                  and (receipt["artifact_profile_sha256"], receipt["requirements_sha256"]) == model,
                  "w5_heldout_role_programs_receipt")


def _auxiliary(raw: bytes, provisioning: OperationalProvisioning) -> None:
    row = _check(lambda: check_keys(strict_json(raw, maximum_bytes=MANIFEST_LIMIT), _AUXILIARY_FIELDS,
                                    "w5_heldout_role_programs_auxiliary"), "w5_heldout_role_programs_auxiliary")
    require_match(raw == canonical_bytes(row) and row["attempt_id"] == provisioning.attempt_id
                  and row["worker_source_closure"] == dict(provisioning.worker_source_closure),
                  "w5_heldout_role_programs_auxiliary")


def _verify_rank_render(rank_source: RankSourceInputs, provisioning: OperationalProvisioning,
                        pins: Mapping[str, str], *, manifest: bytes, entry: bytes, receipt: bytes,
                        auxiliary: bytes) -> None:
    """The rank origin is the in-tree operational render of the reviewed map, and the shape pin follows it."""
    render = _check(lambda: operational_rank_source(
        rank_source.repo, rank_source.map_raw, expected_map_sha256=rank_source.map_sha256,
        runtime_receipt=receipt, auxiliary=auxiliary), "w5_heldout_role_programs_rank_render")
    require_match(manifest == render.manifest and entry == render.entry
                  and render.bootstrap == provisioning.programs["rank"].bootstrap,
                  "w5_heldout_role_programs_rank_render")
    require_match(rank_command_shape(render.bootstrap, _pin(pins, "rank_source")) == pins["rank_command_shape"],
                  "w5_heldout_role_programs_rank_command_shape")


def _verify_capsule(origin: Path, role: str, artifacts: RoleArtifacts, provisioning: OperationalProvisioning,
                    pins: Mapping[str, str], rank_source: RankSourceInputs, wheel: WheelPayload) -> None:
    """Every origin member against the envelope, before anything is staged."""
    source_pin = _pin(pins, role + "_source")
    require_match(digest_value(provisioning.programs[role].source_manifest_sha256) == source_pin,
                  f"w5_heldout_role_programs_{role}_source")
    controls, source = origin / "controls", origin / "source"
    manifest = _read(controls, SOURCE_MANIFEST, source_pin, f"w5_heldout_role_programs_{role}_source")
    _check(lambda: verify_source(source, manifest, "sha256:" + source_pin, role),
           f"w5_heldout_role_programs_{role}_tree")
    receipt_pin = artifacts.runtime_receipt_sha256[role]
    receipt = _read(controls, RUNTIME_RECEIPT, receipt_pin, "w5_heldout_role_programs_receipt")
    _receipt(receipt, role, pins)
    embedded = [receipt_pin]
    members = strict_json(manifest, maximum_bytes=MANIFEST_LIMIT)
    _check(lambda: require_installed_members(
        manifest, wheel, lambda name: _read(source, name, str(members[name]).removeprefix("sha256:"),
                                            "w5_heldout_release_wheel_installed", limit=MEMBER_LIMIT)),
           "w5_heldout_release_wheel_installed")
    entry = _read(source, ENTRIES[role], str(members[ENTRIES[role]]).removeprefix("sha256:"),
                  f"w5_heldout_role_programs_{role}_tree", limit=MEMBER_LIMIT)
    if role == "rank":
        auxiliary = _read(controls, RANK_AUXILIARY, artifacts.rank_auxiliary_sha256,
                          "w5_heldout_role_programs_auxiliary")
        _auxiliary(auxiliary, provisioning)
        embedded.append(artifacts.rank_auxiliary_sha256)
        _verify_rank_render(rank_source, provisioning, pins, manifest=manifest, entry=entry, receipt=receipt,
                            auxiliary=auxiliary)
    require_match(all(entry.count(digest.encode("ascii")) == 1 for digest in embedded),
                  f"w5_heldout_role_programs_{role}_entry")


def _model_profile(artifacts: Path, pins: Mapping[str, str]):
    profile = _check(lambda: verify_artifact_directory(artifacts), "w5_heldout_role_programs_model_artifacts")
    require_match(profile.source_identity_sha256 == "sha256:" + _pin(pins, "model")
                  and sha256(derive_offline_requirements(profile).encode()).hexdigest()
                  == _pin(pins, "model_requirements"), "w5_heldout_role_programs_model_profile")
    return profile


def _verify_model(root: Path, pins: Mapping[str, str]) -> bytes:
    manifest_pin = _pin(pins, "model_source_manifest")
    manifest = _read(root, WORKER_MANIFEST, manifest_pin, "w5_heldout_role_programs_model_source")
    _check(lambda: verify_capsule(root / "source", manifest, "sha256:" + manifest_pin),
           "w5_heldout_role_programs_model_source")
    _model_profile(root / "artifacts", pins)
    return manifest


def _verify_staged_controls(controls: Path, role: str, artifacts: RoleArtifacts, pins: Mapping[str, str]) -> None:
    """The staged control members are byte-for-byte the pinned ones."""
    members = {SOURCE_MANIFEST: _pin(pins, role + "_source"), RUNTIME_RECEIPT: artifacts.runtime_receipt_sha256[role]}
    if role == "rank":
        members[RANK_AUXILIARY] = artifacts.rank_auxiliary_sha256
    for name, digest in members.items():
        _read(controls, name, digest, f"w5_heldout_role_programs_{role}_staged")


def _empty(root: Path) -> bool:
    return not any(root.iterdir())


def _clear_directory(fd: int) -> None:
    for name in os.listdir(fd):
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if stat.S_ISDIR(info.st_mode):
            child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            try:
                _clear_directory(child)
            finally:
                os.close(child)
            os.rmdir(name, dir_fd=fd)
        else:
            os.unlink(name, dir_fd=fd)


def clear_root(root: Path) -> None:
    """Remove every entry under ``root`` without following a link; ``root`` itself stays."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _clear_directory(fd)
    finally:
        os.close(fd)


def _clear_grade_roots(roots: Mapping[str, Path], error: BaseException) -> None:
    """After a failed grade staging: empty both grade roots, or refuse as residue noting the original refusal."""
    try:
        for target in ("/source", "/controls"):
            clear_root(roots[target])
        require_match(_empty(roots["/source"]) and _empty(roots["/controls"]),
                      "w5_heldout_role_programs_grade_residue")
    except BaseException as cleanup:
        residue = ValueError("matched_input:w5_heldout_role_programs_grade_residue")
        residue.add_note("original refusal: " + type(error).__name__)
        raise residue from cleanup


def bind_operational_role_stager(provisioning: OperationalProvisioning, *,
                                 rank_source: RankSourceInputs) -> OperationalRoleStager:
    """Bind the stager to one provisioning record; ``verify`` must pass before anything is staged."""
    require_match(type(provisioning) is OperationalProvisioning and type(provisioning.artifacts) is RoleArtifacts
                  and type(rank_source) is RankSourceInputs, "w5_heldout_role_programs_scope")
    artifacts = provisioning.artifacts
    origins = {role: artifacts.capsules_root / role for role in ("rank", "grade")}
    state: dict[str, Any] = {}

    def wheel(pins: Mapping[str, str]) -> WheelPayload:
        return read_release_wheel(provisioning.wheel_path, pins["release_wheel"])

    def verify(reviewed: ReviewedRuntime) -> None:
        require_match(type(reviewed) is ReviewedRuntime and "pins" not in state, "w5_heldout_role_programs_order")
        pins = reviewed.pins
        payload = wheel(pins)
        for role, origin in origins.items():
            _verify_capsule(origin, role, artifacts, provisioning, pins, rank_source, payload)
        _verify_model(artifacts.model_root, pins)
        state["pins"] = pins

    def stage_capsule(role: str, mounts, guest_uid: int, guest_gid: int) -> None:
        pins = state["pins"]
        _verify_capsule(origins[role], role, artifacts, provisioning, pins, rank_source, wheel(pins))
        _check(lambda: stage_generated_role_capsule(
            origins[role], role=role, mounts=mounts, source_manifest_sha256=_pin(pins, role + "_source"),
            runtime_control_sha256=artifacts.runtime_receipt_sha256[role],
            rank_auxiliary_sha256=artifacts.rank_auxiliary_sha256 if role == "rank" else None,
            guest_uid=guest_uid, guest_gid=guest_gid,
        ), f"w5_heldout_role_programs_{role}_staging")
        _verify_staged_controls(mounts["/controls"], role, artifacts, pins)
        manifest = _read(mounts["/controls"], SOURCE_MANIFEST, _pin(pins, role + "_source"),
                         f"w5_heldout_role_programs_{role}_staged")
        _check(lambda: verify_source(mounts["/source"], manifest, "sha256:" + _pin(pins, role + "_source"), role),
               f"w5_heldout_role_programs_{role}_staged")

    def stage_rank_and_model(*, mounts, guest_uid: int, guest_gid: int) -> None:
        """Rank capsule and model, before publication and rank binding; the grade roots stay empty."""
        require_match("pins" in state and "rank" not in state, "w5_heldout_role_programs_order")
        state["rank"] = True
        pins = state["pins"]
        stage_capsule("rank", mounts["rank"], guest_uid, guest_gid)
        root = artifacts.model_root
        manifest = _verify_model(root, pins)
        model = mounts["model"]
        _check(lambda: stage_generated_model(
            mounts=model, worker_source=root / "source", manifest=manifest,
            manifest_sha256=_pin(pins, "model_source_manifest"), artifacts=root / "artifacts",
            artifact_profile_sha256=_pin(pins, "model"), requirements_sha256=_pin(pins, "model_requirements"),
            guest_uid=guest_uid, guest_gid=guest_gid,
        ), "w5_heldout_role_programs_model_staging")
        _read(model["/control"], WORKER_MANIFEST, _pin(pins, "model_source_manifest"),
              "w5_heldout_role_programs_model_staged")
        _check(lambda: verify_capsule(model["/source"], manifest, "sha256:" + _pin(pins, "model_source_manifest")),
               "w5_heldout_role_programs_model_staged")
        _model_profile(model["/model"], pins)

    def grade_program(*, mounts, guest_uid: int, guest_gid: int) -> DeferredGradeProgram:
        """The grade issuance root and the post-approval stage, bound to the grade role roots."""
        require_match("rank" in state and "grade" not in state, "w5_heldout_role_programs_order")
        state["grade"] = False

        def stage() -> None:
            require_match(state["grade"] is False, "w5_heldout_role_programs_order")
            state["grade"] = True
            roots = mounts["grade"]
            # Only roots this stage found empty are cleaned after a failure; occupied roots refuse untouched.
            require_match(_empty(roots["/source"]) and _empty(roots["/controls"]),
                          "w5_heldout_role_programs_grade_occupied")
            try:
                stage_capsule("grade", roots, guest_uid, guest_gid)
            except BaseException as error:
                _clear_grade_roots(roots, error)
                raise

        return DeferredGradeProgram(origins["grade"] / "controls", stage)

    return OperationalRoleStager(verify, stage_rank_and_model, grade_program)
