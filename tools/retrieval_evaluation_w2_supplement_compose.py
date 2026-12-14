"""W2 supplement ``compose`` and its carried-status precheck (W2-SUPP-3; ADR 0242; W2 supplement spec, "Compose",
"Supplement council"; rulings R2 and R8).

``compose`` writes one council disposition ``cloe-w2-council-overlap-disposition-v1`` over the new pending ledger:
the 801 pairs carried from attempt 2 keep their base verdict, and the 339 judged pairs take the supplement council's.
The council intake then reads it unchanged (run-order S6). The CLI is ``retrieval_evaluation_w2_replacement``'s
``compose`` and ``precheck`` subcommands. This module is deliberately outside the probe tool set
(``retrieval_evaluation_w2_replacement*.py``), so the P1 edit of ``BASE_SOURCE_ATTESTATION_SHA256`` cannot change
``probe_tool_sha256``.

**Pins** (literals here; P1 sets only the attestation pin, and no later phase moves the other two):

- ``BASE_DISPOSITION_SHA256`` and ``BASE_COUNCIL_CASES_SHA256``: attempt 2's council disposition and case file, the
  values that ``APPROVED_DISPOSITION_SHA256`` and ``APPROVED_COUNCIL_CASES_SHA256`` hold before P2 moves them;
- ``BASE_SOURCE_ATTESTATION_SHA256``: attempt 2's attestation v2. It is ``None`` until P1. While it is ``None``,
  ``compose`` and ``precheck`` refuse ``w2_replacement:base_attestation_unpinned`` before reading any input.

The functions take every pin from their caller (``ComposeInputs``, ``PrecheckInputs``); the CLI reads them here, and
the base pending ledger at ``pool.BASE_PENDING_LEDGER_SHA256``, at call time.

**Base attestation.** ``read_base_attestation`` checks, in order: the file's digest is the pin; ``schema`` is
``cloe-w2-source-overlap-attestation-v2``; ``ledger`` is the base pending ledger's digest; the keys of ``pairs`` are
exactly the base ledger's 1,140 pair IDs; and each status is exactly ``{basis, exact, near_source}`` in the screen's
vocabularies. Any failure refuses ``w2_replacement:base_attestation``. It is never rebuilt.

**Precheck (S4).** ``carried_pairs`` reads the new ledger through the new attestation (``verify_attestation``, so the
new pins and the new screen inputs apply). The new ledger must keep the base history and historical cases and exactly
18 base candidates, so 6 are added (``w2_replacement:compose_census``). For each of the 801 pairs that involve no
added candidate, keyed by ``(kind, left, right)``, the base status (looked up by its base ``pair_id``) must equal the
new attestation's (``w2_replacement:carried``).

**Council inputs.** The new label map is read with the intake's ``read_label_map`` against the new ledger and the
digest of the given case file. The case file ``cloe-w2-supplement-council-cases-v1`` must have exactly its keys, its
schema, and the new ledger's, inventory's, history's and screen inputs' digests; ``catalog_sha256`` and
``historical_index_sha256`` must be digests (``w2_replacement:council_cases``). Its ``judged_pairs`` must equal the
list re-derived from the two ledgers and the new labels: every new-ledger pair that involves an added candidate, in
ledger orientation, as ``{pair_id, kind, a, b}``, sorted by ``pair_id`` (``w2_replacement:judged_pairs``). Rendering
the cases is the ``label-map`` verifier's job, not ``compose``'s.

**Supplement pairs** ``cloe-w2-supplement-council-pairs-v1``: exactly ``schema``, ``pending_ledger_sha256``,
``council_cases_sha256``, ``label_map_sha256``, ``instructions_sha256`` (a digest; ``compose`` holds no instructions
file), ``council`` and ``rows``. The three bound digests must be the new ledger's, case file's and label map's.
``rows`` are exactly ``{pair_id, a, b, kind, final, basis}``, ``final`` in ``distinct``/``overlap``, ``basis`` one of
the intake's four ``COUNCIL_BASES``, strictly sorted by ``pair_id`` (all ``w2_replacement:supplement_pairs``).
``council`` must equal the base disposition's member map exactly (``w2_replacement:members``), and the rows'
``(pair_id, kind, a, b)`` must equal ``judged_pairs`` (``w2_replacement:judged_pairs``).

**Composition.** The base pending ledger is authenticated at its pin, then the base label map and base disposition
with the intake's own readers at the ``BASE_*`` pins. Every new-ledger pair becomes one row in ledger orientation,
labelled through commitments with the new labels, sorted by ``pair_id``: a carried row takes ``final`` and ``basis``
from the base disposition, a judged row from the supplement pairs. ``overlap_pairs``, ``eligible``, ``ineligible``
(sorted labels) and ``eligible_count`` are derived as the intake derives them; ``council`` is the base's, ``pairs``
1,140 and ``cases_sha256`` the new case file's digest. ``pairs_sha256`` is the digest of the pairs index
``cloe-w2-council-pairs-index-v1``, canonical ASCII ``{schema, pending_ledger_sha256, pairs_files}``, where
``pairs_files`` is ``[base pairs-file digest, supplement pairs-file digest]`` in that order. The disposition is
canonical ASCII. Before returning, ``compose`` reads it back with the intake's ``read_disposition`` against the new
ledger and labels, and requires every carried verdict and basis to be the base's (``w2_replacement:compose_readback``).

**Counts.** ``carried`` and ``judged``, each with ``round1_settled``, ``round2_settled`` (both ``round2+`` values),
``referred`` (``referred+maintainer``), ``overlap_pairs`` and ``by_basis``; carried plus judged is 1,140.

**Pairs-index reader** (W2-SUPP-4, for the sealer). ``read_pairs_index`` requires the file's digest to be the caller's
(the composed disposition's ``pairs_sha256``), canonical ASCII, exactly ``schema``, ``pending_ledger_sha256`` (the new
ledger's) and ``pairs_files``, two distinct digests; it returns them as ``(base, supplement)``. Any failure refuses
``w2_replacement:pairs_index``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES
from retrieval_evaluation_w2_council_intake import (
    COUNCIL_BASES,
    COUNCIL_FINALS,
    DISPOSITION_SCHEMA,
    ROW_FIELDS,
    Disposition,
    read_disposition,
    read_label_map,
)
from retrieval_evaluation_w2_replacement_council import CASES_SCHEMA, JUDGED_PAIRS
from retrieval_evaluation_w2_source_attestation import (
    APPROVED_PROTOCOL_SHA256,
    ATTESTATION_SCHEMA,
    KINDS,
    PAIRS,
    AttestationInputs,
    PendingLedger,
    is_pair_id,
    pair_id,
    read_pending_ledger,
    verify_attestation,
)
from retrieval_evaluation_w2_source_screen import BASES, STATUSES, PairStatus
from retrieval_supplement_primitives import (
    SupplementError,
    canonical_bytes,
    digest_bytes,
    fail,
    is_digest,
    require,
    strict_json,
)

PAIRS_SCHEMA = "cloe-w2-supplement-council-pairs-v1"
PAIRS_INDEX_SCHEMA = "cloe-w2-council-pairs-index-v1"
# Attempt 2's council disposition and case file (``APPROVED_*`` in the intake before P2 moves them).
BASE_DISPOSITION_SHA256 = "sha256:5c29069f6deaf768f2dd126876cda061d03c79d184fe7dcf42093143a3fc5ff1"
BASE_COUNCIL_CASES_SHA256 = "sha256:3a80ed9584d47dc2c78911f90a3e5b1c1de8946d119b419f88f7eb763f146128"
# Attempt 2's source attestation v2: the ``source_attestation_sha256`` of its ``intake`` approval record, set at P1.
BASE_SOURCE_ATTESTATION_SHA256: str | None = "sha256:cdc03681533c1bea8050afef1e7222d802be75d77085a9e7f27c64aeaddc39f9"
RETAINED = 18
CARRIED_PAIRS = 801
CASES_FIELDS: tuple[str, ...] = (
    "schema", "pending_ledger_sha256", "inventory_sha256", "history_sha256", "screen_inputs_sha256", "catalog_sha256",
    "historical_index_sha256", "cases", "judged_pairs",
)
PAIRS_FIELDS: tuple[str, ...] = (
    "schema", "pending_ledger_sha256", "council_cases_sha256", "label_map_sha256", "instructions_sha256", "council",
    "rows",
)
STATUS_FIELDS: tuple[str, ...] = ("basis", "exact", "near_source")
JUDGED_FIELDS: tuple[str, ...] = ("pair_id", "kind", "a", "b")
ROUND2_BASES: tuple[str, ...] = ("round2+prompter", "round2+maintainer")
REFERRED_BASIS = "referred+maintainer"
UNPINNED = "w2_replacement:base_attestation_unpinned"
BASE_ATTESTATION = "w2_replacement:base_attestation"
SUPPLEMENT = "w2_replacement:supplement_pairs"
PAIRS_INDEX = "w2_replacement:pairs_index"
Pair = tuple[str, str, str]


def _json(raw: bytes, code: str) -> Any:
    try:
        return strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
    except SupplementError:
        fail(code)


def _exact(value: object, fields: Iterable[str]) -> bool:
    return isinstance(value, dict) and set(value) == set(fields)


def read_base_attestation(raw: bytes, base: PendingLedger, *, expected_sha256: str | None) -> dict[str, PairStatus]:
    """Attempt 2's attestation statuses by base ``pair_id``, checked in the spec's order; never rebuilt."""
    if expected_sha256 is None:
        fail(UNPINNED)
    require(digest_bytes(raw) == expected_sha256, BASE_ATTESTATION)
    document = _json(raw, BASE_ATTESTATION)
    require(isinstance(document, dict) and document.get("schema") == ATTESTATION_SCHEMA, BASE_ATTESTATION)
    require(document.get("ledger") == base.sha256, BASE_ATTESTATION)
    pairs = document.get("pairs")
    require(isinstance(pairs, dict) and set(pairs) == {pair_id(base.sha256, *pair) for pair in base.pairs()},
            BASE_ATTESTATION)
    require(all(_exact(status, STATUS_FIELDS) and status["basis"] in BASES and status["exact"] in STATUSES
                and status["near_source"] in STATUSES for status in pairs.values()), BASE_ATTESTATION)
    return {identifier: PairStatus(status["basis"], status["exact"], status["near_source"])
            for identifier, status in pairs.items()}


@dataclass(frozen=True)
class PrecheckInputs:
    """The carried-status precheck's inputs (S4); the digests are the caller's pins."""

    attestation_inputs: AttestationInputs
    attestation: bytes
    base_pending_ledger: bytes
    base_attestation: bytes
    expected_base_ledger_sha256: str
    expected_base_attestation_sha256: str | None


@dataclass(frozen=True)
class Carried:
    """The precheck's result: both ledgers, the added candidates and the carried pairs in ledger order."""

    base: PendingLedger
    ledger: PendingLedger
    added: frozenset[str]
    pairs: tuple[Pair, ...]
    attestation_sha256: str
    base_attestation_sha256: str


