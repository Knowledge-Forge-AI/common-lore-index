"""Prove the mechanical ports of the three W2 owned-rank drafts (W2-BUILD-9) with generated collaborators.

``StudyEngine`` runs against a generated Docker double. ``execute_live_owner`` and ``run_rank_operation`` run against
generated owner, controller and role callables that record the order and arguments of each call.
"""

import json
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import retrieval_evaluation_w2_rank_adapters as adapters
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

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
    database = docker.add(POSTGRES)
    created = engine.create(*_recipe(f"container:{database}"))
    assert created in docker.containers and engine.list_study_containers() == (database, created)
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
    with pytest.raises(ValueError, match="^w2_study_engine:container_binding$"):
        engine.create(*_recipe(f"container:{foreign}"))
    docker.containers["not-an-id"] = (SDK, adapters.SEALED_STUDY_LABEL)
    with pytest.raises(ValueError, match="^w2_study_engine:label_census$"):
        engine.list_study_containers()


def _owner_world(tmp_path: Path, *, mismatched_teardown: bool = False, leftover: bool = False) -> tuple[Any, list[str]]:
    calls: list[str] = []
    approval = canonical_bytes({"attempt_id": "generated-attempt"})
    receipt = canonical_bytes({"generated": "setup"})
    capture_result = SimpleNamespace(receipt_raw=receipt, lexical_setup_raw=b"lexical", setup_accounting_raw=b"accounting")
    exit_record = SimpleNamespace(terminal_sha256="sha256:" + "1" * 64, exit_sha256="sha256:" + "2" * 64,
                                  exit_raw=b"exit", rank_authority_raw=b"authority")
    engine = SimpleNamespace(verify_native_inputs=lambda: calls.append("verify_native_inputs"),
                             list_study_containers=lambda: ("leftover",) if leftover else ())

    @contextmanager
    def setup(**options: Any) -> Any:
        assert options == {"observation_scope": "public", "retained_inputs": True}
        yield receipt, lambda: capture_result

    def execute_owned_study(**callbacks: Any) -> Any:
        with callbacks["open_setup"]() as (_, capture):
            result = callbacks["run_rank_operation"](capture=capture, operator_approval=approval,
                                                     live_binding=b"binding", trusted_binding_sha256="sha256:" + "3" * 64)
        teardown = callbacks["verify_teardown"](result)
        if mismatched_teardown:
            teardown = SimpleNamespace(rank_exit_sha256="sha256:" + "9" * 64)
        prerequisite = callbacks["grade_prerequisite"](result, teardown)
        return result, teardown, prerequisite, callbacks["grade_and_score"](result, teardown, b"grade approval")

    def record(name: str, value: Any = None) -> Any:
        def call(*args: Any, **kwargs: Any) -> Any:
            calls.append(name)
            return value(*args, **kwargs) if callable(value) else value
        return call

    owner = SimpleNamespace(
        RankResult=lambda evidence, authority: SimpleNamespace(evidence=evidence, rank_authority_sha256=authority),
        GradePrerequisite=lambda *values: values, execute_owned_study=execute_owned_study)
    controller = SimpleNamespace(RankTeardown=lambda *values: SimpleNamespace(rank_exit_sha256=values[1], values=values),
                                 execute_study="generated controller")
    paths = adapters.OwnerPaths(*(tmp_path / f"root-{index}" for index in range(7)))
    result = adapters.execute_live_owner(
        paths=paths, engine=engine, setup=setup, channel="generated channel", controller=controller, owner=owner,
        run_sealed_rank=record("run_sealed_rank", ("sha256:" + "4" * 64, {"terminal_sha256": "sha256:" + "5" * 64})),
        verify_rank_exit=record("verify_rank_exit", exit_record),
        prepare_grade=record("prepare_grade", SimpleNamespace(request=b"request", bootstrap_sha256="sha256:" + "6" * 64)),
        execute_grade=record("execute_grade", lambda **kwargs: kwargs),
        read_rank_release=None, read_grade_release=None, run_release=None, grade_assessor=lambda **_: None,
        grade_release_source=tmp_path / "release.py", stale_control_raw=b"stale", custody="custody",
        announce_setup=record("announce_setup"), announce_grade_request=record("announce_grade_request"),
    )
    return result, calls


