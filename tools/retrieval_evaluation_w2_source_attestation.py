"""W2 source overlap attestation v2 (ADR 0240 decision 4; W2 successor build spec, W2-BUILD-2).

The attestation gives every one of the 1,140 pending-ledger pairs an ``exact`` status, a ``near_source`` status and a
``basis`` under the rules of ``retrieval_evaluation_w2_source_screen``. It is the lower layer of the W2 council
intake, which rebuilds it byte for byte before it trusts it. All inputs are explicit and digest-bound:

- the pending ledger ``cloe-w2-local-pending-overlap-ledger-v1`` (pinned digest and protocol, 24 x 36 census);
- the inventory and the history, each bound by the digest the pending ledger records. Their descriptor commitments
  must equal the ledger's 24 candidates and 36 historical cases (24 calibration plus 12 exposed held-out);
- the custodian's body-screen inputs and body root. Each candidate's screened bodies must equal the bodies its
  inventory row yields under the prior screen's rule (eligible ``core`` or ``companion`` records in its selected
  bindings).

A commitment is bare lowercase 64-hex or ``sha256:`` plus lowercase 64-hex (W2-BUILD-2B): the real ledger spells the
36 historical cases with the prefix and the 24 candidates bare. Commitments are carried verbatim through every reader
and into every pair identifier and output; two commitments with the same hex are refused as aliases. Pair
identifiers are always bare hex.

The screen inputs must hash to the caller's ``expected_screen_inputs_sha256`` (``w2_attestation:screen_inputs_digest``;
W2 supplement spec, "Screen-inputs pin"). The CLI pin ``APPROVED_SCREEN_INPUTS_SHA256`` is ``None`` until W2-SUPP-P1
sets it, and while it is ``None`` ``inputs_from`` refuses ``w2_attestation:screen_inputs_unpinned``.

The ``body_screen`` census must be exactly 825. The attestation records the screen parameters and ``tool_sha256``,
the digest of the module set the rules live in. The CLI writes it exclusively (mode 0600) and prints one canonical
JSON line of commitments and counts. A refusal prints a bounded code to standard error and exits 2.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
from itertools import combinations, product
import os
from pathlib import Path
import re
from typing import Any

import retrieval_evaluation_w2_bounded_cli as bounded_cli
from retrieval_evaluation_w2_bounded_cli import (
    MAX_JSON_BYTES,
    directory,
    parser,
    read_input,
    run_bounded,
    source_set_sha256,
    write_exclusive,
)
import retrieval_evaluation_w2_source_screen as source_screen
from retrieval_evaluation_w2_source_screen import (
    BASES,
    BODY_BINDINGS,
    SCREEN_PARAMETERS,
    STATUSES,
    PairStatus,
    classify,
    read_screen_inputs,
    screen_text,
)
import retrieval_supplement_primitives as primitives
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, fail, is_digest, require, strict_json

ATTESTATION_SCHEMA = "cloe-w2-source-overlap-attestation-v2"
PENDING_LEDGER_SCHEMA = "cloe-w2-local-pending-overlap-ledger-v1"
PENDING_LEDGER_STATUS = "semantic_judgment_pending"
APPROVED_PENDING_LEDGER_SHA256 = "sha256:714532d46fab5fa8453dd0134d8335ffb41d721bfd57047842d13ead04c1894e"
APPROVED_PROTOCOL_SHA256 = "sha256:01650a1917e07da32f5c3e84c2ed8da3a466c17ab957cf3f038fff8152f89383"
# The body-screen inputs digest; W2-SUPP-P1 pins it from the ``screen-inputs`` output (W2 supplement spec, R8).
APPROVED_SCREEN_INPUTS_SHA256: str | None = "sha256:7a8d18fffcea6c0f107251accc4fc58c26776833684925d6a5914d36c9686648"
TOOL_FILES: tuple[str, ...] = (__file__, source_screen.__file__, bounded_cli.__file__, primitives.__file__)

CANDIDATES = 24
CALIBRATION = 24
EXPOSED_HELDOUT = 12
HISTORICAL = CALIBRATION + EXPOSED_HELDOUT
HISTORICAL_PAIRS = CANDIDATES * HISTORICAL
INTERNAL_PAIRS = CANDIDATES * (CANDIDATES - 1) // 2
PAIRS = HISTORICAL_PAIRS + INTERNAL_PAIRS
BODY_SCREEN_PAIRS = 730
KINDS: tuple[str, ...] = ("historical", "internal")

COMMITMENT_PREFIX = "sha256:"
_PAIR_ID = re.compile(r"\A[0-9a-f]{64}\Z")
_COMMITMENT = re.compile(r"\A(?:sha256:)?[0-9a-f]{64}\Z")


def tool_sha256() -> str:
    """The attestation tool's source digest over its module set, recorded in every attestation."""
    return source_set_sha256(*TOOL_FILES)


