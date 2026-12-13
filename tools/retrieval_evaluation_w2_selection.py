"""W2 reduce, select and source projection (ADR 0240 decision 6; W2 successor build spec, W2-BUILD-3).

Three steps, each over explicit, digest-bound inputs:

- **Reduce.** Pair ledger v2 (``cloe-w2-matched-pair-ledger-v2``, written by the council intake) becomes the overlap
  receipt ``cloe-w2-matched-overlap-v2``. The pinned pending ledger is read again, and the pair ledger must name its
  digest, protocol, inventory and history and carry exactly its 24 x 36 + 276 pair census; the inventory and history
  must match the pending ledger. Statuses are trusted through the pair ledger's digest, which the CLI prints and the
  custody record pins. Per candidate, the receipt holds the worst ``semantic``, ``exact`` and ``near_source`` status
  over its 36 historical pairs (``unresolved`` > ``overlap`` > ``distinct``); every internal pair keeps its three
  statuses; ``eligible`` is ADR 0239 rule 6 over all candidates.
- **Select.** One candidate per allocation slot 1 to 12, in slot order. An internal pair that is not ``distinct`` on
  all three statuses makes both candidates ineligible before any slot is filled. In each slot the first eligible
  candidate in descriptor order is chosen: lowercase hex descriptor commitment, then canonical ASCII bytes. A slot
  with no eligible candidate holds the cohort as a refusal (``w2_selection:unfilled_slot``), as in the frozen selector.
- **Project.** The selected candidates' source records become inert per-generation trees ``<root>/<generation>/
  <binding>/<path>``; generation 2 overlays generation 1. The receipt carries digests and counts only.

Commitments are carried verbatim, bare or ``sha256:``-prefixed. The CLI writes every output exclusively (files 0600,
directories 0700) and prints one line of commitments, digests and counts; never prompts, plans, gold or source text.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from itertools import combinations
import json
import os
from pathlib import Path, PurePosixPath
import re
from typing import Any

from retrieval_evaluation_w2_bounded_cli import (
    MAX_JSON_BYTES,
    parser,
    read_input,
    run_bounded,
    source_set_sha256,
    write_exclusive,
)
import retrieval_evaluation_w2_council_intake as council_intake
from retrieval_evaluation_w2_council_intake import (
    APPROVED_DISPOSITION_SHA256,
    COUNCIL_FINALS,
    PAIR_LEDGER_SCHEMA,
    PAIR_STATUS_FIELDS,
)
import retrieval_evaluation_w2_source_attestation as source_attestation
from retrieval_evaluation_w2_source_attestation import (
    APPROVED_PENDING_LEDGER_SHA256,
    APPROVED_PROTOCOL_SHA256,
    CALIBRATION,
    CANDIDATES,
    EXPOSED_HELDOUT,
    HISTORICAL_PAIRS,
    INTERNAL_PAIRS,
    PendingLedger,
    descriptor_commitment,
    read_history,
    read_inventory,
    read_pending_ledger,
)
from retrieval_evaluation_w2_source_screen import STATUSES
from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_bytes, fail, is_digest, require, strict_json

# Copy of ``retrieval_evaluation_matched_binding.APPROVED_ALLOCATION_SHA256``, so this module imports no ``src/main``
# module. A unit test binds the two and the in-tree allocation file.
APPROVED_ALLOCATION_SHA256 = "sha256:6e0213b780b232069c763aa06ce6ed24da14af412e3078585f653fabb5e48a93"
ALLOCATION_SCHEMA = "cloe-w2-matched-cohort-design-v1"
INVENTORY_SCHEMA = "cloe-w2-matched-author-candidates-v1"
OVERLAP_SCHEMA = "cloe-w2-matched-overlap-v2"
SELECTION_SCHEMA, SELECTION_V2_SCHEMA = "cloe-w2-matched-selection-v1", "cloe-w2-matched-selection-v2"
PROJECTION_SCHEMA = "cloe-w2-matched-source-projection-receipt-v1"
SLOTS: tuple[int, ...] = tuple(range(1, 13))
PAIR_LEDGER_DIGESTS: tuple[str, ...] = (
    "inventory_sha256", "history_sha256", "pending_ledger_sha256", "protocol_sha256", "council_disposition_sha256",
    "council_pairs_sha256", "source_attestation_sha256",
)
OVERLAP_FIELDS: tuple[str, ...] = ("schema", "pair_ledger_sha256", *PAIR_LEDGER_DIGESTS, "candidate_comparisons",
                                   "internal_comparisons", "eligible")
COMPARISON_FIELDS: tuple[str, ...] = ("calibration_checked", "prior_heldout_checked", *PAIR_STATUS_FIELDS)
SELECTION_FIELDS: tuple[str, ...] = ("schema", "inventory_sha256", "overlap_receipt_sha256", "allocation_sha256",
                                     "verdict", "selected")
ALIASES: tuple[str, ...] = ("core", "companion", "feeds", "mailbox")
GENERATIONS: tuple[int, ...] = (1, 2)
SOURCE_FIELDS: tuple[str, ...] = ("binding", "relative_path", "generation", "format", "role", "content")
SOURCE_ROLES: tuple[str, ...] = ("eligible", "distractor")
MAX_SOURCE_BYTES = 128 * 1024
MAX_PROJECTION_BYTES = 2 * 1024 * 1024
_SAFE_SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
_SEVERITY = {status: rank for rank, status in enumerate(STATUSES)}


def tool_sha256() -> str:
    """The selection tool's source digest over its module set: this module and the council intake's modules."""
    return source_set_sha256(__file__, council_intake.__file__, *source_attestation.TOOL_FILES)


def _worst(statuses: Iterable[str]) -> str:
    return max(statuses, key=_SEVERITY.__getitem__, default="distinct")


def _clear(row: dict[str, Any]) -> bool:
    return all(row[field] == "distinct" for field in PAIR_STATUS_FIELDS)


def _status_row(value: object, code: str, semantic: Sequence[str] = STATUSES) -> dict[str, Any]:
    row = check_keys(value, PAIR_STATUS_FIELDS, code)
    require(row["semantic"] in semantic and row["exact"] in STATUSES and row["near_source"] in STATUSES, code)
    return row


def inventory_rows(raw: bytes) -> dict[str, dict[str, Any]]:
    """Candidate rows by descriptor commitment; the inventory is exactly ``{schema, candidates}`` as in the drafts."""
    inventory = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES), ("schema", "candidates"),
                           "w2_selection:inventory")
    rows = inventory["candidates"]
    require(inventory["schema"] == INVENTORY_SCHEMA and isinstance(rows, list) and len(rows) == CANDIDATES
            and all(isinstance(row, dict) for row in rows), "w2_selection:inventory_shape")
    by_commitment = {descriptor_commitment(row): row for row in rows}
    require(len(by_commitment) == CANDIDATES, "w2_selection:inventory_duplicate")
    return by_commitment


def descriptor_order(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rows in descriptor order: lowercase hex descriptor commitment, then canonical ASCII bytes."""
    return sorted(rows, key=lambda row: (descriptor_commitment(row), canonical_bytes(row, ascii_only=True)))


