"""Custody record v3's new checks (W2-SUPP-4; ADR 0242; W2 supplement spec, "Custody record v3").

``retrieval_evaluation_matched_custody`` reads the record and calls these with its own pins, read at call time. This
module imports only ``retrieval_supplement_primitives``, for the same reason the custody module does: the binding
module, which the rank admission and request projection share, imports the custody module.

- **Parties.** ``parties`` is the shared party-row reader (sorted, distinct ``{role, kind, identifier,
  tunes_retrieval}`` rows over a role-to-kind table). Record v3's ``case_exposure`` table adds the four supplement
  author roles (each required; the A side, ``supplement-author`` and its review, is disjoint from the B side) and the
  ``maintainer`` referee, present exactly when ``supplement.maintainer_review_sha256`` is not null. Its
  ``outcome_exposure`` table adds the five supplement design roles, each required, and no identifier of an author
  role (``AUTHOR_ROLES``) may appear in it.
- **``prior_attempts`` row 2** (attempt 2, which stopped at selection before its seal): ``result_sha256``,
  ``cells_record_sha256`` and ``exclusions_sha256``, distinct from each other and from attempt 1's two digests,
  ``iterations`` 2, null binding and scorecard, disposition ``terminal_stopped_pre_seal``, ``stop_code``
  ``w2_selection:unfilled_slot`` and ``stop_step`` ``R2.3 (select, iteration 3)`` (W2-SUPP-5, prompter ruling (b):
  the disposition literal is the custody vocabulary; the retained result's ``outcome`` is the custodian's prose
  label for the same stop).
- **``supplement``** has exactly ``SUPPLEMENT_FIELDS``. ``withdrawn`` and ``added`` are six sorted, distinct, bare
  64-hex commitments each, disjoint. ``carried`` and ``judged`` are ``compose``'s counts: by ``basis``, with
  ``round2_settled`` both ``round2+`` values and ``referred`` ``referred+maintainer``, ``pairs`` 801 and 339 and their
  sum the census; the pair is equal to ``SUPPLEMENT_COUNCIL_COUNTS``. ``members`` names the base council's members,
  each with a journal digest distinct from the others and from every base journal. ``prompter_review_sha256`` must
  differ from ``council.prompter_review_sha256`` (``matched_custody:prompter_review_reused``; W2-SUPP-5, prompter
  ruling (a): the supplement review is a new document). ``maintainer_review_sha256`` is null exactly when no pair of
  the composed disposition, carried or judged, has a ``round2+maintainer`` or ``referred+maintainer`` basis
  (W2-SUPP-5, prompter ruling (d)). ``probe_rounds`` A and B are 1 to 3,
  ``reranked_from_attempt_1`` is 0 to 12 and ``reranked_by_target`` maps floor ids to non-negative integers (the
  binding checks its keys and bounds against the allocation). The pins are the base ledger, base disposition, base
  source attestation, allocation v1, the supplement pairs file and the composed case file. A pin that is ``None``
  refuses ``matched_custody:<pin>_unpinned``.

What this reader cannot check: that ``added`` lies inside the new inventory, since the record holds digests only. The
sealer checks it against the new pending ledger, whose digest ``construction`` binds.
"""

from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any

from retrieval_supplement_primitives import check_keys, digest_value, fail, integer, require, canonical_bytes

_CODE = "matched_custody"
MAX_PARTIES = 64
MAX_NAME_CHARS = 256
SUPPLEMENT_AUTHOR_SIDES: tuple[tuple[str, ...], tuple[str, ...]] = (
    ("supplement-author", "supplement-author-review"),
    ("supplement-direct-author", "supplement-direct-author-review"),
)
SUPPLEMENT_AUTHOR_ROLES: tuple[str, ...] = (*SUPPLEMENT_AUTHOR_SIDES[0], *SUPPLEMENT_AUTHOR_SIDES[1])
AUTHOR_ROLES: tuple[str, ...] = ("cohort-author", "direct-author", "cohort-author-review", "direct-author-review",
                                 *SUPPLEMENT_AUTHOR_ROLES)
