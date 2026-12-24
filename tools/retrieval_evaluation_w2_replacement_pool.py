"""W2 supplement replacement pool: the base, withdrawn and draft readers and ``ledger`` (W2-SUPP-1; ADR 0242
decision 1; W2 supplement spec, "Inventory, ledger and census").

**Base.** The base pending ledger ``cloe-w2-local-pending-overlap-ledger-v1`` is authenticated by an explicit digest
(``BASE_PENDING_LEDGER_SHA256`` on the CLI; P1 never moves this constant) and the attestation's own reader and
protocol pin. Its top-level keys must be exactly ``LEDGER_FIELDS`` (``w2_replacement:ledger_keys``), so no unknown key
is carried into the new ledger. The base inventory must be the selection's ``{schema, candidates}`` document and the
ledger's inventory, and the history must be the ledger's. **Pair values (W2-SUPP-6).** Only after the ledger, the
inventory and the history are authenticated, every value in both pair maps must have exactly the four keys
``comparison.VALUE_KEYS`` with ``paraphrase`` and ``equivalent_gold`` ``"pending"``, and its canonical ASCII bytes must
be those of ``comparison.pair_value`` over the two questions: a candidate's from its base inventory row, a historical
case's from its task in the history's catalog (``comparison.historical_questions``, ``w2_replacement:ledger_catalog``).
Any difference refuses ``w2_replacement:ledger_values``. The values are not required to be uniform: the real ones are
not (the W2-SUPP-6 defect).

**Withdrawn.** Attempt 2's cumulative exclusions document is read with ``reselect.parse_exclusions``. Every commitment
it names (``excluded`` and ``incompatible``) must be a base candidate, and the ``excluded`` set must be exactly the six
base rows of slots 1, 4 and 10 (``w2_replacement:withdrawn``). ``incompatible`` rows withdraw nothing and are not
carried: attempt 3 starts from the canonical empty exclusions.

**Draft set.** A set is the probe's ``cloe-w2-replacement-draft-set-v1`` (``{schema, set, drafts}``, three rows in
slot order 1, 4 and 10), read by ``probe_inputs.read_draft_set`` against the set label of the option that names it
(``w2_replacement:drafts``). It is the single draft-set format (prompter ruling (d), W2-SUPP-3); this module keeps
no reader of its own.

**Ledger.** Each draft must hold the row contract (``cohort_rows.read_row``, its own ``w2_catalog:*`` code, applied by
the draft-set reader) and carry no ``generated`` path component (``w2_replacement:generated``). Its commitment must be new: not a base
candidate or historical case, not another draft's, and not a hex alias of any of them
(``w2_replacement:commitment``). **Inventory order (I4, ruling R5):** withdrawn rows are replaced in place: walking
the base inventory order, slot s's first withdrawn position takes A_s and its second B_s; every other position must
keep the base row's descriptor commitment (``w2_replacement:inventory_order``). The new inventory is canonical ASCII
``{schema, candidates}``. After it is serialized, ``read_back_order`` re-derives the expected order from the raw base
inventory and draft sets (their ``drafts`` lists, parsed directly), without ``in_place``, ``check_order``,
``draft_rows`` or the draft-set reader, and compares it with the written
bytes (W2-SUPP-1 review finding 3), so a wrong placement refuses ``w2_replacement:inventory_order`` even if both of
those were wrong. The new pending ledger carries every base key verbatim except ``inventory_sha256`` and the
two pair maps, which are rebuilt over the new candidates: a pair of retained candidates, or of a retained candidate
and a historical case, keeps its base value byte for byte, and every pair with a new candidate (new x historical, new
x retained, new x new) takes ``comparison.pair_value`` over its two questions. ``read_pending_ledger`` sorts, so the
ledger has no order choice. Both outputs are read back through the attestation and selection readers, the new
ledger's values are re-checked as the base's are (``w2_replacement:ledger_values``), and every retained row must keep
its commitment and canonical bytes (``w2_replacement:retained``). The ``ledger`` step's lint re-run and
probe-receipt checks (ruling R7) run before this build, in the CLI.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES
from retrieval_evaluation_w2_replacement_comparison import historical_questions, pair_value, same_value
from retrieval_evaluation_w2_replacement_probe_inputs import read_draft_set
from retrieval_evaluation_w2_reselect import parse_exclusions
from retrieval_evaluation_w2_selection import INVENTORY_SCHEMA, inventory_rows
from retrieval_evaluation_w2_source_attestation import (
    APPROVED_PROTOCOL_SHA256,
    COMMITMENT_PREFIX,
    PendingLedger,
    descriptor_commitment,
    read_inventory,
    read_pending_ledger,
)
from retrieval_evaluation_w2_source_screen import is_generated_path
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, fail, require, strict_json

# Attempt 2's approved pending ledger: the base of the replacement. P1 moves the attestation and custody pins, never
# this one.
BASE_PENDING_LEDGER_SHA256 = "sha256:dcf19d0eb7a688004c303369e7ae2624b1fb4cf893c5899e4bef640484277d39"
REPLACED_SLOTS: tuple[int, ...] = (1, 4, 10)
SETS: tuple[str, ...] = ("A", "B")
LEDGER_FIELDS: tuple[str, ...] = ("schema", "status", "protocol_sha256", "inventory_sha256", "history_sha256",
                                  "historic_pairs", "internal_pairs")
WITHDRAWN = "w2_replacement:withdrawn"
VALUES = "w2_replacement:ledger_values"


@dataclass(frozen=True)
class Base:
    """The authenticated base: its ledger, ledger document, rows by commitment, inventory order and the question of
    every candidate and historical commitment."""

    ledger: PendingLedger
    document: dict[str, Any]
    rows: dict[str, dict[str, Any]]
    order: tuple[str, ...]
    questions: dict[str, str]


def stored_value(document: Mapping[str, Any], kind: str, left: str, right: str) -> object:
    """A pair's value in a pending ledger document, in ledger orientation."""
    if kind == "historical":
        return document["historic_pairs"][left][right]
    return document["internal_pairs"][f"{left}/{right}"]


