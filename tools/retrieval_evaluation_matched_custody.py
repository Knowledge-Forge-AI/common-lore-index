"""Read the W2 matched custody record v1 (binding v2) or v2 (binding v3) (ADR 0240 decisions 1 and 3; ADR 0241).

The record ``cloe-w2-matched-custody-record-v1`` is canonical ASCII JSON whose top-level keys are exactly ``schema``,
``construction``, ``screen``, ``council``, ``case_exposure`` and ``cohort``. It holds commitments, counts, model
identifiers, thresholds and fixed enumerations only: no case text, labels, paths or pair rows.

The pins below are literal copies of the W2 construction modules' constants. Importing those modules would pull the
W2 council intake, source attestation, source screen and their bounded CLI into the binding module's import graph,
which the rank admission and request projection share. A unit test keeps every copy equal to its source constant.

``construction.census.eligible`` is the three-status eligible count: candidates whose every pair is ``distinct`` on
``semantic``, ``exact`` and ``near_source``. It equals the size of the overlap receipt's ``eligible`` set, not the
intake's ``semantic_eligible``.

**Record v2** (``cloe-w2-matched-custody-record-v2``, W2-RERUN-4) is v1 plus three sections, read only when the caller
passes binding v3's ``cell_feasibility`` and ``cell_exclusions`` pins (and refused otherwise):

- ``cell_feasibility``: ``record_sha256`` and ``exclusions_sha256`` equal to those pins, ``iterations`` (1 to 4),
  ``eligible_after_exclusions`` (12 to ``construction.census.eligible``), the final record's nine-count ``census`` and
  ``excluded_by_arm``: for each of the six arms, a non-negative count for each of the six exclusion reasons;
- ``prior_attempts``: exactly one row, attempt ``rc010-w2-heldout-1``, with its binding and scorecard file digests
  and the disposition ``terminal_not_accepted_superseded``;
- ``outcome_exposure``: ``parties`` in ``case_exposure``'s row shape over ``OUTCOME_PARTY_KINDS``, each
  ``tunes_retrieval`` false, exactly one ``prompter`` equal to ``case_exposure``'s and every design-dispatch role at
  least once; ``attested_by`` is ``custodian``.
"""

from __future__ import annotations

from typing import Any

from retrieval_supplement_primitives import (
    canonical_bytes, check_keys, digest_value, fail, integer, require, strict_json,
)

CUSTODY_SCHEMA = "cloe-w2-matched-custody-record-v1"
CUSTODY_V2_SCHEMA = "cloe-w2-matched-custody-record-v2"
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
APPROVED_PENDING_LEDGER_SHA256 = "sha256:dcf19d0eb7a688004c303369e7ae2624b1fb4cf893c5899e4bef640484277d39"
APPROVED_DISPOSITION_SHA256 = "sha256:5c29069f6deaf768f2dd126876cda061d03c79d184fe7dcf42093143a3fc5ff1"
APPROVED_COUNCIL_PAIRS_SHA256 = "sha256:c41690cc1efc780a55f67594f2b7ddce76ba22e46972193d315d1dd59ddb7600"
APPROVED_COUNCIL_CASES_SHA256 = "sha256:3a80ed9584d47dc2c78911f90a3e5b1c1de8946d119b419f88f7eb763f146128"
# The body-screen inputs digest; ``None`` until W2-SUPP-P1 pins it (W2 supplement spec, R8).
APPROVED_SCREEN_INPUTS_SHA256: str | None = None
CANDIDATES = 24
HISTORICAL = 36
BODY_SCREEN_PAIRS = 825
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
MAX_PARTIES = 64
MAX_NAME_CHARS = 256
_CODE = "matched_custody"


def _name(value: object) -> str:
    """The council intake's member rule (a non-empty string) with a length bound."""
    require(type(value) is str and 0 < len(value) <= MAX_NAME_CHARS, f"{_CODE}:name")
    return str(value)


def _construction(section: object, allocation_sha256: str) -> int:
    row = check_keys(section, (*CONSTRUCTION_DIGESTS, "census"), f"{_CODE}:construction")
    for field in CONSTRUCTION_DIGESTS:
        digest_value(row[field], f"{_CODE}:{field}")
    require((row["protocol_sha256"], row["pending_ledger_sha256"], row["council_disposition_sha256"],
             row["allocation_sha256"]) == (APPROVED_PROTOCOL_SHA256, APPROVED_PENDING_LEDGER_SHA256,
                                           APPROVED_DISPOSITION_SHA256, allocation_sha256),
            f"{_CODE}:construction_pins")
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


def _screen(section: object, pairs: int) -> None:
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
    require(body == BODY_SCREEN_PAIRS and body + identity + no_source == pairs, f"{_CODE}:screen_census")
    require(row["procedure"] == "council_exhaustive" and row["audit"] is None, f"{_CODE}:screen_procedure")


def _council(section: object, pairs: int) -> set[str]:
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
            and row["round1_settled"] + row["round2_settled"] == pairs, f"{_CODE}:council_counts")
    require((row["council_pairs_sha256"], row["council_cases_sha256"])
            == (APPROVED_COUNCIL_PAIRS_SHA256, APPROVED_COUNCIL_CASES_SHA256), f"{_CODE}:council_pins")
    digest_value(row["prompter_review_sha256"], f"{_CODE}:prompter_review_sha256")
    return set(members)


