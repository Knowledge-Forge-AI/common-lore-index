"""Matched publication readback through disposable test-owned routes."""

from __future__ import annotations

from dataclasses import dataclass, replace

import pytest

from common_lore_index.ops.config_records import OpsConfig, OpsGraphConfig
from common_lore_index.retrieval.projection_build import CapturedTextProjection
from common_lore_index.retrieval.publication_binding import AcceptedPublicationReference
from common_lore_index.runtime.database_role_contract import read_configured_postgres_password
from common_lore_index.storage.publication import RunPublicationReceipt
from common_lore_index.storage.readback_driver import execute_json_readback
from retrieval_evaluation_mixed_store_destination import resolve_mixed_store_destination
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_w5_publication_readback import PublicationObserver
from retrieval_w5_publication_readback import read_postgres_matched_accepted_publication as _read_observed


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


@dataclass(frozen=True)
class _FixturePublicationReader:
    command: str

    def read_publication(self, config: OpsConfig, graph: OpsGraphConfig, sql: str) -> object:
        database = graph.database or config.postgres.database
        return execute_json_readback(
            sql,
            psql_args=config.postgres.psql_args_for_database(database),
            psql_command=self.command,
            label="w5_pg_accepted_publication",
            expected_shape="object",
            password=read_configured_postgres_password(config),
        )


def read_postgres_matched_accepted_publication(
    config: OpsConfig,
    graph_id: str = "mixed-v1",
    *,
    psql_command: str = "psql",
    observer: PublicationObserver | None = None,
) -> tuple[AcceptedPublicationReference, RunPublicationReceipt, dict[str, object]]:
    """Read through the fixture's command or an explicitly supplied observer."""
    route = _FixturePublicationReader(psql_command) if observer is None else observer
    return _read_observed(config, graph_id, observer=route)


def prove_mixed_store_refusals(
    arm: str, reference_arm: str, pin: VerifiedPublicationPin,
    projection: CapturedTextProjection, reference_sha256: str,
) -> None:
    """Keep wrong-generation, wrong-backend and projection drift cases with readback support."""
    with pytest.raises(ValueError, match="mixed_store_destination:generation"):
        resolve_mixed_store_destination(arm, 2, pin)
    inverse = "postgresql" if pin.backend == "sqlite" else "sqlite"
    with pytest.raises(ValueError, match="mixed_store_destination:backend"):
        resolve_mixed_store_destination(f"current_graph_baseline:{inverse}", 1, pin)
    with pytest.raises(ValueError, match="mixed_store_destination:projection_identity"):
        resolve_mixed_store_destination(
            reference_arm, 1, pin, projection=replace(projection, candidate_id="substituted"),
        )
    changed = replace(projection, aggregate_input_bytes_read=projection.aggregate_input_bytes_read + 1)
    assert resolve_mixed_store_destination(reference_arm, 1, pin, projection=changed).sha256 != reference_sha256


__all__ = ["PublicationObserver", "read_postgres_matched_accepted_publication", "sqlite_publication_mapping"]
