"""W5 recovery R2: the launch gate, status mapping and terminal v2 (recovery spec section 3.1; section 9, item 2).

The real ``run_matched_ranking`` runs over generated synthetic archives. Only the runtime is a test double: one
callable object is both the PostgreSQL capture reader that the pair is bound with (``require_postgres_reader``) and
the lexical-admission owner that the floor module reads. The readiness double returns the fit's booleans, a git
identity and ``synthetic_result`` ranks, and fusion slots return ``synthetic_result``. The floor module's three
service seams are stubbed as in R1's detail tests.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.retrieval.lexical_envelopes import LexicalScopeResolution
from common_lore_index.retrieval.query_contracts import QueryScope, refused_envelope
from common_lore_index_test_support.retrieval_w5_matched_fixture import (
    EVALUATOR, bind_synthetic_w5, make_synthetic_archives, ready_fit, synthetic_policy, synthetic_result,
)
from retrieval_body_study_files import publish_member
from retrieval_body_study_journal_io import root_identity
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_attempt import FitObservation, MatchedAttempt
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from retrieval_w5_matched_design import Arm, ObservationState, Postflight, Preflight, Slot
import retrieval_w5_matched_floor as floor
from retrieval_w5_matched_inputs import _lexical_for, load_matched_input
import retrieval_w5_matched_launch as launch
from retrieval_w5_matched_launch import (
    EVALUATOR_MEMBER, MatchedLaunchPlan, MatchedRankingRuntime, MatchedRuntimeWitness, run_matched_ranking,
)
from retrieval_w5_matched_publications import (
    MatchedPublications, bind_matched_provisioning, bind_matched_publications, full_policy_digest,
)
import w5_generated_rank_interrupt_probe as probe

_WITNESS = MatchedRuntimeWitness(*("a" * 64 for _ in range(7)))
_SPLIT = SplitRuntimeAuthority(PostgresAuthority("b" * 64, "rank_fixture"),
                               PostgresAuthority("c" * 64, "grade_fixture"), "d" * 64)
_OTHER = "0" * 64
V1_KEYS = {"schema", "mode", "stage", "report"}
V2_KEYS = V1_KEYS | {"preflight", "postflight", "detailed_preflight", "floor_conditions", "technical_conditions",
                     "measurement_sha256"}
_NULL_V2: dict[str, object] = {"preflight": None, "postflight": None, "detailed_preflight": None, "floor_conditions": [],
            "technical_conditions": [], "measurement_sha256": None}
T10 = "T10_measurement_drift"


def _scope(graph_id: str, request: Any) -> QueryScope:
    return QueryScope(graph_id=graph_id, backend="postgresql", selected_binding_ids=request.selected_binding_ids).validate()


def _resolution(request: Any, *, envelope: Any = None) -> LexicalScopeResolution:
    selected = () if envelope is not None else request.selected_binding_ids
    return LexicalScopeResolution(_scope("graph-generated", request), request.resolved_requested_mode(),
                                  request.effective_query_mode(), selected, selected, (), envelope)


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The floor module's service seams (as in R1), and fusion slots that return the synthetic observation."""
    seams: dict[str, Any] = {"outcome": _resolution}
    monkeypatch.setattr(floor, "resolve_ops_graph", lambda config, graph_id: SimpleNamespace(id=graph_id))
    monkeypatch.setattr(floor, "build_lexical_generation_policy", lambda graph: ("policy", graph.id))
    monkeypatch.setattr(floor, "resolve_lexical_query_scope",
                        lambda *, graph_id, lexical_policy, request: seams["outcome"](request))
    monkeypatch.setattr(launch, "execute_matched_fusion",
                        lambda slot, pair, postgres, **_: synthetic_result(pair, slot.slot))
    return seams


class _Postgres:
    """The pair's capture reader and the admission owner. ``fault`` is raised by every read once it is armed."""

    def __init__(self, capture: Any) -> None:
        self.capture = capture
        self.config = object()
        self.publication = SimpleNamespace(graph_id="graph-generated")
        self.admits = True
        self.fault: BaseException | None = None

    def __call__(self) -> Any:
        if self.fault is not None:
            raise self.fault
        return self.capture

    def admits_lexical(self, request: Any) -> bool:
        return self.admits


