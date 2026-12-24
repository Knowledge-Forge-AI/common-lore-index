"""Reject altered W4 grading terminals at the assessment boundary."""

from copy import deepcopy
from dataclasses import asdict

import pytest

from retrieval_evaluation_context_graph_execution import ContextGraphObservation
from retrieval_evaluation_context_observation import ContextExecutionObservation
from retrieval_evaluation_context_request import ContextExecutionSlot
from retrieval_evaluation_context_schedule import ScheduledContextRequest
from retrieval_evaluation_context_terminal import ClosedContextSlot
import retrieval_evaluation_context_grade_readback as readback
from retrieval_supplement_primitives import canonical_bytes, digest_bytes


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ("digest", "digest"),
        ("identity", "identity"),
        ("failed", "terminal"),
        ("short", "slot_count"),
        ("order", "slot"),
        ("receipt", "slot"),
        ("status", "status"),
        ("rank_type", "rank"),
        ("rank_range", "rank"),
    ],
)
def test_grade_readback_rejects_an_inconsistent_terminal(tmp_path, monkeypatch, change, error) -> None:
    digest = digest_bytes(b"generated identity")
    identity = readback.ContextGradeIdentity("generated", digest, digest, digest, digest, digest, digest)
    slots = tuple(
        ClosedContextSlot(ScheduledContextRequest(index, ContextExecutionSlot(f"generated-{index}",
                          "current_graph_navigation_sqlite", 1), digest), digest)
        for index in range(2)
    )

    def verify_index(*args, **kwargs):
        assert kwargs["expected_admission_sha256"] == identity.admission_sha256
        assert kwargs["expected_case_ids"] == ("generated-0", "generated-1")
        return slots

    def observe(directory, request_root, slot):
        measurement = ContextGraphObservation({"status": "complete", "items": [{}], "neighbors": []}, 64, 1)
        return ContextExecutionObservation(slot.scheduled.slot, digest, measurement)

    monkeypatch.setattr(readback, "read_verified_context_index", verify_index)
    monkeypatch.setattr(readback, "read_closed_context_observation", observe)
    grade = {
        "schema": readback.GRADE_TERMINAL_SCHEMA, **asdict(identity), "status": "graded",
        "slots": [{
            "ordinal": index, "slot": asdict(slot.scheduled.slot), "receipt_sha256": slot.receipt_sha256,
            "status": "complete", "first_rank": 1,
        } for index, slot in enumerate(slots)],
    }
    edited = deepcopy(grade)
    if change == "identity":
        edited["gold_sha256"] = digest_bytes(b"foreign")
    elif change == "failed":
        edited["status"] = "failed"
    elif change == "short":
        edited["slots"].pop()
    elif change == "order":
        edited["slots"].reverse()
    elif change in {"receipt", "status", "rank_type", "rank_range"}:
        key, value = {
            "receipt": ("receipt_sha256", digest_bytes(b"foreign")),
            "status": ("status", "partial"),
            "rank_type": ("first_rank", True),
            "rank_range": ("first_rank", 2),
        }[change]
        edited["slots"][-1][key] = value
    raw = canonical_bytes(edited)
    expected_digest = digest_bytes(b"foreign") if change == "digest" else digest_bytes(raw)
    with pytest.raises(ValueError, match=f"context_grade_readback:{error}"):
        list(readback.iter_verified_context_grades(
            tmp_path, tmp_path, b"synthetic schedule", raw, expected_identity=identity,
            expected_grade_sha256=expected_digest, expected_case_ids=("generated-0", "generated-1"),
        ))
