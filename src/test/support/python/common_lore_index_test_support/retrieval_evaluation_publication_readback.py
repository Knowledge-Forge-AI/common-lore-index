"""Matched publication readback through disposable test-owned routes."""

from __future__ import annotations

from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.retrieval.publication_binding import AcceptedPublicationReference
from common_lore_index.storage.publication import RunPublicationReceipt
from retrieval_w5_publication_readback import PublicationObserver
from w5_study_publication_reader_core import read_postgres_matched_accepted_publication as _read_matched


def sqlite_publication_mapping(
    accepted: AcceptedPublicationReference,
    receipt: RunPublicationReceipt,
) -> dict[str, object]:
    """Format identity read with its receipt in one verified SQLite transaction."""
    portable = receipt.portable
    if portable is None or accepted.accepted_generation is None:
        raise ValueError("accepted SQLite publication is incomplete")
    return {
        "run_id": accepted.run_id,
        "generation": accepted.accepted_generation,
        "job_id": str(receipt.attempt.job_id),
        "attempt": int(receipt.attempt.attempt),
        "publication_bundle_id": portable.publication_bundle_id,
        "snapshot_manifest_id": portable.snapshot_manifest_id,
        "extraction_receipt_id": portable.extraction_receipt_id,
        "graph_candidate_id": portable.candidate_id,
        "snapshot_vector": [list(item) for item in portable.snapshot_vector],
        "source_generation": str(receipt.generations.source_generation),
        "config_generation": str(receipt.generations.config_generation),
        "extractor_generation": str(receipt.generations.extractor_generation),
        "canonicalizer_generation": str(receipt.generations.canonicalizer_generation),
    }


def read_postgres_matched_accepted_publication(
    config: OpsConfig,
    graph_id: str = "mixed-v1",
    *,
    psql_command: str = "psql",
    observer: PublicationObserver | None = None,
) -> tuple[AcceptedPublicationReference, RunPublicationReceipt, dict[str, object]]:
    """Read through the fixture's command or an explicitly supplied observer."""
    return _read_matched(config, graph_id, psql_command=psql_command, observer=observer)


__all__ = ["PublicationObserver", "read_postgres_matched_accepted_publication", "sqlite_publication_mapping"]
