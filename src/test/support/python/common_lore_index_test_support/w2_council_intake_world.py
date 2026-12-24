"""Generated W2 council-intake world for W2-BUILD-2 unit tests (ADR 0240 decisions 4 and 5).

Every input is generated: a 24-candidate inventory, a 36-case history, a pending ledger over all 1,140 pairs, body
files under a temporary root, a label map (``N01``..``N24`` and ``H01``..``H36``, numbered in a hash-shuffled order
independent of ledger order) and a council disposition in the real v1 layout (W2-BUILD-2A2), whose ``council`` is a
member map of three generated model-and-effort strings (W2-BUILD-2C). The census mirrors the real shape: 22 candidates
and 27 historical cases have screened bodies (22 x 27 + C(22, 2) = 825 measured pairs), 4 historical cases have
eligible records without a screenable body (88 identity-screen pairs), and the rest have no eligible records (227
no-source pairs). As in the real ledger, historical commitments are spelled ``sha256:<hex>`` by default (``spell``)
and candidates bare (W2-BUILD-2B). Record and gold paths live under ``fixture/``, so no record is a generated record
unless a test makes one. ``attest`` and ``intake`` run at this world's own census (``GENERATED_BODY_SCREEN``, the
825 pairs above), never the module's ``BODY_SCREEN_PAIRS``, which moves to the attempt-3 census at P1 (W2-SUPP-4).
Nothing here is custody data.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from itertools import combinations
import json
from pathlib import Path
from typing import Any

import pytest

import retrieval_evaluation_w2_council_intake as intake_module
import retrieval_evaluation_w2_source_attestation as attestation
import retrieval_evaluation_w2_source_screen as source_screen
from retrieval_supplement_primitives import SupplementError

PROTOCOL = attestation.APPROVED_PROTOCOL_SHA256
COUNCIL_CASES = "sha256:" + hashlib.sha256(b"generated council case file").hexdigest()
COUNCIL_PAIRS = "sha256:" + hashlib.sha256(b"generated council pairs file").hexdigest()
COUNCIL = {"fable": "generated-model-1 high", "codex": "generated-model-2 high", "gemini": "generated-model-3 high"}
BODY_HISTORICAL = range(0, 27)
IDENTITY_HISTORICAL = range(27, 31)
NO_SOURCE_HISTORICAL = range(31, 36)
GENERATED_BODY_SCREEN = 825


@contextmanager
def generated_census(body_screen: int = GENERATED_BODY_SCREEN) -> Iterator[None]:
    """The attestation module's ``BODY_SCREEN_PAIRS`` set to a generated census for the block, then restored."""
    saved = attestation.BODY_SCREEN_PAIRS
    attestation.BODY_SCREEN_PAIRS = body_screen
    try:
        yield
    finally:
        attestation.BODY_SCREEN_PAIRS = saved


