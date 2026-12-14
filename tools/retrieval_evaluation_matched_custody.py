"""Read the W2 matched custody record v1 (binding v2) or v3 (binding v3) (ADR 0240 decisions 1 and 3; ADR 0241; ADR 0242).

The record ``cloe-w2-matched-custody-record-v1`` is canonical ASCII JSON whose top-level keys are exactly ``schema``,
``construction``, ``screen``, ``council``, ``case_exposure`` and ``cohort``. It holds commitments, counts, model
identifiers, thresholds and fixed enumerations only: no case text, labels, paths or pair rows.

The pins below are literal copies of the W2 construction modules' constants. Importing those modules would pull the
W2 council intake, source attestation, source screen and their bounded CLI into the binding module's import graph,
which the rank admission and request projection share. A unit test keeps every copy equal to its source constant.

``construction.census.eligible`` is the three-status eligible count: candidates whose every pair is ``distinct`` on
``semantic``, ``exact`` and ``near_source``. It equals the size of the overlap receipt's ``eligible`` set, not the
intake's ``semantic_eligible``.

**Record v2** (``cloe-w2-matched-custody-record-v2``, W2-RERUN-4) was v1 plus three sections. No binding v3 was ever
sealed with it (attempt 2 stopped before its seal), and it is no longer read: binding v3 now requires record v3.

- ``cell_feasibility``: ``record_sha256`` and ``exclusions_sha256`` equal to those pins, ``iterations`` (1 to 4),
  ``eligible_after_exclusions`` (12 to ``construction.census.eligible``), the final record's nine-count ``census`` and
  ``excluded_by_arm``: for each of the six arms, a non-negative count for each of the six exclusion reasons;
- ``prior_attempts``: exactly one row, attempt ``rc010-w2-heldout-1``, with its binding and scorecard file digests
  and the disposition ``terminal_not_accepted_superseded``;
- ``outcome_exposure``: ``parties`` in ``case_exposure``'s row shape over ``OUTCOME_PARTY_KINDS``, each
  ``tunes_retrieval`` false, exactly one ``prompter`` equal to ``case_exposure``'s and every design-dispatch role at
  least once; ``attested_by`` is ``custodian``.

**Record v3** (``cloe-w2-matched-custody-record-v3``, W2-SUPP-4; W2 supplement spec, "Custody record v3") is read only
when the caller passes binding v3's cell pins, and is then the only version accepted. It is v2's sections with these
changes (the v3 checks live in ``retrieval_evaluation_matched_custody_supplement``):

- ``construction`` and ``screen`` bind the new ledger, composed disposition and P1 census at the ``APPROVED_*`` pins and
  ``BODY_SCREEN_PAIRS``; ``screen.screen_inputs_sha256`` must equal ``APPROVED_SCREEN_INPUTS_SHA256``;
- ``council`` is the base (attempt-2) council, unchanged, at the ``BASE_*`` pins and ``COUNCIL_COUNTS``;
- ``supplement`` is new; ``case_exposure`` adds the supplement author roles and the optional ``maintainer`` referee;
  ``prior_attempts`` has two rows; ``outcome_exposure`` adds the supplement design roles and ``repository_public``.

**Pins.** ``BASE_*`` hold attempt 2's values: the pending ledger, council disposition, council pairs and case files and
the body-screen census. Record v1 (attempt 1's) and every record's ``council`` are checked against them, so P1 and P2
move only the ``APPROVED_*``, ``BODY_SCREEN_PAIRS`` and new pins and attempt 1's record still reads. The pins that are
``None`` until a pin commit refuse ``matched_custody:*_unpinned`` while unset.
"""

from __future__ import annotations

from typing import Any

import retrieval_evaluation_matched_custody_supplement as supplement
from retrieval_evaluation_matched_custody_supplement import (
    OUTCOME_PARTY_KINDS_V3, PARTY_KINDS_V3, SUPPLEMENT_AUTHOR_SIDES, name as _name,
    parties as _parties,
)
from retrieval_supplement_primitives import (
    canonical_bytes, check_keys, digest_value, fail, integer, require, strict_json,
)

