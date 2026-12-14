"""W2 council intake: council disposition v1 to pair ledger v2 (ADR 0240 decisions 4 and 5; W2-BUILD-2).

The intake joins three things, and trusts none of them on its own:

- the council disposition ``cloe-w2-council-overlap-disposition-v1``, authenticated by its pinned digest, the
  pending-ledger digest it binds (``ledger``) and the pinned council case-file digest (``cases_sha256``). Its top-level
  keys are exactly ``schema``, ``ledger``, ``council`` (an object of exactly three entries, member name to model and
  effort, both non-empty strings; values need not be distinct; never printed or carried; W2-BUILD-2C),
  ``pairs`` (the integer 1140, equal to the length of ``dispositions``), ``dispositions``, ``overlap_pairs``,
  ``eligible``, ``ineligible``, ``eligible_count``, ``pairs_sha256`` and ``cases_sha256``. Every row of
  ``dispositions`` and ``overlap_pairs`` is exactly ``{"pair_id", "a", "b", "kind", "final", "basis"}``, with
  ``final`` in ``distinct``/``overlap`` and ``basis`` one of ``COUNCIL_BASES``: ``round1_unanimous_ge_0.95``,
  ``round2+prompter``, ``round2+maintainer`` or ``referred+maintainer`` (the last two added by W2-SUPP-3 for the
  supplement council's maintainer and referral routes, ADR 0242 decision 3; appended, so earlier indices keep their
  meaning). The same reader takes the composed disposition of attempt 3 (W2 supplement spec, "Compose").
  ``overlap_pairs``, keyed by ``pair_id`` and compared without regard to order, must equal the ``dispositions`` rows
  whose ``final`` is ``overlap``. ``pairs_sha256`` digests the council's pairs file, which the intake does not read:
  only its form is checked, and it is carried into pair ledger v2 as ``council_pairs_sha256``;
- the custodian's label map ``cloe-w2-council-label-map-v1``: ``{"schema", "pending_ledger_sha256",
  "council_cases_sha256", "entries": [{"label", "commitment"}, ...]}``. It must declare the pinned council case-file
  digest and be injective in both directions over exactly the ledger's 60 commitments, spelled exactly as the ledger
  spells them (prefixed or bare; never respelled);
- the source attestation v2, which is rebuilt from its inputs and must match byte for byte.

**Pair identities.** A label's class is its first character: ``N`` for a candidate, ``H`` for a historical case. A
``historical`` row must carry one ``N`` and one ``H`` label and an ``internal`` row two ``N`` labels. Row order is
not trusted: the labels ``a`` and ``b`` are mapped to commitments and put into ledger order (the candidate before the
historical case; two candidates in sorted order), the ledger-order candidate must carry an ``N`` label and the other
commitment an ``H`` label (historical) or an ``N`` label (internal), and the ``pair_id`` is recomputed under the ADR
0240 decision 5 rule. The disposition's identifier set must equal the ledger's, and every row's identifier must equal
its recomputed one, so a missing, extra, duplicate or substituted identifier is refused.

**Eligibility.** Two derivations are kept apart. The council-agreement check uses ``semantic`` alone: a candidate is
semantically eligible when no ``overlap`` row involves it, and the disposition's ``eligible``, ``ineligible`` and
``eligible_count`` must agree with that set. The intake's own eligible set, which feeds the step F gate, also requires
``exact`` and ``near_source`` to be ``distinct`` on every pair involving the candidate. The CLI prints both counts.

**Output.** Pair ledger v2 ``cloe-w2-matched-pair-ledger-v2`` carries the six input digests, the council's
``council_pairs_sha256`` and, per pair, ``semantic`` (the council's single ``final`` verdict, so only ``distinct`` or
``overlap``), ``exact`` and ``near_source``. The CLI writes the ledger exclusively (mode 0600) and prints commitments
and aggregate counts only.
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
    is_pair_id,
    pair_id,
    tool_sha256 as attestation_tool_sha256,
    verify_attestation,
)
from retrieval_evaluation_w2_source_screen import BASES, PairStatus
from retrieval_supplement_primitives import (
    canonical_bytes,
    check_keys,
    digest_bytes,
    fail,
    is_digest,
    require,
    strict_json,
)

PAIR_LEDGER_SCHEMA = "cloe-w2-matched-pair-ledger-v2"
DISPOSITION_SCHEMA = "cloe-w2-council-overlap-disposition-v1"
LABEL_MAP_SCHEMA = "cloe-w2-council-label-map-v1"
APPROVED_DISPOSITION_SHA256 = "sha256:5c29069f6deaf768f2dd126876cda061d03c79d184fe7dcf42093143a3fc5ff1"
APPROVED_COUNCIL_CASES_SHA256 = "sha256:3a80ed9584d47dc2c78911f90a3e5b1c1de8946d119b419f88f7eb763f146128"
DISPOSITION_FIELDS: tuple[str, ...] = ("schema", "ledger", "council", "pairs", "overlap_pairs", "ineligible",
                                       "eligible", "eligible_count", "pairs_sha256", "cases_sha256", "dispositions")
ROW_FIELDS: tuple[str, ...] = ("pair_id", "a", "b", "kind", "final", "basis")
COUNCIL_FINALS: tuple[str, ...] = ("distinct", "overlap")
COUNCIL_BASES: tuple[str, ...] = ("round1_unanimous_ge_0.95", "round2+prompter", "round2+maintainer",
                                  "referred+maintainer")
COUNCIL_MEMBERS = 3
CANDIDATE_LABEL_PREFIX = "N"
HISTORICAL_LABEL_PREFIX = "H"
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


@dataclass(frozen=True)
class Disposition:
    """The council's ``final`` verdict and ``basis`` per ledger pair, its pairs-file digest, its semantic-only
    eligible set and its member map (``compose`` carries ``basis`` and compares members; W2-SUPP-3)."""

    verdicts: dict[tuple[str, str, str], str]
    pairs_sha256: str
    semantic_eligible: tuple[str, ...]
    bases: dict[tuple[str, str, str], str]
    council: dict[str, str]


def _row(value: object, label: str) -> dict[str, Any]:
    row = check_keys(value, ROW_FIELDS, label)
    require(is_pair_id(row["pair_id"]) and row["kind"] in KINDS and type(row["a"]) is str
            and type(row["b"]) is str, "w2_intake:disposition_row_shape")
    require(row["final"] in COUNCIL_FINALS, "w2_intake:disposition_final")
    require(row["basis"] in COUNCIL_BASES, "w2_intake:disposition_basis")
    return row


def _label_set(value: object, code: str) -> set[str]:
    if not isinstance(value, list):
        fail(code)
    require(all(type(item) is str for item in value) and len(set(value)) == len(value), code)
    return set(value)


def _pair(row: dict[str, Any], ledger: PendingLedger, labels: dict[str, str],
          names: dict[str, str]) -> tuple[str, str, str]:
    """Map a row's labels to its ledger pair, checking label classes before and after ledger ordering."""
    kind, a, b = row["kind"], row["a"], row["b"]
    require(a in labels and b in labels, "w2_intake:unknown_label")
    other = HISTORICAL_LABEL_PREFIX if kind == "historical" else CANDIDATE_LABEL_PREFIX
    require(sorted((a[:1], b[:1])) == sorted((CANDIDATE_LABEL_PREFIX, other)), "w2_intake:pair_kind_label")
    first, second = _ledger_order(kind, labels[a], labels[b], ledger)
    require(names[first].startswith(CANDIDATE_LABEL_PREFIX) and names[second].startswith(other),
            "w2_intake:pair_kind_label")
    require(pair_id(ledger.sha256, kind, first, second) == row["pair_id"], "w2_intake:pair_id_mismatch")
    return kind, first, second


