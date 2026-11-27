"""Operator-selected PostgreSQL Rust refresh over a captured folder snapshot."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
import platform
import shutil
from tempfile import TemporaryDirectory

from common_lore_index.canonicalization.rust_pilot_family import canonicalize_rust_pilot
from common_lore_index.extractors.rust_pilot.controller import RustPilotController
from common_lore_index.extractors.rust_pilot.selection import is_rust_source_path
from common_lore_index.extractors.rust_pilot.server_docker import LocalDockerSocket
from common_lore_index.extractors.rust_pilot.server_guest import rust_server_guest
from common_lore_index.graph._capture_identity import _multi_source_source_generation
from common_lore_index.graph.discovery import discover_repository, extract_observations_from_repository_files
from common_lore_index.graph.multi_source_capture import _capture_inventory
from common_lore_index.graph.multi_source_pipeline import scan_multi_source_generations
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.generations import canonicalizer_generation, extractor_generation
from common_lore_index.ops.rust_graph_target import (
    require_rust_postgres_credentials, resolve_rust_server_graph, rust_server_config_generation,
)
from common_lore_index.ops.rust_pilot_publication import publish_rust_pilot_generation
from common_lore_index.runtime.database_role_contract import (
    COORDINATOR_CONTROL_ROLE,
    READ_STATUS_ROLE,
    read_configured_postgres_password,
)
from common_lore_index.runtime.postgres_route import execution_postgres
from common_lore_index.storage.publication_phase_witness import PublicationPhaseWitness
from common_lore_index.storage.staged_prepared_refresh import RustPreparedTarget
from common_lore_index.storage.summary_rows_storage import LoadSummary


_HOST_PLATFORMS = {"aarch64": "linux/arm64", "arm64": "linux/arm64", "x86_64": "linux/amd64"}


def refresh_configured_rust_graph(
    config: OpsConfig,
    graph_id: str,
    *,
    profile_dir: Path,
    docker_socket: LocalDockerSocket,
    reload_config: Callable[[], OpsConfig],
    docker_cli: str | None = None,
    publication_witness: PublicationPhaseWitness,
) -> LoadSummary:
    """Publish only after every Rust file passes the live parser boundary."""
    graph = resolve_rust_server_graph(config, graph_id)
    binding = graph.source.effective_source_bindings[0]
    if binding.logical_root != "." or binding.include_paths:
        raise ValueError("Rust refresh requires a root folder selection without include paths")
    postgres = execution_postgres(config)
    if postgres.user in {READ_STATUS_ROLE, COORDINATOR_CONTROL_ROLE}:
        raise ValueError("Rust refresh requires the configured graph writer")
    password = require_rust_postgres_credentials(read_configured_postgres_password(config))
    guest = rust_server_guest(_HOST_PLATFORMS.get(platform.machine().lower(), ""))
    docker_cli = docker_cli or shutil.which("docker")
    if docker_cli is None:
        raise ValueError("Rust refresh requires Docker")
    graph_config_generation = rust_server_config_generation(config, graph)
    selected = replace(graph.source, source_bindings=(binding,), explicit_source_bindings=True)
    target = RustPreparedTarget(graph_id, binding.binding_id, graph.repository_identity)
    target.validate()

    with (
        RustPilotController(
            docker_cli=docker_cli, sdk_image_id=guest.manifest_digest, profile_dir=profile_dir,
            platform=guest.platform, local_socket=docker_socket,
        ) as run,
        TemporaryDirectory(prefix="cloe-rust-source-") as staged,
    ):
        capture, = _capture_inventory(selected, discover_fn=discover_repository, stage_root=Path(staged))
        staged_root = capture.staged_root
        if staged_root is None:
            raise ValueError("Rust source snapshot is unavailable")
        staged_root.mkdir(parents=True, exist_ok=True)
        source_generation = _multi_source_source_generation((capture.snapshot,))

        def check_current() -> None:
            current = reload_config()
            resolved = resolve_rust_server_graph(current, graph_id)
            if (
                rust_server_config_generation(current, resolved) != graph_config_generation
                or execution_postgres(current) != postgres
                or read_configured_postgres_password(current) != password
            ):
                raise ValueError("Rust graph configuration changed during refresh")
            if scan_multi_source_generations(selected).source_generation != source_generation:
                raise ValueError("Rust source snapshot changed during refresh")

        summary = run.process(staged_root, capture.files)
        if summary.run_outcome != "processed":
            raise ValueError("Rust parser did not produce an admissible run")
        rust_paths = {item.path for item in capture.files if is_rust_source_path(item.path)}
        if (
            len(summary.file_outcomes) != len(rust_paths)
            or {path for path, _ in summary.file_outcomes} != rust_paths
            or any(outcome != "succeeded" for _, outcome in summary.file_outcomes)
            or any(not run.admit(path).admitted for path in rust_paths)
        ):
            raise ValueError("Rust refresh refused an incomplete parser snapshot")
        legacy = extract_observations_from_repository_files(staged_root, capture.files)
        witnessed = canonicalize_rust_pilot(run, legacy, repository_scope=graph.source.repository_name)
        check_current()
        return publish_rust_pilot_generation(
            postgres.psql_args_for_database(graph.database), witnessed,
            repository_name=graph.source.repository_name, root_path=f"graph:{graph.graph_id}",
            repository_identity=graph.repository_identity, source_generation=source_generation,
            config_generation=graph_config_generation,
            legacy_extractor_generation=extractor_generation(graph.source),
            legacy_canonicalizer_generation=canonicalizer_generation(),
            rust_target=target, password=password, publication_witness=publication_witness,
            before_publication=check_current, guest_manifest_digest=guest.manifest_digest,
        )