CUSTODY_SCHEMA = "cloe-w2-matched-custody-record-v1"
CUSTODY_V2_SCHEMA = "cloe-w2-matched-custody-record-v2"
CUSTODY_V3_SCHEMA = "cloe-w2-matched-custody-record-v3"
PRIOR_ATTEMPT_ID = "rc010-w2-heldout-1"
PRIOR_DISPOSITION = "terminal_not_accepted_superseded"
OUTCOME_PARTY_KINDS: dict[str, str] = {
    "prompter": "custodian",
    "design-planner": "dispatch_run",
    "design-plan-reviewer": "dispatch_run",
    "design-producer": "dispatch_run",
    "design-work-reviewer": "dispatch_run",
    "design-closeout": "dispatch_run",
}
CELL_CENSUS_FIELDS: tuple[str, ...] = (
    "routes", "planned", "planned_feasible", "not_completed", "unplanned_floor_hits", "baseline_unreachable_gold",
    "nonbaseline_unreachable_gold", "unattributed", "unplanned_unreachable",
)
EXCLUSION_REASONS: tuple[str, ...] = (
    "pinned_mismatch", "not_completed", "unplanned_floor_hit", "gold_reachability", "native_surface", "unattributed",
)
ARMS: tuple[str, ...] = (
    "native_tools_baseline", "current_graph_baseline:sqlite", "current_graph_baseline:postgresql",
    "captured_projection_reference:sqlite", "captured_projection_reference:postgresql", "postgres_native_fts:postgresql",
)
APPROVED_PROTOCOL_SHA256 = "sha256:01650a1917e07da32f5c3e84c2ed8da3a466c17ab957cf3f038fff8152f89383"
APPROVED_PENDING_LEDGER_SHA256 = "sha256:714532d46fab5fa8453dd0134d8335ffb41d721bfd57047842d13ead04c1894e"
APPROVED_DISPOSITION_SHA256 = "sha256:f8941edda9cc5822ffa966e75faa400be055d280b7eedcf6d4816f622fc09e6c"
APPROVED_COUNCIL_PAIRS_SHA256 = "sha256:70b4a7fb37f3e6ce193f8a1a8096398fab14ad36d8182b937d834f577016b7bd"
APPROVED_COUNCIL_CASES_SHA256 = "sha256:dd585b00e1a7aba7bd727b4a4e444f000906b12ec3a97bc3ffa64614b2d3198e"
# The body-screen inputs digest; ``None`` until W2-SUPP-P1 pins it (W2 supplement spec, R8).
APPROVED_SCREEN_INPUTS_SHA256: str | None = "sha256:7a8d18fffcea6c0f107251accc4fc58c26776833684925d6a5914d36c9686648"
# Attempt 2's (base) values, never moved by P1 or P2: literal copies of ``pool.BASE_PENDING_LEDGER_SHA256`` and
# ``compose.BASE_DISPOSITION_SHA256``/``BASE_COUNCIL_CASES_SHA256``, and the pre-P1/P2 pairs-file and census values.
BASE_PENDING_LEDGER_SHA256 = "sha256:dcf19d0eb7a688004c303369e7ae2624b1fb4cf893c5899e4bef640484277d39"
BASE_DISPOSITION_SHA256 = "sha256:5c29069f6deaf768f2dd126876cda061d03c79d184fe7dcf42093143a3fc5ff1"
BASE_COUNCIL_PAIRS_SHA256 = "sha256:c41690cc1efc780a55f67594f2b7ddce76ba22e46972193d315d1dd59ddb7600"
BASE_COUNCIL_CASES_SHA256 = "sha256:3a80ed9584d47dc2c78911f90a3e5b1c1de8946d119b419f88f7eb763f146128"
BASE_BODY_SCREEN_PAIRS = 825
# Literal copy of ``compose.BASE_SOURCE_ATTESTATION_SHA256``; ``None`` until W2-SUPP-P1.
BASE_SOURCE_ATTESTATION_SHA256: str | None = "sha256:cdc03681533c1bea8050afef1e7222d802be75d77085a9e7f27c64aeaddc39f9"
# Allocation v2 and v1: literal copies of the binding's ``APPROVED_ALLOCATION_SHA256`` and ``LEGACY_ALLOCATION_SHA256``.
ALLOCATION_SHA256 = "sha256:1047e6a5c7968909e0ffa668da8bedc0a217acea5d5cb71a6f3fb000958743ff"
BASE_ALLOCATION_SHA256 = "sha256:6e0213b780b232069c763aa06ce6ed24da14af412e3078585f653fabb5e48a93"
# W2-SUPP-P2: the supplement pairs-file digest, ``{"carried": counts, "judged": counts}`` as ``compose`` reports them,
# and attempt 1's selection document (read by the sealer only). ``None`` until P2.
SUPPLEMENT_COUNCIL_PAIRS_SHA256: str | None = "sha256:d79feaa004d4e44d00d17994fccf6b64f2923322a15a1daa1330f43b56f5ae0e"
SUPPLEMENT_COUNCIL_COUNTS: dict[str, Any] | None = {
    "carried": {
        "by_basis": {"referred+maintainer": 0, "round1_unanimous_ge_0.95": 762, "round2+maintainer": 0,
                     "round2+prompter": 39},
        "overlap_pairs": 2, "pairs": 801, "referred": 0, "round1_settled": 762, "round2_settled": 39,
    },
    "judged": {
        "by_basis": {"referred+maintainer": 0, "round1_unanimous_ge_0.95": 338, "round2+maintainer": 0,
                     "round2+prompter": 1},
        "overlap_pairs": 0, "pairs": 339, "referred": 0, "round1_settled": 338, "round2_settled": 1,
    },
}
PRIOR_SELECTION_SHA256: str | None = "sha256:5a66d2f5c0ea9c5d0481a04bcefa67e9a7694c2e1569914eda8dd2351dde7ffe"
CANDIDATES = 24
HISTORICAL = 36
BODY_SCREEN_PAIRS = 730
SELECTED = 12
COUNCIL_MEMBERS = 3
SCREEN_PARAMETERS: dict[str, Any] = {
    "bindings": ["companion", "core", "feeds", "mailbox"],
    "body_bindings": ["companion", "core"],
    "generated_component": "generated",
    "max_record_bytes": 16 * 1024 * 1024,
    "max_screen_body_bytes": 256 * 1024,
    "normalization": "utf8_nfkc_casefold_collapsed_whitespace",
    "shingle_tokens": 3,
    "similarity": "jaccard",
    "threshold": {"denominator": 5, "numerator": 4},
    "tokenizer": "utf8_nfkc_casefold_word",
}
COUNCIL_COUNTS: dict[str, int] = {"round1_settled": 1096, "round2_settled": 44, "referred": 0, "overlap_pairs": 2}
COUNCIL_THRESHOLDS: dict[str, float] = {"settle_confidence": 0.95, "referral_threshold": 0.05}
PARTY_KINDS: dict[str, str] = {
    "council_member": "model_provider",
    "prompter": "custodian",
    "cohort-author": "dispatch_run",
    "direct-author": "dispatch_run",
    "cohort-author-review": "dispatch_run",
    "direct-author-review": "dispatch_run",
}
REQUIRED_AUTHOR_ROLES: tuple[str, ...] = ("cohort-author", "direct-author")
TOOL_NAMES: tuple[str, ...] = ("source_attestation", "council_intake", "selection")
CONSTRUCTION_DIGESTS: tuple[str, ...] = (
    "protocol_sha256", "allocation_sha256", "inventory_sha256", "history_sha256", "pending_ledger_sha256",
    "council_disposition_sha256", "label_map_sha256", "source_attestation_sha256", "pair_ledger_sha256",
    "overlap_receipt_sha256", "selection_sha256", "source_projection_sha256",
)
CENSUS_FIELDS: tuple[str, ...] = (
    "candidates", "historical", "historical_pairs", "internal_pairs", "pairs", "eligible", "selected",
)
MIN_PARTIES = COUNCIL_MEMBERS + 1 + len(REQUIRED_AUTHOR_ROLES)
_CODE = "matched_custody"


