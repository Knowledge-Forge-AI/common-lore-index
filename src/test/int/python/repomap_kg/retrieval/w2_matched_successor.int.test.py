"""Exercise separated custody, the real journal, and grade claim on generated rows.

Each scenario is ranked and graded under binding v2 and under binding v3 (W2-RERUN-4: ten custody documents, a
feasible generated cell record). Binding v3 must change no floor status or diagnostic; it only adds ``cell_drift``.
"""

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from common_lore_index.retrieval.query_contracts import (
    DEFAULT_ORDERING_POLICY_VERSION, QUERY_CONTRACT_VERSION, CapabilityState, FallbackDisclosure, MatchSurface,
    QueryEnvelope, QueryHit, QueryMode, QueryScope, refused_envelope, unavailable_envelope,
)
from common_lore_index_test_support.retrieval_matched_fixture import (
    ATTEMPT, GeneratedMatched, generated_matched, generated_matched_v3,
)
from retrieval_body_study_files import publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_accounting import ByteLayerAccounting, ExecutionState
from retrieval_evaluation_matched_binding import SOURCE_MEMBER
from retrieval_evaluation_matched_grade import RELEASE_SCHEMA, grade_matched_attempt
from retrieval_evaluation_mixed_admission import read_completed_mixed_attempt, run_claimed_mixed_attempt
from retrieval_evaluation_mixed_heldout_grade import RANK_EXIT_SCHEMA as LEGACY_RANK_EXIT_SCHEMA
from retrieval_evaluation_mixed_ranking import NATIVE_LAUNCH_PLAN_MEMBER
from retrieval_evaluation_mixed_request import MixedExecutionRequest
from retrieval_evaluation_mixed_request_projection import project_matched_admission
from retrieval_evaluation_mixed_schedule import ScheduledMixedRequest
from retrieval_evaluation_repetitions import TaskOutcome
from retrieval_evaluation_w2_rank_exit import rank_exit as w2_rank_exit, rank_grant
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json


