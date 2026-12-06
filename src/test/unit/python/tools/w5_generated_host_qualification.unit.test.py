"""Regression tests for generated supervisor receipts and creation custody."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import w5_generated_rehearsal_grant as generated_grant
from retrieval_public_text_sources import closure_identity
from retrieval_supplement_primitives import canonical_bytes
from w5_generated_host_launch import launch_generated_supervisor
from w5_generated_supervisor_lifecycle import (
    REFUSAL,
    TERMINAL,
    failure_reason,
    reconcile_created_supervisor,
    verify_terminal,
)

BUNDLE = "1" * 64
GRANT = "2" * 64
IDENTIFIER = "3" * 64
NAME = "cloe-w5-supervisor-" + "4" * 32
IMAGE = "sha256:" + "5" * 64
DOCUMENT = {"schema": TERMINAL, "bundle_sha256": BUNDLE, "terminal_sha256": "6" * 64, "terminal_bytes": 17}


def frame(document: dict) -> bytes:
    return json.dumps(document).encode() + b"\n"


def test_supervisor_accepts_one_bound_terminal() -> None:
    assert verify_terminal(frame(DOCUMENT), BUNDLE) == DOCUMENT


@pytest.mark.parametrize("bad", (
    b'{"bundle_sha256":"unbound",' + frame(DOCUMENT)[1:],
    frame(DOCUMENT | {"terminal_sha256": 123}),
    frame(DOCUMENT | {"terminal_bytes": True}),
    frame(DOCUMENT | {"unexpected": None}),
    frame(DOCUMENT) * 2,
))
def test_supervisor_refuses_ambiguous_or_invalid_terminal(bad: bytes) -> None:
    with pytest.raises(ValueError):
        verify_terminal(bad, BUNDLE)


def test_refusal_logs_with_conflicting_codes_are_ignored() -> None:
    raw = frame({"schema": REFUSAL, "reason": "matched_input:w5_fixture"})
    logs = Mock(return_value=raw)
    assert failure_reason({"logs": logs}, IDENTIFIER) == "matched_input:w5_fixture"
    logs.return_value = b'{"reason":"RuntimeError",' + raw[1:]
    assert failure_reason({"logs": logs}, IDENTIFIER) is None


def test_create_recovery_refuses_ambiguous_census() -> None:
    inspect = Mock()
    remove = Mock()
    engine = {"census": lambda: {IDENTIFIER, "7" * 64}, "inspect": inspect, "remove_force": remove}
    with pytest.raises(RuntimeError, match="create recovery census"):
        reconcile_created_supervisor(engine, name=NAME, image=IMAGE, inputs={}, bundle_sha256=BUNDLE, grant_sha256=GRANT)
    inspect.assert_not_called()
    remove.assert_not_called()


def test_consumed_host_intent_refuses_before_loading_grant(tmp_path: Path) -> None:
    (tmp_path / "intent.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="w5_generated_host_run_root"):
        launch_generated_supervisor(tmp_path, {}, docker=Path("/unused"), review_path=tmp_path / "review.json",
            review_sha256=BUNDLE, bundle_sha256=BUNDLE, grant_sha256=GRANT)


def _rehearsal_bundle() -> dict:
    return {
        "model_source_closure": {"reader.py": "sha256:" + "8" * 64},
        "postgres": {"archive_sha256": "sha256:" + "9" * 64},
        "roles": {"rank": {"source_manifest_sha256": "a" * 64}},
        "model_artifact_profile_sha256": "sha256:" + "b" * 64,
    }


def _rehearsal_grant(*, interrupt: bool) -> dict:
    starts = dict(generated_grant.APPROVED_STARTS)
    if interrupt:
        starts.update(model=0, grade=0)
    return {
        "schema": generated_grant.SCHEMA,
        "phase": generated_grant.PHASE,
        "mode": "synthetic",
        "bundle_sha256": BUNDLE,
        "protocol_sha256": "c" * 64,
        "operator_decision_sha256": "d" * 64,
        "maximum_starts": starts,
    }


@pytest.mark.parametrize(
    ("flag", "interrupt", "mode", "refusal"),
    (
        (None, True, "synthetic", "w5_generated_grant_scope"),
        ("rank_after_reservation", False, "synthetic", "w5_generated_grant_scope"),
        ("rank_before_reservation", True, "synthetic", "w5_generated_grant_fixture_control"),
        ("rank_after_reservation", True, "held_out", "w5_generated_grant_scope"),
    ),
)
def test_generated_grant_refuses_mixed_interruption_scope(
    tmp_path: Path, flag: str | None, interrupt: bool, mode: str, refusal: str,
) -> None:
    bundle = _rehearsal_bundle()
    if flag is not None:
        bundle["fixture_control"] = flag
    grant = _rehearsal_grant(interrupt=interrupt) | {"mode": mode}
    with pytest.raises(ValueError, match=refusal):
        generated_grant.bind_grant(
            canonical_bytes(grant), bundle=bundle, bundle_sha256=BUNDLE, backings=tmp_path,
        )


@pytest.mark.parametrize("interrupt", (False, True))
def test_generated_grant_preserves_success_and_rank_only_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interrupt: bool,
) -> None:
    bundle = _rehearsal_bundle()
    if interrupt:
        bundle["fixture_control"] = "rank_after_reservation"
    grant = _rehearsal_grant(interrupt=interrupt)
    observed = SimpleNamespace(
        protocol_sha256=grant["protocol_sha256"],
        operator_decision_sha256=grant["operator_decision_sha256"],
        split_runtime=SimpleNamespace(
            rank=SimpleNamespace(login=generated_grant.RANK_LOGIN),
            grade=SimpleNamespace(login=generated_grant.GRADE_LOGIN),
        ),
        runtime=SimpleNamespace(
            source_sha256=bundle["roles"]["rank"]["source_manifest_sha256"],
            runtime_archive_sha256=bundle["postgres"]["archive_sha256"].removeprefix("sha256:"),
            worker_source_sha256=closure_identity("worker", bundle["model_source_closure"]).removeprefix("sha256:"),
            artifact_profile_sha256=bundle["model_artifact_profile_sha256"].removeprefix("sha256:"),
        ),
    )
    read_plan = Mock(return_value=observed)
    monkeypatch.setattr(generated_grant, "read_ranking_plan", read_plan)
    authority = generated_grant.bind_grant(
        canonical_bytes(grant), bundle=bundle, bundle_sha256=BUNDLE, backings=tmp_path,
    )
    assert authority.verify_start(BUNDLE)
    with pytest.raises(ValueError, match="w5_generated_grant_start"):
        authority.verify_start(BUNDLE)
    assert authority.approve_rank(GRANT, IDENTIFIER) == GRANT
    read_plan.assert_called_once_with(
        tmp_path / "rank-controls", expected_plan_sha256=GRANT, mode="synthetic",
    )
    if interrupt:
        with pytest.raises(ValueError, match="w5_generated_grant_model_order"):
            authority.approve_model(GRANT, IMAGE)
        with pytest.raises(ValueError, match="w5_generated_grant_grade_order"):
            authority.approve_grade(GRANT, IDENTIFIER, IDENTIFIER)
    else:
        assert authority.approve_model(GRANT, IMAGE)
