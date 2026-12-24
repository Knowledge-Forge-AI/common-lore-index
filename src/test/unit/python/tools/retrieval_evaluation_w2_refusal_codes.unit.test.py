"""Prove the W2-BUILD-5B pins: the direct-row graph file key and the safety refusal-class codes.

``graph_file_key`` must equal the key the product assigns a discovered file once multi-source capture has namespaced
it under its binding alias (``FileInfo.to_observation`` -> ``_namespaced_observation`` ->
``_canonicalize_file_observation``), and must refuse a path the key would normalize. ``REFUSAL_CLASS_CODES`` must
equal the code the four applicable arms' real refusal paths emit for the generated negative-control task: both
captured-projection backends (one adapter), native over a view materialized with all four aliases, and FTS against a
PostgreSQL home that is never connected. Every input is generated; mixed-v1 identities come from the registered
public-text fixture and the policy is ``build_mixed_v1_projection_policy``.
"""

from __future__ import annotations

import copy
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.canonicalization.file_family import _canonicalize_file_observation
from common_lore_index.graph.discovery_records import FileInfo
from common_lore_index.graph.multi_source_routing import _namespaced_observation
from common_lore_index.retrieval.projection_build import build_captured_text_projection
from common_lore_index.retrieval.publication_binding import ProjectionInputs
from common_lore_index.retrieval.query_contracts import CapabilityState
from common_lore_index_test_support.w2_cohort_world import REFUSAL_CLASS, cohort_rows
from common_lore_index_test_support.w2_council_intake_world import refused, words
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, source
from common_lore_index_test_support.w5_public_text_registered_fixture import build_registered_fixture_projection
from retrieval_evaluation_fts import execute_postgres_native_fts_task
from retrieval_evaluation_grading import ExecutionState
from retrieval_evaluation_mixed_policy import binding_id_for_alias, build_mixed_v1_projection_policy
from retrieval_evaluation_mixed_request import _plan_keys
from retrieval_evaluation_native import execute_native_baseline_task
from retrieval_evaluation_reference import execute_projection_reference_task
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_views import materialize_native_search_view
from retrieval_evaluation_w2_cohort_rows import FTS, NATIVE, PROJECTION_ARMS, read_row
import retrieval_evaluation_w2_cohort_tasks as tasks

ALLOCATION = json.loads(ALLOCATION_PATH.read_bytes())
CELLS = {target["id"]: target["cell"] for target in ALLOCATION["targets"]}
NEGATIVE, SLOT = 20, 11
# A PostgreSQL home for the FTS precheck; it is never connected (port 9), as in ``driverless_postgres_home``.
POSTGRES_HOME_TOML = (
    'schema_version = 1\n[storage]\nbackend = "postgresql"\n\n[postgres]\nhost = "127.0.0.1"\nport = 9\n'
    'database = "unused"\nuser = "unused"\n\n[service]\nmode = "local"\nmcp_transport = "stdio"\n'
    'log_level = "info"\n\n[[graphs]]\nid = "mixed-v1"\nname = "mixed-v1"\nroot_path = "{root}"\n'
    'repository_name = "mixed-v1"\nprivacy = "public-dev"\nenabled = true\nmcp_visible = true\n'
    'extractor_profile = "default"\nrefresh_policy = "manual"\n\n'
    '[server_memory]\nenabled = false\npath = "./server-memory"\nmode = "read_only"\n'
)


def _postgres_home(home: Path) -> Path:
    home.mkdir(mode=0o700)
    (home / "material").mkdir()
    (home / "repomap.cloe.toml").write_text(POSTGRES_HOME_TOML.format(root=(home / "material").as_posix()),
                                           encoding="utf-8")
    return home


@pytest.mark.parametrize(("alias", "path", "key"), [
    ("companion", "fixture/c22/companion.txt", "file:companion/fixture/c22/companion.txt"),
    ("core", "pkg/a b+c.py", "file:core/pkg/a%20b%2Bc.py"),
    ("feeds", "n/é.xml", "file:feeds/n/%C3%A9.xml"),
])
def test_the_graph_file_key_is_the_alias_prefixed_file_key(alias: str, path: str, key: str) -> None:
    assert tasks.graph_file_key(alias, path) == key


@pytest.mark.parametrize("path", ["", "a/", "/a", "a//b", "a/./b", "./a", "a/../b", "a\\b", ".."])
def test_a_path_the_key_would_normalize_is_refused(path: str) -> None:
    refused("w2_catalog:handoff_key", lambda: tasks.graph_file_key("companion", path))