def _added(base: PendingLedger, ledger: PendingLedger) -> frozenset[str]:
    retained = set(ledger.candidates) & set(base.candidates)
    require(ledger.historical == base.historical and ledger.history_sha256 == base.history_sha256
            and len(retained) == RETAINED, "w2_replacement:compose_census")
    return frozenset(set(ledger.candidates) - retained)


def _involves(pair: Pair, added: frozenset[str]) -> bool:
    return pair[1] in added or pair[2] in added


def carried_pairs(inputs: PrecheckInputs) -> Carried:
    """The 801 carried pairs, each with the same attested status in attempt 2's attestation and the new one."""
    if inputs.expected_base_attestation_sha256 is None:
        fail(UNPINNED)
    base = read_pending_ledger(inputs.base_pending_ledger, expected_sha256=inputs.expected_base_ledger_sha256,
                               expected_protocol_sha256=APPROVED_PROTOCOL_SHA256)
    statuses = read_base_attestation(inputs.base_attestation, base,
                                     expected_sha256=inputs.expected_base_attestation_sha256)
    attested = verify_attestation(inputs.attestation, inputs.attestation_inputs)
    ledger = attested.ledger
    added = _added(base, ledger)
    carried = tuple(pair for pair in ledger.pairs() if not _involves(pair, added))
    require(len(carried) == CARRIED_PAIRS, "w2_replacement:compose_census")
    require(all(statuses[pair_id(base.sha256, *pair)] == attested.pairs[pair][1] for pair in carried),
            "w2_replacement:carried")
    return Carried(base, ledger, added, carried, digest_bytes(inputs.attestation), digest_bytes(inputs.base_attestation))