PARTY_KINDS_V3: dict[str, str] = {
    "council_member": "model_provider",
    "prompter": "custodian",
    "cohort-author": "dispatch_run",
    "direct-author": "dispatch_run",
    "cohort-author-review": "dispatch_run",
    "direct-author-review": "dispatch_run",
    **dict.fromkeys(SUPPLEMENT_AUTHOR_ROLES, "dispatch_run"),
    "maintainer": "referee",
}
SUPPLEMENT_DESIGN_ROLES: tuple[str, ...] = (
    "supplement-design-planner", "supplement-design-plan-reviewer", "supplement-design-producer",
    "supplement-design-work-reviewer", "supplement-design-closeout",
)
OUTCOME_PARTY_KINDS_V3: dict[str, str] = {
    "prompter": "custodian",
    "design-planner": "dispatch_run",
    "design-plan-reviewer": "dispatch_run",
    "design-producer": "dispatch_run",
    "design-work-reviewer": "dispatch_run",
    "design-closeout": "dispatch_run",
    **dict.fromkeys(SUPPLEMENT_DESIGN_ROLES, "dispatch_run"),
}
PRIOR_ATTEMPT_2_ID = "rc010-w2-heldout-2"
PRIOR_ATTEMPT_2_DISPOSITION = "terminal_stopped_pre_seal"
PRIOR_ATTEMPT_2_STOP_CODE = "w2_selection:unfilled_slot"
PRIOR_ATTEMPT_2_STOP_STEP = "R2.3 (select, iteration 3)"
PRIOR_ATTEMPT_2_ITERATIONS = 2
PRIOR_ATTEMPT_2_FIELDS: tuple[str, ...] = (
    "attempt_id", "result_sha256", "cells_record_sha256", "exclusions_sha256", "iterations", "binding_sha256",
    "scorecard_sha256", "disposition", "stop_code", "stop_step",
)
BASES: tuple[str, ...] = ("round1_unanimous_ge_0.95", "round2+prompter", "round2+maintainer", "referred+maintainer")
MAINTAINER_BASES: tuple[str, ...] = ("round2+maintainer", "referred+maintainer")
COUNT_FIELDS: tuple[str, ...] = ("round1_settled", "round2_settled", "referred", "overlap_pairs", "by_basis", "pairs")
CARRIED_PAIRS = 801
JUDGED_PAIRS = 339
REPLACED = 6
MAX_ROUNDS = 3
SELECTED = 12
SUPPLEMENT_FIELDS: tuple[str, ...] = (
    "base_pending_ledger_sha256", "base_disposition_sha256", "base_source_attestation_sha256",
    "base_allocation_sha256", "withdrawn", "added", "carried", "judged", "members", "council_pairs_sha256",
    "council_cases_sha256", "instructions_sha256", "prompter_review_sha256", "maintainer_review_sha256",
    "historical_index_sha256", "brief_sha256", "probe_rounds", "probe_lines_sha256", "probe_receipts_sha256",
    "reranked_from_attempt_1", "reranked_by_target",
)
# Each pinned field and the custody pin it must equal; ``None`` pins refuse ``<code>_unpinned``.
PINNED: tuple[tuple[str, str], ...] = (
    ("base_pending_ledger_sha256", "BASE_PENDING_LEDGER_SHA256"),
    ("base_disposition_sha256", "BASE_DISPOSITION_SHA256"),
    ("base_source_attestation_sha256", "BASE_SOURCE_ATTESTATION_SHA256"),
    ("base_allocation_sha256", "BASE_ALLOCATION_SHA256"),
    ("council_pairs_sha256", "SUPPLEMENT_COUNCIL_PAIRS_SHA256"),
    ("council_cases_sha256", "APPROVED_COUNCIL_CASES_SHA256"),
)
_COMMITMENT = re.compile(r"\A[0-9a-f]{64}\Z")


def name(value: object) -> str:
    """The council intake's member rule (a non-empty string) with a length bound."""
    require(type(value) is str and 0 < len(value) <= MAX_NAME_CHARS, f"{_CODE}:name")
    return str(value)


def parties(rows: object, kinds: Mapping[str, str], minimum: int) -> dict[str, set[str]]:
    """Sorted, distinct ``{role, kind, identifier, tunes_retrieval}`` rows over ``kinds``, by role."""
    if not (isinstance(rows, list) and minimum <= len(rows) <= MAX_PARTIES):
        fail(f"{_CODE}:party_census")
    encoded = [canonical_bytes(party, ascii_only=True) for party in rows]
    require(encoded == sorted(set(encoded)), f"{_CODE}:party_order")
    roles: dict[str, set[str]] = {role: set() for role in kinds}
    for value in rows:
        party = check_keys(value, ("role", "kind", "identifier", "tunes_retrieval"), f"{_CODE}:party")
        role = party["role"]
        require(role in kinds and party["kind"] == kinds[role], f"{_CODE}:party_role")
        require(party["tunes_retrieval"] is False, f"{_CODE}:tunes_retrieval")
        identifier = (digest_value(party["identifier"], f"{_CODE}:dispatch_run") if party["kind"] == "dispatch_run"
                      else name(party["identifier"]))
        require(identifier not in roles[role], f"{_CODE}:party_reused")
        roles[role].add(identifier)
    require(all(roles[role] for role in SUPPLEMENT_AUTHOR_ROLES if role in kinds), f"{_CODE}:author_parties")
    return roles


