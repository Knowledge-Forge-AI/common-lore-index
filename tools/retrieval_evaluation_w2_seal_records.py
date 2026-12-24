"""W2 seal records: pair-ledger rebuild, freshness v1, custody record v3 and the freeze (W2-BUILD-5; W2-SUPP-4).

**Pair-ledger rebuild.** The sealer does not trust pair ledger v2 by digest alone. It reads the attestation (its
``tool_sha256`` must be the live attestation tool's), the label map and the council disposition through the intake's
readers, and rebuilds the ledger; it must equal the supplied ledger byte for byte. Bodies are not re-screened: the
attestation statuses are trusted through the attestation digest that the ledger and the custody record carry.

**Freshness derivation (pinned).** Over the pair-ledger rows that involve a selected candidate (its 36 historical
rows and every internal row with a selected side), ``exact_matches`` counts ``exact`` that is not ``distinct``,
``near_duplicate_sources`` counts ``near_source`` that is not ``distinct``, and ``paraphrased_intents`` and
``equivalent_gold_targets`` both count ``semantic`` that is not ``distinct`` (ADR 0240 decision 5): the two names
record one council verdict, not two judgments. ``checked_calibration`` and ``checked_prior_heldout`` are true only
when every selected candidate's overlap comparison checked 24 calibration and 12 prior held-out cases.

**Custody record.** Built only from authenticated inputs; the sealer writes record v3 only (W2-SUPP-4).
``council_counts`` counts a disposition's rows by ``basis``: ``round1_settled`` is ``round1_unanimous_ge_0.95``,
``round2_settled`` is ``round2+prompter`` plus ``round2+maintainer``, ``referred`` is ``referred+maintainer``, and
``overlap_pairs`` is the length of its ``overlap_pairs``. Any other basis, or a total other than the 1,140-pair census,
refuses ``w2_seal:council_counts``. The ``council`` section is the base (attempt-2) council: its counts, pairs-file and
case-file digests come from the base disposition, which ``retrieval_evaluation_w2_seal_supplement`` authenticates at
``BASE_DISPOSITION_SHA256``. ``tool_sha256s`` are the live tool digests. The ``cell_feasibility``, ``prior_attempts``,
``outcome_exposure`` and ``supplement`` sections come from ``retrieval_evaluation_w2_seal_cells`` and
``retrieval_evaluation_w2_seal_supplement``, built from checked inputs.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from retrieval_evaluation_matched_binding import _EXPOSURES, FREEZE_SCHEMA
import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_mixed_request_projection import project_mixed_tasks
from retrieval_evaluation_schema import EvaluationTask
import retrieval_evaluation_w2_council_intake as council_intake
from retrieval_evaluation_w2_council_intake import (
    COUNCIL_BASES,
    Disposition,
    pair_ledger_document,
    read_disposition,
    read_label_map,
)
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_source_attestation import (
    ATTESTATION_SCHEMA,
    CALIBRATION,
    EXPOSED_HELDOUT,
    PAIRS,
    PendingLedger,
    pair_id,
    tool_sha256 as attestation_tool_sha256,
)
from retrieval_evaluation_w2_source_screen import BASES, PairStatus
from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_bytes, fail, require, strict_json

FRESHNESS_SCHEMA = "cloe-w2-matched-freshness-v1"
ATTESTATION_FIELDS: tuple[str, ...] = ("schema", "ledger", "inventory_sha256", "history_sha256", "screen_inputs_sha256",
                                       "bodies_sha256", "tool_sha256", "screen", "census", "pairs")
_MAX = 32 * 1024 * 1024


def read_attestation(raw: bytes, ledger: PendingLedger) -> tuple[dict[str, Any], dict[tuple[str, str, str], PairStatus]]:
    """The attestation document and its statuses by ledger pair; it must be the live tool's, over this ledger."""
    document = check_keys(strict_json(raw, maximum_bytes=_MAX), ATTESTATION_FIELDS, "w2_seal:attestation")
    require(document["schema"] == ATTESTATION_SCHEMA and raw == canonical_bytes(document, ascii_only=True)
            and (document["ledger"], document["inventory_sha256"], document["history_sha256"])
            == (ledger.sha256, ledger.inventory_sha256, ledger.history_sha256), "w2_seal:attestation")
    require(document["tool_sha256"] == attestation_tool_sha256(), "w2_seal:attestation_tool")
    pairs = document["pairs"]
    if not isinstance(pairs, dict):
        fail("w2_seal:attestation")
    statuses = {}
    for pair in ledger.pairs():
        status = check_keys(pairs.get(pair_id(ledger.sha256, *pair)), ("basis", "exact", "near_source"),
                            "w2_seal:attestation_pair")
        statuses[pair] = PairStatus(status["basis"], status["exact"], status["near_source"])
    census = check_keys(document["census"], ("pairs", "historical_pairs", "internal_pairs", *BASES),
                        "w2_seal:attestation_census")
    bases = Counter(status.basis for status in statuses.values())
    require(len(pairs) == len(statuses) and all(census[basis] == bases[basis] for basis in BASES),
            "w2_seal:attestation_census")
    return document, statuses


