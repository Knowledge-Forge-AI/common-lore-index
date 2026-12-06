"""Stage the pinned worker source and offline artifacts on isolated guest roots."""

from hashlib import sha256
import json
import os
from pathlib import Path
import stat

from retrieval_body_study_files import read_member
from retrieval_semantic_generator_artifacts import derive_offline_requirements, verify_artifact_directory
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_host_evidence_backing import host_evidence_identity
from w5_model_worker_preimport import verify_capsule


def _own_file(fd, uid, gid, mode):
    info = os.fstat(fd)
    if (info.st_uid, info.st_gid) != (uid, gid):
        os.fchown(fd, uid, gid)
    info = os.fstat(fd)
    require_match((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (uid, gid, mode),
                  "w5_generated_model_ownership")


def _copy_artifact(origin, target, pin, *, uid, gid):
    source = origin / pin.relative_path
    require_match(source.is_relative_to(origin) and source.resolve(strict=True) == source, "w5_generated_model_origin")
    with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as input_:
        original = os.fstat(input_.fileno())
        require_match(stat.S_ISREG(original.st_mode) and original.st_size == pin.size,
                      "w5_generated_model_artifact_size")
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "wb") as output:
            digest = sha256()
            remaining = pin.size
            while remaining:
                data = input_.read(min(remaining, 1024 * 1024))
                require_match(bool(data), "w5_generated_model_artifact_size")
                remaining -= len(data)
                digest.update(data)
                output.write(data)
            require_match(not input_.read(1) and digest.hexdigest() == digest_value(pin.sha256),
                          "w5_generated_model_artifact_digest")
            output.flush()
            _own_file(output.fileno(), uid, gid, 0o600)
            os.fsync(output.fileno())


def stage_generated_model(
    *, mounts, worker_source, manifest, manifest_sha256, artifacts, artifact_profile_sha256,
    requirements_sha256, guest_uid, guest_gid,
):
    source, control, model = (mounts[key] for key in ("/source", "/control", "/model"))
    require_match(len({source, control, model}) == 3 and all(not any(root.iterdir()) for root in (source, control, model)),
                  "w5_generated_model_occupied")
    source_pin = "sha256:" + digest_value(manifest_sha256)
    verify_capsule(worker_source, manifest, source_pin)
    profile = verify_artifact_directory(artifacts)
    require_match(profile.source_identity_sha256 == "sha256:" + digest_value(artifact_profile_sha256)
                  and sha256(derive_offline_requirements(profile).encode()).hexdigest() == digest_value(requirements_sha256),
                  "w5_generated_model_profile")
    model_owner = host_evidence_identity(model, guest_uid)
    require_match(model.lstat().st_gid == guest_gid, "w5_generated_model_ownership")
    options = dict(guest_uid=guest_uid, guest_gid=guest_gid)
    publish_source = bind_guest_member_publisher(source, maximum=512 * 1024, **options)
    publish_control = bind_guest_member_publisher(control, maximum=65536, **options)
    directories = {model}
    for pin in profile.verified_files:
        target = model / pin.relative_path
        require_match(target.is_relative_to(model) and ".." not in Path(pin.relative_path).parts, "w5_generated_model_destination")
        for parent in reversed(target.parents):
            if parent in directories or not parent.is_relative_to(model):
                continue
            parent.mkdir(mode=0o700)
            descriptor = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                _own_file(descriptor, guest_uid, guest_gid, 0o700)
            finally:
                os.close(descriptor)
            directories.add(parent)
        _copy_artifact(artifacts, target, pin, uid=guest_uid, gid=guest_gid)
    require_match(verify_artifact_directory(model) == profile, "w5_generated_model_staged_profile")
    require_match(host_evidence_identity(model, guest_uid) == model_owner, "w5_generated_model_ownership")
    members = json.loads(manifest)
    for name, pin in members.items():
        raw = read_member(worker_source, name, max_bytes=512 * 1024, expected_sha256=pin)
        publish_source(name, raw)
    verify_capsule(source, manifest, source_pin)
    publish_control("worker-source-manifest.json", manifest)
    return profile
