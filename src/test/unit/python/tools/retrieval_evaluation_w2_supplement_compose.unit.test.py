"""Prove W2-SUPP-3 ``compose``, its precheck and its CLI steps (W2 supplement spec, "Compose", "Supplement council").

The world (``ComposeWorld``) runs the real ``ledger``, ``screen-inputs``, attestation and ``council-cases`` over a
generated replacement, so every input is a real tool output over generated data: the base council's disposition,
label map and attestation v2, the new attestation inputs and attestation, the new case file and label map, and a
generated supplement pairs file that uses all four judged bases. The tests pin the composed disposition's contract,
its intake by the unchanged council intake (S6), the base-attestation reader's checks in order, the carried check,
every compose refusal, the ``BASE_*`` literals and the four-value ``COUNCIL_BASES``, and the CLI's ``precheck`` and
``compose`` steps (pins at call time, unpinned refusals before any read, exclusive outputs, bounded output).

CLOE-RC010-W5REC-INV3 moved the base council, case file, supplement pairs, read back and CLI step tests,
unchanged, to ``retrieval_evaluation_w2_supplement_compose_inputs.unit.test.py``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
import copy
from dataclasses import replace
import json
from typing import Any

import pytest

from common_lore_index_test_support.w2_compose_world import JUDGED_BASES, ComposeWorld
from common_lore_index_test_support.w2_council_intake_world import COUNCIL, canon, refused, sha
import retrieval_evaluation_w2_council_intake as intake
import retrieval_evaluation_w2_source_attestation as attestation
import retrieval_evaluation_w2_supplement_compose as compose
from retrieval_supplement_primitives import canonical_bytes


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> ComposeWorld:
    return ComposeWorld(tmp_path_factory.mktemp("compose"))


@pytest.fixture
def world(built: ComposeWorld, monkeypatch: pytest.MonkeyPatch) -> ComposeWorld:
    monkeypatch.setattr(attestation, "BODY_SCREEN_PAIRS", built.body_screen)
    edited = copy.copy(built)
    edited.supplement = copy.deepcopy(built.supplement)
    return edited


def run(world: ComposeWorld, **overrides: Any) -> compose.Composed:
    return compose.compose(world.inputs(**overrides))


def ledger_view(world: ComposeWorld) -> attestation.PendingLedger:
    return attestation.read_pending_ledger(world.result.ledger_raw, expected_sha256=world.ledger_sha256,
                                           expected_protocol_sha256=attestation.APPROVED_PROTOCOL_SHA256)


# --- pins and vocabularies -----------------------------------------------------------------------------------------


def test_the_base_pins_and_the_four_council_bases_are_pinned() -> None:
    """The base literals never move; P2 moves the intake's ``APPROVED_*`` pins, and the P1 pin
    ``BASE_SOURCE_ATTESTATION_SHA256`` is asserted by the pin-state test (W2-SUPP-4)."""
    assert compose.BASE_DISPOSITION_SHA256 == (
        "sha256:5c29069f6deaf768f2dd126876cda061d03c79d184fe7dcf42093143a3fc5ff1")
    assert compose.BASE_COUNCIL_CASES_SHA256 == (
        "sha256:3a80ed9584d47dc2c78911f90a3e5b1c1de8946d119b419f88f7eb763f146128")
    assert intake.COUNCIL_BASES == ("round1_unanimous_ge_0.95", "round2+prompter", "round2+maintainer",
                                    "referred+maintainer") == JUDGED_BASES
    assert (compose.CARRIED_PAIRS, compose.JUDGED_PAIRS, compose.CARRIED_PAIRS + compose.JUDGED_PAIRS) == (
        801, 339, attestation.PAIRS)
    assert compose.ROUND2_BASES == intake.COUNCIL_BASES[1:3] and compose.REFERRED_BASIS == intake.COUNCIL_BASES[3]


# --- the composed disposition --------------------------------------------------------------------------------------


def test_compose_writes_one_disposition_over_the_new_ledger(world: ComposeWorld) -> None:
    result = run(world)
    document = json.loads(result.raw)
    assert result.raw == canonical_bytes(document, ascii_only=True)
    assert set(document) == set(intake.DISPOSITION_FIELDS)
    assert (document["schema"], document["ledger"], document["pairs"], document["cases_sha256"]) == (
        intake.DISPOSITION_SCHEMA, world.ledger_sha256, 1140, sha(world.cases_raw))
    assert document["council"] == COUNCIL == world.base.disposition["council"]
    rows = document["dispositions"]
    assert [row["pair_id"] for row in rows] == sorted(row["pair_id"] for row in rows)
    ledger = ledger_view(world)
    assert {row["pair_id"] for row in rows} == {attestation.pair_id(ledger.sha256, *pair) for pair in ledger.pairs()}
    assert document["overlap_pairs"] == [row for row in rows if row["final"] == "overlap"]
    assert document["eligible_count"] == len(document["eligible"]) == result.semantic_eligible
    entries = json.loads(world.label_map_raw)["entries"]
    assert sorted(document["eligible"] + document["ineligible"]) == sorted(
        entry["label"] for entry in entries if entry["label"].startswith("N"))
    assert document["eligible"] == sorted(document["eligible"]) and document["ineligible"]


def test_the_pairs_index_names_the_base_then_the_supplement_pairs_file(world: ComposeWorld) -> None:
    result = run(world)
    index = json.loads(result.index_raw)
    assert result.index_raw == canonical_bytes(index, ascii_only=True)
    assert index == {"schema": compose.PAIRS_INDEX_SCHEMA, "pending_ledger_sha256": world.ledger_sha256,
                     "pairs_files": [world.base.disposition["pairs_sha256"], sha(world.supplement_raw)]}
    assert json.loads(result.raw)["pairs_sha256"] == sha(result.index_raw)
    assert compose.pairs_index_bytes("sha256:" + "1" * 64, "sha256:" + "2" * 64, "sha256:" + "3" * 64) == canon(
        {"schema": compose.PAIRS_INDEX_SCHEMA, "pending_ledger_sha256": "sha256:" + "1" * 64,
         "pairs_files": ["sha256:" + "2" * 64, "sha256:" + "3" * 64]})


def test_the_pairs_index_reader_returns_the_base_then_the_supplement_digest(world: ComposeWorld) -> None:
    """``read_pairs_index`` (W2-SUPP-4): the caller's digest, canonical ASCII, exact keys, schema, ledger and two
    distinct digests; every failure refuses ``w2_replacement:pairs_index``."""
    raw = run(world).index_raw
    ledger = world.ledger_sha256
    assert compose.read_pairs_index(raw, ledger_sha256=ledger, expected_sha256=sha(raw)) == (
        world.base.disposition["pairs_sha256"], sha(world.supplement_raw))
    document = json.loads(raw)
    one, two = document["pairs_files"]
    for bad in (raw + b"\n", canon({**document, "extra": 1}), canon({**document, "schema": "generated-other"}),
                canon({**document, "pending_ledger_sha256": sha(b"generated other ledger")}),
                canon({**document, "pairs_files": [one]}), canon({**document, "pairs_files": [one, one]}),
                canon({**document, "pairs_files": [one, two, two]}), canon({**document, "pairs_files": [one, "x"]}),
                json.dumps(document, indent=1).encode()):
        refused(compose.PAIRS_INDEX, lambda bad=bad: compose.read_pairs_index(bad, ledger_sha256=ledger,
                                                                                   expected_sha256=sha(bad)))
    refused(compose.PAIRS_INDEX, lambda: compose.read_pairs_index(raw, ledger_sha256=ledger,
                                                                   expected_sha256=sha(b"generated other index")))


def _by_commitments(world: ComposeWorld, raw: bytes, labels: dict[str, str]) -> dict[tuple[str, str, str], dict]:
    commitments = {label: commitment for commitment, label in labels.items()}
    return {(row["kind"], commitments[row["a"]], commitments[row["b"]]): row
            for row in json.loads(raw)["dispositions"]}


def test_carried_rows_keep_kind_commitments_final_and_basis_and_judged_rows_are_the_councils(
        world: ComposeWorld) -> None:
    result = run(world)
    new = _by_commitments(world, result.raw, world.labels())
    base = _by_commitments(world, world.base_disposition, world.base.labels)
    added = set(world.result.added)
    carried = {pair: row for pair, row in new.items() if not {pair[1], pair[2]} & added}
    assert len(carried) == 801 and set(carried) <= set(base)
    assert all((row["final"], row["basis"]) == (base[pair]["final"], base[pair]["basis"])
               and row["pair_id"] != base[pair]["pair_id"] for pair, row in carried.items())
    overlap = next(pair for pair, row in base.items() if row["pair_id"] == world.carried_overlap)
    assert (carried[overlap]["final"], carried[overlap]["basis"]) == ("overlap", "round2+prompter")
    judged = {row["pair_id"]: row for row in world.supplement["rows"]}
    rows = {row["pair_id"]: row for row in json.loads(result.raw)["dispositions"]}
    assert all(rows[identifier] == row for identifier, row in judged.items())
    # Ledger orientation: the candidate before the historical case, two candidates in sorted order.
    assert all(pair[1] < pair[2] for pair in new if pair[0] == "internal")


def test_the_counts_are_by_basis_for_carried_and_judged_rows(world: ComposeWorld) -> None:
    result = run(world)
    judged = Counter(row["basis"] for row in world.supplement["rows"])
    overlaps = sum(row["final"] == "overlap" for row in world.supplement["rows"])
    assert result.counts["judged"] == {
        "round1_settled": judged[JUDGED_BASES[0]], "round2_settled": judged[JUDGED_BASES[1]] + judged[JUDGED_BASES[2]],
        "referred": judged[JUDGED_BASES[3]], "overlap_pairs": overlaps,
        "by_basis": {basis: judged[basis] for basis in JUDGED_BASES}, "pairs": 339}
    assert all(judged[basis] > 0 for basis in JUDGED_BASES)
    assert result.counts["carried"] == {
        "round1_settled": 799, "round2_settled": 2, "referred": 0, "overlap_pairs": 1,
        "by_basis": {JUDGED_BASES[0]: 799, JUDGED_BASES[1]: 2, JUDGED_BASES[2]: 0, JUDGED_BASES[3]: 0}, "pairs": 801}
    assert set(result.digests) == {
        "base_pending_ledger_sha256", "base_disposition_sha256", "base_label_map_sha256",
        "base_source_attestation_sha256", "pending_ledger_sha256", "source_attestation_sha256", "council_cases_sha256",
        "label_map_sha256", "supplement_pairs_sha256", "pairs_index_sha256", "disposition_sha256"}
    assert result.digests["disposition_sha256"] == sha(result.raw)
    assert result.digests["source_attestation_sha256"] == sha(world.attestation)


def test_the_council_intake_takes_the_composed_disposition(world: ComposeWorld) -> None:
    # S6: the unchanged intake reads the composed disposition against the new ledger, labels and case file.
    result = run(world)
    taken = intake.intake(world.attestation_inputs(), attestation=world.attestation, disposition=result.raw,
                          label_map=world.label_map_raw, expected_disposition_sha256=sha(result.raw),
                          expected_council_cases_sha256=sha(world.cases_raw))
    ledger_v2 = json.loads(taken.raw)
    assert ledger_v2["schema"] == intake.PAIR_LEDGER_SCHEMA
    assert (ledger_v2["pending_ledger_sha256"], ledger_v2["council_disposition_sha256"],
            ledger_v2["council_pairs_sha256"]) == (world.ledger_sha256, sha(result.raw), sha(result.index_raw))
    assert taken.semantic_eligible == result.semantic_eligible
    assert taken.eligible <= taken.semantic_eligible
    disposition = intake.read_disposition(result.raw, ledger_view(world), {
        label: commitment for commitment, label in world.labels().items()}, expected_sha256=sha(result.raw),
        expected_council_cases_sha256=sha(world.cases_raw))
    assert Counter(disposition.bases.values()) == Counter(
        row["basis"] for row in json.loads(result.raw)["dispositions"])
    assert disposition.council == COUNCIL


# --- base attestation ----------------------------------------------------------------------------------------------


def test_compose_and_precheck_refuse_while_the_base_attestation_is_unpinned(world: ComposeWorld) -> None:
    garbage = b"generated unread bytes"
    precheck = compose.PrecheckInputs(world.attestation_inputs(), garbage, garbage, garbage, "sha256:" + "0" * 64, None)
    refused(compose.UNPINNED, lambda: compose.carried_pairs(precheck))
    refused(compose.UNPINNED, lambda: compose.compose(compose.ComposeInputs(
        precheck, garbage, garbage, garbage, garbage, garbage, "sha256:" + "0" * 64, "sha256:" + "0" * 64)))
    refused(compose.UNPINNED, lambda: compose.read_base_attestation(garbage, ledger_view(world), expected_sha256=None))


def _base_ledger(world: ComposeWorld) -> attestation.PendingLedger:
    return attestation.read_pending_ledger(world.base.pending_raw, expected_sha256=world.base.ledger,
                                           expected_protocol_sha256=attestation.APPROVED_PROTOCOL_SHA256)


def _tampered(world: ComposeWorld, edit: Callable[[dict[str, Any]], None]) -> bytes:
    document = json.loads(world.base_attestation)
    edit(document)
    return canon(document)


def test_the_base_attestation_reader_returns_every_base_status(world: ComposeWorld) -> None:
    statuses = compose.read_base_attestation(world.base_attestation, _base_ledger(world),
                                             expected_sha256=sha(world.base_attestation))
    expected = json.loads(world.base_attestation)["pairs"]
    assert len(statuses) == 1140 and {key: value.to_dict() for key, value in statuses.items()} == expected


def _first(document: dict[str, Any]) -> str:
    return sorted(document["pairs"])[0]


@pytest.mark.parametrize("case", ["schema", "ledger", "missing_pair", "extra_pair", "status_keys", "status_basis",
                                  "status_exact", "status_near", "pairs_shape", "not_json"])
def test_each_base_attestation_check_refuses_even_when_the_digest_is_repinned(world: ComposeWorld, case: str) -> None:
    edits: dict[str, Callable[[dict[str, Any]], None]] = {
        "schema": lambda document: document.update(schema="cloe-w2-source-overlap-attestation-v1"),
        "ledger": lambda document: document.update(ledger=world.ledger_sha256),
        "missing_pair": lambda document: document["pairs"].pop(_first(document)),
        "extra_pair": lambda document: document["pairs"].update({"f" * 64: document["pairs"][_first(document)]}),
        "status_keys": lambda document: document["pairs"][_first(document)].update(extra="x"),
        "status_basis": lambda document: document["pairs"][_first(document)].update(basis="council"),
        "status_exact": lambda document: document["pairs"][_first(document)].update(exact="maybe"),
        "status_near": lambda document: document["pairs"][_first(document)].pop("near_source"),
        "pairs_shape": lambda document: document.update(pairs=[]),
    }
    raw = b"{" if case == "not_json" else _tampered(world, edits[case])
    refused(compose.BASE_ATTESTATION,
            lambda: compose.read_base_attestation(raw, _base_ledger(world), expected_sha256=sha(raw)))
    refused(compose.BASE_ATTESTATION, lambda: run(world, precheck=world.precheck_inputs(
        base_attestation=raw, expected_base_attestation_sha256=sha(raw))))


def test_the_digest_is_checked_first(world: ComposeWorld) -> None:
    refused(compose.BASE_ATTESTATION, lambda: compose.read_base_attestation(
        world.base_attestation, _base_ledger(world), expected_sha256="sha256:" + "0" * 64))
    refused(compose.BASE_ATTESTATION, lambda: compose.read_base_attestation(
        b"{", _base_ledger(world), expected_sha256=sha(world.base_attestation)))


# --- precheck and the carried check --------------------------------------------------------------------------------


def test_the_precheck_needs_no_council_input_and_finds_801_carried_pairs(world: ComposeWorld) -> None:
    carried = compose.carried_pairs(world.precheck_inputs())
    assert len(carried.pairs) == 801 and carried.added == frozenset(world.result.added) and len(carried.added) == 6
    assert (carried.base.sha256, carried.ledger.sha256) == (world.base.ledger, world.ledger_sha256)
    assert (carried.attestation_sha256, carried.base_attestation_sha256) == (
        sha(world.attestation), sha(world.base_attestation))
    assert Counter(pair[0] for pair in carried.pairs) == {"historical": 648, "internal": 153}


def _flip(world: ComposeWorld, kind: str, left: str, right: str) -> bytes:
    identifier = world.base.pid(kind, left, right)

    def edit(document: dict[str, Any]) -> None:
        status = document["pairs"][identifier]
        status["exact"] = "overlap" if status["exact"] != "overlap" else "distinct"

    return _tampered(world, edit)


def test_a_carried_status_that_differs_refuses_and_a_withdrawn_one_does_not_matter(world: ComposeWorld) -> None:
    retained = [commitment for commitment in world.base.candidates if commitment in set(world.replacement.retained())]
    carried = _flip(world, "historical", retained[0], world.base.historical[0])
    refused("w2_replacement:carried", lambda: compose.carried_pairs(world.precheck_inputs(
        base_attestation=carried, expected_base_attestation_sha256=sha(carried))))
    withdrawn = _flip(world, "historical", world.replacement.withdrawn[0], world.base.historical[0])
    assert len(compose.carried_pairs(world.precheck_inputs(
        base_attestation=withdrawn, expected_base_attestation_sha256=sha(withdrawn))).pairs) == 801


def test_the_new_ledger_must_keep_the_base_history_and_18_candidates(world: ComposeWorld) -> None:
    base, ledger = _base_ledger(world), ledger_view(world)
    assert len(compose._added(base, ledger)) == 6
    refused("w2_replacement:compose_census", lambda: compose._added(base, base))
    refused("w2_replacement:compose_census",
            lambda: compose._added(base, replace(ledger, history_sha256="sha256:" + "0" * 64)))
    refused("w2_replacement:compose_census",
            lambda: compose._added(base, replace(ledger, historical=ledger.historical[1:] + ("0" * 64,))))
