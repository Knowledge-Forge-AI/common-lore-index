"""W2 selection v2 and the cell exclusions reader (W2-RERUN-3; ADR 0241 decision 2; W2 rerun spec, "Selection v2").

**Exclusions.** ``cloe-w2-matched-cell-exclusions-v1`` is canonical ASCII JSON with exactly ``schema``,
``previous_sha256``, ``excluded``, ``incompatible`` and ``iterations``. ``parse_exclusions`` reads it with one
caller-chosen refusal code (``w2_cell_exclusions:shape`` for the feasibility step, ``w2_selection:exclusions`` here):

- ``iterations`` is 0 to 4, and ``previous_sha256`` is null exactly when it is 0;
- ``excluded`` rows are ``{commitment, reason, iteration}``, strictly sorted by ``(commitment, reason)``;
- ``incompatible`` rows are ``{members, reason, iteration}``, strictly sorted by ``(members, reason)``; ``members``
  is a strictly sorted list of two or more commitments, exactly two for ``native_surface``;
- every row's iteration is 1 to ``iterations``, and every iteration 1 to ``iterations`` has at least one row (each
  infeasible iteration adds one, or it refuses ``no_progress``). At ``iterations`` 0 the document is therefore exactly
  ``EMPTY_EXCLUSIONS``.

The writer, attribution and stickiness are ``retrieval_evaluation_w2_cell_feasibility``'s. The reader lives here so
that selection v2 does not import the live probe stack.

**Selection v2.** ``select_v2`` with no exclusions document, or with the canonical empty one, returns exactly the
bytes of ``selection.select`` (``cloe-w2-matched-selection-v1``). Otherwise the document's digest must equal the
approved digest and every named commitment must be an inventory candidate (``w2_selection:exclusions``). Eligibility
is the overlap receipt's ``eligible`` set minus ``excluded`` and needs at least 12 candidates
(``w2_selection:eligible_census``). Slots are filled in slot order; in each slot the first candidate of that slot in
descriptor order is chosen that is eligible and completes no ``incompatible`` set with the candidates already chosen
(``w2_selection:unfilled_slot`` when none is). The output ``cloe-w2-matched-selection-v2`` is v1's fields plus
``cell_exclusions_sha256``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_source_attestation import descriptor_commitment
from retrieval_supplement_primitives import (
    SupplementError, canonical_bytes, digest_bytes, fail, is_digest, require, strict_json,
)

EXCLUSIONS_SCHEMA = "cloe-w2-matched-cell-exclusions-v1"
EXCLUSION_FIELDS: tuple[str, ...] = ("schema", "previous_sha256", "excluded", "incompatible", "iterations")
EXCLUDED_FIELDS: tuple[str, ...] = ("commitment", "reason", "iteration")
INCOMPATIBLE_FIELDS: tuple[str, ...] = ("members", "reason", "iteration")
EXCLUDED_REASONS: tuple[str, ...] = ("pinned_mismatch", "not_completed", "unplanned_floor_hit", "gold_reachability")
INCOMPATIBLE_REASONS: tuple[str, ...] = ("native_surface", "unattributed")
MAX_ITERATIONS = 4
EMPTY_EXCLUSIONS = (b'{"excluded":[],"incompatible":[],"iterations":0,"previous_sha256":null,'
                    b'"schema":"cloe-w2-matched-cell-exclusions-v1"}')
_EXCLUSIONS = "w2_selection:exclusions"

Excluded = tuple[str, str, int]
Incompatible = tuple[tuple[str, ...], str, int]


@dataclass(frozen=True)
class CellExclusions:
    """A parsed exclusions document: its digest, chain digest, rows and iteration count."""

    sha256: str
    previous_sha256: str | None
    excluded: tuple[Excluded, ...]
    incompatible: tuple[Incompatible, ...]
    iterations: int

    def excluded_commitments(self) -> frozenset[str]:
        return frozenset(commitment for commitment, _, _ in self.excluded)

    def incompatible_sets(self) -> tuple[frozenset[str], ...]:
        return tuple(frozenset(members) for members, _, _ in self.incompatible)


def _row(value: object, keys: tuple[str, ...], code: str) -> dict[str, Any]:
    if not (isinstance(value, dict) and set(value) == set(keys)):
        fail(code)
    return value


def _iteration(value: object, iterations: int, code: str) -> int:
    if not (type(value) is int and 1 <= value <= iterations):
        fail(code)
    return value


def _commitment(value: object, code: str) -> str:
    if not (type(value) is str and value):
        fail(code)
    return value


def _excluded(value: object, iterations: int, code: str) -> Excluded:
    row = _row(value, EXCLUDED_FIELDS, code)
    require(row["reason"] in EXCLUDED_REASONS, code)
    return _commitment(row["commitment"], code), str(row["reason"]), _iteration(row["iteration"], iterations, code)


def _incompatible(value: object, iterations: int, code: str) -> Incompatible:
    row = _row(value, INCOMPATIBLE_FIELDS, code)
    members, reason = row["members"], row["reason"]
    if not isinstance(members, list):
        fail(code)
    names = tuple(_commitment(member, code) for member in members)
    require(reason in INCOMPATIBLE_REASONS and len(names) >= 2 and list(names) == sorted(set(names))
            and (reason != "native_surface" or len(names) == 2), code)
    return names, str(reason), _iteration(row["iteration"], iterations, code)


def parse_exclusions(raw: bytes, code: str = "w2_cell_exclusions:shape") -> CellExclusions:
    """The exclusions document, or a refusal with ``code`` when it is not canonical, well formed and consistent."""
    try:
        document = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
    except SupplementError:
        fail(code)
    if not (isinstance(document, dict) and set(document) == set(EXCLUSION_FIELDS)):
        fail(code)
    iterations, previous = document["iterations"], document["previous_sha256"]
    if not (type(iterations) is int and 0 <= iterations <= MAX_ITERATIONS):
        fail(code)
    require(document["schema"] == EXCLUSIONS_SCHEMA and canonical_bytes(document, ascii_only=True) == raw
            and (previous is None if iterations == 0 else is_digest(previous))
            and isinstance(document["excluded"], list) and isinstance(document["incompatible"], list), code)
    excluded = tuple(_excluded(row, iterations, code) for row in document["excluded"])
    incompatible = tuple(_incompatible(row, iterations, code) for row in document["incompatible"])
    excluded_keys = [(commitment, reason) for commitment, reason, _ in excluded]
    incompatible_keys = [(members, reason) for members, reason, _ in incompatible]
    require(excluded_keys == sorted(set(excluded_keys)) and incompatible_keys == sorted(set(incompatible_keys)), code)
    seen = {row[2] for row in excluded} | {row[2] for row in incompatible}
    require(seen == set(range(1, iterations + 1)), code)
    return CellExclusions(digest_bytes(raw), previous, excluded, incompatible, iterations)


def _completes_set(candidate: str, chosen: set[str], sets: tuple[frozenset[str], ...]) -> bool:
    return any(candidate in members and members - {candidate} <= chosen for members in sets)


def select_v2(inventory_raw: bytes, overlap_raw: bytes, allocation_raw: bytes, *, expected_overlap: str,
              expected_allocation: str, exclusions_raw: bytes | None = None,
              expected_exclusions: str | None = None) -> bytes:
    """Selection v1 bytes for no or empty exclusions; otherwise ``cloe-w2-matched-selection-v2``."""
    if exclusions_raw is None:
        require(expected_exclusions is None, _EXCLUSIONS)
        exclusions = None
    else:
        require(type(exclusions_raw) is bytes and digest_bytes(exclusions_raw) == expected_exclusions, _EXCLUSIONS)
        exclusions = parse_exclusions(exclusions_raw, _EXCLUSIONS)
    if exclusions is None or exclusions.iterations == 0:
        return selection.select(inventory_raw, overlap_raw, allocation_raw, expected_overlap=expected_overlap,
                                expected_allocation=expected_allocation)
    rows = selection.inventory_rows(inventory_raw)
    receipt = selection._read_overlap(overlap_raw, expected_overlap, set(rows))
    require(digest_bytes(inventory_raw) == receipt["inventory_sha256"], "w2_selection:inventory_digest")
    slots = selection.read_allocation(allocation_raw, expected_allocation=expected_allocation)
    require(all(type(row.get("slot")) is int and row["slot"] in slots for row in rows.values()), "w2_selection:slot")
    named = exclusions.excluded_commitments().union(*exclusions.incompatible_sets())
    require(named <= set(rows), _EXCLUSIONS)
    eligible = set(receipt["eligible"]) - exclusions.excluded_commitments()
    require(len(eligible) >= len(slots), "w2_selection:eligible_census")
    sets = exclusions.incompatible_sets()
    selected: list[str] = []
    for slot in slots:
        choices = [descriptor_commitment(row) for row in selection.descriptor_order(rows.values())
                   if row["slot"] == slot]
        choices = [commitment for commitment in choices
                   if commitment in eligible and not _completes_set(commitment, set(selected), sets)]
        require(bool(choices), "w2_selection:unfilled_slot")
        selected.append(choices[0])
    return canonical_bytes({
        "schema": selection.SELECTION_V2_SCHEMA, "inventory_sha256": receipt["inventory_sha256"],
        "overlap_receipt_sha256": expected_overlap, "allocation_sha256": expected_allocation,
        "verdict": "eligible", "selected": selected, "cell_exclusions_sha256": exclusions.sha256,
    }, ascii_only=True)
