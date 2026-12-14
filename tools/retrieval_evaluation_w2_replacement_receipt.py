"""W2 replacement probe receipts: the tool digest, the writer's bytes and the reader ``ledger`` uses (W2-SUPP-2B,
reconciled with W2-SUPP-1 in W2-SUPP-12; ADR 0242; W2 supplement spec, "Probe", Receipt and What ``ledger``
requires; W2-SUPP-DESIGN3 R7; prompter rulings F3 and, W2-SUPP-3, (b)).

This module is the single owner of the receipt format on both sides: ``probe``
(``retrieval_evaluation_w2_replacement_probe``) writes with ``receipt_bytes`` and reads earlier rounds with
``read_receipt``; ``ledger`` (``retrieval_evaluation_w2_replacement``) reads with ``final_receipts`` and
``check_finals``. Neither defines a copy. It imports no replacement module, so the probe, ``ledger`` and this module
form no import cycle; its vocabularies are literal copies that a unit test binds to their sources.

- **Tool digest.** ``probe_tool_files()`` is, sorted by file name, every ``retrieval_evaluation_w2_replacement*.py``
  module in this module's directory, plus ``retrieval_evaluation_w2_bounded_cli.py`` and
  ``retrieval_supplement_primitives.py``. ``probe_tool_sha256()`` is ``source_set_sha256`` over them. The glob covers
  ``lint``, ``probe`` and ``ledger`` together, so ``probe`` and ``ledger`` must run at one commit.
- **Receipt.** ``cloe-w2-replacement-probe-receipt-v1``, canonical ASCII JSON named
  ``probe-receipt-<set>-<round>.json``, with exactly ``schema``, ``set`` (``A`` or ``B``), ``round`` (1 to 3),
  ``probe_tool_sha256``, ``allocation_sha256``, ``census`` and ``verdict`` (the step 4b record's, ruling F3),
  ``cohort`` (the nine kept commitments, distinct) and ``drafts`` (``{slot, commitment, verdict, routes}`` for slots
  1, 4 and 10 in that order; three distinct commitments outside the cohort; ``verdict`` is the draft's class:
  ``feasible``, ``pinned_mismatch``, ``gold_reachability:<query path>``, ``not_completed`` or
  ``unplanned_floor_hit``). The file name must match ``set`` and ``round``.
- **Route ownership (prompter ruling (b), W2-SUPP-3).** A draft's ``routes`` lists ``{index, arm, planned_floor}`` for
  every step 4b record route whose ``own`` is the draft's commitment, in record order. The reader checks the shape:
  ``index`` an integer 0 to 71, ``arm`` one of ``ARMS`` (a literal copy of the scope's ``W3_DEFAULT_ARMS``),
  ``planned_floor`` a non-empty string or null, indices strictly increasing within a draft and disjoint across drafts.
  Each draft of slot s may own only its slot's routes: every ``index`` lies in ``[6(s - 1), 6s)`` with ``arm =
  ARMS[index - 6(s - 1)]`` (W2-SUPP-4 hardening; ``check_finals`` still requires all six).
  ``check_finals`` requires, for every final draft of slot s, exactly that slot's six planned routes:
  ``index = 6(s - 1) + k`` and ``arm = ARMS[k]`` for k in 0 to 5, and ``planned_floor`` the floor of the slot's
  allocation row (found by its ``slot`` field) whose target cell's ``arm_id`` is that arm, or null.
- **Record binding (F3).** ``census`` has exactly the record's census fields (``cell_record.CENSUS_FIELDS``), each a
  non-negative integer, and ``routes`` is 72. ``verdict`` is ``feasible`` exactly when ``planned_feasible`` equals
  ``planned`` and ``not_completed``, ``unplanned_floor_hits`` and ``baseline_unreachable_gold`` are 0, as step 4b
  decides it once ``planned`` is the allocation's census; otherwise it is ``infeasible``. A ``feasible`` record makes
  every draft ``feasible``. An ``infeasible`` record whose drafts are all ``feasible`` (a round that fails only on
  retained rows) reads, but cannot be final.
- **Reader.** ``read_receipt`` checks one receipt's name, bytes and shape. ``final_receipt`` requires a set's rounds
  to be exactly 1 to n (n at most 3) and returns round n; ``final_receipts`` does so for both sets.
  ``check_finals`` requires both final receipts to have record verdict ``feasible`` and every draft ``feasible``, to
  carry the given drafts by slot, the caller's allocation pin (the allocation bytes must carry it, and the census's
  ``planned`` must be that allocation's census), each draft's six planned routes (above) and ``probe_tool_sha256()``
  read at call time, and one shared cohort: nine retained rows, in slot order. Every reader failure refuses ``w2_replacement:probe_receipt``.

Nothing here reads a directory other than its own, writes or prints.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
import re
from typing import Any

from retrieval_evaluation_w2_bounded_cli import source_set_sha256
import retrieval_evaluation_w2_cell_record as cell_record
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES,
    SupplementError,
    canonical_bytes,
    digest_bytes,
    fail,
    is_digest,
    require,
    strict_json,
)

RECEIPT_SCHEMA = "cloe-w2-replacement-probe-receipt-v1"
RECEIPT_FIELDS: tuple[str, ...] = (
    "schema", "set", "round", "probe_tool_sha256", "allocation_sha256", "census", "verdict", "cohort", "drafts",
)
DRAFT_FIELDS: tuple[str, ...] = ("slot", "commitment", "verdict", "routes")
ROUTE_FIELDS: tuple[str, ...] = ("index", "arm", "planned_floor")
RECEIPT = "w2_replacement:probe_receipt"
MAX_ROUND = 3
# Literal copies, each bound by a unit test: ``probe_inputs.SETS`` and ``REPLACED_SLOTS``, the selection's other
# nine slots, the probe's classes, the query paths without ``not_applicable`` and the scope's ``W3_DEFAULT_ARMS``.
SETS: tuple[str, ...] = ("A", "B")
REPLACED_SLOTS: tuple[int, ...] = (1, 4, 10)
COHORT_SLOTS: tuple[int, ...] = (2, 3, 5, 6, 7, 8, 9, 11, 12)
FEASIBLE = "feasible"
INFEASIBLE = "infeasible"
VERDICTS: tuple[str, ...] = (FEASIBLE, "pinned_mismatch", "not_completed", "unplanned_floor_hit")
GOLD_REACHABILITY = "gold_reachability:"
QUERY_PATHS: tuple[str, ...] = ("graph_handoff", "graph_navigation", "graph_observations", "native_handoff",
                                "native_grep", "projection_literal", "fts_lexical")
ARMS: tuple[str, ...] = (
    "native_tools_baseline", "current_graph_baseline:sqlite", "current_graph_baseline:postgresql",
    "captured_projection_reference:sqlite", "captured_projection_reference:postgresql",
    "postgres_native_fts:postgresql",
)
TOOLS = Path(__file__).resolve().parent
TOOL_GLOB = "retrieval_evaluation_w2_replacement*.py"
SHARED_TOOL_FILES: tuple[str, ...] = ("retrieval_evaluation_w2_bounded_cli.py", "retrieval_supplement_primitives.py")
# Descriptor commitments (``descriptor_commitment``) and selection commitments are bare lowercase 64-hex.
_COMMITMENT = re.compile(r"\A[0-9a-f]{64}\Z")
_NAME = re.compile(r"\Aprobe-receipt-([AB])-([1-9][0-9]?)\.json\Z")


def probe_tool_files(directory: Path = TOOLS) -> tuple[str, ...]:
    """The probe tool source set, sorted by file name."""
    files = [*directory.glob(TOOL_GLOB), *(directory / name for name in SHARED_TOOL_FILES)]
    return tuple(sorted((str(path) for path in files), key=lambda path: Path(path).name))


def probe_tool_sha256(directory: Path = TOOLS) -> str:
    """``source_set_sha256`` over ``probe_tool_files()``."""
    return source_set_sha256(*probe_tool_files(directory))


def receipt_name(label: str, round_number: int) -> str:
    """``probe-receipt-<set>-<round>.json``."""
    return f"probe-receipt-{label}-{round_number}.json"


def is_commitment(value: object) -> bool:
    """A receipt commitment: bare lowercase 64-hex."""
    return type(value) is str and _COMMITMENT.match(value) is not None


def is_verdict(value: object) -> bool:
    """A draft class: one of ``VERDICTS`` or ``gold_reachability:<query path>``."""
    return type(value) is str and (value in VERDICTS or (
        value.startswith(GOLD_REACHABILITY) and value.removeprefix(GOLD_REACHABILITY) in QUERY_PATHS))


def record_feasible(census: Mapping[str, int]) -> bool:
    """Step 4b's feasibility over a census whose ``planned`` is the allocation's (``cell_record``)."""
    return (census["planned_feasible"] == census["planned"] and census["not_completed"] == 0
            and census["unplanned_floor_hits"] == 0 and census["baseline_unreachable_gold"] == 0)


def _routes(value: object) -> bool:
    """A draft's owned routes: exact keys, an in-range index, a known arm, a floor or null, strictly increasing."""
    if not (isinstance(value, list) and all(isinstance(route, dict) and set(route) == set(ROUTE_FIELDS)
                                            for route in value)):
        return False
    indices = [route["index"] for route in value]
    return (all(type(index) is int and 0 <= index < cell_record.ROUTES for index in indices)
            and indices == sorted(set(indices)) and all(route["arm"] in ARMS for route in value)
            and all(route["planned_floor"] is None or (type(route["planned_floor"]) is str and route["planned_floor"])
                    for route in value))


