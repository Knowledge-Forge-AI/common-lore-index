"""Matched W5 vector, archive and publication refusal tests."""

from dataclasses import replace
import gzip
from collections.abc import Iterator
from hashlib import sha256
import json
from pathlib import Path
from typing import cast
import pytest
from retrieval_public_text_contracts import PrivateMarkerScope
from retrieval_public_text_descriptors import PublicTextPreparation
from retrieval_public_text_response import ArmSeal
from common_lore_index_test_support.retrieval_w5_matched_fixture import (
    EVALUATOR,
    GRADE,
    make_synthetic_archives,
    ready_fit,
    synthetic_policy,
    synthetic_result,
    synthetic_tar,
)
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_archive import read_matched_archive
from retrieval_w5_matched_attempt import MatchedAttempt, SlotPlan
from retrieval_w5_matched_design import Arm, ObservationState, Outcome, Postflight, Preflight, Slot
from retrieval_w5_matched_grading import grade_closed_ranking
from retrieval_w5_matched_inputs import load_matched_input
from retrieval_w5_matched_publications import (
    MatchedPublications,
    MissingObservedIdentity,
    bind_matched_publications,
    full_policy_digest,
)
from retrieval_w5_matched_synthetic_vector import project_synthetic_exact_arm
from common_lore_index_test_support.retrieval_w5_matched_fixture import bind_synthetic_w5 as _bind
from common_lore_index_test_support.retrieval_w5_matched_fixture import synthetic_w5_vector_slot as _vector_slot


class _UnreadableRows(tuple[dict[str, object], ...]):
    def __iter__(self) -> Iterator[dict[str, object]]:
        pytest.fail("candidate rows were consumed before admission")


