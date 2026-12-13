"""Prove the ported W2 study engine (W2-BUILD-9) against a generated Docker double.

W2-BUILD-10 dropped the uncalled ``execute_live_owner`` and ``run_rank_operation`` glue; the last test pins that.
W2-BUILD-12 binds a ``container:<id>`` network to a database container carrying ``SEALED_DATABASE_LABEL``.
"""

import json
from typing import Any

import pytest

import retrieval_evaluation_w2_rank_adapters as adapters
from retrieval_supplement_primitives import digest_bytes

SDK = "sha256:" + "a" * 64
POSTGRES = "sha256:" + "b" * 64
LABEL = "org.common-lore-index.phase"


class GeneratedDocker:
    """A Docker double that labels what it creates and answers inspect, ps and rm from its own table."""

    def __init__(self, *, architecture: bytes = b"arm64\n") -> None:
        self.architecture = architecture
        self.containers: dict[str, tuple[str, str]] = {}
        self.calls: list[tuple[str, ...]] = []

    def add(self, image: str, label: str = adapters.SEALED_STUDY_LABEL) -> str:
        container = digest_bytes(f"generated-{len(self.containers)}".encode()).removeprefix("sha256:")
        self.containers[container] = (image, label)
        return container

    def __call__(self, *args: str, **kwargs: Any) -> bytes:
        self.calls.append(args)
        operation = args[0]
        if operation == "info":
            return self.architecture
        if operation == "image":
            return f"{args[2]} arm64\n".encode()
        if operation == "ps":
            label = args[-1].removeprefix(f"label={LABEL}=")
            return "".join(f"{key}\n" for key, (_, value) in self.containers.items() if value == label).encode()
        if operation == "inspect":
            image, label = self.containers[args[1]]
            return json.dumps([{"Id": args[1], "Image": image, "Config": {"Labels": {LABEL: label}}}]).encode()
        if operation == "create":
            assert args[1:7] == ("--pull", "never", "--platform", "linux/arm64", "--label",
                                 f"{LABEL}={adapters.SEALED_STUDY_LABEL}")
            return self.add(SDK).encode() + b"\n"
        if operation == "rm":
            self.containers.pop(args[2])
            return b""
        return b"ran"


def _recipe(network: str = "none", *before: str) -> tuple[str, ...]:
    return (*before, "--network", network, "--entrypoint", "python3", SDK, "-c", "generated")


def test_the_study_engine_owns_only_what_it_created() -> None:
    docker = GeneratedDocker()
    engine = adapters.StudyEngine(docker, sdk=SDK, postgres=POSTGRES)
    engine.verify_native_inputs()
    database = docker.add(POSTGRES, label=adapters.SEALED_DATABASE_LABEL)
    created = engine.create(*_recipe(f"container:{database}"))
    assert created in docker.containers and engine.list_study_containers() == (created,)
    assert engine.command("start", "--attach", created) == b"ran"
    assert engine.command("exec", "-i", created, "python3") == b"ran"
    assert engine.command("inspect", created).startswith(b"[")
    for call, code in (
        (lambda: engine.command("start", database), "command_owner"),
        (lambda: engine.command("logs", created), "command_shape"),
        (lambda: engine.command("exec", "-i"), "command_shape"),
        (lambda: engine.create(*_recipe("none", "--label", "x")), "recipe_override"),
        (lambda: engine.create(*_recipe("none", "--privileged=true")), "recipe_override"),
        (lambda: engine.create("--network", "none", "--entrypoint", "sh", SDK), "entry"),
        (lambda: engine.create("--entrypoint", "python3", SDK), "recipe_shape"),
        (lambda: engine.create("--entrypoint", "python3", SDK, "--network", "none"), "network"),
        (lambda: engine.create(*_recipe("host")), "network"),
        (lambda: engine.create(*_recipe(f"container:{created}")), "container_binding"),
        (lambda: engine.remove(created, POSTGRES), "remove_owner"),
        (lambda: engine.remove(database, SDK), "remove_owner"),
        (lambda: engine.verify_native_inputs(), "prior_resources"),
    ):
        with pytest.raises(ValueError, match=f"^w2_study_engine:{code}$"):
            call()
    engine.remove(created, SDK)
    assert created not in docker.containers and ("rm", "-fv", created) in docker.calls
    with pytest.raises(ValueError, match="^w2_study_engine:remove_owner$"):
        engine.remove(created, SDK)


def test_the_study_engine_refuses_a_foreign_platform_or_label() -> None:
    with pytest.raises(ValueError, match="^w2_study_engine:native_platform$"):
        adapters.StudyEngine(GeneratedDocker(architecture=b"x86_64\n"), sdk=SDK, postgres=POSTGRES).verify_native_inputs()
    docker = GeneratedDocker()
    engine = adapters.StudyEngine(docker, sdk=SDK, postgres=POSTGRES)
    foreign = docker.add(POSTGRES, label="generated-other-phase")
    study = docker.add(POSTGRES)
    wrong_image = docker.add(SDK, label=adapters.SEALED_DATABASE_LABEL)
    for network in (foreign, study, wrong_image):
        with pytest.raises(ValueError, match="^w2_study_engine:container_binding$"):
            engine.create(*_recipe(f"container:{network}"))
    docker.containers.pop(study)
    docker.containers["not-an-id"] = (SDK, adapters.SEALED_STUDY_LABEL)
    with pytest.raises(ValueError, match="^w2_study_engine:label_census$"):
        engine.list_study_containers()


def test_the_dropped_owner_and_rank_operation_glue_is_absent() -> None:
    assert not {"execute_live_owner", "OwnerPaths", "run_rank_operation", "RankPaths"} & set(vars(adapters))
