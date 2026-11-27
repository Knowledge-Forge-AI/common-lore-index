"""Resolve a mixed-v1 store destination from independently verified publication evidence."""

from dataclasses import dataclass

from common_lore_index.ops.config_local import local_graph_binding
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_publication import lexical_connection_parameters, resolve_ops_graph
from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin
from common_lore_index.retrieval.lexical_policy import build_lexical_generation_policy
from common_lore_index.retrieval.projection_build import CapturedTextProjection
from common_lore_index.retrieval.publication_binding import PROJECTION_REFERENCE_VERSION, AcceptedPublicationReference
from common_lore_index.storage.lexical_driver import execute_fetchone, lexical_connection_scope
from retrieval_evaluation_mixed_policy import MIXED_V1_GRAPH_ID
from retrieval_evaluation_observation_contracts import expected_publication_pin
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_value, require


@dataclass(frozen=True, slots=True)
class MixedStoreDestination:
    """One current store identity and the pins used by the existing adapters."""

    sha256: str
    graph_pin: ExpectedPublicationPin
    accepted_reference: AcceptedPublicationReference
    lexical_generation_id: str | None


_LEXICAL_AUTHORITY_SQL = """
SELECT gen.lexical_generation_id, gen.policy_digest, gen.admitted_binding_ids_json::jsonb
FROM public.repositories repo
JOIN cloe_lexical.authority auth ON auth.repository_id = repo.id
JOIN cloe_lexical.generations gen
  ON gen.repository_id = auth.repository_id AND gen.lexical_generation_id = auth.lexical_generation_id
WHERE repo.repository_identity = %s AND repo.root_path = %s
  AND auth.run_id = %s AND auth.publication_bundle_id = %s AND auth.snapshot_manifest_id = %s
  AND gen.run_id = auth.run_id AND gen.publication_bundle_id = auth.publication_bundle_id
  AND gen.snapshot_manifest_id = auth.snapshot_manifest_id AND gen.policy_digest = auth.policy_digest
  AND gen.extraction_receipt_id = %s AND gen.graph_candidate_id = %s
  AND gen.state = 'published'
"""


def _lexical_authority(config: OpsConfig, pin: VerifiedPublicationPin) -> tuple[str, str, tuple[str, ...]]:
    graph = resolve_ops_graph(config, pin.graph_id)
    require(local_graph_binding(graph).repository_identity == pin.repository_identity,
            "mixed_store_destination:lexical_route")
    parameters = lexical_connection_parameters(config, graph, read_only=True)
    with lexical_connection_scope(parameters, read_only=True) as connection:
        row = execute_fetchone(
            connection, _LEXICAL_AUTHORITY_SQL,
            (pin.repository_identity, f"graph:{pin.graph_id}", pin.run_id, pin.publication_bundle_id,
             pin.snapshot_manifest_id, pin.extraction_receipt_id, pin.graph_candidate_id),
            operation="read_mixed_fts_authority",
        )
        connection.rollback()
    require(row is not None, "mixed_store_destination:lexical_authority")
    assert row is not None
    generation, policy, bindings = row
    require(type(generation) is str and generation.startswith("lexgen1:")
            and policy == build_lexical_generation_policy(graph).policy_digest
            and type(bindings) is list and bool(bindings)
            and all(type(binding) is str and binding in pin.admitted_public_bindings for binding in bindings),
            "mixed_store_destination:lexical_generation")
    return generation, policy, tuple(bindings)


def resolve_mixed_store_destination(
    arm: str,
    case_generation: int,
    pin: VerifiedPublicationPin,
    *,
    projection: CapturedTextProjection | None = None,
    expected_projection_sha256: str | None = None,
    lexical_config: OpsConfig | None = None,
) -> MixedStoreDestination:
    """Resolve a store arm against its pinned graph and current publication.

    The caller keeps the same independently established pin across the
    before/after execution checks. A reference arm also binds its actual
    projection bytes. Native materialization remains a distinct authority.
    """
    require(type(pin) is VerifiedPublicationPin and pin.is_factory_issued(),
            "mixed_store_destination:unverified_publication")
    require(pin.graph_id == MIXED_V1_GRAPH_ID, "mixed_store_destination:graph")
    route, separator, backend = arm.partition(":")
    require(bool(separator) and arm in W3_DEFAULT_ARMS and backend == pin.backend,
            "mixed_store_destination:backend")
    require(type(case_generation) is int and case_generation in (1, 2) and case_generation == pin.generation,
            "mixed_store_destination:generation")
    pin.revalidate_current()
    graph = expected_publication_pin(pin)
    accepted = AcceptedPublicationReference(
        graph_id=pin.graph_id, repository_id=pin.repository_identity, backend=pin.backend,
        run_id=pin.run_id, publication_bundle_id=pin.publication_bundle_id,
        job_id=str(pin.receipt.attempt.job_id), attempt=pin.receipt.attempt.attempt,
        accepted_generation=pin.generation, snapshot_manifest_id=pin.snapshot_manifest_id,
        extraction_receipt_id=pin.extraction_receipt_id, trusted_caller=True,
    ).validate()
    reference_arm = route == "captured_projection_reference"
    require((projection is not None) == reference_arm, "mixed_store_destination:projection_presence")
    require((expected_projection_sha256 is not None) == reference_arm,
            "mixed_store_destination:projection_anchor_presence")
    require((lexical_config is not None) == (route == "postgres_native_fts"),
            "mixed_store_destination:lexical_configuration")
    lexical = _lexical_authority(lexical_config, pin) if lexical_config is not None else None
    projection_sha256 = None
    if projection is not None:
        require(type(projection) is CapturedTextProjection and projection.accepted_reference == accepted
                and projection.reference_version == PROJECTION_REFERENCE_VERSION
                and projection.policy.policy_digest() == pin.policy_digest
                and projection.publication_bundle_id == pin.publication_bundle_id
                and projection.snapshot_manifest_id == pin.snapshot_manifest_id
                and projection.extraction_receipt_id == pin.extraction_receipt_id
                and projection.candidate_id == pin.graph_candidate_id
                and projection.policy_digest == pin.policy_digest, "mixed_store_destination:projection_identity")
        digest_value(projection.projection_digest, "mixed_store_destination_projection")
        projection_sha256 = digest_bytes(canonical_bytes(projection.to_dict()))
        require(projection_sha256 == digest_value(expected_projection_sha256, "mixed_store_destination_projection_anchor"),
                "mixed_store_destination:projection_anchor")
    return MixedStoreDestination(
        digest_bytes(canonical_bytes({
            "schema": "cloe-mixed-store-destination-v1",
            "arm": arm, "publication": pin.to_dict(), "projection_sha256": projection_sha256,
            "lexical_authority": lexical,
        })),
        graph,
        accepted,
        lexical[0] if lexical is not None else None,
    )
