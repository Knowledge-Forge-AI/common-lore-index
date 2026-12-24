"""Disposable SQLite/PostgreSQL publication helpers for unrelated body inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from common_lore_index.ops.config_local import LocalSqliteConfig, load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.local_refresh import refresh_local_graph
from common_lore_index.ops.portable_refresh import execute_portable_refresh
from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from common_lore_index_test_support.postgres_container import PostgresContainerDatabase
from common_lore_index_test_support.retrieval_evaluation_publication import PublishedCorpusState
from common_lore_index_test_support.w5_public_text_readback import load_postgres_span_rows, load_sqlite_span_rows
from common_lore_index_test_support.w5_semantic_store_support import (
    load_postgres_accepted_nodes_and_evidence, load_sqlite_accepted_nodes_and_evidence,
    make_postgres_readback_adapter, make_sqlite_readback_adapter,
)
from retrieval_body_corpus import BodyCorpus, materialize_body_corpus
from retrieval_body_values import BodyIdentity, require
from retrieval_public_text_contracts import PrivateMarkerScope
from retrieval_public_text_descriptors import PublicTextPreparation, prepare_public_text_generation
from retrieval_semantic_provenance import VerifiedPublicationPin, verify_publication_provenance_from_adapter
from retrieval_semantic_representation import RepresentationValidationReport, validate_canonical_node_representations
# The product-side producer owns these; test support re-exports the same objects.
from w5_study_publication_producer import publish_body_fixture, write_body_home


def materialize_body_home(
    root: Path, *, corpus: BodyCorpus, identity: BodyIdentity,
    policy: BodyProjectionPolicy, postgres: PostgresContainerDatabase | None = None,
    psql_command: str = "psql",
) -> PublishedCorpusState:
    """Materialize inert functional bytes, configure, and publish exactly once."""
    require(type(corpus) is BodyCorpus and corpus.identity == identity, "body.fixture:corpus")
    require(not root.exists() and not root.is_symlink(), "body.fixture:root_exists")
    root.mkdir(mode=0o700)
    working = root / "source"
    working.mkdir(mode=0o700)
    materialize_body_corpus(corpus, working)
    home = root / "home"
    write_body_home(home, working, identity=identity, bindings=corpus.bindings, policy=policy, postgres=postgres)
    return publish_body_fixture(home, identity=identity, policy=policy, psql_command=psql_command)


class BodyStoreFixture:
    """Accepted store, provenance pin and source/public-text readbacks."""

    def __init__(self, published: PublishedCorpusState, *, psql_command: str = "psql") -> None:
        self.published = published
        self.psql_command = psql_command
        self.policy = published.policy
        self.adapter = (make_sqlite_readback_adapter(published) if published.backend == "sqlite"
                        else make_postgres_readback_adapter(published, psql_command=psql_command))
        self.pin: VerifiedPublicationPin = verify_publication_provenance_from_adapter(
            self.adapter, policy=self.policy
        )

    def nodes(self) -> Any:
        if self.published.backend == "sqlite":
            return load_sqlite_accepted_nodes_and_evidence(self.published)
        return load_postgres_accepted_nodes_and_evidence(self.published, psql_command=self.psql_command)

    def spans(self) -> Any:
        if self.published.backend == "sqlite":
            return load_sqlite_span_rows(self.published)
        return load_postgres_span_rows(self.published, psql_command=self.psql_command)

    def representations(self) -> RepresentationValidationReport:
        _publication, nodes, evidence = self.nodes()
        return validate_canonical_node_representations(
            self.pin, accepted_nodes=nodes, accepted_evidence=evidence
        )

    def public_text(self, scope: PrivateMarkerScope) -> PublicTextPreparation:
        return prepare_public_text_generation(
            publication_pin=self.pin, readback_adapter=self.adapter, policy=self.policy, scope=scope,
            read_representations=self.representations, read_v1_evidence=lambda: self.nodes()[2],
            read_span_rows=self.spans,
        )

    def refresh(self) -> object:
        config = load_graph_registry_config_home(self.published.home_root)
        if isinstance(config, LocalSqliteConfig):
            return refresh_local_graph(config, self.published.graph_id)
        if isinstance(config, OpsConfig):
            graph = next(graph for graph in config.graphs if graph.id == self.published.graph_id)
            return execute_portable_refresh(config, graph, graph.database or config.postgres.database, authority=None)
        raise ValueError("body.fixture:backend")


__all__ = [
    "BodyStoreFixture", "materialize_body_home", "publish_body_fixture", "write_body_home",
]
