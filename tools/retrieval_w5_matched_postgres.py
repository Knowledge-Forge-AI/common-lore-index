"""Owned PostgreSQL configuration and captured-text readbacks for matched W5."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from hashlib import sha256
import json
from typing import Any

from common_lore_index.ops.config_local import local_graph_binding
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_publication import lexical_connection_parameters, resolve_ops_graph
from common_lore_index.ops.lexical_service import _fresh_ops_config, _query_graph_lexical_generation
from common_lore_index.retrieval.lexical_envelopes import LexicalQueryRequest, resolve_lexical_query_scope
from common_lore_index.retrieval.lexical_policy import build_lexical_generation_policy
from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from common_lore_index.retrieval.query_contracts import QueryEnvelope
from common_lore_index.storage.lexical_driver import (
    DEFAULT_QUERY_STATEMENT_TIMEOUT_MS, LIMITED_LEXICAL_ROLES, LexicalStorageError,
    execute_fetchall, execute_fetchone, lexical_connection_scope, open_psycopg_lexical_connection,
)
from common_lore_index.storage.lexical_lifecycle import read_accepted_graph_publication
from common_lore_index.storage.lexical_query_sql import DEFAULT_MAX_OCCURRENCES_PER_FILE
from common_lore_index.storage.semantic_candidates import CandidatePublication
from retrieval_public_text_request import ARM_PTX
from retrieval_public_text_study_catalog import StudyCatalog
from retrieval_public_text_study_queries import (
    EXACT_STATUSES, StudyBatch, StudyQuery, build_exact_statement, build_import_body, candidate_payload, publication_snapshots,
)
from retrieval_public_text_study_schema import qualified
from retrieval_semantic_fusion import FileIdentityTuple
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_supplement_primitives import digest_json
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_observer import config_bytes as _config_bytes
from retrieval_w5_matched_observer import CatalogObserver, require_grade_publication_readback, verify_catalog_observer
from retrieval_w5_matched_publications import CaptureReadback, ProjectedFileWitness, full_policy_digest

_CAPTURE_SQL = """
SELECT g.lexical_generation_id, g.run_id, g.publication_bundle_id, g.snapshot_manifest_id,
       g.extraction_receipt_id, g.graph_candidate_id, g.snapshot_vector_json, g.policy_digest,
       g.binding_policy_digests_json, g.admitted_binding_ids_json, g.projected_document_count, g.state,
       d.binding_id, d.snapshot_id, d.source_relative_path, d.file_content_sha256,
       CASE WHEN octet_length(d.normalized_text) <= 4096 THEN d.normalized_text END,
       d.chunk_count, (SELECT count(*) FROM cloe_lexical.chunks c
                       WHERE (c.repository_id, c.lexical_generation_id, c.binding_id, c.source_relative_path)
                           = (d.repository_id, d.lexical_generation_id, d.binding_id, d.source_relative_path))