def eligible_set(candidates: dict[str, dict[str, Any]], internal: dict[str, dict[str, Any]]) -> list[str]:
    """ADR 0239 rule 6 over all candidates: every historical worst status and every internal pair ``distinct``."""
    blocked = {candidate for candidate, row in candidates.items() if not _clear(row)}
    for key, row in internal.items():
        if not _clear(row):
            blocked.update(key.split("/"))
    return sorted(set(candidates) - blocked)


def read_pair_ledger(raw: bytes, ledger: PendingLedger, *, expected_disposition: str) -> dict[str, Any]:
    """Pair ledger v2 bound to the pending ledger: scope digests, the council pin and the exact pair census."""
    document = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES),
                          ("schema", *PAIR_LEDGER_DIGESTS, "historic_pairs", "internal_pairs"),
                          "w2_selection:pair_ledger")
    require(document["schema"] == PAIR_LEDGER_SCHEMA and all(is_digest(document[name]) for name in PAIR_LEDGER_DIGESTS),
            "w2_selection:pair_ledger_shape")
    require(document["pending_ledger_sha256"] == ledger.sha256 and document["protocol_sha256"] == ledger.protocol_sha256
            and document["inventory_sha256"] == ledger.inventory_sha256
            and document["history_sha256"] == ledger.history_sha256, "w2_selection:pair_ledger_scope")
    require(document["council_disposition_sha256"] == expected_disposition, "w2_selection:pair_ledger_disposition")
    historic, internal = document["historic_pairs"], document["internal_pairs"]
    if not (isinstance(historic, dict) and isinstance(internal, dict)):
        fail("w2_selection:pair_ledger_census")
    require(set(historic) == set(ledger.candidates)
            and all(isinstance(rows, dict) and set(rows) == set(ledger.historical) for rows in historic.values())
            and set(internal) == {"/".join(pair) for pair in combinations(ledger.candidates, 2)},
            "w2_selection:pair_ledger_census")
    for rows in historic.values():
        for row in rows.values():
            _status_row(row, "w2_selection:pair_status", COUNCIL_FINALS)
    for row in internal.values():
        _status_row(row, "w2_selection:pair_status", COUNCIL_FINALS)
    return document


