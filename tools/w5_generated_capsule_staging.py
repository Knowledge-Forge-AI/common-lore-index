"""Stage immutable rendered role capsules on the allocated guest roots."""

import json
import os
from pathlib import Path
import stat

from retrieval_body_study_files import read_member
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_role_source_bootstrap import MANIFEST_LIMIT, MEMBER_LIMIT, verify_source


def stage_generated_role_capsule(
    origin: Path, *, role, mounts, source_manifest_sha256, runtime_control_sha256, rank_auxiliary_sha256=None,
    guest_uid, guest_gid,
):
    """Copy only checked capsule members and the generated role's pinned controls."""
    require_match(role in ("rank", "grade") and (role == "rank") == (rank_auxiliary_sha256 is not None),
                  "w5_generated_capsule_role")
    source, controls = mounts["/source"], mounts["/controls"]
    require_match(not source.samefile(controls) and not any(source.iterdir()) and not any(controls.iterdir()),
                  "w5_generated_capsule_occupied")
    source_pin = "sha256:" + digest_value(source_manifest_sha256)
    manifest = read_member(origin / "controls", "role-source-manifest.json", max_bytes=MANIFEST_LIMIT,
                           expected_sha256=source_pin)
    verify_source(origin / "source", manifest, source_pin, role)
    per_role = {"role-runtime.json": runtime_control_sha256}
    if role == "rank":
        per_role["rank-auxiliary.json"] = rank_auxiliary_sha256
    control_payloads = {
        name: read_member(origin / "controls", name, max_bytes=MANIFEST_LIMIT, expected_sha256="sha256:" + digest_value(pin))
        for name, pin in per_role.items()
    }
    publish_controls = bind_guest_member_publisher(controls, guest_uid=guest_uid, guest_gid=guest_gid, maximum=MANIFEST_LIMIT)
    members = json.loads(manifest)
    publishers = {source: bind_guest_member_publisher(source, guest_uid=guest_uid, guest_gid=guest_gid, maximum=MEMBER_LIMIT)}

    for name, digest in members.items():
        path = source / name
        for parent in reversed(path.parents):
            if parent == source or parent in publishers or not parent.is_relative_to(source):
                continue
            parent.mkdir(mode=0o700)
            fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                observed = os.fstat(fd)
                if (observed.st_uid, observed.st_gid) != (guest_uid, guest_gid):
                    os.fchown(fd, guest_uid, guest_gid)
                require_match(stat.S_IMODE(os.fstat(fd).st_mode) == 0o700, "w5_generated_capsule_directory")
            finally:
                os.close(fd)
            publishers[parent] = bind_guest_member_publisher(parent, guest_uid=guest_uid, guest_gid=guest_gid,
                                                             maximum=MEMBER_LIMIT)
        raw = read_member(origin / "source", name, max_bytes=MEMBER_LIMIT, expected_sha256=digest)
        publishers[path.parent](path.name, raw)
    verify_source(source, manifest, source_pin, role)
    for name, raw in control_payloads.items():
        publish_controls(name, raw)
    publish_controls("role-source-manifest.json", manifest)
    return len(members)
