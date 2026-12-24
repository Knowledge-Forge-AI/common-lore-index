"""A bounded PostgreSQL read must distinguish a missing node from withheld evidence."""

from dataclasses import replace
from pathlib import Path

import psycopg

from common_lore_index.retrieval.context_assembly import build_compact_context
from common_lore_index.retrieval.context_contracts import ContextRequest, ExpectedPublicationPin
from common_lore_index.retrieval.context_work import WorkLedger
from common_lore_index.storage.navigation_search import NavigationSearchQuery
from common_lore_index.storage.postgres_navigation_sql import PG_SCOPED_TRANSPORT_BYTE_CAP
from common_lore_index_test_support.context_assertions import assert_valid_context_packet, build_postgres_context_fixture
from common_lore_index_test_support.context_fixture import CTX_GRAPH_ID
from common_lore_index_test_support.postgres_harness import require_postgres_binaries, temporary_postgres
from retrieval_evaluation_context_assessment import classify_graph_packet_scope


def test_postgres_context_preserves_absence_and_reports_withheld_evidence(tmp_path: Path) -> None:
    require_postgres_binaries()
    known_key = "py:pkg.billing.InvoiceService"
    with temporary_postgres() as postgres:
        _, adapter = build_postgres_context_fixture(tmp_path / "postgres", postgres)
        accepted = adapter.read_initial_identity(WorkLedger(backend="postgresql"))["accepted_publication"]
        pin = ExpectedPublicationPin(**{key: accepted[key] for key in ExpectedPublicationPin.__dataclass_fields__})
        request = ContextRequest(
            graph_id=CTX_GRAPH_ID, mode="exact_identity", canonical_key=known_key, expected_publication=pin,
        )
        known = build_compact_context(request, adapter)
        assert_valid_context_packet(known)
        assert [item["canonical_key"] for item in known["items"]] == [known_key]

        with psycopg.connect(
            host=postgres.host, port=postgres.port, dbname=postgres.database,
            user=postgres.user, password=postgres.password,
        ) as connection:
            changed = connection.execute(
                "UPDATE canonical_evidence AS evidence SET metadata_json = jsonb_build_object('padding', repeat('x', %s)) "
                "FROM canonical_node_evidence AS link JOIN canonical_nodes AS node ON node.id = link.canonical_node_id "
                "JOIN repositories AS repo ON repo.id = node.repository_id "
                "WHERE evidence.id = link.canonical_evidence_id AND repo.repository_identity = %s "
                "AND node.canonical_key = %s",
                (PG_SCOPED_TRANSPORT_BYTE_CAP + 1, adapter.repository_id, known_key),
            )
            assert changed.rowcount > 0

        limited_exact = build_compact_context(request, adapter)
        limited_ranked = build_compact_context(
            replace(request, mode="ranked_discovery", canonical_key=None, query="InvoiceService"), adapter,
        )
        absent = build_compact_context(replace(request, canonical_key="py:pkg.billing.DoesNotExist"), adapter)
        for packet in (limited_exact, limited_ranked, absent):
            assert_valid_context_packet(packet)
            assert packet["publication"] == known["publication"]
            assert packet["items"] == packet["neighbors"] == packet["relations"] == []
            assert packet["work_ledger"]["sql_statements_executed"] == 2

        for limited in (limited_exact, limited_ranked):
            assert limited["status"] == "partial"
            assert limited["scope"]["scope_complete"] is False
            assert limited["omission_counts"]["candidate_scan_incomplete"] == 1
            assert classify_graph_packet_scope(limited, None) == "scan_incomplete"
        assert absent["status"] == "complete"
        assert absent["scope"]["scope_complete"] is True
        assert absent["omission_counts"]["candidate_scan_incomplete"] == 0
        assert classify_graph_packet_scope(absent, None) == "complete_empty"
        assert classify_graph_packet_scope(known, 1) == "credited_locator"

        seed = "py:pkg.billing.InvoiceService.compute_total"
        graph = build_compact_context(
            replace(request, mode="graph_investigation", canonical_key=seed, edge_kinds=("contains",)), adapter,
        )
        assert_valid_context_packet(graph)
        assert [item["canonical_key"] for item in graph["items"]] == [seed]
        assert graph["neighbors"] == graph["relations"] == []
        assert graph["status"] == "partial" and graph["expansion"]["reason"] == "work_budget_exhausted"
        assert graph["work_ledger"]["sql_statements_executed"] == 3

        def read_units() -> tuple[tuple[str, str], ...]:
            exact = adapter.query_node_by_canonical_key(
                known_key, ledger=WorkLedger(backend="postgresql"), expected_identity=accepted,
            )
            ranked = adapter.query_candidates_unit(
                NavigationSearchQuery(query="InvoiceService"),
                ledger=WorkLedger(backend="postgresql"), expected_identity=accepted,
            )
            expansion = adapter.expand_seeds_depth1(
                (seed,), edge_kinds=("contains",), node_limit=4, edge_limit=8,
                ledger=WorkLedger(backend="postgresql"), expected_identity=accepted,
            )
            return tuple((unit["status"], unit["reason"]) for unit in (exact, ranked, expansion))

        with psycopg.connect(
            host=postgres.host, port=postgres.port, dbname=postgres.database,
            user=postgres.user, password=postgres.password,
        ) as connection:
            connection.execute(
                "UPDATE runs SET publication_job_id = %s WHERE id = %s",
                ("changed-after-initial-read", accepted["accepted_run_id"]),
            )
            connection.commit()
            assert read_units() == (("stale", "publication_advanced_during_assembly"),) * 3

            connection.execute(
                "UPDATE runs SET snapshot_vector_json = '{}'::jsonb WHERE id = %s",
                (accepted["accepted_run_id"],),
            )
            connection.commit()
            assert read_units() == (("unavailable", "accepted_publication_unverified"),) * 3

            connection.execute(
                "UPDATE runs SET snapshot_vector_json = jsonb_build_array(jsonb_build_array('core', 1, repeat('x', %s))) "
                "WHERE id = %s",
                (PG_SCOPED_TRANSPORT_BYTE_CAP + 1, accepted["accepted_run_id"]),
            )
            connection.commit()
            assert read_units() == (("unavailable", "accepted_publication_unverified"),) * 3