class _Baselines:
    def __init__(self, pair: MatchedPublications, fit: Any, fail: BaseException | None) -> None:
        self.pair, self.fit, self.fail = pair, fit, fail
        self._git_identity = (1, 2, 3, 4)
        self.ranked: list[Slot] = []

    def observations(self, publications: MatchedPublications) -> Any:
        assert publications is self.pair
        return self.fit.reachable_baselines if self.fit is not None else {}

    def rank(self, step: Any) -> Any:
        self.ranked.append(step.slot)
        if self.fail is not None:
            raise self.fail
        return synthetic_result(self.pair, step.slot)


class _Launch:
    """Generated roots, archive and runtime for one ``run_matched_ranking`` call."""

    def __init__(self, tmp_path: Path, *, held_out: bool = False, unprovisioned: bool = False,
                 archive: Path | None = None) -> None:
        tmp_path = tmp_path.resolve()
        cohort = "synthetic-non-dry-control" if held_out else "synthetic-matched"
        self.pair, custody, _, captures, _, _ = bind_synthetic_w5(tmp_path, cohort=cohort)
        capture = captures[1]
        if held_out:
            capture = replace(capture, store_configuration_sha256="sha256:" + _SPLIT.rank.configuration_sha256)
        if unprovisioned:
            capture = replace(capture, vector_generation_id=None)
        self.sqlite_capture = captures[0]
        self.held_out, self.unprovisioned = held_out, unprovisioned
        self.attempt, self.evaluator, self.authority, self.grade = (
            tmp_path / name for name in ("attempt", "evaluator", "authority", "grade-authority"))
        for root in (self.attempt, self.evaluator, self.authority, self.grade):
            root.mkdir(mode=0o700)
        publish_member(self.evaluator, EVALUATOR_MEMBER, ((archive or custody) / EVALUATOR).read_bytes())
        self.postgres = _Postgres(capture)
        self.make_fit: Callable[[MatchedPublications, str], Any] = lambda pair, plan: ready_fit(pair)
        self.rank_fault: BaseException | None = None
        self.runtime_fault: BaseException | None = None
        self.cleanup: Callable[[], bool] = lambda: True
        self.arm: tuple[int, BaseException] | None = None
        self.checks = 0
        self.baselines: _Baselines | None = None
        self.opened = 0

    def bind(self, inputs: Any) -> MatchedPublications:
        policy, _ = synthetic_policy()
        options = dict(sqlite=self.pair.sqlite, postgres=self.pair.postgres, sqlite_policy=policy,
                       postgres_policy=policy, expected_policy_sha256=full_policy_digest(policy),
                       read_sqlite_capture=lambda: self.sqlite_capture, read_postgres_capture=self.postgres)
        if self.unprovisioned:
            return bind_matched_provisioning(inputs, **options)._pair
        return bind_matched_publications(inputs, **options)

    def plan(self, expected: str | None = None, **changes: Any) -> MatchedLaunchPlan:
        plan = MatchedLaunchPlan(
            self.pair.inputs.commitment, "held_out" if self.held_out else "synthetic", "e" * 64, "f" * 64, _WITNESS,
            root_identity(self.attempt), root_identity(self.evaluator), root_identity(self.authority),
            root_identity(self.grade), split_runtime=_SPLIT if self.held_out else None,
            expected_measurement_sha256=expected,
        )
        return replace(plan, **changes)

    def check_owner(self) -> None:
        self.checks += 1
        if self.arm is not None and self.checks == self.arm[0]:
            self.postgres.fault = self.arm[1]

    def run(self, plan: MatchedLaunchPlan) -> Any:
        digest = plan.identity()

        @contextmanager
        def open_runtime(inputs: Any) -> Iterator[MatchedRankingRuntime]:
            self.opened += 1
            if self.runtime_fault is not None:
                raise self.runtime_fault
            pair = self.bind(inputs)
            fit = self.make_fit(pair, digest)
            self.baselines = _Baselines(pair, fit, self.rank_fault)
            yield MatchedRankingRuntime(pair, self.baselines, self.postgres, fit,  # type: ignore[arg-type]
                                        lambda *_: pytest.fail("vector reader called"), self.check_owner)

        return run_matched_ranking(
            plan, expected_plan_sha256=digest, evaluator_root=self.evaluator, attempt_root=self.attempt,
            authority_root=self.authority, observe_runtime=lambda: _WITNESS, open_runtime=open_runtime,
            cleanup_verified=lambda: self.cleanup(), observe_rank_authority=lambda: _SPLIT.rank,
            observe_release_artifact=lambda: _SPLIT.release_artifact_sha256,
        )

    def terminal(self, plan: MatchedLaunchPlan) -> dict[str, Any]:
        raw = (self.authority / f"terminal-{plan.identity()}.json").read_bytes()
        terminal = json.loads(raw)
        assert canonical_bytes(terminal) == raw
        return terminal

    def journal(self) -> dict[str, Any] | None:
        path = self.attempt / "ranking" / "matched-ranking.json"
        return json.loads(path.read_bytes()) if path.exists() else None

    def ranked(self) -> list[Slot]:
        return [] if self.baselines is None else self.baselines.ranked

    def measurement(self) -> str:
        """The section 4.4 digest of the ready fit, computed directly by the floor module on an equal binding."""
        pair = self.bind(self.pair.inputs)
        fit = ready_fit(pair)
        result = floor.detailed_preflight(pair, fit, FitObservation, _Baselines(pair, fit, None), self.postgres,
                                          expected_plan_sha256=_OTHER)
        assert result.verdict is Preflight.READY and result.measurement_sha256 is not None
        return result.measurement_sha256