def _must_refuse_vector(plan: SlotPlan, pair: MatchedPublications, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        project_synthetic_exact_arm(
            plan, pair, _UnreadableRows(), preparation=cast(PublicTextPreparation, None),
            seal=cast(ArmSeal, None), scope=PrivateMarkerScope.create(("SYNTHETIC_PRIVATE_MARKER",)),
        )


def test_synthetic_vector_route_refuses_other_cohort_before_consuming_rows(tmp_path: Path) -> None:
    pair, root, *_ = _bind(tmp_path, cohort="different-test-cohort")
    assert pair.is_factory_issued() and pair.inputs.is_factory_issued() and not (root / GRADE).exists()
    _must_refuse_vector(_vector_slot(pair), pair, "synthetic_vector_custody")


@pytest.mark.parametrize("change", ("duck_pair", "copied_pair", "duck_input", "copied_input", "duck_plan", "duck_slot"))
def test_synthetic_vector_route_refuses_unissued_or_duck_typed_inputs(tmp_path: Path, change: str) -> None:
    class Unreadable:
        def __getattr__(self, name: str) -> object:
            pytest.fail(f"duck-typed object was read: {name}")

    pair, *_ = _bind(tmp_path)
    plan = _vector_slot(pair)
    reason = "synthetic_vector_custody"
    if change == "duck_pair":
        pair = cast(MatchedPublications, Unreadable())
    elif change == "copied_pair":
        pair = replace(pair)
    elif change in ("duck_input", "copied_input"):
        object.__setattr__(pair, "inputs", Unreadable() if change == "duck_input" else replace(pair.inputs))
    else:
        reason = "synthetic_vector_slot"
        plan = cast(SlotPlan, Unreadable()) if change == "duck_plan" else replace(plan, slot=cast(Slot, Unreadable()))
    _must_refuse_vector(plan, pair, reason)


@pytest.mark.parametrize("arm", (Arm.NATIVE, Arm.LEXICAL))
def test_synthetic_vector_route_refuses_other_arms(tmp_path: Path, arm: Arm) -> None:
    pair, *_ = _bind(tmp_path)
    _must_refuse_vector(_vector_slot(pair, arm=arm), pair, "synthetic_vector_slot")


def test_synthetic_vector_route_refuses_slot_missing_from_bound_schedule(tmp_path: Path) -> None:
    pair, *_ = _bind(tmp_path)
    plan = _vector_slot(pair)
    changed_schedule = tuple(slot for slot in pair.inputs.slots if slot != plan.slot)
    object.__setattr__(pair.inputs, "slots", changed_schedule)
    _must_refuse_vector(plan, pair, "synthetic_vector_slot")


@pytest.mark.parametrize("ordinal", (21, 22, 23, 24))
def test_synthetic_vector_route_refuses_control_slots(tmp_path: Path, ordinal: int) -> None:
    pair, *_ = _bind(tmp_path)
    _must_refuse_vector(_vector_slot(pair, ordinal), pair, "synthetic_vector_task")


@pytest.mark.parametrize("change", ("copied_task", "different_task", "refusal", "lexical_request"))
def test_synthetic_vector_route_checks_slot_task_and_request(tmp_path: Path, change: str) -> None:
    pair, *_ = _bind(tmp_path)
    plan = _vector_slot(pair)
    assert plan.task is not None
    updates = {
        "copied_task": {"task": replace(plan.task)},
        "different_task": {"task": pair.inputs.tasks[1]},
        "refusal": {"refusal_code": "synthetic_refusal"},
        "lexical_request": {"lexical_request": plan.task.lexical},
    }
    assert plan.task.lexical is not None
    _must_refuse_vector(replace(plan, **updates[change]), pair, "synthetic_vector_task")


@pytest.mark.parametrize("change,reason", (
    ("capture", "postgres_capture_drift"), ("pin", "stale_publication_receipt"),
))
def test_synthetic_vector_route_rechecks_postgres_before_projection(
    tmp_path: Path, change: str, reason: str,
) -> None:
    pair, _, _, captures, _, live = _bind(tmp_path)
    if change == "capture":
        captures[1] = replace(captures[1], vector_generation_id="changed")
    else:
        live.advance()
    _must_refuse_vector(_vector_slot(pair), pair, reason)


@pytest.mark.parametrize("entry", ("../escape", "/absolute", "bad/./member", "back\\slash"))
def test_archive_refuses_noncanonical_paths(tmp_path: Path, entry: str) -> None:
    raw = synthetic_tar({entry: b"body"})
    (tmp_path / EVALUATOR).write_bytes(raw)
    with pytest.raises(ValueError):
        read_matched_archive(tmp_path, EVALUATOR, expected_sha256=sha256(raw).hexdigest())


@pytest.mark.parametrize("damage", ("gzip", "padding", "wrong_digest", "symlink"))
def test_archive_refuses_changed_container(tmp_path: Path, damage: str) -> None:
    raw = synthetic_tar({"safe": b"body"})
    path = tmp_path / EVALUATOR
    if damage == "symlink":
        (tmp_path / "target").write_bytes(raw)
        path.symlink_to("target")
    else:
        path.write_bytes({"gzip": gzip.compress(raw), "padding": raw + b"\0" * 512}.get(damage, raw))
    expected = "1" * 64 if damage == "wrong_digest" else sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError):
        read_matched_archive(tmp_path, EVALUATOR, expected_sha256=expected)


@pytest.mark.parametrize("mutation,reason", (
    ("schedule", "schedule_identity"), ("lexical", "lexical_plan"), ("private_plan", "native_refusal"),
    ("file", "file_digest"), ("extra_member", "archive_inventory"),
))
def test_exact_input_rechecks_archived_members(tmp_path: Path, mutation: str, reason: str) -> None:
    archive = make_synthetic_archives()
    if mutation == "file":
        archive.evaluator["population/elm/specimen_0.py"] += b"x"
    elif mutation == "extra_member":
        archive.evaluator["evaluator-extra.json"] = b"{}"
    else:
        name, row, updates = {
            "schedule": ("schedule.json", 0, {"ordinal": 2}),
            "lexical": ("lexical-plans.json", 0, {"query": "changed"}),
            "private_plan": ("native-plans.json", 20, {"patterns": ["canopy"]}),
        }[mutation]
        rows = json.loads(archive.evaluator[name])
        rows[row].update(updates)
        archive.evaluator[name] = canonical_bytes(rows)
    root = tmp_path / "eval"
    commitment = archive.write(root, include_grade=False)
    with pytest.raises(ValueError, match=reason):
        load_matched_input(root, EVALUATOR, commitment)


