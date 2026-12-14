"""Read the W2 cell feasibility record and bind it under binding v3 (W2-RERUN-4; ADR 0241 decision 1).

This reader is imported by ``retrieval_evaluation_matched_binding``, which the rank admission and request projection
share, so it imports only the supplement primitives, the schema, the scope and the accounting enumeration. The
constants below are literal copies of the step 4b modules' (``..._w2_cell_feasibility``, ``..._w2_cell_probe``,
``..._w2_reachability``, ``..._w2_query_paths``, ``..._w2_reselect``) and of the binding's ``CELL_FIELDS``; a unit
test keeps every copy equal to its source.

**Record.** ``read_cell_feasibility`` reads ``cloe-w2-matched-cell-feasibility-v1`` (canonical ASCII, exact keys) and
recomputes everything the rows decide:

- 72 routes, six per task in ``W3_DEFAULT_ARMS`` order. ``planned[i]`` maps the arms of the ``i``-th task to their
  floor IDs (the allocation's required floors for slot ``i + 1``, the same in every iteration). With ``tasks`` the
  task IDs, generations and positive-gold counts are checked too; a prior iteration's record is read without them;
- the cell status from the execution state and the observed cell against ``floor_keys``, as ``cell_probe`` decides it;
- a planned route's gold has one class per positive gold and never ``lookup_refused``; an unplanned route's is null;
- the query path is one of the arm's paths; the own candidate is constant per task and distinct across tasks;
- ``attribution`` rows are well formed and consistent with their route (``_explained``: reasons match the route's
  failure or baseline gold, sets appear only on failing routes, a ``native_surface`` pair holds ``own`` and one
  contributor, an ``unattributed`` set is the whole contributor set). On a feasible record every route's attribution
  is empty;
- every census count except ``unplanned_unreachable`` (a count only), and the verdict. The census binds to the
  allocation, not to the record or to ``planned``: ``allocation_raw`` must be allocation v2 (``ALLOCATION_SHA256``, a
  copy of the binding's ``APPROVED_ALLOCATION_SHA256``, ADR 0243). ``planned`` must hold exactly its census, the sum of
  its targets' ``planned_distinct_positives`` (46), and a feasible record pins every one of those memberships.
  Allocation v1 is never read here: binding v2 carries no cell record, and attempt 2's record is hashed into
  ``prior_attempts`` and never parsed.

**Binding v3.** ``bind_record`` cross-binds the final record to the bound catalog, exposure, exclusions, the freeze's
destinations and the custody record's selection; it must be ``feasible`` and its census and iteration must equal the
custody record's ``cell_feasibility`` section. The bound exclusions document is read only for its iteration count and
row reasons: for each reason every arm's ``excluded_by_arm`` count is at most the rows with that reason, and their sum
is at least that (each row is derived on at least one arm). The exact per-arm count is the seal's, from every
iteration's record.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from retrieval_evaluation_accounting import ExecutionState
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_bytes, fail, is_digest, require, strict_json

RECORD_SCHEMA = "cloe-w2-matched-cell-feasibility-v1"
EXCLUSIONS_SCHEMA = "cloe-w2-matched-cell-exclusions-v1"
RECORD_FIELDS: tuple[str, ...] = (
    "schema", "iteration", "selection_sha256", "catalog_sha256", "destinations_sha256", "exposure_sha256",
    "prior_exclusions_sha256", "nonce_sha256", "routes", "census", "verdict",
)
ROUTE_FIELDS: tuple[str, ...] = (
    "task_id", "arm", "generation", "planned_floor", "probe", "execution_state", "observed_cell", "cell_status",
    "gold", "query_path", "contributors", "own", "attribution",
)
CENSUS_FIELDS: tuple[str, ...] = (
    "routes", "planned", "planned_feasible", "not_completed", "unplanned_floor_hits", "baseline_unreachable_gold",
    "nonbaseline_unreachable_gold", "unattributed", "unplanned_unreachable",
)
CELL_FIELDS: tuple[str, ...] = (
    "arm_id", "backend", "comparability_stratum", "comparator_exposure", "requested_mode",
    "effective_mode", "fallback", "match_surface", "query_style",
)
CLASSES: tuple[str, ...] = ("match_null_lines", "match_overlap", "path_no_overlap", "path_absent", "lookup_refused",
                            "not_returnable")
REACHABLE: tuple[str, ...] = CLASSES[:2]
BASELINE_ARMS: tuple[str, ...] = (
    "native_tools_baseline", "current_graph_baseline:sqlite", "current_graph_baseline:postgresql",
)
PATHS_BY_ARM: dict[str, tuple[str, ...]] = {
    "native_tools_baseline": ("native_handoff", "native_grep", "not_applicable"),
    "current_graph_baseline:sqlite": ("graph_handoff", "graph_navigation", "graph_observations", "not_applicable"),
    "current_graph_baseline:postgresql": ("graph_handoff", "graph_navigation", "graph_observations",
                                          "not_applicable"),
    "captured_projection_reference:sqlite": ("projection_literal", "not_applicable"),
    "captured_projection_reference:postgresql": ("projection_literal", "not_applicable"),
    "postgres_native_fts:postgresql": ("fts_lexical", "not_applicable"),
}
PROBES: tuple[str, ...] = ("nonce", "direct_locator")
EXCLUDED_REASONS: tuple[str, ...] = ("pinned_mismatch", "not_completed", "unplanned_floor_hit", "gold_reachability")
INCOMPATIBLE_REASONS: tuple[str, ...] = ("native_surface", "unattributed")
REASONS: tuple[str, ...] = (*EXCLUDED_REASONS, *INCOMPATIBLE_REASONS)
ROUTES = 72
MAX_ITERATIONS = 4
ALLOCATION_SHA256 = "sha256:1047e6a5c7968909e0ffa668da8bedc0a217acea5d5cb71a6f3fb000958743ff"
_CODE = "w2_cell_record"
SetKey = tuple[tuple[str, ...], str]


@dataclass(frozen=True)
class CellRecord:
    """A read feasibility record: its digest, bound digests, census, verdict, rows and planned cell keys."""

    sha256: str
    iteration: int
    digests: dict[str, str]
    census: dict[str, int]
    verdict: str
    routes: tuple[dict[str, Any], ...]
    planned_cells: dict[tuple[str, str], bytes]


def cell_key(cell: Mapping[str, Any]) -> bytes:
    return canonical_bytes({field: cell[field] for field in CELL_FIELDS}, ascii_only=True)


def _keys(value: object, fields: Sequence[str], code: str) -> dict[str, Any]:
    if not (isinstance(value, dict) and set(value) == set(fields)):
        fail(code)
    return value


def _names(value: object, minimum: int, code: str) -> list[str]:
    if not (isinstance(value, list) and len(value) >= minimum
            and all(type(item) is str and item for item in value) and value == sorted(set(value))):
        fail(code)
    return value


def read_attribution(value: object, code: str = f"{_CODE}:attribution") -> tuple[list[str], set[SetKey]]:
    """A row's attribution: the reasons excluding its own candidate and its incompatible keys."""
    row = _keys(value, ("excluded", "incompatible"), code)
    reasons = _names(row["excluded"], 0, code)
    require(set(reasons) <= set(EXCLUDED_REASONS), code)
    sets: list[SetKey] = []
    if not isinstance(row["incompatible"], list):
        fail(code)
    for item in row["incompatible"]:
        entry = _keys(item, ("members", "reason"), code)
        members = _names(entry["members"], 2, code)
        require(entry["reason"] in INCOMPATIBLE_REASONS
                and (entry["reason"] != "native_surface" or len(members) == 2), code)
        sets.append((tuple(members), str(entry["reason"])))
    require(sets == sorted(set(sets)), code)
    return reasons, set(sets)