def _below_floor(pair: MatchedPublications, plan: str) -> FitObservation:
    """``F1``: three files without fit document records (21 of 24 eligible)."""
    fit = ready_fit(pair)
    keys = list(fit.document_tokens)
    return replace(fit, document_tokens={key: () if key in keys[:3] else value
                                         for key, value in fit.document_tokens.items()})


def _v2(terminal: dict[str, Any], status: str, stage: str, *, cleanup: str = "proven", **fields: Any) -> None:
    assert set(terminal) == V2_KEYS and terminal["schema"] == "cloe-w5-matched-ranking-terminal-v2"
    assert (terminal["stage"], terminal["report"]["status"], terminal["report"]["cleanup"]) == (stage, status, cleanup)
    assert {key: terminal[key] for key in _NULL_V2} == _NULL_V2 | fields


def _unstarted(journal: dict[str, Any] | None, preflight: str, postflight: str = "verified") -> None:
    assert journal is not None and (journal["preflight"], journal["postflight"]) == (preflight, postflight)
    assert len(journal["slots"]) == 72 and {row["state"] for row in journal["slots"]} == {"unstarted"}


def test_a_complete_ready_run_keeps_the_exact_v1_terminal(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path)
    plan = run.plan()
    report = run.run(plan)
    terminal = run.terminal(plan)
    assert set(terminal) == V1_KEYS and terminal == {
        "schema": "cloe-w5-matched-ranking-terminal-v1", "mode": "synthetic", "stage": "cleanup",
        "report": json.loads(canonical_bytes(asdict(report)))}
    assert (report.status, report.cleanup, report.ranked_slots, report.refused_slots) == ("ranking_complete", "proven", 64, 8)
    assert run.ranked() and {slot.arm for slot in run.ranked()} == {Arm.NATIVE, Arm.LEXICAL}  # fusion is patched


def test_a_complete_held_out_run_with_the_matching_expected_digest_is_v1(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path, held_out=True)
    plan = run.plan(run.measurement())
    report = run.run(plan)
    assert set(run.terminal(plan)) == V1_KEYS and report.status == "ranking_complete"
    assert (report.ranked_slots, report.refused_slots) == (64, 8)


def test_a_below_floor_fit_is_inconclusive_floor_with_its_names(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path)
    run.make_fit = _below_floor
    plan = run.plan()
    run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "inconclusive_floor", "cleanup", preflight="below_floor", postflight="verified",
        detailed_preflight="below_floor", floor_conditions=["F1_eligible_files"],
        measurement_sha256=terminal["measurement_sha256"])
    assert len(terminal["measurement_sha256"]) == 64 and run.ranked() == []
    _unstarted(run.journal(), "below_floor")


def test_below_floor_with_a_technical_postflight_is_technical_failure(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path)
    run.make_fit = _below_floor
    run.arm = (2, OSError("generated capture read failure"))  # the second owner check is the one after the loop
    plan = run.plan()
    run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "technical_failure", "cleanup", preflight="below_floor", postflight="technical_failure",
        detailed_preflight="below_floor", floor_conditions=["F1_eligible_files"],
        measurement_sha256=terminal["measurement_sha256"])
    _unstarted(run.journal(), "below_floor", "technical_failure")


