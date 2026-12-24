"""Sequence rank, model and grade approvals inside the generated supervisor."""

from dataclasses import dataclass
from collections.abc import Callable

from retrieval_body_study_files import publish_pinned_root_member
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, is_digest
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_rank_plan import ranking_plan_identity
from w5_heldout_authority_channel import HeldOutApprovalPins, private_authority_backing
from w5_heldout_native_owner import HeldOutRankObservation
from w5_native_qualification_stage_frames import make_stage_frame, verify_stage_reply
from w5_retirement_approval_reader_draft import SCHEMA
from w5_retirement_runtime_authority_draft import endpoint_sha256


@dataclass(frozen=True, slots=True)
class StageAuthority:
    rank: Callable[[HeldOutRankObservation], HeldOutApprovalPins]
    model: Callable[[str, str], bool]
    grade: Callable[[str, str, str], str]


def _pin(raw_hex):
    return "sha256:" + digest_value(raw_hex)


def bind_stage_authority(*, publication_sha256, activation_request_sha256, approval_root, exchange):
    """Use host replies only for exact observed stages and keep raw scope local."""
    backing = private_authority_backing(approval_root)
    previous = activation_request_sha256
    stages = iter(("rank", "model", "grade"))
    rank_identity = None

    def authorize(stage, observed):
        nonlocal previous
        require_match(next(stages, None) == stage, "w5_qualification_stage_order")
        request = make_stage_frame(stage, publication_sha256=publication_sha256,
                                   previous_sha256=previous, observed=observed)
        verify_stage_reply(exchange(stage, request), stage=stage, request=request)
        previous = digest_bytes(request)

    def rank(observation):
        nonlocal rank_identity
        require_match(type(observation) is HeldOutRankObservation, "w5_qualification_rank_observation")
        route, endpoint = observation.database_route, observation.endpoint
        observed_rank = _pin(ranking_plan_identity(observation.rank_raw, mode="held_out"))
        scope = canonical_bytes({
            "schema": SCHEMA, "launch_sha256": observed_rank.removeprefix("sha256:"),
            "attachment_sha256": endpoint.attachment_sha256, "catalog_identity": observation.catalog_identity,
            "database": route.database, "supervisor": route.supervisor,
            "server_version_number": route.server_version_number,
        })
        scope_digest = digest_bytes(scope)
        retirement = canonical_bytes({
            "schema": "cloe-w5-retirement-runtime-v1",
            "scope_sha256": scope_digest.removeprefix("sha256:"),
            "endpoint_sha256": endpoint_sha256(endpoint),
        })
        runtime_digest = digest_bytes(retirement)
        authorize("rank", {
            "launch_sha256": observed_rank, "attachment_sha256": _pin(endpoint.attachment_sha256),
            "retirement_scope_sha256": scope_digest, "retirement_runtime_sha256": runtime_digest,
        })
        for name, raw in (("retirement-scope.json", scope), ("retirement-runtime.json", retirement)):
            publish_pinned_root_member(approval_root, name, raw, expected_identity=backing.identity)
        rank_identity = observed_rank.removeprefix("sha256:")
        return HeldOutApprovalPins(rank_identity, runtime_digest.removeprefix("sha256:"))

    def model(launch, request):
        require_match(launch == rank_identity, "w5_qualification_model_rank")
        require_match(is_digest(request), "w5_qualification_model_request_digest")
        authorize("model", {"launch_sha256": _pin(launch), "request_sha256": request})
        return True

    def grade(plan, terminal, database):
        authorize("grade", {"grade_plan_sha256": _pin(plan), "rank_terminal_sha256": _pin(terminal),
                            "database_sha256": _pin(database)})
        return plan

    return StageAuthority(rank, model, grade)
