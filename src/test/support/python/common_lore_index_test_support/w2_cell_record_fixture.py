"""Generated W2 cell feasibility records and custody record v2 sections (W2-RERUN-4).

``record_rows`` builds the 72 route rows of a feasible generated record over catalog tasks and the in-tree
allocation: each planned route observes its pinned floor cell and reaches every positive gold; each unplanned route
observes a generated cell that is no floor cell. Tests edit rows, then ``record_bytes`` recomputes the census and
verdict from them, as step 4b would. ``custody_cells`` builds custody record v3's ``cell_feasibility``,
``prior_attempts`` (attempt 1 and attempt 2) and ``outcome_exposure`` sections, and ``generated_supplement`` its
``supplement`` section (W2-SUPP-4); ``v3_pins`` gives the custody pins a generated v3 record needs. Every value is
generated; nothing here is custody data.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from retrieval_evaluation_matched_binding import _EXPOSURES
import retrieval_evaluation_matched_custody as custody
from retrieval_evaluation_matched_custody_supplement import SUPPLEMENT_DESIGN_ROLES
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cell_record as cell_record
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

PATHS = {arm: next(path for path in paths if path != "not_applicable") for arm, paths in cell_record.PATHS_BY_ARM.items()}
DESIGN_ROLES = ("design-planner", "design-plan-reviewer", "design-producer", "design-work-reviewer",
                "design-closeout", *SUPPLEMENT_DESIGN_ROLES)


def planned_floors(allocation: Mapping[str, Any]) -> list[dict[str, str]]:
    """Each slot's planned arms and floor IDs, in slot (catalog) order."""
    cells = {target["id"]: target["cell"] for target in allocation["targets"]}
    return [{cells[floor]["arm_id"]: floor for floor in case["required_floors"]} for case in allocation["planned_cases"]]


def planned_census(allocation: Mapping[str, Any]) -> int:
    """The allocation's planned membership census (45 under allocation v1, 46 under v2)."""
    return sum(map(len, planned_floors(allocation)))


def floor_keys(allocation: Mapping[str, Any]) -> dict[bytes, str]:
    return {cell_record.cell_key(target["cell"]): target["id"] for target in allocation["targets"]}


def unplanned_cell(task: EvaluationTask, arm: str) -> dict[str, Any]:
    return {"arm_id": arm, "backend": "native_filesystem" if arm == W3_DEFAULT_ARMS[0] else arm.split(":")[-1],
            "comparability_stratum": task.comparability_stratum, "comparator_exposure": _EXPOSURES[arm],
            "requested_mode": task.requested_mode, "effective_mode": task.requested_mode, "fallback": None,
            "match_surface": task.intended_match_surface, "query_style": "generated_unplanned"}


def record_rows(tasks: Sequence[EvaluationTask], allocation: Mapping[str, Any],
                owners: Sequence[str]) -> list[dict[str, Any]]:
    """The 72 rows of a feasible record: every planned cell pinned and every positive gold reachable."""
    cells = {target["id"]: target["cell"] for target in allocation["targets"]}
    rows = []
    for task, planned, own in zip(tasks, planned_floors(allocation), owners, strict=True):
        positives = sum(gold.relevance_grade > 0 for gold in task.gold_targets)
        for arm in W3_DEFAULT_ARMS:
            floor = planned.get(arm)
            rows.append({
                "task_id": task.task_id, "arm": arm, "generation": task.generation, "planned_floor": floor,
                "probe": "nonce", "execution_state": "completed",
                "observed_cell": dict(cells[floor]) if floor else unplanned_cell(task, arm),
                "cell_status": "pinned_match" if floor else "unplanned_clear",
                "gold": ["match_overlap"] * positives if floor else None, "query_path": PATHS[arm],
                "contributors": [own], "own": own, "attribution": {"excluded": [], "incompatible": []},
            })
    return rows


def census(rows: Sequence[Mapping[str, Any]], unplanned_unreachable: int = 0) -> dict[str, int]:
    """The record census over ``rows``, as step 4b counts it."""
    counts = dict.fromkeys(cell_record.CENSUS_FIELDS, 0)
    sets = set()
    for row in rows:
        unreachable = sum(item not in cell_record.REACHABLE for item in row["gold"] or ())
        counts["baseline_unreachable_gold" if row["arm"] in cell_record.BASELINE_ARMS
               else "nonbaseline_unreachable_gold"] += unreachable
        counts["planned"] += row["planned_floor"] is not None
        counts["planned_feasible"] += row["cell_status"] == "pinned_match"
        counts["not_completed"] += row["cell_status"] == "not_completed"
        counts["unplanned_floor_hits"] += row["cell_status"] == "unplanned_floor_hit"
        sets |= {(tuple(item["members"]), item["reason"]) for item in row["attribution"]["incompatible"]
                 if item["reason"] == "unattributed"}
    return {**counts, "routes": len(rows), "unattributed": len(sets), "unplanned_unreachable": unplanned_unreachable}


def verdict(counts: Mapping[str, int], planned: int) -> str:
    feasible = (counts["planned_feasible"] == counts["planned"] == planned and counts["not_completed"] == 0
                and counts["unplanned_floor_hits"] == 0 and counts["baseline_unreachable_gold"] == 0)
    return "feasible" if feasible else "infeasible"


def record_bytes(rows: Sequence[Mapping[str, Any]], *, iteration: int, digests: Mapping[str, str], planned: int,
                 **fields: Any) -> bytes:
    """The canonical record over ``rows``; ``fields`` override the recomputed census, verdict or digests.

    ``planned`` is the allocation's census (``planned_census``), against which the verdict is computed.
    """
    counts = census(rows)
    return canonical_bytes({
        "schema": cell_record.RECORD_SCHEMA, "iteration": iteration,
        "nonce_sha256": digest_bytes(b"generated nonce"), **digests,
        "routes": list(rows), "census": counts, "verdict": verdict(counts, planned), **fields,
    }, ascii_only=True)


