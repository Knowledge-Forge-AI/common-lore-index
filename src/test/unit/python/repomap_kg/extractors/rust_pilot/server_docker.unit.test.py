"""The production guest uses only an explicitly selected local daemon."""

import json
from pathlib import Path
import socket
from types import SimpleNamespace

import pytest

from common_lore_index.extractors.rust_pilot import server_docker
from common_lore_index.extractors.rust_pilot.docker_boundary import DockerRefused
from common_lore_index.extractors.rust_pilot.server_guest import rust_server_guest


def test_server_client_ignores_ambient_docker_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    guest = rust_server_guest("linux/arm64")
    path = tmp_path / "d.sock"
    # A dedicated, user-owned client keeps the trusted-ancestor check honest
    # on hosts whose interpreter lives under an untrusted toolcache.
    cli = tmp_path / "bin" / "docker"
    cli.parent.mkdir(mode=0o700)
    cli.write_text("#!/bin/sh\nexit 0\n")
    cli.chmod(0o755)
    monkeypatch.setenv("DOCKER_CONTEXT", "foreign")
    monkeypatch.setenv("DOCKER_HOST", "tcp://example.invalid:2375")

    config_paths = []

    def bounded(argv, **kwargs):
        assert argv[0] == str(cli)
        assert argv[1] == "--config"
        config = Path(argv[2])
        assert config.is_dir() and not list(config.iterdir())
        assert argv[3:] == ["--host", f"unix://{path.resolve()}", "image", "inspect", guest.image_reference]
        assert kwargs["env"] == {}
        config_paths.append(config)
        return SimpleNamespace(clean=True, stdout=json.dumps([
            {"Id": guest.config_digest, "Os": "linux", "Architecture": "arm64"},
        ]).encode())

    monkeypatch.setattr(server_docker, "run_bounded", bounded)
    with socket.socket(socket.AF_UNIX) as daemon:
        with monkeypatch.context() as socket_context:
            socket_context.chdir(tmp_path)
            daemon.bind(path.name)
        boundary, image_id = server_docker.server_docker_boundary(
            str(cli), server_docker.LocalDockerSocket(path), guest.manifest_digest, guest.platform,
        )
        assert image_id == guest.config_digest
        assert boundary.journal == [("image", "inspect", guest.image_reference)]
        assert len(config_paths) == 1 and not config_paths[0].exists()
        with pytest.raises(DockerRefused, match="unadmitted_rust_server_guest"):
            server_docker.server_docker_boundary(
                str(cli), server_docker.LocalDockerSocket(path), "sha256:" + "a" * 64, guest.platform,
            )

    with pytest.raises(DockerRefused, match="local_docker_socket_required"):
        server_docker.LocalDockerSocket(tmp_path / "missing").validated_path()
