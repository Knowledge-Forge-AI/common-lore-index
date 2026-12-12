"""Measure the operational guest owners through the reviewed probe before either study guest starts.

The probe bytes come from the clean checkout under the provisioning record's digest. The measurement runs once,
only for the owner plan's SDK image, phase and guest identity, and only over fresh role roots that sit directly
under the record's private ``roles_root`` and keep their backing identities across the probe. The measured owners
enter the issued rank plan; the host checks that plan against the maintainer's independently pinned rank digest
through ``bind_rank_plan`` before either guest starts. Cohort-neutral: no test support and no qualification
module is imported.
"""

from collections.abc import Callable, Mapping
from pathlib import Path

from retrieval_w5_matched_inputs import require_match
from w5_generated_guest_ownership import bind_generated_guest_owner_probe
from w5_heldout_native_owner import HeldOutDatabasePlan
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_native_role_host import HostRuntime
from w5_native_role_inspection import check_role_backings


def bind_operational_owner_measurement(
    *, docker: Path, socket: Path, probe: bytes, probe_sha256: str, plan: HeldOutDatabasePlan, roles_root: Path,
    bind_probe: Callable[..., Callable[..., ObservedGuestOwnership]] = bind_generated_guest_owner_probe,
) -> Callable[[HostRuntime, Mapping[str, Mapping[str, Path]]], ObservedGuestOwnership]:
    """Return the one-shot ``measure_guest_owners`` for the operational provisioner."""
    require_match(type(plan) is HeldOutDatabasePlan and isinstance(roles_root, Path) and roles_root.is_absolute(),
                  "w5_heldout_owner_measurement_scope")
    measure = bind_probe(docker=docker, socket=socket, probe=probe, probe_sha256=probe_sha256)
    used = False

    def measured(runtime: HostRuntime, mounts: Mapping[str, Mapping[str, Path]]) -> ObservedGuestOwnership:
        nonlocal used
        require_match(not used, "w5_heldout_owner_measurement_replay")
        used = True
        require_match(type(runtime) is HostRuntime
                      and (runtime.image, runtime.phase, runtime.uid, runtime.gid)
                      == (plan.sdk_image, plan.phase, plan.guest_uid, plan.guest_gid),
                      "w5_heldout_owner_measurement_runtime")
        runtime.validate()
        require_match(set(mounts) == {"rank", "grade", "model"}
                      and all(isinstance(path, Path) and path.parent == roles_root
                              for paths in mounts.values() for path in paths.values()),
                      "w5_heldout_owner_measurement_roots")
        before = check_role_backings(rank=mounts["rank"], grade=mounts["grade"], model=mounts["model"])
        owners = measure(runtime, mounts)
        require_match(check_role_backings(rank=mounts["rank"], grade=mounts["grade"], model=mounts["model"]) == before,
                      "w5_heldout_owner_measurement_backing_drift")
        require_match(type(owners) is ObservedGuestOwnership, "w5_heldout_owner_measurement_result")
        owners.verify()
        return owners

    return measured
