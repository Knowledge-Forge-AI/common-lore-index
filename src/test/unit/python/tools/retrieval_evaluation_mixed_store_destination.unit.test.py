"""Exercise mixed-v1 destination revalidation without granting a production route."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from common_lore_index_test_support.w5_semantic_support import make_w5_readback_adapter, make_w5_verified_pin
from retrieval_evaluation_mixed_policy import MIXED_V1_GRAPH_ID
from retrieval_evaluation_mixed_store_destination import resolve_mixed_store_destination
from retrieval_semantic_provenance import AcceptedStoreReadback

ARM = "current_graph_baseline:sqlite"


@pytest.mark.parametrize("substitute,error", (
    (lambda live: replace(live, graph_id="other-graph"), "readback_graph_id_mismatch"),
    (lambda live: replace(live, repository_identity="repo1:other"), "readback_repository_identity_mismatch"),
    (lambda live: replace(live, backend="postgresql"), "readback_backend_mismatch"),
))
def test_mixed_destination_refuses_same_run_route_substitution(
    substitute: Callable[[AcceptedStoreReadback], AcceptedStoreReadback], error: str,
) -> None:
    live = make_w5_readback_adapter(graph_id=MIXED_V1_GRAPH_ID)
    pin = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    assert resolve_mixed_store_destination(ARM, 1, pin).accepted_reference.run_id == 1
    live.current = substitute(live.current)
    with pytest.raises(ValueError, match=error):
        resolve_mixed_store_destination(ARM, 1, pin)


def test_mixed_destination_refuses_publication_advance() -> None:
    live = make_w5_readback_adapter(graph_id=MIXED_V1_GRAPH_ID)
    pin = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    original = resolve_mixed_store_destination(ARM, 1, pin)
    live.advance()
    with pytest.raises(ValueError, match="stale_publication_receipt"):
        resolve_mixed_store_destination(ARM, 1, pin)
    fresh = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    assert resolve_mixed_store_destination(ARM, 2, fresh).sha256 != original.sha256


def test_mixed_destination_refuses_unissued_or_foreign_pin() -> None:
    foreign = make_w5_verified_pin()
    with pytest.raises(ValueError, match="mixed_store_destination:graph"):
        resolve_mixed_store_destination(ARM, 1, foreign)
    with pytest.raises(ValueError, match="mixed_store_destination:unverified_publication"):
        resolve_mixed_store_destination(ARM, 1, replace(foreign, graph_id=MIXED_V1_GRAPH_ID))


def test_mixed_destination_fts_requires_separate_lexical_state() -> None:
    live = make_w5_readback_adapter(graph_id=MIXED_V1_GRAPH_ID, backend="postgresql")
    pin = make_w5_verified_pin(graph_id=MIXED_V1_GRAPH_ID, readback_adapter=live)
    with pytest.raises(ValueError, match="mixed_store_destination:lexical_configuration"):
        resolve_mixed_store_destination("postgres_native_fts:postgresql", 1, pin)