def is_commitment(value: object) -> bool:
    """True for a case commitment: bare lowercase 64-hex, or ``sha256:`` and lowercase 64-hex (W2-BUILD-2B).

    A commitment is an opaque string carried verbatim: it is never stripped, prefixed or otherwise normalized.
    """
    return type(value) is str and _COMMITMENT.match(value) is not None


def is_pair_id(value: object) -> bool:
    """True for a pair identifier, which is always bare lowercase 64-hex."""
    return type(value) is str and _PAIR_ID.match(value) is not None


def _commitment_hex(commitment: str) -> str:
    """The hex part of a commitment, used only to refuse aliases; never an identity."""
    return commitment.removeprefix(COMMITMENT_PREFIX)


def descriptor_commitment(row: object) -> str:
    """The draft descriptor commitment: SHA-256 hex of the 8-byte length prefix and the canonical ASCII row."""
    raw = canonical_bytes(row, ascii_only=True)
    return hashlib.sha256(len(raw).to_bytes(8, "big") + raw).hexdigest()


def pair_id(ledger_sha256: str, kind: str, left: str, right: str) -> str:
    """ADR 0240 decision 5: lowercase hex SHA-256 of ``{"ledger": <digest>, "pair": [kind, left, right]}``.

    ``left`` and ``right`` are hashed exactly as the pending ledger spells them, prefixed or bare.
    """
    require(is_digest(ledger_sha256) and kind in KINDS and is_commitment(left) and is_commitment(right),
            "w2_attestation:pair_id_input")
    return hashlib.sha256(canonical_bytes({"ledger": ledger_sha256, "pair": [kind, left, right]})).hexdigest()


@dataclass(frozen=True)
class PendingLedger:
    """The pending ledger's commitments, in ledger order (sorted candidates, then sorted historical cases)."""

    sha256: str
    protocol_sha256: str
    inventory_sha256: str
    history_sha256: str
    candidates: tuple[str, ...]
    historical: tuple[str, ...]

    def pairs(self) -> tuple[tuple[str, str, str], ...]:
        """Every ``(kind, left, right)`` in ledger order: historical pairs, then internal pairs."""
        historic = tuple(("historical", left, right) for left, right in product(self.candidates, self.historical))
        internal = tuple(("internal", left, right) for left, right in combinations(self.candidates, 2))
        return historic + internal


def read_pending_ledger(raw: bytes, *, expected_sha256: str, expected_protocol_sha256: str) -> PendingLedger:
    """Authenticate the pending ledger by digest and check its schema, protocol and 24 x 36 pair census."""
    digest = digest_bytes(raw)
    require(digest == expected_sha256, "w2_attestation:pending_ledger_digest")
    ledger = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
    require(isinstance(ledger, dict), "w2_attestation:pending_ledger_shape")
    require(ledger.get("schema") == PENDING_LEDGER_SCHEMA and ledger.get("status") == PENDING_LEDGER_STATUS,
            "w2_attestation:pending_ledger_schema")
    require(ledger.get("protocol_sha256") == expected_protocol_sha256, "w2_attestation:pending_ledger_protocol")
    require(is_digest(ledger.get("inventory_sha256")) and is_digest(ledger.get("history_sha256")),
            "w2_attestation:pending_ledger_shape")
    historic = ledger.get("historic_pairs")
    internal = ledger.get("internal_pairs")
    require(isinstance(historic, dict) and isinstance(internal, dict), "w2_attestation:pending_ledger_shape")
    candidates = tuple(sorted(historic))
    rows = [row for row in historic.values() if isinstance(row, dict)]
    require(len(rows) == len(historic) and rows, "w2_attestation:pending_ledger_census")
    historical = tuple(sorted(rows[0]))
    require(len(candidates) == CANDIDATES and all(map(is_commitment, candidates))
            and len(historical) == HISTORICAL and all(map(is_commitment, historical))
            and not set(candidates) & set(historical)
            and all(set(row) == set(historical) for row in rows)
            and set(internal) == {"/".join(pair) for pair in combinations(candidates, 2)},
            "w2_attestation:pending_ledger_census")
    require(len({_commitment_hex(value) for value in candidates + historical}) == CANDIDATES + HISTORICAL,
            "w2_attestation:commitment_alias")
    return PendingLedger(digest, expected_protocol_sha256, ledger["inventory_sha256"], ledger["history_sha256"],
                         candidates, historical)


