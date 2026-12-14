"""W2 seal: custody record v3's ``supplement`` section and attempt 2's ``prior_attempts`` row (W2-SUPP-4; ADR 0242; W2
supplement spec, "Compose" Seal and "Custody record v3").

Every value comes from an authenticated input, the live pins (read at call time) or a custodian file the sealer
reads and hashes itself. Codes are ``w2_seal:*`` unless a reused reader's own code applies.

- **Pins first** (``require_pins``). Before any input is read: ``APPROVED_SCREEN_INPUTS_SHA256``,
  ``BASE_SOURCE_ATTESTATION_SHA256``, ``SUPPLEMENT_COUNCIL_PAIRS_SHA256``, ``SUPPLEMENT_COUNCIL_COUNTS`` and
  ``PRIOR_SELECTION_SHA256`` must be set (``w2_seal:<pin>_unpinned``), and the custody and compose copies of the base
  attestation pin must agree.
- **Ledgers.** The base pending ledger is read at ``BASE_PENDING_LEDGER_SHA256``. ``compose``'s census rule gives
  ``added`` (the six new candidates, ``w2_replacement:compose_census``); ``withdrawn`` is the base's six others. Both
  are written sorted. ``added`` lies inside the new ledger, and so inside the inventory it binds.
- **Base disposition.** Its bytes must hash to ``BASE_DISPOSITION_SHA256``; it is then read lightly: exact keys,
  schema, the base ledger, the composed council's members, 1,140 rows with exact row keys, and the ``BASE_*``
  pairs-file and case-file digests (``w2_seal:base_disposition``). The custody ``council`` counts are taken from it.
- **Pairs index.** Read with ``compose.read_pairs_index`` at the composed disposition's ``pairs_sha256``: its base
  entry must be the base disposition's pairs file, and its supplement entry the given supplement pairs file and
  ``SUPPLEMENT_COUNCIL_PAIRS_SHA256`` (``w2_seal:supplement_pairs``).
- **Supplement pairs.** Read with ``compose.read_supplement_pairs`` against the new ledger, the composed case file and
  label map, the composed council and the re-derived judged pairs; every judged row's ``final`` and ``basis`` must be
  the composed disposition's (``w2_seal:supplement_pairs``). ``instructions_sha256`` is taken from it.
- **Counts.** ``carried`` and ``judged`` are ``compose.counts`` over the composed disposition's rows, split by
  whether a pair involves an added candidate.
- **Members and reviews.** ``--supplement-journal`` names exactly the council's members, with journal digests distinct
  from each other and from every base journal (``w2_seal:supplement_journals``). A maintainer review and a
  ``maintainer`` referee are given exactly when a pair of the composed disposition, carried or judged, has a
  ``round2+maintainer`` or ``referred+maintainer`` basis (``w2_seal:maintainer``; W2-SUPP-5, prompter ruling (d)).
  The supplement prompter review must be a different document from the council's prompter review
  (``council_review``, which ``seal`` calls after this section is built, where it hashed the council review before:
  ``w2_seal:prompter_review_reused`` when the two digests are equal; W2-SUPP-5, prompter ruling (a)).
- **Probe receipts.** Read with ``receipt.final_receipts`` (file name and bytes). Both finals must be ``feasible``
  with every draft ``feasible``, pin allocation v2 and share one cohort of retained candidates and one
  ``probe_tool_sha256``; their drafts are the ``added`` set, A and B disjoint (``w2_seal:probe_receipts``). The seal
  does not re-run ``receipt.check_finals`` (planned census, per-slot routes, the live probe tool digest): ``ledger``
  ran it at S3, and the P1 commit message binds that run to these receipts. ``probe_receipts_sha256`` digests the
  canonical ``{"A": <final A file digest>, "B": <final B file digest>}``; ``probe_rounds`` are the finals' rounds.
- **Re-ranking.** Attempt 1's selection must hash to ``PRIOR_SELECTION_SHA256`` and hold twelve distinct
  ``selected`` commitments (``w2_seal:prior_selection``). ``reranked_from_attempt_1`` counts the selected candidates
  it also selected; ``reranked_by_target`` counts, per floor, the allocation memberships whose case is one of them.
- **Hashed, never parsed.** The brief, the probe lines, the historical index, the supplement journals, the
  supplement prompter review, the maintainer review, and attempt 2's result, cell record and exclusions (three
  distinct digests, none of attempt 1's; ``w2_seal:prior_attempt``). Attempt 2's row also carries the fixed
  ``stop_code`` and ``stop_step`` (W2-SUPP-5, prompter ruling (b)).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import retrieval_evaluation_matched_custody as custody
import retrieval_evaluation_matched_custody_supplement as custody_supplement
from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES
from retrieval_evaluation_w2_council_intake import (
    DISPOSITION_FIELDS,
    DISPOSITION_SCHEMA,
    ROW_FIELDS,
    Disposition,
    read_label_map,
)
import retrieval_evaluation_w2_replacement_receipt as receipt
from retrieval_evaluation_w2_seal_inputs import MAX_JOURNAL_BYTES, read_custody_file
from retrieval_evaluation_w2_selection import SELECTION_FIELDS, SELECTION_SCHEMA
from retrieval_evaluation_w2_source_attestation import PAIRS, PendingLedger, pair_id, read_pending_ledger
import retrieval_evaluation_w2_supplement_compose as compose
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, fail, require, strict_json

PRIOR = "w2_seal:prior_attempt"
PAIRS_CODE = "w2_seal:supplement_pairs"
RECEIPTS = "w2_seal:probe_receipts"
SUPPLEMENT_DOCUMENTS: tuple[str, ...] = ("base_pending_ledger", "base_disposition", "pairs_index", "supplement_pairs",
                                         "prior_selection")
_PINS: tuple[tuple[str, str], ...] = (
    ("APPROVED_SCREEN_INPUTS_SHA256", "screen_inputs"),
    ("BASE_SOURCE_ATTESTATION_SHA256", "base_attestation"),
    ("SUPPLEMENT_COUNCIL_PAIRS_SHA256", "supplement_pairs"),
    ("SUPPLEMENT_COUNCIL_COUNTS", "supplement_counts"),
    ("PRIOR_SELECTION_SHA256", "prior_selection"),
)


def require_pins() -> None:
    """Every pin the v3 seal needs is set, and the two base-attestation copies agree."""
    for pin, label in _PINS:
        if getattr(custody, pin) is None:
            fail(f"w2_seal:{label}_unpinned")
    require(custody.BASE_SOURCE_ATTESTATION_SHA256 == compose.BASE_SOURCE_ATTESTATION_SHA256,
            "w2_seal:base_attestation_pin")


def _hash(path: object, code: str) -> str:
    require(isinstance(path, Path), code)
    return digest_bytes(read_custody_file(path, MAX_JOURNAL_BYTES))


def _json(raw: bytes, code: str) -> Any:
    document = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
    if not isinstance(document, dict):
        fail(code)
    return document


def base_disposition(raw: bytes, base: PendingLedger, council: Mapping[str, str]) -> dict[str, Any]:
    """The base (attempt-2) disposition at ``BASE_DISPOSITION_SHA256``, read lightly against the base ledger."""
    code = "w2_seal:base_disposition"
    require(digest_bytes(raw) == custody.BASE_DISPOSITION_SHA256, code)
    document = _json(raw, code)
    rows = document.get("dispositions")
    require(set(document) == set(DISPOSITION_FIELDS) and document["schema"] == DISPOSITION_SCHEMA
            and document["ledger"] == base.sha256 and document["council"] == dict(council)
            and document["pairs"] == PAIRS and document["pairs_sha256"] == custody.BASE_COUNCIL_PAIRS_SHA256
            and document["cases_sha256"] == custody.BASE_COUNCIL_CASES_SHA256
            and isinstance(rows, list) and len(rows) == PAIRS
            and all(isinstance(row, dict) and set(row) == set(ROW_FIELDS) for row in rows), code)
    return document


def _final_receipts(paths: Sequence[object], added: frozenset[str], retained: set[str]) -> tuple[str, dict[str, int]]:
    """The probe-receipt digest and rounds from the custodian's receipt files."""
    require(bool(paths) and all(isinstance(path, Path) for path in paths), RECEIPTS)
    named = [(Path(str(path)).name, read_custody_file(path, MAX_JSON_BYTES)) for path in paths]
    require(len({name for name, _ in named}) == len(named), RECEIPTS)
    finals = receipt.final_receipts(named)
    drafts = {label: {row["commitment"] for row in finals[label]["drafts"]} for label in receipt.SETS}
    require(all(final["verdict"] == receipt.FEASIBLE and all(row["verdict"] == receipt.FEASIBLE
                                                               for row in final["drafts"])
                and final["allocation_sha256"] == custody.ALLOCATION_SHA256 for final in finals.values())
            and finals["A"]["cohort"] == finals["B"]["cohort"] and set(finals["A"]["cohort"]) <= retained
            and finals["A"]["probe_tool_sha256"] == finals["B"]["probe_tool_sha256"]
            and drafts["A"].isdisjoint(drafts["B"]) and drafts["A"] | drafts["B"] == added, RECEIPTS)
    files = {label: digest_bytes(canonical_bytes(finals[label], ascii_only=True)) for label in receipt.SETS}
    return digest_bytes(canonical_bytes(files, ascii_only=True)), {label: finals[label]["round"] for label in files}


