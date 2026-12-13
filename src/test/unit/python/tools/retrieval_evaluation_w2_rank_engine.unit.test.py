"""Prove the W2 rank engine (W2-BUILD-9) on generated rows, through the engine with in-process adapters.

The store routes run in process. ``run_bound_mixed_attempt`` has no in-process native seam: it calls
``receive_native_execution`` for every native slot. The tests therefore replace that one binding in the ranking module
with an in-process receiver. The receiver still refuses a launch whose argv and cwd differ from the admitted command
digest, and it returns the frame and metadata that the planned generated child (the current interpreter in isolated
mode) would write. Every input is generated.
"""

from dataclasses import dataclass, fields, replace
import inspect
import json
from pathlib import Path
import sys
from types import MappingProxyType, SimpleNamespace
from typing import Any, cast

import pytest

from common_lore_index.retrieval.query_contracts import QueryEnvelope, QueryMode, QueryScope, unavailable_envelope
from common_lore_index_test_support.retrieval_matched_fixture import ATTEMPT, GeneratedMatched, generated_matched
import retrieval_evaluation_mixed_ranking as ranking
import retrieval_evaluation_w2_rank_engine as engine
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_matched_binding import SOURCE_MEMBER, MatchedStudy
from retrieval_evaluation_mixed_admission import read_completed_mixed_attempt
from retrieval_evaluation_mixed_native_delivery import native_command_sha256
from retrieval_evaluation_mixed_ranking import NATIVE_LAUNCH_PLAN_MEMBER, MixedNativeRoute, NativeLaunch
from retrieval_evaluation_mixed_request import MixedExecutionRequest
from retrieval_evaluation_mixed_schedule import ScheduledMixedRequest
from retrieval_evaluation_mixed_store_route import MixedStoreRoute
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

_CHILD = (
    "import os, sys\n"
    "root, frame, metadata = sys.argv[1:4]\n"
    "handle = os.open(os.path.join(root, 'metadata.json'), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)\n"
    "os.write(handle, metadata.encode('ascii'))\n"
    "os.close(handle)\n"
    "sys.stdout.buffer.write(frame.encode('ascii') + b'\\n')\n"
)


def _envelope(request_mode: str, graph_id: str, backend: str) -> Any:
    return unavailable_envelope(requested_mode=QueryMode(request_mode), scope=QueryScope(graph_id=graph_id, backend=backend))


@dataclass(frozen=True)
class GeneratedLaunch:
    """A planned native launch: stable argv per slot, fresh receipt directory per call."""

    cwd: Path
    receipts: Path
    target: str
    modes: dict[str, tuple[str, str]]
    extra: tuple[str, ...] = ()

    def plan(self, entry: ScheduledMixedRequest) -> NativeLaunch:
        mode, graph_id = self.modes[entry.task_id]
        frame = canonical_bytes(_envelope(mode, graph_id, "native_filesystem").to_dict(), ascii_only=True)
        metadata = canonical_bytes({
            "request_sha256": entry.request_sha256, "destination_sha256": self.target,
            "stdout_sha256": digest_bytes(frame + b"\n"), "state": "unavailable", "elapsed_ns": 1,
            "byte_accounting": ByteLayerAccounting().to_dict(),
        })
        root = self.receipts / f"slot-{entry.ordinal:03d}"
        argv = (sys.executable, "-I", "-c", _CHILD, str(root), frame.decode("ascii"), metadata.decode("ascii"), *self.extra)
        return NativeLaunch(argv, self.cwd, root, 30)

    def __call__(self, entry: ScheduledMixedRequest, raw: bytes) -> NativeLaunch:
        launch = self.plan(entry)
        launch.metadata_root.mkdir(mode=0o700)
        return launch


