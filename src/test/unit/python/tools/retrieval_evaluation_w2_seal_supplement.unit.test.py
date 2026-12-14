"""Prove the W2-SUPP-4 seal inputs: custody record v3's ``supplement`` section and attempt 2's row.

The world is ``common_lore_index_test_support.w2_cohort_world`` with its generated supplement scenario
(``w2_seal_supplement_world``). Proved here: the custody ``council`` counts are taken by ``basis`` from the base
disposition and must cover 1,140 pairs; every v3 pin is required before any input is read; the custody-version guard;
the maintainer review and referee are given exactly when a pair of the composed disposition, carried or judged, has a
maintainer basis (W2-SUPP-5, ruling (d)), and ``referred`` counts ``referred+maintainer``; the supplement prompter
review must be a different document from the council's (W2-SUPP-5, ruling (a)); the base disposition, pairs index, supplement pairs, supplement journals, probe receipts and
attempt-1 selection are each authenticated; the re-ranking values. Every value is generated.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support import w2_grade_pin_bootstrap as bootstrap
from common_lore_index_test_support.w2_cohort_world import CohortWorld
from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha
import retrieval_evaluation_matched_custody as custody
import retrieval_evaluation_w2_cohort as cohort
from retrieval_evaluation_w2_council_intake import COUNCIL_BASES
import retrieval_evaluation_w2_replacement_receipt as receipt
import retrieval_evaluation_w2_seal_records as seal_records
import retrieval_evaluation_w2_seal_supplement as seal_supplement
import retrieval_evaluation_w2_supplement_compose as compose

MAINTAINER = "generated-maintainer"


@pytest.fixture
def cw(tmp_path: Path, monkeypatch: Any) -> CohortWorld:
    world = CohortWorld(tmp_path.resolve())
    world.pin(monkeypatch)
    return world


def _disposition(bases: list[str], overlaps: int = 0) -> bytes:
    rows = [{"basis": basis} for basis in bases]
    return canon({"dispositions": rows, "overlap_pairs": [{}] * overlaps})


def test_council_counts_are_taken_by_basis_and_must_cover_1140_pairs() -> None:
    bases = [COUNCIL_BASES[0]] * 1000 + [COUNCIL_BASES[1]] * 90 + [COUNCIL_BASES[2]] * 30 + [COUNCIL_BASES[3]] * 20
    assert seal_records.council_counts(_disposition(bases, 3)) == {
        "round1_settled": 1000, "round2_settled": 120, "referred": 20, "overlap_pairs": 3}
    refused("w2_seal:council_counts", lambda: seal_records.council_counts(_disposition(bases[:-1])))
    refused("w2_seal:council_counts", lambda: seal_records.council_counts(_disposition([*bases, COUNCIL_BASES[0]])))
    refused("w2_seal:council_counts",
            lambda: seal_records.council_counts(_disposition([*bases[:-1], "round3+prompter"])))
    refused("w2_seal:council_counts", lambda: seal_records.council_counts(canon({"dispositions": {}})))
    refused("w2_seal:council_counts", lambda: seal_records.council_counts(canon({"dispositions": [
        {"basis": basis} for basis in bases]})))


@pytest.mark.parametrize(("pin", "code"), [
    ("APPROVED_SCREEN_INPUTS_SHA256", "w2_seal:screen_inputs_unpinned"),
    ("BASE_SOURCE_ATTESTATION_SHA256", "w2_seal:base_attestation_unpinned"),
    ("SUPPLEMENT_COUNCIL_PAIRS_SHA256", "w2_seal:supplement_pairs_unpinned"),
    ("SUPPLEMENT_COUNCIL_COUNTS", "w2_seal:supplement_counts_unpinned"),
    ("PRIOR_SELECTION_SHA256", "w2_seal:prior_selection_unpinned"),
])
def test_every_v3_pin_is_required_before_any_input_is_read(cw: CohortWorld, monkeypatch: Any, pin: str,
                                                           code: str) -> None:
    monkeypatch.setattr(custody, pin, None)
    refused(code, lambda: cohort.seal({}, cw.custodian()))


def test_the_two_base_attestation_pin_copies_must_agree(cw: CohortWorld, monkeypatch: Any) -> None:
    monkeypatch.setattr(compose, "BASE_SOURCE_ATTESTATION_SHA256", sha(b"generated other attestation"))
    refused("w2_seal:base_attestation_pin", lambda: cohort.seal(cw.seal_documents(), cw.custodian()))


def test_the_sealer_writes_only_custody_record_v3(cw: CohortWorld, monkeypatch: Any) -> None:
    monkeypatch.setattr(cohort, "SEAL_CUSTODY_SCHEMA", custody.CUSTODY_V2_SCHEMA)
    refused("w2_seal:custody_version", lambda: cohort.seal(cw.seal_documents(), cw.custodian()))


def _maintained(cw: CohortWorld, monkeypatch: Any) -> None:
    """Two judged pairs settled by the maintainer: one ``round2+maintainer``, one ``referred+maintainer``."""
    world = cw.sw.world
    added = set(cw.scenario.added)
    commitments = {label: commitment for commitment, label in world.labels.items()}
    judged = [row for row in world.disposition["dispositions"]
              if {commitments[row["a"]], commitments[row["b"]]} & added and row["basis"] == COUNCIL_BASES[0]]
    judged[0]["basis"], judged[1]["basis"] = COUNCIL_BASES[2], COUNCIL_BASES[3]
    cw.refresh()
    cw.pin(monkeypatch)


def test_a_maintainer_basis_requires_the_maintainer_review_and_referee(cw: CohortWorld, monkeypatch: Any) -> None:
    review = cw.files / "maintainer-review"
    review.write_text("generated maintainer review")
    inputs = cw.seal_documents()
    for options in ({"maintainer_review": review}, {"maintainer": MAINTAINER},
                    {"maintainer_review": review, "maintainer": MAINTAINER}):
        refused("w2_seal:maintainer", lambda options=options: cohort.seal(inputs, cw.custodian(**options)))
    _maintained(cw, monkeypatch)
    inputs = cw.seal_documents()
    for options in ({}, {"maintainer_review": review}, {"maintainer": MAINTAINER}):
        refused("w2_seal:maintainer", lambda options=options: cohort.seal(inputs, cw.custodian(**options)))
    record = json.loads(cohort.seal(inputs, cw.custodian(maintainer_review=review, maintainer=MAINTAINER)).custody)
    judged = record["supplement"]["judged"]
    assert (judged["round2_settled"], judged["referred"]) == (
        judged["by_basis"][COUNCIL_BASES[1]] + 1, 1)
    assert judged["by_basis"][COUNCIL_BASES[2]] == judged["by_basis"][COUNCIL_BASES[3]] == 1
    assert record["supplement"]["maintainer_review_sha256"] == sha(review.read_bytes())
    assert [party["identifier"] for party in record["case_exposure"]["parties"] if party["role"] == "maintainer"] == [
        MAINTAINER]
    assert record["council"]["referred"] == 0


def _maintained_carried(cw: CohortWorld, monkeypatch: Any) -> None:
    """One carried pair (no added candidate) settled by the maintainer as ``round2+maintainer``."""
    world = cw.sw.world
    added = set(cw.scenario.added)
    commitments = {label: commitment for commitment, label in world.labels.items()}
    carried = [row for row in world.disposition["dispositions"]
               if not {commitments[row["a"]], commitments[row["b"]]} & added and row["basis"] == COUNCIL_BASES[0]]
    assert carried
    carried[0]["basis"] = COUNCIL_BASES[2]
    cw.refresh()
    cw.pin(monkeypatch)


def test_a_carried_maintainer_basis_also_requires_the_maintainer_review_and_referee(cw: CohortWorld,
                                                                                   monkeypatch: Any) -> None:
    review = cw.files / "maintainer-review"
    review.write_text("generated maintainer review")
    _maintained_carried(cw, monkeypatch)
    inputs = cw.seal_documents()
    for options in ({}, {"maintainer_review": review}, {"maintainer": MAINTAINER}):
        refused("w2_seal:maintainer", lambda options=options: cohort.seal(inputs, cw.custodian(**options)))
    record = json.loads(cohort.seal(inputs, cw.custodian(maintainer_review=review, maintainer=MAINTAINER)).custody)
    supplement = record["supplement"]
    assert supplement["carried"]["by_basis"][COUNCIL_BASES[2]] == 1
    assert supplement["judged"]["by_basis"][COUNCIL_BASES[2]] == supplement["judged"]["by_basis"][COUNCIL_BASES[3]] == 0
    assert supplement["maintainer_review_sha256"] == sha(review.read_bytes())
    assert [party["identifier"] for party in record["case_exposure"]["parties"] if party["role"] == "maintainer"] == [
        MAINTAINER]


def test_the_supplement_prompter_review_must_differ_from_the_council_review(cw: CohortWorld) -> None:
    inputs = cw.seal_documents()
    record = json.loads(cohort.seal(inputs, cw.custodian()).custody)
    assert record["supplement"]["prompter_review_sha256"] != record["council"]["prompter_review_sha256"]
    refused("w2_seal:prompter_review_reused",
            lambda: cohort.seal(inputs, cw.custodian(supplement_review=cw.review)))
    copy = cw.files / "supplement-review-copy"
    copy.write_bytes(cw.review.read_bytes())
    refused("w2_seal:prompter_review_reused", lambda: cohort.seal(inputs, cw.custodian(supplement_review=copy)))


def test_supplement_journals_name_the_council_and_differ_from_the_base_journals(cw: CohortWorld) -> None:
    inputs = cw.seal_documents()
    journals = list(cw.supplement_journals)
    for bad in (journals[:-1], [*journals, journals[0]], [*journals[:-1], ("other", journals[-1][1])],
                [*journals[:-1], (journals[-1][0], journals[0][1])], [*journals[:-1], (journals[-1][0], cw.journals[0][1])]):
        refused("w2_seal:supplement_journals",
                lambda bad=bad: cohort.seal(inputs, cw.custodian(supplement_journals=bad)))


def test_the_base_disposition_is_authenticated(cw: CohortWorld) -> None:
    inputs = cw.seal_documents()
    other = json.loads(inputs["base_disposition"]) | {"pairs": 1139}
    refused("w2_seal:base_disposition",
            lambda: cohort.seal(inputs | {"base_disposition": canon(other)}, cw.custodian()))


def test_the_pairs_index_and_supplement_pairs_are_authenticated(cw: CohortWorld, monkeypatch: Any) -> None:
    inputs = cw.seal_documents()
    refused(compose.PAIRS_INDEX, lambda: cohort.seal(inputs | {"pairs_index": inputs["pairs_index"] + b" "},
                                                     cw.custodian()))
    monkeypatch.setattr(custody, "SUPPLEMENT_COUNCIL_PAIRS_SHA256", sha(b"generated other supplement pairs"))
    refused("w2_seal:supplement_pairs", lambda: cohort.seal(inputs, cw.custodian()))


def test_the_probe_receipts_must_be_feasible_finals_over_the_added_drafts(cw: CohortWorld, tmp_path: Path) -> None:
    inputs = cw.seal_documents()
    receipts = list(cw.scenario.receipts)
    refused(receipt.RECEIPT, lambda: cohort.seal(inputs, cw.custodian(probe_receipts=receipts[:1])))
    refused(receipt.RECEIPT, lambda: cohort.seal(inputs, cw.custodian(probe_receipts=receipts[:1] + receipts[2:])))
    refused("w2_seal:probe_receipts", lambda: cohort.seal(inputs, cw.custodian(probe_receipts=[*receipts, receipts[0]])))
    # Set B's final over set A's drafts: the union is not the added set.
    final_b = json.loads(receipts[-1].read_bytes())
    final_b["drafts"] = json.loads(receipts[0].read_bytes())["drafts"]
    forged = tmp_path / "forged"
    forged.mkdir()
    (forged / receipts[-1].name).write_bytes(receipt.receipt_bytes(
        label="B", round_number=final_b["round"], allocation_sha256=final_b["allocation_sha256"],
        census=final_b["census"], verdict=final_b["verdict"], cohort=final_b["cohort"],
        rows=[{**row, "class": row["verdict"]} for row in final_b["drafts"]]))
    refused("w2_seal:probe_receipts", lambda: cohort.seal(inputs, cw.custodian(
        probe_receipts=[*receipts[:-1], forged / receipts[-1].name])))


def test_the_final_receipts_must_share_one_probe_tool_digest(cw: CohortWorld, tmp_path: Path,
                                                             monkeypatch: Any) -> None:
    inputs = cw.seal_documents()
    receipts = list(cw.scenario.receipts)
    final_b = json.loads(receipts[-1].read_bytes())
    other = tmp_path / "other-tool"
    other.mkdir()
    with monkeypatch.context() as patch:
        patch.setattr(receipt, "probe_tool_sha256", lambda *_: sha(b"generated other probe tool"))
        (other / receipts[-1].name).write_bytes(receipt.receipt_bytes(
            label="B", round_number=final_b["round"], allocation_sha256=final_b["allocation_sha256"],
            census=final_b["census"], verdict=final_b["verdict"], cohort=final_b["cohort"],
            rows=[{**row, "class": row["verdict"]} for row in final_b["drafts"]]))
    assert json.loads((other / receipts[-1].name).read_bytes())["probe_tool_sha256"] != final_b["probe_tool_sha256"]
    refused("w2_seal:probe_receipts", lambda: cohort.seal(inputs, cw.custodian(
        probe_receipts=[*receipts[:-1], other / receipts[-1].name])))


def test_the_attempt_1_selection_is_authenticated(cw: CohortWorld, monkeypatch: Any) -> None:
    inputs = cw.seal_documents()
    document = json.loads(inputs["prior_selection"])
    for bad in (document | {"selected": document["selected"][:11]},
                document | {"selected": [*document["selected"][:11], document["selected"][0]]},
                document | {"extra": 1}):
        monkeypatch.setattr(custody, "PRIOR_SELECTION_SHA256", sha(canon(bad)))
        refused("w2_seal:prior_selection",
                lambda bad=bad: cohort.seal(inputs | {"prior_selection": canon(bad)}, cw.custodian()))


def test_the_world_pins_exactly_what_the_grade_bootstrap_applies(cw: CohortWorld) -> None:
    """The generated grade role receives every custody pin the seal used (``w2_custody_world.world_pins``)."""
    pins = cw.custody_pins()
    assert set(pins) == set(bootstrap.PINS)
    assert all(getattr(custody, name) == value for name, value in pins.items())
    assert type(pins["BODY_SCREEN_PAIRS"]) is int and isinstance(pins["SUPPLEMENT_COUNCIL_COUNTS"], dict)


def test_reranking_counts_the_selected_candidates_attempt_1_also_selected() -> None:
    memberships = {("t1", "k1"): "floor-a", ("t1", "k2"): "floor-b", ("t2", "k1"): "floor-a", ("t3", "k1"): "floor-b"}
    assert seal_supplement.reranked(["c1", "c2", "c3"], {"c1", "c3", "c9"}, ["t1", "t2", "t3"], memberships,
                                    ["floor-b", "floor-a", "floor-c"]) == (
        2, {"floor-a": 1, "floor-b": 2, "floor-c": 0})


def test_the_seal_records_the_scenarios_reranking(cw: CohortWorld) -> None:
    inputs = cw.seal_documents()
    record = json.loads(cohort.seal(inputs, cw.custodian()).custody)
    assert record["supplement"]["reranked_from_attempt_1"] == 2
    targets = {target["id"] for target in json.loads(inputs["allocation"])["targets"]}
    assert set(record["supplement"]["reranked_by_target"]) == targets
    assert sum(record["supplement"]["reranked_by_target"].values()) >= 2