def _parties(parties: object, kinds: dict[str, str], minimum: int) -> dict[str, set[str]]:
    """Sorted, distinct ``{role, kind, identifier, tunes_retrieval}`` rows over ``kinds``, by role."""
    if not (isinstance(parties, list) and minimum <= len(parties) <= MAX_PARTIES):
        fail(f"{_CODE}:party_census")
    encoded = [canonical_bytes(party, ascii_only=True) for party in parties]
    require(encoded == sorted(set(encoded)), f"{_CODE}:party_order")
    roles: dict[str, set[str]] = {role: set() for role in kinds}
    for value in parties:
        party = check_keys(value, ("role", "kind", "identifier", "tunes_retrieval"), f"{_CODE}:party")
        role = party["role"]
        require(role in kinds and party["kind"] == kinds[role], f"{_CODE}:party_role")
        require(party["tunes_retrieval"] is False, f"{_CODE}:tunes_retrieval")
        identifier = (digest_value(party["identifier"], f"{_CODE}:dispatch_run") if party["kind"] == "dispatch_run"
                      else _name(party["identifier"]))
        require(identifier not in roles[role], f"{_CODE}:party_reused")
        roles[role].add(identifier)
    return roles


def _case_exposure(section: object, members: set[str]) -> set[str]:
    row = check_keys(section, ("parties", "implementation_dispatch_access", "closed_at"), f"{_CODE}:case_exposure")
    require(row["implementation_dispatch_access"] is False, f"{_CODE}:implementation_access")
    require(row["closed_at"] == "seal", f"{_CODE}:closed_at")
    roles = _parties(row["parties"], PARTY_KINDS, MIN_PARTIES)
    require(roles["council_member"] == members, f"{_CODE}:council_parties")
    require(len(roles["prompter"]) == 1, f"{_CODE}:prompter")
    require(all(roles[role] for role in REQUIRED_AUTHOR_ROLES), f"{_CODE}:author_parties")
    cohort_side = roles["cohort-author"] | roles["cohort-author-review"]
    require(cohort_side.isdisjoint(roles["direct-author"] | roles["direct-author-review"]), f"{_CODE}:party_reused")
    return roles["prompter"]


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


def _prior_attempts(section: object) -> None:
    if not (isinstance(section, list) and len(section) == 1):
        fail(f"{_CODE}:prior_attempts")
    row = check_keys(section[0], ("attempt_id", "binding_sha256", "scorecard_sha256", "disposition"),
                     f"{_CODE}:prior_attempts")
    require(row["attempt_id"] == PRIOR_ATTEMPT_ID and row["disposition"] == PRIOR_DISPOSITION, f"{_CODE}:prior_attempts")
    require(digest_value(row["binding_sha256"], f"{_CODE}:prior_binding")
            != digest_value(row["scorecard_sha256"], f"{_CODE}:prior_scorecard"), f"{_CODE}:prior_attempts")


def _outcome_exposure(section: object, prompter: set[str]) -> None:
    row = check_keys(section, ("parties", "attested_by"), f"{_CODE}:outcome_exposure")
    require(row["attested_by"] == "custodian", f"{_CODE}:attested_by")
    roles = _parties(row["parties"], OUTCOME_PARTY_KINDS, len(OUTCOME_PARTY_KINDS))
    require(roles["prompter"] == prompter and all(roles.values()), f"{_CODE}:outcome_parties")


def read_custody_record(
    raw: bytes, *, allocation_sha256: str, catalog_sha256: str, cases_sha256: str, freshness_sha256: str,
    cell_pins: tuple[str, str] | None = None,
) -> dict[str, Any]:
    """Authenticate the custody record's shape, census arithmetic, pins and ``cohort`` cross-binds.

    ``cell_pins`` (binding v3's ``cell_feasibility`` and ``cell_exclusions`` digests) selects record v2; without it
    the record must be v1.
    """
    v2 = ("cell_feasibility", "prior_attempts", "outcome_exposure") if cell_pins is not None else ()
    record = check_keys(strict_json(raw), (
        "schema", "construction", "screen", "council", "case_exposure", "cohort", *v2,
    ), _CODE)
    require(record["schema"] == (CUSTODY_V2_SCHEMA if v2 else CUSTODY_SCHEMA)
            and raw == canonical_bytes(record, ascii_only=True), f"{_CODE}:encoding")
    pairs = _construction(record["construction"], allocation_sha256)
    _screen(record["screen"], pairs)
    members = _council(record["council"], pairs)
    prompter = _case_exposure(record["case_exposure"], members)
    cohort = check_keys(record["cohort"], ("catalog_sha256", "cases_sha256", "freshness_sha256"), f"{_CODE}:cohort")
    require((cohort["catalog_sha256"], cohort["cases_sha256"], cohort["freshness_sha256"])
            == (catalog_sha256, cases_sha256, freshness_sha256), f"{_CODE}:cohort")
    if cell_pins is not None:
        _cell_feasibility(record["cell_feasibility"], cell_pins, record["construction"]["census"]["eligible"])
        _prior_attempts(record["prior_attempts"])
        _outcome_exposure(record["outcome_exposure"], prompter)
    return record