def _explained(row: Mapping[str, Any], status: str, excluded: Sequence[str], derived: set[SetKey], *,
               baseline: bool) -> bool:
    """Whether ADR 0241 decision 2 could derive the route's ``attribution`` from the route's own row.

    Native causality is not in the record, so only necessary conditions are checked: each excluded reason is the
    route's failing status, or ``gold_reachability`` on a baseline arm with unreachable gold; incompatible sets appear
    only on a failing route that does not exclude ``own`` for that failure; a ``native_surface`` pair is ``own`` and
    one contributor; an ``unattributed`` set is the route's whole contributor set and its only set.
    """
    own, members = row["own"], set(row["contributors"])
    unreachable = any(item not in REACHABLE for item in row["gold"] or ())
    failures = set(EXCLUDED_REASONS) - {"gold_reachability"}
    reasons = all(baseline and unreachable if reason == "gold_reachability" else reason == status
                  for reason in excluded)
    pairs = all(own in names and set(names) - {own} <= members for names, reason in derived
                if reason == "native_surface")
    whole = any(reason == "unattributed" for _, reason in derived)
    return (reasons and pairs and (not derived or (status in failures and status not in excluded))
            and (not whole or derived == {(tuple(sorted(members)), "unattributed")}))


def _status(row: Mapping[str, Any], floor: str | None, floor_keys: Mapping[bytes, str], code: str) -> str:
    cell = _keys(row["observed_cell"], CELL_FIELDS, code)
    require(cell["arm_id"] == row["arm"] and row["execution_state"] in {state.value for state in ExecutionState}, code)
    key = cell_key(cell)
    if floor is None:
        return "unplanned_floor_hit" if key in floor_keys else "unplanned_clear"
    if row["execution_state"] != ExecutionState.COMPLETED.value:
        return "not_completed"
    return "pinned_match" if floor_keys.get(key) == floor else "pinned_mismatch"