def check_values(document: Mapping[str, Any], ledger: PendingLedger, questions: Mapping[str, str]) -> None:
    """Every pair value is ``pair_value`` over its two questions, in canonical ASCII bytes (W2-SUPP-6)."""
    for kind, left, right in ledger.pairs():
        require(same_value(stored_value(document, kind, left, right), pair_value(questions[left], questions[right])),
                VALUES)


def _questions(rows: Mapping[str, Mapping[str, Any]], historical: Mapping[str, str]) -> dict[str, str]:
    """Candidate questions from their rows, then the historical questions; a non-string question refuses."""
    questions = {commitment: row.get("question") for commitment, row in rows.items()}
    require(all(type(question) is str for question in questions.values()), VALUES)
    return {**{commitment: str(question) for commitment, question in questions.items()}, **historical}


def read_base(ledger_raw: bytes, inventory_raw: bytes, *, history_raw: bytes, catalog_raw: bytes,
              expected_ledger_sha256: str) -> Base:
    """The base pending ledger, inventory and history, each through its own reader, then every pair value."""
    ledger = read_pending_ledger(ledger_raw, expected_sha256=expected_ledger_sha256,
                                 expected_protocol_sha256=APPROVED_PROTOCOL_SHA256)
    document = strict_json(ledger_raw, maximum_bytes=MAX_JSON_BYTES)
    require(set(document) == set(LEDGER_FIELDS), "w2_replacement:ledger_keys")
    inventory_rows(inventory_raw)
    rows = read_inventory(inventory_raw, ledger)
    questions = _questions(rows, historical_questions(history_raw, catalog_raw, ledger))
    check_values(document, ledger, questions)
    order = tuple(descriptor_commitment(row) for row in strict_json(inventory_raw,
                                                                    maximum_bytes=MAX_JSON_BYTES)["candidates"])
    return Base(ledger, document, rows, order, questions)


def withdrawn_commitments(base: Base, exclusions_raw: bytes) -> frozenset[str]:
    """The ``excluded`` commitments, which must be exactly the base rows of slots 1, 4 and 10."""
    exclusions = parse_exclusions(exclusions_raw, WITHDRAWN)
    named = exclusions.excluded_commitments().union(*exclusions.incompatible_sets())
    require(named <= set(base.rows), WITHDRAWN)
    expected = {commitment for commitment, row in base.rows.items() if row.get("slot") in REPLACED_SLOTS}
    slots = [base.rows[commitment]["slot"] for commitment in expected]
    require(sorted(slots) == sorted(2 * REPLACED_SLOTS) and exclusions.excluded_commitments() == expected, WITHDRAWN)
    return frozenset(expected)