def reduce(pending_ledger_raw: bytes, pair_ledger_raw: bytes, inventory_raw: bytes, history_raw: bytes, *,
           expected_pending_ledger: str, expected_protocol: str, expected_disposition: str) -> bytes:
    """The canonical ASCII overlap receipt ``cloe-w2-matched-overlap-v2``."""
    ledger = read_pending_ledger(pending_ledger_raw, expected_sha256=expected_pending_ledger,
                                 expected_protocol_sha256=expected_protocol)
    inventory_rows(inventory_raw)
    read_inventory(inventory_raw, ledger)
    read_history(history_raw, ledger)
    document = read_pair_ledger(pair_ledger_raw, ledger, expected_disposition=expected_disposition)
    candidates = {
        candidate: {"calibration_checked": CALIBRATION, "prior_heldout_checked": EXPOSED_HELDOUT,
                    **{field: _worst(row[field] for row in rows.values()) for field in PAIR_STATUS_FIELDS}}
        for candidate, rows in document["historic_pairs"].items()
    }
    internal = {key: {field: row[field] for field in PAIR_STATUS_FIELDS}
                for key, row in document["internal_pairs"].items()}
    receipt = {
        "schema": OVERLAP_SCHEMA,
        "pair_ledger_sha256": digest_bytes(pair_ledger_raw),
        **{name: document[name] for name in PAIR_LEDGER_DIGESTS},
        "candidate_comparisons": candidates,
        "internal_comparisons": internal,
        "eligible": eligible_set(candidates, internal),
    }
    return canonical_bytes(receipt, ascii_only=True)


def read_allocation(raw: bytes, *, expected_allocation: str) -> tuple[int, ...]:
    """The allocation's slots, which must be exactly 1 to 12 in order."""
    require(digest_bytes(raw) == expected_allocation, "w2_selection:allocation_digest")
    allocation = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
    planned = allocation.get("planned_cases") if isinstance(allocation, dict) else None
    if not (isinstance(allocation, dict) and isinstance(planned, list)
            and all(isinstance(case, dict) for case in planned)):
        fail("w2_selection:allocation_shape")
    slots = tuple(case.get("slot") for case in planned)
    require(allocation.get("schema") == ALLOCATION_SCHEMA and slots == SLOTS
            and all(type(slot) is int for slot in slots), "w2_selection:allocation_slots")
    return SLOTS


