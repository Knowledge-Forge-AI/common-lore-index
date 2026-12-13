"""Prove the W2 rank launch (W2-BUILD-10) on a generated rank: grant, one supervised role, read-back and exit.

The role runs in process: the generated Docker double answers ``StudyEngine`` and the supervisor, and on ``start`` it
runs the shipped role ``main`` on the recipe's own arguments with generated routes. ``run_bound_mixed_attempt`` has no
in-process native seam, so its receiver binding is replaced by the generated in-process receiver (as in W2-BUILD-9).
The Docker integration test runs the same rank in a real disposable role with real native children.
"""

import json
import os
from pathlib import Path
import sys
from typing import Any

import pytest

from common_lore_index_test_support.w2_rank_world import (
    ATTEMPT, SDK, GeneratedDocker, RankWorld, build_world, grant_for, in_process_receiver,
)
import retrieval_evaluation_mixed_ranking as ranking
import retrieval_evaluation_w2_rank_launch as launch
from retrieval_evaluation_mixed_admission import read_completed_mixed_attempt
from retrieval_evaluation_w2_rank_exit import read_rank_exit, role_refusal_frame
from retrieval_evaluation_w2_seal_inputs import closure_sha256
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

REPO = Path(launch.__file__).resolve().parents[1]
OTHER = digest_bytes(b"generated other value")


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> RankWorld:
    monkeypatch.setattr(ranking, "receive_native_execution", in_process_receiver)
    return build_world(tmp_path.resolve(), python=sys.executable)


def _role(world: RankWorld) -> launch.RoleSpec:
    return launch.shipped_role("none", mounts=((world.roots["work"], False), (world.roots["receipts"], True)),
                               repo=REPO)


def _launch(world: RankWorld, docker: GeneratedDocker, grant: bytes, **overrides: Any) -> bytes:
    roots = world.roots
    arguments: dict[str, Any] = {
        "grant_raw": grant, "expected_grant_sha256": digest_bytes(grant), "inputs_root": roots["inputs"],
        "request_root": roots["requests"], "attempts_root": roots["attempts"], "ledger_root": roots["ledger"],
        "exit_root": roots["exits"], "role": _role(world), "run_docker": docker, "checkout": world.checkout,
    } | overrides
    return launch.launch_rank(**arguments)


def _refused(code: str, call: Any) -> None:
    with pytest.raises(ValueError, match=f"^{code}$") as caught:
        call()
    assert "/" not in str(caught.value)


def _creates(docker: GeneratedDocker) -> int:
    return sum(call[0] == "create" for call in docker.calls)


def _no_exit(world: RankWorld) -> None:
    assert not list(world.roots["exits"].iterdir())


def test_a_generated_rank_runs_once_and_its_exit_proves_cleanup(world: RankWorld) -> None:
    docker = GeneratedDocker(world.config)
    grant = grant_for(world, _role(world))
    raw = _launch(world, docker, grant)
    receipt = read_rank_exit(raw, digest_bytes(raw))
    assert (world.roots["exits"] / f"{ATTEMPT}.json").read_bytes() == raw
    assert receipt["grant_sha256"] == digest_bytes(grant) and receipt["attempt_id"] == ATTEMPT
    assert receipt["binding_sha256"] == digest_bytes(world.fixture.binding)
    assert receipt["admission_sha256"] == world.admission.admission_sha256
    assert (receipt["observation_count"], receipt["delivered_frames"]) == (216, 36)
    assert receipt["role_cleanup"] == {"created": 1, "removed": 1, "label_census_after": 0}
    assert receipt["readback"] == "launcher_after_role_cleanup"
    container = receipt["role"]["container_id"]
    assert ("rm", "-fv", container) in docker.calls and docker.containers == {} and _creates(docker) == 1
    entry = REPO / "tools" / "retrieval_evaluation_w2_rank_role.py"
    assert receipt["role"]["entry_sha256"] == digest_bytes(entry.read_bytes())
    assert receipt["role"]["sdk_image"] == SDK and receipt["role"]["exit_code"] == 0
    directory = world.roots["attempts"] / ATTEMPT
    assert [path.name for path in world.roots["attempts"].iterdir()] == [ATTEMPT]
    assert receipt["rank_terminal_sha256"] == digest_bytes((directory / "terminal.json").read_bytes())
    stream = read_completed_mixed_attempt(
        directory, world.admission.declaration, world.admission.schedule, world.admission.authority,
        expected_terminal_sha256=receipt["rank_terminal_sha256"], expected_destinations=world.admission.destinations)
    assert stream.journal_sha256 == receipt["rank_journal_sha256"]
    assert [path.name for path in world.roots["ledger"].iterdir()] == [digest_bytes(grant)[7:] + ".json"]
    assert len(list(world.roots["receipts"].iterdir())) == 36
    _refused("w2_rank_grant:replayed", lambda: _launch(world, docker, grant))
    assert _creates(docker) == 1


