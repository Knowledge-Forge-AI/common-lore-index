"""One-use grading entrypoint for a separate custodian-owned process."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from retrieval_body_study_files import publish_member
from retrieval_body_study_journal_io import root_identity
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_custody import check_matched_custody
from retrieval_w5_matched_design import Assessment, MetricDelta
from retrieval_w5_matched_grading import grade_closed_ranking
from retrieval_w5_matched_grading_handoff import reopen_released_ranking
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan
from retrieval_w5_matched_postgres import MatchedPostgres
from retrieval_w5_matched_publications import GradeConfigurationBinding, MatchedPublications

GRADE_MEMBER = "matched-grade.tar"


@dataclass(frozen=True, slots=True)
class GraderRuntimeWitness:
    """Attestation of the grader's observed runtime, independent of the ranker."""

    source_sha256: str
    command_sha256: str
    runtime_sha256: str

    def __post_init__(self) -> None:
        for value in asdict(self).values():
            digest_value(value)


@dataclass(frozen=True, slots=True)
class MatchedGradePlan:
    ranking_plan_sha256: str
    ranking_terminal_sha256: str
    operator_decision_sha256: str
    runtime: GraderRuntimeWitness
    grade_owner: tuple[int, int]
    authority_owner: tuple[int, int]
    grade_binding: GradeConfigurationBinding | None = None
    rank_exit: RankExitEvidence | None = None

    def identity(self) -> str:
        require_match(type(self.runtime) is GraderRuntimeWitness, "grade_runtime_shape")
        for value in (self.ranking_plan_sha256, self.ranking_terminal_sha256, self.operator_decision_sha256):
            digest_value(value)
        for owner in (self.grade_owner, self.authority_owner):
            require_match(type(owner) is tuple and len(owner) == 2 and all(type(value) is int for value in owner)
                          and owner[0] >= 0 and owner[1] > 0, "grade_owner_shape")
        plan = asdict(self)
        schema = "cloe-w5-matched-grade-plan-v1"
        if self.rank_exit is None:
            del plan["rank_exit"]
        if self.grade_binding is None:
            require_match(self.rank_exit is None, "grade_rank_exit_evidence")
            del plan["grade_binding"]
        else:
            binding = self.grade_binding
            require_match(type(binding) is GradeConfigurationBinding, "grade_configuration_shape")
            if binding.split_runtime is None:
                require_match(self.rank_exit is None, "grade_rank_exit_evidence")
                del plan["grade_binding"]["split_runtime"]
                schema = "cloe-w5-matched-grade-plan-v2"
            else:
                require_match(type(self.rank_exit) is RankExitEvidence, "grade_rank_exit_evidence")
                assert self.rank_exit is not None
                self.rank_exit.verify(self.ranking_plan_sha256, self.ranking_terminal_sha256)
                schema = "cloe-w5-matched-grade-plan-v3"
        return digest_json({"schema": schema, "plan": plan}).removeprefix("sha256:")


def _metrics(delta: MetricDelta) -> dict[str, str]:
    return {"ndcg": str(delta.ndcg), "mrr": str(delta.mrr), "recall": str(delta.recall)}


def _summary(assessment: Assessment) -> dict[str, object]:
    return {
        "outcome": assessment.outcome.value,
        "contrasts": [
            {"baseline": row.baseline.value, "mean": _metrics(row.mean),
             "fusion_mean": _metrics(row.fusion_mean), "baseline_mean": _metrics(row.baseline_mean),
             "by_family": [[key.value, _metrics(value)] for key, value in row.by_family],
             "by_wording": [[key.value, _metrics(value)] for key, value in row.by_wording]}
            for row in assessment.contrasts
        ],
        "absence_gap_count": len(assessment.absence_gaps),
    }