def _read_overlap(raw: bytes, expected_overlap: str, commitments: set[str]) -> dict[str, Any]:
    require(digest_bytes(raw) == expected_overlap, "w2_selection:overlap_digest")
    receipt = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES), OVERLAP_FIELDS, "w2_selection:overlap")
    require(receipt["schema"] == OVERLAP_SCHEMA and is_digest(receipt["pair_ledger_sha256"])
            and all(is_digest(receipt[name]) for name in PAIR_LEDGER_DIGESTS), "w2_selection:overlap_shape")
    candidates, internal = receipt["candidate_comparisons"], receipt["internal_comparisons"]
    if not (isinstance(candidates, dict) and isinstance(internal, dict)):
        fail("w2_selection:overlap_census")
    require(set(candidates) == commitments
            and set(internal) == {"/".join(pair) for pair in combinations(sorted(commitments), 2)},
            "w2_selection:overlap_census")
    for row in candidates.values():
        comparison = check_keys(row, COMPARISON_FIELDS, "w2_selection:comparison")
        require(comparison["calibration_checked"] == CALIBRATION and type(comparison["calibration_checked"]) is int
                and comparison["prior_heldout_checked"] == EXPOSED_HELDOUT
                and type(comparison["prior_heldout_checked"]) is int, "w2_selection:comparison")
        _status_row({field: comparison[field] for field in PAIR_STATUS_FIELDS}, "w2_selection:comparison")
    for row in internal.values():
        _status_row(row, "w2_selection:comparison")
    require(receipt["eligible"] == eligible_set(candidates, internal), "w2_selection:eligible_mismatch")
    return receipt


def select(inventory_raw: bytes, overlap_raw: bytes, allocation_raw: bytes, *, expected_overlap: str,
           expected_allocation: str) -> bytes:
    """The canonical ASCII selection ``cloe-w2-matched-selection-v1``; an unfilled slot holds the cohort."""
    rows = inventory_rows(inventory_raw)
    receipt = _read_overlap(overlap_raw, expected_overlap, set(rows))
    require(digest_bytes(inventory_raw) == receipt["inventory_sha256"], "w2_selection:inventory_digest")
    slots = read_allocation(allocation_raw, expected_allocation=expected_allocation)
    require(all(type(row.get("slot")) is int and row["slot"] in slots for row in rows.values()), "w2_selection:slot")
    eligible = set(receipt["eligible"])
    require(len(eligible) >= len(slots), "w2_selection:eligible_census")
    selected: list[str] = []
    for slot in slots:
        choices = [descriptor_commitment(row) for row in descriptor_order(rows.values()) if row["slot"] == slot]
        choices = [commitment for commitment in choices if commitment in eligible]
        require(bool(choices), "w2_selection:unfilled_slot")
        selected.append(choices[0])
    return canonical_bytes({
        "schema": SELECTION_SCHEMA, "inventory_sha256": receipt["inventory_sha256"],
        "overlap_receipt_sha256": expected_overlap, "allocation_sha256": expected_allocation,
        "verdict": "eligible", "selected": selected,
    }, ascii_only=True)


def _source_entry(row: object) -> tuple[str, PurePosixPath, int, bytes]:
    source = check_keys(row, SOURCE_FIELDS, "w2_projection:source_row")
    require(type(source["relative_path"]) is str, "w2_projection:path")
    path = PurePosixPath(source["relative_path"])
    require(not path.is_absolute() and 1 <= len(path.parts) <= 8 and path.as_posix() == source["relative_path"]
            and all(_SAFE_SEGMENT.fullmatch(part) for part in path.parts), "w2_projection:path")
    alias, generation = source["binding"], source["generation"]
    require(alias in ALIASES and type(generation) is int and generation in GENERATIONS
            and type(source["content"]) is str and type(source["format"]) is str
            and source["role"] in SOURCE_ROLES, "w2_projection:classification")
    raw = source["content"].encode("utf-8")
    require(0 < len(raw) <= MAX_SOURCE_BYTES and b"\x00" not in raw, "w2_projection:content")
    return alias, path, generation, raw


