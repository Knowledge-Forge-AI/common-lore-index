"""Unit tests for W4 retrieval_evaluation_context and context-v1 catalog (§7)."""

from __future__ import annotations

from dataclasses import replace
from itertools import product
import json
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
import pytest

import retrieval_evaluation_context as context_evaluation
import retrieval_evaluation_context_observation as context_observation
from common_lore_index.retrieval.context_budget import build_budget_error_envelope, serialize_compact_json
from retrieval_evaluation_context_graph_execution import ContextGraphObservation
from retrieval_evaluation_context_manifest import ContextNativeView
from common_lore_index_test_support.context_fixture import build_sqlite_context_fixture
from retrieval_evaluation_context import (
    verify_context_v1_freeze,
    write_context_v1_freeze_artifacts,
)
from retrieval_evaluation_context_request import (
    SCHEMA, GraphExecutionRequest, NativeExecutionRequest, decode_context_execution_request,
    observe_projected_context_graph, observe_projected_context_native,
)
from retrieval_evaluation_context_schedule import (
    SCHEMA as SCHEDULE_SCHEMA,
    decode_context_execution_schedule,
    decode_scheduled_context_request,
)
from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from retrieval_evaluation_context_catalog import (
    CONTEXT_DECLARATION_SCHEMA_VERSION,
    EVALUATION_ARMS,
    TASK_FAMILIES,
    ContextAttemptDeclaration,
    build_default_context_v1_catalog,
)


def test_context_v1_catalog_freeze_and_held_out_guard(tmp_path: Path) -> None:
    cat = build_default_context_v1_catalog()
    assert len(cat.tasks) == 30
    assert len(cat.calibration_tasks()) == 20
    assert len(cat.held_out_tasks()) == 10
    assert {t.task_family for t in cat.tasks} == set(TASK_FAMILIES)

    # Verify committed freeze artifacts in repo (read-only)
    v_cat, v_freeze, v_decl = verify_context_v1_freeze()
    assert len(v_cat.tasks) == 30
    assert v_decl.arms == EVALUATION_ARMS
    assert v_decl.repetitions_per_task == 3

    # Materialize into tmp_path and verify roundtrip
    tmp_ctx = tmp_path / "context-v1"
    w_cat, w_freeze, w_decl = write_context_v1_freeze_artifacts(context_fixture_root=tmp_ctx)
    assert w_freeze.catalog_sha256 == v_freeze.catalog_sha256
    assert w_decl.attempt_id == "w4-context-calibration-attempt-1"

    # Held-out split is rejected in attempt declaration
    with pytest.raises(ValueError, match="held_out"):
        ContextAttemptDeclaration(
            schema_version=CONTEXT_DECLARATION_SCHEMA_VERSION,
            attempt_id="bad-held-out",
            phase_id="REPOMAP-CLOE-CONTEXT1",
            split="held_out",
            freeze_sha256=v_decl.freeze_sha256,
            catalog_sha256=v_decl.catalog_sha256,
            ordered_task_ids=v_decl.ordered_task_ids,
            arms=EVALUATION_ARMS,
            repetitions_per_task=3,
            budget_tiers=(4096, 16384, 65536),
        ).validate()


def test_calibration_refuses_missing_postgres_before_admission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden_admission(*args: object, **kwargs: object) -> None:
        raise AssertionError("Missing PostgreSQL must be refused before admission")

    monkeypatch.setattr(context_evaluation, "admit_attempt", forbidden_admission)
    with pytest.raises(ValueError, match="(?i)postgres"):
        context_evaluation.execute_context_v1_calibration(attempts_root=tmp_path / "attempts")
    assert not (tmp_path / "attempts").exists()


def test_native_arm_never_substitutes_graph_navigation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden_graph(*args: object, **kwargs: object) -> None:
        raise AssertionError("Native evidence must never be synthesized by graph navigation")

    monkeypatch.setattr(context_evaluation, "build_compact_context", forbidden_graph)
    task = build_default_context_v1_catalog().calibration_tasks()[0]
    _, _, _, _, port = build_sqlite_context_fixture(tmp_path)
    observation = context_evaluation._run_arm_observation(
        "native_tools_baseline", task, sqlite_adapter=port, postgres_adapter=port,
    )
    assert observation["status"] == "unavailable"
    assert observation["gold_locator_rank"] is None


