"""W4 evaluation capability proof and separately selected retained calibration."""

from __future__ import annotations

from dataclasses import asdict, fields
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import sys

import pytest

from common_lore_index.retrieval.context_budget import serialize_compact_json
from common_lore_index.retrieval.context_contracts import ContextRequest, ExpectedPublicationPin
from common_lore_index.retrieval.context_work import WorkLedger
from common_lore_index.retrieval.intent_policy import NavigationIntent
from common_lore_index_test_support.context_assertions import build_postgres_context_fixture
from common_lore_index_test_support.context_fixture import BINDING_CORE, build_sqlite_context_fixture
from common_lore_index_test_support.context_projection_fixture import generated_context_catalog
from common_lore_index_test_support.postgres_harness import (
    require_postgres_binaries,
    temporary_postgres,
)
from retrieval_body_study_files import publish_member
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_context_admission import (
    SCHEMA as ADMISSION_SCHEMA, ContextAdmissionEvidence, run_claimed_context_attempt,
)
from retrieval_evaluation_context_calibration_custody import verify_context_calibration
from retrieval_evaluation_context import (
    _run_arm_observation, execute_context_v1_calibration, prepare_context_v1_evaluation,
)
from retrieval_evaluation_context_catalog import (
    EVALUATION_ARMS, ContextEvaluationTask, ContextGoldTarget, build_default_context_v1_catalog,
)
from retrieval_evaluation_context_grading import grade_graph_packet
from retrieval_evaluation_context_assessment import build_verified_context_assessment
from retrieval_evaluation_context_grade_readback import ContextGradeIdentity, GRADE_TERMINAL_SCHEMA
from retrieval_evaluation_context_grade_release import RELEASE_SCHEMA, run_released_context_grading
from retrieval_evaluation_context_graph_execution import ContextGraphObservation, observe_context_graph
from retrieval_evaluation_context_native import materialize_context_native_view
from retrieval_evaluation_context_observation import (
    NativeContextObservation, capture_projected_context_graph, capture_projected_context_native,
    decode_context_observation,
)
from retrieval_evaluation_context_request import SCHEMA, ContextExecutionSlot
from retrieval_evaluation_context_projection_manifest import verify_context_projection_manifest
from retrieval_evaluation_context_request_projection import (
    GraphRequestDestination, NativeRequestDestination, project_context_requests,
)
from retrieval_evaluation_context_schedule import (
    ScheduledContextRequest, decode_context_execution_schedule, decode_scheduled_context_request,
)
from retrieval_evaluation_context_terminal import read_verified_context_census
from retrieval_evaluation_context_transport import emit_context_attempt_archive
from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from retrieval_evaluation_git_grep import (
    build_git_grep_argv, parse_git_grep_z_output, resolve_git_executable, run_git_grep_process,
)


def test_synthetic_context_graph_capture_and_calibration_scoring(tmp_path: Path) -> None:
    require_postgres_binaries()
    _, _, _, _, sq_adapter = build_sqlite_context_fixture(tmp_path / "sqlite")
    sample = tmp_path / "native"
    sample.mkdir()
    (sample / "example.py").write_text("class InvoiceService:\n    pass\n", encoding="utf-8")
    argv = build_git_grep_argv("InvoiceService", ("example.py",), git_executable=resolve_git_executable())
    native = run_git_grep_process(argv, cwd=sample)
    hits = parse_git_grep_z_output(native.stdout_bytes, path_to_binding={"example.py": (BINDING_CORE, "example.py")})
    assert native.status == "completed_match"
    assert [(hit.binding_id, hit.source_relative_path, hit.start_line) for hit in hits] == [(BINDING_CORE, "example.py", 1)]
    canonical_key = "py:pkg.billing.InvoiceService"
    task = ContextEvaluationTask(
        task_id="synthetic-graph-capture", task_family="definition", intent=NavigationIntent.DEFINITION,
        split="calibration", query="InvoiceService", canonical_key=None, mode="ranked_discovery",
        scope="configured_graph", kind=None, expand_depth=0, budget_bytes=16384,
        expect_ambiguous=False, expect_duplicate_path=False,
        gold_targets=(ContextGoldTarget(canonical_key, BINDING_CORE, "src/billing/invoice.py", 3),),
    )
    with temporary_postgres() as postgres:
        _, pg_adapter = build_postgres_context_fixture(tmp_path / "postgres", postgres)
        with sq_adapter, pg_adapter:
            for adapter in (sq_adapter, pg_adapter):
                request = ContextRequest(graph_id=adapter.graph_id, mode=task.mode, query=task.query, intent=task.intent,
                                         budget_bytes=task.budget_bytes, max_items=16, expand_depth=0)
                capture = observe_context_graph(request, adapter)
                keys = [item["canonical_key"] for item in (*capture.packet["items"], *capture.packet["neighbors"])]
                assert canonical_key in keys
                assert "gold_locator_rank" not in capture.packet
                assert capture.serialized_bytes == len(serialize_compact_json(capture.packet))
                assert capture.serialized_bytes == capture.packet["work_ledger"]["actual_bytes"]
                arm = "compact_context_16k_sqlite" if adapter is sq_adapter else "compact_context_16k_postgres"
                scored = _run_arm_observation(arm, task, sqlite_adapter=sq_adapter, postgres_adapter=pg_adapter)
                expected_rank = grade_graph_packet(task, capture.packet)
                if adapter is sq_adapter:
                    assert expected_rank == 1
                assert scored["gold_locator_rank"] == expected_rank
                assert scored["returned_keys"] == keys
                assert scored["budget_compliant"] is True


