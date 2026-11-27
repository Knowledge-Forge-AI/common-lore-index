"""Fake-protocol -> live Controller -> witnessed PostgreSQL readback (T1)."""

from __future__ import annotations

from pathlib import Path
from dataclasses import replace
import sys

import psycopg
from psycopg.conninfo import make_conninfo
import pytest

from common_lore_index.graph.keys import file_key
from common_lore_index.graph.multi_source import graph_source_binding_id
from common_lore_index.graph.rust_keys import rust_item_key, rust_source_file_key
from common_lore_index.ops.config_records import (
    OpsConfig, OpsGraphConfig, OpsPostgresConfig, OpsRuntimeConfig, OpsServerMemoryConfig, OpsServiceConfig, OpsSourcesConfig,
)
from common_lore_index.ops.rust_graph_target import resolve_rust_server_graph, rust_server_config_generation
from common_lore_index.server._ops_records import McpOpsGraphContext
from common_lore_index.server.canonical_read_store import ConfiguredPostgresConnection
from common_lore_index.server.postgres_rust_read_store import read_configured_rust_locations
from common_lore_index.ops.rust_pilot_publication import (
    publish_rust_pilot_generation,
    rust_publication_generations,
)
from common_lore_index.storage import apply_migrations, default_rdbms_root
from common_lore_index.storage.canonical import (
    query_canonical_edge_records,
    query_canonical_node_records,
)
from common_lore_index.storage.staged_rows import build_staged_rows
from common_lore_index.storage.errors import StorageSchemaError
from common_lore_index.storage.navigation_search import NavigationSearchQuery
from common_lore_index.storage.postgres_navigation_search import query_postgres_navigation_candidates
from common_lore_index.storage.postgres_rust_locations import RustSourceLocation, _read_rust_node_locations
from common_lore_index.storage.publication_phase_witness import PublicationPhase, PublicationPhaseWitness
from common_lore_index.storage.readback_driver import _psycopg_connection_params_from_psql_args
from common_lore_index.storage.rust_direct_authority import RustDirectEligibilityQuery
from common_lore_index.storage import staged_ingestion, staged_prepared_refresh
from common_lore_index.storage.staged_ingestion import IngestionAuthority, new_direct_authority
from common_lore_index.storage.staged_prepared_refresh import RustPreparedTarget, run_staged_prepared_refresh
from common_lore_index_test_support.postgres_harness import (
    require_postgres_binaries,
    temporary_postgres,
)
from common_lore_index_test_support.rust_pilot_inline_guest import InlineGuestExecutor
from common_lore_index_test_support.rust_pilot_semantic_fixtures import live_pilot


