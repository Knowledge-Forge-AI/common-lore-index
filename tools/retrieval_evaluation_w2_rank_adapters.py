"""Mechanical ports of the three W2 owned-rank drafts (W2-BUILD-9).

``StudyEngine`` ports ``draft-w2-owned-study-engine.py``: it binds staged role containers to one disposable native
owner label. ``execute_live_owner`` ports ``draft-w2-owned-live-study-adapters.py``: it binds the live owner callbacks
around exact role commands and operator input. ``run_rank_operation`` ports ``draft-w2-owned-live-rank-operation.py``:
it opens catalog custody for projection only and then runs the rank without a grade mount.

The port keeps the drafts' logic, names and refusal codes. It adds type annotations and docstrings only. Every
collaborator the drafts receive as a parameter (setup, channel, controller, owner, ``run_sealed_rank``, the owned
projection and rank roles, the grade callables) is supplied by the caller; no draft imports an out-of-tree module. The
in-process rank that those roles run is ``retrieval_evaluation_w2_rank_engine``. See the W2-BUILD-9 section of
``docs/specs/cloe-w2-successor-build-v1.md``.
"""

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
import json
from pathlib import Path
import re
from typing import Any

from retrieval_supplement_primitives import digest_bytes, digest_value, require, safe_id, strict_json

