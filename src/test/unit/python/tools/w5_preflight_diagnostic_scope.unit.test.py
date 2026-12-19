"""W5REC-R13: both of P's stages build the same request bytes from one stage input (ADR 0244; spec 8.3, K.11).

P runs ``requests`` and ``measure`` in two one-use containers, so each stage builds its own private marker scope. The
scope id enters every descriptor identity, document record id and the representation report identity. On H4
(``11cb31e6``) each stage minted its own id, so P-measure's rebuilt R_D differed from P-requests' and the measure
stage refused (``w5_diagnostic_measurement_requests``). The guest now builds both scopes under the run's one
``privacy_scope_id`` from the controller's stage input. These tests build the scope twice from one input, prepare the
public text under each and encode the request with the real ``split_request_bytes`` formula.
"""

from dataclasses import replace
import secrets
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from common_lore_index.storage.semantic_candidates import digest_json
from common_lore_index_test_support.retrieval_evaluation_query_fixture import build_fixture_projection
from common_lore_index_test_support.w5_semantic_support import InMemoryStoreReadbackCell, make_w5_accepted_pub_mapping
from retrieval_public_text_contracts import (
    PRIVATE_MARKER_SCOPE_INVALID, PrivateMarkerScope, PublicTextRefusal, SpanRow, require_scope,
)
from retrieval_public_text_descriptors import PublicTextPreparation, prepare_public_text_generation
from retrieval_semantic_primitives import AcceptedEvidenceRecord, AcceptedNodeRecord
from retrieval_semantic_provenance import AcceptedStoreReadback, verify_publication_provenance_from_adapter
from retrieval_semantic_representation import validate_canonical_node_representations
from retrieval_w5_matched_publications import MatchedPublications
from retrieval_w5_matched_worker_queries import matched_document_records
import w5_preflight_diagnostic_guest as guest
from w5_preflight_diagnostic_inputs import encode_measurement_input, read_measurement_input
from w5_preflight_diagnostic_requests import split_request_bytes

KEY = "python.function:pkg.alpha:boundary_fn"
MARKER = "CANARY-PRIVATE-HOME-7731"
# ``split_request_bytes`` reads only ``publications.inputs.commitment.evaluation_sha256``.
PUBLICATIONS = cast(MatchedPublications, SimpleNamespace(
    inputs=SimpleNamespace(commitment=SimpleNamespace(evaluation_sha256="3" * 64))))


def _stage_input(scope_id: str) -> bytes:
    return encode_measurement_input(
        stage="requests", plan_sha256="1" * 64, attempt_ids={"document": "w5-diag-d", "query": "w5-diag-q"},
        artifact_profile_sha256="2" * 64,
        input_commitment={"cohort": "generated-cohort", "evaluation_sha256": "3" * 64, "frame_sha256": "4" * 64,
                          "cases_sha256": "5" * 64, "grading_sha256": "6" * 64},
        authority_sha256="7" * 64,
        publication={"recipe_sha256": "8" * 64, "sqlite_config_sha256": "9" * 64, "policy_sha256": "a" * 64,
                     "sqlite_route_sha256": "b" * 64},
        private_markers=[MARKER], privacy_scope_id=scope_id, request_sha256=None)


