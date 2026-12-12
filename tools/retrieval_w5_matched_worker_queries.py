"""Bind the scheduled W5 fusion queries to an admitted worker response."""

from collections.abc import Callable

from common_lore_index.storage.semantic_candidates import digest_json
from retrieval_public_text_contracts import PublicTextDescriptor
from retrieval_public_text_descriptors import PublicTextDocument, PublicTextPreparation
from retrieval_public_text_excerpt import model_text_input_digest
from retrieval_public_text_response import check_embedding, check_generation_cost
from retrieval_semantic_generator_kernel import SemanticMode, SemanticText
from retrieval_semantic_generator_kernel_contracts import SemanticGeneration
from retrieval_semantic_generator_output_receipt import VerifiedWorkerResponse, _response_identity
from retrieval_w5_matched_attempt import SlotPlan
from retrieval_w5_matched_design import Arm, Slot
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_publications import MatchedPublications, refusal_for


def matched_worker_queries(publications: MatchedPublications) -> tuple[SemanticText, ...]:
    """Return the grade-blind query census in frozen schedule order."""
    require_match(type(publications) is MatchedPublications and publications.is_factory_issued(),
                  "worker_query_publications")
    inputs = publications.inputs
    return tuple(
        SemanticText(f"query:matched-{slot.ordinal:02}", task.clue, SemanticMode.QUERY)
        for slot in inputs.slots if slot.arm is Arm.FUSION
        and refusal_for(task := inputs.tasks[slot.ordinal - 1], slot.arm) is None
    )


def bind_matched_query_vectors(
    publications: MatchedPublications, response: VerifiedWorkerResponse, *, request_sha256: str,
    controller_admission_sha256: str,
) -> Callable[[SlotPlan], tuple[float, ...] | None]:
    """Read vectors only from this response and only for the admitted active plan."""
    expected = matched_worker_queries(publications)
    require_match(
        type(response) is VerifiedWorkerResponse and response._sealed_identity == _response_identity(response)
        and response.status == "completed" and response.request_sha256 == request_sha256
        and response.controller_admission_sha256 == controller_admission_sha256
        and response.publication_identity == digest_json(publications.postgres.to_dict()),
        "worker_query_response_binding",
    )
    publications.revalidate(Arm.FUSION)
    generation = response.generation
    require_match(
        generation is not None and len(response.request_records) == len(generation.embeddings),
        "worker_query_response_count",
    )
    assert generation is not None
    queries = tuple(
        (record, embedding)
        for record, embedding in zip(response.request_records, generation.embeddings, strict=True)
        if record.mode is SemanticMode.QUERY
    )
    require_match(
        response.query_count == len(expected) and tuple(record for record, _ in queries) == expected,
        "worker_query_census",
    )
    vectors = {}
    for record, embedding in queries:
        vector = check_embedding(record, embedding)
        vectors[record.record_id] = None if embedding.truncated else vector

    def read(plan: SlotPlan) -> tuple[float, ...] | None:
        require_match(
            type(plan) is SlotPlan and type(plan.slot) is Slot and plan.slot.arm is Arm.FUSION
            and plan.slot in publications.inputs.slots,
            "worker_query_slot",
        )
        task = publications.inputs.tasks[plan.slot.ordinal - 1]
        record_id = f"query:matched-{plan.slot.ordinal:02}"
        require_match(
            plan.task is task and plan.refusal_code is None and plan.lexical_request is None
            and record_id in vectors
            and tuple(publications.binding_ids[alias] for alias in task.bindings) == plan.selected_binding_ids,
            "worker_query_slot",
        )
        publications.revalidate(Arm.FUSION)
        return vectors[record_id]

    return read


def matched_document_records(preparation: PublicTextPreparation) -> tuple[SemanticText, ...]:
    require_match(type(preparation.documents) is tuple, "matched_exact_document_input")
    records = []
    for document in preparation.documents:
        require_match(
            type(document) is PublicTextDocument and type(document.descriptor) is PublicTextDescriptor
            and type(document.model_text) is str,
            "matched_exact_document_input",
        )
        text = document.model_text
        try:
            observed_digest = model_text_input_digest(text)
        except UnicodeEncodeError:
            raise ValueError("matched_input:matched_exact_document_input") from None
        require_match(observed_digest == document.descriptor["input_digest"], "matched_exact_document_input")
        records.append(SemanticText(f"document:{document.identity}", text, SemanticMode.DOCUMENT))
    return tuple(records)


def verify_matched_worker_generation(
    publications: MatchedPublications, preparation: PublicTextPreparation, response: VerifiedWorkerResponse, *,
    request_sha256: str, controller_admission_sha256: str,
) -> tuple[SemanticGeneration, tuple[tuple[float, ...], ...], Callable[[SlotPlan], tuple[float, ...] | None]]:
    """Authenticate the complete ordered worker exchange."""
    read_vector = bind_matched_query_vectors(
        publications, response, request_sha256=request_sha256, controller_admission_sha256=controller_admission_sha256,
    )
    require_match(
        type(preparation) is PublicTextPreparation and preparation.publication_identity == response.publication_identity,
        "matched_exact_preparation",
    )
    documents = matched_document_records(preparation)
    require_match(digest_json(preparation.comparable_state()) == response.representation_report_identity,
                  "matched_exact_preparation")
    docs = preparation.documents
    expected = (*documents, *matched_worker_queries(publications))
    require_match(0 < len(docs) <= 80 and response.document_count == len(docs) and response.request_records == expected,
                  "matched_exact_record_census")
    generation = response.generation
    assert generation is not None
    vectors = tuple(check_embedding(record, observed)
                    for record, observed in zip(expected, generation.embeddings, strict=True))
    check_generation_cost(generation.cost, expected, generation.embeddings,
                          status=generation.status, partial=generation.partial)
    return generation, vectors, read_vector
