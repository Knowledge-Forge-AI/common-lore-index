"""Grade generated W2 observations after verifying the full ranking attempt."""

from pathlib import Path

from retrieval_body_study_files import read_member
from retrieval_evaluation_mixed_admission import MixedAdmission
from retrieval_evaluation_mixed_grade import RANK_GRADE_FIELDS, grade_verified_ranking, read_grade_release
from retrieval_evaluation_schema import EvaluationTask
from retrieval_supplement_primitives import MAX_JSON_BYTES, canonical_bytes, digest_value, require, strict_json

RELEASE_SCHEMA = "cloe-mixed-generated-grade-release-v1"
TERMINAL_SCHEMA = "cloe-mixed-generated-grade-terminal-v1"


def _generated_tasks(raw: bytes, authority: MixedAdmission) -> dict[tuple[str, int], EvaluationTask]:
    data = strict_json(raw)
    require(type(data) is list and len(data) == len(authority.cases), "mixed_grade:gold_count")
    require(all(type(task) is dict for task in data), "mixed_grade:gold_element")
    tasks = [EvaluationTask.from_mapping(task) for task in data]
    require(raw == canonical_bytes([task.to_dict() for task in tasks]), "mixed_grade:gold_encoding")
    require(tuple((task.task_id, task.generation) for task in tasks) == authority.cases
            and all(task.split == "calibration" for task in tasks), "mixed_grade:gold_census")
    return {(task.task_id, task.generation): task for task in tasks}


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
    release = read_grade_release(release_raw, expected_release_sha256, RELEASE_SCHEMA, RANK_GRADE_FIELDS)
    require(ranking_root.name.startswith("synthetic-") and release["attempt_id"] == ranking_root.name
            and all(task_id.startswith("generated-") for task_id, _ in authority.cases),
            "mixed_grade:generated_scope")
    gold_digest = digest_value(release["gold_sha256"], "mixed_grade_gold")

    def load_tasks() -> dict[tuple[str, int], EvaluationTask]:
        gold = read_member(gold_root, "gold.json", max_bytes=MAX_JSON_BYTES, expected_sha256=gold_digest)
        return _generated_tasks(gold, authority)

    return grade_verified_ranking(
        ranking_root, gold_root, grade_root, release_raw, release, declaration_raw, schedule_raw, authority,
        destinations=destinations, terminal_schema=TERMINAL_SCHEMA, load_tasks=load_tasks, report_facts=lambda _: {},
    )
