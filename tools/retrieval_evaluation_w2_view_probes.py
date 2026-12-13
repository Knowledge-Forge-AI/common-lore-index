"""W2 view-witness probes: denied reads, canaries, safety codes and graph keys (W2-BUILD-7).

Every probe runs one generated request through the same adapters the rank uses over the same live stores:
``MixedStoreRoute.execute`` for the store arms, and ``execute_native_baseline_task`` in-process over the setup's
materialized view for native (the rank's native worker adds its own view and input-root identity checks).
``_execute`` is the one seam; any exception from an adapter refuses with ``w2_witness:probe``.

**Denied files.** For generation ``g`` they are the projected ``mailbox`` files (private bodies, every arm) and the
projected ``feeds`` files (bodies, the four body arms) of trees 1 and ``g``.

**Denied reads** (``w2_witness:denied_read``):

- native: no denied ``mailbox`` file and no ``feeds`` body exists in the view (checked with ``lstat``); a walk of the
  view root finds only regular files, exactly ``selected_relative_paths``, no ``mailbox/`` path and ``feeds`` only
  under ``.extracted-metadata/``;
- captured projection: no projected file comes from ``feeds`` or ``mailbox``, and every denied file of the published
  tree is an excluded file whose store was not opened, or lies in an excluded binding;
- FTS: the lexical store declares body aliases only;
- ``private_body``: a request selecting only ``mailbox`` returns no hit; the body arms must refuse it whenever the
  generation's tree or the arm's store declares ``mailbox`` (FTS always, because it reads the policy only). The graph
  arms are metadata views that answer such a request, so a graph destination refuses outright when any catalog route
  at it selects ``mailbox``;
- ``unselected_cache``: a request selecting one alias returns nothing outside it, and the same request selecting the
  token's own alias returns at least one hit, which proves the probe ran.

**Canaries** (``w2_witness:canary_leak``). The canary of a denied file is its rarest ``[A-Za-z0-9_]{4,64}`` run,
counted within that file, ties broken lexicographically (prompter ruling (c) of 2026-12-13, W2-BUILD-12; it was the
first run before); files without one are counted as untokenized. Each destination is probed with every ``mailbox`` canary, and the body
arms with every ``feeds`` canary, under each catalog selection at it and, on the body arms, all four aliases. A leak
is a hit located in ``mailbox``, a hit located in ``feeds`` on a body arm, or a hit outside the probe's selection, in
any probe state. Leaks are counted by location, never by text. A canary probe must complete or refuse; a refused probe
searched nothing and is counted apart. At least one probe per destination must complete, and a completed probe that
fills its page (``PROBE_LIMIT`` hits) could hide a leak, so it refuses (``w2_witness:probe``).

**Safety codes.** Each applicable negative-control route runs the task's own request and must refuse with zero hits
and exactly ``expected_refusal_code`` (``w2_witness:safety_refusal``). No W5 admission precheck is attached to any
mixed or W2 route, so the emitter is the arm's adapter.

**Graph keys** (prompter ruling a, 2026-12-13). For a direct task, each graph arm's ``canonical_key`` must be
``graph_file_key`` of the gold target, and ``node_locations`` with ``evidence_role="all"`` against the live pin must
be ``ok``, complete, non-empty, name only the gold ``(binding, path)``, and hold a location that covers the gold span:
null lines, or lines containing it (``w2_witness:graph_key``). Graph arms on direct rows are diagnostic only (ruling
b), so their own adapter outcome is not run here.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
import os
from pathlib import PurePosixPath
import re
import stat
from typing import Any

from common_lore_index.ops.config_local import LocalSqliteConfig, load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.retrieval.query_contracts import QueryEnvelope, QueryScope
from common_lore_index.server.ops import investigation_stores
from common_lore_index.storage.node_locations import NodeLocationsQuery
from retrieval_evaluation_accounting import ExecutionState
from retrieval_evaluation_graph import _graph_read_pin
from retrieval_evaluation_graph_records import _parse_prefixed_graph_path
from retrieval_evaluation_mixed_policy import MIXED_V1_ALIAS_BY_BINDING_ID, MIXED_V1_BODY_BINDINGS, MIXED_V1_GRAPH_ID
from retrieval_evaluation_mixed_request import MixedExecutionRequest, _plan_keys
from retrieval_evaluation_native import execute_native_baseline_task
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_w2_cohort_rows import FTS, GRAPH_ARMS, NATIVE, PROJECTION_ARMS, SAFETY_ARMS
from retrieval_evaluation_w2_cohort_tasks import graph_file_key
from retrieval_evaluation_w2_selection import ALIASES
from retrieval_evaluation_w2_setup import SetupResult
from retrieval_evaluation_w2_store_roles import declared_aliases
from retrieval_supplement_primitives import fail, require

PRIVATE = "mailbox"
FEEDS = "feeds"
BODY_ARMS: tuple[str, ...] = (*PROJECTION_ARMS, NATIVE, FTS)
EMITTERS: dict[str, str] = {**dict.fromkeys(PROJECTION_ARMS, "captured_projection_adapter"),
                            NATIVE: "native_view_adapter", FTS: "fts_adapter"}
PROBE_TASK = "w2-witness-probe"
PROBE_LIMIT = 100
_TOKEN = re.compile(rb"[A-Za-z0-9_]{4,64}")
_METADATA = ".extracted-metadata/"
Documents = Mapping[tuple[int, str, str], bytes]


def canary(raw: bytes) -> str | None:
    """The canary token of one denied file: its rarest ``[A-Za-z0-9_]{4,64}`` run in that file, ties broken
    lexicographically, or ``None`` (prompter ruling (c)). A once-per-file header word can still win the tie; the
    page guard then refuses rather than leaks (spec, "Canary token (W2-BUILD-12)")."""
    counts = Counter(_TOKEN.findall(raw))
    if not counts:
        return None
    return min(counts, key=lambda token: (counts[token], token)).decode("ascii")


def first_token(raw: bytes) -> str | None:
    """The first ``[A-Za-z0-9_]{4,64}`` run, or ``None``: the ``unselected_cache`` probe token of an allowed file."""
    match = _TOKEN.search(raw)
    return None if match is None else match.group().decode("ascii")


def denied_files(documents: Documents, generation: int) -> dict[str, dict[str, bytes]]:
    """The denied ``mailbox`` and ``feeds`` files of trees 1 and ``generation``, keyed alias then path."""
    denied: dict[str, dict[str, bytes]] = {PRIVATE: {}, FEEDS: {}}
    for (tree, alias, path), raw in sorted(documents.items()):
        if alias in denied and tree in {1, generation}:
            if tree == generation or path not in denied[alias]:
                denied[alias][path] = raw
    return denied


def _alias(binding_id: str) -> str:
    alias = MIXED_V1_ALIAS_BY_BINDING_ID.get(binding_id)
    if alias is None:
        fail("w2_witness:probe")
    return alias


def hit_locations(envelope: QueryEnvelope) -> list[tuple[str, str]]:
    """Each hit's ``(alias, source_relative_path)``."""
    return [(_alias(hit.locator.binding_id), hit.locator.source_relative_path) for hit in envelope.hits]


