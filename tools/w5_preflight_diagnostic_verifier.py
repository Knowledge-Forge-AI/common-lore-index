"""Verifier child V_D or V_Q of the W5 preflight diagnostic (ADR 0244; recovery spec section 5.1).

One child per single-mode worker response. It reuses the unchanged parser ``parse_verified_worker_response``, then
``check_embedding`` per record and ``check_generation_cost``, exactly the checks the rank guest applies to its combined
response (``retrieval_w5_matched_worker_queries.verify_matched_worker_generation``). Each vector is checked and
discarded; the child returns only the ``w5_preflight_diagnostic_exchange`` record. V_D never receives R_Q, the query
response or any slot plan; V_Q never receives R_D, the document response, the preparation or any file map. The
container, response volume, removal and its report are R5b's.
"""

from collections.abc import Mapping

from retrieval_public_text_response import check_embedding, check_generation_cost
from retrieval_semantic_generator_kernel import SemanticMode
from retrieval_semantic_generator_output_parser import parse_verified_worker_response
from retrieval_supplement_primitives import digest_bytes
from retrieval_w5_matched_inputs import require_match
from w5_preflight_diagnostic_exchange import MODES, encode_verifier_output


def verify_split_response(
    *, mode: str, request_raw: bytes, members: Mapping[str, bytes], expected_request_sha256: str,
    expected_controller_admission_sha256: str, expected_artifact_profile_identity: str,
    expected_source_closure: Mapping[str, str],
) -> bytes:
    """Verify one complete single-mode response against its pins and return the bounded child output."""
    require_match(mode in MODES, "w5_diagnostic_verifier_mode")
    require_match(type(request_raw) is bytes and digest_bytes(request_raw) == expected_request_sha256,
                  "w5_diagnostic_verifier_request")
    response = parse_verified_worker_response(
        request_raw=request_raw, report_raw=members["report.json"], terminal_raw=members["terminal.json"],
        declaration_raw=members["declaration.json"], source_manifest_raw=members["source-manifest.json"],
        sources_archive_raw=members["sources.zip"],
        expected_controller_admission_sha256=expected_controller_admission_sha256,
        expected_source_closure=dict(expected_source_closure),
    )
    require_match(
        response.request_sha256 == expected_request_sha256 and response.status == "completed"
        and response.controller_admission_sha256 == expected_controller_admission_sha256
        and response.artifact_profile_identity == expected_artifact_profile_identity
        and response.generation is not None, "w5_diagnostic_verifier_response",
    )
    generation = response.generation
    assert generation is not None
    records = response.request_records
    expected_mode = SemanticMode(mode)
    require_match(bool(records) and all(SemanticMode(record.mode) is expected_mode for record in records)
                  and len(generation.embeddings) == len(records) == response.record_count
                  == (response.document_count if mode == "document" else response.query_count),
                  "w5_diagnostic_verifier_single_mode")
    for record, observed in zip(records, generation.embeddings, strict=True):
        check_embedding(record, observed)
    check_generation_cost(generation.cost, records, generation.embeddings,
                          status=generation.status, partial=generation.partial)
    return encode_verifier_output(
        mode=mode,
        identities={"request_sha256": response.request_sha256,
                    "controller_admission_sha256": response.controller_admission_sha256,
                    "input_identity": response.input_identity,
                    "representation_report_identity": response.representation_report_identity,
                    "publication_identity": response.publication_identity,
                    "artifact_profile_identity": response.artifact_profile_identity},
        records=[(item.record_id, mode, item.token_count_before_limit, item.truncated)
                 for item in generation.embeddings],
        partial=generation.partial, model_input_bytes=generation.cost.model_input_bytes,
    )
