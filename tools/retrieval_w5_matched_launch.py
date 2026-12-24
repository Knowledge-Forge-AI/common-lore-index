"""One-use ranking controller for a separately authorized runtime owner."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from pathlib import Path
from time import monotonic_ns
from typing import Literal

from retrieval_body_study_files import publish_member
from retrieval_body_study_journal_io import root_identity
from retrieval_public_text_sources import closure_identity
from retrieval_semantic_bridge_transport import ReadyEvent
from retrieval_semantic_experiment_bridge import ComponentExchange
from retrieval_semantic_generator_worker_contracts import PhaseControllerAdmission
from retrieval_semantic_generator_worker_protocol import parse_controller_admission, parse_worker_request
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_attempt import ClosedRanking, FitObservation, MatchedAttempt, RankedObservation, SlotPlan
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from retrieval_w5_matched_baselines import MatchedBaselineReadiness, VectorReader, execute_matched_fusion
from retrieval_w5_matched_custody import check_matched_custody
from retrieval_w5_matched_design import DRY_COHORT, Arm, ObservationState, Postflight, Preflight
from retrieval_w5_matched_floor import launch_preflight
from retrieval_w5_matched_inputs import InputCommitment, MatchedInput, digest_value, load_matched_input, require_match
from retrieval_w5_matched_postgres import MatchedPostgres
from retrieval_w5_matched_publications import MatchedPublications

EVALUATOR_MEMBER = "matched-evaluator.tar"


@dataclass(frozen=True, slots=True)
class MatchedRuntimeWitness:
    """Exact attestations supplied by the runtime owner."""

    source_sha256: str
    command_sha256: str
    worker_source_sha256: str  # Worker closure identity with the sha256: prefix removed.
    artifact_profile_sha256: str
    requirements_sha256: str
    runtime_archive_sha256: str
    publication_recipe_sha256: str

    def __post_init__(self) -> None:
        for value in asdict(self).values():
            digest_value(value)


@dataclass(frozen=True, slots=True)
class MatchedLaunchPlan:
    commitment: InputCommitment
    mode: Literal["synthetic", "held_out"]
    operator_decision_sha256: str
    protocol_sha256: str
    runtime: MatchedRuntimeWitness
    attempt_owner: tuple[int, int]
    evaluator_owner: tuple[int, int]
    authority_owner: tuple[int, int]
    grade_authority_owner: tuple[int, int]
    rank_config_sha256: str | None = None
    split_runtime: SplitRuntimeAuthority | None = None
    expected_measurement_sha256: str | None = None

    def identity(self) -> str:
        require_match(type(self.commitment) is InputCommitment and type(self.runtime) is MatchedRuntimeWitness,
                      "launch_plan_shape")
        require_match(self.mode in ("synthetic", "held_out")
                      and (self.commitment.cohort == DRY_COHORT) == (self.mode == "synthetic"), "launch_cohort_mode")
        digest_value(self.operator_decision_sha256)
        digest_value(self.protocol_sha256)
        owners = (self.attempt_owner, self.evaluator_owner, self.authority_owner, self.grade_authority_owner)
        for owner in owners:
            require_match(type(owner) is tuple and len(owner) == 2 and all(type(value) is int for value in owner)
                          and owner[0] >= 0 and owner[1] > 0, "launch_owner_shape")
        require_match(len(set(owners)) == len(owners), "launch_custody_separation")
        plan = asdict(self)
        schema = "cloe-w5-matched-launch-v2"
        if self.split_runtime is None:
            del plan["split_runtime"]
        else:
            require_match(type(self.split_runtime) is SplitRuntimeAuthority
                          and self.rank_config_sha256 is None, "launch_split_authority")
            schema = "cloe-w5-matched-launch-v4"
        if self.rank_config_sha256 is None:
            del plan["rank_config_sha256"]
        else:
            require_match(self.mode == "synthetic", "launch_configuration_scope")
            digest_value(self.rank_config_sha256)
            schema = "cloe-w5-matched-launch-v3"
        if self.expected_measurement_sha256 is None:
            del plan["expected_measurement_sha256"]
        else:
            require_match(self.split_runtime is not None and self.mode == "held_out", "launch_measurement_scope")
            digest_value(self.expected_measurement_sha256)
            schema = "cloe-w5-matched-launch-v5"
        return digest_json({
            "schema": schema, "plan": plan, "planned_slots": 72,
        }).removeprefix("sha256:")


@dataclass(frozen=True, slots=True)
class MatchedRankingRuntime:
    """The opened runtime owns its publications, fit and concrete arm readers."""

    publications: MatchedPublications
    baselines: MatchedBaselineReadiness
    postgres: MatchedPostgres
    fit: FitObservation | None
    read_exact: VectorReader = field(repr=False)
    check_owner: Callable[[], None] = field(repr=False)
    private_markers: tuple[str, ...] = field(default=(), repr=False)


@dataclass(frozen=True, slots=True)
class MatchedRankingTerminal:
    plan_sha256: str
    elapsed_ns: int
    status: str
    cleanup: str
    planned_slots: int
    ranked_slots: int
    refused_slots: int
    journal_sha256: str | None
    journal_owner: tuple[int, int] | None


def require_matched_worker_admission(
    plan: MatchedLaunchPlan, exchange: ComponentExchange, *,
    expected_plan_sha256: str, expected_request: bytes, expected_admission_sha256: str,
) -> PhaseControllerAdmission:
    """Bind an acknowledged exchange to the separately verified ranking plan."""
    require_match(type(plan) is MatchedLaunchPlan and plan.identity() == digest_value(expected_plan_sha256),
                  "worker_admission_plan")
    require_match(plan.split_runtime is not None or plan.mode == "synthetic", "worker_admission_split_authority")
    require_match(
        type(exchange) is ComponentExchange and type(expected_request) is bytes and type(exchange.request_raw) is bytes
        and exchange.request_raw == expected_request, "worker_admission_request",
    )
    request, _ = parse_worker_request(expected_request)
    request_sha256 = "sha256:" + sha256(expected_request).hexdigest()
    ready = exchange.ready
    require_match(
        type(ready) is ReadyEvent and type(ready.request_sha256) is str and ready.request_sha256 == request_sha256
        and type(ready.request_bytes) is int and ready.request_bytes == len(expected_request)
        and type(exchange.attempt_id) is str and type(ready.attempt_id) is str
        and ready.attempt_id == exchange.attempt_id == request["attempt_id"]
        and type(exchange.nonce) is str and type(ready.nonce) is str and ready.nonce == exchange.nonce
        and request["artifact_profile_identity"] == "sha256:" + plan.runtime.artifact_profile_sha256,
        "worker_admission_request",
    )
    rows = exchange.expected_source_closure
    require_match(
        type(rows) is tuple and bool(rows)
        and all(type(row) is tuple and len(row) == 2 and all(type(value) is str for value in row) for row in rows),
        "worker_admission_source_closure",
    )
    source = dict(rows)
    require_match(
        len(source) == len(rows) and closure_identity("worker", source) == "sha256:" + plan.runtime.worker_source_sha256,
        "worker_admission_source_closure",
    )
    raw = exchange.admission_raw
    require_match(
        type(raw) is bytes and type(exchange.admission_sha256) is str and type(expected_admission_sha256) is str
        and exchange.admission_sha256 == expected_admission_sha256,
        "worker_admission_binding",
    )
    assert isinstance(raw, bytes)
    admission = parse_controller_admission(
        raw, expected_admission_sha256=expected_admission_sha256, request=request, request_sha256=request_sha256,
        source_closure=source,
    )
    require_match(
        admission.operator_authority_sha256 == "sha256:" + plan.operator_decision_sha256
        and dict(admission.gate_references) == {
            "matched_launch": "sha256:" + expected_plan_sha256,
            "matched_protocol": "sha256:" + plan.protocol_sha256,
        },
        "worker_admission_authority",
    )
    return admission


def ranking_reservation(plan: MatchedLaunchPlan, plan_sha256: str) -> bytes:
    return canonical_bytes({
        "schema": "cloe-w5-matched-reservation-v1",
        "plan_sha256": plan_sha256, "mode": plan.mode, "planned_slots": 72,
    })


def run_matched_ranking(
    plan: MatchedLaunchPlan, *, expected_plan_sha256: str, evaluator_root: Path, attempt_root: Path, authority_root: Path,
    observe_runtime: Callable[[], MatchedRuntimeWitness],
    open_runtime: Callable[[MatchedInput], AbstractContextManager[MatchedRankingRuntime]],
    cleanup_verified: Callable[[], bool],
    observe_rank_config: Callable[[], str] | None = None,
    observe_rank_authority: Callable[[], PostgresAuthority] | None = None,
    observe_release_artifact: Callable[[], str] | None = None,
) -> MatchedRankingTerminal:
    """Consume an exact launch and publish terminal evidence. Ranking has no grader handle."""
    require_match(type(plan) is MatchedLaunchPlan and plan.identity() == digest_value(expected_plan_sha256),
                  "launch_plan_binding")
    split = plan.split_runtime
    require_match(split is not None or plan.mode == "synthetic", "launch_split_authority_required")
    rank_config = plan.rank_config_sha256 if split is None else split.rank.configuration_sha256
    roots = (attempt_root, evaluator_root, authority_root)
    owners = (plan.attempt_owner, plan.evaluator_owner, plan.authority_owner)

    def verify_custody() -> None:
        check_matched_custody(roots, owners, operation="launch")

    def verify_runtime() -> None:
        observed = observe_runtime()
        require_match(type(observed) is MatchedRuntimeWitness and observed == plan.runtime, "launch_runtime_binding")
        if split is not None:
            require_match(observe_rank_authority is not None and observe_rank_authority() == split.rank,
                          "launch_rank_authority")
            require_match(observe_release_artifact is not None and observe_release_artifact() == split.release_artifact_sha256,
                          "launch_release_artifact")
        elif rank_config is not None:
            require_match(observe_rank_config is not None and observe_rank_config() == rank_config,
                          "launch_rank_configuration")

    verify_custody()
    verify_runtime()
    verify_custody()
    start = monotonic_ns()
    publish_member(authority_root, f"reservation-{expected_plan_sha256}.json", ranking_reservation(plan, expected_plan_sha256))
    status, cleanup, stage = "technical_failure", "unstarted", "evaluator"
    journal: ClosedRanking | None = None
    runtime_entered = False
    detailed_verdict, floor_conditions, technical_conditions, measurement_sha256 = None, None, None, None
    try:
        verify_custody()
        verify_runtime()
        inputs = load_matched_input(evaluator_root, EVALUATOR_MEMBER, plan.commitment)
        verify_custody()
        stage = "runtime"
        runtime_entered = True
        with open_runtime(inputs) as runtime:
            require_match(type(runtime) is MatchedRankingRuntime and runtime.publications.inputs is inputs,
                          "launch_runtime_publications")
            pair = runtime.publications
            pair.require_postgres_reader(runtime.postgres)
            if rank_config is not None:
                pair.revalidate()
                require_match(pair.postgres_capture.store_configuration_sha256 == "sha256:" + rank_config,
                              "launch_rank_capture_configuration")

            def current() -> None:
                verify_custody()
                verify_runtime()
                runtime.check_owner()

            def rank(slot: SlotPlan) -> RankedObservation | None:
                if slot.slot.arm is Arm.FUSION:
                    return execute_matched_fusion(
                        slot, pair, runtime.postgres, read_exact_v2=runtime.read_exact,
                        private_markers=runtime.private_markers,
                    )
                return runtime.baselines.rank(slot)

            current()
            observations = runtime.baselines.observations(pair)
            if runtime.fit is not None:
                require_match(runtime.fit.reachable_baselines == observations, "launch_fit_baseline_binding")
            ledger = attempt_root / "ranking"
            ledger.mkdir(mode=0o700)
            attempt = MatchedAttempt(pair, runtime.fit, journal_root=ledger, launch_plan_sha256=expected_plan_sha256)
            stage = "ranking"
            try:
                detailed_verdict, floor_conditions, technical_conditions, measurement_sha256 = launch_preflight(
                    pair, runtime.fit, FitObservation, runtime.baselines, runtime.postgres,
                    expected_plan_sha256=expected_plan_sha256,
                    expected_measurement_sha256=plan.expected_measurement_sha256,
                )
                ranking_gate = (
                    attempt.preflight is Preflight.READY and detailed_verdict is Preflight.READY
                    and (plan.expected_measurement_sha256 is None
                         or plan.expected_measurement_sha256 == measurement_sha256)
                )
                if ranking_gate:
                    while attempt.run_next(rank, check_owner=current):
                        pass
                current()
            except BaseException:
                journal = attempt.close(postflight=Postflight.TECHNICAL_FAILURE)
                raise
            journal = attempt.close(postflight=Postflight.VERIFIED)
            stage = "cleanup"
        # Recovery spec section 3.1, steps 1 and 3-6; step 2 (cleanup) is applied in the finally.
        if journal.postflight is Postflight.INADMISSIBLE or journal.preflight is Preflight.INADMISSIBLE:
            status = "inadmissible"
        elif (
            journal.preflight is Preflight.TECHNICAL_FAILURE or journal.postflight is Postflight.TECHNICAL_FAILURE
            or detailed_verdict is Preflight.TECHNICAL_FAILURE or technical_conditions
        ):
            status = "technical_failure"
        elif (
            journal.preflight is Preflight.BELOW_FLOOR and detailed_verdict is Preflight.BELOW_FLOOR
            and all(event.state is ObservationState.UNSTARTED for event in journal.events)
            and floor_conditions and not technical_conditions
        ):
            status = "inconclusive_floor"
        elif (
            journal.preflight is Preflight.READY and detailed_verdict is Preflight.READY
            and journal.postflight is Postflight.VERIFIED
            and sum(event.state is ObservationState.RANKED for event in journal.events) == 64
            and sum(event.state is ObservationState.CONTROL_CHECKED for event in journal.events) == 8
        ):
            status = "ranking_complete"
    finally:
        if runtime_entered:
            try:
                cleanup = "proven" if cleanup_verified() is True else "unverified"
            except Exception:
                cleanup = "unverified"
            if journal is not None and (
                journal.postflight is Postflight.INADMISSIBLE or journal.preflight is Preflight.INADMISSIBLE
            ):
                status = "inadmissible"
            elif cleanup != "proven":
                status = "cleanup_unverified"
        events = journal.events if journal is not None else ()
        report = MatchedRankingTerminal(
            expected_plan_sha256, monotonic_ns() - start, status, cleanup, 72,
            sum(item.state is ObservationState.RANKED for item in events),
            sum(item.state is ObservationState.CONTROL_CHECKED for item in events),
            journal.journal_sha256 if journal is not None else None,
            journal.owner_identity if journal is not None else None,
        )
        require_match(root_identity(authority_root) == plan.authority_owner, "launch_authority_drift")
        publish_member(authority_root, f"terminal-{expected_plan_sha256}.json", canonical_bytes({
            "schema": "cloe-w5-matched-ranking-terminal-v1", "mode": plan.mode, "stage": stage, "report": asdict(report),
        } if status == "ranking_complete" else {
            "schema": "cloe-w5-matched-ranking-terminal-v2", "mode": plan.mode, "stage": stage, "report": asdict(report),
            "preflight": journal.preflight.value if journal is not None else None,
            "postflight": journal.postflight.value if journal is not None else None,
            "detailed_preflight": detailed_verdict.value if detailed_verdict is not None else None,
            "floor_conditions": sorted(floor_conditions or ()),
            "technical_conditions": sorted(technical_conditions or ()),
            "measurement_sha256": measurement_sha256,
        }))
    return report