def has_generated_path(row: Mapping[str, Any]) -> bool:
    """True when a source record's path has a component exactly equal to ``generated`` (brief rule 1)."""
    records = row.get("source_records")
    return isinstance(records, list) and any(
        isinstance(record, dict) and type(record.get("relative_path")) is str
        and is_generated_path(record["relative_path"]) for record in records)


def _hex(commitment: str) -> str:
    return commitment.removeprefix(COMMITMENT_PREFIX)


@dataclass(frozen=True)
class Replacement:
    """The ``ledger`` outputs and their counts."""

    inventory_raw: bytes
    ledger_raw: bytes
    retained: tuple[str, ...]
    added: tuple[str, ...]
    withdrawn: frozenset[str]


def draft_rows(sets: Mapping[str, bytes]) -> dict[str, tuple[dict[str, Any], ...]]:
    """Each set's three drafts in slot order, each under the row contract and free of generated paths."""
    by_set = {name: read_draft_set(sets[name], name).rows for name in SETS}
    for rows in by_set.values():
        for row in rows:
            require(not has_generated_path(row), "w2_replacement:generated")
    return by_set


def in_place(base: Base, withdrawn: frozenset[str],
             by_set: Mapping[str, Sequence[dict[str, Any]]]) -> list[dict[str, Any]]:
    """The new inventory rows (I4): base order, slot s's withdrawn positions taking A_s then B_s."""
    queues = {slot: [by_set[name][index] for name in SETS] for index, slot in enumerate(REPLACED_SLOTS)}
    return [queues[base.rows[commitment]["slot"]].pop(0) if commitment in withdrawn else base.rows[commitment]
            for commitment in base.order]


def check_order(base: Base, withdrawn: frozenset[str], by_set: Mapping[str, Sequence[dict[str, Any]]],
                rows: Sequence[Mapping[str, Any]]) -> None:
    """Every retained index keeps its base commitment and slot s's withdrawn positions hold A_s, then B_s."""
    expected = {slot: [descriptor_commitment(by_set[name][index]) for name in SETS]
                for index, slot in enumerate(REPLACED_SLOTS)}
    require(len(rows) == len(base.order), "w2_replacement:inventory_order")
    for commitment, row in zip(base.order, rows, strict=True):
        wanted = expected[base.rows[commitment]["slot"]].pop(0) if commitment in withdrawn else commitment
        require(descriptor_commitment(row) == wanted, "w2_replacement:inventory_order")


def read_back_order(base_inventory_raw: bytes, withdrawn: frozenset[str], set_a_raw: bytes, set_b_raw: bytes,
                    inventory_raw: bytes) -> None:
    """The written inventory's order (I4), re-derived from the raw inputs without ``in_place`` or ``check_order``.

    Walking the base inventory, a retained position keeps its base commitment and slot s's withdrawn positions take
    A_s, then B_s; anything else, including a malformed input, refuses ``w2_replacement:inventory_order``.
    """
    try:
        drafts = {name: {row["slot"]: descriptor_commitment(row)
                         for row in strict_json(raw, maximum_bytes=MAX_JSON_BYTES)["drafts"]}
                  for name, raw in zip(SETS, (set_a_raw, set_b_raw), strict=True)}
        taken: dict[int, int] = {}
        expected = []
        for row in strict_json(base_inventory_raw, maximum_bytes=MAX_JSON_BYTES)["candidates"]:
            commitment = descriptor_commitment(row)
            if commitment in withdrawn:
                index = taken.get(row["slot"], 0)
                taken[row["slot"]] = index + 1
                commitment = drafts[SETS[index]][row["slot"]]
            expected.append(commitment)
        written = [descriptor_commitment(row)
                   for row in strict_json(inventory_raw, maximum_bytes=MAX_JSON_BYTES)["candidates"]]
    except (IndexError, KeyError, TypeError):
        fail("w2_replacement:inventory_order")
    require(written == expected, "w2_replacement:inventory_order")


