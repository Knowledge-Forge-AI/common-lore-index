"""Build a W5 rank-only text read from an accepted PostgreSQL snapshot."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast

from common_lore_index.ops.config_local import local_graph_binding
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.storage.context_postgres_identity import (
    format_postgres_accepted_publication, postgres_accepted_json_sql, postgres_accepted_run_cte_sql,
    postgres_repo_predicate_sql,
)
from retrieval_public_text_contracts import SpanRow
from retrieval_public_text_descriptors import prepare_public_text_generation
from retrieval_semantic_representation import (
    AcceptedEvidenceRecord, AcceptedNodeRecord, validate_canonical_node_representations,
)
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_w5_matched_inputs import require_match


@dataclass(frozen=True, slots=True)
class RankTextRows:
    nodes: tuple[AcceptedNodeRecord, ...]
    evidence: tuple[AcceptedEvidenceRecord, ...]
    spans: tuple[SpanRow, ...]


def postgres_text_query(repository: str) -> str:
    predicate = postgres_repo_predicate_sql(repository, "", context_identity=True)
    return f"""
WITH matched_repo AS MATERIALIZED (
    SELECT repo.id AS repository_id FROM public.repositories repo
    WHERE {predicate} ORDER BY repo.id DESC LIMIT 1
),
{postgres_accepted_run_cte_sql(context_identity=True)}
SELECT json_build_object(
    'accepted', {postgres_accepted_json_sql(context_identity=True)},
    'nodes', COALESCE((
        SELECT json_agg(json_build_array(cn.canonical_key, cn.kind, cn.display_name, cn.graph_key_version,
                                        cn.last_seen_run_id) ORDER BY cn.canonical_key COLLATE "C")
        FROM public.canonical_nodes cn
        WHERE cn.repository_id = acc.repository_id AND cn.graph_key_version = 1
    ), '[]'::json),
    'evidence', COALESCE((
        SELECT json_agg(json_build_array(cn.canonical_key, ce.evidence_key, ce.run_id, ce.graph_key_version,
                                        ce.path, ce.metadata_json, link.link_kind, ce.start_line, ce.end_line)
                        ORDER BY cn.canonical_key COLLATE "C", ce.evidence_key COLLATE "C", link.link_kind COLLATE "C")
        FROM public.canonical_node_evidence link
        JOIN public.canonical_nodes cn ON cn.id = link.canonical_node_id
        JOIN public.canonical_evidence ce ON ce.id = link.canonical_evidence_id
        WHERE cn.repository_id = acc.repository_id AND ce.repository_id = acc.repository_id
          AND cn.graph_key_version = 1 AND ce.graph_key_version = 1 AND ce.run_id = acc.run_id
    ), '[]'::json)
)::text
FROM accepted_run acc;
"""


def decode_rank_text_rows(payload: object, expected: Mapping[str, object]) -> RankTextRows:
    require_match(type(payload) is dict and set(payload) == {"accepted", "nodes", "evidence"}
                  and type(payload["accepted"]) is dict and type(payload["nodes"]) is list
                  and type(payload["evidence"]) is list, "w5_rank_text_payload")
    payload = cast(dict[str, Any], payload)
    observed = format_postgres_accepted_publication(payload["accepted"], context_identity=True)
    require_match(all(observed.get(key) == value for key, value in expected.items()), "w5_rank_text_publication")
    nodes = payload["nodes"]
    require_match(all(type(row) is list and len(row) == 5 and type(row[0]) is str
                      and type(row[3]) is int and row[3] == 1 and type(row[4]) is int
                      and row[4] >= 1 for row in nodes), "w5_rank_text_nodes")
    evidence = payload["evidence"]
    require_match(all(type(row) is list and len(row) == 9 and all(type(row[index]) is str for index in (0, 1, 6))
                      and type(row[2]) is int and row[2] == expected["run_id"]
                      and type(row[3]) is int and row[3] == 1 for row in evidence), "w5_rank_text_evidence")
    return RankTextRows(tuple(AcceptedNodeRecord(*row) for row in nodes),
                        tuple(AcceptedEvidenceRecord(*row[:7]) for row in evidence),
                        tuple(SpanRow(*row) for row in evidence))


def prepare_rank_public_text(
    config: OpsConfig, *, pin: VerifiedPublicationPin, observer, readback_adapter, policy, scope,
):
    """Keep canonical node and span evidence on the same accepted snapshot."""
    require_match(type(pin) is VerifiedPublicationPin and pin.is_factory_issued() and pin.backend == "postgresql",
                  "w5_rank_text_pin")
    graph, = (item for item in config.graphs if item.id == pin.graph_id)
    repository = str(local_graph_binding(graph).repository_identity)
    require_match(repository == pin.repository_identity, "w5_rank_text_repository")
    pin.revalidate_current()
    expected = {
        "run_id": pin.run_id, "generation": pin.generation, "publication_bundle_id": pin.publication_bundle_id,
        "snapshot_manifest_id": pin.snapshot_manifest_id, "extraction_receipt_id": pin.extraction_receipt_id,
        "graph_candidate_id": pin.graph_candidate_id, "publication_job_id": str(pin.receipt.attempt.job_id),
        "publication_attempt": int(pin.receipt.attempt.attempt), "snapshot_vector": [list(row) for row in pin.snapshot_vector],
    }
    rows = decode_rank_text_rows(observer.read_rank_text(config, graph, postgres_text_query(repository)), expected)
    pin.revalidate_current()
    return prepare_public_text_generation(
        publication_pin=pin, readback_adapter=readback_adapter, policy=policy, scope=scope,
        read_representations=lambda: validate_canonical_node_representations(
            pin, accepted_nodes=rows.nodes, accepted_evidence=rows.evidence,
        ),
        read_v1_evidence=lambda: rows.evidence, read_span_rows=lambda: rows.spans,
    )
