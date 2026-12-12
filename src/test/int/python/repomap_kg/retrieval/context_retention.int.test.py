"""Verify retention grading on packets emitted by the disposable graph backends."""

from dataclasses import replace
from pathlib import Path

from common_lore_index.retrieval.context_contracts import ContextRequest
from common_lore_index_test_support.context_assertions import build_postgres_context_fixture
from common_lore_index_test_support.context_fixture import BINDING_CORE, BINDING_DOCS, build_sqlite_context_fixture
from common_lore_index_test_support.postgres_harness import require_postgres_binaries, temporary_postgres
from retrieval_evaluation_context_catalog import ContextGoldTarget
from retrieval_evaluation_context_graph_execution import observe_context_graph
from retrieval_evaluation_context_retention import grade_context_retention
from retrieval_evaluation_context_retention_outcome import RetentionOutcome


def test_context_retention_matches_actual_backend_packets(tmp_path: Path) -> None:
    require_postgres_binaries()
    _, _, _, _, sqlite = build_sqlite_context_fixture(tmp_path / "sqlite")
    ambiguity = (
        ContextGoldTarget("py:pkg.ambig.AlphaHandler", BINDING_CORE, "src/billing/invoice.py", 3),
        ContextGoldTarget("py:pkg.ambig2.AlphaHandler", BINDING_CORE, "src/billing/invoice.py", 3),
    )
    duplicates = (
        ContextGoldTarget("doc:shared/readme-core", BINDING_CORE, "shared/README.md", 3),
        ContextGoldTarget("doc:shared/readme-docs", BINDING_DOCS, "shared/README.md", 3),
    )
    with temporary_postgres() as postgres:
        _, server = build_postgres_context_fixture(tmp_path / "postgres", postgres)
        with sqlite, server:
            for adapter in (sqlite, server):
                request = ContextRequest(graph_id=adapter.graph_id, mode="ranked_discovery",
                                         query="AlphaHandler", budget_bytes=16384)
                packet = observe_context_graph(request, adapter).packet
                assert grade_context_retention(packet, ambiguity_targets=ambiguity).ambiguity == RetentionOutcome.RETAINED
                first = observe_context_graph(replace(request, max_items=1), adapter).packet
                assert grade_context_retention(first, ambiguity_targets=ambiguity).ambiguity == RetentionOutcome.INCOMPLETE
                shared = observe_context_graph(replace(request, query="SharedReadme"), adapter).packet
                assert grade_context_retention(shared, duplicate_path_targets=duplicates).duplicate_path == (
                    RetentionOutcome.RETAINED
                )
                wrong = (duplicates[0], replace(duplicates[1], canonical_key="doc:shared/other"))
                assert grade_context_retention(shared, duplicate_path_targets=wrong).duplicate_path == (
                    RetentionOutcome.NOT_RETAINED
                )
