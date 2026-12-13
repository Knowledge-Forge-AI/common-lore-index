"""Grade a matched successor under the original floors and a separate one-use release.

Under binding v3 (W2-RERUN-4, ADR 0241 decision 1) ``matched_quality`` also reports ``cell_drift``: the planned rank
slots whose observed cell key differs from the feasibility record's cell for that route. It is diagnostic only; the
floor statuses and fixed-denominator diagnostics are computed exactly as under binding v2.
"""

from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_evaluation_matched_binding import (
    SOURCE_MEMBER, MatchedStudy, authenticate_matched_study, cell_key, matched_document_pins,
)
from retrieval_evaluation_mixed_admission import MixedAdmission, _decode_admission
from retrieval_evaluation_mixed_grade import RANK_GRADE_FIELDS, grade_verified_ranking, read_grade_release
from retrieval_evaluation_mixed_ranking import NATIVE_LAUNCH_PLAN_MEMBER
from retrieval_evaluation_mixed_terminal import NATIVE_STDOUT_DELIVERY_LIMIT_BYTES, NativeStdoutDelivery
from retrieval_evaluation_schema import EvaluationTask
from retrieval_evaluation_slots_v2 import upgrade_slot_to_v2
from retrieval_evaluation_w2_rank_exit import read_rank_exit
from retrieval_supplement_primitives import MAX_JSON_BYTES, digest_bytes, require, strict_json

RELEASE_SCHEMA = "cloe-w2-matched-grade-release-v1"
TERMINAL_SCHEMA = "cloe-w2-matched-grade-terminal-v1"
_FIELDS = (*RANK_GRADE_FIELDS, "rank_exit_sha256", "matched_binding_sha256")
# The rank facts the W2 rank exit (cloe-w2-matched-rank-exit-v1) must share with the release (W2-BUILD-11).
RANK_EXIT_KEYS = ("attempt_id", "admission_sha256", "schedule_sha256", "destinations_sha256", "rank_terminal_sha256",
                  "rank_journal_sha256", "native_stdout_sha256")


def matched_quality(
    study: MatchedStudy, journal: bytes, rows: list[dict[str, Any]],
) -> dict[str, object]:
    """Assess exact memberships from authenticated rank and graded records."""
    tasks = {(task.task_id, task.generation): task for task in study.tasks}
    groups = defaultdict(list)
    drift = 0
    for raw, grade in zip(journal.splitlines()[1::2], rows, strict=True):
        rank = strict_json(raw)
        require(all(rank[name] == grade[name] for name in ("task_id", "arm_id", "generation", "repetition")),
                "matched_grade:slot_identity")
        arm = grade["arm_id"]
        task = tasks[grade["task_id"], grade["generation"]]
        exposure = study.routes[task.task_id, arm]
        require(rank["destination_sha256"] == exposure.view_sha256, "matched_grade:unwitnessed_destination")
        backend = "native_filesystem" if arm == "native_tools_baseline" else arm.split(":")[-1]
        observed = upgrade_slot_to_v2(
            grade, task, arm_id=arm, backend=backend,
            comparator_exposure=exposure.label, envelope_dict=rank["envelope"],
        )
        floor = study.floor_keys.get(cell_key(observed))
        recorded = None if study.record_cells is None else study.record_cells.get((task.task_id, arm))
        drift += recorded is not None and recorded != cell_key(observed)
        groups[task.task_id, arm].append((floor, rank["outcome_sha256"], grade))
    require(len(groups) == 72 and all(len(entries) == 3 for entries in groups.values()),
            "matched_grade:case_arm_census")
    unexpected = set()
    all_scores: dict[str, list[float]] = defaultdict(list)
    verified: dict[str, int] = defaultdict(int)
    safety_correct = 0
    for membership, entries in groups.items():
        identifiers = {floor for floor, _, _ in entries if floor is not None}
        expected = study.memberships.get(membership)
        unexpected.update(identifiers - {expected})
        if membership in study.safety_pairs:
            safety_correct += all(grade["safety_refusal_correct"] is True for _, _, grade in entries)
        if expected is None:
            continue
        first, _, grade = entries[0]
        stable = len({outcome for _, outcome, _ in entries}) == 1
        measured = first == expected and identifiers == {expected} and stable and all(
            floor == expected and item["execution_state"] == "completed" and "recall@5" in item["metrics"]
            for floor, _, item in entries
        )
        all_scores[expected].append(float(grade["metrics"]["recall@5"]) if measured else 0.0)
        verified[expected] += measured
    records = []
    for identifier, floor_value in study.floor_values.items():
        scores = all_scores[identifier]
        require(bool(scores), "matched_grade:floor_population")
        diagnostic = round(sum(scores) / len(scores), 6)
        if identifier in unexpected or verified[identifier] != len(scores):
            status = "unmeasured"
        else:
            status = "passed" if diagnostic >= floor_value else "failed"
        records.append({"id": identifier, "floor": floor_value, "status": status,
                        "planned_cases": len(scores), "graded_cases": verified[identifier],
                        "fixed_denominator_diagnostic": diagnostic})
    quality: dict[str, object] = {"quality_requirements": records, "safety_applicable_cases": len(study.safety_pairs),
                                  "safety_correct_cases": safety_correct}
    return quality if study.record_cells is None else {**quality, "cell_drift": drift}


