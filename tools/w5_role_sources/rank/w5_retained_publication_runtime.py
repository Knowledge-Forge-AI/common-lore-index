"""Bind the study's retained portable artifacts to the current accepted stores."""

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

from common_lore_index.artifacts import ArtifactReference, FileSystemArtifactStore, PortableSnapshotManifest
from common_lore_index.artifacts.bundle import PublicationBundle
from common_lore_index.artifacts.receipt import ExtractionReceipt
from common_lore_index.ops.config_local import LocalSqliteConfig, local_graph_binding, sqlite_graph_database_path
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_publication import lexical_connection_parameters
from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from common_lore_index.retrieval.publication_binding import (
    DEFAULT_MAX_BUNDLE_BYTES, AcceptedPublicationReference, ProjectionInputs,
)
from common_lore_index.storage.lexical_driver import execute_fetchone, lexical_connection_scope
from common_lore_index.storage.publication import RunPublicationReceipt, publication_receipt_from_mapping
from common_lore_index.storage.sqlite_local.connection import read_transaction
from common_lore_index.storage.sqlite_local.schema import accepted_identity
from retrieval_body_study_files import read_member
from retrieval_semantic_provenance import AcceptedStoreReadback, verify_publication_provenance_from_adapter
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_authority import PostgresAuthority, SplitRuntimeAuthority
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_observer import CatalogObserver, bind_grade_publication, config_bytes
from retrieval_w5_publication_readback import read_postgres_matched_accepted_publication
from w5_rank_existing_study_role_read import read_rank_text_from_study_role
from w5_rank_public_text_readback import postgres_text_query


PUBLICATION_IDENTITY_MAX_BYTES = 64 * 1024
RANK_TEXT_READBACK_MAX_BYTES = 4 * 1024**2


@dataclass(frozen=True, slots=True)
class PublicationRecipe:
    sqlite_graph: str
    postgres_graph: str
    sqlite_result_sha256: str
    postgres_result_sha256: str

    def verify(self, expected_sha256: str) -> None:
        require_match(sha256(canonical_bytes(asdict(self))).hexdigest() == digest_value(expected_sha256),
                      "w5_publication_recipe")


def sqlite_accepted(config: LocalSqliteConfig, graph_id: str, publication_root: Path):
    graph, = (item for item in config.graphs if item.id == graph_id)
    database = sqlite_graph_database_path(config, graph)
    require_match(database.is_relative_to(publication_root) and database.resolve(strict=True) == database,
                  "w5_sqlite_publication_database")
    binding = local_graph_binding(graph)
    fields = tuple(field for field in RunPublicationReceipt.field_names()
                   if field not in {"portable_singleton_fencing_epoch", "portable_graph_lease_fencing_epoch"})
    with read_transaction(database, binding) as connection:
        accepted = accepted_identity(connection)
        if accepted is None:
            raise ValueError("w5_sqlite_accepted_publication")
        selected = connection.execute(f"SELECT {', '.join(fields)} FROM runs WHERE id = ? AND status = 'complete'",
                                      (accepted.run_id,)).fetchone()
        if selected is None:
            raise ValueError("w5_sqlite_accepted_publication")
        row = dict(zip(fields, selected, strict=True))
    row.update(portable_singleton_fencing_epoch=0, portable_graph_lease_fencing_epoch=0)
    receipt = publication_receipt_from_mapping(row)
    if receipt is None or receipt.portable is None:
        raise ValueError("w5_sqlite_portable_receipt")
    portable = receipt.portable
    reference = AcceptedPublicationReference(
        graph_id=graph_id, repository_id=binding.repository_identity, backend="sqlite", run_id=int(accepted.run_id),
        publication_bundle_id=portable.publication_bundle_id, job_id=str(receipt.attempt.job_id),
        attempt=int(receipt.attempt.attempt), accepted_generation=int(accepted.generation),
        snapshot_manifest_id=portable.snapshot_manifest_id, extraction_receipt_id=portable.extraction_receipt_id,
        trusted_caller=True,
    ).validate()
    return reference, receipt, {
        "run_id": reference.run_id, "generation": reference.accepted_generation, "job_id": reference.job_id,
        "attempt": reference.attempt, "publication_bundle_id": reference.publication_bundle_id,
        "snapshot_manifest_id": portable.snapshot_manifest_id, "extraction_receipt_id": portable.extraction_receipt_id,
        "graph_candidate_id": portable.candidate_id, "snapshot_vector": portable.snapshot_vector,
        **{field: str(value) for field, value in zip(receipt.generations.field_names(),
                                                   receipt.generations.values(), strict=True)},
    }


