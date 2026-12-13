"""Prove the W2 teardown, grade release, grade and score (W2-BUILD-11) on a generated rank of 216 slots and 36 frames.

The rank exit comes from one in-process run of the W2-BUILD-10 launch. The grade roles run in process: the generated
Docker double answers ``StudyEngine`` and the supervisor, and on ``start`` it runs the shipped grade role ``main`` on
the recipe's own arguments. The Docker integration test runs the probe and the grade in real disposable roles.
"""

import os
from pathlib import Path
import sys
from typing import Any

import pytest

from common_lore_index_test_support.w2_grade_world import (
    DATABASES, GradeWorld, control_receipts, grade_docker, grade_world, in_process_rank, launch_arguments,
    release_arguments, teardown_receipt,
)
from common_lore_index_test_support.w2_rank_world import ATTEMPT, SDK, build_world, in_process_receiver
import retrieval_evaluation_mixed_ranking as ranking
from retrieval_evaluation_mixed_heldout_grade import RELEASE_SCHEMA as LEGACY_RELEASE_SCHEMA
from retrieval_evaluation_w2_grade_exit import read_grade_exit, read_teardown, role_refusal_frame
import retrieval_evaluation_w2_grade_exit as grade_exit_module
import retrieval_evaluation_w2_grade_release as grade_release
from retrieval_evaluation_w2_heldout_grade import launch_grade
from retrieval_evaluation_w2_rank_launch import Checkout
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json

REPO = Path(grade_release.__file__).resolve().parents[1]
OTHER = digest_bytes(b"generated other value")
ROLE = grade_release.shipped_grade_role(repo=REPO)


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GradeWorld:
    monkeypatch.setattr(ranking, "receive_native_execution", in_process_receiver)
    rank = build_world(tmp_path.resolve(), python=sys.executable)
    return grade_world(rank, in_process_rank(rank))


def _refused(code: str, call: Any) -> None:
    with pytest.raises(ValueError, match=f"^{code}$") as caught:
        call()
    assert "/" not in str(caught.value)


def _creates(docker: Any) -> int:
    return sum(call[0] == "create" for call in docker.calls)


def _released(world: GradeWorld) -> tuple[bytes, bytes, Any]:
    docker = grade_docker(world)
    teardown = teardown_receipt(world, docker)
    raw = grade_release.grade_release(**release_arguments(world, teardown, docker, ROLE))
    return raw, teardown, docker


def test_teardown_release_grade_and_score_run_once_on_a_generated_rank(world: GradeWorld) -> None:
    release_raw, teardown, docker = _released(world)
    torn = read_teardown(teardown, digest_bytes(teardown))
    assert torn["rank_exit_sha256"] == digest_bytes(world.rank_exit) and torn["label_census_after"] == 0
    assert (torn["removed_roots"], torn["absent_databases"]) == (3, len(DATABASES)) == (3, 8)
    release = strict_json(release_raw)
    assert release["schema"] == "cloe-w2-matched-grade-release-v1"
    assert release["matched_binding_sha256"] == digest_bytes(world.rank.fixture.binding)
    assert release["grade_root_identity"] == [os.stat(world.roots["grade"]).st_dev,
                                              os.stat(world.roots["grade"]).st_ino]
    assert sorted(os.listdir(world.roots["release"])) == [
        "rank-exit.json", "release.json", "setup-cost.json", "stale-controls.json", "teardown.json"]
    assert _creates(docker) == 1 and docker.containers == {}
    raw = launch_grade(**launch_arguments(world, release_raw, teardown, docker, ROLE))
    receipt = read_grade_exit(raw, digest_bytes(raw))
    exits = world.roots["grade_exits"]
    assert (exits / f"{ATTEMPT}.grade-exit.json").read_bytes() == raw
    card = (exits / f"{ATTEMPT}.scorecard.json").read_bytes()
    assert receipt["scorecard_sha256"] == digest_bytes(card)
    assert receipt["release_sha256"] == digest_bytes(release_raw) and receipt["teardown_sha256"] == digest_bytes(teardown)
    assert receipt["setup_cost_sha256"] == digest_bytes(world.setup_cost)
    assert receipt["stale_controls_sha256"] == digest_bytes(world.stale_controls)
    assert receipt["role"]["entry_sha256"] == digest_bytes((REPO / "tools/retrieval_evaluation_w2_grade_role.py")
                                                           .read_bytes())
    assert receipt["role_cleanup"] == {"created": 1, "removed": 1, "label_census_after": 0}
    terminal = (world.roots["grade"] / "terminal.json").read_bytes()
    assert receipt["grade_terminal_sha256"] == digest_bytes(terminal)
    assert len(strict_json(terminal, maximum_bytes=4 * 1024 * 1024)["rows"]) == 216
    scorecard = strict_json(card)
    assert scorecard["schema"] == "cloe-w2-matched-scorecard-v1"
    assert set(scorecard["assessment"]) == {"quality", "invariants", "costs", "delivery", "blocked", "custody_sha256",
                                            "case_exposure"}
    assert scorecard["assessment"]["delivery"]["delivered_frames"] == 36
    assert _creates(docker) == 2 and docker.containers == {}
    _refused("w2_grade_launch:grade_root",
             lambda: launch_grade(**launch_arguments(world, release_raw, teardown, docker, ROLE)))
    _refused("w2_grade_release:grade_root",
             lambda: grade_release.grade_release(**release_arguments(world, teardown, docker, ROLE)))
    assert _creates(docker) == 2