def rebuild_pair_ledger(ledger: PendingLedger, *, attestation: bytes, disposition: bytes,
                        label_map: bytes) -> tuple[bytes, dict[str, Any], Disposition]:
    """Pair ledger v2 rebuilt from the attestation, label map and council disposition, read against the pins."""
    document, statuses = read_attestation(attestation, ledger)
    labels = read_label_map(label_map, ledger, expected_council_cases_sha256=custody.APPROVED_COUNCIL_CASES_SHA256)
    council = read_disposition(disposition, ledger, labels, expected_sha256=custody.APPROVED_DISPOSITION_SHA256,
                               expected_council_cases_sha256=custody.APPROVED_COUNCIL_CASES_SHA256)
    rebuilt = pair_ledger_document(ledger, council, statuses, disposition=disposition, attestation=attestation)
    return canonical_bytes(rebuilt, ascii_only=True), document, council


def freshness_record(pair_ledger: Mapping[str, Any], overlap: Mapping[str, Any], selected: Sequence[str], *,
                     catalog_sha256: str, prior_catalog_sha256: str, cases_sha256: str) -> bytes:
    """Freshness v1 under the pinned derivation; nonzero counts are written as found, for authentication to refuse."""
    chosen = set(selected)
    historic, internal = pair_ledger["historic_pairs"], pair_ledger["internal_pairs"]
    require(chosen <= set(historic), "w2_seal:freshness_census")
    rows = [row for candidate in sorted(chosen) for row in historic[candidate].values()]
    rows += [row for key, row in internal.items() if chosen & set(key.split("/"))]

    def count(field: str) -> int:
        return sum(row[field] != "distinct" for row in rows)

    comparisons = [overlap["candidate_comparisons"][candidate] for candidate in sorted(chosen)]
    return canonical_bytes({
        "schema": FRESHNESS_SCHEMA, "catalog_sha256": catalog_sha256, "prior_catalog_sha256": prior_catalog_sha256,
        "cases_sha256": cases_sha256,
        "checked_calibration": all(row["calibration_checked"] == CALIBRATION for row in comparisons),
        "checked_prior_heldout": all(row["prior_heldout_checked"] == EXPOSED_HELDOUT for row in comparisons),
        "exact_matches": count("exact"), "near_duplicate_sources": count("near_source"),
        "paraphrased_intents": count("semantic"), "equivalent_gold_targets": count("semantic"),
    }, ascii_only=True)


def freeze_bytes(tasks: tuple[EvaluationTask, ...], *, catalog_sha256: str, allocation_sha256: str,
                 criteria_sha256: str, policy_digest: str, attempt_id: str,
                 destinations: Mapping[tuple[str, int], str], destinations_sha256: str,
                 closure: Mapping[str, str]) -> bytes:
    """The freeze: ordered cases, the rank schedule for ``attempt_id`` and the live closure digests."""
    cases = tuple((task.task_id, task.generation) for task in tasks)
    schedule = project_mixed_tasks(tasks, expected_cases=cases, attempt_id=attempt_id,
                                   destination_digests=destinations).schedule
    return canonical_bytes({
        "schema": FREEZE_SCHEMA, "catalog_sha256": catalog_sha256, "cases_sha256": cases_sha256(tasks),
        "allocation_sha256": allocation_sha256, "criteria_sha256": criteria_sha256,
        "schedule_sha256": digest_bytes(schedule), "mapping_sha256": digest_bytes(canonical_bytes(_EXPOSURES)),
        "policy_digest": policy_digest, "candidate_closure_digests": dict(closure),
        "destinations_sha256": destinations_sha256,
    }, ascii_only=True)