def retained_inputs(
    root: Path, spool: Path, accepted: AcceptedPublicationReference,
    receipt: RunPublicationReceipt, result_sha256: str,
) -> ProjectionInputs:
    require_match(root.resolve(strict=True) == root and spool.resolve(strict=True) == spool
                  and root != spool and root not in spool.parents and spool not in root.parents, "w5_publication_spool")
    token = sha256(f"{receipt.attempt.job_id}\0{receipt.attempt.attempt}".encode()).hexdigest()
    attempt = root / token
    require_match(attempt.resolve(strict=True) == attempt, "w5_publication_attempt_path")
    raw = read_member(attempt, "portable-result.json", max_bytes=65536,
                      expected_sha256="sha256:" + digest_value(result_sha256))
    payload = strict_json(raw, maximum_bytes=65536)
    require_match(type(payload) is dict and payload.get("manifest_id") == accepted.snapshot_manifest_id,
                  "w5_publication_manifest")
    manifest_ref, bundle_ref, extraction_ref = (
        ArtifactReference.from_mapping(payload[name]).with_store_version(None) for name in ("manifest", "bundle", "receipt")
    )
    require_match(0 < bundle_ref.size_bytes <= DEFAULT_MAX_BUNDLE_BYTES, "w5_publication_artifact_size")
    objects = attempt / "objects"
    require_match(objects.resolve(strict=True) == objects, "w5_publication_object_store")
    store = FileSystemArtifactStore(objects)
    manifest = PortableSnapshotManifest.from_bytes(store.read(manifest_ref, max_bytes=manifest_ref.size_bytes))
    bundle = PublicationBundle.from_bytes(store.read(bundle_ref, max_bytes=bundle_ref.size_bytes))
    extraction = ExtractionReceipt.from_bytes(store.read(extraction_ref, max_bytes=extraction_ref.size_bytes))
    return ProjectionInputs(accepted, receipt, manifest, bundle, store,
                            manifest_reference=manifest_ref, bundle_reference=bundle_ref, receipt_reference=extraction_ref,
                            extraction_receipt=extraction, spool_dir=spool)


def bind_retained_sqlite(
    recipe: PublicationRecipe, *, approved_recipe_sha256: str, config: LocalSqliteConfig,
    publication_root: Path, spool: Path, policy: BodyProjectionPolicy,
):
    recipe.verify(approved_recipe_sha256)
    def readback():
        accepted, receipt, mapping = sqlite_accepted(config, recipe.sqlite_graph, publication_root)
        inputs = retained_inputs(publication_root / "sqlite-attempts", spool, accepted, receipt, recipe.sqlite_result_sha256)
        return AcceptedStoreReadback(recipe.sqlite_graph, str(accepted.repository_id), "sqlite", mapping, receipt, inputs)

    pin = verify_publication_provenance_from_adapter(readback, policy=policy)
    snapshot = readback()
    pin.revalidate_current()
    require_match(snapshot.receipt == pin.receipt and snapshot.projection_inputs is not None, "w5_sqlite_publication_drift")
    return pin, snapshot.projection_inputs