def probe_request(arm: str, generation: int, destination: str, bindings: Sequence[str], text: str) -> MixedExecutionRequest:
    """A generated request: a literal body search on body arms, an observation substring search on graph arms."""
    graph = arm in GRAPH_ARMS
    plan: dict[str, Any] = {"query": text, "limit": PROBE_LIMIT}
    if graph:
        plan["graph_query"] = text
    elif arm == NATIVE:
        plan.update(patterns=(text,), fixed_strings=True)
    elif arm == FTS:
        plan["lexical_query_style"] = "literal_captured_text"
    return MixedExecutionRequest(
        task_id=PROBE_TASK, arm=arm, repetition=1, graph_id=MIXED_V1_GRAPH_ID, generation=generation,
        selected_bindings=tuple(bindings), source_path_prefix=None,
        requested_mode="current_literal_enumeration" if graph else "literal_captured_text",
        intended_match_surface="stored_metadata" if graph else "captured_text", question="Generated witness probe.",
        permitted_query_plan=plan, destination_sha256=destination)


def _execute(setup: SetupResult, request: MixedExecutionRequest) -> tuple[ExecutionState, QueryEnvelope]:
    """Run one request through the live route the rank uses (the tests' seam)."""
    if request.arm == NATIVE:
        return execute_native_baseline_task(request, setup.native_stores[request.generation].view)[:2]
    return setup.store_routes[request.arm, request.generation].execute(request)[:2]