def test_context_execution_imports_no_scoring_or_catalog() -> None:
    check = """
import importlib.abc
import sys

class RejectScoring(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in {
            'common_lore_index_test_support.retrieval_evaluation_fixture',
            'retrieval_evaluation_context',
            'retrieval_evaluation_context_prepare',
            'retrieval_evaluation_context_catalog',
            'retrieval_evaluation_context_calibration_custody',
            'retrieval_evaluation_context_grade_release',
            'retrieval_evaluation_context_grade_projection',
            'retrieval_evaluation_context_custodian_catalog',
            'retrieval_evaluation_context_request_projection',
            'retrieval_evaluation_context_grading',
            'retrieval_evaluation_context_arms',
            'retrieval_evaluation_grading',
            'retrieval_evaluation_native',
            'retrieval_evaluation_schema',
        }:
            raise AssertionError(fullname)

sys.path[:0] = sys.argv[1:]
sys.meta_path.insert(0, RejectScoring())
from retrieval_evaluation_context_graph_execution import observe_context_graph
from retrieval_evaluation_context_native import execute_context_native_task
from retrieval_evaluation_context_request import decode_context_execution_request
from retrieval_evaluation_context_observation import decode_context_observation
from retrieval_evaluation_context_schedule import decode_context_execution_schedule
from retrieval_evaluation_context_terminal import decode_closed_context_index
from retrieval_evaluation_context_admission import run_claimed_context_attempt
from retrieval_evaluation_git_grep import build_git_grep_argv
from common_lore_index.retrieval.context_contracts import ContextRequest

assert callable(execute_context_native_task) and callable(decode_context_execution_request)
assert callable(decode_context_observation) and callable(decode_context_execution_schedule)
assert callable(decode_closed_context_index)
assert callable(run_claimed_context_attempt)
assert build_git_grep_argv('public phrase', ('sample.md',))[-3:] == ('public phrase', '--', 'sample.md')

observation = observe_context_graph(ContextRequest(graph_id='fixture', budget_bytes=1), object())
assert observation.packet['status'] == 'budget_error'
assert observation.packet['reason'] == 'budget_out_of_range'
assert 'gold_locator_rank' not in observation.packet
assert observation.serialized_bytes > 0
"""
    root = Path(__file__).resolve().parents[5]
    run = subprocess.run(
        [sys.executable, "-I", "-c", check, str(root / "tools"), str(root / "src/main/python")],
        check=False, capture_output=True, text=True, timeout=20,
    )
    assert run.returncode == 0, run.stderr


def _projected_context_graph() -> dict:
    return {
        "schema": SCHEMA, "case_id": "synthetic-case", "arm": "compact_context_16k_sqlite", "repetition": 1,
        "graph_id": "synthetic", "bindings": ["binding:one"],
        "scope": {"expected_publication": {
            "accepted_run_id": 1, "publication_bundle_id": "bundle", "snapshot_manifest_id": "manifest",
            "generation": 1, "job_id": "job", "attempt": 1, "extraction_receipt_id": "receipt",
        }},
        "request": {"mode": "ranked_discovery", "query": "public phrase", "canonical_key": None,
                    "intent": "definition", "kinds": [], "budget_bytes": 16384, "expand_depth": 0},
    }


