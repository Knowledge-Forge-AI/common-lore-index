"""Opt-in configured PostgreSQL commands for observed Rust syntax."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import asdict
import json
from pathlib import Path
import sys
from types import ModuleType

from common_lore_index.ops.config_local import declared_storage_backend
from common_lore_index.ops.config_storage import SQLITE_BACKEND
from common_lore_index.ops.config_records import OpsConfig


def add_ops_rust_commands(
    subcommands: argparse._SubParsersAction[argparse.ArgumentParser],
    add_config: Callable[[argparse.ArgumentParser], None],
) -> None:
    refresh = subcommands.add_parser(
        "refresh-rust-graph", help="publish a configured PostgreSQL graph with Rust syntax",
    )
    add_config(refresh)
    refresh.add_argument("graph", help="enabled isolated folder graph ID")
    refresh.add_argument("--profile-dir", required=True, type=Path, help="verified Rust parser profile")
    refresh.add_argument("--docker-cli", help="absolute path to a trusted Docker client")
    refresh.add_argument(
        "--docker-socket", type=Path, default=Path("/var/run/docker.sock"),
        help="absolute path to the local Docker Unix socket",
    )

    locations = subcommands.add_parser(
        "rust-locations", help="read observed Rust item locations from the current publication",
    )
    add_config(locations)
    locations.add_argument("graph", help="enabled isolated folder graph ID")
    locations.add_argument("canonical_key", help="canonical key of a Rust item")
    locations.add_argument("--limit", type=int, default=10, help="maximum locations to return (1–100)")
    locations.add_argument("--run-id", type=int, help="require this exact current publication run")


def dispatch_ops_rust_command(
    args: argparse.Namespace, commands: ModuleType, print_error: Callable[..., None],
) -> int | None:
    if args.command != "ops" or args.ops_command not in ("refresh-rust-graph", "rust-locations"):
        return None
    try:
        backend = declared_storage_backend(repo_map_home=args.repo_map_home, config_path=args.config)
        if backend == SQLITE_BACKEND:
            raise ValueError("Rust graph commands require PostgreSQL Server storage")
        config = commands.load_ops_config_from_args(args)
    except (OSError, ValueError) as error:
        print_error(error, file=sys.stderr)
        return 1

    if args.ops_command == "refresh-rust-graph":
        return _refresh(args, commands, config, print_error)
    return _locations(args, config, print_error)


def _refresh(
    args: argparse.Namespace, commands: ModuleType, config: OpsConfig, print_error: Callable[..., None],
) -> int:
    from common_lore_index.extractors.rust_pilot.server_docker import LocalDockerSocket
    from common_lore_index.ops.rust_graph_target import require_rust_postgres_credentials
    from common_lore_index.ops.rust_server_refresh import refresh_configured_rust_graph
    from common_lore_index.runtime.database_role_contract import read_configured_postgres_password
    from common_lore_index.runtime.maintenance import MaintenanceUnavailableError
    from common_lore_index.storage.publication_phase_witness import PublicationPhase, PublicationPhaseWitness

    witness = PublicationPhaseWitness()
    summary = None
    refusal: Exception | None = None
    try:
        require_rust_postgres_credentials(read_configured_postgres_password(config))
        admission = commands.maintenance_activity_for_home(config.config_home) if config.config_home else nullcontext()
        with admission:
            try:
                summary = refresh_configured_rust_graph(
                    config, args.graph, profile_dir=args.profile_dir,
                    docker_socket=LocalDockerSocket(args.docker_socket), docker_cli=args.docker_cli,
                    reload_config=lambda: commands.load_ops_config_from_args(args),
                    publication_witness=witness,
                )
            except (OSError, ValueError, MaintenanceUnavailableError) as error:
                refusal = error
    except (ValueError, MaintenanceUnavailableError) as error:
        if refusal is None:
            refusal = error
    if refusal is not None:
        if witness.phase >= PublicationPhase.COMMIT_ATTEMPTED:
            print(f"Rust publication settlement: {witness.phase.name.lower()}", file=sys.stderr)
        print_error(refusal, file=sys.stderr)
        return 1
    assert summary is not None
    print(json.dumps({"status": "completed", "run_id": summary.run_id, "files": summary.files}, sort_keys=True))
    return 0


def _locations(
    args: argparse.Namespace, config: OpsConfig, print_error: Callable[..., None],
) -> int:
    from common_lore_index.ops.rust_graph_target import resolve_rust_server_graph
    from common_lore_index.server._ops_records import McpOpsGraphContext
    from common_lore_index.server.canonical_read_store import ConfiguredPostgresConnection
    from common_lore_index.server.postgres_rust_read_store import read_configured_rust_locations

    try:
        graph = resolve_rust_server_graph(config, args.graph)
        selected = ConfiguredPostgresConnection(McpOpsGraphContext(config, graph.source, None))
        result = read_configured_rust_locations(
            selected, args.canonical_key, limit=args.limit, expected_run_id=args.run_id,
        )
    except (OSError, ValueError) as error:
        print_error(error, file=sys.stderr)
        return 1
    print(json.dumps(asdict(result), sort_keys=True))
    return 0 if result.authority_status == "eligible" else 1
