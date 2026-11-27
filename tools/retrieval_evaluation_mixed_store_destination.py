"""Resolve a mixed-v1 store destination from independently verified publication evidence."""

from dataclasses import dataclass

from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin
from common_lore_index.retrieval.projection_build import CapturedTextProjection
from common_lore_index.retrieval.publication_binding import AcceptedPublicationReference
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


def resolve_mixed_store_destination(
    arm: str,
    case_generation: int,
    pin: VerifiedPublicationPin,
    *,
    projection: CapturedTextProjection | None = None,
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
    projection_sha256 = None
    if projection is not None:
        require(type(projection) is CapturedTextProjection and projection.accepted_reference == accepted
                and projection.publication_bundle_id == pin.publication_bundle_id
                and projection.snapshot_manifest_id == pin.snapshot_manifest_id
                and projection.extraction_receipt_id == pin.extraction_receipt_id
                and projection.candidate_id == pin.graph_candidate_id
                and projection.policy_digest == pin.policy_digest, "mixed_store_destination:projection_identity")
        digest_value(projection.projection_digest, "mixed_store_destination_projection")
        projection_sha256 = digest_bytes(canonical_bytes(projection.to_dict()))
    return MixedStoreDestination(
        digest_bytes(canonical_bytes({
            "schema": "cloe-mixed-store-destination-v1",
            "arm": arm, "publication": pin.to_dict(), "projection_sha256": projection_sha256,
        })),
        graph,
        accepted,
    )