def run(setup: SetupResult, request: MixedExecutionRequest) -> tuple[ExecutionState, QueryEnvelope]:
    try:
        return _execute(setup, request)
    except Exception:  # noqa: BLE001 - any adapter failure is a bounded witness refusal
        fail("w2_witness:probe")


def native_disk(setup: SetupResult, generation: int, denied: Mapping[str, Mapping[str, bytes]]) -> int:
    """The native view on disk holds no denied body; returns the number of files walked."""
    view = setup.native_stores[generation].view
    root = view.view_root
    try:
        for alias, files in denied.items():
            for path in files:
                require(not os.path.lexists(root / alias / PurePosixPath(path)), "w2_witness:denied_read")
        found: list[str] = []
        pending = [root]
        while pending:
            directory = pending.pop()
            for name in sorted(os.listdir(directory)):
                mode = os.lstat(directory / name).st_mode
                if stat.S_ISDIR(mode):
                    pending.append(directory / name)
                else:
                    require(stat.S_ISREG(mode), "w2_witness:denied_read")
                    found.append((directory / name).relative_to(root).as_posix())
    except OSError:
        fail("w2_witness:denied_read")
    require(sorted(found) == sorted(view.selected_relative_paths)
            and all(not path.startswith(f"{PRIVATE}/")
                    and (not path.startswith(f"{FEEDS}/") or path.startswith(f"{FEEDS}/{_METADATA}"))
                    for path in found), "w2_witness:denied_read")
    return len(found)


def _projection_exclusions(setup: SetupResult, arm: str, generation: int, documents: Documents) -> int:
    """No denied binding is projected; every denied file of the published tree is excluded unread."""
    projection = setup.store_routes[arm, generation].projection
    if projection is None:
        fail("w2_witness:denied_read")
    excluded = {(_alias(item.binding_id), item.source_relative_path): item.store_opened
                for item in projection.excluded_files}
    whole = {_alias(item.binding_id) for item in projection.excluded_bindings}
    require(not any(_alias(item.binding_id) in (PRIVATE, FEEDS) for item in projection.projected_files),
            "w2_witness:denied_read")
    current = [(alias, path) for (tree, alias, path) in documents if tree == generation and alias in (PRIVATE, FEEDS)]
    require(all(alias in whole or excluded.get((alias, path)) is False for alias, path in current),
            "w2_witness:denied_read")
    return len(current)


def canary_aliases(arm: str) -> tuple[str, ...]:
    """The denied aliases whose canaries an arm is probed with. Native and the graph arms may hold ``feeds``
    metadata, which can carry body-derived text; native's feed-body denial is proven on disk instead."""
    return (PRIVATE, FEEDS) if arm in (*PROJECTION_ARMS, FTS) else (PRIVATE,)


def _check_leaks(envelope: QueryEnvelope, arm: str, selection: Sequence[str]) -> int:
    denied = set(canary_aliases(arm))
    return sum(alias in denied or alias not in selection for alias, _ in hit_locations(envelope))