def test_projected_context_runs_only_exact_admitted_requests(tmp_path: Path) -> None:
    require_postgres_binaries()
    _, _, _, _, sqlite = build_sqlite_context_fixture(tmp_path / "sqlite")
    sample = tmp_path / "native-source"
    sample.mkdir()
    (sample / "sample.py").write_text("class InvoiceService:\n    pass\n", encoding="utf-8")
    with temporary_postgres() as postgres:
        _, pg = build_postgres_context_fixture(tmp_path / "postgres", postgres)
        with sqlite, pg:
            for adapter in (sqlite, pg):
                identity = adapter.read_initial_identity(WorkLedger(backend=adapter.backend))
                pin = {field.name: identity["accepted_publication"][field.name] for field in fields(ExpectedPublicationPin)}
                row: dict[str, Any] = {
                    "schema": SCHEMA, "case_id": "synthetic-scoped-query", "repetition": 1, "graph_id": adapter.graph_id,
                    "arm": "compact_context_16k_sqlite" if adapter is sqlite else "compact_context_16k_postgres",
                    "bindings": [BINDING_CORE], "scope": {"expected_publication": pin},
                    "request": {"mode": "ranked_discovery", "query": "InvoiceService", "canonical_key": None,
                                "intent": "definition", "kinds": [], "budget_bytes": 16384, "expand_depth": 0},
                }
                raw = canonical_bytes(row)
                digest = digest_bytes(raw)
                slot = ContextExecutionSlot("synthetic-scoped-query", str(row["arm"]), 1)
                scheduled = ScheduledContextRequest(0, slot, digest)
                assert decode_scheduled_context_request(scheduled, raw).slot == slot
                record = capture_projected_context_graph(raw, expected_sha256=digest, adapter=adapter)
                decoded = decode_context_observation(
                    record, expected_sha256=digest_bytes(record), request_raw=raw, expected_request_sha256=digest,
                )
                assert (decoded.slot.case_id, decoded.slot.arm, decoded.slot.repetition) == (
                    row["case_id"], row["arm"], 1,
                )
                captured = decoded.measurement
                assert isinstance(captured, ContextGraphObservation)
                assert json.loads(record)["output"]["packet_json"].encode("utf-8") == serialize_compact_json(captured.packet)
                assert any(item["canonical_key"] == "py:pkg.billing.InvoiceService" for item in captured.packet["items"])
                assert captured.serialized_bytes == len(serialize_compact_json(captured.packet))
                assert "gold_locator_rank" not in captured.packet
                stale = canonical_bytes(row | {"scope": {"expected_publication": pin | {"generation": pin["generation"] + 1}}})
                stale_digest = digest_bytes(stale)
                stale_record = capture_projected_context_graph(stale, expected_sha256=stale_digest, adapter=adapter)
                refused = decode_context_observation(
                    stale_record, expected_sha256=digest_bytes(stale_record), request_raw=stale,
                    expected_request_sha256=stale_digest,
                ).measurement
                assert isinstance(refused, ContextGraphObservation)
                assert refused.packet["status"] == "stale" and not refused.packet["items"]
                if adapter is sqlite:
                    binding = SimpleNamespace(
                        binding_id=BINDING_CORE, alias="synthetic", source_definition_id="source", revision=1,
                        selection_policy_id="policy", role="primary", privacy="public-dev",
                        evidence_retention="full-authorized", root_path=str(sample),
                    )
                    view = materialize_context_native_view(
                        tmp_path / "view", bindings=(binding,), accepted_identity=identity | {"backend": adapter.backend},
                    )
                    native = canonical_bytes(row | {
                        "arm": "native_tools_baseline", "scope": {"view_sha256": view.manifest_sha256},
                        "request": {"mode": "ranked_discovery", "query": "InvoiceService", "expand_depth": 0},
                    })
                    native_digest = digest_bytes(native)
                    native_slot = ContextExecutionSlot("synthetic-scoped-query", "native_tools_baseline", 1)
                    native_schedule_entry = ScheduledContextRequest(0, native_slot, native_digest)
                    assert decode_scheduled_context_request(native_schedule_entry, native).slot == native_slot
                    native_record = capture_projected_context_native(native, expected_sha256=native_digest, view=view)
                    observed = decode_context_observation(
                        native_record, expected_sha256=digest_bytes(native_record), request_raw=native,
                        expected_request_sha256=native_digest,
                    ).measurement
                    assert isinstance(observed, NativeContextObservation)
                    assert observed.state == "completed"
                    assert observed.accounting.observed_output_payload_bytes is not None
                    assert observed.accounting.observed_output_payload_bytes > 0
                    assert [(hit.locator.source_relative_path, hit.locator.start_line) for hit in observed.envelope.hits] == [
                        ("sample.py", 1),
                    ]
                    _assert_claimed_projection_preserves_first_receipt(tmp_path / "claimed", sqlite, pg, view)

                    for source_request, expected_state, expected_reason in (
                        ({"query": "InvoiceService", "expand_depth": 1}, "unavailable",
                         "native_filesystem_has_no_typed_graph_relationships"),
                        ({"query": None, "expand_depth": 0}, "failed", "native_query_missing"),
                    ):
                        modified = canonical_bytes(row | {
                            "arm": "native_tools_baseline", "scope": {"view_sha256": view.manifest_sha256},
                            "request": {"mode": "ranked_discovery", **source_request},
                        })
                        modified_digest = digest_bytes(modified)
                        modified_record = capture_projected_context_native(
                            modified, expected_sha256=modified_digest, view=view,
                        )
                        preflight = decode_context_observation(
                            modified_record, expected_sha256=digest_bytes(modified_record),
                            request_raw=modified, expected_request_sha256=modified_digest,
                        ).measurement
                        assert isinstance(preflight, NativeContextObservation)
                        assert preflight.state == expected_state and not preflight.envelope.hits
                        assert expected_reason == (
                            preflight.envelope.unavailable_reason or preflight.envelope.provenance["failure_reason"]
                        )
                        assert preflight.elapsed_ns == preflight.accounting.observed_output_payload_bytes == 0

                    member, = view.selected_relative_paths
                    (view.view_root / member).write_text("changed synthetic sample\n", encoding="utf-8")
                    changed = capture_projected_context_native(native, expected_sha256=native_digest, view=view)
                    failed = decode_context_observation(
                        changed, expected_sha256=digest_bytes(changed), request_raw=native,
                        expected_request_sha256=native_digest,
                    ).measurement
                    assert isinstance(failed, NativeContextObservation)
                    assert failed.state == "failed" and failed.envelope.provenance["failure_reason"] == "native_manifest_mismatch"


