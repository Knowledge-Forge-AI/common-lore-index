"""W2 supplement body-screen inputs and census: ``screen-inputs`` and ``census`` (W2-SUPP-1; ADR 0242 decision 3; W2
supplement spec, "Inventory, ledger and census").

**``screen-inputs``** writes ``cloe-w2-body-screen-inputs-v1`` bound to the new pending ledger, and a new body root.
Both pending ledgers are read with the attestation's reader (the base against its explicit digest, the new one
against its own) and must share the protocol, the history and the 36 historical commitments; the new ledger must
drop exactly six base candidates and add exactly six (``w2_replacement:screen_scope``). The base screen inputs are
first read in full with ``source_screen.read_screen_inputs`` under the base ledger.

- **Carried cases.** The 18 retained candidates' and the 36 historical cases' entries are copied verbatim. Every body
  file they name that ``source_screen.read_body`` can read under the base root is copied byte for byte to the same
  relative path under the new root; one it cannot read stays absent, so it stays unreadable. A carried body path
  under the reserved ``w2-replacement`` component is refused (``w2_replacement:body_path``). The six withdrawn cases
  are dropped.
- **New cases.** One record per inventory source record, in row order. A record whose path has a ``generated``
  component is ``eligible: false`` with ``body: null``, as the screen requires. Otherwise its content is written to
  ``w2-replacement/<commitment hex>/<record index>`` and it is ``eligible`` exactly when its binding is ``core`` or
  ``companion``, is selected, and its role is ``eligible`` (``body_eligible``, which the council's case view shares):
  the rule ``inventory_screen_digests`` applies. Its gold
  locators are the distinct ``(binding, relative_path)`` of its gold targets, sorted.

The output is read back under the new ledger: every carried case must read exactly as it did under the base
(``w2_replacement:carried_case``) and every candidate's screened bodies must equal its inventory row's
(``w2_replacement:candidate_bodies``). The root is created exclusively, directories 0700 and files 0600.

**``census``** classifies every pair of an explicit, digest-bound ledger with the attestation's own readers and
``classify``, exactly as ``attest`` does but without its 825 gate, and returns only the basis counts (the body-screen
count among them) and the ``pending_ledger_sha256``, ``inventory_sha256`` and ``screen_inputs_sha256`` it ran on.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES, write_exclusive
from retrieval_evaluation_w2_replacement_pool import REPLACED_SLOTS
from retrieval_evaluation_w2_selection import inventory_rows
from retrieval_evaluation_w2_source_attestation import (
    APPROVED_PROTOCOL_SHA256,
    COMMITMENT_PREFIX,
    PAIRS,
    PendingLedger,
    inventory_screen_digests,
    read_history,
    read_inventory,
    read_pending_ledger,
)
from retrieval_evaluation_w2_source_screen import (
    BASES,
    BODY_BINDINGS,
    SCREEN_INPUTS_SCHEMA,
    SourceCase,
    classify,
    is_generated_path,
    read_body,
    read_screen_inputs,
)
from retrieval_supplement_primitives import (
    canonical_bytes,
    digest_bytes,
    fail,
    require,
    safe_relative_path,
    strict_json,
)

RESERVED = "w2-replacement"
SCOPE = "w2_replacement:screen_scope"


def _commitments(ledger: PendingLedger) -> frozenset[str]:
    return frozenset(ledger.candidates + ledger.historical)


def _directories(base: Path, parts: tuple[str, ...]) -> Path:
    """Create each missing level under ``base`` with mode 0700."""
    for part in parts:
        base = base / part
        if not base.is_dir():
            base.mkdir(mode=0o700)
    return base


def _write_body(root: Path, relative: str, raw: bytes) -> None:
    parts = tuple(relative.split("/"))
    write_exclusive(_directories(root, parts[:-1]) / parts[-1], raw)


def body_eligible(record: Mapping[str, Any], selected: Sequence[str]) -> bool:
    """The screen-inputs eligibility rule: role ``eligible``, binding ``core`` or ``companion``, binding selected.

    ``_new_case`` and the council's ``candidate_view`` share this predicate (W2-SUPP-1 review finding 4); it is the
    rule ``source_attestation.inventory_screen_digests`` applies, which keeps its own inline copy.
    """
    return record["role"] == "eligible" and record["binding"] in BODY_BINDINGS and record["binding"] in selected


def _new_case(commitment: str, row: Mapping[str, Any], root: Path) -> dict[str, Any]:
    """The screen entry of one new candidate; its bodies are written under the reserved component."""
    selected = row["selected_bindings"]
    records = []
    for index, record in enumerate(row["source_records"]):
        binding, path = record["binding"], record["relative_path"]
        if is_generated_path(path):
            records.append({"binding": binding, "path": path, "eligible": False, "body": None})
            continue
        body = f"{RESERVED}/{commitment.removeprefix(COMMITMENT_PREFIX)}/{index}"
        _write_body(root, body, record["content"].encode("utf-8"))
        records.append({"binding": binding, "path": path, "eligible": body_eligible(record, selected), "body": body})
    gold = sorted({(target["binding"], target["relative_path"]) for target in row["gold_targets"]})
    return {"records": records, "gold_locators": [{"binding": binding, "path": path} for binding, path in gold]}


@dataclass(frozen=True)
class ScreenInputs:
    """The written screen inputs and their counts."""

    raw: bytes
    carried: int
    added: int
    bodies_copied: int
    bodies_written: int


def _ledgers(base_ledger_raw: bytes, new_ledger_raw: bytes, *,
             expected_base_sha256: str) -> tuple[PendingLedger, PendingLedger]:
    base = read_pending_ledger(base_ledger_raw, expected_sha256=expected_base_sha256,
                               expected_protocol_sha256=APPROVED_PROTOCOL_SHA256)
    new = read_pending_ledger(new_ledger_raw, expected_sha256=digest_bytes(new_ledger_raw),
                              expected_protocol_sha256=APPROVED_PROTOCOL_SHA256)
    replaced = 2 * len(REPLACED_SLOTS)
    require(new.history_sha256 == base.history_sha256 and new.historical == base.historical
            and len(set(base.candidates) - set(new.candidates)) == replaced
            and len(set(new.candidates) - set(base.candidates)) == replaced, SCOPE)
    return base, new


def build_screen_inputs(base_ledger_raw: bytes, base_screen_raw: bytes, base_root: Path, new_ledger_raw: bytes,
                        new_inventory_raw: bytes, *, expected_base_sha256: str, target: Path) -> ScreenInputs:
    """Write the new body root under ``target`` and return the screen inputs bound to the new ledger."""
    base, new = _ledgers(base_ledger_raw, new_ledger_raw, expected_base_sha256=expected_base_sha256)
    inventory_rows(new_inventory_raw)
    rows = read_inventory(new_inventory_raw, new)
    base_cases = read_screen_inputs(base_screen_raw, ledger_sha256=base.sha256, commitments=_commitments(base),
                                    body_root=base_root)
    entries = strict_json(base_screen_raw, maximum_bytes=MAX_JSON_BYTES)["cases"]
    carried = sorted(_commitments(new) & _commitments(base))
    bodies = sorted({safe_relative_path(record["body"]) for commitment in carried
                     for record in entries[commitment]["records"] if record["body"] is not None})
    require(not any(body.split("/")[0] == RESERVED for body in bodies), "w2_replacement:body_path")
    require(target.is_absolute() and target.parent.is_dir() and not target.exists(), "w2_replacement:output_root")
    target.mkdir(mode=0o700)
    copied = 0
    for body in bodies:
        raw = read_body(base_root, body)
        if raw is not None:
            _write_body(target, body, raw)
            copied += 1
    cases: dict[str, Any] = {commitment: entries[commitment] for commitment in carried}
    added = sorted(set(new.candidates) - set(base.candidates))
    for commitment in added:
        cases[commitment] = _new_case(commitment, rows[commitment], target)
    raw = canonical_bytes({"schema": SCREEN_INPUTS_SCHEMA, "pending_ledger_sha256": new.sha256, "cases": cases},
                          ascii_only=True)
    readback = read_screen_inputs(raw, ledger_sha256=new.sha256, commitments=_commitments(new), body_root=target)
    require(all(readback[commitment] == base_cases[commitment] for commitment in carried),
            "w2_replacement:carried_case")
    _candidate_bodies(rows, readback, "w2_replacement:candidate_bodies")
    written = sum(len(cases[commitment]["records"]) for commitment in added)
    return ScreenInputs(raw, len(carried), len(added), copied, written)


def _candidate_bodies(rows: Mapping[str, Mapping[str, Any]], cases: Mapping[str, SourceCase], code: str) -> None:
    """Every candidate's screened bodies equal the bodies its inventory row yields, as ``attest`` requires."""
    for commitment, row in rows.items():
        screened = sorted(record.raw_digest for record in cases[commitment].screened if record.raw_digest)
        require(screened == inventory_screen_digests(row), code)


