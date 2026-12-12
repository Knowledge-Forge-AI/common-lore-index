"""Capture W2 repetitions and measurement evidence independently of scoring."""

from collections.abc import Callable
from dataclasses import dataclass, fields
import hashlib
import json
import time
from typing import Any, Protocol

from common_lore_index.retrieval.query_contracts import (
    DEFAULT_ORDERING_POLICY_VERSION, QUERY_CONTRACT_VERSION, CapabilityState, MatchSurface, QueryEnvelope,
    QueryMode, QueryScope,
)
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState, TimingSummary, summarize_timing_samples
from retrieval_evaluation_attempts import AttemptJournal


TaskOutcome = tuple[ExecutionState, QueryEnvelope, int, ByteLayerAccounting]


class RepetitionRequest(Protocol):
    @property
    def task_id(self) -> str: ...
    @property
    def graph_id(self) -> str: ...
    @property
    def requested_mode(self) -> str: ...


@dataclass(frozen=True)
class RepetitionEvidence:
    state: ExecutionState
    envelope: QueryEnvelope
    timing: TimingSummary
    byte_accounting: ByteLayerAccounting
    observations: list[dict[str, Any]]
    divergent: bool


def failed_outcome(
    task: RepetitionRequest,
    arm_id: str,
    reason: str,
    elapsed_ns: int,
    *,
    backend: str | None = None,
) -> TaskOutcome:
    mode = QueryMode(task.requested_mode)
    backend = backend or (
        "sqlite" if arm_id.endswith(":sqlite") else (
            "postgresql" if arm_id.endswith(":postgresql") else "native_filesystem"
        )
    )
    envelope = QueryEnvelope(
        contract_version=QUERY_CONTRACT_VERSION, requested_mode=mode, effective_mode=mode,
        match_surface=MatchSurface.NONE, scope=QueryScope(graph_id=task.graph_id, backend=backend),
        ordering_policy_version=DEFAULT_ORDERING_POLICY_VERSION,
        capability_state=CapabilityState.FAILED,
        provenance={"adapter_id": arm_id, "failure_type": reason},
    ).validate()
    return ExecutionState.FAILED, envelope, elapsed_ns, ByteLayerAccounting()


def maximum_observed_bytes(samples: list[ByteLayerAccounting]) -> ByteLayerAccounting:
    """Per-query maximum across repetitions; any unknown sample leaves that layer unknown."""
    maxima = {}
    for field in fields(ByteLayerAccounting):
        values = [getattr(sample, field.name) for sample in samples]
        maxima[field.name] = max(values) if all(value is not None for value in values) else None
    return ByteLayerAccounting(**maxima)


def capture_task_observation(
    task: RepetitionRequest,
    arm_id: str,
    identity: dict[str, Any],
    execute: Callable[[], TaskOutcome],
    journal: AttemptJournal,
    *,
    validate_envelope: Callable[[dict[str, Any]], None],
) -> tuple[TaskOutcome, dict[str, Any]]:
    """Capture one observation using the caller's verified slot identity."""
    journal.append({**identity, "event": "query_started"})
    started = time.perf_counter_ns()
    try:
        outcome = execute()
    except Exception as error:
        outcome = failed_outcome(task, arm_id, type(error).__name__, time.perf_counter_ns() - started)
    state, envelope, elapsed, byte_layers = outcome
    public_envelope = envelope.to_dict()
    validate_envelope(public_envelope)
    semantic_bytes = json.dumps(
        {"execution_state": state.value, "envelope": public_envelope},
        sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    signature = "sha256:" + hashlib.sha256(semantic_bytes).hexdigest()
    observation = {
        **identity, "execution_state": state.value, "elapsed_ns": max(0, elapsed),
        "byte_accounting": byte_layers.to_dict(), "outcome_sha256": signature,
    }
    journal.append({**observation, "event": "query_observed", "envelope": public_envelope})
    return outcome, observation


def capture_task_repetitions(
    task: RepetitionRequest,
    arm_id: str,
    repetitions: int,
    execute: Callable[[], TaskOutcome],
    journal: AttemptJournal,
    *,
    validate_envelope: Callable[[dict[str, Any]], None],
) -> RepetitionEvidence:
    """Retain ungraded observations with their original signatures and timing."""
    observations: list[dict[str, Any]] = []
    outcomes: list[TaskOutcome] = []
    signatures: set[str] = set()
    for repetition in range(1, repetitions + 1):
        identity = {"task_id": task.task_id, "arm_id": arm_id, "repetition": repetition}
        outcome, observation = capture_task_observation(
            task, arm_id, identity, execute, journal, validate_envelope=validate_envelope,
        )
        signatures.add(observation["outcome_sha256"])
        observations.append(observation)
        outcomes.append(outcome)

    divergent = len(signatures) != 1
    state, envelope, _, _ = outcomes[0]
    if divergent:
        state, envelope, _, _ = failed_outcome(task, arm_id, "nondeterministic_repetitions", 0)
    return RepetitionEvidence(
        state=state, envelope=envelope,
        timing=summarize_timing_samples([item["elapsed_ns"] for item in observations]),
        byte_accounting=maximum_observed_bytes([item[3] for item in outcomes]),
        observations=observations, divergent=divergent,
    )