def read_disposition(raw: bytes, ledger: PendingLedger, labels: dict[str, str], *, expected_sha256: str,
                     expected_council_cases_sha256: str) -> Disposition:
    """Read the council disposition exactly, recomputing every pair identity and the semantic eligible set."""
    require(digest_bytes(raw) == expected_sha256, "w2_intake:disposition_digest")
    document = check_keys(strict_json(raw, maximum_bytes=MAX_JSON_BYTES), DISPOSITION_FIELDS, "w2_intake:disposition")
    require(document["schema"] == DISPOSITION_SCHEMA, "w2_intake:disposition_schema")
    require(document["ledger"] == ledger.sha256, "w2_intake:disposition_ledger")
    require(document["cases_sha256"] == expected_council_cases_sha256, "w2_intake:disposition_council_cases")
    council = document["council"]
    require(isinstance(council, dict) and len(council) == COUNCIL_MEMBERS
            and all(type(name) is str and name and type(member) is str and member
                    for name, member in council.items()),
            "w2_intake:disposition_council")
    require(is_digest(document["pairs_sha256"]), "w2_intake:disposition_pairs_sha256")
    rows = document["dispositions"]
    if not isinstance(rows, list):
        fail("w2_intake:disposition_shape")
    count = document["pairs"]
    require(type(count) is int and count == len(rows) == PAIRS, "w2_intake:disposition_pairs_count")
    checked = [_row(value, "w2_intake:disposition_row") for value in rows]
    claimed = [row["pair_id"] for row in checked]
    require(len(set(claimed)) == len(claimed), "w2_intake:duplicate_pair_id")
    require(set(claimed) == {pair_id(ledger.sha256, *pair) for pair in ledger.pairs()}, "w2_intake:pair_id_census")
    names = {commitment: label for label, commitment in labels.items()}
    keyed_rows = {_pair(row, ledger, labels, names): row for row in checked}
    require(len(keyed_rows) == PAIRS, "w2_intake:pair_id_census")
    verdicts = {pair: row["final"] for pair, row in keyed_rows.items()}
    overlaps = document["overlap_pairs"]
    if not isinstance(overlaps, list):
        fail("w2_intake:overlap_pairs_shape")
    keyed: dict[str, dict[str, Any]] = {}
    for value in overlaps:
        row = _row(value, "w2_intake:overlap_row")
        require(row["pair_id"] not in keyed, "w2_intake:overlap_pairs_duplicate")
        keyed[row["pair_id"]] = row
    require(keyed == {row["pair_id"]: row for row in checked if row["final"] == "overlap"},
            "w2_intake:overlap_pairs_mismatch")
    blocked: set[str] = set()
    for (kind, first, second), final in verdicts.items():
        if final == "overlap":
            blocked.update((first,) if kind == "historical" else (first, second))
    semantic = tuple(sorted(set(ledger.candidates) - blocked))
    eligible = {names[commitment] for commitment in semantic}
    require(_label_set(document["eligible"], "w2_intake:disposition_eligible") == eligible,
            "w2_intake:disposition_eligible")
    require(_label_set(document["ineligible"], "w2_intake:disposition_ineligible")
            == {names[commitment] for commitment in ledger.candidates} - eligible, "w2_intake:disposition_ineligible")
    eligible_count = document["eligible_count"]
    require(type(eligible_count) is int and eligible_count == len(semantic), "w2_intake:disposition_eligible_count")
    return Disposition(verdicts, document["pairs_sha256"], semantic,
                       {pair: row["basis"] for pair, row in keyed_rows.items()}, dict(council))