_ID = re.compile(r"[0-9a-f]{64}\Z")
_LABEL_KEY = "org.common-lore-index.phase"
SEALED_STUDY_LABEL = "rc010-w2-owned-sealed-study"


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

    def _verify(self, container: str, expected_image: str) -> None:
        require(bool(_ID.fullmatch(container)), "w2_study_engine:container_id")
        row, = json.loads(self._docker("inspect", container))
        require(row["Id"] == container and row["Image"] == expected_image
                and row["Config"]["Labels"][_LABEL_KEY] == SEALED_STUDY_LABEL,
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
            self._verify(network.removeprefix("container:"), self._postgres)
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


@dataclass(frozen=True, slots=True)
class OwnerPaths:
    rank_releases: Path
    grade_releases: Path
    release_inputs: Path
    ranking_root: Path
    rank_inputs: Path
    grade_private: Path
    grade_control: Path


def execute_live_owner(
    *,
    paths: OwnerPaths, engine: Any, setup: Any, channel: Any, controller: Any, owner: Any, run_sealed_rank: Any,
    verify_rank_exit: Any, prepare_grade: Any, execute_grade: Any,
    read_rank_release: Any, read_grade_release: Any,
    run_release: Any, grade_assessor: Any, grade_release_source: Path,
    stale_control_raw: bytes, custody: Any, announce_setup: Any, announce_grade_request: Any,
) -> Any:
    """Use a new disposable public setup, with a separately authorized custody callback."""
    engine.verify_native_inputs()
    rank_exit: Any = None
    prepared: Any = None
    setup_accounting: Any = None

    @contextmanager
    def open_setup() -> Any:
        with setup(observation_scope="public", retained_inputs=True) as (initial, capture):
            observed = capture()
            require(initial == observed.receipt_raw, "w2_live_owner:setup_initial_drift")
            announce_setup({
                "setup_receipt": strict_json(initial), "setup_receipt_sha256": digest_bytes(initial),
                "lexical_setup_sha256": digest_bytes(observed.lexical_setup_raw),
            })
            yield initial, capture

    def run_rank_operation(*, capture: Any, operator_approval: bytes, live_binding: bytes,
                           trusted_binding_sha256: str) -> Any:
        nonlocal setup_accounting
        # Capture the same receipt again, retaining only the grade-required public accounting.
        setup_accounting = capture().setup_accounting_raw
        operation = run_sealed_rank(
            capture=capture, operator_approval=operator_approval, live_binding=live_binding,
            trusted_binding_sha256=trusted_binding_sha256,
        )
        require(type(operation) is tuple and len(operation) == 2, "w2_live_owner:rank_result")
        authority, raw_outcome = operation
        approval = strict_json(operator_approval)
        return owner.RankResult((safe_id(approval["attempt_id"], "w2_live_owner_attempt"), raw_outcome), authority)

    def verify_teardown(result: Any) -> Any:
        nonlocal rank_exit
        attempt, evidence = result.evidence
        rank_exit = verify_rank_exit(
            rank_root=paths.ranking_root / attempt, authority_root=paths.rank_inputs, expected_attempt=attempt,
            rank_authority_sha256=result.rank_authority_sha256, rank_terminal_sha256=evidence["terminal_sha256"],
            list_owned=engine.list_study_containers,
        )
        return controller.RankTeardown(rank_exit.terminal_sha256, rank_exit.exit_sha256, 0)

    def grade_prerequisite(_rank: Any, teardown: Any) -> Any:
        nonlocal prepared
        require(rank_exit is not None and teardown.rank_exit_sha256 == rank_exit.exit_sha256,
                "w2_live_owner:verified_rank_exit")
        prepared = prepare_grade(
            rank_exit_raw=rank_exit.exit_raw, expected_rank_exit_sha256=rank_exit.exit_sha256,
            rank_authority_raw=rank_exit.rank_authority_raw,
            expected_rank_authority_sha256=digest_bytes(rank_exit.rank_authority_raw),
        )
        require(not engine.list_study_containers(), "w2_live_owner:grade_probe_cleanup")
        announce_grade_request(prepared.request)
        return owner.GradePrerequisite(rank_exit.exit_raw, rank_exit.rank_authority_raw)

    def grade_and_score(result: Any, teardown: Any, approval: bytes) -> Any:
        require(prepared is not None and rank_exit is not None and setup_accounting is not None
                and teardown.rank_exit_sha256 == rank_exit.exit_sha256,
                "w2_live_owner:grade_prerequisite")
        outcome = execute_grade(
            prepared_request=prepared.request, grade_approval_raw=approval,
            expected_grade_approval_sha256=digest_bytes(approval),
            rank_exit_raw=rank_exit.exit_raw, rank_authority_raw=rank_exit.rank_authority_raw,
            grade_release_implementation=grade_release_source, release_inputs=paths.release_inputs,
            grade_private=paths.grade_private, grade_control=paths.grade_control,
            setup_accounting_raw=setup_accounting, stale_control_raw=stale_control_raw,
            open_authorized_custody=custody,
            run_release=run_release,
            grade_and_assess=partial(grade_assessor, bootstrap_authority_sha256=prepared.bootstrap_sha256,
                                     rank_authority_sha256=result.rank_authority_sha256),
        )
        require(not engine.list_study_containers(), "w2_live_owner:grade_cleanup")
        return outcome

    return owner.execute_owned_study(
        open_setup=open_setup, controller=controller.execute_study, channel=channel,
        rank_release_root=paths.rank_releases, grade_release_root=paths.grade_releases,
        read_rank_release=read_rank_release, read_grade_release=read_grade_release,
        run_rank_operation=run_rank_operation, verify_teardown=verify_teardown,
        grade_prerequisite=grade_prerequisite, grade_and_score=grade_and_score,
    )


@dataclass(frozen=True, slots=True)
class RankPaths:
    custody_entry: Path
    custody_source: Path
    custody_control: Path
    public_calibration: Path
    rank_source: Path
    rank_recipe: Path
    rank_inputs: Path
    native_inputs: Path
    rank_output: Path
    grade_private: Path


def run_rank_operation(
    *,
    paths: RankPaths, fixed: Any, engine: Any, sdk: str, label: str,
    capture: Any, authenticate: Any, execute_retained_handoff: Any, assemble_controls: Any, run_sealed_rank: Any,
    custody: Any, run_owned_projection: Any, run_owned_rank: Any,
    source_pin: Any,
    operator_approval: bytes, live_binding: bytes, trusted_binding_sha256: str,
) -> Any:
    """Open catalog custody for projection only, then run rank without a grade mount."""
    approval = strict_json(operator_approval)
    manifest = strict_json(fixed.manifest)
    require(type(approval) is type(manifest) is dict, "w2_live_rank:control_objects")
    rank_capsule = digest_value(approval.get("rank_capsule_sha256"), "w2_live_rank_capsule")
    role_pins = manifest["role_payloads"]
    owned = dict(sdk=sdk, phase_label=label, create=engine.create, command=engine.command, remove_owned=engine.remove)

    def project(setup: Any, approval_pin: str, controls: Any, authorized_mount: Any) -> Any:
        return run_owned_projection(
            entry=paths.custody_entry, runtime_source=paths.custody_source, control=controls,
            isolated_input=authorized_mount, public_views=setup.view_root, public_calibration=paths.public_calibration,
            rank_inputs=paths.rank_inputs, native_inputs=paths.native_inputs, grade_private=paths.grade_private,
            trusted_manifest_sha256=fixed.manifest_sha256, trusted_approval_sha256=approval_pin,
            trusted_binding_sha256=trusted_binding_sha256, source_pin=source_pin, **owned,
        )

    def rank(setup: Any, authority: Any) -> tuple[Any, Any]:
        received = run_owned_rank(
            setup=setup, rank_source=paths.rank_source, rank_recipe=paths.rank_recipe,
            rank_inputs=paths.rank_inputs, native_inputs=paths.native_inputs, rank_outputs=paths.rank_output,
            rank_capsule_sha256=rank_capsule, rank_authority_sha256=authority, role_payloads=role_pins, **owned,
        )
        return authority, received

    return run_sealed_rank(
        capture=capture, authenticate=authenticate, execute_retained_handoff=execute_retained_handoff,
        assemble_controls=assemble_controls, operator_approval=operator_approval, live_binding=live_binding,
        trusted_binding_sha256=trusted_binding_sha256, fixed=fixed, control_root=paths.custody_control,
        open_authorized_custody=custody, project_owned=project, rank_owned=rank,
    )
