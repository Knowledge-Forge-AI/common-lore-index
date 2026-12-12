"""Configured Rust CLI routing over synthetic parser input and PostgreSQL."""

from dataclasses import replace
from pathlib import Path
import json

import psycopg
from psycopg import sql
import pytest

import common_lore_index.cli as cli
from common_lore_index.extractors.rust_pilot import controller
from common_lore_index.extractors.rust_pilot.docker_boundary import DockerBoundary
from common_lore_index.extractors.rust_pilot.server_guest import rust_server_guest
from common_lore_index.ops import rust_server_refresh
from common_lore_index.runtime.database_role_contract import READ_STATUS_ROLE
from common_lore_index.ops.config_records import (
    OpsConfig, OpsGraphConfig, OpsPostgresConfig, OpsRuntimeConfig,
    OpsServerMemoryConfig, OpsServiceConfig, OpsSourcesConfig,
)
from common_lore_index.storage import apply_migrations, default_rdbms_root
from common_lore_index.storage.canonical import query_canonical_node_records
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.rust_pilot_fake_docker import FakeDockerBridge, IMAGE
from common_lore_index_test_support.rust_pilot_semantic_fixtures import prepare_synthetic_profile


def test_rust_server_commands_publish_and_keep_previous_run_on_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "source"
    root.mkdir()
    source = root / "lib.rs"
    source.write_text("pub fn original() {}\n", encoding="utf-8")
    (root / "keep.py").write_text("VALUE = 1\n", encoding="utf-8")
    profile = prepare_synthetic_profile(tmp_path, monkeypatch)
    fake = FakeDockerBridge(tmp_path / "docker")
    guest = rust_server_guest("linux/arm64")
    original_init = controller.RustPilotController.__init__

    def init(instance, *, docker_cli, sdk_image_id, profile_dir, platform, local_socket):
        # Keep the real controller, custody checks and observed writer. Only
        # this synthetic integration substitutes the old fake guest.
        assert (sdk_image_id, platform) == (guest.manifest_digest, guest.platform)
        assert local_socket.path == Path("/var/run/docker.sock")
        original_init(instance, docker_cli=docker_cli, sdk_image_id=IMAGE,
                      profile_dir=profile_dir, platform=platform)

    monkeypatch.setattr(controller.RustPilotController, "__init__", init)
    monkeypatch.setattr(controller, "_new_boundary", lambda cli: DockerBoundary(cli, runner=fake.as_runner()))
    monkeypatch.setattr(rust_server_refresh.platform, "machine", lambda: "aarch64")
    original_which = rust_server_refresh.shutil.which
    monkeypatch.setattr(
        rust_server_refresh.shutil, "which",
        lambda name, *args, **kwargs: "/usr/bin/docker" if name == "docker" else original_which(name, *args, **kwargs),
    )

    config_path = tmp_path / "graph.toml"
    config_path.write_text('[storage]\nbackend = "postgresql"\n', encoding="utf-8")
    refresh = ["ops", "refresh-rust-graph", "rust-fixture", "--config", str(config_path),
               "--profile-dir", str(profile)]
    with temporary_postgres() as postgres:
        apply_migrations(default_rdbms_root(), postgres.psql_args, psql_command=postgres.psql_command)
        graph = OpsGraphConfig(
            id="rust-fixture", name="Rust fixture", root_path=str(root), root_path_expanded=str(root),
            repository_name="rust-fixture", privacy="public-dev", enabled=True, mcp_visible=False,
            extractor_profile="default", refresh_policy="manual", database=postgres.database,
        )
        config = OpsConfig(
            config_path=str(config_path), config_home=None, config_files=(), schema_version=1,
            service=OpsServiceConfig("server", "stdio", "info"),
            postgres=OpsPostgresConfig(postgres.host, postgres.port, postgres.database, postgres.user,
                                       password=postgres.password),
            runtime=OpsRuntimeConfig(), graphs=(graph,),
            server_memory=OpsServerMemoryConfig(False, "", "", "read-only"), sources=OpsSourcesConfig(),
        )
        monkeypatch.setattr(cli, "load_ops_config_from_args", lambda _args: config)
        assert cli.main(refresh) == 0
        first = json.loads(capsys.readouterr().out)
        (node,) = query_canonical_node_records(postgres.psql_args, root_path="graph:rust-fixture", kind="rust.function")
        locate = ["ops", "rust-locations", "rust-fixture", node.canonical_key, "--config", str(config_path)]
        assert cli.main(locate) == 0
        found = json.loads(capsys.readouterr().out)
        assert found["run_id"] == first["run_id"]
        assert found["locations"] == [{"path": "lib.rs", "start_line": 1, "end_line": 1}]

        writer_config = config
        monkeypatch.setenv("PGPASSWORD", postgres.password)
        config = replace(config, postgres=replace(config.postgres, password=None))
        assert cli.main(locate) == 1
        assert "require an explicit configured PostgreSQL password" in capsys.readouterr().err
        assert cli.main(refresh) == 1
        assert "require an explicit configured PostgreSQL password" in capsys.readouterr().err
        monkeypatch.delenv("PGPASSWORD")
        config = writer_config
        monkeypatch.setenv("PGHOSTADDR", "192.0.2.1")
        assert cli.main(locate) == 1
        assert "refuse ambient PostgreSQL" in capsys.readouterr().err
        monkeypatch.delenv("PGHOSTADDR")
        reader_password = "public-generated-reader-fixture"
        with psycopg.connect(
            host=postgres.host, port=postgres.port, dbname=postgres.database,
            user=postgres.user, password=postgres.password,
        ) as admin:
            _provision_read_status_role(admin, reader_password)
            admin.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA public TO {}").format(
                sql.Identifier(READ_STATUS_ROLE),
            ))
        config = replace(config, postgres=replace(
            config.postgres, user=READ_STATUS_ROLE, password=reader_password,
        ))
        assert cli.main(locate) == 0
        assert json.loads(capsys.readouterr().out) == found
        assert cli.main(refresh) == 1
        assert "requires the configured graph writer" in capsys.readouterr().err
        config = writer_config

        source.write_bytes(b"\xff")
        assert cli.main(refresh) == 1
        assert "incomplete parser snapshot" in capsys.readouterr().err
        assert cli.main(locate) == 0
        assert json.loads(capsys.readouterr().out) == found

        source.unlink()
        assert cli.main(refresh) == 0
        current = json.loads(capsys.readouterr().out)
        assert current["run_id"] > first["run_id"]
        assert cli.main(locate) == 0
        assert json.loads(capsys.readouterr().out)["locations"] == []
        assert cli.main(locate + ["--run-id", str(first["run_id"])]) == 1
        stale = json.loads(capsys.readouterr().out)
        assert stale["authority_status"] != "eligible" and stale["locations"] == []


def _provision_read_status_role(admin: psycopg.Connection, password: str) -> None:
    """Mirror database_roles._role_sql: roles are cluster-global on the session cluster."""
    role, name = sql.Identifier(READ_STATUS_ROLE), sql.Literal(READ_STATUS_ROLE)
    admin.execute(sql.SQL(
        "DO $cloe$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = {}) "
        "THEN CREATE ROLE {} LOGIN; END IF; END $cloe$"
    ).format(name, role))
    admin.execute(sql.SQL(
        "DO $cloe$ DECLARE granted record; BEGIN FOR granted IN "
        "SELECT parent.rolname FROM pg_auth_members AS membership "
        "JOIN pg_roles AS member ON member.oid = membership.member "
        "JOIN pg_roles AS parent ON parent.oid = membership.roleid "
        "WHERE member.rolname = {} LOOP "
        "EXECUTE format('REVOKE %I FROM %I', granted.rolname, {}); END LOOP; END $cloe$"
    ).format(name, name))
    admin.execute(sql.SQL(
        "ALTER ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION "
        "NOBYPASSRLS PASSWORD {}"
    ).format(role, sql.Literal(password)))
