"""Stage only the retained objects named by a generated accepted publication."""

from hashlib import sha256

from common_lore_index.artifacts import ArtifactReference, FileSystemArtifactStore
from common_lore_index.retrieval.publication_binding import DEFAULT_MAX_BUNDLE_BYTES
from common_lore_index_test_support.retrieval_evaluation_publication import PublishedCorpusState
from retrieval_body_study_files import publish_member, read_member
from retrieval_supplement_primitives import strict_json
from retrieval_w5_matched_inputs import require_match


def stage_generated_retained_publication(publication, publication_root):
    """Copy the verified portable closure to the exact read-only guest backing."""
    require_match(type(publication) is PublishedCorpusState and publication.backend in ("sqlite", "postgresql"),
                  "w5_generated_publication_type")
    require_match(publication_root.resolve(strict=True) == publication_root and publication_root.is_dir(),
                  "w5_generated_publication_root")
    source = publication.attempt_root
    require_match(source.resolve(strict=True) == source and not publication_root.is_relative_to(source),
                  "w5_generated_publication_source")
    token = sha256(f"{publication.receipt.attempt.job_id}\0{publication.receipt.attempt.attempt}".encode()).hexdigest()
    require_match(source.name == token, "w5_generated_publication_attempt")
    raw = read_member(source, "portable-result.json", max_bytes=65536)
    result = strict_json(raw, maximum_bytes=65536)
    records = {
        "manifest": publication.manifest_reference, "bundle": publication.bundle_reference,
        "receipt": publication.receipt_reference,
    }
    require_match(type(result) is dict and result.get("manifest_id") == publication.manifest.manifest_id,
                  "w5_generated_publication_result")
    require_match(all(ArtifactReference.from_mapping(result[name]).semantic_mapping() == reference.semantic_mapping()
                      for name, reference in records.items()), "w5_generated_publication_result_refs")
    references = [*records.values(), *(entry.reference for entry in publication.manifest.entries)]
    unique = {reference.content_digest: reference for reference in references}
    require_match(sum(reference.size_bytes for reference in unique.values()) <= DEFAULT_MAX_BUNDLE_BYTES,
                  "w5_generated_publication_byte_bound")

    backend = "sqlite" if publication.backend == "sqlite" else "postgres"
    destination = publication_root / f"{backend}-attempts" / token
    destination.parent.mkdir(mode=0o700, exist_ok=True)
    require_match(destination.parent.resolve(strict=True) == destination.parent,
                  "w5_generated_publication_destination")
    destination.mkdir(mode=0o700)
    retained = FileSystemArtifactStore(destination / "objects")
    for reference in unique.values():
        reference = reference.with_store_version(None)
        bound = max(1, reference.size_bytes)
        content = publication.store.read(reference, max_bytes=bound)
        staged = retained.put(content, content_digest=reference.content_digest, media_type=reference.media_type,
                              record_format=reference.record_format, privacy=reference.privacy, max_bytes=bound)
        require_match(staged.semantic_mapping() == reference.semantic_mapping(), "w5_generated_publication_copied_object")
    publish_member(destination, "portable-result.json", raw)
    return sha256(raw).hexdigest()