def canon(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def sha(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def words(tag: str, count: int = 12) -> str:
    return " ".join(f"{tag}w{index}" for index in range(count)) + "\n"


def prefixed(hexdigest: str) -> str:
    """The real ledger's historical spelling: ``sha256:`` and lowercase 64-hex (W2-BUILD-2B)."""
    return "sha256:" + hexdigest


def module_set_sha256(*modules: Any) -> str:
    """Independent recomputation of a tool digest: SHA-256 of the canonical ``{file name: sha256}`` map."""
    files = {Path(module.__file__).name: sha(Path(module.__file__).read_bytes()) for module in modules}
    return sha(canon(files))


def descriptor(row: Any) -> str:
    raw = canon(row)
    return hashlib.sha256(len(raw).to_bytes(8, "big") + raw).hexdigest()


def expected_pair_id(ledger: str, kind: str, left: str, right: str) -> str:
    raw = json.dumps({"ledger": ledger, "pair": [kind, left, right]}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


class World:
    """A generated custody world; edit its documents or bodies, then build or take intake."""

    def __init__(self, root: Path, *, history_extra: str | None = None,
                 spell: Callable[[str], str] = prefixed, rows: list[dict[str, Any]] | None = None,
                 inventory_schema: str | None = None, history_fields: dict[str, Any] | None = None,
                 historical: list[str] | None = None, pair_value: Callable[[str, str], Any] | None = None) -> None:
        """``rows`` replaces the 24 generated inventory rows and ``inventory_schema`` adds an inventory ``schema``;
        ``history_fields`` adds keys to the history (the real one also names its ``catalog_sha256``, W2-SUPP-1).
        ``historical`` replaces the 36 generated historical commitments (in history order, spelled as given), and
        ``pair_value`` maps a pair's ``(left, right)`` commitments to its pending-ledger value, ``"pending"`` by
        default (W2-SUPP-6: the real values vary by pair).

        Supplied rows must keep the census: eligible ``core`` bodies on exactly the first 22 rows.
        """
        self.bodies = root / "bodies"
        self.bodies.mkdir()
        if rows is None:
            rows = []
            for index in range(24):
                records = [{"binding": "feeds", "role": "context", "content": words(f"cf{index}")}]
                if index < 22:
                    records.insert(0, {"binding": "core", "role": "eligible", "content": words(f"ce{index}")})
                rows.append({"slot": index % 12, "task": f"generated-candidate-{index:02d}",
                             "selected_bindings": ["companion", "core"], "source_records": records})
        inventory: dict[str, Any] = {"candidates": rows}
        if inventory_schema is not None:
            inventory["schema"] = inventory_schema
        self.inventory_raw = canon(inventory)
        self.cands = [descriptor(row) for row in rows]
        hist = list(historical) if historical is not None else [
            spell(hashlib.sha256(f"generated-historical-{index:02d}".encode()).hexdigest()) for index in range(36)]
        value = pair_value if pair_value is not None else (lambda left, right: "pending")
        self.hists = hist
        history = {"calibration": hist[:24], "exposed_heldout": hist[24:]}
        if history_extra is not None:
            history["exposed_heldout"] = hist[24:35] + [history_extra]
        history.update(history_fields or {})
        self.history_raw = canon(history)
        self.candidates = sorted(self.cands)
        self.historical = sorted(hist)
        pending = {
            "schema": attestation.PENDING_LEDGER_SCHEMA, "status": attestation.PENDING_LEDGER_STATUS,
            "protocol_sha256": PROTOCOL, "inventory_sha256": sha(self.inventory_raw),
            "history_sha256": sha(self.history_raw),
            "historic_pairs": {left: {right: value(left, right) for right in self.historical}
                               for left in self.candidates},
            "internal_pairs": {f"{left}/{right}": value(left, right)
                               for left, right in combinations(self.candidates, 2)},
        }
        self.pending_raw = canon(pending)
        self.ledger = sha(self.pending_raw)
        cases: dict[str, Any] = {}
        for index, row in enumerate(rows):
            cases[self.cands[index]] = {
                "records": [self._record(f"c{index:02d}", number, record["binding"], record["content"].encode(),
                                         record["role"] == "eligible")
                            for number, record in enumerate(row["source_records"])],
                "gold_locators": [{"binding": "core", "path": f"fixture/c{index:02d}/gold.txt"}],
            }
        for index, commitment in enumerate(hist):
            tag = f"h{index:02d}"
            records = [self._record(tag, 1, "feeds", words(f"hf{index}").encode(), False)]
            if index in BODY_HISTORICAL:
                records.insert(0, self._record(tag, 0, "core", words(f"he{index}").encode(), True))
            elif index in IDENTITY_HISTORICAL:
                records.insert(0, self._record(tag, 0, "companion", b"", True))
            cases[commitment] = {"records": records,
                                 "gold_locators": [{"binding": "companion", "path": f"fixture/{tag}/gold.txt"}]}
        self.screen: dict[str, Any] = {"schema": source_screen.SCREEN_INPUTS_SCHEMA,
                                       "pending_ledger_sha256": self.ledger, "cases": cases}
        order = sorted(self.cands + hist, key=lambda value: hashlib.sha256(value.encode()).hexdigest())
        numbers = {"N": 0, "H": 0}
        self.labels: dict[str, str] = {}
        for commitment in order:
            prefix = "N" if commitment in self.cands else "H"
            numbers[prefix] += 1
            self.labels[commitment] = f"{prefix}{numbers[prefix]:02d}"
        self.label_map: dict[str, Any] = {
            "schema": intake_module.LABEL_MAP_SCHEMA, "pending_ledger_sha256": self.ledger,
            "council_cases_sha256": COUNCIL_CASES,
            "entries": [{"label": label, "commitment": commitment} for commitment, label in self.labels.items()],
        }
        self.disposition: dict[str, Any] = {
            "schema": intake_module.DISPOSITION_SCHEMA, "ledger": self.ledger, "council": dict(COUNCIL),
            "pairs": 1140, "pairs_sha256": COUNCIL_PAIRS, "cases_sha256": COUNCIL_CASES,
            "dispositions": [{"pair_id": self.pid(kind, left, right), "a": self.labels[left],
                              "b": self.labels[right], "kind": kind, "final": "distinct",
                              "basis": "round1_unanimous_ge_0.95"}
                             for kind, left, right in self.pairs()],
        }
        self.derive()

    def derive(self) -> None:
        """Recompute ``overlap_pairs`` and the semantic eligibility fields from ``dispositions`` (``a`` is the N label)."""
        overlap = [dict(row) for row in self.disposition["dispositions"] if row["final"] == "overlap"]
        blocked = {row["a"] for row in overlap} | {row["b"] for row in overlap if row["kind"] == "internal"}
        candidates = {self.labels[commitment] for commitment in self.candidates}
        self.disposition["overlap_pairs"] = sorted(overlap, key=lambda row: row["pair_id"])
        self.disposition["eligible"] = sorted(candidates - blocked)
        self.disposition["ineligible"] = sorted(candidates & blocked)
        self.disposition["eligible_count"] = len(candidates - blocked)

    def row(self, pair: str) -> dict[str, Any]:
        return next(row for row in self.disposition["dispositions"] if row["pair_id"] == pair)

    def mark(self, pair: str, final: str, basis: str = "round2+prompter") -> None:
        self.row(pair).update(final=final, basis=basis)
        self.derive()

    def _record(self, tag: str, number: int, binding: str, data: bytes, eligible: bool) -> dict[str, Any]:
        name = f"{tag}-{number}.txt"
        (self.bodies / name).write_bytes(data)
        return {"binding": binding, "path": f"fixture/{tag}/{number}.txt", "eligible": eligible, "body": name}

    def pairs(self) -> list[tuple[str, str, str]]:
        historic = [("historical", left, right) for left in self.candidates for right in self.historical]
        return historic + [("internal", left, right) for left, right in combinations(self.candidates, 2)]

    def pid(self, kind: str, left: str, right: str) -> str:
        return expected_pair_id(self.ledger, kind, left, right)

    def hpid(self, candidate: int, historical: int) -> str:
        return self.pid("historical", self.cands[candidate], self.hists[historical])

    def ipid(self, first: int, second: int) -> str:
        left, right = sorted((self.cands[first], self.cands[second]))
        return self.pid("internal", left, right)

    def case(self, commitment: str) -> dict[str, Any]:
        return self.screen["cases"][commitment]

    def inputs(self, *, expected_ledger: str | None = None) -> attestation.AttestationInputs:
        return attestation.AttestationInputs(self.pending_raw, self.inventory_raw, self.history_raw,
                                             canon(self.screen), self.bodies, expected_ledger or self.ledger,
                                             PROTOCOL, sha(canon(self.screen)))

    def attest(self) -> attestation.Attestation:
        with generated_census():
            return attestation.attest(self.inputs())

    def statuses(self) -> dict[str, dict[str, str]]:
        return json.loads(self.attest().raw)["pairs"]

    def intake(self, *, attestation_raw: bytes | None = None,
               disposition_sha256: str | None = None) -> intake_module.Intake:
        raw = canon(self.disposition)
        with generated_census():
            return self._intake(raw, attestation_raw, disposition_sha256)

    def _intake(self, raw: bytes, attestation_raw: bytes | None,
                disposition_sha256: str | None) -> intake_module.Intake:
        return intake_module.intake(
            self.inputs(), attestation=attestation_raw if attestation_raw is not None else self.attest().raw,
            disposition=raw, label_map=canon(self.label_map),
            expected_disposition_sha256=disposition_sha256 or sha(raw),
            expected_council_cases_sha256=COUNCIL_CASES)


def refused(code: str, action: Any) -> None:
    with pytest.raises(SupplementError) as caught:
        action()
    assert str(caught.value) == code


def tampered(raw: bytes, pair: str, field: str, value: str) -> bytes:
    document = json.loads(raw)
    assert document["pairs"][pair][field] != value
    document["pairs"][pair][field] = value
    return canon(document)
