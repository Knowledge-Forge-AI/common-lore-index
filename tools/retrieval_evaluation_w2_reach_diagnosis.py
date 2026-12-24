"""W2 custodian reach diagnosis: the read-only ``diagnose`` subcommand (W2-RERUN-6; ADR 0241 decision 4).

``diagnose`` runs at RD, on iteration 1 of attempt 2 after ``witness``. For each named catalog task, each arm of
``W3_DEFAULT_ARMS`` and each positive gold it reports the route's ``reach_route`` class, the ``query_path`` passed to
it and ``locations_at_path``, and on the graph arms a separate ``file_node`` field. The custodian can then tell apart,
for every graph arm route, an *absent* gold (``path_absent`` or ``path_no_overlap``), a *present but not returnable*
one (``not_returnable``, with ``query_path`` saying whether the arm has no path for the route) and a *returnable
match* (``match_*``).

**``file_node``.** ``node_locations`` on ``graph_file_key`` of the gold, with ``evidence_role="all"`` and
``limit=100`` against the live publication pin, through the witness's own read (``view_probes._node_locations``).
Only locations whose identity (``view_probes.location_identity``) is the gold's binding and path count. The first
value that applies wins: ``null_lines`` (a location with null lines), ``covering_span`` (lines containing the gold
span, the witness's ruling (a) containment), ``refused`` (the result has more pages and neither was found),
``other_lines`` (a location at the gold with other lines), ``absent`` (no location at the gold, or
``node_not_found``). Any other non-``ok`` status, malformed result, unknown binding, store failure or destination
change around the read is ``refused``.

**Report.** ``cloe-w2-reach-diagnosis-v1``, canonical ASCII JSON private to the custodian: the selection, catalog,
projection-receipt and destinations digests, then one row per (task, arm, positive gold) in catalog task, arm and
gold order. A gold is named by ``gold_index``, its position among the task's positive golds in catalog order; no row
holds a gold path, question, query or plan text.

**Order.** Before any live read the step requires exactly the ``select``, ``setup`` and ``witness`` approvals (the
existing ``w2_approval:*`` codes), checks every consumed document against them, requires the projection receipt to be
the one the approved setup record names, and requires the selection, projection-receipt and catalog digests to equal
attempt 1's retained digests (``w2_diagnose:cohort``) and every ``--task`` to name a distinct catalog task
(``w2_diagnose:task``). The witness approval is checked for presence and shape only, because no witness document is
consumed. A ``query_path`` refusal refuses the step with its own code. The step never seals, admits, ranks or writes
anything but its mode-0600 report, and prints one line: ``reach_diagnosis_sha256`` and a count per class.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from common_lore_index.retrieval.query_contracts import EvaluationLocator
import retrieval_evaluation_matched_binding as binding
from retrieval_evaluation_mixed_policy import MIXED_V1_ALIAS_BY_BINDING_ID
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_bounded_cli import read_input, write_exclusive
from retrieval_evaluation_w2_cohort_rows import GRAPH_ARMS
from retrieval_evaluation_w2_cohort_tasks import graph_file_key
from retrieval_evaluation_w2_custody_approvals import approved_bytes, approved_value, read_approval
from retrieval_evaluation_w2_custody_build import approved_setup, field_of
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_query_paths as query_paths
from retrieval_evaluation_w2_rank_routes import export_store_password
import retrieval_evaluation_w2_reachability as reachability
from retrieval_evaluation_w2_reachability import CLASSES
import retrieval_evaluation_w2_route_reach as route_reach
import retrieval_evaluation_w2_seal_inputs as seal_inputs
from retrieval_evaluation_w2_setup import SetupResult, open_setup, read_setup_record
from retrieval_evaluation_w2_view_probes import _node_locations, location_identity
from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_bytes, require

SCHEMA = "cloe-w2-reach-diagnosis-v1"
COHORT = "w2_diagnose:cohort"
TASK = "w2_diagnose:task"
PREREQUISITES: tuple[str, ...] = ("select", "setup", "witness")
FILE_NODE_VALUES: tuple[str, ...] = ("covering_span", "null_lines", "other_lines", "absent", "refused")
COHORT_FIELDS: tuple[str, ...] = ("selection_sha256", "projection_receipt_sha256", "catalog_sha256")
ROW_FIELDS: tuple[str, ...] = ("task_id", "arm", "gold_index", "class", "query_path", "locations_at_path")
REPORT_FIELDS: tuple[str, ...] = ("schema", "selection_sha256", "catalog_sha256", "projection_receipt_sha256",
                                  "destinations_sha256", "rows")
INPUTS: tuple[str, ...] = ("destinations", "setup-record", "catalog", "selection", "projection")
ATTEMPT_TEXTS: tuple[str, ...] = ("attempt-selection-sha256", "attempt-projection-receipt-sha256",
                                   "attempt-catalog-sha256")


def file_node_class(result: object, gold: EvaluationLocator) -> str:
    """The ``file_node`` value of one ``node_locations`` result for the gold's file key (first that applies)."""
    if not isinstance(result, Mapping):
        return "refused"
    if result.get("status") == "unavailable" and result.get("reason") == "node_not_found":
        return "absent"
    locations = result.get("locations")
    if result.get("status") != "ok" or not isinstance(locations, list) or type(result.get("has_more")) is not bool:
        return "refused"
    kinds: set[str] = set()
    for location in locations:
        if location_identity(location) != (gold.binding_id, gold.source_relative_path):
            continue
        low, high = location.get("start_line"), location.get("end_line")
        if low is None and high is None:
            kinds.add("null_lines")
        elif (type(low) is int and type(high) is int and gold.start_line is not None
              and low <= gold.start_line and high >= (gold.end_line if gold.end_line is not None else gold.start_line)):
            kinds.add("covering_span")
        else:
            kinds.add("other_lines")
    for kind in ("null_lines", "covering_span"):
        if kind in kinds:
            return kind
    if result["has_more"]:
        return "refused"
    return "other_lines" if kinds else "absent"