@pytest.mark.parametrize(("alias", "path"), [
    ("companion", "fixture/c22/companion.txt"), ("core", "pkg/a b+c.py"), ("core", "README.md"),
])
def test_the_graph_file_key_is_the_key_the_product_assigns_a_discovered_file(alias: str, path: str) -> None:
    observation = FileInfo(path=path, language="text", role="source", content_hash="0" * 64, executable=False,
                           generated=False).to_observation()
    captured: Any = SimpleNamespace(  # the two fields of ``_CapturedSource`` the namespacing reads
        config=SimpleNamespace(alias=alias, binding_id=binding_id_for_alias(alias), role="source", revision=1),
        snapshot=SimpleNamespace(binding=SimpleNamespace(graph_id="mixed-v1"), snapshot_id="generated-snapshot",
                                 manifest_digest="generated-digest"))
    nodes: dict[str, Any] = {}
    evidence: list[Any] = []
    diagnostics: list[Any] = []
    _canonicalize_file_observation(observation=_namespaced_observation(observation, captured), ordinal=0,
                                   nodes=nodes, evidence=evidence, node_evidence_links=[], diagnostics=diagnostics)
    assert list(nodes) == [tasks.graph_file_key(alias, path)] and not diagnostics
    # A file node's evidence has no lines (W2-BUILD-5B spec: the W2-BUILD-7 witness may see null lines).
    assert (evidence[0].start_line, evidence[0].end_line) == (None, None)


def _negative_task(bindings: list[str]) -> EvaluationTask:
    """The generated negative-control row mapped to its task, selecting ``bindings`` (each given a record)."""
    row = copy.deepcopy(cohort_rows()[NEGATIVE])
    row["selected_bindings"] = bindings
    for alias in bindings:
        row["source_records"].append(source(alias, f"fixture/w2b5b/{alias}.txt", 1, "distractor", words(alias)))
    read_row(row)
    return tasks.map_task(row, SLOT, ALLOCATION["planned_cases"][SLOT - 1], CELLS)


def _arm_task(task: EvaluationTask, arm: str) -> EvaluationTask:
    """The task as the request projection sends it to ``arm``: the plan restricted to the arm's keys."""
    _, allowed = _plan_keys(arm, task.requested_mode, False)
    return replace(task, permitted_query_plan={key: value for key, value in task.permitted_query_plan.items()
                                               if key in allowed})


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> SimpleNamespace:
    root = tmp_path_factory.mktemp("w2b5b")
    inputs, _ = build_registered_fixture_projection(root / "spool")
    policy = build_mixed_v1_projection_policy()
    return SimpleNamespace(root=root, inputs=inputs, policy=policy,
                           projection=build_captured_text_projection(inputs, policy),
                           fts_home=_postgres_home(root / "pg-home"))


def _view(world: SimpleNamespace, name: str, aliases: tuple[str, ...]) -> Any:
    inputs: ProjectionInputs = world.inputs
    return materialize_native_search_view(world.root / name, manifest=inputs.manifest, bundle=inputs.bundle,
                                          store=inputs.store, policy=world.policy, selected_aliases=aliases)


def _runs(world: SimpleNamespace, task: EvaluationTask, view: Any) -> dict[str, tuple[Any, Any]]:
    runs: dict[str, tuple[Any, Any]] = {}
    for arm in PROJECTION_ARMS:
        runs[arm] = execute_projection_reference_task(_arm_task(task, arm), world.projection,
                                                      current_accepted=world.inputs.accepted_reference)[:2]
    runs[NATIVE] = execute_native_baseline_task(_arm_task(task, NATIVE), view)[:2]
    runs[FTS] = execute_postgres_native_fts_task(_arm_task(task, FTS), world.fts_home)[:2]
    return runs


@pytest.mark.parametrize("alias", ["feeds", "mailbox"])
def test_every_applicable_arm_refuses_with_the_mapped_code(world: SimpleNamespace, alias: str) -> None:
    task = _negative_task([alias])
    assert task.expected_refusal_code == tasks.REFUSAL_CLASS_CODES[REFUSAL_CLASS, alias]
    view = _view(world, f"view-{alias}", ("core", "companion", "feeds", "mailbox"))
    for arm, (state, envelope) in _runs(world, task, view).items():
        assert (arm, state, envelope.capability_state, envelope.hits, envelope.refusal_code) == (
            arm, ExecutionState.REFUSED, CapabilityState.REFUSED, (), task.expected_refusal_code)


def test_a_selection_with_a_body_binding_is_not_refused(world: SimpleNamespace) -> None:
    """Why the mapping requires exactly one metadata-only binding: a body binding makes the route answerable."""
    task = _negative_task(["feeds"])
    mixed = replace(task, selected_bindings=("core", "feeds"))
    for arm in PROJECTION_ARMS:
        state, envelope = execute_projection_reference_task(_arm_task(mixed, arm), world.projection,
                                                            current_accepted=world.inputs.accepted_reference)[:2]
        assert state != ExecutionState.REFUSED and envelope.refusal_code is None


def test_a_native_view_built_without_the_alias_does_not_refuse(world: SimpleNamespace) -> None:
    """Why W2-BUILD-6 must materialize the negative binding: an unselected alias is never a refusal."""
    task = _negative_task(["feeds"])
    state, envelope = execute_native_baseline_task(_arm_task(task, NATIVE),
                                                   _view(world, "view-body", ("core", "companion")))[:2]
    assert state != ExecutionState.REFUSED and envelope.refusal_code is None
