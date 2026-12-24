"""Check a separately issued grant and each generated stage's bound inputs."""

from pathlib import Path

from retrieval_public_text_sources import closure_identity
from retrieval_supplement_primitives import strict_json
from retrieval_w5_matched_grade_plan import read_grading_plan
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_rank_plan import read_ranking_plan
from w5_generated_inner_rehearsal import PHASE, RehearsalAuthority
from w5_generated_postgres_bootstrap import GRADE_LOGIN, RANK_LOGIN


SCHEMA = "cloe-w5-generated-native-grant-v1"
APPROVED_STARTS = {"supervisor": 1, "database": 1, "ownership_probe": 2, "rank": 1, "model": 1, "grade": 1}


def bind_grant(raw, *, bundle, bundle_sha256, backings: Path):
    """Reject other scopes and validate each successor instead of echoing approvals."""
    grant = strict_json(raw)
    require_match(type(grant) is dict and set(grant) == {
        "schema", "phase", "mode", "bundle_sha256", "protocol_sha256", "operator_decision_sha256", "maximum_starts",
    }, "w5_generated_grant_shape")
    interruption = bundle.get("fixture_control") == "rank_after_reservation"
    require_match("fixture_control" not in bundle or interruption, "w5_generated_grant_fixture_control")
    approved_starts = APPROVED_STARTS | {"model": 0, "grade": 0} if interruption else APPROVED_STARTS
    require_match(grant["schema"] == SCHEMA and grant["phase"] == PHASE
                  and grant["mode"] == "synthetic" and grant["bundle_sha256"] == digest_value(bundle_sha256)
                  and type(grant["maximum_starts"]) is dict and grant["maximum_starts"] == approved_starts
                  and all(type(value) is int for value in grant["maximum_starts"].values()), "w5_generated_grant_scope")
    protocol = digest_value(grant["protocol_sha256"])
    decision = digest_value(grant["operator_decision_sha256"])
    rank_plan: str | None = None
    stage = "new"
    worker = closure_identity("worker", bundle["model_source_closure"]).removeprefix("sha256:")
    archive = bundle["postgres"]["archive_sha256"].removeprefix("sha256:")

    def verify_start(candidate):
        nonlocal stage
        require_match(stage == "new" and digest_value(candidate) == bundle_sha256, "w5_generated_grant_start")
        stage = "ready"
        return True

    def approve_rank(plan, database):
        nonlocal stage, rank_plan
        require_match(stage == "ready", "w5_generated_grant_rank_order")
        digest_value(database)
        observed = read_ranking_plan(backings / "rank-controls", expected_plan_sha256=plan, mode="synthetic")
        require_match(
            observed.protocol_sha256 == protocol and observed.operator_decision_sha256 == decision
            and observed.split_runtime is not None
            and (observed.split_runtime.rank.login, observed.split_runtime.grade.login) == (RANK_LOGIN, GRADE_LOGIN)
            and observed.runtime.source_sha256 == bundle["roles"]["rank"]["source_manifest_sha256"]
            and observed.runtime.runtime_archive_sha256 == archive and observed.runtime.worker_source_sha256 == worker
            and observed.runtime.artifact_profile_sha256 == bundle["model_artifact_profile_sha256"].removeprefix("sha256:"),
            "w5_generated_grant_rank_plan",
        )
        rank_plan = plan
        stage = "rank"
        return plan

    def approve_model(plan, request):
        nonlocal stage
        require_match(not interruption and stage == "rank" and digest_value(plan) == rank_plan
                      and "sha256:" + digest_value(request.removeprefix("sha256:")) == request,
                      "w5_generated_grant_model_order")
        stage = "model"
        return True

    def approve_grade(plan, terminal, database):
        nonlocal stage
        require_match(not interruption and stage == "model" and rank_plan is not None, "w5_generated_grant_grade_order")
        assert rank_plan is not None
        digest_value(database)
        observed = read_grading_plan(backings / "grade-controls", expected_plan_sha256=plan,
                                     expected_ranking_sha256=rank_plan)
        require_match(
            observed.ranking_terminal_sha256 == digest_value(terminal) and observed.operator_decision_sha256 == decision
            and observed.rank_exit is not None
            and observed.runtime.source_sha256 == bundle["roles"]["grade"]["source_manifest_sha256"]
            and observed.runtime.runtime_sha256 == archive, "w5_generated_grant_grade_plan",
        )
        assert observed.rank_exit is not None
        observed.rank_exit.verify(rank_plan, terminal)
        stage = "grade"
        return plan

    return RehearsalAuthority(bundle_sha256, protocol, decision, verify_start, approve_rank, approve_model, approve_grade)