def _assert_claimed_projection_preserves_first_receipt(root: Path, sqlite, postgres, view) -> None:
    request_root = root / "projected"
    request_root.mkdir(parents=True)
    catalog = generated_context_catalog(query="InvoiceService")
    catalog_raw = canonical_bytes(catalog.to_dict())
    cases = [task.task_id for task in catalog.held_out_tasks()]
    destinations = {}
    by_backend = {"sqlite": sqlite, "postgresql": postgres}
    for backend, adapter in by_backend.items():
        identity = adapter.read_initial_identity(WorkLedger(backend=backend))
        pin = ExpectedPublicationPin(**{
            field.name: identity["accepted_publication"][field.name] for field in fields(ExpectedPublicationPin)
        })
        destinations[backend] = GraphRequestDestination(backend, adapter.graph_id, (BINDING_CORE,), pin)
    attempt = "synthetic-claimed-projection"
    projected = project_context_requests(
        catalog_raw, expected_catalog_sha256=digest_bytes(catalog_raw), expected_case_ids=cases,
        attempt_id=attempt, graphs=destinations,
        native=NativeRequestDestination(sqlite.graph_id, (BINDING_CORE,), view.manifest_sha256),
    )
    schedule = projected.schedule
    decoded_schedule = decode_context_execution_schedule(
        schedule, expected_sha256=digest_bytes(schedule), expected_attempt_id=attempt, expected_case_ids=cases,
    )
    for backend, arm in (("sqlite", "compact_context_16k_sqlite"), ("postgresql", "compact_context_16k_postgres")):
        entry = next(entry for entry in decoded_schedule.entries if entry.slot.arm == arm)
        member = dict(projected.members)[entry.request_member]
        observation = capture_projected_context_graph(member, expected_sha256=entry.request_sha256, adapter=by_backend[backend])
        measured = decode_context_observation(
            observation, expected_sha256=digest_bytes(observation), request_raw=member,
            expected_request_sha256=entry.request_sha256,
        ).measurement
        assert isinstance(measured, ContextGraphObservation)
        assert any(item["canonical_key"] == "py:pkg.billing.InvoiceService" for item in measured.packet["items"])
    first_name, native = projected.members[0]
    assert first_name == "requests/000.json"
    publish_member(request_root, "requests/000.json", native)
    calibration = admit_attempt(root / "calibration", {
        "schema_version": "cloe-context-attempt-declaration-v1", "attempt_id": "calibration-synthetic",
        "split": "calibration", "candidate_closure_digests": {},
    }, {})
    calibration.append({"event": "synthetic-calibration"})
    calibration.finish("completed", {
        "schema_version": "cloe-context-evaluation-summary-v1", "split": "calibration",
        "attempt_id": "calibration-synthetic", "held_out_context_v1_tasks_executed": 0,
        "held_out_mixed_v1_tasks_executed": 0,
    })
    projection = verify_context_projection_manifest(
        projected.manifest, schedule, expected_projection_sha256=projected.sha256,
        expected_attempt_id=attempt, expected_catalog_sha256=digest_bytes(catalog_raw),
    )
    criteria = digest_bytes(b"generated criteria")
    source = {"public.py": b"# generated source\n"}
    record = canonical_bytes(dict(
        schema=ADMISSION_SCHEMA, attempt_id="synthetic-claimed-projection", case_ids=cases,
        candidate_closure_digests={path: digest_bytes(raw) for path, raw in source.items()},
        schedule_sha256=digest_bytes(schedule), criteria_sha256=criteria, projection_sha256=projection,
        calibration_attempt_id="calibration-synthetic",
        calibration_terminal_sha256=digest_bytes((calibration.directory / "terminal.json").read_bytes()),
    ))
    calibration_terminal = digest_bytes((calibration.directory / "terminal.json").read_bytes())
    evidence = ContextAdmissionEvidence(
        digest_bytes(record), criteria, projection,
        *verify_context_calibration(calibration.directory, calibration_terminal),
        projection_manifest_raw=projected.manifest, catalog_sha256=digest_bytes(catalog_raw),
    )
    calibration.directory.rename(root / "unmounted-calibration")
    with pytest.raises(ValueError, match="member_missing"):
        run_claimed_context_attempt(
            root / "attempts", request_root, record, schedule, source, evidence,
            capture=lambda _request, raw, digest: capture_projected_context_native(raw, expected_sha256=digest, view=view),
        )
    directory = root / "attempts/synthetic-claimed-projection"
    events = [json.loads(line) for line in (directory / "observations.jsonl").read_bytes().splitlines()]
    assert [event["event"] for event in events] == ["opened", "closed", "opened"]
    receipt = (directory / "observations/000.json").read_bytes()
    observed = decode_context_observation(
        receipt, expected_sha256=events[1]["receipt_sha256"], request_raw=native,
        expected_request_sha256=digest_bytes(native),
    ).measurement
    assert isinstance(observed, NativeContextObservation)
    assert observed.state == "completed" and observed.envelope.hits
    terminal = (directory / "terminal.json").read_bytes()
    assert json.loads(terminal)["status"] == "failed"
    with pytest.raises(ValueError, match="must be completed"):
        read_verified_context_census(
            directory, root / "missing-request-root", schedule,
            expected_terminal_sha256=digest_bytes(terminal), expected_schedule_sha256=digest_bytes(schedule),
            expected_attempt_id="synthetic-claimed-projection", expected_case_ids=cases,
        )
    release = canonical_bytes(dict(
        schema=RELEASE_SCHEMA, attempt_id="synthetic-claimed-projection", case_ids=cases,
        admission_sha256=digest_bytes(record), criteria_sha256=criteria, terminal_sha256=digest_bytes(terminal),
        schedule_sha256=digest_bytes(schedule), gold_sha256=digest_bytes(b"generated gold is outside this projection"),
    ))
    with pytest.raises(ValueError, match="must be completed"):
        run_released_context_grading(directory, request_root, root / "gold", root / "grade-authority",
                                     schedule, release, expected_release_sha256=digest_bytes(release))
    assert not (root / "grade-authority").exists()
    identity = ContextGradeIdentity(
        "synthetic-claimed-projection", digest_bytes(release), digest_bytes(record), digest_bytes(terminal),
        digest_bytes(schedule), criteria, json.loads(release)["gold_sha256"],
    )
    claimed_grade = canonical_bytes({
        "schema": GRADE_TERMINAL_SCHEMA, **asdict(identity), "status": "graded", "slots": [],
    })
    with pytest.raises(ValueError, match="must be completed"):
        build_verified_context_assessment(
            directory, request_root, schedule, claimed_grade, expected_identity=identity,
            expected_grade_sha256=digest_bytes(claimed_grade), expected_case_ids=cases,
        )


