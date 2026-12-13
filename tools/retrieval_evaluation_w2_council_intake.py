"""W2 council intake: council disposition v1 to pair ledger v2 (ADR 0240 decisions 4 and 5; W2-BUILD-2).

The intake joins three things, and trusts none of them on its own:

- the council disposition ``cloe-w2-council-overlap-disposition-v1``, authenticated by its pinned digest and by the
  pending-ledger digest it binds. It is read as ``{"schema", "ledger", "pairs": [row, ...]}``, where each row is
  exactly ``{"pair_id", "kind", "left", "right", "final", "basis"}``; other top-level fields of the pinned document are
  not read. ``basis`` is carried by the council and is not interpreted here;
- the custodian's label map ``cloe-w2-council-label-map-v1``: ``{"schema", "pending_ledger_sha256",
  "council_cases_sha256", "entries": [{"label", "commitment"}, ...]}``. It must declare the pinned council case-file
  digest and be injective in both directions over exactly the ledger's 60 commitments;
- the source attestation v2, which is rebuilt from its inputs and must match byte for byte.

**Pair identities.** Each row's labels are mapped to commitments, put into ledger order (the candidate before the
historical case; two candidates in sorted order), and the ``pair_id`` is recomputed under the ADR 0240 decision 5
rule. The disposition's identifier set must equal the ledger's, and every row's identifier must equal its recomputed
one, so a missing, extra, duplicate or substituted identifier is refused.

**Output.** Pair ledger v2 ``cloe-w2-matched-pair-ledger-v2`` carries the six input digests and, per pair,
``semantic`` (the council's single ``final`` verdict), ``exact`` and ``near_source``. A candidate is eligible only
when every pair involving it is ``distinct`` on all three. The CLI writes the ledger exclusively (mode 0600) and
prints commitments and aggregate counts only.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import os
from typing import Any

from retrieval_evaluation_w2_bounded_cli import (
    MAX_JSON_BYTES,
    parser,
    read_input,
    run_bounded,
    source_set_sha256,
    write_exclusive,
)
import retrieval_evaluation_w2_source_attestation as source_attestation
from retrieval_evaluation_w2_source_attestation import (
    ATTESTATION_OPTIONS,
    KINDS,
    PAIRS,
    AttestationInputs,
    PendingLedger,
    inputs_from,
    is_commitment,
    pair_id,
    tool_sha256 as attestation_tool_sha256,
    verify_attestation,
)
from retrieval_evaluation_w2_source_screen import BASES, STATUSES
from retrieval_supplement_primitives import (
    canonical_bytes,
    check_keys,
    digest_bytes,
    fail,
    require,
    strict_json,
)

PAIR_LEDGER_SCHEMA = "cloe-w2-matched-pair-ledger-v2"
DISPOSITION_SCHEMA = "cloe-w2-council-overlap-disposition-v1"
LABEL_MAP_SCHEMA = "cloe-w2-council-label-map-v1"
APPROVED_DISPOSITION_SHA256 = "sha256:5c29069f6deaf768f2dd126876cda061d03c79d184fe7dcf42093143a3fc5ff1"
APPROVED_COUNCIL_CASES_SHA256 = "sha256:3a80ed9584d47dc2c78911f90a3e5b1c1de8946d119b419f88f7eb763f146128"
ROW_FIELDS: tuple[str, ...] = ("pair_id", "kind", "left", "right", "final", "basis")
MAX_LABEL_BYTES = 256
PAIR_STATUS_FIELDS: tuple[str, ...] = ("semantic", "exact", "near_source")


def tool_sha256() -> str:
    """The intake's source digest over its module set: this module and the attestation tool's modules."""
    return source_set_sha256(__file__, *source_attestation.TOOL_FILES)


def read_label_map(raw: bytes, ledger: PendingLedger, *, expected_council_cases_sha256: str) -> dict[str, str]:
    """Label to commitment, injective both ways over exactly the ledger's commitments."""
    document = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES),
                          ("schema", "pending_ledger_sha256", "council_cases_sha256", "entries"),
                          "w2_intake:label_map")
    require(document["schema"] == LABEL_MAP_SCHEMA and document["pending_ledger_sha256"] == ledger.sha256,
            "w2_intake:label_map_scope")
    require(document["council_cases_sha256"] == expected_council_cases_sha256, "w2_intake:label_map_council_cases")
    entries = document["entries"]
    if not isinstance(entries, list):
        fail("w2_intake:label_map_shape")
    labels: dict[str, str] = {}
    commitments: set[str] = set()
    for value in entries:
        entry = check_keys(value, ("label", "commitment"), "w2_intake:label_map_entry")
        label, commitment = entry["label"], entry["commitment"]
        require(type(label) is str and label and len(label.encode("utf-8")) <= MAX_LABEL_BYTES
                and is_commitment(commitment), "w2_intake:label_map_shape")
        require(label not in labels, "w2_intake:label_map_label_reused")
        require(commitment not in commitments, "w2_intake:label_map_commitment_reused")
        labels[label] = commitment
        commitments.add(commitment)
    require(commitments == set(ledger.candidates) | set(ledger.historical), "w2_intake:label_map_census")
    return labels