def _documents(rows: dict[str, dict[str, Any]], selected: list[Any]) -> dict[tuple[int, str, PurePosixPath], bytes]:
    documents: dict[tuple[int, str, PurePosixPath], bytes] = {}
    for ordinal, commitment in enumerate(selected, start=1):
        require(type(commitment) is str and commitment in rows, "w2_projection:unknown_candidate")
        record = rows[commitment]
        require(type(record.get("slot")) is int and record["slot"] == ordinal
                and isinstance(record.get("source_records"), list) and bool(record["source_records"]),
                "w2_projection:candidate_order")
        for row in record["source_records"]:
            alias, path, generation, raw = _source_entry(row)
            key = generation, alias, path
            require(documents.get(key, raw) == raw, "w2_projection:conflicting_source")
            documents[key] = raw
    require({generation for generation, _, _ in documents} == set(GENERATIONS), "w2_projection:source_census")
    for (generation, alias, path), raw in tuple(documents.items()):
        if generation == 1:
            documents.setdefault((2, alias, path), raw)
    require(sum(map(len, documents.values())) <= MAX_PROJECTION_BYTES, "w2_projection:source_bytes")
    casefolds = {(generation, alias, path.as_posix().casefold()) for generation, alias, path in documents}
    require(len(casefolds) == len(documents), "w2_projection:casefold_collision")
    for generation, alias, path in documents:
        require(all((generation, alias, parent.as_posix().casefold()) not in casefolds for parent in path.parents),
                "w2_projection:parent_collision")
    return documents


def _directories(base: Path, parts: Iterable[str]) -> Path:
    """Create each missing level under ``base`` with mode 0700 (``mkdir(parents=True)`` ignores the mode)."""
    for part in parts:
        base = base / part
        if not base.is_dir():
            base.mkdir(mode=0o700)
    return base


def _selected_documents(inventory_raw: bytes, selection_raw: bytes,
                        expected_selection: str) -> dict[tuple[int, str, PurePosixPath], bytes]:
    require(digest_bytes(selection_raw) == expected_selection, "w2_projection:selection_digest")
    parsed = strict_json(selection_raw, maximum_bytes=MAX_JSON_BYTES)  # v2 (W2-RERUN-3): v1 plus a digest field
    v2 = isinstance(parsed, dict) and parsed.get("schema") == SELECTION_V2_SCHEMA
    selection = check_keys(parsed, (*SELECTION_FIELDS, "cell_exclusions_sha256") if v2 else SELECTION_FIELDS,
                           "w2_projection:selection")
    require((is_digest(selection["cell_exclusions_sha256"]) if v2 else selection["schema"] == SELECTION_SCHEMA)
            and selection["verdict"] == "eligible" and digest_bytes(inventory_raw) == selection["inventory_sha256"]
            and is_digest(selection["overlap_receipt_sha256"]) and is_digest(selection["allocation_sha256"])
            and isinstance(selection["selected"], list) and len(selection["selected"]) == len(SLOTS),
            "w2_projection:selection")
    return _documents(inventory_rows(inventory_raw), selection["selected"])


def _receipt(expected_selection: str, documents: dict[tuple[int, str, PurePosixPath], bytes]) -> bytes:
    hashes = [(generation, alias, path.as_posix(), digest_bytes(raw)) for (generation, alias, path), raw
              in sorted(documents.items(), key=lambda item: (item[0][0], item[0][1], item[0][2].as_posix()))]
    return canonical_bytes({
        "schema": PROJECTION_SCHEMA,
        "selection_sha256": expected_selection,
        "source_commitment_sha256": digest_bytes(canonical_bytes(hashes, ascii_only=True)),
        "generation_counts": {str(generation): sum(row[0] == generation for row in hashes)
                              for generation in GENERATIONS},
        "selected_cases": len(SLOTS),
    }, ascii_only=True)