def new_pairs(base: Base, retained: Sequence[str], candidates: Sequence[str],
              questions: Mapping[str, str]) -> tuple[dict[str, dict[str, object]], dict[str, object]]:
    """The two pair maps over ``candidates``: a pair of base members keeps its base value, any other is computed."""
    carried = set(retained)

    def value(kind: str, left: str, right: str) -> object:
        if left in carried and (kind == "historical" or right in carried):
            return stored_value(base.document, kind, left, right)
        return pair_value(questions[left], questions[right])

    historic = {left: {right: value("historical", left, right) for right in base.ledger.historical}
                for left in candidates}
    internal = {f"{left}/{right}": value("internal", left, right) for left, right in combinations(candidates, 2)}
    return historic, internal


def build_ledger(base_ledger_raw: bytes, base_inventory_raw: bytes, exclusions_raw: bytes, set_a_raw: bytes,
                 set_b_raw: bytes, *, history_raw: bytes, catalog_raw: bytes,
                 expected_base_sha256: str) -> Replacement:
    """The new inventory and pending ledger: 18 retained rows byte-identical in place, 6 new rows, all read back."""
    base = read_base(base_ledger_raw, base_inventory_raw, history_raw=history_raw, catalog_raw=catalog_raw,
                     expected_ledger_sha256=expected_base_sha256)
    withdrawn = withdrawn_commitments(base, exclusions_raw)
    by_set = draft_rows({"A": set_a_raw, "B": set_b_raw})
    new_rows = [row for index in range(len(REPLACED_SLOTS)) for row in (by_set["A"][index], by_set["B"][index])]
    added = tuple(descriptor_commitment(row) for row in new_rows)
    known = base.ledger.candidates + base.ledger.historical
    require(len(set(added)) == len(added)
            and not {_hex(value) for value in added} & {_hex(value) for value in known}, "w2_replacement:commitment")
    retained = tuple(commitment for commitment in base.ledger.candidates if commitment not in withdrawn)
    candidate_rows = in_place(base, withdrawn, by_set)
    check_order(base, withdrawn, by_set, candidate_rows)
    inventory_raw = canonical_bytes({"schema": INVENTORY_SCHEMA, "candidates": candidate_rows}, ascii_only=True)
    read_back_order(base_inventory_raw, withdrawn, set_a_raw, set_b_raw, inventory_raw)
    candidates = sorted(retained + added)
    questions = {**base.questions, **{commitment: row["question"] for commitment, row in zip(added, new_rows,
                                                                                            strict=True)}}
    historic, internal = new_pairs(base, retained, candidates, questions)
    document = {**base.document, "inventory_sha256": digest_bytes(inventory_raw), "historic_pairs": historic,
                "internal_pairs": internal}
    ledger_raw = canonical_bytes(document, ascii_only=True)
    ledger = read_pending_ledger(ledger_raw, expected_sha256=digest_bytes(ledger_raw),
                                 expected_protocol_sha256=APPROVED_PROTOCOL_SHA256)
    require(ledger.history_sha256 == base.ledger.history_sha256 and ledger.historical == base.ledger.historical,
            "w2_replacement:ledger_readback")
    rows = inventory_rows(inventory_raw)
    read_inventory(inventory_raw, ledger)
    check_values(strict_json(ledger_raw, maximum_bytes=MAX_JSON_BYTES), ledger,
                 _questions(rows, {commitment: base.questions[commitment] for commitment in ledger.historical}))
    require(all(canonical_bytes(rows[commitment], ascii_only=True)
                == canonical_bytes(base.rows[commitment], ascii_only=True) for commitment in retained),
            "w2_replacement:retained")
    return Replacement(inventory_raw, ledger_raw, retained, added, withdrawn)


def ledger_summary(result: Replacement, inputs: Sequence[tuple[str, bytes]]) -> dict[str, Any]:
    """The printed line: output and input digests and counts only."""
    return {
        **{f"{name}_sha256": digest_bytes(raw) for name, raw in inputs},
        "inventory_sha256": digest_bytes(result.inventory_raw),
        "pending_ledger_sha256": digest_bytes(result.ledger_raw),
        "retained": len(result.retained), "withdrawn": len(result.withdrawn), "added": len(result.added),
    }
