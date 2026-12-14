"""W2 supplement probe receipts: the tool digest and the reader ``ledger`` consumes (W2-SUPP-1; ADR 0242; W2
supplement spec, "Probe", Receipt and What ``ledger`` requires).

**Tool digest.** ``probe_tool_files()`` is every ``retrieval_evaluation_w2_replacement*.py`` module in this module's
directory, plus ``retrieval_evaluation_w2_bounded_cli.py`` and ``retrieval_supplement_primitives.py``, sorted by file
name; ``probe_tool_sha256()`` is ``source_set_sha256`` over them. The set covers ``lint``, ``probe`` and ``ledger``
together, so ``probe`` and ``ledger`` must run at the same commit. W2-SUPP-2's receipt writer imports these two
functions from this module and defines no copy.

**Receipt.** ``cloe-w2-replacement-probe-receipt-v1`` is canonical ASCII JSON named ``probe-receipt-<set>-<round>.json``
with exactly the keys ``schema``, ``set`` (``A`` or ``B``), ``round`` (1 to 3), ``probe_tool_sha256``,
``allocation_sha256``, ``cohort`` (nine commitments) and ``drafts`` (``{slot, commitment, verdict}`` for slots 1, 4
and 10 in that order). Every receipt must have this shape, a file name that matches its ``set`` and ``round``, and
verdicts from the probe's vocabulary: ``feasible``, ``pinned_mismatch``, ``gold_reachability:<query path>``,
``not_completed`` or ``unplanned_floor_hit``.

**What ``ledger`` requires.** Each set's rounds are exactly 1 to n for some n from 1 to 3; the round-n receipt is the
final one. On the final receipt every verdict is ``feasible``, the commitments by slot are the given drafts'
descriptor commitments, ``allocation_sha256`` is the caller's pin and ``probe_tool_sha256`` is
``probe_tool_sha256()`` at the running commit. The two final receipts carry the same cohort: nine distinct
commitments, each a retained base row, in slot order. Every failure refuses ``w2_replacement:probe_receipt``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
import re
from typing import Any

import retrieval_evaluation_w2_bounded_cli as bounded_cli
from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES, source_set_sha256
from retrieval_evaluation_w2_source_attestation import descriptor_commitment, is_commitment
import retrieval_supplement_primitives as primitives
from retrieval_supplement_primitives import SupplementError, canonical_bytes, check_keys, fail, is_digest, require, strict_json

RECEIPT_SCHEMA = "cloe-w2-replacement-probe-receipt-v1"
RECEIPT_FIELDS: tuple[str, ...] = ("schema", "set", "round", "probe_tool_sha256", "allocation_sha256", "cohort",
                                   "drafts")
DRAFT_FIELDS: tuple[str, ...] = ("slot", "commitment", "verdict")
RECEIPT = "w2_replacement:probe_receipt"
SETS: tuple[str, ...] = ("A", "B")
SLOTS: tuple[int, ...] = (1, 4, 10)
COHORT_SLOTS: tuple[int, ...] = (2, 3, 5, 6, 7, 8, 9, 11, 12)
MAX_ROUNDS = 3
FEASIBLE = "feasible"
VERDICTS: tuple[str, ...] = (FEASIBLE, "pinned_mismatch", "not_completed", "unplanned_floor_hit")
# The probe's query paths (``retrieval_evaluation_w2_query_paths.QUERY_PATHS`` without ``not_applicable``); a unit
# test binds the copy, so this reader imports no setup or adapter module.
QUERY_PATHS: tuple[str, ...] = ("graph_handoff", "graph_navigation", "graph_observations", "native_handoff",
                                "native_grep", "projection_literal", "fts_lexical")
GOLD_REACHABILITY = "gold_reachability:"
_NAME = re.compile(r"\Aprobe-receipt-([AB])-([1-9][0-9]?)\.json\Z")


def probe_tool_files() -> tuple[str, ...]:
    """The probe, lint and ledger module set, sorted by file name."""
    here = Path(__file__).resolve().parent
    files = [*here.glob("retrieval_evaluation_w2_replacement*.py"), Path(bounded_cli.__file__).resolve(),
             Path(primitives.__file__).resolve()]
    return tuple(str(path) for path in sorted(files, key=lambda path: path.name))


def probe_tool_sha256() -> str:
    """The recorded probe tool digest: ``source_set_sha256`` over ``probe_tool_files()``."""
    return source_set_sha256(*probe_tool_files())


def is_verdict(value: object) -> bool:
    """A probe verdict: one of ``VERDICTS`` or ``gold_reachability:<query path>``."""
    return type(value) is str and (value in VERDICTS or (
        value.startswith(GOLD_REACHABILITY) and value.removeprefix(GOLD_REACHABILITY) in QUERY_PATHS))


def read_receipt(name: str, raw: bytes) -> dict[str, Any]:
    """One receipt: file name, canonical bytes, keys, types and vocabularies."""
    match = _NAME.match(name) if type(name) is str else None
    if match is None:
        fail(RECEIPT)
    try:
        document = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES), RECEIPT_FIELDS, RECEIPT)
    except SupplementError:
        fail(RECEIPT)
    require(canonical_bytes(document, ascii_only=True) == raw, RECEIPT)
    require(document["schema"] == RECEIPT_SCHEMA and document["set"] == match.group(1)
            and type(document["round"]) is int and document["round"] == int(match.group(2))
            and 1 <= document["round"] <= MAX_ROUNDS, RECEIPT)
    require(is_digest(document["probe_tool_sha256"]) and is_digest(document["allocation_sha256"]), RECEIPT)
    cohort, drafts = document["cohort"], document["drafts"]
    require(isinstance(cohort, list) and len(cohort) == len(COHORT_SLOTS) and all(map(is_commitment, cohort))
            and len(set(cohort)) == len(cohort), RECEIPT)
    require(isinstance(drafts, list) and len(drafts) == len(SLOTS), RECEIPT)
    for slot, value in zip(SLOTS, drafts, strict=True):
        try:
            draft = check_keys(value, DRAFT_FIELDS, RECEIPT)
        except SupplementError:
            fail(RECEIPT)
        require(type(draft["slot"]) is int and draft["slot"] == slot and is_commitment(draft["commitment"])
                and is_verdict(draft["verdict"]), RECEIPT)
    return document


def _finals(named: Sequence[tuple[str, bytes]]) -> dict[str, dict[str, Any]]:
    """Every receipt read; per set, rounds exactly 1 to n (n at most 3); the round-n receipt of each set."""
    rounds: dict[str, dict[int, dict[str, Any]]] = {name: {} for name in SETS}
    for file_name, raw in named:
        receipt = read_receipt(file_name, raw)
        require(receipt["round"] not in rounds[receipt["set"]], RECEIPT)
        rounds[receipt["set"]][receipt["round"]] = receipt
    for name in SETS:
        require(bool(rounds[name]) and sorted(rounds[name]) == list(range(1, len(rounds[name]) + 1)), RECEIPT)
    return {name: rounds[name][len(rounds[name])] for name in SETS}


def read_probe_receipts(named: Sequence[tuple[str, bytes]], *, drafts_by_set: Mapping[str, Sequence[Any]],
                        retained: Mapping[str, Mapping[str, Any]],
                        expected_allocation_sha256: str) -> dict[str, dict[str, Any]]:
    """The two final receipts, after every check ``ledger`` requires; ``drafts_by_set`` rows are in slot order."""
    finals = _finals(named)
    tool = probe_tool_sha256()
    for name in SETS:
        receipt = finals[name]
        commitments = [descriptor_commitment(row) for row in drafts_by_set[name]]
        require(all(draft["verdict"] == FEASIBLE for draft in receipt["drafts"])
                and [draft["commitment"] for draft in receipt["drafts"]] == commitments
                and receipt["allocation_sha256"] == expected_allocation_sha256
                and receipt["probe_tool_sha256"] == tool, RECEIPT)
    cohort = finals["A"]["cohort"]
    require(finals["B"]["cohort"] == cohort and all(commitment in retained for commitment in cohort)
            and tuple(retained[commitment].get("slot") for commitment in cohort) == COHORT_SLOTS, RECEIPT)
    return finals