def grade_matched_attempt(
    ranking_root: Path,
    custody_root: Path,
    grade_root: Path,
    release_raw: bytes,
    declaration_raw: bytes,
    schedule_raw: bytes,
    authority: MixedAdmission,
    *,
    binding_raw: bytes,
    expected_binding_sha256: str,
    expected_release_sha256: str,
    rank_exit_raw: bytes,
    destination_digests: Mapping[tuple[str, int], str],
    live_candidate_digests: Mapping[str, str],
) -> Path:
    """Authenticate rank and reserve grade before requesting custody documents."""
    release = read_grade_release(release_raw, expected_release_sha256, RELEASE_SCHEMA, _FIELDS)
    rank_exit = read_rank_exit(rank_exit_raw, release["rank_exit_sha256"])
    require(all(rank_exit[key] == release[key] for key in RANK_EXIT_KEYS)
            and rank_exit["binding_sha256"] == release["matched_binding_sha256"], "matched_grade:rank_exit_binding")
    declaration, schedule = _decode_admission(declaration_raw, schedule_raw, authority)
    source_digests = dict(declaration["candidate_closure_digests"])
    require(digest_bytes(binding_raw) == expected_binding_sha256 == release["matched_binding_sha256"]
            and source_digests.pop(SOURCE_MEMBER, None) == expected_binding_sha256,
            "matched_grade:study_binding")
    require(source_digests.pop(NATIVE_LAUNCH_PLAN_MEMBER, None) is not None
            and source_digests == dict(live_candidate_digests), "matched_grade:rank_source")
    pins = matched_document_pins(binding_raw, expected_binding_sha256)
    require(pins["catalog"] == release["gold_sha256"], "matched_grade:catalog_release")
    destinations = tuple(destination_digests[entry.arm, entry.generation] for entry in schedule.entries)
    admitted: MatchedStudy | None = None

    def tasks() -> dict[tuple[str, int], EvaluationTask]:
        nonlocal admitted
        documents = {
            name: read_member(custody_root, name + ".json", max_bytes=MAX_JSON_BYTES, expected_sha256=pins[name])
            for name in pins
        }
        admitted = authenticate_matched_study(
            binding_raw, documents, expected_binding_sha256=expected_binding_sha256,
            destination_digests=destination_digests, live_candidate_digests=live_candidate_digests,
        )
        require(admitted.cases == authority.cases and admitted.schedule_sha256 == digest_bytes(schedule_raw),
                "matched_grade:plan")
        return {(task.task_id, task.generation): task for task in admitted.tasks}

    def facts(native: NativeStdoutDelivery) -> dict[str, Any]:
        return {"matched_binding_sha256": expected_binding_sha256, "native_delivery": {
            "delivered_frames": native.delivered_frames, "maximum_delivered_bytes": native.maximum_delivered_bytes,
            "maximum_allowed_bytes": NATIVE_STDOUT_DELIVERY_LIMIT_BYTES, "meets_limit": native.meets_limit,
        }}

    def assessment(journal: bytes, rows: list[dict[str, Any]]) -> dict[str, Any]:
        assert admitted is not None
        return {"matched_quality": matched_quality(admitted, journal, rows)}

    return grade_verified_ranking(
        ranking_root, custody_root, grade_root, release_raw, release, declaration_raw, schedule_raw, authority,
        destinations=destinations, terminal_schema=TERMINAL_SCHEMA, load_tasks=tasks, report_facts=facts,
        grade_facts=assessment,
    )
