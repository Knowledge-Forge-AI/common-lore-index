"""Run the installed probe with runner-owned custody and evidence gating."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import file_digest, sha256
from pathlib import Path

from rc010_w6_hosted_custody_check import Docker, capture_baseline, reconcile
from rc010_w6_hosted_custody_intent import RunnerBinding, persist_custody_intent
from rc010_w6_hosted_installed_evidence import MAX_BYTES, HostedCandidate, InstalledPins
from rc010_w6_hosted_receipt_seal import seal_hosted_receipt


@dataclass(frozen=True, slots=True)
class ProbePaths:
    source: Path
    python: Path
    repo: Path
    installed: Path
    wheel: Path
    profile: Path
    docker: Path
    psql: Path
    git: Path
    work: Path


@dataclass(frozen=True, slots=True)
class ProbeOutcome:
    status: str
    recovery_removals: int
    baseline_restored_at_observation: bool
    labels_clear_at_observation: bool
    envelope: bytes | None


@dataclass(frozen=True, slots=True)
class ProbeExit:
    code: int
    group_quiesced: bool
    timed_out: bool = False


def _read_receipt(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError("hosted probe receipt missing")
    with path.open("rb") as handle:
        return handle.read(MAX_BYTES + 1)


def run_probe(
    candidate: HostedCandidate,
    pins: InstalledPins,
    paths: ProbePaths,
    admitted_wheel_sha256: str,
    *,
    docker: Docker,
    invoke: Callable[[list[str]], ProbeExit],
) -> ProbeOutcome:
    """Return an envelope only after the measured happy path closes.

    The bounded invocation returns the probe exit and whether the exact owned
    process group is quiescent. It must use the same daemon as the Docker
    adapter.
    """
    if not all(path.is_absolute() and path.resolve() == path for path in (
        paths.source, paths.python, paths.repo, paths.installed, paths.wheel,
        paths.profile, paths.docker, paths.psql, paths.git, paths.work,
    )):
        raise ValueError("hosted probe paths must be canonical")
    if not paths.work.is_dir() or paths.work.is_relative_to(paths.repo) or any(paths.work.iterdir()):
        raise ValueError("hosted probe requires a fresh runner-owned work directory")
    probe = paths.source.read_bytes()
    if sha256(probe).hexdigest() != pins.probe_sha256:
        raise ValueError("hosted probe source drift")
    with paths.wheel.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != admitted_wheel_sha256:
            raise ValueError("hosted probe wheel drift")
    binding = RunnerBinding(candidate.run_id, candidate.attempt, candidate.merge, candidate.tree,
                            pins.probe_sha256, pins.guest_config, pins.postgres_config)
    token = persist_custody_intent(paths.work / "runner-custody-intent.json", binding)
    before = capture_baseline(docker, binding, token)
    receipt = paths.work / "probe-result.json"
    argv = [
        str(paths.python), "-B", str(paths.source),
        "--repo", str(paths.repo), "--installed", str(paths.installed),
        "--wheel", str(paths.wheel), "--profile", str(paths.profile),
        "--docker", str(paths.docker), "--psql", str(paths.psql),
        "--git", str(paths.git), "--receipt", str(receipt),
        "--candidate-head", candidate.merge, "--candidate-tree", candidate.tree,
        "--candidate-source-parent", candidate.staging, "--wheel-sha256", admitted_wheel_sha256,
        "--postgres-image-id", pins.postgres_config, "--ownership-token", token,
    ]
    exit = invoke(argv)
    if type(exit) is not ProbeExit or type(exit.code) is not int or type(exit.timed_out) is not bool:
        raise ValueError("hosted probe exit observation invalid")
    if exit.group_quiesced is not True:
        return ProbeOutcome("probe_process_group_unresolved", 0, False, False, None)
    status = "probe_timeout_daemon_request_unresolved" if exit.timed_out else "probe_failed"
    observed = reconcile(docker, binding, token, before, probe_exited=exit.group_quiesced)
    envelope = None
    if not exit.timed_out and observed.successful_probe_cleanup(exit.code):
        envelope = seal_hosted_receipt(
            candidate, pins, probe=probe, admitted_wheel_sha256=admitted_wheel_sha256,
            intent=_read_receipt(receipt.with_name(receipt.name + ".intent.json")),
            result=_read_receipt(receipt), probe_exit=exit.code, outer_cleanup_verified=True,
        )
        status = "envelope_ready"
    elif not exit.timed_out and exit.code == 0:
        status = "probe_cleanup_unproven"
    return ProbeOutcome(status, observed.recovery_removals, observed.baseline_restored,
                        observed.labels_clear, envelope)
