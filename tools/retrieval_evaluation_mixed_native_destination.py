"""Resolve the mixed-v1 native destination against the current accepted publication."""

from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from common_lore_index.retrieval.publication_binding import ProjectionInputs, check_correspondence
from retrieval_evaluation_mixed_policy import MIXED_V1_GRAPH_ID
from retrieval_evaluation_views import MaterializedNativeView, verify_native_materialization_witness
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_supplement_primitives import require


def resolve_mixed_native_destination(
    generation: int,
    pin: VerifiedPublicationPin,
    view: MaterializedNativeView,
    *,
    inputs: ProjectionInputs,
    policy: BodyProjectionPolicy,
    selected_aliases: tuple[str, ...],
) -> str:
    """Revalidate the accepted publication and mapped native files for one slot."""
    require(type(pin) is VerifiedPublicationPin and pin.is_factory_issued(),
            "mixed_native_destination:unverified_publication")
    require(pin.graph_id == MIXED_V1_GRAPH_ID and pin.backend == "postgresql",
            "mixed_native_destination:graph")
    require(type(generation) is int and generation in (1, 2) and generation == pin.generation,
            "mixed_native_destination:generation")
    pin.revalidate_current()
    accepted = check_correspondence(inputs)
    require(
        (accepted.graph_id, accepted.repository_id, accepted.backend, str(accepted.run_id), accepted.accepted_generation)
        == (pin.graph_id, pin.repository_identity, pin.backend, str(pin.run_id), pin.generation)
        and inputs.receipt == pin.receipt,
        "mixed_native_destination:publication",
    )
    witness, _, _ = verify_native_materialization_witness(
        view, manifest=inputs.manifest, bundle=inputs.bundle, store=inputs.store,
        policy=policy, selected_aliases=selected_aliases,
    )
    return witness.witness_digest