def judged_rows(ledger: PendingLedger, added: frozenset[str], labels: Mapping[str, str]) -> list[dict[str, str]]:
    """The judged pairs re-derived: every pair with an added candidate, ledger-oriented, labelled, by ``pair_id``."""
    names = {commitment: label for label, commitment in labels.items()}
    rows = [{"pair_id": pair_id(ledger.sha256, kind, left, right), "kind": kind, "a": names[left], "b": names[right]}
            for kind, left, right in ledger.pairs() if _involves((kind, left, right), added)]
    require(len(rows) == JUDGED_PAIRS, "w2_replacement:compose_census")
    return sorted(rows, key=lambda row: row["pair_id"])


def read_council_cases(raw: bytes, ledger: PendingLedger, *, screen_inputs_sha256: str,
                       expected_judged: list[dict[str, str]]) -> None:
    """The case file's bound digests and its ``judged_pairs``; its cases are the ``label-map`` verifier's."""
    document = _json(raw, "w2_replacement:council_cases")
    require(_exact(document, CASES_FIELDS) and document["schema"] == CASES_SCHEMA
            and document["pending_ledger_sha256"] == ledger.sha256
            and document["inventory_sha256"] == ledger.inventory_sha256
            and document["history_sha256"] == ledger.history_sha256
            and document["screen_inputs_sha256"] == screen_inputs_sha256
            and is_digest(document["catalog_sha256"]) and is_digest(document["historical_index_sha256"]),
            "w2_replacement:council_cases")
    require(document["judged_pairs"] == expected_judged, "w2_replacement:judged_pairs")


