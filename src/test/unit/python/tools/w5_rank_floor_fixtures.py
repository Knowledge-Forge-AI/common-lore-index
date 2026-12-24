"""Generated floor runs for the W5 recovery R3b tests; synthetic archives only, no Docker.

``FloorRun`` drives the real ``run_matched_ranking`` (held-out mode, split runtime) over the unchanged synthetic
test support with an ``F1`` fit, as R2's terminal tests do, so its journal, event chain and v2 terminal are exactly
what launch writes for ``inconclusive_floor``. Only the runtime and the floor module's service seams are doubles.
``forge_*`` rewrite the guest-side journal, the chain (with the real ``MatchedJournal``) and the terminal digest
consistently, so each forged variant reaches the one host check it targets. The helpers then copy the evidence,
witness the terminal and accept it on the host, all with the real R3a and R3b modules.

W5REC-R4a: ``GeneratedRank`` is the same real launch for any approved plan and roots, so an end-to-end operational
run can rank its own lease's plan: with two lexical entries for one file (``F5``), before vector generation (the
partial-generation state, with a shortfall-bound fit) or with any fit. ``supervise_floor`` (moved from R3b's owner
test) drives the real sequential supervisor's floor branch.

W5REC-R10 (ruling N10-3): ``GeneratedRank.run`` first publishes the rank custody envelope with the real
``publish_rank_custody``, as ``execute_rank`` does before ``run_matched_ranking``, so every rank authority here
holds the custody file, the reservation and the terminal, and the witness census runs on the real member set.
"""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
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
from retrieval_supplement_primitives import canonical_bytes, digest_json
from retrieval_w5_matched_attempt import FitObservation
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
import retrieval_w5_matched_floor as floor
from retrieval_w5_matched_journal import MatchedJournal
import retrieval_w5_matched_launch as launch
from retrieval_w5_matched_launch import (
    EVALUATOR_MEMBER, MatchedLaunchPlan, MatchedRankingRuntime, MatchedRuntimeWitness, run_matched_ranking,
)
from retrieval_w5_matched_publications import (
    MatchedPublications, bind_matched_provisioning, bind_matched_publications, full_policy_digest,
)
from w5_native_custody_base import ConfigurationEvidence, RankCustodyEvidence
from w5_native_rank_exit_witness import RankTerminalEvidence, issue_rank_terminal_evidence
import w5_native_sequential_supervisor as supervisor
from w5_rank_custody_envelope import publish_rank_custody
from w5_rank_evidence_custody import JOURNAL, RankEvidence, copy_rank_evidence
from w5_rank_floor_journal import RankTerminalObservation, accept_rank_terminal

WITNESS = MatchedRuntimeWitness(*("a" * 64 for _ in range(7)))
SPLIT = SplitRuntimeAuthority(PostgresAuthority("b" * 64, "rank_fixture"),
                              PostgresAuthority("c" * 64, "grade_fixture"), "d" * 64)
IMAGE, PHASE, CONTAINER = "sha256:" + "e" * 64, "generated", "f" * 64


def floor_service(monkeypatch: Any) -> None:
    """The floor module's three service seams, as R1 and R2 stub them; fusion returns the synthetic observation."""
    def resolution(request: Any) -> LexicalScopeResolution:
        scope = QueryScope(graph_id="graph-generated", backend="postgresql",
                           selected_binding_ids=request.selected_binding_ids).validate()
        return LexicalScopeResolution(scope, request.resolved_requested_mode(), request.effective_query_mode(),
                                      request.selected_binding_ids, request.selected_binding_ids, (), None)

    monkeypatch.setattr(floor, "resolve_ops_graph", lambda config, graph_id: SimpleNamespace(id=graph_id))
    monkeypatch.setattr(floor, "build_lexical_generation_policy", lambda graph: ("policy", graph.id))
    monkeypatch.setattr(floor, "resolve_lexical_query_scope",
                        lambda *, graph_id, lexical_policy, request: resolution(request))
    monkeypatch.setattr(launch, "execute_matched_fusion",
                        lambda slot, pair, postgres, **_: synthetic_result(pair, slot.slot))


class _Postgres:
    def __init__(self, capture: Any) -> None:
        self.capture, self.config = capture, object()
        self.publication = SimpleNamespace(graph_id="graph-generated")

    def __call__(self) -> Any:
        return self.capture

    def admits_lexical(self, request: Any) -> bool:
        return True