def test_projected_context_request_exact_bytes_and_destinations() -> None:
    row = _projected_context_graph()
    raw = canonical_bytes(row)
    admitted = decode_context_execution_request(raw, expected_sha256=digest_bytes(raw))
    assert isinstance(admitted, GraphExecutionRequest)
    assert (admitted.slot.case_id, admitted.slot.arm, admitted.slot.repetition) == (
        "synthetic-case", "compact_context_16k_sqlite", 1,
    )
    assert admitted.request.bindings == ("binding:one",)
    assert admitted.request.expected_publication is not None
    assert admitted.request.expected_publication.job_id == "job"
    assert admitted.request.selection_path is None and not admitted.request.source_roots

    wrong_destination = SimpleNamespace(graph_id="synthetic", backend="postgresql")
    with pytest.raises(ValueError, match="context_graph_scope:destination"):
        observe_projected_context_graph(raw, expected_sha256=digest_bytes(raw), adapter=wrong_destination)
    with pytest.raises(ValueError, match="context_request:digest"):
        decode_context_execution_request(raw, expected_sha256=digest_bytes(raw + b" "))
    with pytest.raises(ValueError, match="context_request:noncanonical"):
        decode_context_execution_request(raw + b" ", expected_sha256=digest_bytes(raw + b" "))

    native_row = row | {
        "arm": "native_tools_baseline", "scope": {"view_sha256": digest_bytes(b"approved view")},
        "request": {"mode": "ranked_discovery", "query": "public phrase", "expand_depth": 0},
    }
    native = canonical_bytes(native_row)
    assert isinstance(decode_context_execution_request(native, expected_sha256=digest_bytes(native)), NativeExecutionRequest)
    wrong_view = ContextNativeView(
        view_root=Path("unused-synthetic-view"), selected_relative_paths=(), path_to_binding={}, source_bytes={},
        manifest_bytes=b"other view", manifest_sha256=digest_bytes(b"other view"), identity={}, binding_metadata={},
    )
    with pytest.raises(ValueError, match="context_native_scope:view"):
        observe_projected_context_native(native, expected_sha256=digest_bytes(native), view=wrong_view)
    with pytest.raises(ValueError, match="context_request:not_graph"):
        observe_projected_context_graph(native, expected_sha256=digest_bytes(native), adapter=wrong_destination)


def test_context_observation_refusal_preserves_exact_bytes_and_request(monkeypatch: pytest.MonkeyPatch) -> None:
    request = _projected_context_graph()
    request_raw = canonical_bytes(request)
    request_digest = digest_bytes(request_raw)
    packet = build_budget_error_envelope(
        reason="required_envelope_does_not_fit", budget_bytes=16384, required_min_bytes=16385,
    )
    serialized = serialize_compact_json(packet)
    monkeypatch.setattr(context_observation, "_observe_admitted_graph",
                        lambda _request, _adapter: ContextGraphObservation(packet, len(serialized), 6))
    raw = context_observation.capture_projected_context_graph(
        request_raw, expected_sha256=request_digest, adapter=SimpleNamespace(),
    )
    row = json.loads(raw)
    assert row["output"]["packet_json"].encode("utf-8") == serialized
    assert context_observation.decode_context_observation(
        raw, expected_sha256=digest_bytes(raw), request_raw=request_raw, expected_request_sha256=request_digest,
    ).measurement == ContextGraphObservation(packet, len(serialized), 6)

    changed_request = canonical_bytes(request | {"request": request["request"] | {"query": "different public query"}})
    with pytest.raises(ValueError, match="context_observation:request"):
        context_observation.decode_context_observation(
            raw, expected_sha256=digest_bytes(raw), request_raw=changed_request,
            expected_request_sha256=digest_bytes(changed_request),
        )
    with pytest.raises(ValueError, match="context_observation:digest"):
        context_observation.decode_context_observation(
            raw + b" ", expected_sha256=digest_bytes(raw), request_raw=request_raw,
            expected_request_sha256=request_digest,
        )
    bad_budget = serialize_compact_json(packet | {"budget_bytes": 32768})
    bad_unicode = serialized.replace(b"required_envelope_does_not_fit", br"\ud800")
    impossible_budget_error = serialize_compact_json(packet | {"required_min_bytes": 16384})
    for changed, message in (
        (row | {"output": row["output"] | {"packet_json": impossible_budget_error.decode(),
                                           "serialized_bytes": len(impossible_budget_error)}},
         "context_graph_observation:budget_error_fields"),
        (row | {"output": row["output"] | {"packet_json": bad_budget.decode(),
                                           "serialized_bytes": len(bad_budget)}}, "context_graph_observation:budget"),
        (row | {"output": row["output"] | {"packet_json": bad_unicode.decode(),
                                           "serialized_bytes": len(bad_unicode)}}, "context_graph_observation:packet_bytes"),
        (row | {"slot": row["slot"] | {"repetition": True}}, "context_observation:slot"),
        (row | {"kind": "native"}, "context_observation:kind"),
        (row | {"output": row["output"] | {"serialized_bytes": len(serialized) - 1}},
         "context_graph_observation:byte_count"),
        (row | {"output": row["output"] | {"packet_json": serialized.decode().rstrip(),
                                           "serialized_bytes": len(serialized) - 1}},
         "context_graph_observation:packet_bytes"),
    ):
        altered = canonical_bytes(changed)
        with pytest.raises(ValueError, match=message):
            context_observation.decode_context_observation(
                altered, expected_sha256=digest_bytes(altered), request_raw=request_raw,
                expected_request_sha256=request_digest,
            )