def _publication(tmp_path: Path) -> dict[str, Any]:
    """One admitted descriptor over a factory-issued pin (as ``retrieval_public_text_descriptors.unit.test.py``)."""
    inputs, policy = build_fixture_projection(spool_dir=tmp_path / "spool")
    receipt = inputs.receipt
    publication = make_w5_accepted_pub_mapping(receipt, run_id=1, generation=1)
    cell = InMemoryStoreReadbackCell(AcceptedStoreReadback("mixed-v1", "repo1:mixed-v1", "sqlite", publication,
                                                           receipt, inputs))
    pin = verify_publication_provenance_from_adapter(cell, policy=policy)
    core = min(policy.bindings)
    snapshot = dict((binding, item) for binding, _run, item in pin.snapshot_vector)[core]
    meta = {"binding_id": core, "snapshot_id": snapshot, "source_relative_path": "pkg/alpha.py"}
    node = AcceptedNodeRecord(KEY, "Function", "boundary_fn", 1, 1)
    evidence = AcceptedEvidenceRecord(KEY, "ev1:alpha80", 1, 1, "core/pkg/alpha.py", meta, "defined_by")
    rows = (SpanRow(KEY, "ev1:alpha80", 1, 1, "core/pkg/alpha.py", meta, "defined_by", 80, 81),)
    return {"publication_pin": pin, "readback_adapter": cell, "policy": policy,
            "read_representations": lambda: validate_canonical_node_representations(
                pin, accepted_nodes=(node,), accepted_evidence=(evidence,)),
            "read_v1_evidence": lambda: (evidence,), "read_span_rows": lambda: rows}


def _request(publication: dict[str, Any], scope: PrivateMarkerScope) -> tuple[PublicTextPreparation, bytes]:
    prepared = prepare_public_text_generation(scope=scope, **publication)
    assert len(prepared.documents) == 1 and prepared.privacy_scope_id == scope.scope_id
    raw = split_request_bytes(
        matched_document_records(prepared), attempt_id="w5-diag-d", plan_identity="sha256:" + "1" * 64,
        publications=PUBLICATIONS, publication_identity=prepared.publication_identity,
        report_identity=str(digest_json(prepared.comparable_state())), artifact_profile_identity="sha256:" + "2" * 64)
    return prepared, raw


def test_two_scopes_from_one_stage_input_give_the_same_request_bytes(tmp_path: Path) -> None:
    """Two independent constructions, as P-requests and P-measure make them, encode the same R_D bytes."""
    scope_id = "ptscope1:" + secrets.token_hex(32)
    raw_input = _stage_input(scope_id)
    first = guest.measurement_scope(read_measurement_input(raw_input))
    second = guest.measurement_scope(read_measurement_input(raw_input))
    assert first is not second
    reference = PrivateMarkerScope.create((MARKER,))
    for scope in (first, second):
        # ``replace`` re-ran ``__post_init__`` and kept the token, the markers and their private digest.
        assert require_scope(scope) is scope and scope.is_valid()
        assert scope.scope_id == scope_id and scope.markers == (MARKER,)
        assert scope.private_digest_matches(reference._digest)
        assert MARKER not in repr(scope)
    publication = _publication(tmp_path)
    (prepared_first, raw_first), (prepared_second, raw_second) = (_request(publication, first),
                                                                  _request(publication, second))
    assert prepared_first.comparable_state() == prepared_second.comparable_state()
    assert raw_first == raw_second
    assert scope_id.encode() not in raw_first and MARKER.encode() not in raw_first


def test_two_fresh_scopes_give_different_request_bytes(tmp_path: Path) -> None:
    """The H4 mechanism: a scope id minted per stage changes the descriptor identities and so the request bytes."""
    publication = _publication(tmp_path)
    _prepared, raw_first = _request(publication, PrivateMarkerScope.create((MARKER,)))
    _prepared, raw_second = _request(publication, PrivateMarkerScope.create((MARKER,)))
    assert raw_first != raw_second


def test_the_measurement_scope_refuses_an_id_that_is_not_a_scope_id() -> None:
    """``replace`` re-runs the scope's own ``__post_init__``, so the guest cannot build a scope with a bad id."""
    stage_input = read_measurement_input(_stage_input("ptscope1:" + "e" * 64))
    for wrong in ("ptscope1:" + "E" * 64, "e" * 64, ""):
        with pytest.raises(PublicTextRefusal) as refused:
            guest.measurement_scope(stage_input | {"privacy_scope_id": wrong})
        assert refused.value.code == PRIVATE_MARKER_SCOPE_INVALID
    with pytest.raises(PublicTextRefusal):
        replace(guest.measurement_scope(stage_input), _token=object())