class _Baselines:
    def __init__(self, pair: MatchedPublications, fit: Any) -> None:
        self.pair, self.fit, self._git_identity = pair, fit, (1, 2, 3, 4)

    def observations(self, publications: MatchedPublications) -> Any:
        return self.fit.reachable_baselines

    def rank(self, step: Any) -> Any:
        raise AssertionError("a floor run never ranks a slot")


def below_floor(pair: MatchedPublications) -> FitObservation:
    """``F1``: three files without fit document records (21 of 24 eligible)."""
    fit = ready_fit(pair)
    keys = list(fit.document_tokens)
    return replace(fit, document_tokens={key: () if key in keys[:3] else value
                                         for key, value in fit.document_tokens.items()})


@dataclass
class Exit:
    identifier: str = CONTAINER
    image: str = IMAGE
    phase: str = PHASE
    exit_code: int = 0
    oom_killed: bool = False
    interrupted: bool = False


def shortfall_fit(*, query_tokens: int | None = None) -> Callable[[MatchedPublications, str], FitObservation]:
    """A ready fit bound as a shortfall to the run's own plan digest: ``T7``, or ``F8`` with an over-limit record."""
    def make(pair: MatchedPublications, plan: str) -> FitObservation:
        fit = ready_fit(pair)
        if query_tokens is not None:
            fit = replace(fit, query_tokens=dict(fit.query_tokens) | {min(fit.query_tokens): query_tokens})
        object.__setattr__(fit, "_shortfall_binding", (id(fit), plan))
        return fit
    return make


class GeneratedRank:
    """The real held-out ``run_matched_ranking`` over a generated cohort, for any plan whose commitment is ours.

    ``entries`` sets lexical entry counts by inventory index (``{0: 2}`` is ``F5``); ``unprovisioned`` binds the
    pair before any vector generation exists; ``make_fit(pair, plan_digest)`` builds the fit (ready by default).
    The PostgreSQL capture names the plan's rank configuration, as the held-out launch requires.
    """

    def __init__(self, scratch: Path, *, configuration_sha256: str, entries: Mapping[int, int] | None = None,
                 unprovisioned: bool = False,
                 make_fit: Callable[[MatchedPublications, str], Any] | None = None) -> None:
        scratch.mkdir(parents=True, exist_ok=True)
        self.pair, self.custody, _, captures, _, _ = bind_synthetic_w5(scratch.resolve(),
                                                                       cohort="synthetic-non-dry-control")
        capture = replace(captures[1], store_configuration_sha256="sha256:" + configuration_sha256)
        rows = list(capture.files)
        for index, count in (entries or {}).items():
            rows[index] = replace(rows[index], lexical_entries=count)
        capture = replace(capture, files=tuple(rows))
        if unprovisioned:
            capture = replace(capture, vector_generation_id=None)
        self.sqlite_capture, self.postgres = captures[0], _Postgres(capture)
        self.unprovisioned = unprovisioned
        self.make_fit = make_fit or (lambda pair, _plan: ready_fit(pair))

    def publish_evaluator(self, root: Path) -> None:
        publish_member(root, EVALUATOR_MEMBER, (self.custody / EVALUATOR).read_bytes())

    def bind(self, inputs: Any) -> MatchedPublications:
        policy, _ = synthetic_policy()
        options: dict[str, Any] = dict(
            sqlite=self.pair.sqlite, postgres=self.pair.postgres, sqlite_policy=policy, postgres_policy=policy,
            expected_policy_sha256=full_policy_digest(policy), read_sqlite_capture=lambda: self.sqlite_capture,
            read_postgres_capture=self.postgres)
        if self.unprovisioned:
            return bind_matched_provisioning(inputs, **options)._pair
        return bind_matched_publications(inputs, **options)

    def run(self, plan: MatchedLaunchPlan, *, attempt: Path, evaluator: Path, authority: Path) -> Any:
        digest = plan.identity()
        split = plan.split_runtime
        assert split is not None
        # As ``execute_rank`` does: the real custody envelope first, then the reservation and terminal (N10-3).
        self.custody_sha256 = publish_rank_custody(authority, RankCustodyEvidence(
            digest, (plan.attempt_owner, plan.evaluator_owner, (1000, 9), plan.authority_owner),
            ConfigurationEvidence((1000, 10), "c" * 64, ("b" * 64,), split.rank.configuration_sha256)))

        @contextmanager
        def open_runtime(inputs: Any) -> Iterator[MatchedRankingRuntime]:
            pair = self.bind(inputs)
            fit = self.make_fit(pair, digest)
            yield MatchedRankingRuntime(pair, cast(Any, _Baselines(pair, fit)), cast(Any, self.postgres), fit,
                                        lambda *_: None, lambda: None)

        return run_matched_ranking(
            plan, expected_plan_sha256=digest, evaluator_root=evaluator, attempt_root=attempt,
            authority_root=authority, observe_runtime=lambda: plan.runtime, open_runtime=open_runtime,
            cleanup_verified=lambda: True, observe_rank_authority=lambda: split.rank,
            observe_release_artifact=lambda: split.release_artifact_sha256,
        )


