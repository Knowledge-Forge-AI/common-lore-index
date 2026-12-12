"""Generation-domain and dependency-closure owners for Rust publication."""

from __future__ import annotations

import ast
from importlib import resources
from typing import cast

import pytest

from common_lore_index.ops.rust_pilot_publication import rust_publication_generations


def test_eg1_and_kg1_are_distinct_domain_separated_generations() -> None:
    first = rust_publication_generations(
        legacy_extractor_generation="eg1:" + "a" * 64,
        legacy_canonicalizer_generation="kg1:" + "b" * 64,
        lock_sha256="c" * 64, helper_closure_sha256="d" * 64,
    )
    changed = rust_publication_generations(
        legacy_extractor_generation="eg1:" + "a" * 64,
        legacy_canonicalizer_generation="kg1:" + "b" * 64,
        lock_sha256="c" * 64, helper_closure_sha256="e" * 64,
    )
    assert first[0].startswith("eg1:") and first[1].startswith("kg1:")
    assert first[0] != first[1] and first != changed
    assert all(len(value.split(":", 1)[1]) == 64 for value in first)


def test_module_import_closure_has_no_database_import_at_module_scope() -> None:
    source = resources.files("common_lore_index.ops").joinpath("rust_pilot_publication.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = {
        alias.name.split(".", 1)[0]
        for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    assert "psycopg" not in imported and "sqlite3" not in imported


@pytest.mark.parametrize("graph_id,binding_id", (("not a graph", "bind1:" + "a" * 64), ("rust", "unbound")))
def test_prepared_rust_target_requires_a_valid_graph_and_binding(graph_id: str, binding_id: str) -> None:
    from common_lore_index.storage.rust_direct_authority import RustDirectAuthorityError
    from common_lore_index.storage.staged_prepared_refresh import RustPreparedTarget

    with pytest.raises(RustDirectAuthorityError, match="invalid_eligibility_query"):
        RustPreparedTarget(graph_id, binding_id, "repo1:synthetic").validate()


@pytest.mark.parametrize("raw_row,error", (
    (("off", "eligible", 1, [], None, None), "read-only transaction"),
    (("on", "eligible", 1, [["src/other.rs", 1, 2]], None, None), "invalid Rust location row"),
    (("on", "eligible", 1, [["src/../src/lib.rs", 1, 2]], None, None), "invalid Rust location row"),
    (("on", "stale_authority_run", None, [["src/lib.rs", 1, 2]], None, None), "invalid Rust location authority"),
))
def test_rust_locator_rejects_unbound_rows(monkeypatch, raw_row, error):
    from common_lore_index.graph.rust_keys import rust_item_key
    from common_lore_index.storage import postgres_rust_locations
    from common_lore_index.storage.errors import StorageSchemaError
    from common_lore_index.storage.rust_direct_authority import RustDirectEligibilityQuery

    monkeypatch.setattr(postgres_rust_locations, "_execute_read_only_fetchone", lambda *args: raw_row)
    query = RustDirectEligibilityQuery("synthetic", "bind1:" + "a" * 64, repository_identity="repo1:synthetic")
    key = rust_item_key("rust.function", "src/lib.rs", "/fn:run")
    with pytest.raises(StorageSchemaError, match=error):
        postgres_rust_locations._read_rust_node_locations(object(), query, key)


def test_rust_locations_refuse_ambient_connection() -> None:
    from common_lore_index.server.canonical_read_store import ConfiguredPostgresConnection
    from common_lore_index.server.postgres_rust_read_store import read_configured_rust_locations

    with pytest.raises(ValueError, match="configured PostgreSQL graph"):
        read_configured_rust_locations(cast(ConfiguredPostgresConnection, object()), "rust.function:invalid")


def test_rust_configuration_pin_cannot_override_the_full_generation_pin() -> None:
    from common_lore_index.storage.authority import PublicationGenerations
    from common_lore_index.storage.rust_direct_authority import RustDirectAuthorityError, RustDirectEligibilityQuery

    pin = PublicationGenerations("sg1:" + "1" * 64, "cg1:" + "2" * 64, "eg1:" + "3" * 64, "kg1:" + "4" * 64)
    with pytest.raises(RustDirectAuthorityError, match="configuration generation does not match"):
        RustDirectEligibilityQuery(
            "rust", "bind1:" + "a" * 64, repository_id=1, expected_generations=pin,
            expected_config_generation="cg1:" + "9" * 64,
        ).validate()