def prior_selection(raw: bytes) -> set[str]:
    """Attempt 1's selected commitments, from its selection document at ``PRIOR_SELECTION_SHA256``."""
    code = "w2_seal:prior_selection"
    if custody.PRIOR_SELECTION_SHA256 is None:
        fail("w2_seal:prior_selection_unpinned")
    require(digest_bytes(raw) == custody.PRIOR_SELECTION_SHA256, code)
    document = _json(raw, code)
    selected = document.get("selected")
    require(set(document) == set(SELECTION_FIELDS) and document["schema"] == SELECTION_SCHEMA
            and isinstance(selected, list) and len(selected) == custody.SELECTED
            and all(type(value) is str for value in selected) and len(set(selected)) == len(selected), code)
    return set(selected)


def reranked(selected: Sequence[str], prior: set[str], task_ids: Sequence[str],
             memberships: Mapping[tuple[str, str], str], floors: Sequence[str]) -> tuple[int, dict[str, int]]:
    """``reranked_from_attempt_1`` and ``reranked_by_target``; ``task_ids`` and ``selected`` are both in slot order."""
    again = {task for task, commitment in zip(task_ids, selected, strict=True) if commitment in prior}
    by_target = dict.fromkeys(sorted(floors), 0)
    for (task, _), floor in memberships.items():
        by_target[floor] += task in again
    return len(again), by_target


