"""Compare calibration and held-out request shapes on generated data only."""

from dataclasses import replace

from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin
from common_lore_index.retrieval.context_work import WorkLedger
from common_lore_index_test_support.context_assertions import build_postgres_context_fixture
from common_lore_index_test_support.context_fixture import BINDING_CORE, build_sqlite_context_fixture
from common_lore_index_test_support.context_projection_fixture import generated_context_catalog
from common_lore_index_test_support.postgres_harness import require_postgres_binaries, temporary_postgres
from retrieval_evaluation_context_arm_request import context_graph_arm_request
from retrieval_evaluation_context_assessment import _positive_omissions, _summarize_graph_pair
from retrieval_evaluation_context_graph_execution import ContextGraphObservation, observe_context_graph
from retrieval_evaluation_context_observation import capture_projected_context_graph, decode_context_observation
from retrieval_evaluation_context_request_projection import (
    GraphRequestDestination, NativeRequestDestination, project_context_requests,
)
from retrieval_evaluation_context_schedule import decode_context_execution_schedule
from retrieval_supplement_primitives import canonical_bytes, digest_bytes


def test_projected_binding_scope_attributes_partialness_to_the_actual_arm(tmp_path):
    require_postgres_binaries()
    _, _, _, _, sqlite = build_sqlite_context_fixture(tmp_path / "sqlite")
    base = generated_context_catalog(query="InvoiceService")
    case = replace(base.held_out_tasks()[0], kind="python.class")
    catalog = replace(base, tasks=tuple(case if task.task_id == case.task_id else task for task in base.tasks))
    catalog_raw = canonical_bytes(catalog.to_dict())
    cases = [task.task_id for task in catalog.held_out_tasks()]
    attempt = "generated-binding-scope"
    with temporary_postgres() as postgres:
        _, server = build_postgres_context_fixture(tmp_path / "postgres", postgres)
        with sqlite, server:
            destinations = {}
            for adapter in (sqlite, server):
                identity = adapter.read_initial_identity(WorkLedger(backend=adapter.backend))
                published = identity["accepted_publication"]
                pin = ExpectedPublicationPin(**{key: published[key] for key in ExpectedPublicationPin.__dataclass_fields__})
                destinations[adapter.backend] = GraphRequestDestination(adapter.backend, adapter.graph_id, (BINDING_CORE,), pin)
            projected = project_context_requests(
                catalog_raw, expected_catalog_sha256=digest_bytes(catalog_raw), expected_case_ids=cases,
                attempt_id=attempt, graphs=destinations,
                native=NativeRequestDestination(sqlite.graph_id, (BINDING_CORE,), digest_bytes(b"generated native view")),
            )
            schedule = decode_context_execution_schedule(
                projected.schedule, expected_sha256=digest_bytes(projected.schedule),
                expected_attempt_id=attempt, expected_case_ids=cases,
            )
            requests = dict(projected.members)
            for adapter in (sqlite, server):
                suffix = "sqlite" if adapter is sqlite else "postgres"
                baseline = f"current_graph_navigation_{suffix}"
                ranked = f"intent_navigation_{suffix}"
                pair = {}
                for arm in (baseline, ranked):
                    unscoped = observe_context_graph(context_graph_arm_request(arm, case, graph_id=adapter.graph_id), adapter)
                    if arm == baseline:
                        assert unscoped.packet["status"] == "partial"
                        assert unscoped.packet["scope"]["unlocatable_kind_patterns_excluded"] == ["*"]
                    else:
                        assert unscoped.packet["status"] == "complete"
                    entry = next(entry for entry in schedule.entries
                                 if entry.slot.case_id == case.task_id and entry.slot.arm == arm and entry.slot.repetition == 1)
                    raw = requests[entry.request_member]
                    receipt = capture_projected_context_graph(raw, expected_sha256=entry.request_sha256, adapter=adapter)
                    measured = decode_context_observation(
                        receipt, expected_sha256=digest_bytes(receipt), request_raw=raw,
                        expected_request_sha256=entry.request_sha256,
                    ).measurement
                    assert isinstance(measured, ContextGraphObservation)
                    packet = measured.packet
                    rank, = [position for position, item in enumerate(packet["items"], 1)
                             if item["canonical_key"] == "py:pkg.billing.InvoiceService"]
                    omissions = _positive_omissions(packet["omission_counts"])
                    assert omissions == ({"unlocatable_kind_pattern_excluded": 1} if arm == baseline else {})
                    pair[arm] = (packet["status"], rank)
                _, cases_summary = _summarize_graph_pair({(case.task_id, 1): pair}, ranked, baseline)
                assert cases_summary["candidate_cases_with_partial"] == 0
                assert cases_summary["baseline_cases_with_partial"] == 1