def census(ledger_raw: bytes, inventory_raw: bytes, history_raw: bytes, screen_raw: bytes, body_root: Path, *,
           expected_ledger_sha256: str) -> dict[str, Any]:
    """The basis count of every ledger pair under the attestation's own readers and ``classify``, and the digests."""
    ledger = read_pending_ledger(ledger_raw, expected_sha256=expected_ledger_sha256,
                                 expected_protocol_sha256=APPROVED_PROTOCOL_SHA256)
    inventory_rows(inventory_raw)
    rows = read_inventory(inventory_raw, ledger)
    read_history(history_raw, ledger)
    cases = read_screen_inputs(screen_raw, ledger_sha256=ledger.sha256, commitments=_commitments(ledger),
                               body_root=body_root)
    _candidate_bodies(rows, cases, "w2_attestation:candidate_bodies")
    pairs = ledger.pairs()
    if len(pairs) != PAIRS:
        fail("w2_attestation:pair_census")
    bases = Counter(classify(cases[left], cases[right]).basis for _, left, right in pairs)
    return {"basis": {basis: bases[basis] for basis in BASES}, "pending_ledger_sha256": ledger.sha256,
            "inventory_sha256": digest_bytes(inventory_raw), "screen_inputs_sha256": digest_bytes(screen_raw)}
