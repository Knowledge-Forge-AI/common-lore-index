"""Run the W2 teardown, grade release, grade and score (W2-BUILD-11) in real disposable roles on generated data.

The rank is the W2-BUILD-10 launch in a real role (generated bootstrap and routes). The grade-root identity probe and
the grade then run the shipped grade role entry, unmodified, in the release-pinned arm64 Python image with
``--network none``, a read-only root, all capabilities dropped and same-path bind mounts. On the implementation host
the engine reports a different ``(st_dev, st_ino)`` for a bind mount than the host does, so the release must carry
the identity the role sees; this test is the evidence that the probe and the grade agree.
"""

import json
import os
from pathlib import Path
import shutil
from typing import Any

import pytest

from common_lore_index.runtime.release import PYTHON_RELEASE_IMAGE
from common_lore_index_test_support.postgres_container_config import TEST_POSTGRES_IMAGE
from common_lore_index_test_support.w2_grade_world import (
    GradeWorld, grade_world, launch_arguments, release_arguments, teardown_receipt,
)
from common_lore_index_test_support.w2_rank_world import ATTEMPT, build_world, grant_for
import retrieval_evaluation_w2_grade_release as grade_release
from retrieval_evaluation_w2_grade_exit import read_grade_exit
from retrieval_evaluation_w2_heldout_grade import launch_grade
import retrieval_evaluation_w2_rank_launch as launch
from retrieval_evaluation_w2_rank_adapters import SEALED_STUDY_LABEL
from retrieval_evaluation_w2_rank_supervisor import DockerCli
from retrieval_supplement_primitives import digest_bytes

REPO = Path(launch.__file__).resolve().parents[1]
BOOTSTRAP = REPO / "src/test/support/python/common_lore_index_test_support/w2_rank_role_bootstrap.py"
ROLE_PYTHON = "/usr/local/bin/python3"
GRADE_ROLE = grade_release.shipped_grade_role(repo=REPO)


def _image(cli: DockerCli, reference: str) -> str:
    if cli("image", "inspect", reference, "--format", "{{.Id}}", check=False).strip() == b"":
        cli("pull", "--platform", "linux/arm64", reference, timeout=600)
    identifier, architecture = cli("image", "inspect", reference, "--format", "{{.Id}} {{.Architecture}}").split()
    assert architecture == b"arm64"
    return identifier.decode("ascii")


def _census(docker: DockerCli) -> list[str]:
    label = f"label=org.common-lore-index.phase={SEALED_STUDY_LABEL}"
    return docker("ps", "-aq", "--no-trunc", "--filter", label).decode("ascii").split()


@pytest.fixture
def graded(tmp_path: Path) -> Any:
    path = shutil.which("docker") or "/usr/local/bin/docker"
    if not Path(path).exists():
        pytest.fail("the W2 grade integration test needs a Docker CLI")
    docker = DockerCli(str(Path(path).resolve()))
    if docker("info", "--format", "{{.Architecture}}").strip() not in {b"aarch64", b"arm64"}:
        pytest.skip("the W2 study engine requires a native arm64 Docker engine")
    assert _census(docker) == []
    world = build_world(tmp_path.resolve(), python=ROLE_PYTHON)
    images = {"sdk": _image(docker, PYTHON_RELEASE_IMAGE), "postgres": _image(docker, TEST_POSTGRES_IMAGE)}
    role = launch.RoleSpec(
        "none", BOOTSTRAP, (REPO / "tools", REPO / "src/main/python", REPO / "src/test/support/python"),
        ((REPO, False), (world.roots["work"], False), (world.roots["receipts"], True)), extra_args=(str(world.config),))
    grant = grant_for(world, role, **images)
    roots = world.roots
    rank_exit = launch.launch_rank(
        grant_raw=grant, expected_grant_sha256=digest_bytes(grant), inputs_root=roots["inputs"],
        request_root=roots["requests"], attempts_root=roots["attempts"], ledger_root=roots["ledger"],
        exit_root=roots["exits"], role=role, run_docker=docker, checkout=world.checkout, timeout_seconds=600)
    yield grade_world(world, rank_exit), docker
    for container in _census(docker):
        docker("rm", "-fv", container)


def _release(world: GradeWorld, docker: DockerCli) -> tuple[bytes, bytes]:
    teardown = teardown_receipt(world, docker, database_census=lambda: ("postgres",))
    return grade_release.grade_release(**release_arguments(world, teardown, docker, GRADE_ROLE)), teardown


def test_a_generated_grade_runs_in_a_real_role_after_a_probed_release(graded: Any) -> None:
    world, docker = graded
    release_raw, teardown = _release(world, docker)
    assert _census(docker) == []
    identity = json.loads(release_raw)["grade_root_identity"]
    assert len(identity) == 2 and all(type(value) is int for value in identity)
    raw = launch_grade(**(launch_arguments(world, release_raw, teardown, docker, GRADE_ROLE) | {"timeout_seconds": 600}))
    receipt = read_grade_exit(raw, digest_bytes(raw))
    assert receipt["role"]["entry_sha256"] == digest_bytes(GRADE_ROLE.entry.read_bytes())
    assert receipt["role_cleanup"] == {"created": 1, "removed": 1, "label_census_after": 0}
    assert _census(docker) == []
    assert docker("ps", "-aq", "--no-trunc", "--filter", f"id={receipt['role']['container_id']}").strip() == b""
    terminal = json.loads((world.roots["grade"] / "terminal.json").read_bytes())
    assert terminal["status"] == "completed" and len(terminal["rows"]) == 216
    card = json.loads((world.roots["grade_exits"] / f"{ATTEMPT}.scorecard.json").read_bytes())
    assert card["assessment"]["delivery"]["delivered_frames"] == 36
    with pytest.raises(ValueError, match="^w2_grade_launch:grade_root$"):
        launch_grade(**launch_arguments(world, release_raw, teardown, docker, GRADE_ROLE))
    assert _census(docker) == []


def test_a_role_that_refuses_after_the_claim_uses_up_the_grade_root_and_writes_no_exit(graded: Any) -> None:
    world, docker = graded
    release_raw, teardown = _release(world, docker)
    (world.roots["custody"] / "catalog.json").unlink()
    with pytest.raises(ValueError, match="^io:member_missing$"):
        launch_grade(**(launch_arguments(world, release_raw, teardown, docker, GRADE_ROLE) | {"timeout_seconds": 600}))
    assert _census(docker) == [] and not list(world.roots["grade_exits"].iterdir())
    assert sorted(os.listdir(world.roots["grade"])) == ["claim.json", "terminal.json"]
    assert json.loads((world.roots["grade"] / "terminal.json").read_bytes())["status"] == "failed"