def _ledger_order(kind: str, first: str, second: str, ledger: PendingLedger) -> tuple[str, str]:
    candidates = set(ledger.candidates)
    if kind == "internal":
        require(first in candidates and second in candidates and first != second, "w2_intake:pair_kind")
        return (first, second) if first < second else (second, first)
    historical = set(ledger.historical)
    if first in candidates and second in historical:
        return first, second
    require(second in candidates and first in historical, "w2_intake:pair_kind")
    return second, first


def read_disposition(raw: bytes, ledger: PendingLedger, labels: dict[str, str], *,
                     expected_sha256: str) -> dict[tuple[str, str, str], str]:
    """The council's ``final`` verdict per ledger pair, after recomputing every pair identity."""
    require(digest_bytes(raw) == expected_sha256, "w2_intake:disposition_digest")
    document = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
    if not isinstance(document, dict) or not {"schema", "ledger", "pairs"} <= set(document):
        fail("w2_intake:disposition_shape")
    require(document["schema"] == DISPOSITION_SCHEMA, "w2_intake:disposition_schema")
    require(document["ledger"] == ledger.sha256, "w2_intake:disposition_ledger")
    rows = document["pairs"]
    if not isinstance(rows, list):
        fail("w2_intake:disposition_shape")
    expected = {pair_id(ledger.sha256, *pair): pair for pair in ledger.pairs()}
    require(all(isinstance(row, dict) and type(row.get("pair_id")) is str for row in rows),
            "w2_intake:disposition_row_shape")
    claimed = [row["pair_id"] for row in rows]
    require(len(set(claimed)) == len(claimed), "w2_intake:duplicate_pair_id")
    require(set(claimed) == set(expected), "w2_intake:pair_id_census")
    verdicts: dict[tuple[str, str, str], str] = {}
    for value in rows:
        row = check_keys(value, ROW_FIELDS, "w2_intake:disposition_row")
        require(row["kind"] in KINDS and row["final"] in STATUSES, "w2_intake:disposition_row_shape")
        left, right = row["left"], row["right"]
        require(type(left) is str and type(right) is str, "w2_intake:disposition_row_shape")
        require(left in labels and right in labels, "w2_intake:unknown_label")
        first, second = _ledger_order(row["kind"], labels[left], labels[right], ledger)
        recomputed = pair_id(ledger.sha256, row["kind"], first, second)
        require(recomputed == row["pair_id"], "w2_intake:pair_id_mismatch")
        verdicts[expected[recomputed]] = row["final"]
    require(len(verdicts) == PAIRS, "w2_intake:pair_id_census")
    return verdicts


@dataclass(frozen=True)
class Intake:
    """The emitted pair ledger v2 and its aggregates."""

    raw: bytes
    source_attestation_sha256: str
    basis: dict[str, int]
    eligible: int


