"""Test-support-free W2/W3 candidate source closure snapshot and digests.

Moved unchanged from ``retrieval_evaluation_admission`` (ADR 0240 decision 2), which re-exports both functions, so
the W2 matched closure can be computed by modules that import no ``common_lore_index_test_support`` code.
"""

from __future__ import annotations

import hashlib
from pathlib import Path


def candidate_source_files(repo_root: Path) -> dict[str, bytes]:
    """Snapshot the W2/W3 retrieval, lexical, PostgreSQL navigation, and evaluation closure."""
    required = (
        "src/main/python/common_lore_index/retrieval",
        "pyproject.toml",
        "src/main/python/common_lore_index/cli/_ops_baselines_dispatch.py",
        "src/main/python/common_lore_index/cli/_parser_ops_graph.py",
        "src/main/python/common_lore_index/cli/_parser_ops_lexical.py",
        "src/main/python/common_lore_index/cli/dispatch.py",
        "src/main/python/common_lore_index/cli/ops_lexical_commands.py",
        "src/main/python/common_lore_index/cli/parser.py",
        "src/main/python/common_lore_index/ops/_portable_retention.py",
        "src/main/python/common_lore_index/ops/portable_refresh.py",
        "src/main/python/common_lore_index/runtime/_backup_lifecycle.py",
        "src/main/python/common_lore_index/runtime/_extension_restore_lifecycle.py",
        "src/main/python/common_lore_index/runtime/_lexical_restore.py",
        "src/main/python/common_lore_index/runtime/backup_restore_sets.py",
        "src/main/python/common_lore_index/runtime/database_roles.py",
        "src/main/python/common_lore_index/runtime/postgres_route.py",
        "src/main/python/common_lore_index/server/_mcp_locations.py",
        "src/main/python/common_lore_index/server/_mcp_navigation.py",
        "src/main/python/common_lore_index/server/_postgres_investigation_queries.py",
        "src/main/python/common_lore_index/server/canonical_read_store.py",
        "src/main/python/common_lore_index/server/graph_selection.py",
        "src/main/python/common_lore_index/server/investigation_read_store.py",
        "src/main/python/common_lore_index/server/sqlite_read_binding.py",
        "src/main/python/common_lore_index/storage/canonical.py",
        "src/main/python/common_lore_index/storage/errors.py",
        "src/main/python/common_lore_index/storage/postgres_node_locations.py",
        "src/main/python/common_lore_index/ops/config_local.py",
        "src/main/python/common_lore_index/ops/config_records.py",
        "src/main/python/common_lore_index/server/ops.py",
        "src/main/python/common_lore_index/storage/context_postgres_identity.py",
        "src/main/python/common_lore_index/storage/graph_readback_sql.py",
        "src/main/python/common_lore_index/storage/navigation_search.py",
        "src/main/python/common_lore_index/storage/node_locations.py",
        "src/main/python/common_lore_index/storage/publication.py",
        "src/main/python/common_lore_index/storage/readback_driver.py",
        "src/main/python/common_lore_index/storage/sql_core.py",
        "src/main/python/common_lore_index/storage/sql_canonical.py",
        "src/main/python/common_lore_index/storage/sqlite_local/__init__.py",
        "src/main/python/common_lore_index/storage/sqlite_local/raw_payload.py",
        "src/main/python/common_lore_index/storage/sqlite_local/connection.py",
        "src/main/python/common_lore_index/storage/sqlite_local/context_expansion_queries.py",
        "src/main/python/common_lore_index/storage/sqlite_local/investigation_queries.py",
        "src/main/python/common_lore_index/storage/sqlite_local/navigation_queries.py",
        "src/main/python/common_lore_index/storage/sqlite_local/neighborhood_queries.py",
        "src/main/python/common_lore_index/storage/sqlite_local/node_location_queries.py",
        "src/main/python/common_lore_index/storage/sqlite_local/schema.py",
        "tools/retrieval_semantic_primitives.py",
        "tools/retrieval_semantic_provenance.py",
        "tools/retrieval_semantic_record_validation.py",
        "tools/retrieval_semantic_representation.py",
        "src/main/resources/rdbms/2026/10/31-001-cloe-lexical-create-derived-schema.sql",
        "tools/retrieval_evaluation_harness.py",
        "tools/retrieval_body_study_contracts.py",
        "tools/retrieval_body_study_files.py",
        "tools/retrieval_body_study_journal_io.py",
        "tools/retrieval_supplement_primitives.py",
        "tools/retrieval_w5_publication_readback.py",
        "src/test/support/python/common_lore_index_test_support/retrieval_evaluation_canaries.py",
        "src/test/support/python/common_lore_index_test_support/retrieval_evaluation_fixture.py",
        "src/test/support/python/common_lore_index_test_support/retrieval_evaluation_publication.py",
        "src/test/support/python/common_lore_index_test_support/retrieval_evaluation_publication_readback.py",
    )
    for rel in required:
        if not (repo_root / rel).exists():
            raise FileNotFoundError(f"required candidate closure file missing: {rel}")
    paths = set((repo_root / "src/main/python/common_lore_index/retrieval").glob("*.py"))
    paths.update((repo_root / "src/main/python/common_lore_index/storage").glob("lexical_*.py"))
    paths.update((repo_root / "src/main/python/common_lore_index/storage").glob("postgres_navigation_*.py"))
    paths.update((repo_root / "src/main/python/common_lore_index/ops").glob("lexical_*.py"))
    paths.update((repo_root / "tools").glob("retrieval_evaluation*.py"))
    paths.update(repo_root / rel for rel in required[1:])
    return {path.relative_to(repo_root).as_posix(): path.read_bytes() for path in sorted(paths)}


def source_digests(files: dict[str, bytes]) -> dict[str, str]:
    return {rel: "sha256:" + hashlib.sha256(data).hexdigest() for rel, data in files.items()}