def planned_routes(allocation: Mapping[str, Any], slot: int) -> list[dict[str, Any]]:
    """Slot ``slot``'s six planned routes: index ``6(slot - 1) + k``, arm ``ARMS[k]`` and the floor on that arm."""
    targets = {target["id"]: target["cell"]["arm_id"] for target in allocation["targets"]}
    cases = [case for case in allocation["planned_cases"] if case["slot"] == slot]
    require(len(cases) == 1, RECEIPT)
    floors = {targets[floor]: floor for floor in cases[0]["required_floors"]}
    require(len(floors) == len(cases[0]["required_floors"]), RECEIPT)
    return [{"index": len(ARMS) * (slot - 1) + position, "arm": arm, "planned_floor": floors.get(arm)}
            for position, arm in enumerate(ARMS)]


def _census(value: object) -> bool:
    return (isinstance(value, dict) and set(value) == set(cell_record.CENSUS_FIELDS)
            and all(type(count) is int and count >= 0 for count in value.values())
            and value["routes"] == cell_record.ROUTES)


def read_receipt(name: str, raw: bytes) -> dict[str, Any]:
    """One receipt: its file name, canonical bytes, exact keys, set and round, digests, record, cohort and drafts."""
    match = _NAME.match(name) if type(name) is str else None
    if match is None:
        fail(RECEIPT)
    try:
        document = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
    except SupplementError:
        fail(RECEIPT)
    require(isinstance(document, dict) and set(document) == set(RECEIPT_FIELDS)
            and raw == canonical_bytes(document, ascii_only=True), RECEIPT)
    cohort, drafts, round_number = document["cohort"], document["drafts"], document["round"]
    require(document["schema"] == RECEIPT_SCHEMA and document["set"] in SETS and document["set"] == match.group(1)
            and type(round_number) is int and 1 <= round_number <= MAX_ROUND and round_number == int(match.group(2))
            and is_digest(document["probe_tool_sha256"]) and is_digest(document["allocation_sha256"]), RECEIPT)
    require(isinstance(cohort, list) and len(cohort) == len(COHORT_SLOTS) and all(map(is_commitment, cohort))
            and len(set(cohort)) == len(cohort), RECEIPT)
    require(isinstance(drafts, list) and len(drafts) == len(REPLACED_SLOTS)
            and all(isinstance(row, dict) and set(row) == set(DRAFT_FIELDS) and _routes(row["routes"])
                    for row in drafts), RECEIPT)
    owned = [route["index"] for row in drafts for route in row["routes"]]
    require(len(set(owned)) == len(owned), RECEIPT)
    require(all(type(row["slot"]) is int and all(
        0 <= route["index"] - len(ARMS) * (row["slot"] - 1) < len(ARMS)
        and route["arm"] == ARMS[route["index"] - len(ARMS) * (row["slot"] - 1)] for route in row["routes"])
        for row in drafts), RECEIPT)
    commitments = [row["commitment"] for row in drafts]
    require(all(type(row["slot"]) is int for row in drafts)
            and tuple(row["slot"] for row in drafts) == REPLACED_SLOTS
            and all(is_verdict(row["verdict"]) for row in drafts)
            and all(map(is_commitment, commitments)) and len(set(commitments)) == len(commitments)
            and not set(commitments) & set(cohort), RECEIPT)
    census, verdict = document["census"], document["verdict"]
    require(_census(census) and verdict == (FEASIBLE if record_feasible(census) else INFEASIBLE)
            and (verdict == INFEASIBLE or all(row["verdict"] == FEASIBLE for row in drafts)), RECEIPT)
    return document