def witness_rank(plan: MatchedLaunchPlan, *, authority: Path, grade_authority: Path, assessment: Path | None,
                 evidence: RankEvidence, exit: Exit | None = None,
                 cleanup_verified: Callable[[], bool] = lambda: True) -> RankTerminalEvidence:
    """The owner-side witness of a non-complete terminal, before teardown (the real R3b module)."""
    return issue_rank_terminal_evidence(
        exit or Exit(), approved_container=(CONTAINER, IMAGE, PHASE), plan=plan, approved_plan_sha256=plan.identity(),
        authority=authority, host_authority_owner=root_identity(authority), guest_uid=os.getuid(),
        verify_rank_and_worker_cleanup=cleanup_verified, evidence=evidence, grade_authority=grade_authority,
        assessment=assessment,
    )


class FloorRun:
    """One held-out ``inconclusive_floor`` rank under ``tmp_path`` and its host-side witness and acceptance."""

    def __init__(self, tmp_path: Path, make_fit: Callable[[MatchedPublications], Any] = below_floor) -> None:
        tmp_path.mkdir(parents=True, exist_ok=True)
        tmp_path = tmp_path.resolve()
        self.generated = GeneratedRank(tmp_path, configuration_sha256=SPLIT.rank.configuration_sha256,
                                       make_fit=lambda pair, _plan: self.make_fit(pair))
        self.pair = self.generated.pair
        self.attempt, self.evaluator, self.authority, self.grade, self.assessment, self.evidence = (
            tmp_path / name for name in ("attempt", "evaluator", "authority", "grade-authority", "assessment",
                                         "rank-evidence"))
        for root in (self.attempt, self.evaluator, self.authority, self.grade, self.assessment, self.evidence):
            root.mkdir(mode=0o700)
        self.generated.publish_evaluator(self.evaluator)
        self.plan = MatchedLaunchPlan(
            self.pair.inputs.commitment, "held_out", "e" * 64, "f" * 64, WITNESS, root_identity(self.attempt),
            root_identity(self.evaluator), root_identity(self.authority), root_identity(self.grade),
            split_runtime=SPLIT,
        )
        self.digest = self.plan.identity()
        self.make_fit = make_fit
        self.cleanup_verified: bool | Callable[[], bool] = True

    def run(self) -> Any:
        return self.generated.run(self.plan, attempt=self.attempt, evaluator=self.evaluator, authority=self.authority)

    # Guest-side forgeries, kept consistent so that only the targeted check can fail.

    def terminal(self) -> dict[str, Any]:
        return json.loads((self.authority / f"terminal-{self.digest}.json").read_bytes())

    def write_terminal(self, value: Mapping[str, Any]) -> None:
        path = self.authority / f"terminal-{self.digest}.json"
        path.unlink()
        publish_member(self.authority, path.name, canonical_bytes(dict(value)))

    def journal(self) -> dict[str, Any]:
        return json.loads((self.attempt / JOURNAL).read_bytes())

    def write_journal(self, value: Mapping[str, Any]) -> None:
        raw = canonical_bytes(dict(value))
        (self.attempt / JOURNAL).unlink()
        publish_member(self.attempt / "ranking", "matched-ranking.json", raw)
        terminal = self.terminal()
        terminal["report"]["journal_sha256"] = sha256(raw).hexdigest()
        self.write_terminal(terminal)

    def events(self) -> list[dict[str, Any]]:
        events = self.attempt / "ranking/events"
        return [json.loads((events / name).read_bytes()) for name in sorted(os.listdir(events)) if name != ".lock"]

    def write_chain(self, chain: list[tuple[str, Mapping[str, Any]]]) -> None:
        """Rewrite the chain with the real ``MatchedJournal`` and re-seal the journal over it."""
        shutil.rmtree(self.attempt / "ranking/events")
        (kind, payload), *rest = chain
        assert kind == "prepared"
        journal = MatchedJournal(self.attempt / "ranking", payload)
        for kind, payload in rest:
            journal.append(kind, payload)
        self.write_journal(self.journal() | {"event_seal": journal.seal()})

    # Owner-side copy and witness, then host-side acceptance.

    def persist(self) -> RankEvidence:
        def identity(path: Path) -> tuple[int, int]:
            info = path.lstat()
            return info.st_dev, info.st_ino

        return copy_rank_evidence(
            evidence_root=self.evidence, evidence_identity=identity(self.evidence), attempt=self.attempt,
            attempt_identity=identity(self.attempt), authority=self.authority,
            authority_identity=identity(self.authority), plan_sha256=self.digest,
        )

    def witness(self, evidence: RankEvidence, *, exit: Exit | None = None, plan: MatchedLaunchPlan | None = None,
                assessment: Path | None | bool = True) -> RankTerminalEvidence:
        return issue_rank_terminal_evidence(
            exit or Exit(), approved_container=(CONTAINER, IMAGE, PHASE), plan=plan or self.plan,
            approved_plan_sha256=self.digest, authority=self.authority,
            host_authority_owner=root_identity(self.authority), guest_uid=os.getuid(),
            # A callable ``cleanup_verified`` stands in for a check that raises (O2 finding m7).
            verify_rank_and_worker_cleanup=lambda: (self.cleanup_verified() if callable(self.cleanup_verified)
                                                    else self.cleanup_verified), evidence=evidence,
            grade_authority=self.grade, assessment=self.assessment if assessment is True else assessment or None,
        )

    def accept(self, witness: RankTerminalEvidence | bytes) -> RankTerminalObservation:
        raw = witness if type(witness) is bytes else cast(RankTerminalEvidence, witness).record()
        return accept_rank_terminal(raw, self.evidence, expected_identity=root_identity(self.evidence),
                                    approved_plan_sha256=self.digest,
                                    expected_commitment_sha256=digest_json(asdict(self.plan.commitment)))

    def observe(self) -> RankTerminalObservation:
        return self.accept(self.witness(self.persist()))


