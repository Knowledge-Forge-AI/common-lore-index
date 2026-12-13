"""Run the W2 rank launch (W2-BUILD-10) on a real disposable role container with generated data.

The role is the release-pinned arm64 Python image, created by ``StudyEngine`` under the study label with
``--network none``, a read-only root, all capabilities dropped and same-path bind mounts. Inside it, the generated
bootstrap runs the shipped role ``main`` with generated routes, so every native slot starts a real child process in
Linux through ``receive_native_execution``. The launcher then reads the attempt back on the host and writes the exit.
"""

import json
from pathlib import Path
import shutil
from typing import Any

import pytest

from common_lore_index.runtime.release import PYTHON_RELEASE_IMAGE
from common_lore_index_test_support.postgres_container_config import TEST_POSTGRES_IMAGE
from common_lore_index_test_support.w2_rank_world import ATTEMPT, RankWorld, build_world, grant_for
import retrieval_evaluation_w2_rank_launch as launch
from retrieval_evaluation_w2_rank_adapters import SEALED_STUDY_LABEL
from retrieval_evaluation_w2_rank_exit import read_rank_exit
from retrieval_evaluation_w2_rank_supervisor import DockerCli
from retrieval_supplement_primitives import digest_bytes

REPO = Path(launch.__file__).resolve().parents[1]
BOOTSTRAP = REPO / "src/test/support/python/common_lore_index_test_support/w2_rank_role_bootstrap.py"
ROLE_PYTHON = "/usr/local/bin/python3"


def _image(cli: DockerCli, reference: str) -> str:
    """The local arm64 image ID of a digest-pinned reference, pulled by digest only if absent."""
    if cli("image", "inspect", reference, "--format", "{{.Id}}", check=False).strip() == b"":
        cli("pull", "--platform", "linux/arm64", reference, timeout=600)
    identifier, architecture = cli("image", "inspect", reference, "--format", "{{.Id}} {{.Architecture}}").split()
    assert architecture == b"arm64"
    return identifier.decode("ascii")


@pytest.fixture
def docker() -> DockerCli:
    path = shutil.which("docker") or "/usr/local/bin/docker"
    if not Path(path).exists():
        pytest.fail("the W2 rank launch integration test needs a Docker CLI")
    cli = DockerCli(str(Path(path).resolve()))
    if cli("info", "--format", "{{.Architecture}}").strip() not in {b"aarch64", b"arm64"}:
        pytest.skip("the W2 study engine requires a native arm64 Docker engine")
    return cli


def _census(docker: DockerCli) -> list[str]:
    label = f"label=org.common-lore-index.phase={SEALED_STUDY_LABEL}"
    return docker("ps", "-aq", "--no-trunc", "--filter", label).decode("ascii").split()


def _role(world: RankWorld) -> launch.RoleSpec:
    return launch.RoleSpec(
        "none", BOOTSTRAP, (REPO / "tools", REPO / "src/main/python", REPO / "src/test/support/python"),
        ((REPO, False), (world.roots["work"], False), (world.roots["receipts"], True)),
        extra_args=(str(world.config),))


def _launch(world: RankWorld, docker: DockerCli, grant: bytes) -> bytes:
    roots = world.roots
    return launch.launch_rank(
        grant_raw=grant, expected_grant_sha256=digest_bytes(grant), inputs_root=roots["inputs"],
        request_root=roots["requests"], attempts_root=roots["attempts"], ledger_root=roots["ledger"],
        exit_root=roots["exits"], role=_role(world), run_docker=docker, checkout=world.checkout, timeout_seconds=600)


@pytest.fixture
def ranked(tmp_path: Path, docker: DockerCli) -> Any:
    assert _census(docker) == []
    world = build_world(tmp_path.resolve(), python=ROLE_PYTHON)
    images = {"sdk": _image(docker, PYTHON_RELEASE_IMAGE), "postgres": _image(docker, TEST_POSTGRES_IMAGE)}
    yield world, docker, images
    for container in _census(docker):
        docker("rm", "-fv", container)


def test_a_generated_rank_on_a_disposable_role_writes_an_exit_and_refuses_replay(ranked: Any) -> None:
    world, docker, images = ranked
    grant = grant_for(world, _role(world), **images)
    raw = _launch(world, docker, grant)
    receipt = read_rank_exit(raw, digest_bytes(raw))
    assert (receipt["observation_count"], receipt["delivered_frames"]) == (216, 36)
    assert receipt["role"]["sdk_image"] == images["sdk"] and receipt["role"]["exit_code"] == 0
    assert receipt["role"]["entry_sha256"] == digest_bytes(BOOTSTRAP.read_bytes())
    assert receipt["role_cleanup"] == {"created": 1, "removed": 1, "label_census_after": 0}
    assert _census(docker) == []
    assert docker("ps", "-aq", "--no-trunc", "--filter", f"id={receipt['role']['container_id']}").strip() == b""
    terminal = world.roots["attempts"] / ATTEMPT / "terminal.json"
    assert digest_bytes(terminal.read_bytes()) == receipt["rank_terminal_sha256"]
    assert json.loads(terminal.read_bytes())["status"] == "completed"
    assert len(list(world.roots["receipts"].iterdir())) == 36
    with pytest.raises(ValueError, match="^w2_rank_grant:replayed$"):
        _launch(world, docker, grant)
    assert _census(docker) == []


def test_a_failing_role_leaves_no_container_attempt_or_exit(ranked: Any) -> None:
    world, docker, images = ranked
    member = next(path for path in world.roots["requests"].rglob("*") if path.is_file())
    member.unlink()
    with pytest.raises(ValueError, match="^w2_rank:request$"):
        _launch(world, docker, grant_for(world, _role(world), **images))
    assert _census(docker) == []
    assert not list(world.roots["attempts"].iterdir()) and not list(world.roots["exits"].iterdir())
    assert len(list(world.roots["ledger"].iterdir())) == 1
