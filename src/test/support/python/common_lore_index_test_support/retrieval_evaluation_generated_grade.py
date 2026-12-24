"""Generated gold and custody checks for the mixed-v1 integration rehearsal."""

from itertools import product
from pathlib import Path
from unittest.mock import patch

import pytest

from common_lore_index.retrieval.query_contracts import EvaluationLocator
from common_lore_index_test_support.retrieval_evaluation_fixture import MIXED_V1_GRAPH_ID, binding_id_for_alias
from common_lore_index_test_support.retrieval_evaluation_heldout_grade import _generated_catalog, prove_heldout_grade
from retrieval_body_study_files import publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_mixed_admission import MixedAdmission
from retrieval_evaluation_mixed_generated_grade import RELEASE_SCHEMA, TERMINAL_SCHEMA, grade_generated_mixed_attempt
from retrieval_evaluation_mixed_terminal import VerifiedMixedObservationStream
from retrieval_evaluation_schema import EvaluationTask, GoldTarget
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json


def _generated_positive_tasks(cases: tuple[tuple[str, int], ...]) -> tuple[EvaluationTask, ...]:
    binding = binding_id_for_alias("core")
    return tuple(
        EvaluationTask(
            task_id=task_id, family="exact_symbol_and_partial_name", split="calibration",
            question="Find the generated invoice.",
            permitted_query_plan={
                "query": "SyntheticInvoice", "limit": 5, "patterns": ["SyntheticInvoice"],
                "lexical_query_style": "ranked_terms", "projection_query_mode": "lexical",
            },
            graph_id=MIXED_V1_GRAPH_ID, generation=generation, selected_bindings=("core",),
            source_path_prefix="shared/", requested_mode="ranked_discovery", intended_match_surface="captured_text",
            comparability_stratum="body", comparator_exposure={},
            gold_targets=(GoldTarget(EvaluationLocator(binding, "shared/invoice.py"), 1, "Generated invoice"),),
            expected_capability_state="supported", expected_refusal_code=None, grading_rule="ranked_positive",
        )
        for task_id, generation in cases
    )


def generated_positive_catalog(cases: tuple[tuple[str, int], ...]) -> bytes:
    """Use the same synthetic task source for custodian projection and grade."""
    gold = canonical_bytes([task.to_dict() for task in _generated_positive_tasks(cases)])
    return canonical_bytes(_generated_catalog(gold).to_dict(), ascii_only=True)