@pytest.mark.parametrize("mutation,reason", (
    ("max_files", "full_policy_binding"), ("copied_input", "unbound_evaluator_input"),
    ("copied_pin", "publication_factory"), ("witness_count", "capture_file_census"),
    ("witness_bytes", "capture_bytes"), ("vector_missing", "fusion_component_readiness"),
))
def test_pair_refuses_invalid_current_policy_and_capture(tmp_path: Path, mutation: str, reason: str) -> None:
    pair, _, _, captures, _, _ = _bind(tmp_path)
    policy, _ = synthetic_policy()
    postgres_policy = replace(policy, max_projected_files=25) if mutation == "max_files" else policy
    assert postgres_policy.policy_digest() == policy.policy_digest()
    if mutation.startswith("witness"):
        rows = captures[1].files
        bad = replace(rows[0], lexical_entries=-1) if mutation == "witness_count" else replace(rows[0], sha256="b" * 64)
        captures[1] = replace(captures[1], files=(bad, *rows[1:]))
    elif mutation == "vector_missing":
        captures[1] = replace(captures[1], vector_generation_id=None)
    with pytest.raises(ValueError, match=reason):
        bind_matched_publications(
            replace(pair.inputs) if mutation == "copied_input" else pair.inputs,
            sqlite=pair.sqlite, postgres=replace(pair.postgres) if mutation == "copied_pin" else pair.postgres,
            sqlite_policy=policy, postgres_policy=postgres_policy, expected_policy_sha256=full_policy_digest(policy),
            read_sqlite_capture=lambda: captures[0], read_postgres_capture=lambda: captures[1],
        )


@pytest.mark.parametrize("mutation,expected", (
    ("missing_fit", Preflight.TECHNICAL_FAILURE), ("missing_baseline", Preflight.TECHNICAL_FAILURE),
    ("missing_query", Preflight.TECHNICAL_FAILURE), ("unreachable", Preflight.BELOW_FLOOR),
    ("oversize", Preflight.BELOW_FLOOR), ("below_census", Preflight.BELOW_FLOOR),
))
def test_preflight_retains_all_unstarted_without_opening_grade(
    tmp_path: Path, mutation: str, expected: Preflight,
) -> None:
    pair, _, ledger, _, _, _ = _bind(tmp_path)
    fit = ready_fit(pair)
    if mutation == "missing_baseline":
        fit = replace(fit, reachable_baselines={})
    elif mutation == "unreachable":
        fit = replace(fit, reachable_baselines=dict.fromkeys(fit.reachable_baselines, False))
    elif mutation == "missing_query":
        fit = replace(fit, query_tokens={})
    elif mutation == "oversize":
        fit = replace(fit, document_tokens=dict.fromkeys(fit.document_tokens, (513,)))
    elif mutation == "below_census":
        fit = replace(fit, document_tokens=dict.fromkeys(fit.document_tokens, ()))
    attempt = MatchedAttempt(pair, None if mutation == "missing_fit" else fit, journal_root=ledger)
    assert attempt.preflight is expected
    assert not attempt.run_next(lambda _: pytest.fail("rank invoked"), check_owner=lambda: None)
    journal = attempt.close(postflight=Postflight.VERIFIED)
    assert len(journal.events) == 72
    assert all(row.state is ObservationState.UNSTARTED for row in journal.events)
    assessment = grade_closed_ranking(journal, pair, grade_root=tmp_path / "absent", archive_name=GRADE)
    assert assessment.outcome is (Outcome.BELOW_FLOOR if expected is Preflight.BELOW_FLOOR else Outcome.INCOMPLETE)