def cases_sha256(tasks: tuple[EvaluationTask, ...]) -> str:
    """The freeze's ordered ``(task_id, generation)`` digest."""
    return digest_bytes(canonical_bytes([(task.task_id, task.generation) for task in tasks]))


def council_counts(disposition: bytes) -> dict[str, int]:
    """The four council counts of an already authenticated disposition, by ``basis``; they must cover 1,140 pairs."""
    document = strict_json(disposition, maximum_bytes=_MAX)
    rows = document.get("dispositions") if isinstance(document, dict) else None
    if not isinstance(rows, list):
        fail("w2_seal:council_counts")
    require(all(isinstance(row, dict) for row in rows) and isinstance(document.get("overlap_pairs"), list),
            "w2_seal:council_counts")
    bases = Counter(row.get("basis") for row in rows)
    require(set(bases) <= set(COUNCIL_BASES) and sum(bases.values()) == PAIRS, "w2_seal:council_counts")
    return {"round1_settled": bases[COUNCIL_BASES[0]], "round2_settled": bases[COUNCIL_BASES[1]] + bases[COUNCIL_BASES[2]],
            "referred": bases[COUNCIL_BASES[3]], "overlap_pairs": len(document["overlap_pairs"])}


def custody_record(*, construction: Mapping[str, str], eligible: int, attestation: Mapping[str, Any],
                   base_disposition: bytes, members: Mapping[str, Mapping[str, str]], prompter: str,
                   prompter_review_sha256: str, dispatch_parties: Sequence[Mapping[str, Any]],
                   cohort: Mapping[str, str], cells: Mapping[str, Any], supplement: Mapping[str, Any],
                   maintainer: str | None = None) -> bytes:
    """The canonical ASCII custody record v3 from authenticated documents and live tool digests.

    ``council`` is the base council: ``members`` are its journals and ``base_disposition`` gives its counts and pins.
    """
    census = attestation["census"]
    parties = [*({"role": "council_member", "kind": custody.PARTY_KINDS["council_member"], "identifier": name,
                  "tunes_retrieval": False} for name in members),
               {"role": "prompter", "kind": custody.PARTY_KINDS["prompter"], "identifier": prompter,
                "tunes_retrieval": False}, *dispatch_parties,
               *([] if maintainer is None else [{"role": "maintainer", "kind": "referee", "identifier": maintainer,
                                                 "tunes_retrieval": False}])]
    base = strict_json(base_disposition, maximum_bytes=_MAX)
    return canonical_bytes({
        "schema": custody.CUSTODY_V3_SCHEMA,
        **{name: cells[name] for name in ("cell_feasibility", "prior_attempts", "outcome_exposure")},
        "supplement": dict(supplement),
        "construction": {**construction, "census": {
            "candidates": custody.CANDIDATES, "historical": custody.HISTORICAL,
            "historical_pairs": census["historical_pairs"], "internal_pairs": census["internal_pairs"],
            "pairs": census["pairs"], "eligible": eligible, "selected": custody.SELECTED}},
        "screen": {
            "parameters": attestation["screen"], "screen_inputs_sha256": attestation["screen_inputs_sha256"],
            "tool_sha256s": {"source_attestation": attestation_tool_sha256(),
                             "council_intake": council_intake.tool_sha256(), "selection": selection.tool_sha256()},
            "body_measured": census["body_screen"], "identity_screened": census["identity_screen"],
            "no_source_records": census["no_source_records"], "procedure": "council_exhaustive", "audit": None,
        },
        "council": {
            "members": {name: dict(value) for name, value in members.items()}, **custody.COUNCIL_THRESHOLDS,
            **council_counts(base_disposition), "council_pairs_sha256": base["pairs_sha256"],
            "council_cases_sha256": base["cases_sha256"], "prompter_review_sha256": prompter_review_sha256,
        },
        "case_exposure": {
            "parties": sorted(parties, key=lambda party: canonical_bytes(party, ascii_only=True)),
            "implementation_dispatch_access": False, "closed_at": "seal",
        },
        "cohort": dict(cohort),
    }, ascii_only=True)
