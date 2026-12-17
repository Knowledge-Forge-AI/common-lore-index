"""Generated floor runs for the W5 recovery R3b tests; synthetic archives only, no Docker.

``FloorRun`` drives the real ``run_matched_ranking`` (held-out mode, split runtime) over the unchanged synthetic
test support with an ``F1`` fit, as R2's terminal tests do, so its journal, event chain and v2 terminal are exactly
what launch writes for ``inconclusive_floor``. Only the runtime and the floor module's service seams are doubles.
``forge_*`` rewrite the guest-side journal, the chain (with the real ``MatchedJournal``) and the terminal digest
consistently, so each forged variant reaches the one host check it targets. The helpers then copy the evidence,
witness the terminal and accept it on the host, all with the real R3a and R3b modules.
"""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace
from typing import Any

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
from retrieval_w5_matched_publications import MatchedPublications, bind_matched_publications, full_policy_digest
from w5_native_rank_exit_witness import RankTerminalEvidence, issue_rank_terminal_evidence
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


class FloorRun:
    """One held-out ``inconclusive_floor`` rank under ``tmp_path`` and its host-side witness and acceptance."""

    def __init__(self, tmp_path: Path, make_fit: Callable[[MatchedPublications], Any] = below_floor) -> None:
        tmp_path.mkdir(parents=True, exist_ok=True)
        tmp_path = tmp_path.resolve()
        self.pair, custody, _, captures, _, _ = bind_synthetic_w5(tmp_path, cohort="synthetic-non-dry-control")
        capture = replace(captures[1], store_configuration_sha256="sha256:" + SPLIT.rank.configuration_sha256)
        self.sqlite_capture, self.postgres = captures[0], _Postgres(capture)
        self.attempt, self.evaluator, self.authority, self.grade, self.assessment, self.evidence = (
            tmp_path / name for name in ("attempt", "evaluator", "authority", "grade-authority", "assessment",
                                         "rank-evidence"))
        for root in (self.attempt, self.evaluator, self.authority, self.grade, self.assessment, self.evidence):
            root.mkdir(mode=0o700)
        publish_member(self.evaluator, EVALUATOR_MEMBER, (custody / EVALUATOR).read_bytes())
        self.plan = MatchedLaunchPlan(
            self.pair.inputs.commitment, "held_out", "e" * 64, "f" * 64, WITNESS, root_identity(self.attempt),
            root_identity(self.evaluator), root_identity(self.authority), root_identity(self.grade),
            split_runtime=SPLIT,
        )
        self.digest = self.plan.identity()
        self.make_fit = make_fit
        self.cleanup_verified = True

    def run(self) -> Any:
        policy, _ = synthetic_policy()

        @contextmanager
        def open_runtime(inputs: Any) -> Iterator[MatchedRankingRuntime]:
            pair = bind_matched_publications(
                inputs, sqlite=self.pair.sqlite, postgres=self.pair.postgres, sqlite_policy=policy,
                postgres_policy=policy, expected_policy_sha256=full_policy_digest(policy),
                read_sqlite_capture=lambda: self.sqlite_capture, read_postgres_capture=self.postgres)
            fit = self.make_fit(pair)
            yield MatchedRankingRuntime(pair, _Baselines(pair, fit), self.postgres, fit,  # type: ignore[arg-type]
                                        lambda *_: None, lambda: None)

        return run_matched_ranking(
            self.plan, expected_plan_sha256=self.digest, evaluator_root=self.evaluator, attempt_root=self.attempt,
            authority_root=self.authority, observe_runtime=lambda: WITNESS, open_runtime=open_runtime,
            cleanup_verified=lambda: True, observe_rank_authority=lambda: SPLIT.rank,
            observe_release_artifact=lambda: SPLIT.release_artifact_sha256,
        )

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
            verify_rank_and_worker_cleanup=lambda: self.cleanup_verified, evidence=evidence,
            grade_authority=self.grade, assessment=self.assessment if assessment is True else assessment or None,
        )

    def accept(self, witness: RankTerminalEvidence | bytes) -> RankTerminalObservation:
        raw = witness if type(witness) is bytes else witness.record()  # type: ignore[union-attr]
        return accept_rank_terminal(raw, self.evidence, expected_identity=root_identity(self.evidence),
                                    approved_plan_sha256=self.digest,
                                    expected_commitment_sha256=digest_json(asdict(self.plan.commitment)))

    def observe(self) -> RankTerminalObservation:
        return self.accept(self.witness(self.persist()))