@pytest.mark.parametrize("cleanup", (True, False))
def test_an_inadmissible_postflight_on_the_normal_path_stays_inadmissible(
    tmp_path: Path, service: dict, cleanup: bool,
) -> None:
    run = _Launch(tmp_path)
    run.make_fit = _below_floor
    run.arm = (2, ValueError("matched_input:generated_capture_drift"))
    run.cleanup = lambda: cleanup
    plan = run.plan()
    report = run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "inadmissible", "cleanup", cleanup="proven" if cleanup else "unverified",
        preflight="below_floor", postflight="inadmissible", detailed_preflight="below_floor",
        floor_conditions=["F1_eligible_files"], measurement_sha256=terminal["measurement_sha256"])
    assert report.status == "inadmissible"
    _unstarted(run.journal(), "below_floor", "inadmissible")


@pytest.mark.parametrize("cleanup", (True, False))
def test_an_inadmissible_postflight_on_the_exception_path_stays_inadmissible(
    tmp_path: Path, service: dict, cleanup: bool,
) -> None:
    """``run_next`` raises, ``close`` lowers the postflight, and the replaced cleanup override applies step 1."""
    run = _Launch(tmp_path)
    run.rank_fault = ValueError("matched_input:generated_forbidden_work")
    run.cleanup = lambda: cleanup
    plan = run.plan()
    with pytest.raises(ValueError, match="generated_forbidden_work"):
        run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "inadmissible", "ranking", cleanup="proven" if cleanup else "unverified", preflight="ready",
        postflight="inadmissible", detailed_preflight="ready", measurement_sha256=run.measurement())
    assert run.ranked() == [Slot(1, Arm.NATIVE)]
    journal = run.journal()
    assert journal is not None and journal["postflight"] == "inadmissible"


def test_a_complete_run_with_unproven_cleanup_is_cleanup_unverified(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path)
    run.cleanup = lambda: False
    plan = run.plan()
    report = run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "cleanup_unverified", "cleanup", cleanup="unverified", preflight="ready", postflight="verified",
        detailed_preflight="ready", measurement_sha256=run.measurement())
    assert (report.ranked_slots, report.refused_slots) == (64, 8)