@pytest.mark.parametrize("field,value,message", (
    ("gold_locator_rank", 1, "context_request:unknown_fields"),
    ("repetition", True, "context_request:repetition"),
    ("bindings", ["binding:one", "binding:one"], "context_bindings:duplicate"),
    ("bindings", [], "context_bindings:list"),
    ("arm", "unknown", "context_request:arm"),
))
def test_projected_context_rejects_extra_authority(field: str, value: object, message: str) -> None:
    raw = canonical_bytes(_projected_context_graph() | {field: value})
    with pytest.raises(ValueError, match=message):
        decode_context_execution_request(raw, expected_sha256=digest_bytes(raw))


def test_projected_context_rejects_nested_fields_and_arm_drift() -> None:
    row = _projected_context_graph()
    pin = row["scope"]["expected_publication"]
    cases = (
        (row | {"scope": {"expected_publication": pin | {"job_id": "synthetic\njob"}}},
         "context_graph_pin_job_id:control_or_surrounding_whitespace"),
        (row | {"scope": {"expected_publication": pin | {"job_id": "x" * 257}}},
         "context_graph_pin_job_id:too_long"),
        (row | {"request": row["request"] | {"gold_targets": []}}, "context_graph_request:unknown_fields"),
        (row | {"request": row["request"] | {"source_roots": {}}}, "context_graph_request:unknown_fields"),
        (row | {"request": row["request"] | {"mode": "semantic_discovery"}}, "context_graph_mode:unsupported"),
        (row | {"arm": "current_graph_navigation_sqlite"}, "context_graph_mode:arm_mismatch"),
        (row | {"arm": "intent_navigation_sqlite"}, "context_graph_request:budget"),
        (row | {"request": row["request"] | {"mode": "exact_identity"}}, "invalid context execution request"),
    )
    for altered, message in cases:
        raw = canonical_bytes(altered)
        with pytest.raises(ValueError, match=message):
            decode_context_execution_request(raw, expected_sha256=digest_bytes(raw))
    raw = canonical_bytes(row).replace(b'"arm":', b'"arm":"native_tools_baseline","arm":', 1)
    with pytest.raises(ValueError, match="duplicate"):
        decode_context_execution_request(raw, expected_sha256=digest_bytes(raw))