def eligible_candidates(ledger_v2: dict[str, Any]) -> tuple[str, ...]:
    """Candidates whose every pair is ``distinct`` on all three statuses (ADR 0240 decisions 4 to 6), sorted."""
    blocked: set[str] = set()

    def clear(row: dict[str, str]) -> bool:
        return all(row[field] == "distinct" for field in PAIR_STATUS_FIELDS)

    historic = ledger_v2["historic_pairs"]
    for candidate, rows in historic.items():
        if not all(clear(row) for row in rows.values()):
            blocked.add(candidate)
    for key, row in ledger_v2["internal_pairs"].items():
        if not clear(row):
            blocked.update(key.split("/"))
    return tuple(sorted(set(historic) - blocked))


def intake(inputs: AttestationInputs, *, attestation: bytes, disposition: bytes, label_map: bytes,
           expected_disposition_sha256: str, expected_council_cases_sha256: str) -> Intake:
    """Verify the attestation, read the label map and disposition, and build pair ledger v2."""
    attested = verify_attestation(attestation, inputs)
    ledger = attested.ledger
    labels = read_label_map(label_map, ledger, expected_council_cases_sha256=expected_council_cases_sha256)
    verdicts = read_disposition(disposition, ledger, labels, expected_sha256=expected_disposition_sha256)
    require(set(verdicts) == set(attested.pairs), "w2_intake:attestation_census")

    def row(pair: tuple[str, str, str]) -> dict[str, str]:
        status = attested.pairs[pair][1]
        return {"semantic": verdicts[pair], "exact": status.exact, "near_source": status.near_source}

    historic: dict[str, dict[str, dict[str, str]]] = {left: {} for left in ledger.candidates}
    internal: dict[str, dict[str, str]] = {}
    for kind, left, right in ledger.pairs():
        if kind == "historical":
            historic[left][right] = row((kind, left, right))
        else:
            internal[f"{left}/{right}"] = row((kind, left, right))
    attestation_sha256 = digest_bytes(attestation)
    document = {
        "schema": PAIR_LEDGER_SCHEMA,
        "inventory_sha256": ledger.inventory_sha256,
        "history_sha256": ledger.history_sha256,
        "pending_ledger_sha256": ledger.sha256,
        "protocol_sha256": ledger.protocol_sha256,
        "council_disposition_sha256": digest_bytes(disposition),
        "source_attestation_sha256": attestation_sha256,
        "historic_pairs": historic,
        "internal_pairs": internal,
    }
    return Intake(canonical_bytes(document, ascii_only=True), attestation_sha256,
                  {basis: attested.census[basis] for basis in BASES}, len(eligible_candidates(document)))


def main(argv: Sequence[str] | None = None) -> int:
    """Build pair ledger v2 from explicit paths, write it exclusively, and print commitments and counts only."""
    program = "retrieval_evaluation_w2_council_intake"

    def action() -> dict[str, Any]:
        options = (*ATTESTATION_OPTIONS, "attestation", "disposition", "label-map", "output")
        arguments = parser(program, options).parse_args(argv)
        inputs = inputs_from(arguments)
        label_map = read_input(arguments.label_map)
        result = intake(inputs, attestation=read_input(arguments.attestation),
                        disposition=read_input(arguments.disposition), label_map=label_map,
                        expected_disposition_sha256=APPROVED_DISPOSITION_SHA256,
                        expected_council_cases_sha256=APPROVED_COUNCIL_CASES_SHA256)
        write_exclusive(arguments.output, result.raw)
        return {
            "attestation_tool_sha256": attestation_tool_sha256(),
            "basis": result.basis,
            "eligible": result.eligible,
            "label_map_sha256": digest_bytes(label_map),
            "pair_ledger_sha256": digest_bytes(result.raw),
            "pairs": PAIRS,
            "screen_inputs_sha256": digest_bytes(inputs.screen_inputs),
            "source_attestation_sha256": result.source_attestation_sha256,
            "tool_sha256": tool_sha256(),
        }

    return run_bounded(program, action)


if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