def _legacy_exit(world: GradeWorld) -> bytes:
    record = strict_json(world.rank_exit)
    return canonical_bytes({"schema": "cloe-mixed-rank-exit-v1", "attempt_id": record["attempt_id"],
                            "admission_sha256": record["admission_sha256"], "schedule_sha256": record["schedule_sha256"],
                            "rank_terminal_sha256": record["rank_terminal_sha256"], "exit_code": 0,
                            "rank_role_cleanup_proven": True})


@pytest.mark.parametrize("fault", ["census", "residue", "databases", "census_error", "checkout", "legacy_exit",
                                   "exit_digest", "root_count", "database_count"])
def test_teardown_refuses_residue_and_unbound_exits(world: GradeWorld, fault: str) -> None:
    docker = grade_docker(world)
    overrides: dict[str, Any] = {}
    code = f"w2_teardown:{fault}"
    if fault == "root_count":
        overrides["removed_roots"], code = world.removed_roots[:2], "w2_teardown:residue"
    elif fault == "database_count":
        overrides["databases"], code = DATABASES[:7], "w2_teardown:databases"
    elif fault == "census":
        docker.add(SDK)
    elif fault == "residue":
        world.removed_roots[1].mkdir()
    elif fault in ("databases", "census_error"):
        def census() -> tuple[str, ...]:
            if fault == "census_error":
                raise OSError("generated census failure")
            return ("postgres", DATABASES[5])
        overrides["database_census"], code = census, "w2_teardown:databases"
    elif fault == "checkout":
        overrides["checkout"] = Checkout("c" * 40, world.rank.checkout.tree, world.rank.checkout.closure_digests)
    elif fault == "legacy_exit":
        legacy = _legacy_exit(world)
        overrides |= {"rank_exit_raw": legacy, "expected_rank_exit_sha256": digest_bytes(legacy)}
        code = "w2_rank_exit:encoding"
    else:
        overrides["expected_rank_exit_sha256"], code = OTHER, "w2_rank_exit:digest"
    _refused(code, lambda: teardown_receipt(world, docker, **overrides))


def _release_fault(world: GradeWorld, fault: str, arguments: dict[str, Any]) -> str:
    """Apply one release fault to ``arguments`` or the world; returns the expected code."""
    if fault == "binding":
        arguments["expected_binding_sha256"] = OTHER
    elif fault == "binding_bytes":
        arguments |= {"binding_raw": b"generated other binding",
                      "expected_binding_sha256": digest_bytes(b"generated other binding")}
        return "w2_grade_release:binding"
    elif fault == "teardown":
        other = _other_teardown(arguments["teardown_raw"])
        arguments |= {"teardown_raw": other, "expected_teardown_sha256": digest_bytes(other)}
    elif fault in ("controls_scope", "controls_closure"):
        override = ({"admission_sha256": OTHER} if fault == "controls_scope"
                    else {"candidate_closure_digests": {"other.py": OTHER}})
        setup, stale = control_receipts(world.rank, world.rank_exit, **override)
        arguments |= {"setup_cost_raw": setup, "expected_setup_cost_sha256": digest_bytes(setup),
                      "stale_controls_raw": stale, "expected_stale_controls_sha256": digest_bytes(stale)}
        return "w2_grade_release:controls"
    elif fault == "controls_digest":
        arguments["expected_stale_controls_sha256"] = OTHER
        return "w2_grade_release:controls"
    elif fault == "checkout":
        arguments["checkout"] = Checkout("c" * 40, world.rank.checkout.tree, world.rank.checkout.closure_digests)
    elif fault == "grade_root":
        (world.roots["grade"] / "generated.txt").write_bytes(b"generated")
    elif fault == "grade_root_mode":
        world.roots["grade"].chmod(0o755)
        return "w2_grade_release:grade_root"
    elif fault == "release_root":
        (world.roots["release"] / "generated.txt").write_bytes(b"generated")
    elif fault == "network":
        arguments["role"] = grade_release.RoleSpec("container:" + "0" * 64, ROLE.entry, ROLE.python_path, ROLE.mounts)
    elif fault == "legacy_exit":
        legacy = _legacy_exit(world)
        arguments |= {"rank_exit_raw": legacy, "expected_rank_exit_sha256": digest_bytes(legacy)}
        return "w2_rank_exit:encoding"
    return f"w2_grade_release:{fault}"