def supplement_pins() -> dict[str, Any]:
    """The pins record v3's ``supplement`` is checked against, read now (tests and pin commits move them)."""
    return {pin: globals()[pin] for _, pin in supplement.PINNED} | {
        "SUPPLEMENT_COUNCIL_COUNTS": SUPPLEMENT_COUNCIL_COUNTS}


def _construction(section: object, allocation_sha256: str, v3: bool) -> int:
    row = check_keys(section, (*CONSTRUCTION_DIGESTS, "census"), f"{_CODE}:construction")
    for field in CONSTRUCTION_DIGESTS:
        digest_value(row[field], f"{_CODE}:{field}")
    pins = ((APPROVED_PENDING_LEDGER_SHA256, APPROVED_DISPOSITION_SHA256) if v3
            else (BASE_PENDING_LEDGER_SHA256, BASE_DISPOSITION_SHA256))
    require((row["protocol_sha256"], row["pending_ledger_sha256"], row["council_disposition_sha256"],
             row["allocation_sha256"]) == (APPROVED_PROTOCOL_SHA256, *pins, allocation_sha256)
            and (not v3 or allocation_sha256 == ALLOCATION_SHA256), f"{_CODE}:construction_pins")
    census = check_keys(row["census"], CENSUS_FIELDS, f"{_CODE}:census")
    require(all(type(census[field]) is int for field in CENSUS_FIELDS), f"{_CODE}:census")
    candidates, historical = census["candidates"], census["historical"]
    require((candidates, historical) == (CANDIDATES, HISTORICAL)
            and census["historical_pairs"] == candidates * historical
            and census["internal_pairs"] == candidates * (candidates - 1) // 2
            and census["pairs"] == census["historical_pairs"] + census["internal_pairs"]
            and SELECTED <= census["eligible"] <= candidates and census["selected"] == SELECTED,
            f"{_CODE}:census")
    return int(census["pairs"])