FROM cloe_lexical.authority a
JOIN cloe_lexical.generations g USING (repository_id, lexical_generation_id)
LEFT JOIN cloe_lexical.documents d USING (repository_id, lexical_generation_id)
WHERE a.repository_id = %s
ORDER BY d.binding_id, d.source_relative_path
LIMIT 25
"""


_MAX_MATCHED_DOCUMENTS = 80


@dataclass(frozen=True, slots=True)
class _OwnedExactRead:
    rows: tuple[tuple[dict[str, Any], ...], ...] = field(repr=False)
    vector_generation_id: str


def _catalog_batch(connection: Any, catalog: StudyCatalog, batch_id: str) -> tuple[Any, ...] | None:
    """Read the exact enrolled rows in the same snapshot as the query."""
    names = catalog.names
    return execute_fetchone(
        connection,
        f"""SELECT batch.input_identity, batch.seal_identity, batch.profile_identity, batch.batch_id,
                   batch.run_id, batch.publication_bundle_id, batch.snapshot_manifest_id, batch.row_count,
                   entries.row_count, entries.sha256
            FROM {qualified(names.batch_table)} batch
            CROSS JOIN LATERAL (
                SELECT count(*) AS row_count,
                       encode(sha256(convert_to(COALESCE(
                           json_agg(item.payload ORDER BY item.canonical_key COLLATE "C", item.source_binding_id COLLATE "C")::text,
                           '[]'), 'UTF8')), 'hex') AS sha256
                FROM (
                    SELECT e.canonical_key, e.source_binding_id,
                           json_build_array(e.canonical_key, e.source_binding_id, e.snapshot_id, e.input_digest,
                                            e.descriptor_identity, e.truncated, e.embedding::text) AS payload
                    FROM {qualified(names.entry_table)} e WHERE e.batch_id = batch.batch_id
                    ORDER BY e.canonical_key COLLATE "C", e.source_binding_id COLLATE "C"
                    LIMIT {_MAX_MATCHED_DOCUMENTS + 1}
                ) item
            ) entries
            WHERE batch.batch_id = %s""",
        (batch_id,), operation="read_matched_vector_generation",
    )


def _batch_generation(batch: tuple[Any, ...], pin: VerifiedPublicationPin) -> str:
    _, _, _, _, run, bundle, snapshot, expected, observed, _ = batch
    require_match(
        (run, bundle, snapshot) == (pin.run_id, pin.publication_bundle_id, pin.snapshot_manifest_id)
        and type(expected) is int and 1 <= expected <= _MAX_MATCHED_DOCUMENTS and observed == expected,
        "postgres_exact_batch_census",
    )
    return digest_json(batch)


@contextmanager
def _postgres_io() -> Iterator[None]:
    try:
        yield
    except LexicalStorageError as error:
        if error.code in {"lexical_permission_denied", "lexical_role_denied"}:
            raise ValueError("matched_input:postgres_role_refused") from None
        raise OSError("matched_input:postgres_operation_unavailable") from None


@dataclass(frozen=True, slots=True)
class MatchedPostgres:
    """Reuse one reviewed config snapshot for reads, guarding its source before and after use."""

    config: OpsConfig = field(repr=False)
    publication: VerifiedPublicationPin
    evaluator_policy: BodyProjectionPolicy
    read_vector_generation: Callable[[], str | None] | None = field(repr=False)
    config_digest: str
    study_catalog: StudyCatalog | None = field(default=None, repr=False)
    catalog_observer_role: str | None = field(default=None, repr=False)
    retired_rank_role: str | None = field(default=None, repr=False)
    _issued_identity: int | None = field(default=None, init=False, repr=False, compare=False)

    def _guard_config(self) -> None:
        require_match(self._issued_identity == id(self) and _config_bytes(self.config) == self.config_digest,
                      "postgres_config_drift")

    def admits_lexical(self, request: LexicalQueryRequest) -> bool:
        """Apply the lexical service's scope admission without executing the query."""
        self._guard_config()
        graph = resolve_ops_graph(self.config, self.publication.graph_id)
        result = resolve_lexical_query_scope(
            graph_id=graph.id, lexical_policy=build_lexical_generation_policy(graph), request=request,
        )
        self._guard_config()
        return (
            result.immediate_envelope is None and not result.pre_omissions
            and result.admitted_binding_ids == request.selected_binding_ids
        )

    def query(self, request: LexicalQueryRequest) -> QueryEnvelope:
        self._guard_config()
        require_match(self.catalog_observer_role is None, "postgres_observer_capture_only")
        try:
            with _postgres_io():
                envelope, _ = _query_graph_lexical_generation(
                    self.config, self.publication.graph_id, request, authorize_body=True,
                    connection_factory=open_psycopg_lexical_connection, publication_bundle_id=None, snapshot_manifest_id=None,
                    max_occurrences_per_file=DEFAULT_MAX_OCCURRENCES_PER_FILE,
                    statement_timeout_ms=DEFAULT_QUERY_STATEMENT_TIMEOUT_MS, use_bound_config=True,
                )
        finally:
            self._guard_config()
        return envelope

    def _import_study_batch(
        self, catalog: StudyCatalog, batch: StudyBatch, publication: CandidatePublication,
    ) -> None:
        """Provision the supplied batch inside the already owned study relations."""
        self._guard_config()
        require_match(self.catalog_observer_role is None, "postgres_observer_capture_only")
        pin = self.publication
        body = build_import_body(catalog, batch, publication, pin)
        names = catalog.names
        graph = resolve_ops_graph(self.config, pin.graph_id)
        params = lexical_connection_parameters(self.config, graph)
        require_match(params.user not in LIMITED_LEXICAL_ROLES, "postgres_capture_role")
        try:
            with _postgres_io(), lexical_connection_scope(params) as connection:
                execute_fetchall(connection, "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                execute_fetchall(connection, f'SET LOCAL ROLE "{names.owner}"')
                execute_fetchall(connection, body, operation="import_matched_batch")
                observed = execute_fetchone(
                    connection,
                    "SELECT input_identity, seal_identity, row_count,"
                    f" (SELECT count(*) FROM {qualified(names.entry_table)} WHERE batch_id = %s)"
                    f" FROM {qualified(names.batch_table)} WHERE batch_id = %s",
                    (batch.batch_id, batch.batch_id), operation="read_matched_batch",
                )
                count = len(batch.entries)
                require_match(observed == (batch.input_identity, batch.seal_identity, count, count),
                              "postgres_exact_batch_readback")
                pin.revalidate_current()
                self._guard_config()
                connection.commit()
        finally:
            self._guard_config()

    def read_exact_study(
        self, queries: tuple[StudyQuery, ...], *, input_identity: str, seal_identity: str,
    ) -> _OwnedExactRead | None:
        """Read one slot's binding scopes in a single read-only study snapshot."""
        self._guard_config()
        require_match(self.catalog_observer_role is None, "postgres_observer_capture_only")
        pin = self.publication
        require_match(
            type(queries) is tuple and bool(queries) and all(type(query) is StudyQuery for query in queries),
            "postgres_exact_scope",
        )
        first = queries[0]
        require_match(first.catalog is self.study_catalog, "postgres_exact_catalog_binding")
        require_match(len({query.source_binding_id for query in queries}) == len(queries), "postgres_exact_scope")
        statements = []
        snapshots = publication_snapshots(first.publication, pin)
        for query in queries:
            require_match(
                query.catalog is first.catalog and query.batch_id == first.batch_id
                and query.arm == first.arm and query.profile == first.profile and query.vector == first.vector
                and query.publication is first.publication and query.source_binding_id in snapshots
                and query.source_binding_id in pin.admitted_public_bindings
                and query.source_binding_id not in pin.denied_bindings,
                "postgres_exact_scope",
            )
            statements.append(build_exact_statement(query))
        graph = resolve_ops_graph(self.config, pin.graph_id)
        params = lexical_connection_parameters(self.config, graph, read_only=True)
        require_match(params.user not in LIMITED_LEXICAL_ROLES, "postgres_capture_role")
        try:
            with _postgres_io(), lexical_connection_scope(params, read_only=True) as connection:
                execute_fetchall(connection, "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                execute_fetchall(connection, f'SET LOCAL ROLE "{first.catalog.names.owner}"')
                fenced = execute_fetchone(connection, f"SELECT {first.catalog.fence_sql()}")
                batch = None
                payloads = []
                if fenced == (True,):
                    batch = _catalog_batch(connection, first.catalog, first.batch_id)
                    if batch is not None and batch[:3] == (input_identity, seal_identity, first.profile.identity):
                        payloads = [execute_fetchone(connection, statement) for statement in statements]
                connection.rollback()
        finally:
            self._guard_config()
        pin.revalidate_current()
        require_match(fenced == (True,), "postgres_exact_catalog_drift")
        if batch is None:
            return None
        require_match(batch[:3] == (input_identity, seal_identity, first.profile.identity), "postgres_exact_batch_identity")
        observed_generation = _batch_generation(batch, pin)
        results = []
        for query, payload in zip(queries, payloads, strict=True):
            require_match(payload is not None and len(payload) == 1 and type(payload[0]) is str, "postgres_exact_payload")
            assert payload is not None
            status, rows = candidate_payload(json.loads(payload[0]), statuses=EXACT_STATUSES, limit=query.limit)
            require_match(status not in ("study_relation_changed", "stale_publication"), "postgres_exact_snapshot_drift")
            require_match(status == "ok", "postgres_exact_batch_unusable")
            require_match(all(row.get("source_binding_id") == query.source_binding_id for row in rows),
                          "postgres_exact_scope")
            results.append(rows)
        return _OwnedExactRead(tuple(results), observed_generation)

    def __call__(self) -> CaptureReadback:
        self._guard_config()
        pin = self.publication
        graph = resolve_ops_graph(self.config, pin.graph_id)
        lexical_policy = build_lexical_generation_policy(graph)
        store_policy = lexical_policy.body_policy
        require_match(store_policy.selected_binding_ids == pin.admitted_public_bindings
                      and all(self.evaluator_policy.bindings.get(key) == value
                              for key, value in store_policy.bindings.items())
                      and full_policy_digest(self.evaluator_policy) ==
                      full_policy_digest(_unified_policy(store_policy, self.evaluator_policy)), "postgres_policy_scope")
        params = lexical_connection_parameters(self.config, graph, read_only=True)
        require_match(params.user not in LIMITED_LEXICAL_ROLES, "postgres_capture_role")
        with _postgres_io(), lexical_connection_scope(params, read_only=True) as connection:
            self._verify_catalog_observer(connection)
            accepted = read_accepted_graph_publication(
                connection, repository_identity=local_graph_binding(graph).repository_identity,
                repository_name=graph.repository_name, root_path=f"graph:{graph.id}",
            )
            rows = [] if accepted is None else execute_fetchall(
                connection, _CAPTURE_SQL, (accepted.repository_id,), operation="read_matched_capture",
            )
            connection.rollback()
        self._guard_config()
        require_match(accepted is not None, "postgres_accepted_missing")
        assert accepted is not None
        require_match(
            (accepted.repository_identity, accepted.run_id, accepted.publication_bundle_id, accepted.snapshot_manifest_id,
             accepted.extraction_receipt_id, accepted.graph_candidate_id, accepted.snapshot_vector)
            == (pin.repository_identity, pin.run_id, pin.publication_bundle_id, pin.snapshot_manifest_id,
                pin.extraction_receipt_id, pin.graph_candidate_id, pin.snapshot_vector), "postgres_accepted_drift",
        )
        require_match(bool(rows), "postgres_authority_missing")
        generation = rows[0][0]
        files = []
        for row in rows:
            (gen, run, bundle, manifest, extraction, candidate, vector, policy, binding_digests, admitted, count, state,
             binding, snapshot, path, digest, body, chunks, actual_chunks) = row
            require_match(
                (gen, run, bundle, manifest, extraction, candidate, vector, policy, count, state) ==
                (generation, accepted.run_id, accepted.publication_bundle_id, accepted.snapshot_manifest_id,
                 accepted.extraction_receipt_id, accepted.graph_candidate_id, accepted.snapshot_vector_json,
                 lexical_policy.policy_digest, 24, "published")
                and json.loads(binding_digests) == lexical_policy.binding_policy_digests
                and tuple(json.loads(admitted)) == lexical_policy.admitted_binding_ids, "postgres_capture_identity",
            )
            require_match(type(binding) is str and type(body) is str and type(chunks) is int and chunks == actual_chunks, "postgres_capture_content")
            body_digest = sha256(body.encode()).hexdigest()
            require_match(digest == "sha256:" + body_digest, "postgres_capture_readback")
            files.append(ProjectedFileWitness(FileIdentityTuple(binding, snapshot, path), body_digest, chunks))
        require_match(len(rows) == 24, "postgres_capture_census")
        if self.study_catalog is not None:
            batch = self._observe_catalog_batch()
            vector_generation = _batch_generation(batch, pin) if batch is not None else None
        else:
            assert self.read_vector_generation is not None
            vector_generation = self.read_vector_generation()
        self._guard_config()
        return CaptureReadback(
            digest_json(pin.to_dict()).removeprefix("sha256:"), full_policy_digest(self.evaluator_policy),
            tuple(files), generation, vector_generation, lexical_policy.policy_digest, self.config_digest,
        )


    def require_study_generation(self, *, input_identity: str, seal_identity: str, profile_identity: str) -> str:
        """Read the enrolled batch and refuse a mismatched profile before ranking."""
        self._guard_config()
        require_match(self.study_catalog is not None, "postgres_exact_catalog_binding")
        batch = self._observe_catalog_batch()
        self._guard_config()
        require_match(batch is not None and batch[:3] == (input_identity, seal_identity, profile_identity),
                      "postgres_exact_batch_identity")
        assert batch is not None
        return _batch_generation(batch, self.publication)

    def _observe_catalog_batch(self) -> tuple[Any, ...] | None:
        catalog = self.study_catalog
        assert catalog is not None
        pin = self.publication
        graph = resolve_ops_graph(self.config, pin.graph_id)
        params = lexical_connection_parameters(self.config, graph, read_only=True)
        with _postgres_io(), lexical_connection_scope(params, read_only=True) as connection:
            execute_fetchall(connection, "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            if self.catalog_observer_role is None:
                execute_fetchall(connection, f'SET LOCAL ROLE "{catalog.names.owner}"')
            else:
                self._verify_catalog_observer(connection)
            fenced = execute_fetchone(connection, f"SELECT {catalog.fence_sql()}")
            batch = _catalog_batch(connection, catalog, catalog.names.batch_id(pin.generation, ARM_PTX)) if fenced == (True,) else None
            connection.rollback()
        require_match(fenced == (True,), "postgres_exact_catalog_drift")
        return batch

    def _verify_catalog_observer(self, connection: Any) -> None:
        if self.catalog_observer_role is not None:
            assert self.study_catalog is not None
            verify_catalog_observer(connection, self.catalog_observer_role, self.study_catalog.names,
                                    retired_rank=self.retired_rank_role)


def _unified_policy(store: BodyProjectionPolicy, evaluator: BodyProjectionPolicy) -> BodyProjectionPolicy:
    """Compare live store limits while using the evaluator's complete deny map."""
    return replace(store, bindings=evaluator.bindings)


def bind_matched_postgres(
    config: OpsConfig, *, pin: VerifiedPublicationPin, policy: BodyProjectionPolicy,
    read_vector_generation: Callable[[], str | None] | None = None,
    study_catalog: StudyCatalog | None = None,
    catalog_observer_role: str | None = None,
    retired_rank_role: str | None = None,
) -> MatchedPostgres:
    require_match((read_vector_generation is None) != (study_catalog is None), "postgres_vector_generation_source")
    require_match(study_catalog is None or type(study_catalog) is StudyCatalog, "postgres_exact_catalog_binding")
    require_match(pin.is_factory_issued() and pin.backend == "postgresql", "postgres_capture_pin")
    if catalog_observer_role is not None:
        graph = resolve_ops_graph(config, pin.graph_id)
        params = lexical_connection_parameters(config, graph, read_only=True)
        require_match(study_catalog is not None and catalog_observer_role == params.user
                      and catalog_observer_role != study_catalog.names.owner, "postgres_observer_role_binding")
    require_match(retired_rank_role is None or (catalog_observer_role is not None
                  and retired_rank_role != catalog_observer_role), "postgres_observer_rank_retirement")
    initial = _config_bytes(config)
    require_match(_fresh_ops_config(config) == config and _config_bytes(config) == initial, "postgres_config_drift")
    if retired_rank_role is not None:
        assert study_catalog is not None and catalog_observer_role is not None
        require_grade_publication_readback(
            pin, config, observer=CatalogObserver(
                catalog_observer_role, study_catalog.names, retired_rank_role, initial.removeprefix("sha256:"),
            ),
        )
    result = MatchedPostgres(config, pin, policy, read_vector_generation, initial, study_catalog, catalog_observer_role,
                             retired_rank_role)
    object.__setattr__(result, "_issued_identity", id(result))
    return result