def attempt_2(custodian: Any, attempt_1: Mapping[str, Any]) -> dict[str, Any]:
    """Attempt 2's ``prior_attempts`` row: its three files hashed, never parsed, and its fixed values."""
    digests = [_hash(path, PRIOR) for path in (custodian.attempt2_result, custodian.attempt2_cells,
                                               custodian.attempt2_exclusions)]
    require(len({*digests, attempt_1["binding_sha256"], attempt_1["scorecard_sha256"]}) == 5, PRIOR)
    return {"attempt_id": custody_supplement.PRIOR_ATTEMPT_2_ID, "result_sha256": digests[0],
            "cells_record_sha256": digests[1], "exclusions_sha256": digests[2],
            "iterations": custody_supplement.PRIOR_ATTEMPT_2_ITERATIONS, "binding_sha256": None,
            "scorecard_sha256": None, "disposition": custody_supplement.PRIOR_ATTEMPT_2_DISPOSITION,
            "stop_code": custody_supplement.PRIOR_ATTEMPT_2_STOP_CODE,
            "stop_step": custody_supplement.PRIOR_ATTEMPT_2_STOP_STEP}


def council_review(custodian: Any, supplement: Mapping[str, Any]) -> str:
    """The council prompter review's digest; the supplement prompter review must be a different document."""
    digest = digest_bytes(read_custody_file(custodian.prompter_review, MAX_JOURNAL_BYTES))
    require(supplement["prompter_review_sha256"] != digest, "w2_seal:prompter_review_reused")
    return digest


def _members(custodian: Any, council: Mapping[str, str], base_journals: set[str]) -> dict[str, dict[str, str]]:
    code = "w2_seal:supplement_journals"
    named = dict(custodian.supplement_journals)
    require(len(named) == len(custodian.supplement_journals) and set(named) == set(council), code)
    members = {name: {"journal_sha256": _hash(named[name], code)} for name in sorted(named)}
    own = {member["journal_sha256"] for member in members.values()}
    require(len(own) == len(members) and own.isdisjoint(base_journals), code)
    return members


