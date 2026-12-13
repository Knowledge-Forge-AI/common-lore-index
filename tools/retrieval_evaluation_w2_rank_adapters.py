"""The ported W2 study engine (W2-BUILD-9, narrowed by W2-BUILD-10).

``StudyEngine`` is the mechanical port of ``draft-w2-owned-study-engine.py``: it binds staged role containers to one
disposable native owner label, and creates, commands and removes only the containers it created. W2-BUILD-10's rank
launch is its caller.

W2-BUILD-9 also ported ``execute_live_owner`` and ``run_rank_operation`` (with ``OwnerPaths`` and ``RankPaths``) from
``draft-w2-owned-live-study-adapters.py`` and ``draft-w2-owned-live-rank-operation.py``. Nothing in tree supplied
their collaborators, so W2-BUILD-10 dropped them before any seal: the rank launch
(``retrieval_evaluation_w2_rank_launch``) replaces ``run_rank_operation``, and W2-BUILD-11 owns the grade half of
``execute_live_owner``. See "Ported glue dropped (W2-BUILD-10)" in ``docs/specs/cloe-w2-successor-build-v1.md``.

W2-BUILD-12 changes one check. The draft required a ``container:<id>`` network container to carry the study label,
but ``verify_native_inputs`` requires an empty study-label census, so no live database could satisfy both. A network
container must now run the PostgreSQL image and carry its own label, ``SEALED_DATABASE_LABEL``; a study-labelled or
unlabelled one is refused (``w2_study_engine:container_binding``). See "Database container label (W2-BUILD-12)".
"""

from collections.abc import Callable
import json
import re
from typing import Any

from retrieval_supplement_primitives import require

_ID = re.compile(r"[0-9a-f]{64}\Z")
_LABEL_KEY = "org.common-lore-index.phase"
SEALED_STUDY_LABEL = "rc010-w2-owned-sealed-study"
SEALED_DATABASE_LABEL = "rc010-w2-owned-sealed-database"


class StudyEngine:
    """Create, command and remove only containers this engine created under the study label."""

    def __init__(self, run_docker: Callable[..., bytes], *, sdk: str, postgres: str):
        self._docker = run_docker
        self._sdk = sdk
        self._postgres = postgres
        self._owned: set[str] = set()

    def list_study_containers(self) -> tuple[str, ...]:
        label = f"label={_LABEL_KEY}={SEALED_STUDY_LABEL}"
        ids = self._docker("ps", "-aq", "--no-trunc", "--filter", label).decode("ascii").splitlines()
        require(len(set(ids)) == len(ids) and all(_ID.fullmatch(value) for value in ids),
                "w2_study_engine:label_census")
        return tuple(ids)

    def _verify(self, container: str, expected_image: str, label: str = SEALED_STUDY_LABEL) -> None:
        require(bool(_ID.fullmatch(container)), "w2_study_engine:container_id")
        row, = json.loads(self._docker("inspect", container))
        require(row["Id"] == container and row["Image"] == expected_image
                and (row["Config"]["Labels"] or {}).get(_LABEL_KEY) == label,
                "w2_study_engine:container_binding")

    def verify_native_inputs(self) -> None:
        require(self._docker("info", "--format", "{{.Architecture}}").strip() in {b"aarch64", b"arm64"},
                "w2_study_engine:native_platform")
        for image in (self._sdk, self._postgres):
            require(self._docker("image", "inspect", image, "--format", "{{.Id}} {{.Architecture}}").split()
                    == [image.encode("ascii"), b"arm64"], "w2_study_engine:image_binding")
        require(not self.list_study_containers(), "w2_study_engine:prior_resources")

    def create(self, *args: str) -> str:
        recipe = tuple(args)
        require(recipe.count("--network") == recipe.count("--entrypoint") == 1,
                "w2_study_engine:recipe_shape")
        entry = recipe.index("--entrypoint")
        require(recipe[entry + 1:entry + 3] == ("python3", self._sdk), "w2_study_engine:entry")
        forbidden = {"--label", "-l", "--label-file", "--pull", "--platform", "--privileged"}
        require(not any(arg.split("=", 1)[0] in forbidden for arg in recipe[:entry]), "w2_study_engine:recipe_override")
        network_index = recipe.index("--network") + 1
        require(network_index < entry, "w2_study_engine:network")
        network = recipe[network_index]
        if network != "none":
            require(network.startswith("container:"), "w2_study_engine:network")
            self._verify(network.removeprefix("container:"), self._postgres, SEALED_DATABASE_LABEL)
        command = self._docker("create", "--pull", "never", "--platform", "linux/arm64",
                               "--label", f"{_LABEL_KEY}={SEALED_STUDY_LABEL}", *recipe)
        container = command.decode("ascii").strip()
        require(bool(_ID.fullmatch(container)) and container not in self._owned, "w2_study_engine:created_id")
        self._owned.add(container)
        return container

    def command(self, operation: str, *args: str, **kwargs: Any) -> bytes:
        if operation == "inspect":
            require(bool(args), "w2_study_engine:command_shape")
            container = args[0]
        else:
            switches = {"start": "--attach", "exec": "-i"}
            require(operation in switches and bool(args), "w2_study_engine:command_shape")
            index = int(args[0] == switches[operation])
            require(len(args) > index, "w2_study_engine:command_shape")
            container = args[index]
        require(container in self._owned, "w2_study_engine:command_owner")
        self._verify(container, self._sdk)
        return self._docker(operation, *args, **kwargs)

    def remove(self, container: str, expected_image: str) -> None:
        require(expected_image == self._sdk and container in self._owned, "w2_study_engine:remove_owner")
        self._verify(container, expected_image)
        self._docker("rm", "-fv", container)
        require(container not in self.list_study_containers(), "w2_study_engine:cleanup")
        self._owned.remove(container)
