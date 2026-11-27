"""Grade generated W2 observations after verifying the full ranking attempt."""

from collections.abc import Iterator
from itertools import combinations
from pathlib import Path
from typing import Any

from common_lore_index.retrieval.query_contracts import QueryEnvelope
from retrieval_body_study_files import MAX_MEMBER_BYTES, publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_grading import grade_task_execution
from retrieval_evaluation_mixed_admission import MixedAdmission, read_completed_mixed_attempt
from retrieval_evaluation_schema import EvaluationTask
from retrieval_supplement_primitives import (
    MAX_JSON_BYTES, canonical_bytes, check_keys, digest_bytes, digest_value, require, strict_json,
)

RELEASE_SCHEMA = "cloe-mixed-generated-grade-release-v1"
TERMINAL_SCHEMA = "cloe-mixed-generated-grade-terminal-v1"
_RELEASE_FIELDS = (
    "schema", "attempt_id", "admission_sha256", "schedule_sha256", "rank_terminal_sha256",
    "rank_journal_sha256", "native_stdout_sha256", "destinations_sha256", "gold_sha256", "grade_root_identity",
)
_SLOT_FIELDS = ("slot_ordinal", "arm_id", "generation", "repetition", "elapsed_ns")


def _generated_tasks(raw: bytes, authority: MixedAdmission) -> dict[tuple[str, int], EvaluationTask]:
    data = strict_json(raw)
    require(type(data) is list and len(data) == len(authority.cases), "mixed_grade:gold_count")
    require(all(type(task) is dict for task in data), "mixed_grade:gold_element")
    tasks = [EvaluationTask.from_mapping(task) for task in data]
    require(raw == canonical_bytes([task.to_dict() for task in tasks]), "mixed_grade:gold_encoding")
    require(tuple((task.task_id, task.generation) for task in tasks) == authority.cases
            and all(task.split == "calibration" for task in tasks), "mixed_grade:gold_census")
    return {(task.task_id, task.generation): task for task in tasks}


def _grade_rows(
    journal: bytes, tasks: dict[tuple[str, int], EvaluationTask],
) -> Iterator[dict[str, Any]]:
    # The completed-attempt reader authenticated alternating start and observation rows.
    for raw in journal.splitlines()[1::2]:
        row = strict_json(raw)
        result = grade_task_execution(
            tasks[row["task_id"], row["generation"]],
            execution_state=ExecutionState(row["execution_state"]),
            envelope=QueryEnvelope.from_mapping(row["envelope"]),
            byte_accounting=ByteLayerAccounting(**row["byte_accounting"]),
        )
        yield {key: row[key] for key in _SLOT_FIELDS} | result.to_dict()


def grade_generated_mixed_attempt(
    ranking_root: Path,
    gold_root: Path,
    grade_root: Path,
    release_raw: bytes,
    declaration_raw: bytes,
    schedule_raw: bytes,
    authority: MixedAdmission,
    *,
    expected_release_sha256: str,
    destinations: tuple[str, ...],
) -> Path:
    """Consume one authenticated generated release in a dedicated grade root."""
    expected = digest_value(expected_release_sha256, "mixed_grade_release")
    require(type(release_raw) is bytes and len(release_raw) <= MAX_JSON_BYTES
            and digest_bytes(release_raw) == expected,
            "mixed_grade:release_digest")
    release = check_keys(strict_json(release_raw), _RELEASE_FIELDS, "mixed_grade_release")
    require(release_raw == canonical_bytes(release) and release["schema"] == RELEASE_SCHEMA,
            "mixed_grade:release_encoding")
    require(ranking_root.name.startswith("synthetic-") and release["attempt_id"] == ranking_root.name
            and all(task_id.startswith("generated-") for task_id, _ in authority.cases),
            "mixed_grade:generated_scope")
    require(release["admission_sha256"] == authority.admission_sha256
            and release["schedule_sha256"] == digest_bytes(schedule_raw)
            and release["destinations_sha256"] == digest_bytes(canonical_bytes(destinations)),
            "mixed_grade:release_inputs")
    gold_digest = digest_value(release["gold_sha256"], "mixed_grade_gold")
    roots = (ranking_root, gold_root, grade_root)
    identities = tuple(root_identity(root) for root in roots)
    require(len(set(identities)) == len(roots) and all(
        not left.is_relative_to(right) and not right.is_relative_to(left)
        for left, right in combinations(roots, 2)
    ), "mixed_grade:overlapping_roots")
    require(canonical_bytes(release["grade_root_identity"]) == canonical_bytes(identities[2]),
            "mixed_grade:grade_root_binding")
    stream = read_completed_mixed_attempt(
        ranking_root, declaration_raw, schedule_raw, authority,
        expected_terminal_sha256=release["rank_terminal_sha256"], expected_destinations=destinations,
    )
    native = stream.native_stdout
    require(stream.journal_sha256 == release["rank_journal_sha256"] and native is not None
            and native.sha256 == release["native_stdout_sha256"], "mixed_grade:rank_evidence")
    journal = read_member(ranking_root, "observations.jsonl", max_bytes=MAX_MEMBER_BYTES,
                          expected_sha256=stream.journal_sha256)
    require(tuple(root_identity(root) for root in roots) == identities, "mixed_grade:root_replaced")
    require(not any(grade_root.iterdir()), "mixed_grade:grade_root_not_empty")
    publish_member(grade_root, "claim.json", release_raw)
    terminal_identity = {
        "schema": TERMINAL_SCHEMA, "attempt_id": stream.attempt_id, "release_sha256": expected,
    }
    try:
        require(root_identity(gold_root) == identities[1] and root_identity(grade_root) == identities[2],
                "mixed_grade:root_replaced")
        gold = read_member(gold_root, "gold.json", max_bytes=MAX_JSON_BYTES, expected_sha256=gold_digest)
        tasks = _generated_tasks(gold, authority)
        rows = list(_grade_rows(journal, tasks))
        require(len(rows) == stream.observation_count, "mixed_grade:grade_count")
        report = canonical_bytes({
            **terminal_identity, "status": "completed", "rows": rows,
        })
        require(len(report) <= MAX_MEMBER_BYTES, "mixed_grade:report_size")
        require(root_identity(grade_root) == identities[2], "mixed_grade:root_replaced")
        publish_member(grade_root, "terminal.json", report)
    except BaseException as error:
        try:
            if root_identity(grade_root) == identities[2]:
                publish_member(grade_root, "terminal.json", canonical_bytes({
                    **terminal_identity, "status": "failed",
                }))
        except Exception:
            error.add_note("Generated grade failure terminal could not be persisted")
        raise
    return grade_root / "terminal.json"
