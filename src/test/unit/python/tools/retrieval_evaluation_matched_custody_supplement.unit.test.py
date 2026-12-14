"""Prove custody record v3's reader (W2-SUPP-4; W2 supplement spec, "Custody record v3") on generated records.

``generated_matched_v3`` is binding v3 with a generated custody record v3 and the custody pins a real study sets at
P1 and P2 (``GeneratedMatched.pinned``). Each case edits the record and must refuse with its code. Binding v3 reads
record v3 only: a v2 record refuses. W2-SUPP-5 (prompter rulings (a), (b), (d)): the supplement prompter review must
differ from the council's; attempt 2's row carries ``stop_step``; and the maintainer review and referee follow a
maintainer basis anywhere in the composed disposition, carried pairs included. Record v1 (binding v2, attempt 1) is read against the ``BASE_*`` pins, so moving
the ``APPROVED_*`` pins and ``BODY_SCREEN_PAIRS`` at P1 and P2 leaves it readable. Every value is generated.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from common_lore_index_test_support.retrieval_matched_fixture import (
    GeneratedMatched, generated_matched, generated_matched_v3,
)
import retrieval_evaluation_matched_custody as custody_module
import retrieval_evaluation_matched_custody_supplement as supplement
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json

OTHER = digest_bytes(b"generated other value")


def _custody(fixture: GeneratedMatched, mutate: Callable[[dict[str, Any]], object]) -> GeneratedMatched:
    custody = strict_json(fixture.documents["custody"])
    mutate(custody)
    return replace(fixture, documents=fixture.documents | {"custody": canonical_bytes(custody, ascii_only=True)})


def _set(path: str, value: object) -> Callable[[dict[str, Any]], None]:
    *parents, leaf = path.split(".")

    def mutate(custody: dict[str, Any]) -> None:
        node: Any = custody
        for name in parents:
            node = node[int(name)] if isinstance(node, list) else node[name]
        node[leaf] = value
    return mutate


def _party(role: str, identifier: str, kind: str = "dispatch_run") -> dict[str, Any]:
    return {"role": role, "kind": kind, "identifier": identifier, "tunes_retrieval": False}


def _parties(section: str, change: Callable[[list[dict[str, Any]]], list[dict[str, Any]]]) -> Callable[[dict[str, Any]], None]:
    def mutate(custody: dict[str, Any]) -> None:
        rows = change(custody[section]["parties"])
        custody[section]["parties"] = sorted(rows, key=lambda row: canonical_bytes(row, ascii_only=True))
    return mutate


def _identifier(rows: list[dict[str, Any]], role: str) -> str:
    return next(str(row["identifier"]) for row in rows if row["role"] == role)


def _maintained(custody: dict[str, Any]) -> None:
    judged = custody["supplement"]["judged"]
    judged["by_basis"]["round1_unanimous_ge_0.95"] -= 1
    judged["by_basis"]["referred+maintainer"] += 1
    judged["round1_settled"] -= 1
    judged["referred"] += 1


def test_binding_v3_reads_a_generated_record_v3() -> None:
    fixture = generated_matched_v3()
    custody = strict_json(fixture.documents["custody"])
    assert custody["schema"] == custody_module.CUSTODY_V3_SCHEMA
    assert set(custody["supplement"]) == set(supplement.SUPPLEMENT_FIELDS)
    assert [row["attempt_id"] for row in custody["prior_attempts"]] == ["rc010-w2-heldout-1", "rc010-w2-heldout-2"]
    assert custody["prior_attempts"][1]["disposition"] == "terminal_stopped_pre_seal"
    assert fixture.verify().record_cells is not None


def test_the_supplement_prompter_review_must_be_a_different_document_from_the_council_review() -> None:
    fixture = generated_matched_v3()
    custody = strict_json(fixture.documents["custody"])
    assert custody["supplement"]["prompter_review_sha256"] != custody["council"]["prompter_review_sha256"]
    fixture.verify()

    def reused(record: dict[str, Any]) -> None:
        record["supplement"]["prompter_review_sha256"] = record["council"]["prompter_review_sha256"]
    with pytest.raises(ValueError, match="matched_custody:prompter_review_reused"):
        _custody(fixture, reused).verify()


def test_binding_v3_refuses_record_v2_and_v1() -> None:
    fixture = generated_matched_v3()
    for schema in (custody_module.CUSTODY_V2_SCHEMA, custody_module.CUSTODY_SCHEMA):
        with pytest.raises(ValueError, match="matched_custody:encoding"):
            _custody(fixture, _set("schema", schema)).verify()


def test_record_v1_reads_against_the_base_pins_after_p1_and_p2(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("APPROVED_PENDING_LEDGER_SHA256", "APPROVED_DISPOSITION_SHA256", "APPROVED_COUNCIL_PAIRS_SHA256",
                 "APPROVED_COUNCIL_CASES_SHA256", "APPROVED_SCREEN_INPUTS_SHA256"):
        monkeypatch.setattr(custody_module, name, OTHER)
    monkeypatch.setattr(custody_module, "BODY_SCREEN_PAIRS", 826)
    generated_matched().verify()


def test_record_v3_council_stays_at_the_base_pins_after_p2(monkeypatch: pytest.MonkeyPatch) -> None:
    fixture = generated_matched_v3()
    monkeypatch.setattr(custody_module, "APPROVED_COUNCIL_PAIRS_SHA256", OTHER)
    fixture.verify()
    with pytest.raises(ValueError, match="matched_custody:council_pins"):
        _custody(fixture, _set("council.council_pairs_sha256", OTHER)).verify()


def test_record_v3_reads_the_p1_census() -> None:
    fixture = generated_matched_v3()
    with pytest.raises(ValueError, match="matched_custody:screen_census"):
        replace(fixture, pins=fixture.pins | {"BODY_SCREEN_PAIRS": 826}).verify()


def test_a_maintainer_review_requires_a_maintainer_referee_and_a_maintainer_basis() -> None:
    fixture = generated_matched_v3()
    pins = dict(fixture.pins)
    counts = strict_json(canonical_bytes(pins["SUPPLEMENT_COUNCIL_COUNTS"]))
    _maintained({"supplement": counts})
    referred = replace(fixture, pins=pins | {"SUPPLEMENT_COUNCIL_COUNTS": counts})

    def with_review(custody: dict[str, Any]) -> None:
        _maintained(custody)
        custody["supplement"]["maintainer_review_sha256"] = digest_bytes(b"generated maintainer review")
    with pytest.raises(ValueError, match="matched_custody:maintainer$"):
        _custody(referred, with_review).verify()

    def with_referee(custody: dict[str, Any]) -> None:
        with_review(custody)
        _parties("case_exposure", lambda rows: rows + [_party("maintainer", "generated-maintainer", "referee")])(
            custody)
    _custody(referred, with_referee).verify()
    with pytest.raises(ValueError, match="matched_custody:maintainer_review"):
        _custody(referred, _maintained).verify()
    with pytest.raises(ValueError, match="matched_custody:maintainer_review"):
        _custody(fixture, _set("supplement.maintainer_review_sha256", OTHER)).verify()
    with pytest.raises(ValueError, match="matched_custody:maintainer$"):
        _custody(fixture, _parties("case_exposure", lambda rows: rows + [
            _party("maintainer", "generated-maintainer", "referee")])).verify()


def _maintained_carried(custody: dict[str, Any]) -> None:
    """One carried pair moved from ``round2+prompter`` to ``round2+maintainer`` (``round2_settled`` unchanged)."""
    carried = custody["supplement"]["carried"]
    assert carried["by_basis"]["round2+prompter"] >= 1
    carried["by_basis"]["round2+prompter"] -= 1
    carried["by_basis"]["round2+maintainer"] += 1


def test_a_carried_maintainer_basis_also_requires_the_maintainer_review_and_referee() -> None:
    fixture = generated_matched_v3()
    counts = strict_json(canonical_bytes(fixture.pins["SUPPLEMENT_COUNCIL_COUNTS"]))
    _maintained_carried({"supplement": counts})
    assert counts["judged"]["by_basis"]["round2+maintainer"] == counts["judged"]["by_basis"]["referred+maintainer"] == 0
    carried = replace(fixture, pins=fixture.pins | {"SUPPLEMENT_COUNCIL_COUNTS": counts})

    def with_review(custody: dict[str, Any]) -> None:
        _maintained_carried(custody)
        custody["supplement"]["maintainer_review_sha256"] = digest_bytes(b"generated maintainer review")

    def with_referee(custody: dict[str, Any]) -> None:
        with_review(custody)
        _parties("case_exposure", lambda rows: rows + [_party("maintainer", "generated-maintainer", "referee")])(
            custody)
    with pytest.raises(ValueError, match="matched_custody:maintainer_review"):
        _custody(carried, _maintained_carried).verify()
    with pytest.raises(ValueError, match="matched_custody:maintainer$"):
        _custody(carried, with_review).verify()
    _custody(carried, with_referee).verify()


@pytest.mark.parametrize(("pin", "error"), [
    ("APPROVED_SCREEN_INPUTS_SHA256", "matched_custody:screen_inputs_unpinned"),
    ("BASE_SOURCE_ATTESTATION_SHA256", "matched_custody:base_source_attestation_unpinned"),
    ("SUPPLEMENT_COUNCIL_PAIRS_SHA256", "matched_custody:council_pairs_unpinned"),
    ("SUPPLEMENT_COUNCIL_COUNTS", "matched_custody:supplement_counts_unpinned"),
])
def test_record_v3_refuses_while_a_pin_is_unset(pin: str, error: str) -> None:
    fixture = generated_matched_v3()
    with pytest.raises(ValueError, match=error):
        replace(fixture, pins=fixture.pins | {pin: None}).verify()


def _swap_count(custody: dict[str, Any]) -> None:
    carried = custody["supplement"]["carried"]
    carried["by_basis"]["round2+prompter"] -= 1
    carried["by_basis"]["round2+maintainer"] += 1


@pytest.mark.parametrize(("mutate", "error"), [
    (_set("screen.screen_inputs_sha256", OTHER), "matched_custody:screen_inputs"),
    (_set("construction.pending_ledger_sha256", OTHER), "matched_custody:construction_pins"),
    (_set("supplement.base_pending_ledger_sha256", OTHER), "matched_custody:supplement_pins"),
    (_set("supplement.base_disposition_sha256", OTHER), "matched_custody:supplement_pins"),
    (_set("supplement.base_source_attestation_sha256", OTHER), "matched_custody:supplement_pins"),
    (_set("supplement.base_allocation_sha256", custody_module.ALLOCATION_SHA256), "matched_custody:supplement_pins"),
    (_set("supplement.council_pairs_sha256", OTHER), "matched_custody:supplement_pins"),
    (_set("supplement.council_cases_sha256", OTHER), "matched_custody:supplement_pins"),
    (_set("supplement.brief_sha256", "sha256:short"), "matched_custody:brief_sha256"),
    (lambda custody: custody["supplement"]["added"].pop(), "matched_custody:supplement_commitments"),
    (lambda custody: custody["supplement"]["added"].reverse(), "matched_custody:supplement_commitments"),
    (lambda custody: custody["supplement"].update(added=list(custody["supplement"]["withdrawn"])),
     "matched_custody:supplement_commitments"),
    (lambda custody: custody["supplement"]["withdrawn"].__setitem__(0, "sha256:" + "0" * 64),
     "matched_custody:supplement_commitments"),
    (_set("supplement.carried.pairs", 800), "matched_custody:supplement_counts"),
    (_set("supplement.judged.round2_settled", 8), "matched_custody:supplement_counts"),
    (_set("supplement.judged.overlap_pairs", 340), "matched_custody:supplement_counts"),
    (_set("supplement.judged.referred", True), "matched_custody:supplement_counts"),
    (_swap_count, "matched_custody:supplement_counts"),
    (lambda custody: custody["supplement"]["members"].pop("generated-member-1"), "matched_custody:supplement_members"),
    (lambda custody: custody["supplement"]["members"]["generated-member-1"].update(
        journal_sha256=custody["council"]["members"]["generated-member-1"]["journal_sha256"]),
     "matched_custody:journal_reused"),
    (lambda custody: custody["supplement"]["members"]["generated-member-1"].update(
        journal_sha256=custody["supplement"]["members"]["generated-member-2"]["journal_sha256"]),
     "matched_custody:journal_reused"),
    (_set("supplement.probe_rounds.A", 4), "matched_custody:probe_rounds"),
    (_set("supplement.probe_rounds.B", 0), "matched_custody:probe_rounds"),
    (_set("supplement.reranked_from_attempt_1", 13), "matched_custody:reranked_from_attempt_1"),
    (lambda custody: custody["supplement"]["reranked_by_target"].update({"QUAL-GENERATED": 0}),
     "matched_study:reranked_by_target"),
    (lambda custody: custody["supplement"]["reranked_by_target"].update(
        {next(iter(custody["supplement"]["reranked_by_target"])): 99}), "matched_study:reranked_by_target"),
    (lambda custody: custody["supplement"]["reranked_by_target"].update(
        {next(iter(custody["supplement"]["reranked_by_target"])): -1}), "matched_custody:reranked_by_target"),
    (lambda custody: custody["supplement"].pop("brief_sha256"), "matched_custody:supplement:missing_fields"),
])
def test_record_v3_refuses_supplement_violations(mutate: Callable[[dict[str, Any]], object], error: str) -> None:
    with pytest.raises(ValueError, match=error):
        _custody(generated_matched_v3(), mutate).verify()


@pytest.mark.parametrize(("mutate", "error"), [
    (_set("prior_attempts.1.disposition", "stopped_before_seal"), "matched_custody:prior_attempts"),
    (_set("prior_attempts.1.stop_code", "w2_selection:eligible_census"), "matched_custody:prior_attempts"),
    (_set("prior_attempts.1.stop_step", "R2.3 (select, iteration 2)"), "matched_custody:prior_attempts"),
    (lambda custody: custody["prior_attempts"][1].pop("stop_step"), "matched_custody:prior_attempts:missing_fields"),
    (_set("prior_attempts.1.iterations", 3), "matched_custody:prior_attempts"),
    (_set("prior_attempts.1.binding_sha256", OTHER), "matched_custody:prior_attempts"),
    (lambda custody: custody["prior_attempts"][1].update(
        exclusions_sha256=custody["prior_attempts"][1]["result_sha256"]), "matched_custody:prior_attempts"),
    (lambda custody: custody["prior_attempts"][1].update(
        result_sha256=custody["prior_attempts"][0]["binding_sha256"]), "matched_custody:prior_attempts"),
    (lambda custody: custody["prior_attempts"].reverse(), "matched_custody:prior_attempts"),
    (lambda custody: custody["prior_attempts"].pop(), "matched_custody:prior_attempts"),
])
def test_record_v3_refuses_prior_attempt_violations(mutate: Callable[[dict[str, Any]], object], error: str) -> None:
    with pytest.raises(ValueError, match=error):
        _custody(generated_matched_v3(), mutate).verify()


@pytest.mark.parametrize(("mutate", "error"), [
    (_parties("case_exposure", lambda rows: [row for row in rows if row["role"] != "supplement-direct-author"]),
     "matched_custody:author_parties"),
    (_parties("case_exposure", lambda rows: [
        row | {"identifier": _identifier(rows, "supplement-author")} if row["role"] == "supplement-direct-author"
        else row for row in rows]), "matched_custody:party_reused"),
    (_parties("case_exposure", lambda rows: [
        row | {"identifier": _identifier(rows, "supplement-author-review")}
        if row["role"] == "supplement-direct-author-review" else row for row in rows]), "matched_custody:party_reused"),
    (_parties("case_exposure", lambda rows: rows + [_party("maintainer", "generated-maintainer", "dispatch_run")]),
     "matched_custody:party_role"),
    (_parties("outcome_exposure", lambda rows: [
        row | {"role": "supplement-design-producer"} if row["role"] == "supplement-design-closeout" else row
        for row in rows]), "matched_custody:outcome_parties"),
    (_parties("outcome_exposure", lambda rows: rows + [
        _party("design-producer", digest_bytes(b"generated cohort author run"))]), "matched_custody:outcome_authors"),
    (_parties("outcome_exposure", lambda rows: rows + [
        _party("supplement-design-producer", digest_bytes(b"generated supplement-author run"))]),
     "matched_custody:outcome_authors"),
    (_set("outcome_exposure.repository_public", False), "matched_custody:attested_by"),
    (lambda custody: custody["outcome_exposure"].pop("repository_public"), "matched_custody:outcome_exposure"),
])
def test_record_v3_refuses_exposure_violations(mutate: Callable[[dict[str, Any]], object], error: str) -> None:
    with pytest.raises(ValueError, match=error):
        _custody(generated_matched_v3(), mutate).verify()
