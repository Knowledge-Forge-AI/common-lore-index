"""W5 recovery R1: the second ``classify_preflight`` caller and the ``MatchedAttempt`` shortfall rule (spec sections
3.1 and 4.2; Appendix D, N2 and N4). The terminal v2 that names ``T7`` belongs to R2.

The worker predicate is driven through ``bind_worker_ranking_runtime`` with stubbed plan, response and fit owners;
the pair, the classifier and ``MatchedAttempt`` are real, on the unrelated synthetic cohort.
"""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index_test_support.retrieval_w5_matched_fixture import bind_synthetic_w5, ready_fit, synthetic_policy
from retrieval_public_text_contracts import PrivateMarkerScope
from retrieval_w5_matched_attempt import FitObservation, MatchedAttempt, classify_preflight
from retrieval_w5_matched_design import ObservationState, Postflight, Preflight
from retrieval_w5_matched_publications import (
    MatchedPublications, ProvisioningPublications, bind_matched_provisioning, full_policy_digest,
)
import w5_native_rank_worker as worker

_PLAN = "a" * 64
_OTHER = "c" * 64


def _ranking_pair(tmp_path: Path) -> tuple[MatchedPublications, Path]:
    pair, _, ledger, _, _, _ = bind_synthetic_w5(tmp_path)
    return pair, ledger


def _unprovisioned(tmp_path: Path) -> tuple[MatchedPublications, Path]:
    """The same synthetic pair, verified before any vector generation exists (the partial-generation state)."""
    pair, _, ledger, captures, _, _ = bind_synthetic_w5(tmp_path)
    captures[1] = replace(captures[1], vector_generation_id=None)
    policy, _ = synthetic_policy()
    capture = bind_matched_provisioning(
        pair.inputs, sqlite=pair.sqlite, postgres=pair.postgres, sqlite_policy=policy, postgres_policy=policy,
        expected_policy_sha256=full_policy_digest(policy),
        read_sqlite_capture=lambda: captures[0], read_postgres_capture=lambda: captures[1],
    )
    return capture._pair, ledger


def _bound(fit: FitObservation, plan: str = _PLAN) -> FitObservation:
    object.__setattr__(fit, "_shortfall_binding", (id(fit), plan))
    return fit


def _forced_t7(pair: MatchedPublications) -> FitObservation:
    """A shortfall-bound fit with no record over 512 tokens: ``T7``, never a floor."""
    return _bound(ready_fit(pair))


def _close_unstarted(attempt: MatchedAttempt, expected: Preflight) -> None:
    assert attempt.preflight is expected and attempt.next_slot() is None
    assert not attempt.run_next(lambda _: pytest.fail("rank invoked"), check_owner=lambda: None)
    journal = attempt.close(postflight=Postflight.VERIFIED)
    assert journal.preflight is expected and journal.postflight is Postflight.VERIFIED and len(journal.events) == 72
    assert all(event.state is ObservationState.UNSTARTED for event in journal.events)


@pytest.mark.parametrize("unprovisioned", (False, True))
def test_a_forced_t7_fit_constructs_issues_no_slot_and_closes_72_unstarted(tmp_path: Path, unprovisioned: bool) -> None:
    pair, ledger = (_unprovisioned if unprovisioned else _ranking_pair)(tmp_path)
    fit = _forced_t7(pair)
    assert classify_preflight(pair, fit) is Preflight.TECHNICAL_FAILURE
    _close_unstarted(MatchedAttempt(pair, fit, journal_root=ledger, launch_plan_sha256=_PLAN), Preflight.TECHNICAL_FAILURE)


def test_an_over_limit_partial_fit_still_closes_below_floor(tmp_path: Path) -> None:
    pair, ledger = _unprovisioned(tmp_path)
    fit = ready_fit(pair)
    over = _bound(replace(fit, query_tokens=dict(fit.query_tokens) | {min(fit.query_tokens): 513}))
    _close_unstarted(MatchedAttempt(pair, over, journal_root=ledger, launch_plan_sha256=_PLAN), Preflight.BELOW_FLOOR)


