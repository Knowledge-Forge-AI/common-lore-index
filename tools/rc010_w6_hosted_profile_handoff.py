"""Admit the component's exported profile for the exact installed attempt."""

from collections.abc import Mapping
from pathlib import Path

from ci.d12_hosted_evidence import validate_sealed_d12_evidence
from ci.qualification_rust_shape import MAX_QUALIFICATION_REPORT_BYTES
from common_lore_index.extractors.rust_pilot.prepared_profile import load_profile
from rc010_w6_hosted_installed_evidence import HostedCandidate, InstalledPins
from retrieval_supplement_primitives import strict_json


def verify_profile_handoff(
    candidate: HostedCandidate,
    pins: InstalledPins,
    *,
    d12: Mapping[str, object],
    component_report: Path,
    profile: Path,
) -> str:
    """Require a same-candidate, native upstream pass and an exact disk profile."""
    if type(candidate.attempt) is not int or candidate.attempt != 1:
        raise ValueError("installed_handoff_attempt")
    if validate_sealed_d12_evidence(d12, require_positive_qualification=True):
        raise ValueError("installed_handoff_d12")
    pr = d12["pr_binding"]
    if not isinstance(pr, dict) or (pr["repository"], pr["run_id"], pr["run_attempt"], pr["candidate_base_parent"],
            pr["candidate_head_parent"], pr["candidate_sha"], pr["candidate_tree"]) != (
            candidate.repository, candidate.run_id, candidate.attempt, candidate.base,
            candidate.staging, candidate.merge, candidate.tree):
        raise ValueError("installed_handoff_d12_binding")
    for path in (component_report, profile):
        if not path.is_absolute() or path.resolve() != path:
            raise ValueError("installed_handoff_path")
    if not component_report.is_file():
        raise ValueError("installed_handoff_component_missing")
    with component_report.open("rb") as stream:
        raw = stream.read(MAX_QUALIFICATION_REPORT_BYTES + 1)
    report = strict_json(raw, maximum_bytes=MAX_QUALIFICATION_REPORT_BYTES)
    if (type(report) is not dict or report.get("schema") != "cloe-rust-pilot-qualification-report-v1"
            or report.get("candidate_sha") != candidate.merge or report.get("result") != "passed"
            or report.get("qualified") is not True):
        raise ValueError("installed_handoff_component_binding")
    evidence = report.get("evidence")
    counters = report.get("counters")
    if (type(evidence) is not dict or evidence.get("mode") != "native"
            or evidence.get("source") != "native_controller_audit" or type(counters) is not dict):
        raise ValueError("installed_handoff_component_native")
    downloads = counters.get("downloads")
    if (type(downloads) is not dict or set(downloads) != {"basis", "cross_checked", "value"}
            or downloads["basis"] != "exact-transfer" or downloads["cross_checked"] is not True
            or type(downloads["value"]) is not int or downloads["value"] != 2):
        raise ValueError("installed_handoff_component_downloads")
    verified = load_profile(profile, server_cpu="x86_64")
    if verified.profile_sha256 != pins.profile_sha256:
        raise ValueError("installed_handoff_profile_digest")
    return verified.profile_sha256