def _other_teardown(raw: bytes) -> bytes:
    fields = {key: value for key, value in strict_json(raw).items() if key != "schema"}
    return grade_exit_module.teardown_receipt(**(fields | {"rank_exit_sha256": OTHER}))


@pytest.mark.parametrize("fault", ["binding", "binding_bytes", "teardown", "controls_scope", "controls_closure",
                                   "controls_digest", "checkout", "grade_root", "grade_root_mode", "release_root",
                                   "network", "legacy_exit"])
def test_the_release_refuses_before_any_role_or_member(world: GradeWorld, fault: str) -> None:
    docker = grade_docker(world)
    teardown = teardown_receipt(world, docker)
    arguments = release_arguments(world, teardown, docker, ROLE)
    code = _release_fault(world, fault, arguments)
    _refused(code, lambda: grade_release.grade_release(**arguments))
    assert _creates(docker) == 0
    assert not [name for name in os.listdir(world.roots["release"]) if name != "generated.txt"]


def _rewrite_release(world: GradeWorld, release_raw: bytes, **fields: Any) -> bytes:
    raw = canonical_bytes(strict_json(release_raw) | fields)
    path = world.roots["release"] / "release.json"
    path.unlink()
    path.write_bytes(raw)
    return raw


@pytest.mark.parametrize("fault", ["release_digest", "legacy_release", "wrong_binding", "teardown_digest",
                                   "teardown", "controls_digest", "checkout", "exit_exists", "network"])
def test_the_grade_refuses_before_any_role_and_writes_no_exit(world: GradeWorld, fault: str) -> None:
    release_raw, teardown, docker = _released(world)
    arguments = launch_arguments(world, release_raw, teardown, docker, ROLE)
    code = f"w2_grade_launch:{fault}"
    if fault == "release_digest":
        arguments["expected_release_sha256"], code = OTHER, "mixed_grade:release_digest"
    elif fault in ("legacy_release", "wrong_binding"):
        fields = ({"schema": LEGACY_RELEASE_SCHEMA} if fault == "legacy_release"
                  else {"matched_binding_sha256": OTHER})
        arguments["expected_release_sha256"] = digest_bytes(_rewrite_release(world, release_raw, **fields))
        code = "mixed_grade:release_encoding" if fault == "legacy_release" else "w2_grade_launch:rank_exit"
    elif fault == "teardown_digest":
        arguments["expected_teardown_sha256"], code = OTHER, "w2_teardown:digest"
    elif fault == "teardown":
        fields = {key: value for key, value in strict_json(teardown).items() if key != "schema"}
        other = grade_exit_module.teardown_receipt(**(fields | {"binding_sha256": OTHER}))
        path = world.roots["release"] / "teardown.json"
        path.unlink()
        path.write_bytes(other)
        arguments["expected_teardown_sha256"] = digest_bytes(other)
    elif fault == "controls_digest":
        arguments["expected_setup_cost_sha256"], code = OTHER, "w2_grade_launch:controls"
    elif fault == "checkout":
        arguments["checkout"] = Checkout("c" * 40, world.rank.checkout.tree, world.rank.checkout.closure_digests)
    elif fault == "exit_exists":
        (world.roots["grade_exits"] / f"{ATTEMPT}.grade-exit.json").write_bytes(b"generated")
    else:
        arguments["role"] = grade_release.RoleSpec("container:" + "0" * 64, ROLE.entry, ROLE.python_path, ROLE.mounts)
    _refused(code, lambda: launch_grade(**arguments))
    assert _creates(docker) == 1 and not os.listdir(world.roots["grade"])
    assert not (world.roots["grade_exits"] / f"{ATTEMPT}.scorecard.json").exists()


@pytest.mark.parametrize(("frame", "code"), [
    (role_refusal_frame("matched_grade:catalog_release"), "matched_grade:catalog_release"),
    (canonical_bytes({"schema": "cloe-w2-matched-grade-role-refusal-v1", "code": "w2_grade_launch:readback"},
                     ascii_only=True), "w2_grade_frame:code"),
])
def test_a_role_refusal_passes_through_and_leaves_no_exit_or_role(world: GradeWorld, frame: bytes, code: str) -> None:
    release_raw, teardown, docker = _released(world)
    docker.on_start = lambda *_: (frame + b"\n", 3, False)
    _refused(code, lambda: launch_grade(**launch_arguments(world, release_raw, teardown, docker, ROLE)))
    assert docker.containers == {} and not os.listdir(world.roots["grade_exits"])