def _screen(section: object, pairs: int, v3: bool) -> None:
    row = check_keys(section, (
        "parameters", "screen_inputs_sha256", "tool_sha256s", "body_measured", "identity_screened",
        "no_source_records", "procedure", "audit",
    ), f"{_CODE}:screen")
    require(canonical_bytes(row["parameters"]) == canonical_bytes(SCREEN_PARAMETERS), f"{_CODE}:screen_parameters")
    digest_value(row["screen_inputs_sha256"], f"{_CODE}:screen_inputs_sha256")
    tools = check_keys(row["tool_sha256s"], TOOL_NAMES, f"{_CODE}:tool_sha256s")
    for name in TOOL_NAMES:
        digest_value(tools[name], f"{_CODE}:tool_sha256")
    body = integer(row["body_measured"], f"{_CODE}:body_measured", 0, pairs)
    identity = integer(row["identity_screened"], f"{_CODE}:identity_screened", 0, pairs)
    no_source = integer(row["no_source_records"], f"{_CODE}:no_source_records", 0, pairs)
    require(body == (BODY_SCREEN_PAIRS if v3 else BASE_BODY_SCREEN_PAIRS) and body + identity + no_source == pairs,
            f"{_CODE}:screen_census")
    require(row["procedure"] == "council_exhaustive" and row["audit"] is None, f"{_CODE}:screen_procedure")
    if v3:
        if APPROVED_SCREEN_INPUTS_SHA256 is None:
            fail(f"{_CODE}:screen_inputs_unpinned")
        require(row["screen_inputs_sha256"] == APPROVED_SCREEN_INPUTS_SHA256, f"{_CODE}:screen_inputs")


