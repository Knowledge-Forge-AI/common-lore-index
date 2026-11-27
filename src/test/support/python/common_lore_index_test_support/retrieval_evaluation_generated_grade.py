"""Generated gold and custody checks for the mixed-v1 integration rehearsal."""

from pathlib import Path
from unittest.mock import patch

import pytest

from common_lore_index.retrieval.query_contracts import EvaluationLocator
from common_lore_index_test_support.retrieval_evaluation_fixture import MIXED_V1_GRAPH_ID, binding_id_for_alias
from retrieval_body_study_files import publish_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_mixed_admission import MixedAdmission
from retrieval_evaluation_mixed_generated_grade import RELEASE_SCHEMA, grade_generated_mixed_attempt
from retrieval_evaluation_mixed_terminal import VerifiedMixedObservationStream
from retrieval_evaluation_schema import EvaluationTask, GoldTarget
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json


def prove_generated_grading(
    directory: Path, declaration: bytes, schedule: bytes, authority: MixedAdmission,
    destinations: tuple[str, ...], terminal: str, evidence: VerifiedMixedObservationStream,
) -> None:
    assert evidence.native_stdout is not None
    gold_root = directory.parent.parent / "generated-gold"
    grade_root = directory.parent.parent / "generated-grade"
    failed_root = directory.parent.parent / "generated-grade-failure"
    binding = binding_id_for_alias("core")
    for root in (gold_root, grade_root, failed_root):
        root.mkdir(mode=0o700)
    gold = canonical_bytes([
        EvaluationTask(
            task_id=task_id, family="exact_symbol_and_partial_name", split="calibration",
            question="Find the generated invoice.", permitted_query_plan={"fixture": "invoice"},
            graph_id=MIXED_V1_GRAPH_ID, generation=generation, selected_bindings=("core",),
            source_path_prefix="shared/", requested_mode="ranked", intended_match_surface="body",
            comparability_stratum="body", comparator_exposure={},
            gold_targets=(GoldTarget(EvaluationLocator(binding, "shared/invoice.py"), 1, "Generated invoice"),),
            expected_capability_state="supported", expected_refusal_code=None, grading_rule="ranked_positive",
        ).to_dict()
        for task_id, generation in authority.cases
    ])
    publish_member(gold_root, "gold.json", gold)
    release = {
        "schema": RELEASE_SCHEMA, "attempt_id": directory.name,
        "admission_sha256": authority.admission_sha256, "schedule_sha256": digest_bytes(schedule),
        "rank_terminal_sha256": terminal, "rank_journal_sha256": evidence.journal_sha256,
        "native_stdout_sha256": evidence.native_stdout.sha256,
        "destinations_sha256": digest_bytes(canonical_bytes(destinations)), "gold_sha256": digest_bytes(gold),
        "grade_root_identity": root_identity(grade_root),
    }

    def grade(root: Path, **updates: str) -> Path:
        raw = canonical_bytes(release | {"grade_root_identity": root_identity(root)} | updates)
        return grade_generated_mixed_attempt(
            directory, gold_root, root, raw, declaration, schedule, authority,
            expected_release_sha256=digest_bytes(raw), destinations=destinations,
        )

    grade_read = "retrieval_evaluation_mixed_generated_grade.read_member"
    with patch(grade_read, side_effect=AssertionError("grading read before rank verification")):
        with pytest.raises(ValueError, match="member_digest_mismatch"):
            grade(grade_root, rank_terminal_sha256=digest_bytes(b"substituted terminal"))
        with pytest.raises(ValueError, match="rank_evidence"):
            grade(grade_root, native_stdout_sha256=digest_bytes(b"substituted receiver digest"))
        with pytest.raises(ValueError, match="release_inputs"):
            grade(grade_root, destinations_sha256=digest_bytes(b"substituted destinations"))
        with pytest.raises(ValueError, match="rank_evidence"):
            grade(grade_root, rank_journal_sha256=digest_bytes(b"substituted journal"))
        raw = canonical_bytes(release)
        with pytest.raises(ValueError, match="grade_root_binding"):
            grade_generated_mixed_attempt(
                directory, gold_root, failed_root, raw, declaration, schedule, authority,
                expected_release_sha256=digest_bytes(raw), destinations=destinations,
            )
    assert list(grade_root.iterdir()) == [] and list(failed_root.iterdir()) == []

    result = strict_json(grade(grade_root).read_bytes())
    assert result["status"] == "completed"
    rows = result["rows"]
    assert [row["slot_ordinal"] for row in rows] == list(range(216))
    assert {row["arm_id"] for row in rows} == set(W3_DEFAULT_ARMS)
    assert all(row["metrics"]["mrr@5"] > 0 for row in rows)
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        grade(failed_root, gold_sha256=digest_bytes(b"substituted gold"))
    assert strict_json((failed_root / "terminal.json").read_bytes())["status"] == "failed"
    for root in (grade_root, failed_root):
        with pytest.raises(ValueError, match="destination_exists"):
            grade(root)
