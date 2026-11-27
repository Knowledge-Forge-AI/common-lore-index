"""Admission for the configured PostgreSQL Rust graph workflow."""

from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path

from common_lore_index.graph.multi_source import SourceKind
from common_lore_index.graph._capture_identity import multi_source_config_generation
from common_lore_index.ops.generations import config_generation
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.resolved_config import (
    ResolvedGraphConfig,
    resolve_ops_config,
)


def resolve_rust_server_graph(config: OpsConfig, graph_id: str) -> ResolvedGraphConfig:
    """Select one enabled, isolated folder graph from the configured Server."""
    if type(config) is not OpsConfig:
        raise ValueError("Rust workflow requires a configured PostgreSQL Server")
    try:
        graph = resolve_ops_config(config).graph(graph_id)
    except KeyError:
        raise ValueError("configured Rust graph is unavailable") from None
    if not graph.source.enabled or len(graph.bindings) != 1:
        raise ValueError("Rust workflow requires one enabled isolated source binding")
    binding = graph.bindings[0]
    if (
        not binding.enabled
        or binding.role != "source"
        or binding.resolution_policy != "isolated"
        or binding.source_definition.kind is not SourceKind.FOLDER
    ):
        raise ValueError("Rust workflow requires one enabled isolated folder source")
    return graph


def rust_server_config_generation(config: OpsConfig, graph: ResolvedGraphConfig) -> str:
    """Bind the configured Server and the exact selected source definition."""
    binding = graph.source.effective_source_bindings[0]
    # Writer and read/status roles share one logical graph configuration.
    target = replace(config, postgres=replace(config.postgres, user="cloe-rust-graph"))
    native = config_generation(target, graph.source, Path(binding.root_path_expanded))
    semantic = multi_source_config_generation(graph.source)
    value = f"rust-server-configuration-v1\n{native}\n{semantic}\n".encode("ascii")
    return "cg1:" + sha256(value).hexdigest()


def require_rust_postgres_credentials(password: str | None) -> str:
    """Keep the selected endpoint and credential under configured authority."""
    if not password:
        raise ValueError("Rust commands require an explicit configured PostgreSQL password")
    if any(os.environ.get(name) for name in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS")):
        raise ValueError("Rust commands refuse ambient PostgreSQL routing or session overrides")
    return password
