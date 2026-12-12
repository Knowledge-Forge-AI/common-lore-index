"""Public-text study entries derived from exact sealed descriptors."""

from common_lore_index.storage.semantic_candidates import digest_json
from retrieval_public_text_descriptors import PublicTextPreparation
from retrieval_public_text_request import ARM_PTX
from retrieval_public_text_response import ArmSeal
from retrieval_public_text_study_queries import StudyEntry
from retrieval_public_text_study_schema import StudySchemaRefusal
from retrieval_semantic_generator_kernel import SemanticMode
from retrieval_semantic_provenance import VerifiedPublicationPin


def v2_entries(seal: ArmSeal, preparation: PublicTextPreparation, pin: VerifiedPublicationPin) -> tuple[StudyEntry, ...]:
    """v2 entries equal the sealed descriptors one-to-one in preparation order, bound to the pin."""
    if not (type(seal) is ArmSeal and seal.arm == ARM_PTX and seal.capability in ("complete", "token_partial")
            and type(preparation) is PublicTextPreparation
            and preparation.publication_identity == str(digest_json(pin.to_dict()))):
        raise StudySchemaRefusal("study_entry_mismatch")
    sealed = [record for record in seal.records if record.mode is SemanticMode.DOCUMENT]
    if not sealed or [r.source_identity for r in sealed] != [doc.identity for doc in preparation.documents]:
        raise StudySchemaRefusal("study_entry_mismatch")
    snapshots = pin.snapshot_by_binding()
    entries = []
    for record, document in zip(sealed, preparation.documents, strict=True):
        d = document.descriptor
        if snapshots.get(d["source_binding_id"], (0, None))[1] != d["snapshot_id"]:
            raise StudySchemaRefusal("study_entry_mismatch")
        entries.append(StudyEntry(d["canonical_key"], d["source_binding_id"], d["snapshot_id"], d["input_digest"],
                                  document.identity, record.truncated, record.vector))
    return tuple(entries)