def _council(section: object, pairs: int) -> tuple[set[str], set[str]]:
    """The base council's member names and journal digests, at the ``BASE_*`` pins under every version."""
    row = check_keys(section, (
        "members", *COUNCIL_THRESHOLDS, *COUNCIL_COUNTS, "council_pairs_sha256", "council_cases_sha256",
        "prompter_review_sha256",
    ), f"{_CODE}:council")
    members = row["members"]
    require(isinstance(members, dict) and len(members) == COUNCIL_MEMBERS, f"{_CODE}:members")
    journals = set()
    for name, value in members.items():
        member = check_keys(value, ("model_effort", "journal_sha256"), f"{_CODE}:member")
        _name(name)
        _name(member["model_effort"])
        journals.add(digest_value(member["journal_sha256"], f"{_CODE}:journal_sha256"))
    require(len(journals) == COUNCIL_MEMBERS, f"{_CODE}:journal_reused")
    require(all(type(row[field]) is float and row[field] == value for field, value in COUNCIL_THRESHOLDS.items()),
            f"{_CODE}:council_thresholds")
    require(all(type(row[field]) is int and row[field] == value for field, value in COUNCIL_COUNTS.items())
            and row["round1_settled"] + row["round2_settled"] + row["referred"] == pairs, f"{_CODE}:council_counts")
    require((row["council_pairs_sha256"], row["council_cases_sha256"])
            == (BASE_COUNCIL_PAIRS_SHA256, BASE_COUNCIL_CASES_SHA256), f"{_CODE}:council_pins")
    digest_value(row["prompter_review_sha256"], f"{_CODE}:prompter_review_sha256")
    return set(members), journals


def _case_exposure(section: object, members: set[str], v3: bool) -> dict[str, set[str]]:
    row = check_keys(section, ("parties", "implementation_dispatch_access", "closed_at"), f"{_CODE}:case_exposure")
    require(row["implementation_dispatch_access"] is False, f"{_CODE}:implementation_access")
    require(row["closed_at"] == "seal", f"{_CODE}:closed_at")
    kinds = PARTY_KINDS_V3 if v3 else PARTY_KINDS
    roles = _parties(row["parties"], kinds, MIN_PARTIES)
    require(roles["council_member"] == members, f"{_CODE}:council_parties")
    require(len(roles["prompter"]) == 1, f"{_CODE}:prompter")
    require(all(roles[role] for role in REQUIRED_AUTHOR_ROLES), f"{_CODE}:author_parties")
    sides = [(("cohort-author", "cohort-author-review"), ("direct-author", "direct-author-review")),
             *((SUPPLEMENT_AUTHOR_SIDES,) if v3 else ())]
    for left, right in sides:
        require(set().union(*(roles[role] for role in left)).isdisjoint(set().union(*(roles[role] for role in right))),
                f"{_CODE}:party_reused")
    return roles


def _counts(value: object, fields: tuple[str, ...], code: str) -> dict[str, int]:
    row = check_keys(value, fields, code)
    require(all(type(row[field]) is int and row[field] >= 0 for field in fields), code)
    return row


def _cell_feasibility(section: object, cell_pins: tuple[str, str], eligible: int) -> None:
    row = check_keys(section, ("record_sha256", "exclusions_sha256", "iterations", "eligible_after_exclusions",
                               "census", "excluded_by_arm"), f"{_CODE}:cell_feasibility")
    require((row["record_sha256"], row["exclusions_sha256"]) == cell_pins, f"{_CODE}:cell_pins")
    integer(row["iterations"], f"{_CODE}:iterations", 1, 4)
    integer(row["eligible_after_exclusions"], f"{_CODE}:eligible_after_exclusions", SELECTED, eligible)
    _counts(row["census"], CELL_CENSUS_FIELDS, f"{_CODE}:cell_census")
    arms = check_keys(row["excluded_by_arm"], ARMS, f"{_CODE}:excluded_by_arm")
    for arm in ARMS:
        _counts(arms[arm], EXCLUSION_REASONS, f"{_CODE}:excluded_by_arm")