def _in_process_receiver(
    argv: tuple[str, ...], cwd: Path, metadata_root: Path, *, expected_command_sha256: str, request_sha256: str,
    destination_sha256: str, timeout_seconds: float,
) -> Any:
    """What the generated child writes, checked as ``receive_native_execution`` checks it, without a process."""
    if native_command_sha256(argv, cwd) != expected_command_sha256:
        raise ValueError("mixed_native_delivery:command")
    frame, metadata = argv[5].encode("ascii") + b"\n", json.loads(argv[6])
    assert metadata_root.is_dir() and not any(metadata_root.iterdir()) and 0 < timeout_seconds <= 120
    assert metadata["request_sha256"] == request_sha256 and metadata["destination_sha256"] == destination_sha256
    assert metadata["stdout_sha256"] == digest_bytes(frame)
    envelope = QueryEnvelope.from_mapping(json.loads(argv[5]))
    return (ExecutionState(metadata["state"]), envelope, metadata["elapsed_ns"], ByteLayerAccounting()), frame


@dataclass(frozen=True)
class GeneratedNativeRoute:
    pin: Any
    launch: Any
    target: str

    def destination(self, generation: int) -> str:
        return self.target


@dataclass(frozen=True)
class GeneratedStoreRoute:
    arm: str
    pin: Any
    target: str

    def destination(self, generation: int) -> Any:
        return SimpleNamespace(sha256=self.target)

    def execute(self, request: MixedExecutionRequest) -> Any:
        envelope = _envelope(request.requested_mode, request.graph_id, request.arm.split(":")[-1])
        return ExecutionState.UNAVAILABLE, envelope, 10, ByteLayerAccounting()


@dataclass
class World:
    fixture: GeneratedMatched
    study: MatchedStudy
    requests: Path
    attempts: Path
    stores: dict[tuple[str, int], MixedStoreRoute]
    natives: dict[int, MixedNativeRoute]


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(ranking, "receive_native_execution", _in_process_receiver)
    base = tmp_path.resolve()
    fixture = generated_matched()
    study = fixture.verify()
    requests, attempts, receipts = (base / name for name in ("requests", "attempts", "receipts"))
    for path in (requests, attempts, receipts):
        path.mkdir(mode=0o700)
    modes = {task.task_id: (task.requested_mode, task.graph_id) for task in study.tasks}
    stores = {(arm, generation): GeneratedStoreRoute(arm, SimpleNamespace(generation=generation),
                                                     study.destinations[arm, generation])
              for arm in W3_DEFAULT_ARMS if arm != engine.NATIVE_ARM for generation in (1, 2)}
    natives = {generation: GeneratedNativeRoute(
        SimpleNamespace(generation=generation),
        GeneratedLaunch(base, receipts, study.destinations[engine.NATIVE_ARM, generation], modes),
        study.destinations[engine.NATIVE_ARM, generation]) for generation in (1, 2)}
    return World(fixture, study, requests, attempts, cast(Any, stores), cast(Any, natives))


def _admit(world: World, **overrides: Any) -> engine.RankAdmission:
    natives = world.natives
    arguments: dict[str, Any] = {
        "attempt_id": ATTEMPT, "candidate_sources": world.fixture.sources, "request_root": world.requests,
        "native_command": lambda entry: engine.planned_command_sha256(natives[entry.generation], entry),
    } | overrides
    return engine.project_rank_admission(world.study, **arguments)


def _rank(world: World, admission: engine.RankAdmission, **overrides: Any) -> engine.RankResult:
    arguments: dict[str, Any] = {
        "attempts_root": world.attempts, "request_root": world.requests, "store_routes": world.stores,
        "native_routes": world.natives, "validate_envelope": lambda _: None,
    } | overrides
    return engine.run_admitted_rank(admission, **arguments)


def test_the_engine_ranks_216_slots_with_36_native_frames(tmp_path: Path, world: World) -> None:
    result = engine.run_matched_rank(
        world.study, attempt_id=ATTEMPT, candidate_sources=world.fixture.sources, request_root=world.requests,
        attempts_root=world.attempts, store_routes=world.stores, native_routes=world.natives,
        validate_envelope=lambda _: None,
    )
    assert result.attempt_id == ATTEMPT and result.directory == world.attempts / ATTEMPT
    assert result.observation_count == 216 and result.delivered_frames == 36
    assert [path.name for path in world.attempts.iterdir()] == [ATTEMPT]
    assert len([path for path in world.requests.rglob("*") if path.is_file()]) == 216
    assert result.terminal_sha256 == digest_bytes((result.directory / "terminal.json").read_bytes())
    assert len(list((tmp_path.resolve() / "receipts").iterdir())) == 36