def test_live_witness_staged_rows_publish_and_read_back_without_direct_inserts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_postgres_binaries()
    with live_pilot(tmp_path, monkeypatch) as live, temporary_postgres() as postgres:
        apply_migrations(
            default_rdbms_root(), postgres.psql_args,
            psql_command=postgres.psql_command,
        )
        prepared = build_staged_rows(
            live.witnessed.observations, repository_name="synthetic",
            stage_id="stage-rust-readback", witnessed=live.witnessed,
        )
        assert prepared.row_counts["raw_observations"] == len(live.witnessed.observations)
        prepared.close()

        resolved_stage_ids: list[str] = []
        original_stage_id = staged_ingestion.stage_id_for_authority
        def resolve_stage_once(authority: IngestionAuthority) -> str:
            value = original_stage_id(authority)
            resolved_stage_ids.append(value)
            return value
        monkeypatch.setattr(staged_ingestion, "stage_id_for_authority", resolve_stage_once)

        publish_rust_pilot_generation(
            postgres.psql_args, live.witnessed, repository_name="synthetic",
            root_path="synthetic-root", source_generation="sg1:" + "1" * 64,
            config_generation="cg1:" + "2" * 64,
            legacy_extractor_generation="eg1:" + "3" * 64,
            legacy_canonicalizer_generation="kg1:" + "4" * 64,
        )

        assert len(resolved_stage_ids) == 1
        assert postgres.psql_scalar("SELECT count(*) FROM public.rust_direct_authority") == "0"

        nodes = query_canonical_node_records(
            postgres.psql_args, root_path="synthetic-root",
        )
        edges = query_canonical_edge_records(
            postgres.psql_args, root_path="synthetic-root",
        )
        node_map = {record.canonical_key: record for record in nodes}
        edge_map = {
            (record.source_key, record.edge_kind, record.target_key): record
            for record in edges
        }

        # Expected legacy values are generated from the unchanged incumbent
        # pipeline in the fixture, never authored 0/1 gold constants.
        for expected_node in live.legacy_result.graph.nodes:
            actual_node = node_map[expected_node.canonical_key]
            assert (
                actual_node.graph_key_version, actual_node.kind, actual_node.display_name, actual_node.metadata,
                actual_node.confidence, actual_node.conflict,
            ) == (
                expected_node.graph_key_version, expected_node.kind, expected_node.display_name,
                dict(expected_node.metadata), expected_node.confidence, expected_node.conflict,
            )
        for expected_edge in live.legacy_result.graph.edges:
            actual_edge = edge_map[(expected_edge.source_key, expected_edge.kind, expected_edge.target_key)]
            assert (
                actual_edge.graph_key_version, actual_edge.identity_metadata, actual_edge.metadata,
                actual_edge.confidence, actual_edge.conflict,
            ) == (
                expected_edge.graph_key_version, dict(expected_edge.identity_metadata),
                dict(expected_edge.metadata), expected_edge.confidence, expected_edge.conflict,
            )

        source_key = rust_source_file_key("src/lib.rs")
        function_observation = next(
            item for item in live.witnessed.observations
            if item.kind == "rust.item" and item.metadata.get("item_kind") == "fn"
        )
        function_key = rust_item_key(
            str(function_observation.metadata["namespace"]),
            function_observation.path,
            str(function_observation.metadata["pointer"]),
        )
        assert node_map[source_key].kind == "rust.source_file"
        assert node_map[function_key].kind == "rust.function"
        assert any(
            edge.source_key == file_key("src/lib.rs")
            and edge.edge_kind == "contains"
            and edge.target_key == source_key
            for edge in edges
        )
        assert any(edge.target_key == function_key for edge in edges)

        generations = rust_publication_generations(
            legacy_extractor_generation="eg1:" + "3" * 64,
            legacy_canonicalizer_generation="kg1:" + "4" * 64,
            lock_sha256=live.witnessed.lock_sha256,
            helper_closure_sha256=live.witnessed.helper_closure_sha256,
        )
        assert postgres.psql_scalar(
            "SELECT source_generation || '|' || config_generation || '|' || "
            "extractor_generation || '|' || canonicalizer_generation "
            "FROM runs WHERE id = (SELECT max(id) FROM runs)"
        ) == "|".join((
            "sg1:" + "1" * 64, "cg1:" + "2" * 64, *generations,
        ))
        assert postgres.psql_scalar(
            "SELECT COALESCE(string_agg(ordinal::text, ',' ORDER BY ordinal), '') "
            "FROM raw_observations WHERE run_id = (SELECT max(id) FROM runs)"
        ) == ",".join(str(index) for index in range(len(live.witnessed.observations)))

        assert postgres.psql_scalar(
            "SELECT string_agg(kind || ':' || (payload_json->>'start_line') || '-' || "
            "(payload_json->>'end_line'), ';' ORDER BY ordinal) "
            "FROM raw_observations WHERE run_id = (SELECT max(id) FROM runs) "
            "AND kind IN ('rust.parse', 'rust.item')"
        ) == "rust.parse:1-1;rust.item:1-1;rust.item:1-1"

        # A legitimate earlier callback can close the run. The final witness
        # fence must observe that change and preserve the published graph.
        authority = new_direct_authority(
            source_generation="sg1:" + "5" * 64, config_generation="cg1:" + "2" * 64,
            extractor_generation=generations[0], canonicalizer_generation=generations[1],
        )
        authority = replace(authority, before_publication=live.controller.close).validate()
        with pytest.raises(StorageSchemaError, match="during publication callback"):
            run_staged_prepared_refresh(
                postgres.psql_args, live.witnessed, repository_name="synthetic",
                root_path="synthetic-root", authority=authority,
            )
        assert query_canonical_node_records(postgres.psql_args, root_path="synthetic-root") == nodes
        assert query_canonical_edge_records(postgres.psql_args, root_path="synthetic-root") == edges