def prior_attempt_2(row: object, attempt_1: Mapping[str, Any]) -> None:
    """Attempt 2's row: three distinct file digests, none of them attempt 1's, and the fixed values."""
    item = check_keys(row, PRIOR_ATTEMPT_2_FIELDS, f"{_CODE}:prior_attempts")
    digests = [digest_value(item[field], f"{_CODE}:prior_attempt_2")
               for field in ("result_sha256", "cells_record_sha256", "exclusions_sha256")]
    require((item["attempt_id"], item["disposition"], item["stop_code"], item["stop_step"], item["binding_sha256"],
             item["scorecard_sha256"]) == (PRIOR_ATTEMPT_2_ID, PRIOR_ATTEMPT_2_DISPOSITION,
                                           PRIOR_ATTEMPT_2_STOP_CODE, PRIOR_ATTEMPT_2_STOP_STEP, None, None)
            and type(item["iterations"]) is int and item["iterations"] == PRIOR_ATTEMPT_2_ITERATIONS
            and len({*digests, attempt_1["binding_sha256"], attempt_1["scorecard_sha256"]}) == 5,
            f"{_CODE}:prior_attempts")


def counts(value: object, pairs: int) -> dict[str, Any]:
    """One of ``compose``'s count blocks: by ``basis``, with the derived fields and ``pairs`` as stated."""
    row = check_keys(value, COUNT_FIELDS, f"{_CODE}:supplement_counts")
    by_basis = check_keys(row["by_basis"], BASES, f"{_CODE}:supplement_counts")
    numbers = [row[field] for field in COUNT_FIELDS if field != "by_basis"] + list(by_basis.values())
    require(all(type(number) is int and number >= 0 for number in numbers)
            and (row["round1_settled"], row["round2_settled"], row["referred"])
            == (by_basis[BASES[0]], by_basis[BASES[1]] + by_basis[BASES[2]], by_basis[BASES[3]])
            and sum(by_basis.values()) == row["pairs"] == pairs and row["overlap_pairs"] <= pairs,
            f"{_CODE}:supplement_counts")
    return row


def _commitments(value: object) -> set[str]:
    if not isinstance(value, list):
        fail(f"{_CODE}:supplement_commitments")
    require(len(value) == REPLACED and all(type(item) is str and _COMMITMENT.match(item) for item in value)
            and value == sorted(set(value)), f"{_CODE}:supplement_commitments")
    return set(value)


def read_supplement(section: object, pins: Mapping[str, Any], *, pairs: int, members: set[str],
                    journals: set[str], prompter_review: str) -> bool:
    """Authenticate ``supplement``; returns whether a maintainer review is recorded (and so required as a party)."""
    row = check_keys(section, SUPPLEMENT_FIELDS, f"{_CODE}:supplement")
    for field in SUPPLEMENT_FIELDS:
        if field.endswith("_sha256") and not (field == "maintainer_review_sha256" and row[field] is None):
            digest_value(row[field], f"{_CODE}:{field}")
    require(row["prompter_review_sha256"] != prompter_review, f"{_CODE}:prompter_review_reused")
    for field, pin in PINNED:
        if pins[pin] is None:
            fail(f"{_CODE}:{field.removesuffix('_sha256')}_unpinned")
        require(row[field] == pins[pin], f"{_CODE}:supplement_pins")
    require(_commitments(row["withdrawn"]).isdisjoint(_commitments(row["added"])), f"{_CODE}:supplement_commitments")
    carried, judged = counts(row["carried"], CARRIED_PAIRS), counts(row["judged"], JUDGED_PAIRS)
    require(carried["pairs"] + judged["pairs"] == pairs, f"{_CODE}:supplement_counts")
    expected = pins["SUPPLEMENT_COUNCIL_COUNTS"]
    if expected is None:
        fail(f"{_CODE}:supplement_counts_unpinned")
    require(canonical_bytes({"carried": carried, "judged": judged}) == canonical_bytes(expected),
            f"{_CODE}:supplement_counts")
    supplement_members = row["members"]
    require(isinstance(supplement_members, dict) and set(supplement_members) == members, f"{_CODE}:supplement_members")
    own = {digest_value(check_keys(value, ("journal_sha256",), f"{_CODE}:supplement_members")["journal_sha256"],
                        f"{_CODE}:journal_sha256") for value in supplement_members.values()}
    require(len(own) == len(members) and own.isdisjoint(journals), f"{_CODE}:journal_reused")
    maintained = sum(block["by_basis"][basis] for block in (carried, judged) for basis in MAINTAINER_BASES) > 0
    require((row["maintainer_review_sha256"] is not None) == maintained, f"{_CODE}:maintainer_review")
    rounds = check_keys(row["probe_rounds"], ("A", "B"), f"{_CODE}:probe_rounds")
    for label in ("A", "B"):
        integer(rounds[label], f"{_CODE}:probe_rounds", 1, MAX_ROUNDS)
    integer(row["reranked_from_attempt_1"], f"{_CODE}:reranked_from_attempt_1", 0, SELECTED)
    reranked = row["reranked_by_target"]
    require(isinstance(reranked, dict) and all(type(key) is str and type(value) is int and value >= 0
                                                for key, value in reranked.items()), f"{_CODE}:reranked_by_target")
    return maintained
