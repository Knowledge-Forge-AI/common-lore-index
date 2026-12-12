"""Bind the two separate held-out approvals before any guest starts."""

from collections.abc import Callable
from dataclasses import asdict

from retrieval_supplement_primitives import digest_json
from retrieval_w5_matched_inputs import InputCommitment, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRuntimeWitness
from w5_heldout_prepare_primary import PreparedPrimary
from w5_postgres_grade_transition import StudyDatabase
from w5_restored_runtime_role_bindings import bind_rank_plan
from w5_retirement_attachment_draft import Endpoint
from w5_retirement_runtime_authority_draft import ApprovedRetirementRuntime, bind_retirement_runtime


def bind_pre_guest_approvals(
    prepared: PreparedPrimary,
    *,
    rank_raw: bytes,
    expected_rank: str,
    commitment: InputCommitment,
    observed_runtime: MatchedRuntimeWitness,
    retirement_raw: bytes,
    expected_retirement: str,
    retirement_scope_raw: bytes,
    endpoint: Endpoint,
    observe_endpoint: Callable[[], Endpoint],
    route: StudyDatabase,
    catalog_identity: str,
) -> tuple[MatchedLaunchPlan, ApprovedRetirementRuntime]:
    """Read approvals supplied separately from the provisional owner's observations."""
    require_match(type(prepared) is PreparedPrimary, "w5_pre_guest_prepared")
    pins = prepared.runtime.pins
    require_match(pins["input_commitment"] == digest_json(asdict(commitment)), "w5_pre_guest_commitment_pin")
    prepared.runtime.verify_rank_witness(observed_runtime)
    rank = bind_rank_plan(
        rank_raw, approved_plan_sha256=expected_rank, mode="held_out",
        commitment=commitment, reviewed_runtime=observed_runtime,
        restored_archive_sha256=pins["oci_archive"].removeprefix("sha256:"),
        release_wheel_sha256=pins["release_wheel"].removeprefix("sha256:"),
        operator_decision_sha256=prepared.activation.decision_sha256.removeprefix("sha256:"),
        protocol_sha256=pins["protocol"].removeprefix("sha256:"),
    )
    retirement = bind_retirement_runtime(
        envelope_raw=retirement_raw, expected_envelope_sha256=expected_retirement,
        scope_raw=retirement_scope_raw, endpoint=endpoint, observe_endpoint=observe_endpoint,
        route=route, rank_plan=rank, catalog_identity=catalog_identity,
    )
    return rank, retirement