def test_inline_guest_witnessed_rows_retain_semantics_in_real_postgres(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_postgres_binaries()
    path_before = tuple(sys.path)
    native_before = {name: sys.modules.get(name) for name in ("tree_sitter", "tree_sitter_rust")}
    with live_pilot(tmp_path, monkeypatch, guest_executor=InlineGuestExecutor()) as live:
        with temporary_postgres() as postgres:
            apply_migrations(default_rdbms_root(), postgres.psql_args,
                             psql_command=postgres.psql_command)
            prepared = build_staged_rows(
                live.witnessed.observations, repository_name="synthetic",
                stage_id="stage-rust-inline", witnessed=live.witnessed,
            )
            try:
                assert prepared.row_counts["raw_observations"] == len(live.witnessed.observations)
            finally:
                prepared.close()
            generations = rust_publication_generations(
                legacy_extractor_generation="eg1:" + "3" * 64,
                legacy_canonicalizer_generation="kg1:" + "4" * 64,
                lock_sha256=live.witnessed.lock_sha256,
                helper_closure_sha256=live.witnessed.helper_closure_sha256,
            )
            publish_rust_pilot_generation(
                postgres.psql_args, live.witnessed, repository_name="synthetic",
                root_path="synthetic-root", source_generation="sg1:" + "5" * 64,
                config_generation="cg1:" + "6" * 64,
                legacy_extractor_generation="eg1:" + "3" * 64,
                legacy_canonicalizer_generation="kg1:" + "4" * 64,
            )
            nodes = query_canonical_node_records(postgres.psql_args, root_path="synthetic-root")
            edges = query_canonical_edge_records(postgres.psql_args, root_path="synthetic-root")
            published = {
                row.canonical_key: (row.kind, row.display_name, dict(row.metadata))
                for row in nodes
            }
            legacy = {
                row.canonical_key: (row.kind, row.display_name, dict(row.metadata))
                for row in live.legacy_result.graph.nodes
            }
            assert all(published[key] == value for key, value in legacy.items())
            assert {
                (row.source_key, row.kind, row.target_key)
                for row in live.legacy_result.graph.edges
            } <= {(row.source_key, row.edge_kind, row.target_key) for row in edges}
            assert any(row.kind == "rust.function" for row in nodes)
            assert postgres.psql_scalar(
                "SELECT extractor_generation || '|' || canonicalizer_generation FROM runs "
                "WHERE id = (SELECT max(id) FROM runs)"
            ) == "|".join(generations)
    assert tuple(sys.path) == path_before
    assert {name: sys.modules.get(name) for name in native_before} == native_before


def test_rust_pilot_refresh_versions_raw_observations_without_portable_attestation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_postgres_binaries()
    root_path = "synthetic-rust-refresh"
    relative = "src/lib.rs"
    generations = (
        ((relative, b"pub mod nested { pub fn original() {} }\n"), ("original",)),
        ((relative, b"pub mod nested {\n    pub fn replacement() {}\n}\n"), ("replacement",)),
        (("keep.py", b"VALUE = 1\n"), ()),
    )
    with temporary_postgres() as postgres:
        apply_migrations(default_rdbms_root(), postgres.psql_args, psql_command=postgres.psql_command)
        archived = []
        for revision, (source, expected_functions) in enumerate(generations, start=1):
            with live_pilot(tmp_path / str(revision), monkeypatch, source=source) as live:
                publish_rust_pilot_generation(
                    postgres.psql_args, live.witnessed, repository_name="synthetic",
                    root_path=root_path, source_generation=f"sg1:{revision:064x}",
                    config_generation="cg1:" + "2" * 64,
                    legacy_extractor_generation="eg1:" + "3" * 64,
                    legacy_canonicalizer_generation="kg1:" + "4" * 64,
                )
            run_id = int(postgres.psql_scalar("SELECT max(id) FROM runs"))
            functions = query_canonical_node_records(
                postgres.psql_args, root_path=root_path, kind="rust.function",
            )
            current = tuple(row.display_name for row in functions if row.last_seen_run_id == run_id)
            assert current == expected_functions
            navigation = query_postgres_navigation_candidates(
                postgres.psql_args,
                query=NavigationSearchQuery(expected_functions[0] if expected_functions else "replacement"),
                root_path=root_path, context_identity=True,
            )
            assert (navigation["status"], navigation["reason"], navigation["nodes"]) == (
                "unavailable", "publication_absent", [],
            )
            assert postgres.psql_scalar("SELECT count(*) FROM runs") == str(revision)
            spans = postgres.psql_scalar(
                "SELECT COALESCE(string_agg(payload_json->>'start_line', ',' ORDER BY ordinal), '') "
                f"FROM raw_observations WHERE run_id = {run_id} AND kind = 'rust.item' "
                "AND payload_json->'metadata'->>'item_kind' = 'fn'"
            )
            assert spans == ("1", "2", "")[revision - 1]
            if functions:
                archived.append(run_id)

        retained = query_canonical_node_records(
            postgres.psql_args, root_path=root_path, kind="rust.function",
        )
        assert [(row.display_name, row.last_seen_run_id) for row in retained] == [
            ("original", archived[0]), ("replacement", archived[1]),
        ]
        (rust_file,) = query_canonical_node_records(
            postgres.psql_args, root_path=root_path, kind="rust.source_file",
        )
        assert rust_file.last_seen_run_id == archived[1]
        assert any(row.display_name == "keep.py" and row.last_seen_run_id == run_id
                   for row in query_canonical_node_records(postgres.psql_args, root_path=root_path))
        assert postgres.psql_scalar(
            "SELECT string_agg((payload_json->>'start_line'), ',' ORDER BY run_id) "
            "FROM raw_observations "
            f"WHERE run_id IN ({archived[0]}, {archived[1]}) AND kind = 'rust.item' "
            "AND payload_json->'metadata'->>'item_kind' = 'fn'"
        ) == "1,2"


def test_opt_in_rust_authority_commits_and_rolls_back_with_staged_refresh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_postgres_binaries()
    with live_pilot(tmp_path, monkeypatch) as live, temporary_postgres() as postgres:
        apply_migrations(default_rdbms_root(), postgres.psql_args, psql_command=postgres.psql_command)
        target = RustPreparedTarget("rust-synthetic", graph_source_binding_id("rust-synthetic", "root"),
                                    "repo1:rust-synthetic")

        graph = OpsGraphConfig(
            id=target.graph_id, name=target.graph_id, root_path=str(live.root), root_path_expanded=str(live.root),
            repository_name=target.graph_id, privacy="public-dev", enabled=True, mcp_visible=False,
            extractor_profile="default", refresh_policy="manual", database=postgres.database,
        )
        config = OpsConfig(
            config_path="", config_home=None, config_files=(), schema_version=1,
            service=OpsServiceConfig("server", "stdio", "info"),
            postgres=OpsPostgresConfig(postgres.host, postgres.port, postgres.database, postgres.user,
                                       password=postgres.password),
            runtime=OpsRuntimeConfig(), graphs=(graph,),
            server_memory=OpsServerMemoryConfig(False, "", "", "read-only"), sources=OpsSourcesConfig(),
        )
        generation = rust_server_config_generation(config, resolve_rust_server_graph(config, target.graph_id))

        connections_used_configured_password = []
        callbacks = []

        def connect(**kwargs):
            connections_used_configured_password.append(kwargs.get("password") == postgres.password)
            return psycopg.connect(**kwargs)

        def publish(phase: PublicationPhaseWitness) -> None:
            publish_rust_pilot_generation(
                postgres.psql_args, live.witnessed, repository_name="rust-synthetic",
                root_path=str(live.root), repository_identity=target.repository_identity,
                source_generation="sg1:" + "1" * 64, config_generation=generation,
                legacy_extractor_generation="eg1:" + "3" * 64, legacy_canonicalizer_generation="kg1:" + "4" * 64,
                rust_target=target, password=postgres.password, publication_witness=phase, connect=connect,
                before_publication=lambda: callbacks.append(phase.phase),
            )

        first = PublicationPhaseWitness()
        publish(first)
        assert first.phase is PublicationPhase.COMMITTED
        assert connections_used_configured_password == [True]
        assert callbacks == [PublicationPhase.FINAL_TRANSACTION]
        latest = postgres.psql_scalar("SELECT max(id) FROM public.runs WHERE status = 'complete'")
        assert postgres.psql_scalar("SELECT run_id FROM public.rust_direct_authority") == latest
        assert postgres.psql_scalar("SELECT witnessed_identity FROM public.rust_direct_authority") == live.controller.run_id

        observed = next(item for item in live.witnessed.observations
                        if item.kind == "rust.item" and item.metadata.get("item_kind") == "fn")
        location_key = rust_item_key("rust.function", observed.path, str(observed.metadata["pointer"]))
        query = RustDirectEligibilityQuery(graph_id=target.graph_id, binding_id=target.binding_id,
                                           repository_identity=target.repository_identity)
        params = _psycopg_connection_params_from_psql_args(postgres.psql_args)
        with psycopg.connect(make_conninfo(**params)) as reader:
            locations = _read_rust_node_locations(reader, query, location_key)
            assert locations.authority_status == "eligible" and str(locations.run_id) == latest
            assert locations.locations == (RustSourceLocation("src/lib.rs", 1, 1),)
            assert locations.node is not None and locations.node.completeness_basis == "complete_tree"
            assert locations.node.name_ambiguity == 0 and locations.node.item_kind == "fn"
            assert locations.authority is not None and locations.authority.witnessed_identity == live.controller.run_id
            assert not locations.has_more
            assert locations.run_id is not None
            stale = _read_rust_node_locations(reader, replace(query, expected_run_id=locations.run_id + 1), location_key)
            assert stale.authority_status == "stale_expected_pin" and not stale.locations

        connection = ConfiguredPostgresConnection(McpOpsGraphContext(config, graph, None))
        assert read_configured_rust_locations(connection, location_key) == locations
        changed_graph = replace(graph, exclude_paths=("src",))
        changed_config = replace(config, graphs=(changed_graph,))
        changed_binding = ConfiguredPostgresConnection(McpOpsGraphContext(changed_config, changed_graph, None))
        stale_config = read_configured_rust_locations(changed_binding, location_key)
        assert stale_config.authority_status == "stale_expected_pin" and not stale_config.locations
        foreign_graph = replace(graph, root_path="/changed")
        with pytest.raises(ValueError, match="configured native readback route"):
            read_configured_rust_locations(ConfiguredPostgresConnection(McpOpsGraphContext(config, foreign_graph, None)),
                                           location_key)

        original = staged_prepared_refresh.write_rust_direct_authority

        def fail_after_write(connection, claim):
            record = original(connection, claim)
            assert str(record.run_id) != latest
            raise StorageSchemaError("injected transactional Rust authority failure")

        monkeypatch.setattr(staged_prepared_refresh, "write_rust_direct_authority", fail_after_write)
        failed = PublicationPhaseWitness()
        with pytest.raises(StorageSchemaError, match="injected transactional Rust authority failure"):
            publish(failed)
        assert failed.phase is PublicationPhase.ROLLED_BACK
        assert connections_used_configured_password == [True, True]
        assert postgres.psql_scalar("SELECT run_id FROM public.rust_direct_authority") == latest
        assert postgres.psql_scalar("SELECT max(id) FROM public.runs WHERE status = 'complete'") == latest
        assert postgres.psql_scalar("SELECT count(*) FROM public.runs WHERE status = 'failed'") == "1"
