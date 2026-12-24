"""Read and verify the enrolled vector batch for matched W5 ranking."""

from typing import Any

from common_lore_index.storage.lexical_driver import execute_fetchone
from retrieval_public_text_study_catalog import StudyCatalog
from retrieval_public_text_study_schema import qualified
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_supplement_primitives import digest_json
from retrieval_w5_matched_inputs import require_match

_MAX_MATCHED_DOCUMENTS = 80


def catalog_batch(connection: Any, catalog: StudyCatalog, batch_id: str) -> tuple[Any, ...] | None:
    """Read the exact enrolled rows in the same snapshot as the query."""
    names = catalog.names
    return execute_fetchone(
        connection,
        f"""SELECT batch.input_identity, batch.seal_identity, batch.profile_identity, batch.batch_id,
                   batch.run_id, batch.publication_bundle_id, batch.snapshot_manifest_id, batch.row_count,
                   entries.row_count, entries.sha256
            FROM {qualified(names.batch_table)} batch
            CROSS JOIN LATERAL (
                SELECT count(*) AS row_count,
                       encode(sha256(convert_to(COALESCE(
                           json_agg(item.payload ORDER BY item.canonical_key COLLATE "C", item.source_binding_id COLLATE "C")::text,
                           '[]'), 'UTF8')), 'hex') AS sha256
                FROM (
                    SELECT e.canonical_key, e.source_binding_id,
                           json_build_array(e.canonical_key, e.source_binding_id, e.snapshot_id, e.input_digest,
                                            e.descriptor_identity, e.truncated, e.embedding::text) AS payload
                    FROM {qualified(names.entry_table)} e WHERE e.batch_id = batch.batch_id
                    ORDER BY e.canonical_key COLLATE "C", e.source_binding_id COLLATE "C"
                    LIMIT {_MAX_MATCHED_DOCUMENTS + 1}
                ) item
            ) entries
            WHERE batch.batch_id = %s""",
        (batch_id,), operation="read_matched_vector_generation",
    )


def batch_generation(batch: tuple[Any, ...], pin: VerifiedPublicationPin) -> str:
    _, _, _, _, run, bundle, snapshot, expected, observed, _ = batch
    require_match(
        (run, bundle, snapshot) == (pin.run_id, pin.publication_bundle_id, pin.snapshot_manifest_id)
        and type(expected) is int and 1 <= expected <= _MAX_MATCHED_DOCUMENTS and observed == expected,
        "postgres_exact_batch_census",
    )
    return digest_json(batch)