def test_step_5_counts_64_ranked_and_8_control_checked_events(
    tmp_path: Path, service: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A journal whose events are all ranked or control-checked, but 65 and 7, is not complete."""
    real = MatchedAttempt.close

    def close(self: MatchedAttempt, *, postflight: Postflight) -> Any:
        closed = real(self, postflight=postflight)
        events = list(closed.events)
        index = next(i for i, event in enumerate(events) if event.state is ObservationState.CONTROL_CHECKED)
        events[index] = replace(events[index], state=ObservationState.RANKED)
        return replace(closed, events=tuple(events))

    monkeypatch.setattr(MatchedAttempt, "close", close)
    run = _Launch(tmp_path)
    plan = run.plan()
    report = run.run(plan)
    assert (report.status, report.ranked_slots, report.refused_slots) == ("technical_failure", 65, 7)
    _v2(run.terminal(plan), "technical_failure", "cleanup", preflight="ready", postflight="verified",
        detailed_preflight="ready", measurement_sha256=run.measurement())


def test_the_gate_holds_when_the_detailed_verdict_escalates(tmp_path: Path, service: dict) -> None:
    """Journal preflight ``ready``; lexical admission disagrees with the frozen booleans, so the detail gives T9."""
    run = _Launch(tmp_path)
    run.postgres.admits = False
    plan = run.plan()
    run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "technical_failure", "cleanup", preflight="ready", postflight="verified",
        detailed_preflight="technical_failure", technical_conditions=["T9_reachability_disagreement"],
        measurement_sha256=terminal["measurement_sha256"])
    assert run.ranked() == []
    _unstarted(run.journal(), "ready")


def test_the_gate_holds_on_measurement_drift(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path, held_out=True)
    actual = run.measurement()
    plan = run.plan(_OTHER)
    run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "cleanup", preflight="ready", postflight="verified",
        detailed_preflight="ready", technical_conditions=[T10], measurement_sha256=actual)
    assert run.ranked() == []
    _unstarted(run.journal(), "ready")


def test_t10_under_a_below_floor_preflight_is_technical_not_floor(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path, held_out=True)
    run.make_fit = _below_floor
    plan = run.plan(run.measurement())  # the ready fit's digest; the below-floor fit measures differently
    run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "technical_failure", "cleanup", preflight="below_floor", postflight="verified",
        detailed_preflight="below_floor", floor_conditions=["F1_eligible_files"], technical_conditions=[T10],
        measurement_sha256=terminal["measurement_sha256"])
    assert terminal["measurement_sha256"] not in (None, plan.expected_measurement_sha256)
    _unstarted(run.journal(), "below_floor")


def test_t10_with_no_fit_names_t0_and_t10_and_a_null_digest(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path, held_out=True)
    run.make_fit = lambda pair, plan: None
    plan = run.plan(_OTHER)
    run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "cleanup", preflight="technical_failure", postflight="verified",
        detailed_preflight="technical_failure", technical_conditions=["T0_census_shape", T10])
    _unstarted(run.journal(), "technical_failure")


def test_without_an_expected_digest_t10_is_never_evaluated(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path)
    run.make_fit = lambda pair, plan: None
    plan = run.plan()
    run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "cleanup", preflight="technical_failure", postflight="verified",
        detailed_preflight="technical_failure", technical_conditions=["T0_census_shape"])


def test_an_exception_in_the_detailed_evaluation_closes_technical(tmp_path: Path, service: dict) -> None:
    """An unlisted immediate refusal code fails the floor module closed (section 4.3)."""
    service["outcome"] = lambda request: _resolution(request, envelope=refused_envelope(
        requested_mode=request.resolved_requested_mode(), scope=_scope("graph-generated", request),
        refusal_code="generated_unlisted_code"))
    run = _Launch(tmp_path)
    plan = run.plan()
    with pytest.raises(ValueError, match="floor_lexical_refusal_code"):
        run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "ranking", preflight="ready", postflight="technical_failure")
    assert run.ranked() == []
    _unstarted(run.journal(), "ready", "technical_failure")


def test_a_failure_at_stage_evaluator_writes_v2_from_the_initialized_locals(tmp_path: Path, service: dict) -> None:
    run = _Launch(tmp_path, held_out=True)
    run.cleanup = lambda: pytest.fail("cleanup queried before the runtime was entered")
    plan = run.plan(_OTHER, commitment=replace(run.pair.inputs.commitment, evaluation_sha256=_OTHER))
    with pytest.raises(ValueError):
        run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "evaluator", cleanup="unstarted")
    assert run.opened == 0 and run.journal() is None


@pytest.mark.parametrize("cleanup", (True, False))
def test_a_failure_at_stage_runtime_writes_v2_from_the_initialized_locals(
    tmp_path: Path, service: dict, cleanup: bool,
) -> None:
    run = _Launch(tmp_path)
    run.runtime_fault = KeyboardInterrupt()
    run.cleanup = lambda: cleanup
    plan = run.plan()
    with pytest.raises(KeyboardInterrupt):
        run.run(plan)
    status = "technical_failure" if cleanup else "cleanup_unverified"
    _v2(run.terminal(plan), status, "runtime", cleanup="proven" if cleanup else "unverified")
    assert run.opened == 1 and run.journal() is None and not (run.attempt / "ranking").exists()
    if not cleanup:
        # The generated interruption reader accepts exactly this writer's v2 shape (stage runtime, no journal).
        uid = os.getuid()
        reservation = (run.authority / f"reservation-{plan.identity()}.json").read_bytes()
        roots = (run.authority, run.grade, run.attempt)
        owners = tuple((root.lstat().st_dev, root.lstat().st_ino) for root in roots)
        witness = json.loads(probe.verify_generated_interruption_terminal(
            rank_sha256=plan.identity(), authority=run.authority, grade_authority=run.grade, attempt=run.attempt,
            reservation_sha256=sha256(reservation).hexdigest(), guest_uid=uid, expected_owners=owners))
        assert witness["observation_journal_created"] is False


def test_a_lexical_plan_the_comparator_refuses_ends_at_stage_evaluator(tmp_path: Path, service: dict) -> None:
    """Section 4.1 (Appendix D, N1): a generated archive whose case-1 question has no eligible comparator term."""
    archives = make_synthetic_archives()
    cases = json.loads(archives.evaluator["cases.json"])
    native = json.loads(archives.evaluator["native-plans.json"])
    cases[0]["clue"], native[0]["patterns"] = "Is it so?", ["it"]
    with pytest.raises(ValueError, match="lexical_comparator:question_has_no_terms"):
        _lexical_for(cases[0])
    archives.evaluator["cases.json"] = canonical_bytes(cases)
    archives.evaluator["native-plans.json"] = canonical_bytes(native)
    cohort = json.loads(archives.evaluator["cohort.json"])
    cohort["cases_sha256"] = sha256(archives.evaluator["cases.json"]).hexdigest()
    archives.evaluator["cohort.json"] = canonical_bytes(cohort)
    refused = tmp_path.resolve() / "refused"
    commitment = archives.write(refused)
    with pytest.raises(ValueError, match="lexical_comparator:question_has_no_terms"):
        load_matched_input(refused, EVALUATOR, commitment)
    (tmp_path / "launch").mkdir()
    run = _Launch(tmp_path / "launch", archive=refused)
    plan = run.plan(commitment=commitment)
    with pytest.raises(ValueError, match="lexical_comparator:question_has_no_terms"):
        run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "evaluator", cleanup="unstarted")
    assert run.opened == 0 and run.journal() is None


def _shortfall(plan_digest: str | None = None) -> Callable[[MatchedPublications, str], FitObservation]:
    def make(pair: MatchedPublications, plan: str) -> FitObservation:
        fit = ready_fit(pair)
        object.__setattr__(fit, "_shortfall_binding", (id(fit), plan_digest or plan))
        return fit
    return make


def test_the_forced_t7_fit_closes_as_a_v2_that_names_t7(tmp_path: Path, service: dict) -> None:
    """R1's forced shortfall-bound fit without ``F8`` (Appendix D, N4), bound to the approved plan digest."""
    run = _Launch(tmp_path, unprovisioned=True)
    run.make_fit = _shortfall()
    plan = run.plan()
    run.run(plan)
    terminal = run.terminal(plan)
    _v2(terminal, "technical_failure", "cleanup", preflight="technical_failure", postflight="verified",
        detailed_preflight="technical_failure", technical_conditions=["T7_fusion_component_unready"],
        measurement_sha256=terminal["measurement_sha256"])
    _unstarted(run.journal(), "technical_failure")


@pytest.mark.parametrize("held_out", (False, True))
def test_a_fit_bound_to_another_plan_ends_at_stage_runtime_with_no_journal(
    tmp_path: Path, service: dict, held_out: bool,
) -> None:
    """Section 4.2 (Appendix D, N2): refused inside the ``MatchedAttempt`` construction, with and without T10."""
    run = _Launch(tmp_path, held_out=held_out, unprovisioned=True)
    run.make_fit = _shortfall(_OTHER)
    plan = run.plan(_OTHER if held_out else None)
    with pytest.raises(ValueError, match="fusion_component_readiness"):
        run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "runtime")
    assert run.journal() is None and list((run.attempt / "ranking").iterdir()) == []