def test_context_schedule_requires_complete_order_and_exact_request() -> None:
    cases = tuple(f"synthetic-{case:02d}" for case in range(10))
    schedule = [
        {"case_id": case, "arm": arm, "repetition": repetition,
         "request_sha256": digest_bytes(canonical_bytes([case, arm, repetition]))}
        for case, arm, repetition in product(cases, EVALUATION_ARMS, (1, 2, 3))
    ]
    sample = _projected_context_graph()
    index = next(i for i, row in enumerate(schedule) if row["arm"] == sample["arm"])
    request = canonical_bytes(sample | {"case_id": cases[0]})
    schedule[index]["request_sha256"] = digest_bytes(request)
    manifest = {"schema": SCHEDULE_SCHEMA, "attempt_id": "synthetic-attempt", "entries": schedule}

    def check(candidate, **overrides):
        payload = canonical_bytes(candidate)
        authority = {"expected_sha256": digest_bytes(payload), "expected_attempt_id": "synthetic-attempt",
                     "expected_case_ids": cases}
        return decode_context_execution_schedule(payload, **(authority | overrides))

    accepted = check(manifest)
    assert len(accepted.entries) == 210
    assert [entry.request_member for entry in accepted.entries] == [f"requests/{i:03d}.json" for i in range(210)]
    assert decode_scheduled_context_request(accepted.entries[index], request).slot == accepted.entries[index].slot

    changed: tuple[tuple[dict, dict, str], ...] = (
        (manifest | {"entries": schedule[:-1]}, {}, "slot_count"),
        (manifest | {"entries": [schedule[1], schedule[0], *schedule[2:]]}, {}, "slot_order"),
        (manifest | {"entries": [schedule[0] | {"repetition": True}, *schedule[1:]]}, {}, "slot_order"),
        (manifest | {"entries": [schedule[0] | {"path": "other.json"}, *schedule[1:]]}, {}, "unknown_fields"),
        (manifest | {"entries": [schedule[0] | {"request_sha256": schedule[1]["request_sha256"]},
                                 *schedule[1:]]}, {}, "duplicate_request_digest"),
        (manifest, {"expected_sha256": digest_bytes(b"changed manifest")}, "digest"),
        (manifest, {"expected_attempt_id": "other-attempt"}, "attempt"),
        (manifest, {"expected_case_ids": tuple(reversed(cases))}, "slot_order"),
    )
    for candidate, overrides, message in changed:
        with pytest.raises(ValueError, match=message):
            check(candidate, **overrides)
    with pytest.raises(ValueError, match="context_request:digest"):
        decode_scheduled_context_request(accepted.entries[index + 1], request)
    with pytest.raises(ValueError, match="context_schedule:request_slot"):
        decode_scheduled_context_request(
            replace(accepted.entries[index], slot=accepted.entries[index + 1].slot), request,
        )


def test_execution_closure_binds_corpus_and_measurement_owners() -> None:
    files = context_evaluation.context_candidate_source_files()
    assert {
        "src/test/support/python/common_lore_index_test_support/context_fixture.py",
        "src/test/support/python/common_lore_index_test_support/context_assertions.py",
        "tools/retrieval_evaluation_attempts.py",
        "tools/retrieval_evaluation_context_graph_execution.py",
        "tools/retrieval_evaluation_context_request.py",
        "tools/retrieval_evaluation_git_grep.py",
        "tools/retrieval_evaluation_admission.py",
        "tools/retrieval_evaluation_native.py",
        "src/main/python/common_lore_index/cli/dispatch.py",
    } <= files.keys()


@pytest.mark.parametrize("defect", [None, "missing", "unavailable", "duplicate"])
def test_postgres_identity_reconciles_only_supported_population(defect: str | None) -> None:
    tasks = build_default_context_v1_catalog().calibration_tasks()
    supported = {"definition", "docs", "tests", "messages"}
    observations = [
        {"task_id": task.task_id, "task_family": task.task_family,
         "arm": arm, "repetition": repetition, "status": "complete", "gold_locator_rank": 1}
        for task in tasks for arm in EVALUATION_ARMS if arm.endswith("_postgres")
        for repetition in (1, 2, 3)
    ]
    selected = next(i for i, row in enumerate(observations) if row["task_family"] in supported)
    if defect == "missing":
        observations.pop(selected)
    elif defect == "unavailable":
        observations[selected]["status"] = "unavailable"
    elif defect == "duplicate":
        observations[selected] = dict(observations[selected + 1])
    report = context_evaluation._postgres_capability_report(observations, tasks, 3)
    assert report["expected_observation_count"] == 99
    assert report["known_unsupported_observation_count"] == 81
    assert report["all_declared_supported_families_compatible"] is (defect is None)
    assert report["missing_observation_count"] == (1 if defect in {"missing", "duplicate"} else 0)