def read_inventory(raw: bytes, ledger: PendingLedger) -> dict[str, dict[str, Any]]:
    """Candidate rows by descriptor commitment; the digest and commitments must be the pending ledger's."""
    require(digest_bytes(raw) == ledger.inventory_sha256, "w2_attestation:inventory_digest")
    inventory = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
    rows = inventory.get("candidates") if isinstance(inventory, dict) else None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        fail("w2_attestation:inventory_shape")
    by_commitment = {descriptor_commitment(row): row for row in rows}
    require(len(rows) == CANDIDATES and len(by_commitment) == CANDIDATES
            and set(by_commitment) == set(ledger.candidates), "w2_attestation:inventory_ledger")
    return by_commitment


def read_history(raw: bytes, ledger: PendingLedger) -> None:
    """Check that the history's digest and its 24 + 12 commitments are the pending ledger's."""
    require(digest_bytes(raw) == ledger.history_sha256, "w2_attestation:history_digest")
    history = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
    require(isinstance(history, dict), "w2_attestation:history_shape")
    calibration = history.get("calibration")
    exposed = history.get("exposed_heldout")
    if not (isinstance(calibration, list) and isinstance(exposed, list)
            and all(map(is_commitment, calibration)) and all(map(is_commitment, exposed))):
        fail("w2_attestation:history_shape")
    together = calibration + exposed
    require(len(calibration) == CALIBRATION and len(exposed) == EXPOSED_HELDOUT
            and len(set(together)) == HISTORICAL and set(together) == set(ledger.historical),
            "w2_attestation:history_ledger")


def inventory_screen_digests(row: Mapping[str, Any]) -> list[str]:
    """Sorted body digests of a candidate row's eligible records under the prior screen's rule.

    As in the drafts, ``content`` is read only for eligible ``core`` or ``companion`` records in selected bindings.
    """
    records = row.get("source_records")
    selected = row.get("selected_bindings")
    if not (isinstance(records, list) and isinstance(selected, list)):
        fail("w2_attestation:inventory_row")
    digests = []
    for record in records:
        require(isinstance(record, dict) and type(record.get("binding")) is str and type(record.get("role")) is str,
                "w2_attestation:inventory_row")
        if record["binding"] in BODY_BINDINGS and record["binding"] in selected and record["role"] == "eligible":
            require(type(record.get("content")) is str, "w2_attestation:inventory_row")
            raw = record["content"].encode("utf-8")
            if screen_text(raw) is not None:
                digests.append(digest_bytes(raw))
    return sorted(digests)


@dataclass(frozen=True)
class AttestationInputs:
    """Everything the attestation is a function of; the digests are explicit so callers state their pins."""

    pending_ledger: bytes
    inventory: bytes
    history: bytes
    screen_inputs: bytes
    body_root: Path
    expected_pending_ledger_sha256: str
    expected_protocol_sha256: str
    expected_screen_inputs_sha256: str


@dataclass(frozen=True)
class Attestation:
    """A built attestation: its canonical bytes, the pending ledger, and pair statuses keyed by ledger pair."""

    raw: bytes
    ledger: PendingLedger
    pairs: dict[tuple[str, str, str], tuple[str, PairStatus]]
    census: dict[str, int]