def prove_generated_grading(
    directory: Path, declaration: bytes, schedule: bytes, authority: MixedAdmission,
    destinations: tuple[str, ...], terminal: str, evidence: VerifiedMixedObservationStream,
    failed_rank: tuple[Path, bytes, bytes, MixedAdmission],
) -> None:
    assert evidence.native_stdout is not None
    gold_root = directory.parent.parent / "generated-gold"
    grade_root = directory.parent.parent / "generated-grade"
    failed_root = directory.parent.parent / "generated-grade-failure"
    held_gold_root = directory.parent.parent / "generated-held-out-gold"
    held_grade_root = directory.parent.parent / "generated-held-out-refusal"
    orphan_grade_root = directory.parent.parent / "generated-orphan-terminal"
    for root in (gold_root, grade_root, failed_root, held_gold_root, held_grade_root, orphan_grade_root):
        root.mkdir(mode=0o700)
    gold = canonical_bytes([task.to_dict() for task in _generated_positive_tasks(authority.cases)])
    publish_member(gold_root, "gold.json", gold)
    release = {
        "schema": RELEASE_SCHEMA, "attempt_id": directory.name,
        "admission_sha256": authority.admission_sha256, "schedule_sha256": digest_bytes(schedule),
        "rank_terminal_sha256": terminal, "rank_journal_sha256": evidence.journal_sha256,
        "native_stdout_sha256": evidence.native_stdout.sha256,
        "destinations_sha256": digest_bytes(canonical_bytes(destinations)), "gold_sha256": digest_bytes(gold),
        "grade_root_identity": root_identity(grade_root),
    }

    def grade(
        root: Path, *, ranking: Path = directory, gold_input: Path = gold_root, declaration_input: bytes = declaration,
        schedule_input: bytes = schedule, admission_input: MixedAdmission = authority,
        release_anchor: str | None = None, **updates: str,
    ) -> Path:
        raw = canonical_bytes(release | {"grade_root_identity": root_identity(root)} | updates)
        return grade_generated_mixed_attempt(
            ranking, gold_input, root, raw, declaration_input, schedule_input, admission_input,
            expected_release_sha256=release_anchor or digest_bytes(raw), destinations=destinations,
        )

    grade_read = "retrieval_evaluation_mixed_generated_grade.read_member"
    with patch(grade_read, side_effect=AssertionError("grading read before rank verification")):
        with pytest.raises(ValueError, match="release_digest"):
            grade(grade_root, release_anchor=digest_bytes(b"substituted release"))
        with pytest.raises(ValueError, match="generated_scope"):
            grade(grade_root, attempt_id="non-synthetic")
        with pytest.raises(ValueError, match="generated_scope"):
            grade(grade_root, admission_input=MixedAdmission(authority.admission_sha256, (("outside-scope", 1),)))
        with pytest.raises(ValueError, match="overlapping_roots"):
            grade(grade_root, gold_input=grade_root)
        with pytest.raises(ValueError, match="mixed_admission:digest"):
            grade(grade_root, declaration_input=b"substituted declaration")
        with pytest.raises(ValueError, match="release_inputs"):
            grade(grade_root, schedule_input=b"substituted schedule")
        failed_dir, failed_declaration, failed_schedule, failed_authority = failed_rank
        with pytest.raises(ValueError, match="attempt_not_completed"):
            grade(
                grade_root, ranking=failed_dir, declaration_input=failed_declaration,
                schedule_input=failed_schedule, admission_input=failed_authority,
                attempt_id=failed_dir.name, schedule_sha256=digest_bytes(failed_schedule),
                admission_sha256=failed_authority.admission_sha256,
                rank_terminal_sha256=digest_bytes((failed_dir / "terminal.json").read_bytes()),
            )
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
    assert result["schema"] == TERMINAL_SCHEMA and result["attempt_id"] == directory.name
    rows = result["rows"]
    assert [row["slot_ordinal"] for row in rows] == list(range(216))
    assert [(row["arm_id"], (row["task_id"], row["generation"]), row["repetition"]) for row in rows] == list(
        product(W3_DEFAULT_ARMS, authority.cases, (1, 2, 3)),
    )
    assert all(row["grading_state"] == "correct" and row["metrics"]["mrr@5"] > 0 for row in rows)
    assert result["release_sha256"] == digest_bytes(canonical_bytes(release))
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        grade(failed_root, gold_sha256=digest_bytes(b"substituted gold"))
    assert strict_json((failed_root / "terminal.json").read_bytes())["status"] == "failed"
    held_gold = canonical_bytes([task | {"split": "held_out"} for task in strict_json(gold)])
    publish_member(held_gold_root, "gold.json", held_gold)
    with pytest.raises(ValueError, match="gold_census"):
        grade(held_grade_root, gold_input=held_gold_root, gold_sha256=digest_bytes(held_gold))
    assert strict_json((held_grade_root / "terminal.json").read_bytes())["status"] == "failed"

    publish_member(orphan_grade_root, "terminal.json", canonical_bytes({"fixture": "orphan terminal"}))
    with patch(grade_read, wraps=read_member) as read:
        for root in (grade_root, failed_root, orphan_grade_root):
            terminal_path = root / "terminal.json"
            terminal_raw = terminal_path.read_bytes()
            with pytest.raises(ValueError, match="grade_root_not_empty"):
                grade(root)
            assert terminal_path.read_bytes() == terminal_raw
        assert not (orphan_grade_root / "claim.json").exists()
        assert not read.called

    prove_heldout_grade(directory, declaration, schedule, authority, destinations, terminal, evidence, gold)