def _prior_attempt(row: object) -> None:
    """Attempt 1's row: its binding and scorecard file digests (distinct) and its disposition."""
    item = check_keys(row, ("attempt_id", "binding_sha256", "scorecard_sha256", "disposition"),
                      f"{_CODE}:prior_attempts")
    require(item["attempt_id"] == PRIOR_ATTEMPT_ID and item["disposition"] == PRIOR_DISPOSITION,
            f"{_CODE}:prior_attempts")
    require(digest_value(item["binding_sha256"], f"{_CODE}:prior_binding")
            != digest_value(item["scorecard_sha256"], f"{_CODE}:prior_scorecard"), f"{_CODE}:prior_attempts")


def _outcome_exposure(section: object, roles: dict[str, set[str]]) -> None:
    """Record v3's outcome exposure: the prompter, every design role, ``repository_public`` and no author identifier."""
    row = check_keys(section, ("parties", "attested_by", "repository_public"), f"{_CODE}:outcome_exposure")
    require(row["attested_by"] == "custodian" and row["repository_public"] is True, f"{_CODE}:attested_by")
    outcome = _parties(row["parties"], OUTCOME_PARTY_KINDS_V3, len(OUTCOME_PARTY_KINDS_V3))
    require(outcome["prompter"] == roles["prompter"] and all(outcome.values()), f"{_CODE}:outcome_parties")
    authors = set().union(*(roles[role] for role in supplement.AUTHOR_ROLES))
    require(authors.isdisjoint(set().union(*outcome.values())), f"{_CODE}:outcome_authors")


def read_custody_record(
    raw: bytes, *, allocation_sha256: str, catalog_sha256: str, cases_sha256: str, freshness_sha256: str,
    cell_pins: tuple[str, str] | None = None,
) -> dict[str, Any]:
    """Authenticate the custody record's shape, census arithmetic, pins and ``cohort`` cross-binds.

    ``cell_pins`` (binding v3's ``cell_feasibility`` and ``cell_exclusions`` digests) selects record v3; without it
    the record must be v1. Record v2 is refused either way (``matched_custody:encoding``).
    """
    v3 = cell_pins is not None
    sections = ("cell_feasibility", "prior_attempts", "outcome_exposure", "supplement") if v3 else ()
    record = check_keys(strict_json(raw), (
        "schema", "construction", "screen", "council", "case_exposure", "cohort", *sections,
    ), _CODE)
    require(record["schema"] == (CUSTODY_V3_SCHEMA if v3 else CUSTODY_SCHEMA)
            and raw == canonical_bytes(record, ascii_only=True), f"{_CODE}:encoding")
    pairs = _construction(record["construction"], allocation_sha256, v3)
    _screen(record["screen"], pairs, v3)
    members, journals = _council(record["council"], pairs)
    roles = _case_exposure(record["case_exposure"], members, v3)
    cohort = check_keys(record["cohort"], ("catalog_sha256", "cases_sha256", "freshness_sha256"), f"{_CODE}:cohort")
    require((cohort["catalog_sha256"], cohort["cases_sha256"], cohort["freshness_sha256"])
            == (catalog_sha256, cases_sha256, freshness_sha256), f"{_CODE}:cohort")
    if cell_pins is not None:
        _cell_feasibility(record["cell_feasibility"], cell_pins, record["construction"]["census"]["eligible"])
        prior = record["prior_attempts"]
        if not (isinstance(prior, list) and len(prior) == 2):
            fail(f"{_CODE}:prior_attempts")
        _prior_attempt(prior[0])
        supplement.prior_attempt_2(prior[1], prior[0])
        _outcome_exposure(record["outcome_exposure"], roles)
        maintained = supplement.read_supplement(record["supplement"], supplement_pins(), pairs=pairs,
                                                members=members, journals=journals,
                                                prompter_review=record["council"]["prompter_review_sha256"])
        require(bool(roles["maintainer"]) == maintained and len(roles["maintainer"]) <= 1, f"{_CODE}:maintainer")
    return record
