"""W2 replacement probe inputs: the draft set, allocation v2, the probe cohort and the draft classes (W2-SUPP-2).

The W2 supplement spec ("Probe"; ADR 0242, amended by ADR 0243) runs ``probe`` once per draft set at run-order S2.
This module holds the probe's checks that read no live state; ``retrieval_evaluation_w2_replacement_probe`` runs the
custody chain and the teardown. Nothing here writes or prints.

- **Draft set.** ``cloe-w2-replacement-draft-set-v1`` is ``{schema, set, drafts}``: ``set`` is ``A`` or ``B`` and
  ``drafts`` is exactly three inventory rows in slot order 1, 4 and 10. It is the only draft-set format: ``probe``,
  ``lint`` and ``ledger`` all read it here (prompter ruling (d), W2-SUPP-3). ``draft_set_rows`` is the lenient reader
  ``lint`` uses, so a row that fails the row contract is still reported per draft: exact keys, the schema, the set
  label and three objects whose integer ``slot`` fields are 1, 4 and 10 in order. ``read_draft_set`` adds the confirmed
  row contract (``cohort_rows.read_row``) and requires the three descriptor commitments to be distinct
  (``w2_replacement:drafts``; a key-set mismatch carries ``check_keys``' ``:{object_required,unknown_fields,
  missing_fields}`` suffix, as does ``w2_replacement:base_selection``).
- **Allocation.** The allocation must be the bound allocation v2: its digest must equal the binding's pin and the
  selection's pin, both read at call time (``matched_binding.APPROVED_ALLOCATION_SHA256`` and
  ``selection.APPROVED_ALLOCATION_SHA256``; this module keeps no copy of either). Its planned census is
  ``cell_record.allocation_census`` of the same bytes (46 under v2; this module fixes no census). The plans are found
  by their ``slot`` field, exactly one each. Slot 1 must be ``cross_source_shell_nix_investigation``,
  ``body_literal``, generation 1, with exactly the four ``-01`` floors and so no graph floor. Slot 10 must be
  ``absent_ambiguous_changed_deleted_stale``, ``metadata_substring``, generation 2, with exactly ``NATIVE-05`` and
  graph-04 on both backends, so its projection and FTS routes are unplanned. Any other allocation refuses
  ``w2_replacement:allocation``. Slot 10 reads feeds only and the probe has no clean flags and no ``clean_scope``
  (W2-SUPP-DESIGN3 R4): the scope rule is ``lint``'s, and nothing here re-checks it.
- **Cohort.** The base selection is attempt 2's final selection (v1 or v2). It must name the base inventory, and each
  of its 12 commitments must be a base row of its slot (``w2_replacement:base_selection``). Its nine other slots
  are kept by commitment. In each of slots 1, 4 and 10, the base row it selected is replaced in place by the draft,
  so the probe inventory keeps the 24 rows ``selection.inventory_rows`` requires. A draft equal to a base row
  refuses ``w2_replacement:drafts``.
- **Probe selection.** At attempt 3, iteration 1 consumes the canonical empty exclusions, and ``select_v2`` then
  returns selection v1 bytes. The probe selection is therefore a v1 document over the probe inventory. Its
  ``overlap_receipt_sha256`` is the digest of the canonical probe-cohort description, which names the base
  inventory, the base selection and the draft set, so the bypassed selection stays traceable.
- **Classes.** ``classify`` gives each draft exactly one class from the step 4b record: ``feasible``,
  ``pinned_mismatch``, ``gold_reachability:<query_path>``, ``not_completed`` or ``unplanned_floor_hit``. The first
  failure found wins. The draft's own task routes come first, in arm order: a failing ``cell_status`` gives that
  status, and otherwise unreachable gold on a baseline arm gives ``gold_reachability``. Every other route follows, in
  record order: a route whose attribution places the draft in an incompatible set gives that route's status. A
  record whose planned census is not the bound allocation's refuses ``w2_replacement:census``.
- **Owned routes (prompter ruling (b), W2-SUPP-3).** Each row also lists ``routes``: ``{index, arm, planned_floor}``
  for every record route whose ``own`` is the draft's commitment, in record order. The probe cohort puts the draft of
  slot s at task s, so the draft must own exactly the six routes ``6(s - 1)`` to ``6s - 1``; anything else refuses
  ``w2_replacement:record`` before a receipt is written, so no round is used. The receipt carries the list, and
  ``ledger``'s ``check_finals`` binds it to the allocation's planned floors.
- **Probe checks (W2-SUPP-DESIGN3 R6).** Extraction and graph-04 returnability are not lint checks; they surface
  here, on slot 10's own routes. Empty extracted metadata leaves the native route off its ``NATIVE-05`` cell
  (``pinned_mismatch``) or its gold unreachable (``gold_reachability:native_*``); graph-04 gold that is not
  returnable gives ``gold_reachability:graph_observations``.
- **Receipt cohort.** ``cohort_commitments`` lists the nine kept commitments in slot order, distinct, for the
  receipt (``retrieval_evaluation_w2_replacement_receipt``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import retrieval_evaluation_matched_binding as binding
import retrieval_evaluation_w2_cell_record as cell_record
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_w2_cohort_rows import read_row
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_source_attestation import descriptor_commitment
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES,
    canonical_bytes,
    check_keys,
    digest_bytes,
    fail,
    require,
    strict_json,
)

DRAFT_SET_SCHEMA = "cloe-w2-replacement-draft-set-v1"
COHORT_SCHEMA = "cloe-w2-replacement-probe-cohort-v1"
SETS: tuple[str, ...] = ("A", "B")
REPLACED_SLOTS: tuple[int, ...] = (1, 4, 10)
SLOT_1_FAMILY = "cross_source_shell_nix_investigation"
SLOT_1_PROFILE = "body_literal"
SLOT_1_FLOORS: tuple[str, ...] = (
    "QUAL-V2-CAPTURED_PROJECTION_REFERENCE-POSTGRESQL-01", "QUAL-V2-CAPTURED_PROJECTION_REFERENCE-SQLITE-01",
    "QUAL-V2-NATIVE_TOOLS_BASELINE-01", "QUAL-V2-POSTGRES_NATIVE_FTS-POSTGRESQL-01",
)
SLOT_10_FAMILY = "absent_ambiguous_changed_deleted_stale"
SLOT_10_PROFILE = "metadata_substring"
SLOT_10_FLOORS: tuple[str, ...] = (
    "QUAL-V2-CURRENT_GRAPH_BASELINE-POSTGRESQL-04", "QUAL-V2-CURRENT_GRAPH_BASELINE-SQLITE-04",
    "QUAL-V2-NATIVE_TOOLS_BASELINE-05",
)
SLOT_PLANS: dict[int, tuple[str, int, str, tuple[str, ...]]] = {
    1: (SLOT_1_FAMILY, 1, SLOT_1_PROFILE, SLOT_1_FLOORS),
    10: (SLOT_10_FAMILY, 2, SLOT_10_PROFILE, SLOT_10_FLOORS),
}
FEASIBLE = "feasible"
FAILURE_STATUSES: tuple[str, ...] = ("pinned_mismatch", "not_completed", "unplanned_floor_hit")
GOLD_REACHABILITY = "gold_reachability"
_DRAFTS = "w2_replacement:drafts"
_ALLOCATION = "w2_replacement:allocation"
_BASE = "w2_replacement:base_selection"


@dataclass(frozen=True)
class DraftSet:
    """The parsed draft set: its label, its rows in slot order 1, 4 and 10, and their commitments."""

    label: str
    rows: tuple[dict[str, Any], ...]
    commitments: tuple[str, ...]


@dataclass(frozen=True)
class ProbeAllocation:
    """The bound allocation: its digest, its planned census and the parsed document."""

    sha256: str
    census: int
    document: dict[str, Any]


@dataclass(frozen=True)
class ProbeCohort:
    """The probe inventory and selection bytes, and the commitment the selection holds in each slot."""

    inventory: bytes
    selection: bytes
    selected: tuple[str, ...]
    description_sha256: str


def draft_set_rows(raw: bytes, label: str) -> tuple[dict[str, Any], ...]:
    """The draft set for ``label`` read leniently: three objects with integer slots 1, 4 and 10, in that order.

    The rows themselves are not checked against the row contract here; ``lint`` reports that per draft.
    """
    document = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES), ("schema", "set", "drafts"), _DRAFTS)
    rows = document["drafts"]
    require(document["schema"] == DRAFT_SET_SCHEMA and label in SETS and document["set"] == label
            and isinstance(rows, list) and len(rows) == len(REPLACED_SLOTS)
            and all(isinstance(row, dict) and type(row.get("slot")) is int for row in rows)
            and tuple(row["slot"] for row in rows) == REPLACED_SLOTS, _DRAFTS)
    return tuple(rows)


def read_draft_set(raw: bytes, label: str) -> DraftSet:
    """The draft set for ``label``: three distinct rows of the confirmed contract in slot order 1, 4 and 10."""
    checked = tuple(read_row(row) for row in draft_set_rows(raw, label))
    commitments = tuple(descriptor_commitment(row) for row in checked)
    require(len(set(commitments)) == len(commitments), _DRAFTS)
    return DraftSet(label, checked, commitments)


def _plan(allocation: Mapping[str, Any], slot: int) -> tuple[str, int, str, tuple[str, ...]]:
    cases = [case for case in allocation["planned_cases"] if case["slot"] == slot]
    require(len(cases) == 1, _ALLOCATION)
    case = cases[0]
    return case["family"], case["generation"], case["public_route_profile"], tuple(sorted(case["required_floors"]))


def require_allocation(raw: bytes) -> ProbeAllocation:
    """Allocation v2 under the binding and selection pins, its census, and slot 1's and slot 10's plans."""
    sha256 = digest_bytes(raw)
    require(sha256 == binding.APPROVED_ALLOCATION_SHA256 and sha256 == selection.APPROVED_ALLOCATION_SHA256,
            _ALLOCATION)
    allocation = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
    try:
        census = cell_record.allocation_census(raw, _ALLOCATION)
        plans = {slot: _plan(allocation, slot) for slot in SLOT_PLANS}
    except (KeyError, TypeError, ValueError):
        fail(_ALLOCATION)
    require(census > 0 and plans == SLOT_PLANS, _ALLOCATION)
    return ProbeAllocation(sha256, census, allocation)


def _base_selected(inventory_raw: bytes, selection_raw: bytes,
                   rows: Mapping[str, Mapping[str, Any]]) -> list[str]:
    parsed = strict_json(selection_raw, maximum_bytes=MAX_JSON_BYTES)
    v2 = isinstance(parsed, dict) and parsed.get("schema") == selection.SELECTION_V2_SCHEMA
    document = check_keys(parsed, (*selection.SELECTION_FIELDS, "cell_exclusions_sha256") if v2
                          else selection.SELECTION_FIELDS, _BASE)
    chosen = document["selected"]
    require((v2 or document["schema"] == selection.SELECTION_SCHEMA) and document["verdict"] == "eligible"
            and document["inventory_sha256"] == digest_bytes(inventory_raw)
            and isinstance(chosen, list) and len(chosen) == len(selection.SLOTS), _BASE)
    require(all(type(commitment) is str and commitment in rows and rows[commitment].get("slot") == slot
                for slot, commitment in zip(selection.SLOTS, chosen, strict=True)), _BASE)
    return chosen


def probe_cohort(*, base_inventory: bytes, base_selection: bytes, drafts: DraftSet, drafts_sha256: str,
                 allocation_sha256: str) -> ProbeCohort:
    """The probe inventory (24 rows) and the v1 probe selection; nothing but the three replaced slots changes."""
    rows = selection.inventory_rows(base_inventory)
    require(not set(drafts.commitments) & set(rows), _DRAFTS)
    chosen = _base_selected(base_inventory, base_selection, rows)
    replaced = {chosen[slot - 1]: draft for slot, draft in zip(REPLACED_SLOTS, drafts.rows, strict=True)}
    candidates = strict_json(base_inventory, maximum_bytes=MAX_JSON_BYTES)["candidates"]
    probe_rows = [replaced.get(descriptor_commitment(row), row) for row in candidates]
    inventory = canonical_bytes({"schema": selection.INVENTORY_SCHEMA, "candidates": probe_rows}, ascii_only=True)
    by_slot = dict(zip(REPLACED_SLOTS, drafts.commitments, strict=True))
    selected = tuple(by_slot.get(slot, commitment) for slot, commitment in zip(selection.SLOTS, chosen, strict=True))
    description = canonical_bytes({
        "schema": COHORT_SCHEMA, "set": drafts.label, "base_inventory_sha256": digest_bytes(base_inventory),
        "base_selection_sha256": digest_bytes(base_selection), "drafts_sha256": drafts_sha256,
        "selected": list(selected),
    }, ascii_only=True)
    chosen_raw = canonical_bytes({
        "schema": selection.SELECTION_SCHEMA, "inventory_sha256": digest_bytes(inventory),
        "overlap_receipt_sha256": digest_bytes(description), "allocation_sha256": allocation_sha256,
        "verdict": "eligible", "selected": list(selected),
    }, ascii_only=True)
    return ProbeCohort(inventory, chosen_raw, selected, digest_bytes(description))


def cohort_commitments(selected: Sequence[str]) -> tuple[str, ...]:
    """The nine kept commitments of the probe selection, in slot order; they must be distinct."""
    require(len(selected) == len(selection.SLOTS), _BASE)
    kept = tuple(commitment for slot, commitment in zip(selection.SLOTS, selected, strict=True)
                 if slot not in REPLACED_SLOTS)
    require(len(set(kept)) == len(kept), _BASE)
    return kept


def _own_class(route: Mapping[str, Any]) -> str | None:
    status = route["cell_status"]
    if status in FAILURE_STATUSES:
        return str(status)
    gold = route["gold"] or ()
    if route["arm"] in cell_record.BASELINE_ARMS and any(item not in cell_record.REACHABLE for item in gold):
        return f"{GOLD_REACHABILITY}:{route['query_path']}"
    return None


def _set_class(route: Mapping[str, Any], commitment: str) -> str | None:
    sets = route["attribution"]["incompatible"]
    if route["cell_status"] in FAILURE_STATUSES and any(commitment in row["members"] for row in sets):
        return str(route["cell_status"])
    return None


def _owned(routes: Sequence[Mapping[str, Any]], slot: int, commitment: str) -> list[dict[str, Any]]:
    """The draft's owned routes, in record order; they must be exactly its slot's six (ruling (b))."""
    owned = [{"index": index, "arm": route["arm"], "planned_floor": route["planned_floor"]}
             for index, route in enumerate(routes) if route["own"] == commitment]
    first = len(W3_DEFAULT_ARMS) * (slot - 1)
    require([route["index"] for route in owned] == list(range(first, first + len(W3_DEFAULT_ARMS))),
            "w2_replacement:record")
    return owned


def classify(record_raw: bytes, commitments: Sequence[str],
             planned: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The record's census and verdict, and one ``{slot, commitment, class, routes}`` row per draft (slot order).

    ``planned`` is the bound allocation's census (``ProbeAllocation.census``); the record must carry exactly it.
    """
    try:
        record = strict_json(record_raw, maximum_bytes=MAX_JSON_BYTES)
        census, routes = dict(record["census"]), list(record["routes"])
        recorded = census["planned"]
        verdict = record["verdict"]
    except (KeyError, TypeError, ValueError):
        fail("w2_replacement:record")
    require(type(recorded) is int and recorded == planned, "w2_replacement:census")
    rows = []
    for slot, commitment in zip(REPLACED_SLOTS, commitments, strict=True):
        try:
            own = (_own_class(route) for route in routes if route["own"] == commitment)
            other = (_set_class(route, commitment) for route in routes if route["own"] != commitment)
            found = next((name for name in (*own, *other) if name is not None), FEASIBLE)
            owned = _owned(routes, slot, commitment)
        except (KeyError, TypeError):
            fail("w2_replacement:record")
        rows.append({"slot": slot, "commitment": commitment, "class": found, "routes": owned})
    return {"census": census, "verdict": verdict}, rows


def authors_view(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """What authors receive: per draft, its slot, ``pass`` or ``fail`` and its class; nothing about other cases."""
    return [{"slot": row["slot"], "verdict": "pass" if row["class"] == FEASIBLE else "fail", "class": row["class"]}
            for row in rows]