def _graded(tmp_path: Path, fault: str, fixture: GeneratedMatched) -> dict[str, Any]:
    """Rank and grade ``fixture`` once under ``fault``; return the grade terminal's ``matched_quality``."""
    tmp_path.mkdir()
    study = fixture.verify()
    projection, bundle = project_matched_admission(
        study, attempt_id=ATTEMPT, candidate_source_digests=fixture.source_digests,
        command_digests={index: digest_bytes(str(index).encode()) for index in range(36)},
    )
    requests, attempts, custody, grade = (tmp_path / name for name in ("requests", "attempts", "custody", "grade"))
    for path in (requests, attempts, custody, grade):
        path.mkdir(mode=0o700)
    for name, raw in projection.members:
        publish_member(requests, name, raw)
    sources = fixture.sources | {SOURCE_MEMBER: fixture.binding, NATIVE_LAUNCH_PLAN_MEMBER: bundle.native_launch_plan}
    cells = {row["id"]: row["cell"] for row in strict_json(fixture.documents["allocation"])["targets"]}
    tasks = {task.task_id: task for task in study.tasks}
    first_floor = "QUAL-V2-POSTGRES_NATIVE_FTS-POSTGRESQL-01"
    first_planned = next(key for key, floor in study.memberships.items() if floor == first_floor)
    unassigned = next((task.task_id, first_planned[1]) for task in study.tasks
                      if study.memberships.get((task.task_id, first_planned[1])) not in (None, first_floor)
                      and task.requested_mode == cells[first_floor]["requested_mode"]
                      and task.comparability_stratum == cells[first_floor]["comparability_stratum"])

    def outcome(request: MixedExecutionRequest) -> tuple[TaskOutcome, bytes | None]:
        arm = request.arm
        task = tasks[request.task_id]
        membership = task.task_id, arm
        cell = cells.get(study.memberships.get(membership, ""))
        if fault == "unexpected_membership" and membership == unassigned:
            cell = cells[first_floor]
        requested = QueryMode(request.requested_mode)
        scope = QueryScope(graph_id=request.graph_id, backend="native_filesystem" if arm == "native_tools_baseline" else arm.split(":")[-1])
        if membership in study.safety_pairs:
            envelope = refused_envelope(requested_mode=requested, scope=scope, refusal_code="generated_body_denied")
            state = ExecutionState.REFUSED
        elif cell is None or (fault == "unavailable" and membership == first_planned):
            envelope = unavailable_envelope(requested_mode=requested, scope=scope)
            state = ExecutionState.UNAVAILABLE
        else:
            surface = MatchSurface(cell["match_surface"])
            fallback = FallbackDisclosure.from_mapping(cell["fallback"]) if cell["fallback"] is not None else None
            envelope = QueryEnvelope(
                contract_version=QUERY_CONTRACT_VERSION, requested_mode=requested,
                effective_mode=QueryMode(cell["effective_mode"]), match_surface=surface, scope=scope,
                ordering_policy_version=DEFAULT_ORDERING_POLICY_VERSION, capability_state=CapabilityState.AVAILABLE,
                scope_complete=True, fallback=fallback, provenance={"query_style": cell["query_style"]},
                hits=(QueryHit(task.gold_targets[0].locator, surface, 1),),
            ).validate()
            state = ExecutionState.COMPLETED
        frame = canonical_bytes(envelope.to_dict(), ascii_only=True) + b"\n" if arm == "native_tools_baseline" else None
        return (state, envelope, 10, ByteLayerAccounting()), frame

    def destination(entry: ScheduledMixedRequest) -> str:
        return study.destinations[entry.arm, entry.generation]

    with pytest.raises(ValueError, match="matched_rank:study_binding"):
        run_claimed_mixed_attempt(
            attempts, requests, bundle.declaration, projection.schedule, sources | {SOURCE_MEMBER: b"changed"},
            bundle.authority, resolve_destination=destination, execute=outcome, validate_envelope=lambda _: None,
        )
    assert not list(attempts.iterdir())
    ranking = run_claimed_mixed_attempt(
        attempts, requests, bundle.declaration, projection.schedule, sources, bundle.authority,
        resolve_destination=destination, execute=outcome, validate_envelope=lambda _: None,
    )
    terminal_sha = digest_bytes((ranking / "terminal.json").read_bytes())
    stream = read_completed_mixed_attempt(
        ranking, bundle.declaration, projection.schedule, bundle.authority,
        expected_terminal_sha256=terminal_sha, expected_destinations=projection.destinations,
    )
    assert stream.native_stdout is not None and stream.observation_count == 216
    destinations_sha = digest_bytes(canonical_bytes(projection.destinations))

    def exit_for(binding_sha256: str) -> bytes:
        """A ``cloe-w2-matched-rank-exit-v1`` for this rank (W2-BUILD-11 grades only the W2 exit)."""
        generated = digest_bytes(b"generated rank role")
        grant = rank_grant(
            grant_serial="generated-grant-1", binding_sha256=binding_sha256, attempt_id=ATTEMPT,
            admission_sha256=bundle.authority.admission_sha256, schedule_sha256=study.schedule_sha256,
            destinations_sha256=destinations_sha, commit="a" * 40, tree="b" * 40, closure_sha256=generated,
            sdk_image=digest_bytes(b"generated sdk"), postgres_image=digest_bytes(b"generated postgres"),
            role_recipe_sha256=generated, ledger_root_identity=[1, 1], attempts_root_identity=list(root_identity(attempts)),
        )
        assert stream.native_stdout is not None
        frame = {"terminal_sha256": terminal_sha, "journal_sha256": stream.journal_sha256,
                 "native_stdout_sha256": stream.native_stdout.sha256, "observation_count": 216, "delivered_frames": 36}
        return w2_rank_exit(strict_json(grant), grant_sha256=digest_bytes(grant), frame=frame, role={
            "sdk_image": digest_bytes(b"generated sdk"), "recipe_sha256": generated, "entry_sha256": generated,
            "container_id": "c" * 64, "exit_code": 0, "oom_killed": False, "stderr_sha256": generated})

    rank_exit = exit_for(digest_bytes(fixture.binding))
    legacy_exit = canonical_bytes({
        "schema": LEGACY_RANK_EXIT_SCHEMA, "attempt_id": ATTEMPT, "admission_sha256": bundle.authority.admission_sha256,
        "schedule_sha256": study.schedule_sha256, "rank_terminal_sha256": terminal_sha,
        "exit_code": 0, "rank_role_cleanup_proven": True,
    })
    other_exit = exit_for(digest_bytes(b"other binding"))
    release = {
        "schema": RELEASE_SCHEMA, "attempt_id": ATTEMPT, "admission_sha256": bundle.authority.admission_sha256,
        "schedule_sha256": study.schedule_sha256, "rank_terminal_sha256": terminal_sha,
        "rank_journal_sha256": stream.journal_sha256, "native_stdout_sha256": stream.native_stdout.sha256,
        "destinations_sha256": destinations_sha, "rank_exit_sha256": digest_bytes(rank_exit),
        "matched_binding_sha256": digest_bytes(fixture.binding), "gold_sha256": digest_bytes(fixture.documents["catalog"]),
        "grade_root_identity": root_identity(grade),
    }
    assert len(fixture.documents) == len(strict_json(fixture.binding)["documents"]) in (8, 10)
    for name, payload in fixture.documents.items():
        publish_member(custody, name + ".json", payload)

    def run(exit_raw: bytes = rank_exit, **fields: Any) -> Path:
        raw = canonical_bytes(release | {"rank_exit_sha256": digest_bytes(exit_raw)} | fields)
        return grade_matched_attempt(
            ranking, custody, grade, raw, bundle.declaration, projection.schedule, bundle.authority,
            binding_raw=fixture.binding, expected_binding_sha256=digest_bytes(fixture.binding),
            expected_release_sha256=digest_bytes(raw), rank_exit_raw=exit_raw, destination_digests=study.destinations,
            live_candidate_digests=fixture.source_digests,
        )

    with patch("retrieval_evaluation_matched_grade.read_member", wraps=read_member) as opened:
        with pytest.raises(ValueError, match="matched_grade:study_binding"):
            run(matched_binding_sha256=digest_bytes(b"other binding"), exit_raw=other_exit)
        with pytest.raises(ValueError, match="^w2_rank_exit:encoding$"):
            run(exit_raw=legacy_exit)
        with pytest.raises(ValueError, match="^matched_grade:rank_exit_binding$"):
            run(exit_raw=other_exit)
        with pytest.raises(ValueError, match="^matched_grade:rank_exit_binding$"):
            run(rank_journal_sha256=digest_bytes(b"other journal"))
        assert not opened.called and not list(grade.iterdir())
        result = strict_json(run().read_bytes(), maximum_bytes=4 * 1024 * 1024)
        with pytest.raises(ValueError, match="grade_root_not_empty"):
            run()
        assert opened.call_count == len(fixture.documents)
    assert len(result["rows"]) == 216
    assert result["native_delivery"]["delivered_frames"] == 36
    quality = result["matched_quality"]
    assert quality["safety_applicable_cases"] == quality["safety_correct_cases"] == 4
    floor_rows = {row["id"]: row for row in quality["quality_requirements"]}
    assert len(floor_rows) == 15
    held = {first_floor}
    if fault == "unexpected_membership":
        held.add(study.memberships[unassigned])
        assert floor_rows[study.memberships[unassigned]]["status"] == "unmeasured"
    assert all(row["status"] == "passed" for key, row in floor_rows.items() if key not in held)
    expected = floor_rows[first_floor]
    assert expected["status"] == ("passed" if fault == "none" else "unmeasured")
    if fault == "unavailable":
        assert expected["graded_cases"] == expected["planned_cases"] - 1
        assert expected["fixed_denominator_diagnostic"] < 1
    return dict(quality)


@pytest.mark.parametrize("fault", ["none", "unavailable", "unexpected_membership"])
def test_matched_successor_consumes_exact_rank_and_grades_once(tmp_path: Path, fault: str) -> None:
    v2, v3 = generated_matched(), generated_matched_v3()
    assert [strict_json(item.binding)["schema"] for item in (v2, v3)] == [
        "cloe-w2-matched-study-binding-v2", "cloe-w2-matched-study-binding-v3"]
    old, new = _graded(tmp_path / "v2", fault, v2), _graded(tmp_path / "v3", fault, v3)
    drift = new.pop("cell_drift")
    # Golden equality: the same rank grades to the same floor statuses and diagnostics under either binding.
    assert new == old and "cell_drift" not in old
    # Each fault moves one planned route (three repetitions) off the record's cell: the unavailable route, or the
    # route planned for another floor that observes the first floor's cell.
    assert drift == (0 if fault == "none" else 3)
