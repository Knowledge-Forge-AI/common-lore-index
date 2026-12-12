"""Exercise the operational guest-owner measurement binding; fabricated probe answers, no Docker."""

from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path

import pytest

from common_lore_index_test_support.w5_heldout_operational_world import TOOLS, World
from w5_generated_role_roots import allocate_generated_role_roots
from w5_heldout_owner_measurement import bind_operational_owner_measurement
from w5_heldout_role_staging import ObservedGuestOwnership
from w5_native_role_host import HostRuntime

PROBE = (TOOLS / "w5_generated_guest_ownership_probe.py").read_bytes()
OWNERS = ObservedGuestOwnership(*((1, inode) for inode in range(21, 29)))


class Harness:
    def __init__(self, tmp_path: Path, *, answer=OWNERS, during=None):
        self.world = World(tmp_path / "w", plan_changes={"guest_uid": os.getuid(), "guest_gid": os.getgid()})
        plan = self.world.plan
        self.roles_root = self.world.roles_root
        self.mounts = allocate_generated_role_roots(self.roles_root, guest_uid=plan.guest_uid, guest_gid=plan.guest_gid)
        self.runtime = HostRuntime(plan.sdk_image, plan.phase, plan.guest_uid, plan.guest_gid, "a" * 64)
        self.calls: list[tuple] = []
        self.bound: dict = {}

        def bind_probe(**kwargs):
            self.bound = kwargs

            def measure(runtime, mounts):
                self.calls.append((runtime, mounts))
                if during is not None:
                    during(mounts)
                return answer

            return measure

        self.measure = bind_operational_owner_measurement(
            docker=Path("/fixture/docker"), socket=Path("/fixture/socket"), probe=PROBE,
            probe_sha256=sha256(PROBE).hexdigest(), plan=plan, roles_root=self.roles_root, bind_probe=bind_probe,
        )


def test_measures_once_for_the_owner_plan_runtime_over_fresh_roots(tmp_path):
    harness = Harness(tmp_path)
    assert harness.bound["probe"] == PROBE and harness.bound["probe_sha256"] == sha256(PROBE).hexdigest()
    assert harness.measure(harness.runtime, harness.mounts) == OWNERS
    assert harness.calls == [(harness.runtime, harness.mounts)]
    with pytest.raises(ValueError, match="w5_heldout_owner_measurement_replay"):
        harness.measure(harness.runtime, harness.mounts)


@pytest.mark.parametrize("change", [{"image": "sha256:" + "9" * 64}, {"phase": "other-phase"}, {"uid": 4242}])
def test_runtime_other_than_the_owner_plan_refuses_before_the_probe(tmp_path, change):
    harness = Harness(tmp_path)
    with pytest.raises(ValueError, match="w5_heldout_owner_measurement_runtime"):
        harness.measure(replace(harness.runtime, **change), harness.mounts)
    assert not harness.calls


def test_roots_outside_the_record_root_refuse_before_the_probe(tmp_path):
    harness = Harness(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir(mode=0o700)
    mounts = {role: dict(paths) for role, paths in harness.mounts.items()}
    mounts["grade"]["/assessment"] = elsewhere
    with pytest.raises(ValueError, match="w5_heldout_owner_measurement_roots"):
        harness.measure(harness.runtime, mounts)
    assert not harness.calls


def test_backing_drift_during_the_probe_refuses(tmp_path):
    def swap(mounts):
        target = mounts["grade"]["/assessment"]
        target.rename(target.with_name("replaced"))
        target.mkdir(mode=0o700)

    harness = Harness(tmp_path, during=swap)
    with pytest.raises(ValueError, match="w5_heldout_owner_measurement_backing_drift"):
        harness.measure(harness.runtime, harness.mounts)


@pytest.mark.parametrize(("answer", "code"), [
    ({"attempt": [1, 2]}, "w5_heldout_owner_measurement_result"),
    (ObservedGuestOwnership(*((1, 5),) * 8), "w5_generated_role_owners"),
])
def test_malformed_or_colliding_owners_refuse(tmp_path, answer, code):
    harness = Harness(tmp_path, answer=answer)
    with pytest.raises(ValueError, match=code):
        harness.measure(harness.runtime, harness.mounts)


def test_the_real_probe_binding_refuses_a_probe_other_than_the_record_names(tmp_path):
    world = World(tmp_path / "w")
    with pytest.raises(ValueError, match="w5_guest_owner_probe_source"):
        bind_operational_owner_measurement(
            docker=Path("/fixture/docker"), socket=Path("/fixture/socket"), probe=PROBE + b"\n",
            probe_sha256=sha256(PROBE).hexdigest(), plan=world.plan, roles_root=world.roles_root,
        )
