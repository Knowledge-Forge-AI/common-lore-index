"""Generated W2 supplement seal inputs for the cohort world (W2-SUPP-4; W2 supplement spec, "Custody record v3").

The cohort world's council-intake world plays the composed side: its pending ledger is the new ledger and its
disposition the composed disposition. ``build`` generates the base side and every custody-v3 seal input around it:

- **Added and withdrawn.** The added candidates are the world's rows in slots 1, 4 and 10; the base pending ledger
  keeps the other 18 and replaces the six with generated commitments (``withdrawn``), over the same history.
- **Base disposition.** 1,140 rows over the base ledger: 1,096 ``round1_unanimous_ge_0.95`` and 44
  ``round2+prompter``, two of them overlaps, so its counts are ``COUNCIL_COUNTS``; its pairs-file and case-file digests
  are the generated base pins (``BASE_PAIRS``, ``BASE_CASES``).
- **Supplement pairs and pairs index.** The supplement pairs file holds the world disposition's rows for the 339 pairs
  with an added candidate; the pairs index names the base pairs file, then it. ``build`` sets the world disposition's
  ``pairs_sha256`` to the index digest, as ``compose`` writes it.
- **Probe receipts.** Real writer bytes (``receipt_bytes``) for a feasible A round 1 and B rounds 1 and 2, whose drafts
  are the added candidates (A the first of each replaced slot) and whose cohort is one retained candidate per
  ``COHORT_SLOTS`` slot.
- **Prior selection.** ``prior_selection`` writes a generated attempt-1 selection that shares the selected candidates
  of slots ``REUSED_SLOTS`` with the given selection.
- **Pins.** ``pins`` maps every custody (and compose) pin the v3 seal reads to this scenario's value, plus the
  generated body-screen census, so a P1 census change does not reach generated tests.

Nothing here is custody data.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
from itertools import combinations
import json
from pathlib import Path
from typing import Any

from common_lore_index_test_support.w2_council_intake_world import (
    COUNCIL,
    COUNCIL_PAIRS,
    GENERATED_BODY_SCREEN,
    World,
    canon,
    expected_pair_id,
    sha,
)
import retrieval_evaluation_matched_binding as binding
import retrieval_evaluation_w2_cell_record as cell_record
from retrieval_evaluation_w2_council_intake import COUNCIL_BASES, DISPOSITION_SCHEMA
import retrieval_evaluation_w2_replacement_receipt as receipt
from retrieval_evaluation_w2_selection import SELECTION_SCHEMA
import retrieval_evaluation_w2_supplement_compose as compose

REPLACED_SLOTS = (1, 4, 10)
REUSED_SLOTS = (2, 3)
BASE_PAIRS = COUNCIL_PAIRS
BASE_CASES = sha(b"generated base council case file")
INSTRUCTIONS = sha(b"generated supplement council instructions")
BASE_ATTESTATION = sha(b"generated base source attestation")
FILES = ("supplement-review", "historical-index", "brief", "probe-lines", "attempt2-result", "attempt2-cells",
         "attempt2-exclusions")


@dataclass
class Scenario:
    """The base side, the supplement documents, the receipts and the pins over one world state."""

    added: list[str]
    withdrawn: list[str]
    documents: dict[str, bytes]
    receipts: list[Path]
    counts: dict[str, Any]


def _hex(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()


def base_ledger(world: World, retained: Sequence[str], withdrawn: Sequence[str]) -> bytes:
    pending = json.loads(world.pending_raw)
    candidates = sorted([*retained, *withdrawn])
    pending["inventory_sha256"] = sha(b"generated base inventory")
    pending["historic_pairs"] = {left: {right: "pending" for right in world.historical} for left in candidates}
    pending["internal_pairs"] = {f"{left}/{right}": "pending" for left, right in combinations(candidates, 2)}
    return canon(pending)


def base_disposition(world: World, ledger_raw: bytes, withdrawn: Sequence[str]) -> bytes:
    ledger = json.loads(ledger_raw)
    digest = sha(ledger_raw)
    labels = {**world.labels, **{commitment: f"W{index:02d}" for index, commitment in enumerate(withdrawn, 1)}}
    pairs = [("historical", left, right) for left in ledger["historic_pairs"] for right in world.historical]
    pairs += [("internal", *key.split("/")) for key in ledger["internal_pairs"]]
    rows = sorted(({"pair_id": expected_pair_id(digest, kind, left, right), "a": labels[left], "b": labels[right],
                    "kind": kind, "final": "distinct", "basis": COUNCIL_BASES[0]} for kind, left, right in pairs),
                  key=lambda row: row["pair_id"])
    for index, row in enumerate(rows[:44]):
        row.update(basis=COUNCIL_BASES[1], final="overlap" if index < 2 else "distinct")
    overlaps = sorted((row for row in rows if row["final"] == "overlap"), key=lambda row: row["pair_id"])
    return canon({"schema": DISPOSITION_SCHEMA, "ledger": digest, "council": dict(COUNCIL), "pairs": 1140,
                  "pairs_sha256": BASE_PAIRS, "cases_sha256": BASE_CASES, "dispositions": rows,
                  "overlap_pairs": overlaps, "eligible": [], "ineligible": [], "eligible_count": 0})


def _census(allocation_raw: bytes) -> dict[str, int]:
    planned = cell_record.allocation_census(allocation_raw, "generated")
    return {**dict.fromkeys(cell_record.CENSUS_FIELDS, 0), "routes": cell_record.ROUTES, "planned": planned,
            "planned_feasible": planned}


def receipts(root: Path, allocation_raw: bytes, drafts: Mapping[str, Sequence[str]],
             cohort: Sequence[str]) -> list[Path]:
    """Feasible A round 1 and B rounds 1 and 2 receipts, written under ``root``."""
    allocation = json.loads(allocation_raw)
    paths = []
    for label, rounds in (("A", 1), ("B", 2)):
        for round_number in range(1, rounds + 1):
            raw = receipt.receipt_bytes(
                label=label, round_number=round_number, allocation_sha256=sha(allocation_raw),
                census=_census(allocation_raw), verdict=receipt.FEASIBLE, cohort=list(cohort),
                rows=[{"slot": slot, "commitment": commitment, "class": receipt.FEASIBLE,
                       "routes": receipt.planned_routes(allocation, slot)}
                      for slot, commitment in zip(REPLACED_SLOTS, drafts[label], strict=True)])
            path = root / receipt.receipt_name(label, round_number)
            path.write_bytes(raw)
            paths.append(path)
    return paths


def build(root: Path, world: World, rows: Sequence[Mapping[str, Any]], allocation_raw: bytes) -> Scenario:
    """The scenario over the world's current disposition; sets its ``pairs_sha256`` to the pairs-index digest."""
    by_slot: dict[int, list[str]] = {}
    for index, row in enumerate(rows):
        by_slot.setdefault(row["slot"], []).append(world.cands[index])
    added = sorted(commitment for slot in REPLACED_SLOTS for commitment in by_slot[slot])
    retained = [commitment for commitment in world.cands if commitment not in added]
    withdrawn = sorted(_hex(f"generated withdrawn candidate {index}") for index in range(6))
    ledger_raw = base_ledger(world, retained, withdrawn)
    commitments = {label: commitment for commitment, label in world.labels.items()}
    judged = [row for row in world.disposition["dispositions"]
              if {commitments[row["a"]], commitments[row["b"]]} & set(added)]
    supplement = canon({
        "schema": compose.PAIRS_SCHEMA, "pending_ledger_sha256": world.ledger,
        "council_cases_sha256": world.disposition["cases_sha256"], "label_map_sha256": sha(canon(world.label_map)),
        "instructions_sha256": INSTRUCTIONS, "council": dict(COUNCIL),
        "rows": sorted((dict(row) for row in judged), key=lambda row: row["pair_id"])})
    index_raw = compose.pairs_index_bytes(world.ledger, BASE_PAIRS, sha(supplement))
    world.disposition["pairs_sha256"] = sha(index_raw)
    judged_ids = {row["pair_id"] for row in judged}
    carried = [row for row in world.disposition["dispositions"] if row["pair_id"] not in judged_ids]
    receipts_root = root / "receipts"
    receipts_root.mkdir(exist_ok=True)
    drafts = {label: [by_slot[slot][side] for slot in REPLACED_SLOTS] for side, label in enumerate(receipt.SETS)}
    cohort = [by_slot[slot][0] for slot in receipt.COHORT_SLOTS]
    return Scenario(added, withdrawn, {
        "base_pending_ledger": ledger_raw, "base_disposition": base_disposition(world, ledger_raw, withdrawn),
        "pairs_index": index_raw, "supplement_pairs": supplement,
    }, receipts(receipts_root, allocation_raw, drafts, cohort),
        {"carried": compose.counts(carried), "judged": compose.counts(judged)})