def read_supplement_pairs(raw: bytes, *, ledger_sha256: str, council_cases_sha256: str, label_map_sha256: str,
                          council: Mapping[str, str],
                          expected_judged: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    """The supplement council's rows by ``pair_id``, bound to the case file, label map, members and judged pairs."""
    document = _json(raw, SUPPLEMENT)
    require(_exact(document, PAIRS_FIELDS) and document["schema"] == PAIRS_SCHEMA
            and document["pending_ledger_sha256"] == ledger_sha256
            and document["council_cases_sha256"] == council_cases_sha256
            and document["label_map_sha256"] == label_map_sha256 and is_digest(document["instructions_sha256"]),
            SUPPLEMENT)
    require(document["council"] == dict(council), "w2_replacement:members")
    rows = document["rows"]
    require(isinstance(rows, list) and all(
        _exact(row, ROW_FIELDS) and is_pair_id(row["pair_id"]) and row["kind"] in KINDS
        and type(row["a"]) is str and type(row["b"]) is str and row["final"] in COUNCIL_FINALS
        and row["basis"] in COUNCIL_BASES for row in rows), SUPPLEMENT)
    identifiers = [row["pair_id"] for row in rows]
    require(identifiers == sorted(set(identifiers)), SUPPLEMENT)
    require([{field: row[field] for field in JUDGED_FIELDS} for row in rows] == expected_judged,
            "w2_replacement:judged_pairs")
    return {row["pair_id"]: row for row in rows}


def pairs_index_bytes(ledger_sha256: str, base_pairs_sha256: str, supplement_pairs_sha256: str) -> bytes:
    """The canonical ASCII pairs index: the base pairs-file digest, then the supplement pairs-file digest."""
    return canonical_bytes({"schema": PAIRS_INDEX_SCHEMA, "pending_ledger_sha256": ledger_sha256,
                            "pairs_files": [base_pairs_sha256, supplement_pairs_sha256]}, ascii_only=True)


def read_pairs_index(raw: bytes, *, ledger_sha256: str, expected_sha256: str) -> tuple[str, str]:
    """The pairs index's base and supplement pairs-file digests, authenticated by the caller's digest."""
    require(digest_bytes(raw) == expected_sha256, PAIRS_INDEX)
    document = _json(raw, PAIRS_INDEX)
    require(_exact(document, ("schema", "pending_ledger_sha256", "pairs_files"))
            and raw == canonical_bytes(document, ascii_only=True), PAIRS_INDEX)
    files = document["pairs_files"]
    require(document["schema"] == PAIRS_INDEX_SCHEMA and document["pending_ledger_sha256"] == ledger_sha256
            and isinstance(files, list) and len(files) == 2 and all(is_digest(value) for value in files)
            and files[0] != files[1], PAIRS_INDEX)
    return files[0], files[1]


@dataclass(frozen=True)
class ComposeInputs:
    """``compose``'s inputs: the precheck's, the base council's and the supplement council's; pins are explicit."""

    precheck: PrecheckInputs
    base_disposition: bytes
    base_label_map: bytes
    council_cases: bytes
    label_map: bytes
    supplement_pairs: bytes
    expected_base_disposition_sha256: str
    expected_base_council_cases_sha256: str


@dataclass(frozen=True)
class Composed:
    """The composed disposition and pairs index, their counts and the bound digests the CLI prints."""

    raw: bytes
    index_raw: bytes
    counts: dict[str, dict[str, Any]]
    semantic_eligible: int
    digests: dict[str, str]


def counts(rows: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Counts by ``basis``: round 1, round 2 (both ``round2+`` values), referred, overlaps and each basis."""
    listed = list(rows)
    bases = Counter(row["basis"] for row in listed)
    return {"round1_settled": bases[COUNCIL_BASES[0]], "round2_settled": sum(bases[basis] for basis in ROUND2_BASES),
            "referred": bases[REFERRED_BASIS], "overlap_pairs": sum(row["final"] == "overlap" for row in listed),
            "by_basis": {basis: bases[basis] for basis in COUNCIL_BASES}, "pairs": len(listed)}


def _base_council(inputs: ComposeInputs, base: PendingLedger) -> Disposition:
    labels = read_label_map(inputs.base_label_map, base,
                            expected_council_cases_sha256=inputs.expected_base_council_cases_sha256)
    return read_disposition(inputs.base_disposition, base, labels,
                            expected_sha256=inputs.expected_base_disposition_sha256,
                            expected_council_cases_sha256=inputs.expected_base_council_cases_sha256)


def compose(inputs: ComposeInputs) -> Composed:
    """The composed disposition over the new ledger, read back through the intake before it is returned."""
    if inputs.precheck.expected_base_attestation_sha256 is None:
        fail(UNPINNED)
    base = read_pending_ledger(inputs.precheck.base_pending_ledger,
                               expected_sha256=inputs.precheck.expected_base_ledger_sha256,
                               expected_protocol_sha256=APPROVED_PROTOCOL_SHA256)
    prior = _base_council(inputs, base)
    carried = carried_pairs(inputs.precheck)
    ledger = carried.ledger
    cases_sha256 = digest_bytes(inputs.council_cases)
    labels = read_label_map(inputs.label_map, ledger, expected_council_cases_sha256=cases_sha256)
    expected = judged_rows(ledger, carried.added, labels)
    read_council_cases(inputs.council_cases, ledger,
                       screen_inputs_sha256=digest_bytes(inputs.precheck.attestation_inputs.screen_inputs),
                       expected_judged=expected)
    judged = read_supplement_pairs(inputs.supplement_pairs, ledger_sha256=ledger.sha256,
                                   council_cases_sha256=cases_sha256, label_map_sha256=digest_bytes(inputs.label_map),
                                   council=prior.council, expected_judged=expected)
    names = {commitment: label for label, commitment in labels.items()}
    kept = set(carried.pairs)
    rows: list[dict[str, Any]] = []
    for pair in ledger.pairs():
        identifier = pair_id(ledger.sha256, *pair)
        final, basis = ((prior.verdicts[pair], prior.bases[pair]) if pair in kept
                        else (judged[identifier]["final"], judged[identifier]["basis"]))
        rows.append({"pair_id": identifier, "a": names[pair[1]], "b": names[pair[2]], "kind": pair[0],
                     "final": final, "basis": basis})
    rows.sort(key=lambda row: row["pair_id"])
    overlaps = [row for row in rows if row["final"] == "overlap"]
    blocked = {row["a"] for row in overlaps} | {row["b"] for row in overlaps if row["kind"] == "internal"}
    candidates = {names[commitment] for commitment in ledger.candidates}
    index_raw = pairs_index_bytes(ledger.sha256, prior.pairs_sha256, digest_bytes(inputs.supplement_pairs))
    raw = canonical_bytes({
        "schema": DISPOSITION_SCHEMA, "ledger": ledger.sha256, "council": dict(prior.council), "pairs": PAIRS,
        "dispositions": rows, "overlap_pairs": overlaps,
        "eligible": sorted(candidates - blocked, key=str.encode),
        "ineligible": sorted(candidates & blocked, key=str.encode),
        "eligible_count": len(candidates - blocked), "pairs_sha256": digest_bytes(index_raw),
        "cases_sha256": cases_sha256,
    }, ascii_only=True)
    read = read_disposition(raw, ledger, labels, expected_sha256=digest_bytes(raw),
                            expected_council_cases_sha256=cases_sha256)
    require(all(read.verdicts[pair] == prior.verdicts[pair] and read.bases[pair] == prior.bases[pair]
                for pair in carried.pairs) and len(carried.pairs) + len(judged) == PAIRS,
            "w2_replacement:compose_readback")
    by_pair = {row["pair_id"]: row for row in rows}
    carried_rows = [by_pair[pair_id(ledger.sha256, *pair)] for pair in carried.pairs]
    return Composed(raw, index_raw, {"carried": counts(carried_rows), "judged": counts(judged.values())},
                    len(read.semantic_eligible), {
                        "base_pending_ledger_sha256": base.sha256,
                        "base_disposition_sha256": digest_bytes(inputs.base_disposition),
                        "base_label_map_sha256": digest_bytes(inputs.base_label_map),
                        "base_source_attestation_sha256": carried.base_attestation_sha256,
                        "pending_ledger_sha256": ledger.sha256,
                        "source_attestation_sha256": carried.attestation_sha256,
                        "council_cases_sha256": cases_sha256,
                        "label_map_sha256": digest_bytes(inputs.label_map),
                        "supplement_pairs_sha256": digest_bytes(inputs.supplement_pairs),
                        "pairs_index_sha256": digest_bytes(index_raw),
                        "disposition_sha256": digest_bytes(raw),
                    })
