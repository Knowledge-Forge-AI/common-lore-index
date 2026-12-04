"""Reconcile the probe's pre-recorded labels on the admitted Docker daemon."""

from collections.abc import Callable
from dataclasses import dataclass
import json
import re

from rc010_w6_hosted_custody_intent import CONFIG, RunnerBinding, label_prefix

IDENTITY = re.compile("[0-9a-f]{64}")
Docker = Callable[..., str]
Inventory = dict[str, frozenset[str]]
CENSUS_COMMANDS = {
    "containers": ("ps", "-aq", "--no-trunc"),
    "images": ("image", "ls", "-q", "--no-trunc"),
    "volumes": ("volume", "ls", "-q"),
    "networks": ("network", "ls", "-q", "--no-trunc"),
}


class CustodyRefused(RuntimeError):
    """The runner cannot attest exact cleanup."""


@dataclass(frozen=True, slots=True)
class CleanupObservation:
    recovery_removals: int
    baseline_restored: bool
    labels_clear: bool

    def successful_probe_cleanup(self, probe_exit: int) -> bool:
        return (type(probe_exit) is int and probe_exit == 0 and self.recovery_removals == 0
                and self.baseline_restored and self.labels_clear)


def _observed_ids(docker: Docker, *args: str) -> frozenset[str]:
    rows = docker(*args).splitlines()
    if any(not line or line.strip() != line for line in rows):
        raise CustodyRefused("docker_inventory_invalid")
    return frozenset(rows)


def inventory(docker: Docker) -> Inventory:
    return {kind: _observed_ids(docker, *argv) for kind, argv in CENSUS_COMMANDS.items()}


def _lookup(docker: Docker, label: str) -> frozenset[str]:
    return _observed_ids(docker, "ps", "-aq", "--no-trunc", "--filter", f"label={label}")


def _expected(binding: RunnerBinding, token: str) -> dict[str, str]:
    prefix = label_prefix(binding.candidate_tree, token)
    images = {f"{prefix}-guest": binding.guest_config, f"{prefix}-postgres": binding.postgres_config}
    if len(set(images.values())) != 2 or any(not CONFIG.fullmatch(image) for image in images.values()):
        raise CustodyRefused("docker_expected_image_invalid")
    return images


def capture_baseline(docker: Docker, binding: RunnerBinding, token: str) -> Inventory:
    """Capture the daemon census and require both reserved labels to be free."""
    before = inventory(docker)
    for label in _expected(binding, token):
        if _lookup(docker, label):
            raise CustodyRefused("docker_label_present_before_probe")
    return before


def _owned(docker: Docker, label: str, image: str, baseline: Inventory) -> str | None:
    candidates = _lookup(docker, label)
    if not candidates:
        return None
    if len(candidates) != 1:
        raise CustodyRefused("docker_label_ambiguous")
    (container,) = candidates
    if not IDENTITY.fullmatch(container) or container in baseline["containers"]:
        raise CustodyRefused("docker_identity_invalid")
    try:
        (row,) = json.loads(docker("container", "inspect", container))
        key, value = label.split("=", 1)
        matches = row["Id"] == container and row["Image"] == image and row["Config"]["Labels"][key] == value
    except (KeyError, TypeError, ValueError):
        raise CustodyRefused("docker_inspect_invalid") from None
    if not matches:
        raise CustodyRefused("docker_owner_or_image_changed")
    return container


def reconcile(
    docker: Docker, binding: RunnerBinding, token: str, baseline: Inventory, *,
    probe_exited: bool,
) -> CleanupObservation:
    """Inspect both exact owners before optional removal and recheck the census.

    The observation covers this reconciliation window. If Docker might still
    process a cancelled create, the runner must retain the unresolved status.
    Any recovery removal is ineligible for successful installed-probe evidence.
    """
    if probe_exited is not True:
        raise CustodyRefused("docker_probe_exit_unverified")
    if set(baseline) != set(CENSUS_COMMANDS):
        raise CustodyRefused("docker_baseline_invalid")
    reserved = _expected(binding, token)
    found = []
    for label, image in reserved.items():
        container = _owned(docker, label, image, baseline)
        if container is not None:
            found.append((label, image, container))
    for label, image, container in found:
        if _owned(docker, label, image, baseline) != container:
            raise CustodyRefused("docker_owner_changed_before_removal")
        if docker("rm", "-f", container) != container:
            raise CustodyRefused("docker_removal_unconfirmed")
    current = inventory(docker)
    clear = all(not _lookup(docker, label) for label in reserved)
    return CleanupObservation(len(found), current == baseline, clear)
