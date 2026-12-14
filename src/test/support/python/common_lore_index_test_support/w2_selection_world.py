"""Generated W2 selection world for W2-BUILD-3 unit tests (ADR 0240 decision 6).

Every input is generated. The inventory has the schema ``cloe-w2-matched-author-candidates-v1`` and 24 candidates,
two per allocation slot 1 to 12 (``slot = index // 2 + 1``). Each row carries generated ``prompt``, ``plan`` and
``gold`` marker strings that no output may contain, and six-key source records under ``fixture/cNN/``:

- the first 22 candidates: a generation-1 eligible ``core`` body and a generation-2 ``core`` distractor at the same
  path, so generation 2 overlays generation 1;
- every candidate: a generation-1 ``companion`` distractor (projected into generation 2 unchanged) and a
  generation-2 ``feeds`` distractor.

This keeps the council-intake census (22 candidates with eligible bodies), so pair ledger v2 comes from the real
intake over ``w2_council_intake_world.World``. The allocation is the in-tree allocation v2 file (ADR 0243);
``LEGACY_ALLOCATION_PATH`` is allocation v1, which only attempt 1's binding v2 pins. Nothing here is custody data.
"""

from __future__ import annotations

from collections.abc import Callable
import copy
import json
from pathlib import Path
from typing import Any

from common_lore_index_test_support.w2_council_intake_world import PROTOCOL, World, canon, descriptor, sha, words
import retrieval_evaluation_w2_selection as selection

REPO = Path(selection.__file__).resolve().parents[1]
ALLOCATION_PATH = REPO / "docs/specs/cloe-v010-w2-matched-allocation-v2.json"
LEGACY_ALLOCATION_PATH = REPO / "docs/specs/cloe-v010-w2-matched-allocation-v1.json"
SECRET_MARKERS = ("generated-prompt-text", "generated-plan-text", "generated-gold-text")


def source(binding: str, path: str, generation: int, role: str, content: str) -> dict[str, Any]:
    return {"binding": binding, "relative_path": path, "generation": generation, "format": "text", "role": role,
            "content": content}


def candidate_rows() -> list[dict[str, Any]]:
    rows = []
    for index in range(24):
        tag = f"c{index:02d}"
        records = [source("companion", f"fixture/{tag}/companion.txt", 1, "distractor", words(f"cc{index}")),
                   source("feeds", f"fixture/{tag}/feeds.txt", 2, "distractor", words(f"cf{index}"))]
        if index < 22:
            records[:0] = [source("core", f"fixture/{tag}/core.txt", 1, "eligible", words(f"ce{index}")),
                           source("core", f"fixture/{tag}/core.txt", 2, "distractor", words(f"cg{index}"))]
        rows.append({"slot": index // 2 + 1, "task": f"generated-candidate-{index:02d}",
                     "selected_bindings": ["companion", "core"], "prompt": f"{SECRET_MARKERS[0]}-{index:02d}",
                     "plan": f"{SECRET_MARKERS[1]}-{index:02d}", "gold": f"{SECRET_MARKERS[2]}-{index:02d}",
                     "source_records": records})
    return rows


def inventory_bytes(rows: list[dict[str, Any]], schema: str = selection.INVENTORY_SCHEMA) -> bytes:
    return canon({"schema": schema, "candidates": rows})


def edit_ledger(raw: bytes, edit: Callable[[dict[str, Any]], None]) -> bytes:
    """Pair ledger v2 bytes after ``edit`` changes the parsed document in place."""
    document = json.loads(raw)
    edit(document)
    return canon(document)


def selection_bytes(rows: list[dict[str, Any]], inventory_raw: bytes, chosen: list[int] | None = None) -> bytes:
    """A selection document over ``rows``; by default the even-indexed row of each slot."""
    picks = chosen if chosen is not None else [2 * (slot - 1) for slot in range(1, 13)]
    return canon({"schema": selection.SELECTION_SCHEMA, "inventory_sha256": sha(inventory_raw),
                  "overlap_receipt_sha256": sha(b"generated overlap receipt"),
                  "allocation_sha256": sha(b"generated allocation"), "verdict": "eligible",
                  "selected": [descriptor(rows[index]) for index in picks]})


class SelectionWorld:
    """A generated council-intake world whose inventory is the selection inventory."""

    def __init__(self, root: Path, rows: list[dict[str, Any]] | None = None) -> None:
        self.rows = rows if rows is not None else candidate_rows()
        self.world = World(root, rows=copy.deepcopy(self.rows), inventory_schema=selection.INVENTORY_SCHEMA)
        self.allocation_raw = ALLOCATION_PATH.read_bytes()

    @property
    def inventory_raw(self) -> bytes:
        return self.world.inventory_raw

    def commitment(self, index: int) -> str:
        return descriptor(self.rows[index])

    def disposition_sha256(self) -> str:
        return sha(canon(self.world.disposition))

    def ledger_raw(self) -> bytes:
        return self.world.intake().raw

    def reduce(self, ledger_raw: bytes | None = None, *, inventory_raw: bytes | None = None,
               expected_pending_ledger: str | None = None, expected_disposition: str | None = None) -> bytes:
        return selection.reduce(
            self.world.pending_raw, ledger_raw if ledger_raw is not None else self.ledger_raw(),
            inventory_raw if inventory_raw is not None else self.inventory_raw, self.world.history_raw,
            expected_pending_ledger=expected_pending_ledger or self.world.ledger, expected_protocol=PROTOCOL,
            expected_disposition=expected_disposition or self.disposition_sha256())

    def select(self, overlap_raw: bytes, *, allocation_raw: bytes | None = None,
               inventory_raw: bytes | None = None) -> bytes:
        allocation = allocation_raw if allocation_raw is not None else self.allocation_raw
        return selection.select(inventory_raw if inventory_raw is not None else self.inventory_raw, overlap_raw,
                                allocation, expected_overlap=sha(overlap_raw), expected_allocation=sha(allocation))

    def files(self, root: Path) -> dict[str, Path]:
        """Write the CLI inputs under ``root/inputs`` and return the option-to-path map."""
        inputs = root / "inputs"
        inputs.mkdir()
        documents = {"pending-ledger": self.world.pending_raw, "pair-ledger": self.ledger_raw(),
                     "inventory": self.inventory_raw, "history": self.world.history_raw,
                     "allocation": self.allocation_raw}
        paths = {name: inputs / f"{name}.json" for name in documents}
        for name, raw in documents.items():
            paths[name].write_bytes(raw)
        return paths
