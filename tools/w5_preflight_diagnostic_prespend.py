"""Pre-spend checks of the W5 preflight diagnostic (ADR 0244; recovery spec 5.1, 5.4, 9 O4; phase W5REC-R9).

``prepare_run`` calls both checks after the four records are bound and before the custody read, the name-only census
and the run root, so a refusal here spends no approval, no run root, no publication and no held-out index.

- ``check_database_image`` (O2 findings B1 and m18): the host's database arguments are the envelope-pinned ones, and
  the image they start is the envelope's ``database_image``, never the guest image. ``run_owned_database`` repeats
  the argument check inside the run; this is the same rule applied before the spend.
- ``check_worker_sources`` (O2 finding M6): the on-disk model root against the envelope's ``model_source_manifest``,
  ``worker_closure``, ``model`` and ``model_requirements`` pins. The source capsule is verified member by member
  against the pinned manifest (``verify_capsule``, the bootstrap's own check), every worker-closure file the host
  configuration names must be a manifest member with the same digest and the closure must hash to the pin, and the
  artifact directory must verify to the pinned profile and requirements. ``stage_worker`` repeats all of it on the
  bytes it stages, after the run root.

Neither check starts an engine call; the engine's image identity in the declared store is the custodian's O4 gate
(spec section 9, O4), not an engine operation (the closed call set is unchanged). Host-side; no case material.
"""

from collections.abc import Callable, Mapping
from hashlib import sha256
from pathlib import Path
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_public_text_sources import closure_identity
from retrieval_semantic_generator_artifacts import derive_offline_requirements, verify_artifact_directory
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_inputs import require_match
from w5_model_worker_preimport import verify_capsule
from w5_preflight_diagnostic_plan import DiagnosticAuthority

WORKER_MANIFEST = "worker-source-manifest.json"
MANIFEST_LIMIT = 1024 * 1024


def check_database_image(authority: DiagnosticAuthority, args: tuple[str, ...]) -> None:
    """The pinned database arguments start ``database_image`` (``args[-3:-1] == (image, "-c")``) and no guest image."""
    runtime = authority.runtime
    require_match(type(args) is tuple and len(args) >= 6 and all(type(arg) is str for arg in args)
                  and sha256(canonical_bytes(list(args))).hexdigest() == runtime.database_args_sha256,
                  "w5_diagnostic_database_args")
    require_match(args[-3:-1] == (runtime.database_image, "-c") and runtime.guest_image not in args,
                  "w5_diagnostic_database_image")


def _manifest(model_root: Path, pin: str) -> tuple[bytes, dict[str, str]]:
    try:
        raw = read_member(model_root, WORKER_MANIFEST, max_bytes=MANIFEST_LIMIT, expected_sha256=pin)
        members = strict_json(raw, maximum_bytes=MANIFEST_LIMIT)
    except (OSError, ValueError):
        require_match(False, "w5_diagnostic_worker_sources")
        raise AssertionError("unreachable") from None
    require_match(type(members) is dict and all(type(value) is str for value in members.values()),
                  "w5_diagnostic_worker_sources")
    return raw, members


def check_worker_sources(
    authority: DiagnosticAuthority, *, model_root: Path, closure: Mapping[str, str],
    verify_artifacts: Callable[[Path], object] = verify_artifact_directory,
    requirements: Callable[[Any], str] = derive_offline_requirements,
) -> None:
    """The model root's source capsule, the worker closure and the artifact profile against the envelope pins."""
    pins = authority.pins
    require_match(isinstance(model_root, Path) and model_root.is_absolute() and isinstance(closure, Mapping)
                  and bool(closure), "w5_diagnostic_worker_sources")
    raw, members = _manifest(model_root, pins["model_source_manifest"])
    try:
        verify_capsule(model_root / "source", raw, pins["model_source_manifest"])
    except (OSError, ValueError):
        require_match(False, "w5_diagnostic_worker_sources")
    require_match(all(members.get(name) == pin for name, pin in closure.items())
                  and closure_identity("worker", dict(closure)) == pins["worker_closure"],
                  "w5_diagnostic_worker_sources")
    try:
        profile = verify_artifacts(model_root / "artifacts")
        derived = requirements(profile)
        identity = getattr(profile, "source_identity_sha256")
    except (OSError, ValueError, AttributeError):
        require_match(False, "w5_diagnostic_model_root")
        raise AssertionError("unreachable") from None
    require_match(identity == pins["model"] and type(derived) is str
                  and "sha256:" + sha256(derived.encode()).hexdigest() == pins["model_requirements"],
                  "w5_diagnostic_model_root")


__all__ = ["MANIFEST_LIMIT", "WORKER_MANIFEST", "check_database_image", "check_worker_sources"]