@pytest.mark.parametrize("case,code,postflight", (
    ("missing", "lexical_generation_missing", Postflight.TECHNICAL_FAILURE),
    ("wrong", "observation_identity_drift", Postflight.INADMISSIBLE),
    ("mixed_wrong_missing", "observation_identity_drift", Postflight.INADMISSIBLE),
    ("extra_component", "vector_generation_drift", Postflight.INADMISSIBLE),
    ("missing_with_denied_hit", "hit_scope", Postflight.INADMISSIBLE),
    ("unavailable_drift", "postgres_capture_drift", Postflight.INADMISSIBLE),
    ("drift", "postgres_capture_drift", Postflight.INADMISSIBLE),
    ("pin", "stale_publication_receipt", Postflight.INADMISSIBLE),
    ("owner", "lease lost", Postflight.TECHNICAL_FAILURE),
))
def test_pg_slot_stops_at_missing_or_contradictory_proof(
    tmp_path: Path, case: str, code: str, postflight: Postflight,
) -> None:
    pair, _, ledger, captures, _, pg = _bind(tmp_path)
    attempt = MatchedAttempt(pair, ready_fit(pair), journal_root=ledger)
    assert attempt.run_next(lambda plan: synthetic_result(pair, plan.slot), check_owner=lambda: None)
    seen: list[Slot] = []

    def owner() -> None:
        if case == "owner" and seen:
            raise OSError("lease lost")

    def read(plan):
        seen.append(plan.slot)
        assert plan.slot.arm is Arm.LEXICAL
        result = synthetic_result(pair, plan.slot)
        if case == "missing":
            return replace(result, publication=replace(result.publication, lexical_generation_id=None))
        if case == "wrong":
            return replace(result, publication=replace(result.publication, accepted_run_id=2))
        if case == "mixed_wrong_missing":
            return replace(result, publication=replace(result.publication, publication_bundle_id=None, accepted_run_id=2))
        if case == "extra_component":
            return replace(result, publication=replace(result.publication, vector_generation_id="unexpected"))
        if case == "missing_with_denied_hit":
            return replace(result, publication=replace(result.publication, lexical_generation_id=None),
                           hits=(replace(result.hits[0], binding_id=pair.binding_ids["barred-a"]),))
        if case == "unavailable_drift":
            captures[1] = replace(captures[1], lexical_generation_id="changed")
            return None
        if case == "drift":
            captures[1] = replace(captures[1], lexical_generation_id="changed")
        elif case == "pin":
            pg.advance()
        return result

    error = MissingObservedIdentity if case == "missing" else OSError if case == "owner" else ValueError
    with pytest.raises(error, match=code):
        attempt.run_next(read, check_owner=owner)
    assert len(seen) == 1 and attempt.next_slot() is None
    journal = attempt.close(postflight=Postflight.VERIFIED)
    assert journal.postflight is postflight
    assert journal.events[0].state is ObservationState.RANKED
    assert all(row.state is ObservationState.UNSTARTED for row in journal.events[1:])
    chain = sorted((ledger / "events").glob("*.json"))
    closed = json.loads(chain[-1].read_bytes())
    assert closed["kind"] == "closed" and closed["payload"]["pending_slot"] is True
    assert json.loads(chain[-2].read_bytes())["kind"] == "admitted"
    result = grade_closed_ranking(journal, pair, grade_root=tmp_path / "absent", archive_name=GRADE)
    assert result.outcome is (Outcome.INADMISSIBLE if postflight is Postflight.INADMISSIBLE else Outcome.INCOMPLETE)