@dataclass(frozen=True, slots=True)
class RankPublicationObserver:
    authority: PostgresAuthority
    generated_text_study_owner: str | None = None

    def read_publication(self, config, graph, query):
        return self._read_payload(config, graph, query, PUBLICATION_IDENTITY_MAX_BYTES)

    def read_rank_text(self, config, graph, query):
        study_owner = self.generated_text_study_owner
        if study_owner is None:
            return self._read_payload(config, graph, _bounded_rank_text(query), RANK_TEXT_READBACK_MAX_BYTES)
        require_match(config_bytes(config) == "sha256:" + self.authority.configuration_sha256,
                      "w5_rank_publication_config")
        params = lexical_connection_parameters(config, graph, read_only=True)
        require_match(params.user == self.authority.login, "w5_rank_publication_login")
        repository = str(local_graph_binding(graph).repository_identity)
        require_match(query == postgres_text_query(repository), "w5_rank_text_role_query")
        bounded = _bounded_rank_text(query)
        with lexical_connection_scope(params, read_only=True) as connection:
            row = read_rank_text_from_study_role(
                connection, rank_login=params.user, study_owner=study_owner,
                query=bounded, approved_query=_bounded_rank_text(postgres_text_query(repository)),
            )
        require_match(config_bytes(config) == "sha256:" + self.authority.configuration_sha256
                      and row is not None and len(row) == 1 and type(row[0]) is str,
                      "w5_rank_publication_readback")
        return strict_json(row[0].encode(), maximum_bytes=RANK_TEXT_READBACK_MAX_BYTES)

    def _read_payload(self, config, graph, query, maximum):
        require_match(config_bytes(config) == "sha256:" + self.authority.configuration_sha256, "w5_rank_publication_config")
        params = lexical_connection_parameters(config, graph, read_only=True)
        require_match(params.user == self.authority.login, "w5_rank_publication_login")
        with lexical_connection_scope(params, read_only=True) as connection:
            current = execute_fetchone(connection, "SELECT current_user = %s AND session_user = %s",
                                       (params.user, params.user), operation="w5_rank_publication_authority")
            require_match(current == (True,), "w5_rank_publication_login")
            row = execute_fetchone(connection, query, operation="read_matched_rank_publication")
            connection.rollback()
        require_match(config_bytes(config) == "sha256:" + self.authority.configuration_sha256
                      and row is not None and len(row) == 1 and type(row[0]) is str, "w5_rank_publication_readback")
        assert row is not None
        return strict_json(row[0].encode(), maximum_bytes=maximum)



def _bounded_rank_text(query: str) -> str:
    # Apply the ceiling before the value can cross the connection.
    return f"""SELECT CASE WHEN octet_length(payload) <= {RANK_TEXT_READBACK_MAX_BYTES}
                           THEN payload END
                  FROM ({query.strip().removesuffix(";")}) AS accepted_text(payload)"""


def bind_retained_postgres(
    recipe: PublicationRecipe, *, approved_recipe_sha256: str, config: OpsConfig,
    publication_root: Path, spool: Path, policy: BodyProjectionPolicy, authority: SplitRuntimeAuthority, catalog,
    grade: bool,
):
    recipe.verify(approved_recipe_sha256)
    observer = (CatalogObserver(authority.grade.login, catalog.names, authority.rank.login,
                                authority.grade.configuration_sha256) if grade else RankPublicationObserver(authority.rank))

    def readback():
        accepted, receipt, mapping = read_postgres_matched_accepted_publication(config, recipe.postgres_graph,
                                                                                observer=observer)
        inputs = retained_inputs(publication_root / "postgres-attempts", spool, accepted, receipt,
                                recipe.postgres_result_sha256)
        return AcceptedStoreReadback(recipe.postgres_graph, str(accepted.repository_id), "postgresql", mapping, receipt, inputs)

    if grade:
        initial = readback()
        assert initial.projection_inputs is not None
        pin = bind_grade_publication(config, recipe.postgres_graph, names=catalog.names, authority=authority,
                                     policy=policy, projection_inputs=initial.projection_inputs)
        return pin, initial.projection_inputs
    pin = verify_publication_provenance_from_adapter(readback, policy=policy)
    initial = readback()
    pin.revalidate_current()
    require_match(initial.receipt == pin.receipt and initial.projection_inputs is not None, "w5_postgres_publication_drift")
    return pin, initial.projection_inputs