def test_the_admission_carries_no_custody_field_and_reads_back(tmp_path: Path, world: World) -> None:
    admission = _admit(world)
    assert {item.name for item in fields(engine.RankAdmission)} == {
        "attempt_id", "declaration", "schedule", "authority", "source_files", "destinations"}
    assert isinstance(admission.source_files, MappingProxyType)
    assert set(admission.source_files) == set(world.fixture.sources) | {SOURCE_MEMBER, NATIVE_LAUNCH_PLAN_MEMBER}
    assert admission.source_files[SOURCE_MEMBER] == world.fixture.binding
    assert admission.schedule_sha256 == world.study.schedule_sha256 and len(admission.destinations) == 216
    result = _rank(world, admission)
    stream = read_completed_mixed_attempt(
        result.directory, admission.declaration, admission.schedule, admission.authority,
        expected_terminal_sha256=result.terminal_sha256, expected_destinations=admission.destinations,
    )
    assert stream.observation_count == 216 and stream.native_stdout is not None
    assert stream.native_stdout.delivered_frames == 36 and stream.native_stdout.sha256 == result.native_stdout_sha256
    assert dict(stream.native_stdout.execution_counts)["unavailable"] == 36
    with pytest.raises(FileExistsError):
        _rank(world, admission)
    assert [path.name for path in world.attempts.iterdir()] == [ATTEMPT]


def _slot_keys(admission: engine.RankAdmission) -> list[tuple[str, int]]:
    return [(row["arm"], row["generation"]) for row in json.loads(admission.schedule)["entries"]]


def _refused(code: str, call: Any) -> None:
    with pytest.raises(ValueError, match=f"^{code}$") as caught:
        call()
    assert "/" not in str(caught.value)


@pytest.mark.parametrize("case", [
    "attempt", "sources", "source_member", "plan_member", "request_root", "native_census",
])
def test_projection_refusals_publish_nothing(tmp_path: Path, world: World, case: str) -> None:
    sources = world.fixture.sources
    if case == "request_root":
        (world.requests / "stale").write_bytes(b"generated")
    expected: dict[str, tuple[str, dict[str, Any]]] = {
        "attempt": ("w2_rank:attempt_schedule", {"attempt_id": ATTEMPT + "-other"}),
        "sources": ("matched_projection:source", {"candidate_sources": sources | {"extra.py": b"# generated"}}),
        "source_member": ("w2_rank:source_members", {"candidate_sources": sources | {SOURCE_MEMBER: b"x"}}),
        "plan_member": ("w2_rank:source_members", {"candidate_sources": sources | {NATIVE_LAUNCH_PLAN_MEMBER: b"x"}}),
        "request_root": ("w2_rank:request_root", {}),
        "native_census": ("w2_rank:route_census", {}),
    }
    code, overrides = expected[case]
    if case == "native_census":
        _refused(code, lambda: engine.run_matched_rank(
            world.study, attempt_id=ATTEMPT, candidate_sources=sources, request_root=world.requests,
            attempts_root=world.attempts, store_routes=world.stores, native_routes={1: world.natives[1]},
            validate_envelope=lambda _: None))
    else:
        _refused(code, lambda: _admit(world, **overrides))
    assert [path.name for path in world.requests.iterdir()] == (["stale"] if case == "request_root" else [])
    assert not list(world.attempts.iterdir())


@pytest.mark.parametrize("nested", ["same", "requests_inside_attempts"])
def test_overlapping_roots_are_refused_before_anything_is_published(world: World, nested: str) -> None:
    requests = world.attempts if nested == "same" else world.attempts / "requests"
    if nested != "same":
        requests.mkdir(mode=0o700)
    _refused("w2_rank:roots", lambda: engine.run_matched_rank(
        world.study, attempt_id=ATTEMPT, candidate_sources=world.fixture.sources, request_root=requests,
        attempts_root=world.attempts, store_routes=world.stores, native_routes=world.natives,
        validate_envelope=lambda _: None))
    assert not [path for path in world.attempts.rglob("*") if path.is_file()]
    assert not list(world.requests.iterdir())


