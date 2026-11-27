"""Generated mixed-v1 destination assertions kept outside shared readback."""

from dataclasses import replace
from pathlib import Path

import pytest

from common_lore_index.retrieval.projection_build import CapturedTextProjection
from common_lore_index_test_support.retrieval_evaluation_publication import PublishedCorpusState
from retrieval_evaluation_fts import execute_postgres_native_fts_task
from retrieval_evaluation_mixed_request import MixedExecutionRequest
from retrieval_evaluation_mixed_schedule import ScheduledMixedRequest
from retrieval_evaluation_mixed_store_destination import MixedStoreDestination, resolve_mixed_store_destination
from retrieval_evaluation_repetitions import TaskOutcome
from retrieval_evaluation_views import MaterializedNativeView, verify_native_materialization_witness
from retrieval_semantic_provenance import VerifiedPublicationPin


def prove_mixed_store_refusals(
    arm: str, reference_arm: str, pin: VerifiedPublicationPin,
    projection: CapturedTextProjection, expected_projection_sha256: str,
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
            expected_projection_sha256=expected_projection_sha256,
        )
    changed = replace(projection, aggregate_input_bytes_read=projection.aggregate_input_bytes_read + 1)
    with pytest.raises(ValueError, match="mixed_store_destination:projection_anchor"):
        resolve_mixed_store_destination(
            reference_arm, 1, pin, projection=changed, expected_projection_sha256=expected_projection_sha256,
        )


def execute_bound_fts(
    request: MixedExecutionRequest, *, home: Path, destination: MixedStoreDestination,
) -> TaskOutcome:
    outcome = execute_postgres_native_fts_task(request, home, expected_publication=destination.accepted_reference)
    assert destination.lexical_generation_id is not None
    assert outcome[1].provenance["lexical_generation_id"] == destination.lexical_generation_id
    return outcome


def native_fixture_destination(
    entry: ScheduledMixedRequest, view: MaterializedNativeView, published: PublishedCorpusState,
    pin: VerifiedPublicationPin, aliases: tuple[str, ...],
) -> str:
    assert entry.generation == pin.generation
    pin.revalidate_current()
    observed, _, _ = verify_native_materialization_witness(
        view, manifest=published.manifest, bundle=published.bundle, store=published.store,
        policy=published.policy, selected_aliases=aliases,
    )
    assert observed.publication_bundle_id == pin.publication_bundle_id
    return observed.witness_digest