def prior_selection(selection_raw: bytes) -> bytes:
    """A generated attempt-1 selection that re-ranks the selected candidates of ``REUSED_SLOTS``."""
    selected = json.loads(selection_raw)["selected"]
    kept = [selected[slot - 1] for slot in REUSED_SLOTS]
    return canon({"schema": SELECTION_SCHEMA, "inventory_sha256": sha(b"generated attempt-1 inventory"),
                  "overlap_receipt_sha256": sha(b"generated attempt-1 overlap"),
                  "allocation_sha256": binding.LEGACY_ALLOCATION_SHA256, "verdict": "eligible",
                  "selected": kept + [_hex(f"generated attempt-1 selection {index}") for index in range(10)]})


def pins(scenario: Scenario) -> dict[str, Any]:
    """The custody pins the v3 seal reads, set to this scenario (``prior_selection`` added to its documents first),
    and the generated body-screen census; ``CohortWorld.pin`` copies the base attestation pin and the census to the
    compose and attestation modules."""
    documents = scenario.documents
    return {"BASE_PENDING_LEDGER_SHA256": sha(documents["base_pending_ledger"]),
            "BASE_DISPOSITION_SHA256": sha(documents["base_disposition"]), "BASE_COUNCIL_PAIRS_SHA256": BASE_PAIRS,
            "BASE_COUNCIL_CASES_SHA256": BASE_CASES, "BASE_SOURCE_ATTESTATION_SHA256": BASE_ATTESTATION,
            "SUPPLEMENT_COUNCIL_PAIRS_SHA256": sha(documents["supplement_pairs"]),
            "SUPPLEMENT_COUNCIL_COUNTS": scenario.counts, "PRIOR_SELECTION_SHA256": sha(documents["prior_selection"]),
            "BODY_SCREEN_PAIRS": GENERATED_BODY_SCREEN}