@pytest.mark.parametrize("case", [
    "route_census", "store_destination", "native_destination", "native_command", "unplanned", "binding",
    "native_plan", "declaration", "forged_destinations", "forged_native_destinations", "missing_request",
])
def test_rank_refusals_come_before_the_attempt_is_reserved(tmp_path: Path, world: World, case: str) -> None:
    admission = _admit(world)
    native = cast(Any, world.natives[1])
    store_key = next(iter(world.stores))
    other = digest_bytes(b"generated other destination")
    stores, natives = dict(world.stores), dict(world.natives)
    if case == "route_census":
        del stores[store_key]
    elif case == "store_destination":
        stores[store_key] = replace(cast(Any, stores[store_key]), target=other)
    elif case == "native_destination":
        natives[1] = replace(native, target=other)
    elif case == "native_command":
        natives[1] = replace(native, launch=replace(native.launch, extra=("changed-command",)))
    elif case == "unplanned":
        natives[1] = replace(native, launch=lambda entry, raw: native.launch(entry, raw))
    elif case == "binding":
        admission = replace(admission, source_files=dict(admission.source_files) | {SOURCE_MEMBER: b"changed"})
    elif case == "forged_destinations":
        stores[store_key] = replace(cast(Any, stores[store_key]), target=other)
        forged = tuple(other if (entry_arm, entry_generation) == store_key else value
                       for (entry_arm, entry_generation), value in zip(_slot_keys(admission), admission.destinations))
        admission = replace(admission, destinations=forged)
    elif case == "forged_native_destinations":
        natives = {generation: replace(cast(Any, route), target=other) for generation, route in natives.items()}
        forged = tuple(other if arm == engine.NATIVE_ARM else value
                       for (arm, _), value in zip(_slot_keys(admission), admission.destinations))
        admission = replace(admission, destinations=forged)
    elif case == "missing_request":
        next(path for path in world.requests.rglob("*") if path.is_file()).unlink()
    elif case == "native_plan":
        admission = replace(admission, source_files=dict(admission.source_files) | {NATIVE_LAUNCH_PLAN_MEMBER: b"{}"})
    else:
        admission = replace(admission, declaration=admission.declaration + b" ")
    code = {
        "route_census": "w2_rank:route_census", "store_destination": "w2_rank:destination",
        "native_destination": "w2_rank:destination", "native_command": "w2_rank:native_command",
        "unplanned": "w2_rank:native_launch_unplanned", "binding": "matched_rank:study_binding",
        "native_plan": "w2_rank:native_plan", "declaration": "w2_rank:admission",
        "forged_destinations": "w2_rank:request", "forged_native_destinations": "w2_rank:native_plan",
        "missing_request": "w2_rank:request",
    }[case]
    _refused(code, lambda: _rank(world, admission, store_routes=stores, native_routes=natives))
    assert not list(world.attempts.iterdir())
    assert not list((tmp_path.resolve() / "receipts").iterdir())


def test_the_engine_contracts_are_pinned() -> None:
    assert engine.NATIVE_ARM == "native_tools_baseline" and engine.SEALED_STUDY_LABEL == "rc010-w2-owned-sealed-study"
    assert list(inspect.signature(engine.run_matched_rank).parameters) == [
        "study", "attempt_id", "candidate_sources", "request_root", "attempts_root", "store_routes",
        "native_routes", "validate_envelope"]
    assert list(inspect.signature(engine.project_rank_admission).parameters) == [
        "study", "attempt_id", "candidate_sources", "native_command", "request_root"]
    assert list(inspect.signature(engine.run_admitted_rank).parameters) == [
        "admission", "attempts_root", "request_root", "store_routes", "native_routes", "validate_envelope"]
    assert [item.name for item in fields(engine.RankResult)] == [
        "attempt_id", "directory", "admission_sha256", "terminal_sha256", "journal_sha256",
        "native_stdout_sha256", "observation_count", "delivered_frames"]
    assert set(engine.__all__) == {
        "NATIVE_ARM", "SEALED_STUDY_LABEL", "OwnerPaths", "RankAdmission", "RankPaths", "RankResult", "StudyEngine",
        "execute_live_owner", "planned_command_sha256", "project_rank_admission", "run_admitted_rank",
        "run_matched_rank", "run_rank_operation"}
    assert all(hasattr(engine, name) for name in engine.__all__)
