"""Prove the persisted W2 rank inputs and the shipped rank role entry (W2-BUILD-10) on generated data."""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

from common_lore_index_test_support.w2_rank_routes import route_provider
from common_lore_index_test_support.w2_rank_world import RankWorld, build_world, in_process_receiver
import retrieval_evaluation_mixed_ranking as ranking
import retrieval_evaluation_w2_rank_inputs as inputs
import retrieval_evaluation_w2_rank_role as role
from retrieval_body_study_files import publish_member
from retrieval_evaluation_w2_rank_exit import ROLE_REFUSAL_SCHEMA, read_role_frame
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

REPO = Path(inputs.__file__).resolve().parents[1]
OTHER = digest_bytes(b"generated other value")


@pytest.fixture
def world(tmp_path: Path) -> RankWorld:
    return build_world(tmp_path.resolve(), python=sys.executable)


def _read(world: RankWorld, root: Path | None = None, **overrides: str) -> Any:
    anchors = dict(zip(("admission_sha256", "schedule_sha256", "destinations_sha256"), world.anchors())) | overrides
    return inputs.read_rank_inputs(root or world.roots["inputs"], **anchors)


def _refused(code: str, call: Any) -> None:
    with pytest.raises(ValueError, match=f"^{code}$") as caught:
        call()
    assert "/" not in str(caught.value)


def test_the_inputs_round_trip_the_admission(world: RankWorld) -> None:
    admission = _read(world)
    expected = world.admission
    assert (admission.attempt_id, admission.declaration, admission.schedule, admission.authority,
            dict(admission.source_files), admission.destinations) == (
        expected.attempt_id, expected.declaration, expected.schedule, expected.authority,
        dict(expected.source_files), expected.destinations)
    manifest = json.loads((world.roots["inputs"] / inputs.MANIFEST).read_bytes())
    assert manifest["schema"] == "cloe-w2-matched-rank-inputs-v1" and set(manifest) == set(inputs.MANIFEST_FIELDS)
    assert manifest["destinations_sha256"] == digest_bytes(canonical_bytes(list(expected.destinations)))
    assert not any(key in manifest for key in ("tasks", "gold", "membership", "safety"))


def _rewrite(path: Path, raw: bytes) -> None:
    path.chmod(0o600)
    path.write_bytes(raw)


@pytest.mark.parametrize("case", [
    "admission_anchor", "schedule_anchor", "destinations_anchor", "source_member", "manifest_sources",
    "manifest_encoding", "partial",
])
def test_every_input_refusal(tmp_path: Path, world: RankWorld, case: str) -> None:
    manifest_path = world.roots["inputs"] / inputs.MANIFEST
    manifest = json.loads(manifest_path.read_bytes())
    root, overrides, code = None, {}, "w2_rank_inputs:anchor"
    if case.endswith("_anchor"):
        overrides = {case.replace("_anchor", "_sha256"): OTHER}
    elif case == "source_member":
        _rewrite(world.roots["inputs"] / "sources" / "fixture.py", b"# generated drift\n")
        code = "w2_rank_inputs:member"
    elif case == "manifest_sources":
        manifest["source_files"]["generated-extra.py"] = OTHER
        _rewrite(manifest_path, canonical_bytes(manifest, ascii_only=True))
        code = "w2_rank_inputs:sources"
    elif case == "manifest_encoding":
        _rewrite(manifest_path, json.dumps(manifest).encode())
        code = "w2_rank_inputs:manifest"
    else:
        root = tmp_path.resolve() / "partial"
        root.mkdir(mode=0o700)
        publish_member(root, inputs.DECLARATION, world.admission.declaration)
        code = "w2_rank_inputs:member"
    _refused(code, lambda: _read(world, root, **overrides))


def test_inputs_are_only_written_into_an_empty_root(world: RankWorld) -> None:
    _refused("w2_rank_inputs:root", lambda: inputs.write_rank_inputs(world.roots["inputs"], world.admission))
    _refused("w2_rank_inputs:root", lambda: inputs.write_rank_inputs(world.roots["inputs"] / "absent", world.admission))


def _role_main(argv: list[str], routes: Any) -> tuple[int, bytes]:
    stdout = io.BytesIO()
    code = role.main(argv, routes=routes, stdout=stdout)
    return code, stdout.getvalue()


def _arguments(world: RankWorld) -> list[str]:
    return [str(world.roots[name]) for name in ("inputs", "requests", "attempts")] + list(world.anchors())


def _refusal(frame: bytes) -> str:
    document = json.loads(frame)
    assert frame.endswith(b"\n") and frame.count(b"\n") == 1 and document["schema"] == ROLE_REFUSAL_SCHEMA
    return document["code"]


def test_the_role_ranks_once_and_refuses_a_reused_attempt(world: RankWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ranking, "receive_native_execution", in_process_receiver)
    routes = route_provider(world.config)
    code, frame = _role_main(_arguments(world), routes)
    assert code == 0 and read_role_frame(frame[:-1])["observation_count"] == 216
    code, frame = _role_main(_arguments(world), routes)
    assert code == role.REFUSAL_EXIT and _refusal(frame) == "w2_rank_role:attempt_exists"


def _unexpected(_: Any) -> Any:
    raise LookupError("generated unexpected failure")


@pytest.mark.parametrize(("case", "code"), [
    ("unbound", "w2_rank_role:routes_unbound"), ("count", "w2_rank_role:arguments"),
    ("relative", "w2_rank_role:arguments"), ("anchor", "w2_rank_inputs:anchor"), ("routes", "w2_rank_role:routes"),
    ("unexpected", "w2_rank_role:failed"),
])
def test_the_role_writes_one_bounded_refusal_frame(world: RankWorld, case: str, code: str) -> None:
    argv, routes = _arguments(world), route_provider(world.config)
    if case == "unbound":
        routes = None
    elif case == "count":
        argv = argv[:5]
    elif case == "relative":
        argv[0] = os.path.relpath(argv[0])
    elif case == "anchor":
        argv[3] = OTHER
    elif case == "unexpected":
        routes = _unexpected
    else:
        routes = lambda _: "generated"  # noqa: E731
    status, frame = _role_main(argv, routes)
    assert status == role.REFUSAL_EXIT and _refusal(frame) == code
    assert not list(world.roots["attempts"].iterdir())


def test_the_shipped_role_script_refuses_unbound_routes(world: RankWorld) -> None:
    environment = {"PYTHONPATH": f"{REPO / 'tools'}:{REPO / 'src/main/python'}"}
    result = subprocess.run([sys.executable, "-B", "-s", "-P", str(REPO / "tools" / "retrieval_evaluation_w2_rank_role.py"),
                             *_arguments(world)], env=environment, capture_output=True, timeout=120, check=False)
    assert result.returncode == role.REFUSAL_EXIT and _refusal(result.stdout) == "w2_rank_role:routes_unbound"
    assert not list(world.roots["attempts"].iterdir())