def allocation_census(allocation_raw: bytes, code: str = _CODE) -> int:
    """The planned membership census of allocation v2, or ``code`` for any other allocation bytes.

    The digest pin is checked first, so only the reviewed in-tree allocation v2 is ever parsed here.
    """
    require(digest_bytes(allocation_raw) == ALLOCATION_SHA256, code)
    return sum(int(target["planned_distinct_positives"]) for target in strict_json(allocation_raw)["targets"])


def read_cell_feasibility(raw: bytes, *, allocation_raw: bytes, planned: Sequence[Mapping[str, str]],
                          floor_keys: Mapping[bytes, str], tasks: Sequence[EvaluationTask] | None = None,
                          code: str = _CODE) -> CellRecord:
    """The record, or ``code`` when it is not canonical, well formed and consistent with its own rows and the pinned
    allocation's census.

    Only the membership count is checked against ``allocation_raw``, not the identities, so callers must derive
    ``planned`` from the same allocation bytes (as ``bind_record`` and ``seal_cells`` do via ``binding._allocation``).
    """
    expected = allocation_census(allocation_raw, code)
    require(sum(map(len, planned)) == expected, code)
    try:
        document = strict_json(raw)
    except SupplementError:
        fail(code)
    record = _keys(document, RECORD_FIELDS, code)
    iteration = record["iteration"]
    digests = {name: record[name] for name in RECORD_FIELDS if name.endswith("_sha256")}
    require(record["schema"] == RECORD_SCHEMA and raw == canonical_bytes(record, ascii_only=True)
            and type(iteration) is int and 1 <= iteration <= MAX_ITERATIONS
            and all(is_digest(value) for value in digests.values()) and record["verdict"] in ("feasible", "infeasible")
            and isinstance(record["routes"], list) and len(record["routes"]) == ROUTES == 6 * len(planned), code)
    census = dict.fromkeys(CENSUS_FIELDS, 0)
    sets: set[SetKey] = set()
    owners: dict[str, str] = {}
    cells: dict[tuple[str, str], bytes] = {}
    empty = True
    for index, value in enumerate(record["routes"]):
        row = _keys(value, ROUTE_FIELDS, code)
        arm, floor, task_id = W3_DEFAULT_ARMS[index % 6], planned[index // 6].get(W3_DEFAULT_ARMS[index % 6]), row["task_id"]
        first = record["routes"][index - index % 6]
        require(row["arm"] == arm and row["planned_floor"] == floor and type(task_id) is str and task_id
                and type(row["generation"]) is int and (task_id, row["generation"]) == (first["task_id"], first["generation"])
                and row["probe"] in PROBES and row["query_path"] in PATHS_BY_ARM[arm], code)
        task = tasks[index // 6] if tasks is not None else None
        require(task is None or (task.task_id, task.generation) == (task_id, row["generation"]), code)
        status = _status(row, floor, floor_keys, code)
        require(row["cell_status"] == status, code)
        gold = row["gold"]
        if floor is None:
            require(gold is None, code)
        else:
            positives = None if task is None else sum(item.relevance_grade > 0 for item in task.gold_targets)
            require(isinstance(gold, list) and all(item in CLASSES and item != "lookup_refused" for item in gold)
                    and (positives is None or len(gold) == positives), code)
            cells[task_id, arm] = cell_key(row["observed_cell"])
        _names(row["contributors"], 0, code)
        own = row["own"]
        require(type(own) is str and bool(own) and owners.setdefault(task_id, own) == own, code)
        excluded, derived = read_attribution(row["attribution"], code)
        require(_explained(row, status, excluded, derived, baseline=arm in BASELINE_ARMS), code)
        empty = empty and not excluded and not derived
        sets |= {key for key in derived if key[1] == "unattributed"}
        unreachable = sum(item not in REACHABLE for item in gold or ())
        census["baseline_unreachable_gold" if arm in BASELINE_ARMS else "nonbaseline_unreachable_gold"] += unreachable
        census["planned"] += floor is not None
        census["planned_feasible"] += status == "pinned_match"
        census["not_completed"] += status == "not_completed"
        census["unplanned_floor_hits"] += status == "unplanned_floor_hit"
    require(len(set(owners.values())) == len(owners) == len(planned), code)
    claimed = _keys(record["census"], CENSUS_FIELDS, code)
    census["routes"], census["unattributed"] = ROUTES, len(sets)
    census["unplanned_unreachable"] = claimed["unplanned_unreachable"]
    feasible = (census["planned_feasible"] == census["planned"] == expected
                and census["not_completed"] == 0
                and census["unplanned_floor_hits"] == 0 and census["baseline_unreachable_gold"] == 0)
    require(type(census["unplanned_unreachable"]) is int and census["unplanned_unreachable"] >= 0
            and all(type(claimed[name]) is int for name in CENSUS_FIELDS) and claimed == census
            and record["verdict"] == ("feasible" if feasible else "infeasible") and (empty or not feasible), code)
    return CellRecord(digest_bytes(raw), iteration, digests, census, record["verdict"],
                      tuple(record["routes"]), cells)


def exclusion_reasons(raw: bytes, code: str = f"{_CODE}:exclusions") -> tuple[int, Counter[str]]:
    """The exclusions document's iteration count and row count per reason (the reader of record is ``reselect``)."""
    try:
        document = strict_json(raw)
    except SupplementError:
        fail(code)
    row = _keys(document, ("schema", "previous_sha256", "excluded", "incompatible", "iterations"), code)
    iterations = row["iterations"]
    require(row["schema"] == EXCLUSIONS_SCHEMA and raw == canonical_bytes(row, ascii_only=True)
            and type(iterations) is int and 0 <= iterations < MAX_ITERATIONS
            and isinstance(row["excluded"], list) and isinstance(row["incompatible"], list), code)
    reasons: Counter[str] = Counter()
    for item, allowed in [*((item, EXCLUDED_REASONS) for item in row["excluded"]),
                          *((item, INCOMPATIBLE_REASONS) for item in row["incompatible"])]:
        require(isinstance(item, dict) and item.get("reason") in allowed, code)
        reasons[str(item["reason"])] += 1
    return iterations, reasons


def planned_by_index(tasks: Sequence[EvaluationTask], memberships: Mapping[tuple[str, str], str]) -> list[dict[str, str]]:
    """Each catalog task's planned arms and floors, by catalog position."""
    return [{arm: floor for (task_id, arm), floor in memberships.items() if task_id == task.task_id} for task in tasks]


def bind_record(record_raw: bytes, exclusions_raw: bytes, *, allocation_raw: bytes, tasks: Sequence[EvaluationTask],
                memberships: Mapping[tuple[str, str], str], floor_keys: Mapping[bytes, str],
                pins: Mapping[str, str], destinations_sha256: str, custody: Mapping[str, Any]) -> CellRecord:
    """The final record cross-bound to binding v3's documents and custody record v2 (``w2_cell_record:binding``)."""
    record = read_cell_feasibility(record_raw, allocation_raw=allocation_raw,
                                   planned=planned_by_index(tasks, memberships), floor_keys=floor_keys, tasks=tasks)
    iterations, reasons = exclusion_reasons(exclusions_raw)
    section = custody["cell_feasibility"]
    require(record.digests == {
        "selection_sha256": custody["construction"]["selection_sha256"], "catalog_sha256": pins["catalog"],
        "destinations_sha256": destinations_sha256, "exposure_sha256": pins["exposure"],
        "prior_exclusions_sha256": pins["cell_exclusions"], "nonce_sha256": record.digests["nonce_sha256"],
    } and iterations == record.iteration - 1 == section["iterations"] - 1, f"{_CODE}:binding")
    require(record.verdict == "feasible", f"{_CODE}:verdict")
    require(section["census"] == record.census, f"{_CODE}:census")
    by_arm = section["excluded_by_arm"]
    require(all(max(by_arm[arm][reason] for arm in W3_DEFAULT_ARMS) <= reasons[reason]
                <= sum(by_arm[arm][reason] for arm in W3_DEFAULT_ARMS) for reason in REASONS),
            f"{_CODE}:excluded_by_arm")
    return record
