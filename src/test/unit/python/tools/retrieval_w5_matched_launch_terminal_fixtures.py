"""Shared helpers of the W5 recovery R2 launch-terminal tests (recovery spec section 3.1; section 9, item 2).

Moved unchanged out of ``retrieval_w5_matched_launch_terminal.unit.test.py`` by CLOE-RC010-RELEASE-HYGIENE1 so that
each test module meets the 400-line file-length profile; the tests are in that module and in
``retrieval_w5_matched_launch_terminal_stages.unit.test.py``.
"""


from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from common_lore_index.retrieval.lexical_envelopes import LexicalScopeResolution
from common_lore_index.retrieval.query_contracts import QueryScope
from common_lore_index_test_support.retrieval_w5_matched_fixture import (
    EVALUATOR, bind_synthetic_w5, ready_fit, synthetic_policy, synthetic_result,
)
from retrieval_body_study_files import publish_member
from retrieval_body_study_journal_io import root_identity
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_attempt import FitObservation
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from retrieval_w5_matched_design import Preflight, Slot
import retrieval_w5_matched_floor as floor
from retrieval_w5_matched_launch import (
    EVALUATOR_MEMBER, MatchedLaunchPlan, MatchedRankingRuntime, MatchedRuntimeWitness, run_matched_ranking,
)
from retrieval_w5_matched_publications import (
    MatchedPublications, bind_matched_provisioning, bind_matched_publications, full_policy_digest,
)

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
            yield MatchedRankingRuntime(pair, cast(Any, self.baselines), cast(Any, self.postgres), fit,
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


def _shortfall(plan_digest: str | None = None) -> Callable[[MatchedPublications, str], FitObservation]:
    def make(pair: MatchedPublications, plan: str) -> FitObservation:
        fit = ready_fit(pair)
        object.__setattr__(fit, "_shortfall_binding", (id(fit), plan_digest or plan))
        return fit
    return make