def file_node(setup: SetupResult, arm: str, generation: int, gold: EvaluationLocator) -> str:
    """The witness's pinned file-node read for one graph route and gold; any failure is ``refused``."""
    expected = setup.destinations.get((arm, generation))
    alias = MIXED_V1_ALIAS_BY_BINDING_ID.get(gold.binding_id)
    if alias is None or expected is None:
        return "refused"
    try:
        before = reachability._live(setup, arm, generation)[0]
        result = _node_locations(setup, arm, generation, graph_file_key(alias, gold.source_relative_path))
        after = reachability._live(setup, arm, generation)[0]
    except Exception:
        # A store, pin or key failure is a bounded diagnosis value, never a step refusal.
        return "refused"
    if before != expected or after != expected:
        return "refused"
    return file_node_class(result, gold)


def named_tasks(tasks: Sequence[EvaluationTask], named: Sequence[str]) -> tuple[EvaluationTask, ...]:
    """The named catalog tasks in catalog order; ``named`` must be non-empty, distinct and catalog task IDs."""
    known = {task.task_id for task in tasks}
    require(type(named) in (list, tuple) and bool(named) and len(set(named)) == len(named)
            and all(type(name) is str and name in known for name in named), TASK)
    return tuple(task for task in tasks if task.task_id in set(named))


def diagnose(setup: SetupResult, tasks: Sequence[EvaluationTask], named: Sequence[str]) -> list[dict[str, Any]]:
    """One row per named task, arm and positive gold; locator reads and the graph file-node read only."""
    rows: list[dict[str, Any]] = []
    for task in named_tasks(tasks, named):
        golds = reachability.gold_locator_set(task)
        if not golds.golds:
            continue
        for arm in W3_DEFAULT_ARMS:
            path = query_paths.query_path(setup, query_paths.route_descriptor(task, arm))
            found = route_reach.reach_route(setup, arm, path, golds)
            require(len(found) == len(golds.golds), reachability.INPUT)
            for index, (gold, reach) in enumerate(zip(golds.golds, found, strict=True)):
                row: dict[str, Any] = {"task_id": task.task_id, "arm": arm, "gold_index": index,
                                       "class": reach.reach_class, "query_path": path,
                                       "locations_at_path": reach.locations_at_path}
                if arm in GRAPH_ARMS:
                    row["file_node"] = file_node(setup, arm, task.generation, gold)
                rows.append(row)
    return rows