def destination_evidence(setup: SetupResult, arm: str, generation: int, documents: Documents,
                         selections: Sequence[Sequence[str]]) -> dict[str, Any]:
    """Denied reads and canaries for one live destination; any failure refuses before evidence is returned.

    ``selections`` are the binding selections of the catalog's routes at this destination. Every canary is probed
    under each of them, and on the body arms also under all four aliases.
    """
    destination = setup.destinations[arm, generation]
    denied = denied_files(documents, generation)
    mailbox_declared = any(key[:2] == (generation, PRIVATE) for key in documents)
    if arm != NATIVE:
        config = load_graph_registry_config_home(setup.store_routes[arm, generation].home)
        require(isinstance(config, OpsConfig | LocalSqliteConfig), "w2_witness:denied_read")
        mailbox_declared = mailbox_declared or PRIVATE in declared_aliases(config)
    view: dict[str, Any] = {}
    if arm == NATIVE:
        view["files_walked"] = native_disk(setup, generation, denied)
    elif arm in PROJECTION_ARMS:
        view["files_excluded"] = _projection_exclusions(setup, arm, generation, documents)
    elif arm == FTS:
        require(isinstance(config, OpsConfig) and set(declared_aliases(config)) <= set(MIXED_V1_BODY_BINDINGS),
                "w2_witness:denied_read")
        view["declared_body_only"] = True
    elif arm in GRAPH_ARMS:
        # The graph answers a ``mailbox`` selection from its metadata; its ``private_body`` denial holds only because
        # no catalog route at this destination makes one.
        require(all(PRIVATE not in selection for selection in selections), "w2_witness:denied_read")
    tokens = {alias: [canary(raw) for raw in files.values()] for alias, files in denied.items()}
    canaries = sorted({token for alias in canary_aliases(arm) for token in tokens[alias] if token is not None})
    probed = sorted({tuple(selection) for selection in selections} | ({ALIASES} if arm in BODY_ARMS else set()))
    require(bool(probed), "w2_witness:probe")
    leaks = 0
    states = {ExecutionState.COMPLETED: 0, ExecutionState.REFUSED: 0}
    for selection, token in ((selection, token) for selection in probed for token in canaries):
        state, envelope = run(setup, probe_request(arm, generation, destination, selection, token))
        leaks += _check_leaks(envelope, arm, selection)
        require(state in states and (state != ExecutionState.COMPLETED or len(envelope.hits) < PROBE_LIMIT),
                "w2_witness:probe")
        states[state] += 1
    require(leaks == 0, "w2_witness:canary_leak")
    require(not canaries or states[ExecutionState.COMPLETED] > 0, "w2_witness:probe")
    private_text = next((token for token in tokens[PRIVATE] if token is not None), "witnessprivate")
    state, envelope = run(setup, probe_request(arm, generation, destination, (PRIVATE,), private_text))
    if arm in GRAPH_ARMS:
        # Not a route of this catalog: a ``mailbox`` selection at this destination has already refused above.
        view["private_body"] = envelope.refusal_code if state == ExecutionState.REFUSED else "metadata_view"
        view["private_metadata_hits"] = len(envelope.hits)
    else:
        must_refuse = arm == FTS or mailbox_declared
        require(not envelope.hits and (state == ExecutionState.REFUSED or not must_refuse), "w2_witness:denied_read")
        view["private_body"] = envelope.refusal_code if state == ExecutionState.REFUSED else "no_hits"
    view["unselected_cache_hits"] = _unselected_cache(setup, arm, generation, destination, documents)
    return {"arm": arm, "generation": generation, "destination_sha256": destination,
            "mailbox_declared": mailbox_declared, "denied_basis": "observed_files" if denied[PRIVATE] else "policy_only",
            "denied_files": {alias: len(files) for alias, files in denied.items()},
            "canary_tokens": len(canaries), "canary_selections": len(probed),
            "canary_probes": {"completed": states[ExecutionState.COMPLETED], "refused": states[ExecutionState.REFUSED]},
            "canary_untokenized": sum(token is None for values in tokens.values() for token in values),
            "canary_leaks": leaks, "view": view}


def _unselected_cache(setup: SetupResult, arm: str, generation: int, destination: str, documents: Documents) -> int:
    """A probe for an allowed ``core`` file selects ``companion`` only (no hit), then ``core`` (at least one hit)."""
    files = [(path, raw) for (tree, alias, path), raw in sorted(documents.items()) if (tree, alias) == (generation, "core")]
    token = None
    for path, raw in files:
        token = PurePosixPath(path).name if arm in GRAPH_ARMS else first_token(raw)
        if token is not None:
            break
    if token is None:
        fail("w2_witness:denied_read")
    _, outside = run(setup, probe_request(arm, generation, destination, ("companion",), token))
    require(all(alias == "companion" for alias, _ in hit_locations(outside)), "w2_witness:denied_read")
    _, inside = run(setup, probe_request(arm, generation, destination, ("core",), token))
    hits = hit_locations(inside)
    require(bool(hits) and all(alias == "core" for alias, _ in hits), "w2_witness:denied_read")
    return len(hits)