def test_context_v1_bounded_real_native_sqlite_and_postgres_observations(tmp_path: Path) -> None:
    """Check three calibration tasks across real backends without running the collector."""
    require_postgres_binaries()
    preparation = prepare_context_v1_evaluation(tmp_path / "sqlite")
    catalog = build_default_context_v1_catalog()
    tasks = tuple(
        next(task for task in catalog.calibration_tasks() if task.task_family == family)
        for family in ("definition", "tests", "messages")
    )
    with temporary_postgres() as postgres:
        _home, pg_adapter = build_postgres_context_fixture(tmp_path / "postgres", postgres)
        with preparation.sqlite_adapter as sq_adapter:
            observations = [
                _run_arm_observation(
                    arm, task, sqlite_adapter=sq_adapter, postgres_adapter=pg_adapter,
                    native_view=preparation.native_view,
                )
                for task in tasks for arm in EVALUATION_ARMS
            ]
    assert len(observations) == 21
    for observation in observations:
        assert observation["status"] in {"complete", "partial", "completed"}
        assert observation["gold_locator_rank"] is not None
        if observation["canonical_identity_claimed"]:
            assert observation["budget_compliant"] is True
            assert observation["sql_statements_executed"] > 0
        else:
            assert observation["sql_statements_executed"] is None
            assert observation["returned_keys"] == []


