"""Generated mixed-v1 destination assertions kept outside shared readback."""

from dataclasses import replace

import pytest

from common_lore_index.retrieval.projection_build import CapturedTextProjection
from retrieval_evaluation_mixed_store_destination import resolve_mixed_store_destination
from retrieval_semantic_provenance import VerifiedPublicationPin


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