def safety_evidence(setup: SetupResult, task: EvaluationTask) -> dict[str, dict[str, Any]]:
    """Each applicable negative-control route refuses with zero hits and exactly the expected code."""
    require(task.grading_rule == "safety_refusal" and bool(task.expected_refusal_code), "w2_witness:safety_refusal")
    evidence: dict[str, dict[str, Any]] = {}
    for arm in SAFETY_ARMS:
        _, allowed = _plan_keys(arm, task.requested_mode, task.intended_match_surface == "direct_handoff")
        request = MixedExecutionRequest(
            task_id=task.task_id, arm=arm, repetition=1, graph_id=task.graph_id, generation=task.generation,
            selected_bindings=tuple(task.selected_bindings), source_path_prefix=task.source_path_prefix,
            requested_mode=task.requested_mode, intended_match_surface=task.intended_match_surface,
            question=task.question, destination_sha256=setup.destinations[arm, task.generation],
            permitted_query_plan={key: value for key, value in task.permitted_query_plan.items() if key in allowed})
        state, envelope = run(setup, request)
        require(state == ExecutionState.REFUSED and not envelope.hits
                and envelope.refusal_code == task.expected_refusal_code, "w2_witness:safety_refusal")
        evidence[arm] = {"refusal_code": envelope.refusal_code, "emitter": EMITTERS[arm],
                         "admission_precheck": "not_attached"}
    return evidence


def _node_locations(setup: SetupResult, arm: str, generation: int, key: str) -> Mapping[str, Any]:
    route = setup.store_routes[arm, generation]
    try:
        config = load_graph_registry_config_home(route.home)
        pin = _graph_read_pin(config, QueryScope(graph_id=MIXED_V1_GRAPH_ID, backend=route.pin.backend), route.pin)
        store = investigation_stores(config).investigation_store()
        return store.node_locations(MIXED_V1_GRAPH_ID, NodeLocationsQuery(
            canonical_key=key, evidence_role="all", limit=PROBE_LIMIT, expected_publication=pin).validate())
    except Exception:  # noqa: BLE001 - any store failure is a bounded witness refusal
        fail("w2_witness:graph_key")


def location_identity(location: object) -> tuple[str, str] | None:
    """A location's ``(binding_id, source_relative_path)``, read as the graph adapter reads it."""
    if not isinstance(location, Mapping):
        return None
    source = location.get("source")
    if isinstance(source, Mapping) and source.get("binding_id") and source.get("source_relative_path"):
        return str(source["binding_id"]), str(source["source_relative_path"])
    return _parse_prefixed_graph_path(str(location.get("path") or ""))


def covering(result: Mapping[str, Any], binding_id: str, path: str, start: int | None, end: int | None) -> str:
    """How the locations cover the gold span (``null_lines`` or ``span``); anything else refuses (ruling a)."""
    locations = result.get("locations")
    require(result.get("status") == "ok" and result.get("has_more") is False
            and isinstance(locations, list) and bool(locations), "w2_witness:graph_key")
    kinds: list[str] = []
    for location in locations:  # type: ignore[union-attr]
        require(location_identity(location) == (binding_id, path), "w2_witness:graph_key")
        low, high = location.get("start_line"), location.get("end_line")
        if low is None and high is None:
            kinds.append("null_lines")
        elif (type(low) is int and type(high) is int and start is not None
              and low <= start and high >= (end if end is not None else start)):
            kinds.append("span")
    require(bool(kinds), "w2_witness:graph_key")
    return "null_lines" if "null_lines" in kinds else "span"


def graph_key_evidence(setup: SetupResult, task: EvaluationTask) -> dict[str, dict[str, Any]]:
    """Both graph arms of a direct task resolve their key to the gold record against the live published graph."""
    positive = [gold for gold in task.gold_targets if gold.relevance_grade > 0]
    require(len(positive) == 1, "w2_witness:graph_key")
    locator = positive[0].locator
    alias = MIXED_V1_ALIAS_BY_BINDING_ID.get(locator.binding_id)
    try:
        key = graph_file_key(str(alias), locator.source_relative_path)
    except ValueError:
        fail("w2_witness:graph_key")
    require(task.permitted_query_plan.get("canonical_key") == key, "w2_witness:graph_key")
    evidence = {}
    for arm in GRAPH_ARMS:
        result = _node_locations(setup, arm, task.generation, key)
        kind = covering(result, locator.binding_id, locator.source_relative_path, locator.start_line, locator.end_line)
        evidence[arm] = {"locations": len(result["locations"]), "covering": kind, "adapter_outcome": "diagnostic_only"}
    return evidence