def receipt_bytes(*, label: str, round_number: int, allocation_sha256: str, census: Mapping[str, Any], verdict: str,
                  cohort: Sequence[str], rows: Sequence[Mapping[str, Any]]) -> bytes:
    """The writer's receipt over ``classify``'s summary and rows; it must pass ``read_receipt`` before it is written."""
    document = {
        "schema": RECEIPT_SCHEMA, "set": label, "round": round_number, "probe_tool_sha256": probe_tool_sha256(),
        "allocation_sha256": allocation_sha256, "census": dict(census), "verdict": verdict, "cohort": list(cohort),
        "drafts": [{"slot": row["slot"], "commitment": row["commitment"], "verdict": row["class"],
                    "routes": [dict(route) for route in row["routes"]]} for row in rows],
    }
    raw = canonical_bytes(document, ascii_only=True)
    read_receipt(receipt_name(label, round_number), raw)
    return raw


def _final(receipts: Sequence[Mapping[str, Any]], label: str) -> dict[str, Any]:
    rounds = sorted(receipt["round"] for receipt in receipts)
    require(label in SETS and bool(receipts) and all(receipt["set"] == label for receipt in receipts)
            and rounds == list(range(1, len(rounds) + 1)), RECEIPT)
    return dict(next(receipt for receipt in receipts if receipt["round"] == len(rounds)))