@dataclass(frozen=True)
class Intake:
    """The emitted pair ledger v2 and its aggregates."""

    raw: bytes
    source_attestation_sha256: str
    basis: dict[str, int]
    eligible: int
    semantic_eligible: int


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


def pair_ledger_document(ledger: PendingLedger, council: Disposition, statuses: dict[tuple[str, str, str], PairStatus],
                         *, disposition: bytes, attestation: bytes) -> dict[str, Any]:
    """Pair ledger v2 from the council's verdicts and the attested statuses, keyed by ledger pair."""
    verdicts = council.verdicts
    require(set(verdicts) == set(statuses), "w2_intake:attestation_census")

    def row(pair: tuple[str, str, str]) -> dict[str, str]:
        status = statuses[pair]
        return {"semantic": verdicts[pair], "exact": status.exact, "near_source": status.near_source}

    historic: dict[str, dict[str, dict[str, str]]] = {left: {} for left in ledger.candidates}
    internal: dict[str, dict[str, str]] = {}
    for kind, left, right in ledger.pairs():
        if kind == "historical":
            historic[left][right] = row((kind, left, right))
        else:
            internal[f"{left}/{right}"] = row((kind, left, right))
    return {
        "schema": PAIR_LEDGER_SCHEMA,
        "inventory_sha256": ledger.inventory_sha256,
        "history_sha256": ledger.history_sha256,
        "pending_ledger_sha256": ledger.sha256,
        "protocol_sha256": ledger.protocol_sha256,
        "council_disposition_sha256": digest_bytes(disposition),
        "council_pairs_sha256": council.pairs_sha256,
        "source_attestation_sha256": digest_bytes(attestation),
        "historic_pairs": historic,
        "internal_pairs": internal,
    }


def intake(inputs: AttestationInputs, *, attestation: bytes, disposition: bytes, label_map: bytes,
           expected_disposition_sha256: str, expected_council_cases_sha256: str) -> Intake:
    """Verify the attestation, read the label map and disposition, and build pair ledger v2."""
    attested = verify_attestation(attestation, inputs)
    ledger = attested.ledger
    labels = read_label_map(label_map, ledger, expected_council_cases_sha256=expected_council_cases_sha256)
    council = read_disposition(disposition, ledger, labels, expected_sha256=expected_disposition_sha256,
                               expected_council_cases_sha256=expected_council_cases_sha256)
    statuses = {pair: status for pair, (_, status) in attested.pairs.items()}
    document = pair_ledger_document(ledger, council, statuses, disposition=disposition, attestation=attestation)
    attestation_sha256 = digest_bytes(attestation)
    return Intake(canonical_bytes(document, ascii_only=True), attestation_sha256,
                  {basis: attested.census[basis] for basis in BASES}, len(eligible_candidates(document)),
                  len(council.semantic_eligible))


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
            "semantic_eligible": result.semantic_eligible,
            "source_attestation_sha256": result.source_attestation_sha256,
            "tool_sha256": tool_sha256(),
        }

    return run_bounded(program, action)


if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