def empty_by_arm() -> dict[str, dict[str, int]]:
    return {arm: dict.fromkeys(cell_record.REASONS, 0) for arm in W3_DEFAULT_ARMS}


def outcome_parties(prompter: str) -> list[dict[str, Any]]:
    parties = [{"role": "prompter", "kind": "custodian", "identifier": prompter, "tunes_retrieval": False},
               *({"role": role, "kind": "dispatch_run", "identifier": digest_bytes(f"generated {role} run".encode()),
                  "tunes_retrieval": False} for role in DESIGN_ROLES)]
    return sorted(parties, key=lambda party: canonical_bytes(party, ascii_only=True))


def generated(name: str) -> str:
    return digest_bytes(f"generated {name}".encode())


def prior_attempts() -> list[dict[str, Any]]:
    """Attempt 1's and attempt 2's rows over generated file digests."""
    return [{"attempt_id": "rc010-w2-heldout-1", "binding_sha256": digest_bytes(b"generated prior binding"),
             "scorecard_sha256": digest_bytes(b"generated prior scorecard"),
             "disposition": "terminal_not_accepted_superseded"},
            {"attempt_id": "rc010-w2-heldout-2", "result_sha256": generated("attempt-2 result"),
             "cells_record_sha256": generated("attempt-2 cells record"),
             "exclusions_sha256": generated("attempt-2 exclusions"), "iterations": 2, "binding_sha256": None,
             "scorecard_sha256": None, "disposition": "terminal_stopped_pre_seal",
             "stop_code": "w2_selection:unfilled_slot", "stop_step": "R2.3 (select, iteration 3)"}]


def custody_cells(record_raw: bytes, exclusions_raw: bytes, *, iterations: int, eligible: int,
                  counts: Mapping[str, int], prompter: str,
                  by_arm: Mapping[str, Mapping[str, int]] | None = None) -> dict[str, Any]:
    """Custody record v3's ``cell_feasibility``, ``prior_attempts`` and ``outcome_exposure`` sections."""
    return {
        "cell_feasibility": {
            "record_sha256": digest_bytes(record_raw), "exclusions_sha256": digest_bytes(exclusions_raw),
            "iterations": iterations, "eligible_after_exclusions": eligible, "census": dict(counts),
            "excluded_by_arm": {arm: dict(values) for arm, values in (by_arm or empty_by_arm()).items()},
        },
        "prior_attempts": prior_attempts(),
        "outcome_exposure": {"parties": outcome_parties(prompter), "attested_by": "custodian",
                             "repository_public": True},
    }


def supplement_counts(pairs: int, round2: int, overlaps: int, referred: int = 0) -> dict[str, Any]:
    """One ``compose`` count block with ``round2`` prompter second-round pairs and ``referred`` referrals."""
    by_basis = {"round1_unanimous_ge_0.95": pairs - round2 - referred, "round2+prompter": round2,
                "round2+maintainer": 0, "referred+maintainer": referred}
    return {"round1_settled": by_basis["round1_unanimous_ge_0.95"], "round2_settled": round2, "referred": referred,
            "overlap_pairs": overlaps, "by_basis": by_basis, "pairs": pairs}


def generated_supplement(members: Sequence[str], floors: Sequence[str]) -> dict[str, Any]:
    """A generated ``supplement`` section: no referral, one re-ranked membership on the first floor id."""
    return {
        "base_pending_ledger_sha256": custody.BASE_PENDING_LEDGER_SHA256,
        "base_disposition_sha256": custody.BASE_DISPOSITION_SHA256,
        "base_source_attestation_sha256": generated("base source attestation"),
        "base_allocation_sha256": custody.BASE_ALLOCATION_SHA256,
        "withdrawn": sorted(generated(f"withdrawn {index}")[7:] for index in range(6)),
        "added": sorted(generated(f"added {index}")[7:] for index in range(6)),
        "carried": supplement_counts(801, 11, 1), "judged": supplement_counts(339, 9, 2),
        "members": {name: {"journal_sha256": generated(f"supplement journal {name}")} for name in members},
        "council_pairs_sha256": generated("supplement pairs"),
        "council_cases_sha256": custody.APPROVED_COUNCIL_CASES_SHA256,
        **{field: generated(field) for field in ("instructions_sha256", "prompter_review_sha256",
                                                  "historical_index_sha256", "brief_sha256", "probe_lines_sha256",
                                                  "probe_receipts_sha256")},
        "maintainer_review_sha256": None, "probe_rounds": {"A": 1, "B": 2}, "reranked_from_attempt_1": 1,
        "reranked_by_target": {floor: int(index == 0) for index, floor in enumerate(sorted(floors))},
    }


def v3_pins(record: Mapping[str, Any]) -> dict[str, Any]:
    """The custody pins a generated record v3 is read against (set by P1 and P2 in a real study)."""
    supplement = record["supplement"]
    return {"APPROVED_SCREEN_INPUTS_SHA256": record["screen"]["screen_inputs_sha256"],
            "BASE_SOURCE_ATTESTATION_SHA256": supplement["base_source_attestation_sha256"],
            "SUPPLEMENT_COUNCIL_PAIRS_SHA256": supplement["council_pairs_sha256"],
            "SUPPLEMENT_COUNCIL_COUNTS": {"carried": supplement["carried"], "judged": supplement["judged"]},
            "BODY_SCREEN_PAIRS": record["screen"]["body_measured"]}