def check_cohort(actual: Mapping[str, object], attempt: Mapping[str, object]) -> None:
    """Iteration 1's selection, projection-receipt and catalog digests must equal attempt 1's."""
    require(all(actual.get(field) == attempt.get(field) for field in COHORT_FIELDS), COHORT)


def report_bytes(digests: Mapping[str, str], rows: Sequence[Mapping[str, Any]]) -> bytes:
    """``cloe-w2-reach-diagnosis-v1`` as canonical ASCII JSON."""
    return canonical_bytes({"schema": SCHEMA, **{field: digests[field] for field in REPORT_FIELDS[1:-1]},
                            "rows": [dict(row) for row in rows]}, ascii_only=True)


def class_counts(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    return {name: sum(row["class"] == name for row in rows) for name in CLASSES}


def require_approvals(paths: Sequence[Any]) -> dict[str, dict[str, str]]:
    """Exactly one ``select``, ``setup`` and ``witness`` approval, with ``require_approvals``' codes."""
    found: dict[str, dict[str, str]] = {}
    for path in paths:
        try:
            raw = read_input(path)
        except (OSError, SupplementError):
            raise SupplementError("w2_approval:encoding") from None
        name, approved = read_approval(raw)
        require(name in PREREQUISITES and name not in found, "w2_approval:unexpected")
        found[name] = approved
    require(set(found) == set(PREREQUISITES), "w2_approval:missing")
    return found


def diagnose_step(argv: Sequence[str]) -> dict[str, Any]:
    """RD: the reach diagnosis report for the named tasks; prints its digest and class counts only."""
    arguments = custody_io.step_parser(paths=(*INPUTS, "work-root", "psql", "report-output"), texts=ATTEMPT_TEXTS,
                                       many_texts=("task",)).parse_args(list(argv))
    custody_io.outputs_absent([arguments.report_output])
    approvals = require_approvals(arguments.approval)
    work_root = custody_io.plain_root(arguments.work_root)
    psql = custody_io.executable(arguments.psql, "w2_custody:psql")
    documents = {name: read_input(getattr(arguments, name.replace("-", "_"))) for name in INPUTS}
    destinations = approved_setup(approvals, setup_record_raw=documents["setup-record"],
                                  destinations_raw=documents["destinations"])
    selection_raw = approved_bytes(approvals, "select", "selection_sha256", documents["selection"])
    catalog_raw = approved_bytes(approvals, "select", "catalog_sha256", documents["catalog"])
    projection_raw = documents["projection"]
    approved_value(approvals, "select", "selection_sha256", field_of(projection_raw, "selection_sha256"))
    require(digest_bytes(projection_raw) == read_setup_record(documents["setup-record"])["source_projection_sha256"],
            "w2_approval:digests")
    digests = {"selection_sha256": digest_bytes(selection_raw), "catalog_sha256": digest_bytes(catalog_raw),
               "projection_receipt_sha256": digest_bytes(projection_raw),
               "destinations_sha256": seal_inputs.destinations_sha256(destinations)}
    check_cohort(digests, {field: getattr(arguments, f"attempt_{field}") for field in COHORT_FIELDS})
    tasks = binding._tasks(catalog_raw)
    named_tasks(tasks, arguments.task)
    reopened = open_setup(work_root=work_root, psql_command=psql, destinations_raw=documents["destinations"],
                          setup_record_raw=documents["setup-record"])
    export_store_password(reopened)
    rows = diagnose(reopened, tasks, arguments.task)
    report = report_bytes(digests, rows)
    write_exclusive(arguments.report_output, report)
    return {"reach_diagnosis_sha256": digest_bytes(report), "classes": class_counts(rows)}


STEPS: Mapping[str, Callable[[Sequence[str]], dict[str, Any]]] = {"diagnose": diagnose_step}