def run_matched_grading(
    plan: MatchedGradePlan, *, expected_grade_plan_sha256: str, ranking_plan: MatchedLaunchPlan,
    ranking_authority_root: Path, attempt_root: Path, evaluator_root: Path, grade_root: Path, grade_authority_root: Path,
    publications: MatchedPublications, observe_runtime: Callable[[], GraderRuntimeWitness],
    postgres_observer: MatchedPostgres | None = None,
    observe_release_artifact: Callable[[], str] | None = None,
) -> bytes:
    """Consume independent grading authorization after verifying released rank evidence."""
    require_match(type(plan) is MatchedGradePlan and plan.identity() == digest_value(expected_grade_plan_sha256),
                  "grade_plan_binding")
    require_match(type(ranking_plan) is MatchedLaunchPlan and ranking_plan.identity() == plan.ranking_plan_sha256,
                  "grade_ranking_plan_binding")
    require_match(plan.authority_owner == ranking_plan.grade_authority_owner, "grade_authority_binding")
    split = ranking_plan.split_runtime
    if split is None:
        require_match(ranking_plan.mode == "synthetic" and plan.rank_exit is None
                      and (plan.grade_binding is None or plan.grade_binding.split_runtime is None),
                      "grade_split_authority_required")
    else:
        require_match(plan.grade_binding is not None and plan.grade_binding.split_runtime == split
                      and plan.operator_decision_sha256 == ranking_plan.operator_decision_sha256,
                      "grade_split_authority_correspondence")
        require_match(type(postgres_observer) is MatchedPostgres, "grade_observer_readback_required")
        assert postgres_observer is not None
        publications.require_postgres_reader(postgres_observer)
        require_match(publications.postgres is postgres_observer.publication, "grade_observer_publication_binding")
        require_match(postgres_observer.catalog_observer_role == split.grade.login
                      and postgres_observer.retired_rank_role == split.rank.login
                      and postgres_observer.config_digest == "sha256:" + split.grade.configuration_sha256,
                      "grade_observer_readback_binding")
    roots = (ranking_authority_root, attempt_root, evaluator_root, grade_root, grade_authority_root)
    owners = (ranking_plan.authority_owner, ranking_plan.attempt_owner, ranking_plan.evaluator_owner,
              plan.grade_owner, ranking_plan.grade_authority_owner)

    def verify_custody() -> None:
        check_matched_custody(roots, owners, operation="grade")

    def verify_runtime() -> None:
        observed = observe_runtime()
        require_match(type(observed) is GraderRuntimeWitness and observed == plan.runtime, "grade_runtime_binding")
        if split is not None:
            require_match(observe_release_artifact is not None and observe_release_artifact() == split.release_artifact_sha256,
                          "grade_release_artifact")

    verify_custody()
    verify_runtime()
    ranking = reopen_released_ranking(
        ranking_plan, expected_plan_sha256=plan.ranking_plan_sha256,
        expected_terminal_sha256=plan.ranking_terminal_sha256,
        authority_root=ranking_authority_root, attempt_root=attempt_root, publications=publications,
        grade_binding=plan.grade_binding,
    )
    verify_custody()
    verify_runtime()
    publish_member(grade_authority_root, f"grade-reservation-{plan.ranking_plan_sha256}.json", canonical_bytes({
        "schema": "cloe-w5-matched-grade-reservation-v1",
        "grade_plan_sha256": expected_grade_plan_sha256,
        "ranking_terminal_sha256": plan.ranking_terminal_sha256,
        "journal_sha256": ranking.journal_sha256,
    }))
    assessment = None
    try:
        verify_custody()
        verify_runtime()
        candidate = grade_closed_ranking(ranking, publications, grade_root=grade_root, archive_name=GRADE_MEMBER,
                                         grade_binding=plan.grade_binding)
        verify_custody()
        verify_runtime()
        assessment = candidate
    finally:
        require_match(root_identity(grade_authority_root) == plan.authority_owner, "grade_authority_drift")
        raw = canonical_bytes({
            "schema": "cloe-w5-matched-grade-terminal-v1",
            "mode": ranking_plan.mode,
            "grade_plan_sha256": expected_grade_plan_sha256,
            "ranking_terminal_sha256": plan.ranking_terminal_sha256,
            "journal_sha256": ranking.journal_sha256,
            "status": "assessed" if assessment is not None else "technical_failure",
            "assessment": _summary(assessment) if assessment is not None else None,
        })
        publish_member(grade_authority_root, f"grade-terminal-{plan.ranking_plan_sha256}.json", raw)
    return raw