def test_a_fit_bound_to_another_plan_is_refused_before_any_journal(tmp_path: Path) -> None:
    pair, ledger = _unprovisioned(tmp_path)
    fit = _bound(ready_fit(pair), _OTHER)
    assert classify_preflight(pair, fit) is Preflight.TECHNICAL_FAILURE
    with pytest.raises(ValueError, match="matched_input:fusion_component_readiness$"):
        MatchedAttempt(pair, fit, journal_root=ledger, launch_plan_sha256=_PLAN)
    with pytest.raises(ValueError, match="matched_input:fusion_component_readiness$"):
        MatchedAttempt(pair, replace(fit), journal_root=ledger, launch_plan_sha256=_OTHER)
    assert list(ledger.iterdir()) == []


def test_a_ready_shortfall_fit_is_still_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The rule is "not READY": a READY verdict for a shortfall-bound fit stays a refusal."""
    pair, ledger = _unprovisioned(tmp_path)
    monkeypatch.setattr("retrieval_w5_matched_attempt.boolean_preflight", lambda *_: Preflight.READY)
    with pytest.raises(ValueError, match="matched_input:fit_shortfall$"):
        MatchedAttempt(pair, _forced_t7(pair), journal_root=ledger, launch_plan_sha256=_PLAN)
    assert list(ledger.iterdir()) == []


class _Plan:
    def __init__(self, pair: MatchedPublications) -> None:
        self.commitment = pair.inputs.commitment
        self.split_runtime = object()
        self.runtime = SimpleNamespace(artifact_profile_sha256="2" * 64)

    def identity(self) -> str:
        return _PLAN


class _Response:
    generation = SimpleNamespace(partial=True)
    controller_admission_sha256 = "admission-generated"
    request_sha256 = "request-generated"


def _bind_partial(monkeypatch: pytest.MonkeyPatch, pair: MatchedPublications, fit: FitObservation) -> Any:
    seen: dict[str, Any] = {}

    def fit_owner(bound: MatchedPublications, postgres: Any, preparation: Any, response: Any, **options: Any) -> Any:
        seen.update(options, pair=bound)
        return fit

    monkeypatch.setattr(worker, "MatchedLaunchPlan", _Plan)
    monkeypatch.setattr(worker, "VerifiedWorkerResponse", _Response)
    monkeypatch.setattr(worker, "matched_worker_fit", fit_owner)
    catalog, readiness = object(), object()
    runtime = worker.bind_worker_ranking_runtime(
        _Plan(pair), approved_plan_sha256=_PLAN, capture=ProvisioningPublications(pair),  # type: ignore[arg-type]
        postgres=SimpleNamespace(study_catalog=catalog), catalog=catalog, preparation=None,  # type: ignore[arg-type]
        scope=PrivateMarkerScope.create(("SYNTHETIC_PRIVATE_MARKER",)), response=_Response(),  # type: ignore[arg-type]
        expected_request_sha256="request-generated", expected_admission_sha256="admission-generated",
        attest_baselines=lambda bound: readiness, rebind_ranking=lambda: pytest.fail("rebind"),  # type: ignore[arg-type,return-value]
        check_owner=lambda: None,
    )
    assert seen["pair"] is pair and seen["launch_plan_sha256"] == _PLAN and seen["baseline_readiness"] is readiness
    return runtime


@pytest.mark.parametrize("kind,expected", (
    ("t7", Preflight.TECHNICAL_FAILURE), ("zero_token", Preflight.TECHNICAL_FAILURE),
    ("over_limit", Preflight.BELOW_FLOOR),
))
def test_the_worker_predicate_accepts_any_partial_fit_that_is_not_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, expected: Preflight,
) -> None:
    pair, ledger = _unprovisioned(tmp_path)
    fit = ready_fit(pair)
    ordinal = min(fit.query_tokens)
    if kind != "t7":
        fit = replace(fit, query_tokens=dict(fit.query_tokens) | {ordinal: 0 if kind == "zero_token" else 513})
    fit = _bound(fit)
    runtime = _bind_partial(monkeypatch, pair, fit)
    assert runtime.fit is fit and runtime.publications is pair
    with pytest.raises(ValueError, match="w5_native_worker_partial_vector"):
        runtime.read_exact(None)
    _close_unstarted(MatchedAttempt(pair, runtime.fit, journal_root=ledger, launch_plan_sha256=_PLAN), expected)


def test_the_worker_predicate_refuses_a_ready_partial_fit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pair, _ = _unprovisioned(tmp_path)
    monkeypatch.setattr(worker, "classify_preflight", lambda *_: Preflight.READY)
    with pytest.raises(ValueError, match="matched_input:w5_native_worker_partial_fit$"):
        _bind_partial(monkeypatch, pair, _forced_t7(pair))