def test_a_role_refusal_uses_the_grant_but_not_the_attempt(world: RankWorld) -> None:
    docker = GeneratedDocker(world.config, on_start=lambda *_: (role_refusal_frame("w2_rank:destination") + b"\n", 3,
                                                                False))
    grant = grant_for(world, _role(world))
    _refused("w2_rank:destination", lambda: _launch(world, docker, grant))
    assert docker.containers == {} and not list(world.roots["attempts"].iterdir())
    _no_exit(world)
    docker.on_start = None
    _refused("w2_rank_grant:replayed", lambda: _launch(world, docker, grant))
    second = grant_for(world, _role(world), serial="generated-grant-2")
    raw = _launch(world, docker, second)
    assert read_rank_exit(raw, digest_bytes(raw))["grant_sha256"] == digest_bytes(second)
    assert len(list(world.roots["ledger"].iterdir())) == 2 and _creates(docker) == 2


PRE_GRANT = {
    "digest": "w2_rank_grant:digest", "admission": "w2_rank_inputs:anchor", "attempt": "w2_rank_grant:admission",
    "binding": "w2_rank_grant:binding", "commit": "w2_rank_grant:checkout", "closure": "w2_rank_grant:checkout",
    "sources": "w2_rank_launch:admitted_sources", "recipe": "w2_rank_grant:role_recipe",
    "ledger_identity": "w2_rank_grant:roots", "attempts_identity": "w2_rank_grant:roots",
    "same_root": "w2_rank_launch:roots", "nested_root": "w2_rank_launch:roots", "network": "w2_rank_launch:network",
    "entry_outside": "w2_rank_launch:role_entry", "python_path_separator": "w2_rank_launch:role_entry",
    "attempts_not_empty": "w2_rank_launch:attempts_root",
    "exit_exists": "w2_rank_launch:exit_exists", "prior_role": "w2_study_engine:prior_resources",
}


@pytest.mark.parametrize("case", sorted(PRE_GRANT))
def test_every_refusal_before_consumption_leaves_the_grant_unused(world: RankWorld, case: str) -> None:
    docker = GeneratedDocker(world.config)
    role = _role(world)
    changes: dict[str, dict[str, Any]] = {
        "admission": {"admission_sha256": OTHER}, "attempt": {"attempt_id": "generated-other-attempt"},
        "binding": {"binding_sha256": OTHER}, "commit": {"commit": "c" * 40}, "closure": {"closure_sha256": OTHER},
        "recipe": {"role_recipe_sha256": OTHER}, "ledger_identity": {"ledger_root_identity": [1, 2]},
        "attempts_identity": {"attempts_root_identity": [1, 2]},
    }
    grant = grant_for(world, role, **changes.get(case, {}))
    overrides: dict[str, Any] = {}
    if case == "digest":
        overrides["expected_grant_sha256"] = OTHER
    elif case == "sources":
        changed = dict(world.checkout.closure_digests) | {"fixture.py": OTHER}
        overrides["checkout"] = launch.Checkout(world.checkout.commit, world.checkout.tree, changed)
        grant = grant_for(world, role, closure_sha256=closure_sha256(changed))
    elif case == "same_root":
        overrides["exit_root"] = world.roots["requests"]
    elif case == "nested_root":
        nested = world.roots["receipts"] / "exits"
        nested.mkdir(mode=0o700)
        overrides["exit_root"] = nested
    elif case == "network":
        overrides["role"] = launch.RoleSpec("host", role.entry, role.python_path, role.mounts)
    elif case == "entry_outside":
        writable_entry = world.roots["receipts"] / "entry.py"
        writable_entry.write_bytes(b"# generated entry in a writable mount\n")
        overrides["role"] = launch.RoleSpec("none", writable_entry, role.python_path, role.mounts)
    elif case == "python_path_separator":
        split = (*role.python_path, role.python_path[0] / "generated:split")
        overrides["role"] = launch.RoleSpec("none", role.entry, split, role.mounts)
    elif case == "attempts_not_empty":
        (world.roots["attempts"] / "stale").mkdir(mode=0o700)
    elif case == "exit_exists":
        (world.roots["exits"] / f"{ATTEMPT}.json").write_bytes(b"generated")
    elif case == "prior_role":
        docker.add(SDK)
    _refused(PRE_GRANT[case], lambda: _launch(world, docker, grant, **overrides))
    assert not list(world.roots["ledger"].iterdir()) and _creates(docker) == 0
    assert case == "exit_exists" or not list(world.roots["exits"].iterdir())


