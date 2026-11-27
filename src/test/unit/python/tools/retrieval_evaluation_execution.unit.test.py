"""Failure, divergence, source custody and runtime admission of evaluation attempts."""

from __future__ import annotations

from dataclasses import replace
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from common_lore_index.retrieval.query_contracts import QueryMode, QueryScope, unavailable_envelope
from common_lore_index_test_support.retrieval_evaluation_fixture import MIXED_V1_FIXTURE_ROOT
from retrieval_evaluation_accounting import ByteLayerAccounting
from retrieval_evaluation_admission import admit_evaluation
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_execution import measure_task_repetitions
from retrieval_evaluation_grading import ExecutionState
from retrieval_evaluation_harness import DEFAULT_ARMS, declare_calibration_attempt
from retrieval_evaluation_schema import EvaluationTask, load_freeze_manifest, load_task_catalog


def _synthetic_task() -> EvaluationTask:
    return EvaluationTask(
        task_id="synthetic-absent", family="absent_ambiguous_changed_deleted_stale",
        split="calibration", question="a synthetic query", permitted_query_plan={"query": "synthetic"},
        graph_id="synthetic", generation=1, selected_bindings=("core",),
        source_path_prefix=None, requested_mode="literal_captured_text", intended_match_surface="captured_text",
        comparability_stratum="body", comparator_exposure={}, gold_targets=(),
        expected_capability_state="available", expected_refusal_code=None, grading_rule="absent_answer",
    ).validate()


def test_divergence_retains_all_repetitions_and_failed_spend(tmp_path: Path) -> None:
    task = _synthetic_task()
    journal = admit_attempt(tmp_path, {"attempt_id": "divergent", "candidate_closure_digests": {}}, {})
    calls = 0

    def execute():
        nonlocal calls
        calls += 1
        # Same state and empty hit identities, but a different actual refusal reason.
        envelope = unavailable_envelope(
            requested_mode=QueryMode(task.requested_mode),
            scope=QueryScope(graph_id=task.graph_id, backend="sqlite"),
            reason="first" if calls == 1 else "changed",
        )
        return ExecutionState.UNAVAILABLE, envelope, calls * 10, ByteLayerAccounting(
            observed_output_payload_bytes=calls * 100, model_tokens_spent=calls,
        )

    slot, observations, divergent = measure_task_repetitions(task, "fixture:sqlite", 3, execute, journal)
    assert divergent is True
    assert slot.execution_state == ExecutionState.FAILED
    assert len(observations) == calls == 3
    assert [item["byte_accounting"]["model_tokens_spent"] for item in observations] == [1, 2, 3]
    assert slot.byte_accounting is not None
    assert slot.byte_accounting.observed_output_payload_bytes == 300
    assert slot.timing is not None and slot.timing.raw_samples_ns == (10, 20, 30)
    journal.finish("failed", {"observations": observations})
    records = [json.loads(line) for line in (journal.directory / "observations.jsonl").read_text().splitlines()]
    assert len([item for item in records if item["event"] == "query_observed"]) == 3
    terminal = json.loads((journal.directory / "terminal.json").read_text())
    for key, filename in (
        ("report_sha256", "report.json"), ("source_manifest_sha256", "source-manifest.json"),
        ("sources_archive_sha256", "sources.zip"), ("journal_sha256", "observations.jsonl"),
    ):
        assert terminal[key] == "sha256:" + hashlib.sha256((journal.directory / filename).read_bytes()).hexdigest()


def test_adapter_exception_retains_failed_observation_with_unknown_bytes(tmp_path: Path) -> None:
    task = _synthetic_task()
    journal = admit_attempt(tmp_path, {"attempt_id": "failed", "candidate_closure_digests": {}}, {})

    def execute():
        raise OSError("private runtime detail must never enter the retained report")

    slot, observations, divergent = measure_task_repetitions(task, "fixture:sqlite", 2, execute, journal)
    assert not divergent
    assert slot.execution_state == ExecutionState.FAILED
    assert len(observations) == 2
    assert all(item["byte_accounting"]["observed_output_payload_bytes"] is None for item in observations)
    assert "private runtime detail" not in (journal.directory / "observations.jsonl").read_text()


@pytest.mark.parametrize("drift", ["runtime", "source", "ordered_tasks", "arms"])
def test_runtime_source_task_or_arm_drift_refuses_before_attempt_admission(tmp_path: Path, drift: str) -> None:
    catalog = load_task_catalog(MIXED_V1_FIXTURE_ROOT / "tasks/catalog-v1.json")
    freeze = load_freeze_manifest(MIXED_V1_FIXTURE_ROOT / "freeze-v1.json")
    declaration = declare_calibration_attempt(catalog, freeze, attempt_id="retained-3", execution_purpose="retained_calibration")
    if drift == "runtime":
        declaration = replace(declaration, runner_profile={**declaration.runner_profile, "python_version": "different"})
    elif drift == "source":
        declaration = replace(declaration, candidate_closure_digests={})
    elif drift == "ordered_tasks":
        declaration = replace(declaration, ordered_task_ids=tuple(reversed(declaration.ordered_task_ids)))
    else:
        declaration = replace(declaration, arms=("unsupported",))
    with pytest.raises(ValueError):
        admit_evaluation(declaration, catalog, freeze, attempt_root=tmp_path / "attempts", pg_port=55433, supported_arms=DEFAULT_ARMS)
    assert not (tmp_path / "attempts").exists()



def test_w2_repetitions_capture_without_scoring_or_fixture_imports(tmp_path: Path) -> None:
    child = """
import importlib.abc
from pathlib import Path
from types import SimpleNamespace
import json
import sys

class DenyGrading(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith('common_lore_index_test_support') or fullname in {
            'retrieval_evaluation_schema', 'retrieval_evaluation_grading', 'retrieval_evaluation_execution',
        }:
            raise AssertionError(fullname)

sys.path[:0] = sys.argv[1:3]
sys.meta_path.insert(0, DenyGrading())
from common_lore_index.retrieval.query_contracts import QueryMode, QueryScope, unavailable_envelope
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_repetitions import capture_task_repetitions

task = SimpleNamespace(task_id='synthetic', graph_id='synthetic', requested_mode='literal_captured_text')
journal = admit_attempt(Path(sys.argv[3]), {'attempt_id': 'repetitions', 'candidate_closure_digests': {}}, {})
envelope = unavailable_envelope(
    requested_mode=QueryMode.LITERAL_CAPTURED_TEXT, scope=QueryScope(graph_id='synthetic', backend='sqlite'),
)
validated = []
result = capture_task_repetitions(task, 'fixture:sqlite', 3,
                                  lambda: (ExecutionState.UNAVAILABLE, envelope, 8, ByteLayerAccounting(0)),
                                  journal, validate_envelope=validated.append)
assert not result.divergent and result.state == ExecutionState.UNAVAILABLE
assert len(validated) == 3 and result.timing.raw_samples_ns == (8, 8, 8)
assert result.byte_accounting.observed_output_payload_bytes == 0
rows = [json.loads(line) for line in (journal.directory / 'observations.jsonl').read_text().splitlines()]
assert [row['event'] for row in rows] == ['query_started', 'query_observed'] * 3
assert {row['repetition'] for row in rows} == {1, 2, 3}
"""
    root = Path(__file__).resolve().parents[5]
    result = subprocess.run(
        [sys.executable, "-I", "-c", child, str(root / "tools"), str(root / "src/main/python"), str(tmp_path)],
        capture_output=True, text=True, check=False, timeout=20,
    )
    assert result.returncode == 0, result.stderr
