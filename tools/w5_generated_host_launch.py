"""Launch a reviewed generated W5 bundle under a dedicated local run root."""

from collections.abc import Mapping
from hashlib import file_digest, sha256
import os
import stat
from pathlib import Path
from uuid import uuid4

import w5_generated_outer_engine
import w5_generated_supervisor_envelope
import w5_generated_supervisor_lifecycle
from retrieval_body_study_files import publish_member, read_member
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match

_POSITIVE = {"supervisor": 1, "database": 1, "ownership_probe": 2, "rank": 1, "model": 1, "grade": 1}
_NEGATIVE = _POSITIVE | {"model": 0, "grade": 0}
_HOST = (
    Path(__file__), Path(w5_generated_outer_engine.__file__),
    Path(w5_generated_supervisor_envelope.__file__), Path(w5_generated_supervisor_lifecycle.__file__),
)


def _input_document(root: Path, path: Path, expected: str, maximum: int):
    return strict_json(read_member(root, path.relative_to(root).as_posix(), max_bytes=maximum,
                                   expected_sha256="sha256:" + digest_value(expected)), maximum_bytes=maximum)


def _artifact_digest(root: Path, path: Path) -> str:
    require_match(path.resolve(strict=True) == path and path.is_relative_to(root), "w5_generated_host_artifact_path")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        require_match(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= 32 * 1024**2,
                      "w5_generated_host_artifact_identity")
        return file_digest(stream, "sha256").hexdigest()


def _source_pins(root: Path, inputs: Mapping[str, Path], bundle):
    owner = inputs["owner"]
    worker = inputs["worker"]
    guest = inputs["guest"]
    checks = (
        (inputs["startup"], bundle["supervisor_startup_sha256"]),
        (owner / "source-manifest.json", bundle["owner_source_sha256"]),
        (owner / "source/tools/w5_generated_rehearsal_grant.py", bundle["supervisor_grant_source_sha256"]),
        (owner / "source/tools/w5_model_worker_preimport.py", bundle["model_bootstrap_sha256"]),
        (worker / "worker-source-manifest.json", bundle["model_manifest_sha256"]),
        *((guest / role / "controls/role-source-manifest.json", bundle["roles"][role]["source_manifest_sha256"])
          for role in ("rank", "grade")),
    )
    for path, pin in checks:
        read_member(root, path.relative_to(root).as_posix(), max_bytes=1024 * 1024,
                    expected_sha256="sha256:" + digest_value(pin))
    require_match(_artifact_digest(root, inputs["wheel"]) == digest_value(bundle["release_wheel_sha256"]),
                  "w5_generated_host_release_wheel")


def launch_generated_supervisor(
    root: Path, inputs: Mapping[str, Path], *, docker: Path, review_path: Path,
    review_sha256: str, bundle_sha256: str, grant_sha256: str, timeout: int = 1200,
):
    """Return the bounded terminal after exact cleanup, or retain the spent intent."""
    require_match(root.resolve(strict=True) == root and root.is_dir()
                  and not any(os.path.lexists(root / member) for member in ("intent.json", "terminal.json")),
                  "w5_generated_host_run_root")
    require_match(set(inputs) == set(w5_generated_supervisor_envelope.MEMBERS), "w5_generated_host_input_census")
    bundle_pin, grant_pin = digest_value(bundle_sha256), digest_value(grant_sha256)
    review = _input_document(root, review_path, review_sha256, 65536)
    observed_host = {p.name: sha256(p.read_bytes()).hexdigest() for p in _HOST}
    require_match(type(review) is dict and review.get("verdict") == "pass"
                  and review.get("bundle_sha256") == bundle_pin
                  and review.get("run_root_sha256") == sha256(os.fsencode(root)).hexdigest()
                  and review.get("host_source_sha256") == observed_host, "w5_generated_host_review")
    bundle = _input_document(root, inputs["bundle"], bundle_pin, 65536)
    require_match(stat.S_IMODE(inputs["grant"].lstat().st_mode) == 0o600, "w5_generated_host_grant_mode")
    grant = _input_document(root, inputs["grant"], grant_pin, 8192)
    phase = w5_generated_supervisor_envelope.PHASE
    require_match(type(bundle) is dict and (bundle.get("mode"), bundle.get("attempt_id"),
                  bundle.get("slots"), bundle.get("study_authority")) == ("synthetic", phase, 72, "none")
                  and bundle.get("sealed_inputs_opened") is False, "w5_generated_host_bundle")
    if "fixture_control" in bundle:
        require_match(bundle["fixture_control"] == "rank_after_reservation", "w5_generated_host_fixture_control")
        expected_starts = _NEGATIVE
    else:
        expected_starts = _POSITIVE
    require_match(type(grant) is dict and grant.get("schema") == "cloe-w5-generated-native-grant-v1"
                  and grant.get("bundle_sha256") == bundle_pin and grant.get("phase") == phase
                  and grant.get("mode") == "synthetic" and type(grant.get("maximum_starts")) is dict
                  and grant["maximum_starts"] == expected_starts
                  and all(type(value) is int for value in grant["maximum_starts"].values()),
                  "w5_generated_host_grant")
    _source_pins(root, inputs, bundle)
    engine = w5_generated_outer_engine.bind_outer_engine(docker)

    def reserve(actual_bundle, actual_grant, command):
        require_match((actual_bundle, actual_grant) == (bundle_pin, grant_pin), "w5_generated_host_reservation")
        intent = canonical_bytes({
            "bundle_sha256": bundle_pin, "grant_sha256": grant_pin,
            "review_sha256": digest_value(review_sha256),
            "create_arguments_sha256": sha256(canonical_bytes(command)).hexdigest(),
        })
        publish_member(root, "intent.json", intent)
        return True

    terminal = w5_generated_supervisor_lifecycle.run_owned_supervisor(
        engine=engine, root=root, inputs=inputs, image=bundle["supervisor_image"],
        bundle_sha256=bundle_pin, grant_sha256=grant_pin, name="cloe-w5-supervisor-" + uuid4().hex,
        reserve_start=reserve, timeout=timeout,
    )
    publish_member(root, "terminal.json", canonical_bytes(terminal | {"cleanup_verified": True}))
    return terminal