def test_the_live_owner_binds_rank_teardown_and_grade_in_order(tmp_path: Path) -> None:
    (result, teardown, prerequisite, graded), calls = _owner_world(tmp_path)
    assert calls == ["verify_native_inputs", "announce_setup", "run_sealed_rank", "verify_rank_exit", "prepare_grade",
                     "announce_grade_request", "execute_grade"]
    assert result.evidence[0] == "generated-attempt" and result.rank_authority_sha256 == "sha256:" + "4" * 64
    assert teardown.values == ("sha256:" + "1" * 64, "sha256:" + "2" * 64, 0)
    assert prerequisite == (b"exit", b"authority")
    assert graded["setup_accounting_raw"] == b"accounting" and graded["stale_control_raw"] == b"stale"
    assert graded["expected_grade_approval_sha256"] == digest_bytes(b"grade approval")
    assert graded["grade_and_assess"].keywords == {"bootstrap_authority_sha256": "sha256:" + "6" * 64,
                                                   "rank_authority_sha256": "sha256:" + "4" * 64}


def test_the_live_owner_refuses_an_unverified_teardown_or_leftover_role(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="^w2_live_owner:verified_rank_exit$"):
        _owner_world(tmp_path, mismatched_teardown=True)
    with pytest.raises(ValueError, match="^w2_live_owner:grade_probe_cleanup$"):
        _owner_world(tmp_path, leftover=True)


def test_the_rank_operation_projects_under_custody_then_ranks_without_grade(tmp_path: Path) -> None:
    seen: dict[str, Any] = {}
    engine = SimpleNamespace(create="create", command="command", remove="remove")
    fixed = SimpleNamespace(manifest=canonical_bytes({"role_payloads": {"rank": "sha256:" + "7" * 64}}),
                            manifest_sha256="sha256:" + "8" * 64)
    paths = adapters.RankPaths(*(tmp_path / f"path-{index}" for index in range(10)))

    def run_sealed_rank(**kwargs: Any) -> Any:
        seen["sealed"] = kwargs
        setup = SimpleNamespace(view_root=tmp_path / "views")
        return kwargs["project_owned"](setup, "sha256:" + "a" * 64, "controls", "mount"), kwargs["rank_owned"](setup, "auth")

    def operation(approval: bytes) -> Any:
        return adapters.run_rank_operation(
            paths=paths, fixed=fixed, engine=engine, sdk=SDK, label="generated-label", capture="capture",
            authenticate="authenticate", execute_retained_handoff="handoff", assemble_controls="controls",
            run_sealed_rank=run_sealed_rank, custody="custody",
            run_owned_projection=lambda **kwargs: seen.setdefault("projection", kwargs) and "projected",
            run_owned_rank=lambda **kwargs: seen.setdefault("rank", kwargs) and "ranked",
            source_pin="pin", operator_approval=approval, live_binding=b"binding", trusted_binding_sha256="sha256:" + "c" * 64,
        )

    assert operation(canonical_bytes({"rank_capsule_sha256": "sha256:" + "d" * 64})) == ("projected", ("auth", "ranked"))
    owned = {"sdk": SDK, "phase_label": "generated-label", "create": "create", "command": "command",
             "remove_owned": "remove"}
    assert seen["projection"].items() >= owned.items() and seen["rank"].items() >= owned.items()
    assert seen["projection"]["public_views"] == tmp_path / "views" and "grade_private" in seen["projection"]
    assert "grade_private" not in seen["rank"] and seen["rank"]["rank_capsule_sha256"] == "sha256:" + "d" * 64
    assert seen["rank"]["role_payloads"] == {"rank": "sha256:" + "7" * 64}
    assert seen["sealed"]["control_root"] == paths.custody_control and seen["sealed"]["open_authorized_custody"] == "custody"
    with pytest.raises(ValueError, match="^w2_live_rank_capsule"):
        operation(canonical_bytes({}))
    with pytest.raises(ValueError, match="^w2_live_rank:control_objects$"):
        operation(canonical_bytes([]))
