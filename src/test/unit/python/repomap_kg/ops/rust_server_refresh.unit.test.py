"""ADR 0232 refresh-owner, admission and import-boundary contracts without Docker or PostgreSQL."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

import common_lore_index.cli as cli
from common_lore_index.canonicalization.rust_pilot_family import WitnessedCanonicalization
from common_lore_index.extractors.rust_pilot import controller
from common_lore_index.extractors.rust_pilot.docker_boundary import DockerBoundary
from common_lore_index.extractors.rust_pilot.server_docker import LocalDockerSocket
from common_lore_index.extractors.rust_pilot.server_guest import (
    QUALIFICATION_PYTHON_VERSION, SERVER_GUEST_PYTHON_VERSION, rust_server_guest,
)
from common_lore_index.graph.multi_source import SourceKind
from common_lore_index.graph.multi_source_records import graph_source_binding_id
from common_lore_index.ops import rust_server_refresh
from common_lore_index.ops.config_records import (
    OpsConfig, OpsGraphConfig, OpsPostgresConfig, OpsRuntimeConfig,
    OpsServerMemoryConfig, OpsServiceConfig, OpsSourcesConfig,
)
from common_lore_index.ops.generations import canonicalizer_generation, extractor_generation
from common_lore_index.ops.rust_graph_target import resolve_rust_server_graph, rust_server_config_generation
from common_lore_index.ops.rust_pilot_publication import rust_publication_generations
from common_lore_index.runtime.database_role_contract import COORDINATOR_CONTROL_ROLE, READ_STATUS_ROLE
from common_lore_index.storage.errors import StorageCommitUnknownError
from common_lore_index.storage.publication_phase_witness import PublicationPhase, PublicationPhaseWitness
from common_lore_index.storage.staged_prepared_refresh import RustPreparedTarget
from common_lore_index.storage.summary_rows_storage import LoadSummary
from common_lore_index_test_support.rust_pilot_fake_docker import FakeDockerBridge, IMAGE
from common_lore_index_test_support.rust_pilot_semantic_fixtures import prepare_synthetic_profile

_GRAPH = "rust-fixture"
_SRC = Path(cli.__file__).resolve().parents[2]


def _config(root: Path, **graph_changes: Any) -> OpsConfig:
    graph = OpsGraphConfig(
        id=_GRAPH, name="Rust fixture", root_path=str(root), root_path_expanded=str(root),
        repository_name=_GRAPH, privacy="public-dev", enabled=True, mcp_visible=False,
        extractor_profile="default", refresh_policy="manual", database="cloe_rust_fixture",
    )
    return OpsConfig(
        config_path="", config_home=None, config_files=(), schema_version=1,
        service=OpsServiceConfig("server", "stdio", "info"),
        postgres=OpsPostgresConfig("127.0.0.1", 55433, "cloe_fixture", "cloe_writer",
                                   password="public-synthetic-fixture"),
        runtime=OpsRuntimeConfig(), graphs=(replace(graph, **graph_changes),),
        server_memory=OpsServerMemoryConfig(False, "", "", "read-only"), sources=OpsSourcesConfig(),
    )


def _rebind(config: OpsConfig, *bindings: Any) -> OpsConfig:
    graph = replace(config.graphs[0], source_bindings=bindings, explicit_source_bindings=True)
    return replace(config, graphs=(graph,))


class _OtherConfig(OpsConfig):
    """Statically an OpsConfig; the exact-type gate must refuse it."""


def _graph_refusals(root: Path) -> Iterator[tuple[OpsConfig, str]]:
    config = _config(root)
    binding = config.graphs[0].effective_source_bindings[0]
    second = replace(binding, alias="second", binding_id=graph_source_binding_id(_GRAPH, "second"))
    yield _OtherConfig(**vars(config)), "requires a configured PostgreSQL Server"
    yield replace(config, graphs=()), "configured Rust graph is unavailable"
    yield _config(root, enabled=False), "one enabled isolated source binding"
    yield _rebind(config, binding, second), "one enabled isolated source binding"
    yield _rebind(config, replace(binding, enabled=False)), "enabled isolated folder"
    yield _rebind(config, replace(binding, resolution_policy="allow-declared")), "enabled isolated folder"
    yield _rebind(config, replace(binding, source_kind=SourceKind.GIT_WORKING_TREE)), "enabled isolated folder"


def test_graph_admission_refuses_every_ineligible_selection(tmp_path: Path) -> None:
    assert resolve_rust_server_graph(_config(tmp_path), _GRAPH).graph_id == _GRAPH
    refusals = list(_graph_refusals(tmp_path))
    assert len(refusals) == 7
    for config, message in refusals:
        with pytest.raises(ValueError, match=message):
            resolve_rust_server_graph(config, _GRAPH)


@dataclass
class _Refresh:
    root: Path
    config: OpsConfig
    profile: Path
    reloads: list[OpsConfig] = field(default_factory=list)
    published: list[dict[str, Any]] = field(default_factory=list)

    def reload(self) -> OpsConfig:
        return self.reloads.pop(0) if self.reloads else self.config

    def run(self) -> LoadSummary:
        return rust_server_refresh.refresh_configured_rust_graph(
            self.config, _GRAPH, profile_dir=self.profile, docker_socket=LocalDockerSocket(Path("/var/run/docker.sock")),
            reload_config=self.reload, publication_witness=PublicationPhaseWitness(),
        )


@contextmanager
def _refresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Refresh]:
    root = tmp_path / "source"
    root.mkdir()
    (root / "lib.rs").write_text("pub fn original() {}\n", encoding="utf-8")
    (root / "keep.py").write_text("VALUE = 1\n", encoding="utf-8")
    state = _Refresh(root, _config(root), prepare_synthetic_profile(tmp_path, monkeypatch))
    fake = FakeDockerBridge(tmp_path / "docker")
    guest = rust_server_guest("linux/arm64")
    original_init = controller.RustPilotController.__init__

    def init(instance: Any, *, docker_cli: str, sdk_image_id: str, profile_dir: Path, platform: str,
             local_socket: LocalDockerSocket) -> None:
        # The refresh owner selects the pinned Server guest; only the fake daemon substitutes its image.
        assert (sdk_image_id, platform, local_socket.path) == (
            guest.manifest_digest, guest.platform, Path("/var/run/docker.sock"))
        original_init(instance, docker_cli=docker_cli, sdk_image_id=IMAGE, profile_dir=profile_dir, platform=platform)

    def publish(*args: Any, **kwargs: Any) -> LoadSummary:
        state.published.append(kwargs | {"psql_args": args[0], "witnessed": args[1]})
        kwargs["before_publication"]()
        return LoadSummary(repository_id=7, run_id=41, files=2)

    monkeypatch.setattr(controller.RustPilotController, "__init__", init)
    monkeypatch.setattr(controller, "_new_boundary", lambda docker: DockerBoundary(docker, runner=fake.as_runner()))
    monkeypatch.setattr(rust_server_refresh.platform, "machine", lambda: "aarch64")
    monkeypatch.setattr(rust_server_refresh.shutil, "which", lambda name, *a, **k: "/usr/bin/docker")
    monkeypatch.setattr(rust_server_refresh, "publish_rust_pilot_generation", publish)
    yield state


def test_refresh_binds_owner_generations_target_and_pinned_guest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _refresh(tmp_path, monkeypatch) as state:
        assert state.run().run_id == 41
        (call,) = state.published
        graph = resolve_rust_server_graph(state.config, _GRAPH)
        binding_id = graph.bindings[0].binding_id
        assert call["rust_target"] == RustPreparedTarget(_GRAPH, binding_id, f"repo1:{_GRAPH}")
        assert call["config_generation"] == rust_server_config_generation(state.config, graph)
        assert call["source_generation"].startswith("sg1:") and len(call["source_generation"]) == 68
        assert call["legacy_extractor_generation"] == extractor_generation(graph.source)
        assert call["legacy_canonicalizer_generation"] == canonicalizer_generation()
        assert call["guest_manifest_digest"] == rust_server_guest("linux/arm64").manifest_digest
        assert (call["root_path"], call["repository_identity"]) == (f"graph:{_GRAPH}", f"repo1:{_GRAPH}")
        assert call["password"] == "public-synthetic-fixture" and call["psql_args"][-1] == "cloe_rust_fixture"
        witnessed = call["witnessed"]
        assert type(witnessed) is WitnessedCanonicalization
        assert {item.path for item in witnessed.observations if item.kind == "rust.item"} == {"lib.rs"}


def _changed_config(state: _Refresh) -> OpsConfig:
    return replace(state.config, graphs=(replace(state.config.graphs[0], exclude_paths=("vendor",)),))


@pytest.mark.parametrize("when", ("before-publication", "final-transaction"))
def test_configuration_change_during_refresh_refuses(when: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _refresh(tmp_path, monkeypatch) as state:
        changed = _changed_config(state)
        state.reloads = [changed] if when == "before-publication" else [state.config, changed]
        with pytest.raises(ValueError, match="configuration changed during refresh"):
            state.run()
        # The final-transaction recheck is the callback handed to the publisher, not a pre-check only.
        assert len(state.published) == (when == "final-transaction")


def test_source_change_during_refresh_refuses_before_publication(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _refresh(tmp_path, monkeypatch) as state:
        original = rust_server_refresh.canonicalize_rust_pilot

        def mutate(*args: Any, **kwargs: Any) -> WitnessedCanonicalization:
            (state.root / "late.rs").write_text("pub fn late() {}\n", encoding="utf-8")
            return original(*args, **kwargs)

        monkeypatch.setattr(rust_server_refresh, "canonicalize_rust_pilot", mutate)
        with pytest.raises(ValueError, match="source snapshot changed during refresh"):
            state.run()
        assert not state.published


def test_parser_refusal_refuses_the_whole_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _refresh(tmp_path, monkeypatch) as state:
        (state.root / "lib.rs").write_bytes(b"\xff")
        with pytest.raises(ValueError, match="incomplete parser snapshot"):
            state.run()
        assert not state.published


def _refusals(root: Path) -> Iterator[tuple[OpsConfig, str]]:
    config = _config(root)
    binding = config.graphs[0].effective_source_bindings[0]
    yield _rebind(config, replace(binding, include_paths=("src",))), "root folder selection without include paths"
    yield _rebind(config, replace(binding, logical_root="src")), "root folder selection without include paths"
    for role in (READ_STATUS_ROLE, COORDINATOR_CONTROL_ROLE):
        yield replace(config, postgres=replace(config.postgres, user=role)), "requires the configured graph writer"
    yield replace(config, postgres=replace(config.postgres, password=None)), "explicit configured PostgreSQL password"


def test_refresh_refuses_selection_role_and_credentials_before_docker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("Docker work started")

    monkeypatch.setattr(rust_server_refresh, "RustPilotController", forbidden)
    monkeypatch.setattr(rust_server_refresh, "rust_server_guest", forbidden)
    monkeypatch.delenv("PGPASSWORD", raising=False)
    for config, message in _refusals(tmp_path):
        with pytest.raises(ValueError, match=message):
            rust_server_refresh.refresh_configured_rust_graph(
                config, _GRAPH, profile_dir=tmp_path, docker_socket=LocalDockerSocket(tmp_path / "d.sock"),
                reload_config=lambda: config, publication_witness=PublicationPhaseWitness(),
            )


@pytest.mark.parametrize("command", ("refresh-rust-graph", "rust-locations"))
def test_cli_refuses_sqlite_storage_before_loading_configuration(
    command: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    config_path = tmp_path / "local.toml"
    config_path.write_text('[storage]\nbackend = "sqlite"\n', encoding="utf-8")

    def forbidden(_args: object) -> OpsConfig:
        raise AssertionError("configuration loaded for SQLite storage")

    monkeypatch.setattr(cli, "load_ops_config_from_args", forbidden)
    extra = ["--profile-dir", str(tmp_path)] if command == "refresh-rust-graph" else ["rust.function:x"]
    assert cli.main(["ops", command, _GRAPH, *extra, "--config", str(config_path)]) == 1
    assert "require PostgreSQL Server storage" in capsys.readouterr().err


@pytest.mark.parametrize("committed", (True, False))
def test_cli_reports_rust_publication_settlement_separately(
    committed: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    config_path = tmp_path / "server.toml"
    config_path.write_text('[storage]\nbackend = "postgresql"\n', encoding="utf-8")
    config = _config(tmp_path)

    def refresh(_config: OpsConfig, _graph: str, *, publication_witness: PublicationPhaseWitness,
                **_kwargs: object) -> LoadSummary:
        for phase in (PublicationPhase.FINAL_TRANSACTION, PublicationPhase.COMMIT_ATTEMPTED,
                      PublicationPhase.RECONCILING):
            publication_witness.advance(phase)
        if committed:
            publication_witness.advance(PublicationPhase.COMMITTED)
            return LoadSummary(repository_id=7, run_id=41, files=2)
        raise StorageCommitUnknownError("staged publication commit is unknown")

    monkeypatch.setattr(cli, "load_ops_config_from_args", lambda _args: config)
    monkeypatch.setattr(rust_server_refresh, "refresh_configured_rust_graph", refresh)
    status = cli.main(["ops", "refresh-rust-graph", _GRAPH, "--profile-dir", str(tmp_path),
                       "--config", str(config_path)])
    out, err = capsys.readouterr()
    if committed:
        assert (status, json.loads(out)) == (0, {"files": 2, "run_id": 41, "status": "completed"})
    else:
        assert status == 1 and not out
        assert "Rust publication settlement: reconciling" in err and "commit is unknown" in err


def test_guest_manifest_binds_the_extractor_generation_only() -> None:
    base = {
        "legacy_extractor_generation": "eg1:" + "a" * 64, "legacy_canonicalizer_generation": "kg1:" + "b" * 64,
        "lock_sha256": "c" * 64, "helper_closure_sha256": "d" * 64,
    }
    amd64, arm64 = (rust_server_guest(p).manifest_digest for p in ("linux/amd64", "linux/arm64"))
    first = rust_publication_generations(**base, guest_manifest_digest=amd64)
    second = rust_publication_generations(**base, guest_manifest_digest=arm64)
    assert first[0] != second[0] and first[1] == second[1]
    assert rust_publication_generations(**base)[0] not in (first[0], second[0])


def test_guest_runtimes_stay_distinct() -> None:
    assert (SERVER_GUEST_PYTHON_VERSION, QUALIFICATION_PYTHON_VERSION) == ("3.13.18", "3.13.12")
    assert {rust_server_guest(p).platform for p in ("linux/amd64", "linux/arm64")} == {"linux/amd64", "linux/arm64"}
    with pytest.raises(ValueError, match="unsupported Rust Server guest platform"):
        rust_server_guest("")


_BLOCKED = (
    "common_lore_index.extractors.rust_pilot", "common_lore_index.canonicalization.rust_pilot_family",
    "common_lore_index.ops.rust_server_refresh", "common_lore_index.ops.rust_graph_target",
    "common_lore_index.ops.rust_pilot_publication", "common_lore_index.server.postgres_rust_read_store",
    "common_lore_index.storage.postgres_rust_locations", "common_lore_index.storage.rust_direct_authority",
    "common_lore_index.storage.staged_prepared_refresh", "tree_sitter",
)
_ORDINARY = (
    "common_lore_index.ops.refresh", "common_lore_index.ops.refresh_graphs", "common_lore_index.ops.local_refresh",
    "common_lore_index.runtime.local", "common_lore_index.storage.staged_ingestion",
    "common_lore_index.server.canonical_read_store", "common_lore_index.server._mcp_dispatch",
    "common_lore_index.cli.main",
)
_PROBE = """
import importlib, importlib.abc, sys
blocked = tuple(sys.argv[2].split(","))
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if any(name == item or name.startswith(item + ".") for item in blocked):
            raise ImportError("blocked Rust component: " + name)
        return None
sys.path.insert(0, sys.argv[1])
sys.meta_path.insert(0, Block())
for name in sys.argv[3].split(","):
    importlib.import_module(name)
from common_lore_index.cli.parser import build_parser
build_parser().parse_args(["ops", "rust-locations", "graph", "rust.function:x"])
print("ok")
"""


def test_ordinary_server_and_local_owners_load_without_the_rust_component(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-c", _PROBE, str(_SRC), ",".join(_BLOCKED), ",".join(_ORDINARY)],
        capture_output=True, text=True, timeout=120, cwd=tmp_path, check=False,
    )
    assert (result.returncode, result.stdout.strip()) == (0, "ok"), result.stderr[-2000:]
