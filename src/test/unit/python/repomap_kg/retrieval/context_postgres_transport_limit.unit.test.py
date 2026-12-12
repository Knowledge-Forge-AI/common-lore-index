"""Read adapter dispositions at the PostgreSQL transport limit."""

import pytest

from common_lore_index.retrieval.context_work import WorkLedger
from common_lore_index.server.context_read_postgres import PostgresContextReadAdapter
from common_lore_index.storage.navigation_search import NavigationSearchQuery


_ACCEPTED = {
    "repository_id": 9,
    "generation": 1,
    "run_id": 1,
    "publication_bundle_id": "bundle",
    "snapshot_manifest_id": "manifest",
    "extraction_receipt_id": "receipt",
    "publication_job_id": "job",
    "publication_attempt": 1,
    "snapshot_vector_json": [("core", 1, "snapshot")],
}


def _read(mode, payload, ledger, expected=_ACCEPTED):
    adapter = PostgresContextReadAdapter(graph_id="graph:test", executor=lambda _sql: payload)
    if mode == "exact":
        return adapter.query_node_by_canonical_key("repo:known", ledger=ledger, expected_identity=expected)
    return adapter.query_candidates_unit(
        NavigationSearchQuery(query="known"), ledger=ledger, expected_identity=expected,
    )


@pytest.mark.parametrize(("mode", "incomplete_status"), (("exact", "exhausted"), ("ranked", "incomplete")))
@pytest.mark.parametrize(
    ("accepted", "status", "reason"),
    (
        (_ACCEPTED, "mode_specific", "admission_work_limit"),
        (dict(_ACCEPTED, publication_job_id="other-job"), "stale", "publication_advanced_during_assembly"),
        (dict(_ACCEPTED, snapshot_vector_json={}), "unavailable", "accepted_publication_unverified"),
        (None, "unavailable", "accepted_publication_unverified"),
    ),
)
def test_postgres_checks_same_statement_identity_on_transport_refusal(
    mode, incomplete_status, accepted, status, reason,
) -> None:
    ledger = WorkLedger(backend="postgresql")
    result = _read(mode, {
        "has_accepted": True, "has_node": True, "transport_overflow": True, "accepted": accepted,
    }, ledger)

    assert result["status"] == (incomplete_status if status == "mode_specific" else status)
    assert result["reason"] == reason
    assert not result.get("node") and not result.get("nodes")
    assert ledger.sql_statements_executed == 1
    assert ledger.candidate_rows_scanned == ledger.evidence_rows_scanned == 0


def test_missing_exact_node_requires_verified_same_statement_identity() -> None:
    result = _read("exact", {
        "has_accepted": True, "has_node": False, "transport_overflow": False, "accepted": None,
    }, WorkLedger(backend="postgresql"))

    assert result == {"status": "unavailable", "reason": "accepted_publication_unverified"}


@pytest.mark.parametrize("mode", ("exact", "ranked"))
def test_postgres_transport_refusal_does_not_supply_a_publication(mode) -> None:
    absent = _read(mode, {
        "has_accepted": False, "transport_overflow": True,
    }, WorkLedger(backend="postgresql"))
    assert absent == {"status": "stale", "reason": "publication_advanced_during_assembly"}

    malformed = _read(mode, {
        "has_accepted": True, "has_node": True, "transport_overflow": True, "accepted": _ACCEPTED,
    }, WorkLedger(backend="postgresql"), expected=dict(_ACCEPTED, snapshot_vector_json=[]))
    assert malformed == {"status": "unavailable", "reason": "accepted_publication_unverified"}