def projection_receipt(inventory_raw: bytes, selection_raw: bytes, *, expected_selection: str) -> bytes:
    """The projection receipt ``project`` returns for these inputs, computed without writing (W2-BUILD-5 seal)."""
    return _receipt(expected_selection, _selected_documents(inventory_raw, selection_raw, expected_selection))


def project(inventory_raw: bytes, selection_raw: bytes, *, expected_selection: str, target: Path) -> bytes:
    """Write the selected sources under ``target`` and return the canonical ASCII projection receipt."""
    documents = _selected_documents(inventory_raw, selection_raw, expected_selection)
    require(target.is_absolute() and target == target.resolve() and target.parent.is_dir() and not target.exists(),
            "w2_projection:output_root")
    target.mkdir(mode=0o700)
    for generation in GENERATIONS:
        for alias in ALIASES:
            _directories(target, (str(generation), alias))
    for (generation, alias, path), raw in sorted(documents.items(),
                                                 key=lambda item: (item[0][0], item[0][1], item[0][2].as_posix())):
        write_exclusive(_directories(target, (str(generation), alias, *path.parent.parts)) / path.name, raw)
    return _receipt(expected_selection, documents)


OPTIONS: tuple[str, ...] = ("pending-ledger", "pair-ledger", "inventory", "history", "allocation", "overlap-output",
                            "selection-output", "projection-output", "source-root")


def main(argv: Sequence[str] | None = None) -> int:
    """Reduce, select and project from explicit paths; write each output exclusively; print digests and counts."""
    program = "retrieval_evaluation_w2_selection"

    def action() -> dict[str, Any]:
        arguments = parser(program, OPTIONS).parse_args(argv)
        outputs = (arguments.overlap_output, arguments.selection_output, arguments.projection_output,
                   arguments.source_root)
        require(not any(os.path.lexists(path) for path in outputs), "w2_selection:output_exists")
        resolved = [path.resolve() for path in outputs]
        require(all(left != right and left not in right.parents and right not in left.parents
                    for left, right in combinations(resolved, 2)), "w2_selection:output_overlap")
        inventory, pair_ledger = read_input(arguments.inventory), read_input(arguments.pair_ledger)
        overlap = reduce(read_input(arguments.pending_ledger), pair_ledger, inventory, read_input(arguments.history),
                         expected_pending_ledger=APPROVED_PENDING_LEDGER_SHA256,
                         expected_protocol=APPROVED_PROTOCOL_SHA256,
                         expected_disposition=APPROVED_DISPOSITION_SHA256)
        write_exclusive(arguments.overlap_output, overlap)
        allocation = read_input(arguments.allocation)
        selection = select(inventory, overlap, allocation, expected_overlap=digest_bytes(overlap),
                           expected_allocation=APPROVED_ALLOCATION_SHA256)
        write_exclusive(arguments.selection_output, selection)
        projection = project(inventory, selection, expected_selection=digest_bytes(selection),
                             target=arguments.source_root)
        write_exclusive(arguments.projection_output, projection)
        receipt = json.loads(projection)
        return {
            "allocation_sha256": digest_bytes(allocation),
            "eligible": len(json.loads(overlap)["eligible"]),
            "generation_counts": receipt["generation_counts"],
            "historical_pairs": HISTORICAL_PAIRS,
            "internal_pairs": INTERNAL_PAIRS,
            "overlap_receipt_sha256": digest_bytes(overlap),
            "pair_ledger_sha256": digest_bytes(pair_ledger),
            "selected": len(json.loads(selection)["selected"]),
            "selection_sha256": digest_bytes(selection),
            "source_commitment_sha256": receipt["source_commitment_sha256"],
            "source_projection_sha256": digest_bytes(projection),
            "tool_sha256": tool_sha256(),
        }

    return run_bounded(program, action)


if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