def attest(inputs: AttestationInputs) -> Attestation:
    """Build attestation v2 from the explicit inputs, refusing any census or binding violation."""
    ledger = read_pending_ledger(inputs.pending_ledger, expected_sha256=inputs.expected_pending_ledger_sha256,
                                 expected_protocol_sha256=inputs.expected_protocol_sha256)
    inventory = read_inventory(inputs.inventory, ledger)
    read_history(inputs.history, ledger)
    require(digest_bytes(inputs.screen_inputs) == inputs.expected_screen_inputs_sha256,
            "w2_attestation:screen_inputs_digest")
    cases = read_screen_inputs(inputs.screen_inputs, ledger_sha256=ledger.sha256,
                               commitments=frozenset(ledger.candidates + ledger.historical),
                               body_root=inputs.body_root)
    for commitment, row in inventory.items():
        screened = sorted(record.raw_digest for record in cases[commitment].screened if record.raw_digest)
        require(screened == inventory_screen_digests(row), "w2_attestation:candidate_bodies")
    pairs: dict[tuple[str, str, str], tuple[str, PairStatus]] = {}
    for kind, left, right in ledger.pairs():
        pairs[kind, left, right] = (pair_id(ledger.sha256, kind, left, right), classify(cases[left], cases[right]))
    ids = {identifier for identifier, _ in pairs.values()}
    require(len(pairs) == PAIRS and len(ids) == PAIRS, "w2_attestation:pair_census")
    bases = Counter(status.basis for _, status in pairs.values())
    census = {
        "pairs": PAIRS, "historical_pairs": HISTORICAL_PAIRS, "internal_pairs": INTERNAL_PAIRS,
        **{basis: bases[basis] for basis in BASES},
    }
    require(census["body_screen"] == BODY_SCREEN_PAIRS, "w2_attestation:body_screen_census")
    bodies = {commitment: [record.raw_digest for record in case.records] for commitment, case in sorted(cases.items())}
    document = {
        "schema": ATTESTATION_SCHEMA,
        "ledger": ledger.sha256,
        "inventory_sha256": ledger.inventory_sha256,
        "history_sha256": ledger.history_sha256,
        "screen_inputs_sha256": digest_bytes(inputs.screen_inputs),
        "bodies_sha256": digest_bytes(canonical_bytes(bodies, ascii_only=True)),
        "tool_sha256": tool_sha256(),
        "screen": SCREEN_PARAMETERS,
        "census": census,
        "pairs": {identifier: status.to_dict() for identifier, status in sorted(pairs.values())},
    }
    return Attestation(canonical_bytes(document, ascii_only=True), ledger, pairs, census)


def build_attestation(inputs: AttestationInputs) -> bytes:
    """The canonical ASCII attestation v2 bytes."""
    return attest(inputs).raw


def verify_attestation(raw: bytes, inputs: AttestationInputs) -> Attestation:
    """Rebuild the attestation from ``inputs`` and require byte equality, so no status can be edited."""
    rebuilt = attest(inputs)
    require(raw == rebuilt.raw, "w2_attestation:mismatch")
    return rebuilt


def status_counts(attestation: Attestation) -> dict[str, Any]:
    """Aggregate counts only: basis census and per-status totals."""
    statuses = [status for _, status in attestation.pairs.values()]
    return {
        "basis": {basis: attestation.census[basis] for basis in BASES},
        "exact": {name: sum(status.exact == name for status in statuses) for name in STATUSES},
        "near_source": {name: sum(status.near_source == name for status in statuses) for name in STATUSES},
        "pairs": attestation.census["pairs"],
    }


ATTESTATION_OPTIONS = ("pending-ledger", "inventory", "history", "screen-inputs", "body-root")


def inputs_from(arguments: argparse.Namespace) -> AttestationInputs:
    """Read the attestation inputs the CLI names, against this module's pinned ledger, protocol and screen digests."""
    screen_pin = APPROVED_SCREEN_INPUTS_SHA256
    if screen_pin is None:
        fail("w2_attestation:screen_inputs_unpinned")
    return AttestationInputs(
        read_input(arguments.pending_ledger), read_input(arguments.inventory), read_input(arguments.history),
        read_input(arguments.screen_inputs), directory(arguments.body_root),
        APPROVED_PENDING_LEDGER_SHA256, APPROVED_PROTOCOL_SHA256, screen_pin,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Build the attestation from explicit paths, write it exclusively, and print commitments and counts only."""
    program = "retrieval_evaluation_w2_source_attestation"

    def action() -> dict[str, Any]:
        arguments = parser(program, (*ATTESTATION_OPTIONS, "output")).parse_args(argv)
        attestation = attest(inputs_from(arguments))
        write_exclusive(arguments.output, attestation.raw)
        return {
            "attestation_sha256": digest_bytes(attestation.raw),
            "tool_sha256": tool_sha256(),
            **status_counts(attestation),
        }

    return run_bounded(program, action)


if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