def _tamper(field: str) -> Any:
    def start(docker: GeneratedDocker, container: str, row: dict[str, Any]) -> tuple[bytes, int, bool]:
        stdout, code, oom = docker.run_role(container, row)
        frame = json.loads(stdout)
        frame[field] = OTHER
        return canonical_bytes(frame, ascii_only=True) + b"\n", code, oom
    return start


def _extra_entry(world: RankWorld) -> Any:
    def start(docker: GeneratedDocker, container: str, row: dict[str, Any]) -> tuple[bytes, int, bool]:
        result = docker.run_role(container, row)
        (world.roots["attempts"] / "generated-extra").mkdir(mode=0o700)
        return result
    return start


@pytest.mark.parametrize("case", ["terminal", "journal", "stdout", "admission", "extra_entry", "replaced_root"])
def test_the_launcher_reads_the_attempt_back_itself_and_writes_no_exit_on_mismatch(world: RankWorld, case: str) -> None:
    on_start = {"terminal": _tamper("terminal_sha256"), "journal": _tamper("journal_sha256"),
                "stdout": _tamper("native_stdout_sha256"), "admission": _tamper("admission_sha256"),
                "extra_entry": _extra_entry(world)}.get(case)
    if case == "replaced_root":
        def replace_root(docker: GeneratedDocker, container: str, row: dict[str, Any]) -> tuple[bytes, int, bool]:
            result = docker.run_role(container, row)
            attempts = world.roots["attempts"]
            os.rename(attempts, attempts.with_name("attempts-moved"))
            attempts.mkdir(mode=0o700)
            os.rename(attempts.with_name("attempts-moved") / ATTEMPT, attempts / ATTEMPT)
            return result
        on_start = replace_root
    docker = GeneratedDocker(world.config, on_start=on_start)
    code = {"terminal": "w2_rank_launch:terminal_report", "journal": "w2_rank_launch:readback",
            "stdout": "w2_rank_launch:readback", "admission": "w2_rank_launch:role_report",
            "extra_entry": "w2_rank_launch:attempts_root", "replaced_root": "w2_rank_launch:attempts_root"}[case]
    _refused(code, lambda: _launch(world, docker, grant_for(world, _role(world))))
    assert docker.containers == {} and len(list(world.roots["ledger"].iterdir())) == 1
    _no_exit(world)


def test_the_recipe_is_hardened_same_path_and_runs_the_shipped_role(world: RankWorld) -> None:
    role = _role(world)
    recipe = launch.role_recipe(role, sdk_image=SDK, inputs_root=world.roots["inputs"],
                                request_root=world.roots["requests"], attempts_root=world.roots["attempts"],
                                anchors=world.anchors(), user="501:20")
    argv = recipe.argv()
    assert argv[:12] == ("--network", "none", "--user", "501:20", "--cap-drop", "ALL", "--read-only",
                         "--security-opt", "no-new-privileges=true", "--tmpfs",
                         "/tmp:rw,exec,nosuid,nodev,size=512m,mode=1777", "--env")
    assert f"PYTHONPATH={REPO}/tools:{REPO}/src/main/python" in argv
    binds = [argv[index + 1] for index, arg in enumerate(argv) if arg == "--mount"]
    assert f"type=bind,src={world.roots['attempts']},dst={world.roots['attempts']}" in binds
    assert f"type=bind,src={REPO},dst={REPO},readonly" in binds and len(binds) == 6
    assert recipe.command == ("-B", "-s", "-P", str(REPO / "tools" / "retrieval_evaluation_w2_rank_role.py"),
                              str(world.roots["inputs"]), str(world.roots["requests"]), str(world.roots["attempts"]),
                              *world.anchors())
    assert recipe.sha256 == digest_bytes(canonical_bytes(list(argv), ascii_only=True))