def final_receipt(named: Sequence[tuple[str, bytes]], label: str) -> dict[str, Any]:
    """The final receipt of set ``label`` from ``(file name, bytes)`` pairs: rounds exactly 1 to n (n at most 3)."""
    return _final([read_receipt(name, raw) for name, raw in named], label)


def final_receipts(named: Sequence[tuple[str, bytes]]) -> dict[str, dict[str, Any]]:
    """Every receipt read, then each set's final receipt; a set with no receipt refuses."""
    read = [read_receipt(name, raw) for name, raw in named]
    return {label: _final([receipt for receipt in read if receipt["set"] == label], label) for label in SETS}


def check_finals(final_a: Mapping[str, Any], final_b: Mapping[str, Any], *, drafts_a: Sequence[str],
                 drafts_b: Sequence[str], retained: Mapping[str, Mapping[str, Any]], allocation_raw: bytes,
                 expected_allocation_sha256: str) -> None:
    """``ledger``'s checks on both final receipts; ``drafts_*`` are descriptor commitments in slot order.

    ``retained`` maps each retained base commitment to its row; the pins are the caller's, read at call time.
    """
    require(digest_bytes(allocation_raw) == expected_allocation_sha256, RECEIPT)
    try:
        planned = cell_record.allocation_census(allocation_raw, RECEIPT)
        allocation = strict_json(allocation_raw, maximum_bytes=MAX_JSON_BYTES)
        routes = {slot: planned_routes(allocation, slot) for slot in REPLACED_SLOTS}
    except (AttributeError, KeyError, TypeError, ValueError):
        fail(RECEIPT)
    tool = probe_tool_sha256()
    for final, label, drafts in ((final_a, "A", drafts_a), (final_b, "B", drafts_b)):
        require(final["set"] == label and final["verdict"] == FEASIBLE and final["census"]["planned"] == planned
                and all(row["verdict"] == FEASIBLE for row in final["drafts"])
                and [row["commitment"] for row in final["drafts"]] == list(drafts)
                and all(row["routes"] == routes[row["slot"]] for row in final["drafts"])
                and final["allocation_sha256"] == expected_allocation_sha256
                and final["probe_tool_sha256"] == tool, RECEIPT)
    cohort = final_a["cohort"]
    require(cohort == final_b["cohort"] and all(commitment in retained for commitment in cohort)
            and tuple(retained[commitment].get("slot") for commitment in cohort) == COHORT_SLOTS, RECEIPT)