def test_a_ready_journal_with_a_more_severe_detailed_floor_verdict_is_technical(
    tmp_path: Path, service: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Step 4 needs both preflights ``below_floor``. A real detailed ``F3`` needs a ``False`` boolean, which makes
    the journal ``below_floor`` too, and an ``F3`` code against a ``True`` boolean is ``T9`` (spec section 3.1, the
    "more severe" sentence). The pair is therefore unreachable; forced here, it is technical and issues no slot."""
    monkeypatch.setattr(launch, "launch_preflight",
                        lambda *_, **__: (Preflight.BELOW_FLOOR, ("F3_native_plan_empty",), (), "1" * 64))
    run = _Launch(tmp_path)
    plan = run.plan()
    run.run(plan)
    _v2(run.terminal(plan), "technical_failure", "cleanup", preflight="ready", postflight="verified",
        detailed_preflight="below_floor", floor_conditions=["F3_native_plan_empty"], measurement_sha256="1" * 64)
    assert run.ranked() == []


def test_a_true_boolean_against_an_f3_detail_is_t9_not_a_floor(tmp_path: Path, service: dict) -> None:
    """The real half of the unreachability: the journal stays ``ready`` only with every boolean ``True``."""
    pair = bind_synthetic_w5(tmp_path.resolve())[0]
    tasks = list(pair.inputs.tasks)
    first = next(slot for slot in pair.inputs.slots if slot.arm is Arm.NATIVE)
    tasks[first.ordinal - 1] = replace(tasks[first.ordinal - 1], native_patterns=())
    planless = replace(pair, inputs=replace(pair.inputs, tasks=tuple(tasks)))
    fit = ready_fit(pair)
    postgres = _Postgres(None)
    result = floor.launch_preflight(planless, fit, FitObservation, _Baselines(planless, fit, None), postgres,
                                    expected_plan_sha256=_OTHER, expected_measurement_sha256=None)
    assert result[:3] == (Preflight.TECHNICAL_FAILURE, ("F3_native_plan_empty",), ("T9_reachability_disagreement",))