def _fail(name: str) -> Callable[..., Any]:
    def fail(*args: Any, **kwargs: Any) -> Any:
        pytest.fail(f"{name} was reached on a non-complete terminal")
    return fail


class _Scope:
    pass


def supervise_floor(run: FloorRun, monkeypatch: Any, *, guest: Callable[[FloorRun], None] | None = None,
                    evidence: bool = True) -> Any:
    """The real supervisor and handoff; ``guest`` runs the real launch, then may rewrite the terminal."""
    floor_service(monkeypatch)
    roots = supervisor.NativeStudyRoots(run.authority, run.grade, run.attempt, run.assessment)

    def run_role(launch: Any, template: Any, plan: Any, *, approved_sha256: str, image: str, phase: str,
                 drive: Any) -> Any:
        assert approved_sha256 == run.digest and not os.listdir(run.evidence)
        run.run()
        if guest is not None:
            guest(run)
        return Exit(), (CONTAINER, IMAGE, PHASE)

    monkeypatch.setattr(supervisor, "_run_role", run_role)
    monkeypatch.setattr(supervisor, "ApprovedScope", _Scope)
    monkeypatch.setattr(supervisor, "verify_scope", lambda *args, **kwargs: None)
    monkeypatch.setattr(supervisor, "authorize_read_only_observer", _fail("the observer transition"))
    monkeypatch.setattr(supervisor, "derive_enrollment", _fail("the writer enrollment"))
    monkeypatch.setattr(supervisor, "bind_grade_plan", _fail("the grade plan binder"))
    grade = {name: _fail(name) for name in (
        "load_grade_template", "open_database_supervisor", "verify_owned_database", "verify_observer",
        "observe_grade_database_sha256", "await_grade_authorization", "load_grade_plan")}
    return supervisor.run_native_supervisor(
        runtime=SimpleNamespace(uid=os.getuid(), image=IMAGE, phase=PHASE), owned_runtime=nullcontext(), roots=roots,
        rank_plan=run.plan, rank_approval_sha256=run.digest, rank_template=("rank",), launch=None, drive_rank=None,
        exact_container_absent=lambda identifier: identifier == CONTAINER, verify_worker_cleanup=lambda: True,
        database_route=None, catalog_identity=None, reviewed_grade_source="d" * 64, reviewed_grade_owner=(1, 2),
        retirement_approval=cast(Any, _Scope()), observe_retirement_attachment_sha256=lambda: "0" * 64,
        evidence_root=run.evidence if evidence else None, **grade,
    )