def supplement_section(documents: Mapping[str, bytes], *, ledger: PendingLedger, council: Disposition,
                       custodian: Any, base_journals: set[str], task_ids: Sequence[str], selected: Sequence[str],
                       memberships: Mapping[tuple[str, str], str], floors: Sequence[str]) -> dict[str, Any]:
    """Custody record v3's ``supplement`` section from authenticated inputs and the custodian's files."""
    base = read_pending_ledger(documents["base_pending_ledger"], expected_sha256=custody.BASE_PENDING_LEDGER_SHA256,
                               expected_protocol_sha256=custody.APPROVED_PROTOCOL_SHA256)
    added = compose._added(base, ledger)
    withdrawn = set(base.candidates) - set(ledger.candidates)
    prior = base_disposition(documents["base_disposition"], base, council.council)
    base_pairs, supplement_pairs = compose.read_pairs_index(documents["pairs_index"], ledger_sha256=ledger.sha256,
                                                            expected_sha256=council.pairs_sha256)
    require(base_pairs == prior["pairs_sha256"] and supplement_pairs == digest_bytes(documents["supplement_pairs"])
            == custody.SUPPLEMENT_COUNCIL_PAIRS_SHA256, PAIRS_CODE)
    labels = read_label_map(documents["label_map"], ledger,
                            expected_council_cases_sha256=custody.APPROVED_COUNCIL_CASES_SHA256)
    expected = compose.judged_rows(ledger, added, labels)
    judged = compose.read_supplement_pairs(
        documents["supplement_pairs"], ledger_sha256=ledger.sha256,
        council_cases_sha256=custody.APPROVED_COUNCIL_CASES_SHA256,
        label_map_sha256=digest_bytes(documents["label_map"]), council=council.council, expected_judged=expected)
    pairs = {"carried": [pair for pair in ledger.pairs() if not compose._involves(pair, added)],
             "judged": [pair for pair in ledger.pairs() if compose._involves(pair, added)]}
    rows = [judged[pair_id(ledger.sha256, *pair)] for pair in pairs["judged"]]
    require(all((council.verdicts[pair], council.bases[pair]) == (row["final"], row["basis"])
                for pair, row in zip(pairs["judged"], rows, strict=True)), PAIRS_CODE)
    counts = {name: compose.counts({"basis": council.bases[pair], "final": council.verdicts[pair]} for pair in listed)
              for name, listed in pairs.items()}
    maintained = sum(counts[name]["by_basis"][basis] for name in ("carried", "judged")
                     for basis in custody_supplement.MAINTAINER_BASES) > 0
    require((custodian.maintainer_review is not None) == (custodian.maintainer is not None) == maintained,
            "w2_seal:maintainer")
    receipts_sha256, rounds = _final_receipts(custodian.probe_receipts, added, set(ledger.candidates) - added)
    again, by_target = reranked(selected, prior_selection(documents["prior_selection"]), task_ids, memberships,
                                floors)
    return {
        "base_pending_ledger_sha256": base.sha256, "base_disposition_sha256": digest_bytes(documents["base_disposition"]),
        "base_source_attestation_sha256": custody.BASE_SOURCE_ATTESTATION_SHA256,
        "base_allocation_sha256": custody.BASE_ALLOCATION_SHA256,
        "withdrawn": sorted(withdrawn), "added": sorted(added), "carried": counts["carried"], "judged": counts["judged"],
        "members": _members(custodian, council.council, base_journals),
        "council_pairs_sha256": supplement_pairs, "council_cases_sha256": custody.APPROVED_COUNCIL_CASES_SHA256,
        "instructions_sha256": strict_json(documents["supplement_pairs"], maximum_bytes=MAX_JSON_BYTES)[
            "instructions_sha256"],
        "prompter_review_sha256": _hash(custodian.supplement_review, "w2_seal:supplement_review"),
        "maintainer_review_sha256": (None if custodian.maintainer_review is None
                                     else _hash(custodian.maintainer_review, "w2_seal:maintainer")),
        "historical_index_sha256": _hash(custodian.historical_index, "w2_seal:historical_index"),
        "brief_sha256": _hash(custodian.brief, "w2_seal:brief"),
        "probe_rounds": rounds, "probe_lines_sha256": _hash(custodian.probe_lines, "w2_seal:probe_lines"),
        "probe_receipts_sha256": receipts_sha256, "reranked_from_attempt_1": again, "reranked_by_target": by_target,
    }