def test_context_v1_seven_arm_calibration_with_live_postgres_and_sqlite(
    tmp_path: Path,
) -> None:
    """Execute 7-arm × 20-task × 3-repetition calibration (420 observations) over live SQLite and PostgreSQL."""
    require_postgres_binaries()
    with temporary_postgres() as postgres:
        pg_dir = tmp_path / "pg_eval"
        pg_dir.mkdir(parents=True, exist_ok=True)
        _pg_home, pg_adapter = build_postgres_context_fixture(pg_dir, postgres)

        attempts_root = tmp_path / "eval_run"
        attempt_id = "w4-context-functional-attempt-7"
        try:
            summary = execute_context_v1_calibration(
                attempts_root=attempts_root, attempt_id=attempt_id,
                postgres_adapter=pg_adapter, pg_port=postgres.port,
            )
        finally:
            attempt = attempts_root / attempt_id
            if (attempt / "terminal.json").is_file():
                emit_context_attempt_archive(attempt, stream=sys.stdout)
        assert summary["schema_version"] == "cloe-context-evaluation-summary-v1"
        assert summary["observation_count"] == 420
        assert summary["held_out_context_v1_tasks_executed"] == 0
        assert summary["held_out_mixed_v1_tasks_executed"] == 0
        assert len(summary["arms"]) == 7
        assert summary["intent_rank_improved_task_count"] > 0

        falsification = summary["falsification_checks"]
        assert falsification["scan_limit_not_routinely_exceeded"] is True
        assert falsification["postgres_destination_identity_present"] is True
        assert falsification["budget_and_actual_bytes_exact"] is True
        assert falsification["tests_and_messages_located"] is True
        assert falsification["intent_rank_improves_over_canonical_key_asc"] is True
        assert summary["all_falsification_checks_passed"] is True
