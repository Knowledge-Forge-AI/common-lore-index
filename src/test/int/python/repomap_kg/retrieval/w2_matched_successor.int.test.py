"""Exercise separated custody, the real journal, and grade claim on generated rows.

Each scenario is ranked and graded under binding v2 and under binding v3 (W2-RERUN-4: ten custody documents, a
feasible generated cell record). Binding v2 grades over allocation v1 and binding v3 over allocation v2 (ADR 0243),
which differ in seven planned counts. Binding v3's grade must equal a golden: binding v2's grade with those seven
floors' rows replaced by literal rows, plus ``cell_drift``. Binding v3 reads custody record v3, so its scenario runs
under the fixture's custody pins (W2-SUPP-4).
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

FTS_01 = "QUAL-V2-POSTGRES_NATIVE_FTS-POSTGRESQL-01"
FTS_03 = "QUAL-V2-POSTGRES_NATIVE_FTS-POSTGRESQL-03"
# ADR 0243's seven changed planned counts: floor -> (allocation v1, allocation v2). Every other floor is unchanged.
CHANGED_PLANNED = {
    "QUAL-V2-CAPTURED_PROJECTION_REFERENCE-POSTGRESQL-01": (5, 6),
    "QUAL-V2-CAPTURED_PROJECTION_REFERENCE-SQLITE-01": (5, 6),
    "QUAL-V2-CURRENT_GRAPH_BASELINE-POSTGRESQL-04": (2, 1),
    "QUAL-V2-CURRENT_GRAPH_BASELINE-SQLITE-04": (2, 1),
    "QUAL-V2-NATIVE_TOOLS_BASELINE-01": (5, 6),
    "QUAL-V2-NATIVE_TOOLS_BASELINE-05": (2, 1),
    FTS_01: (3, 4),
}
# FTS-01 is the faulted floor: (status, planned_cases, graded_cases, fixed_denominator_diagnostic) per fault, under
# binding v2 and binding v3. Each generated positive task has one gold target, so a measured case scores 1.0 and a
# missed one 0.0. No fault lands on another changed floor, so each of those grades (passed, n, n, 1.0).
FTS_01_ROWS = {
    "none": (("passed", 3, 3, 1.0), ("passed", 4, 4, 1.0)),
    "unavailable": (("unmeasured", 3, 2, 0.666667), ("unmeasured", 4, 3, 0.75)),
    "unexpected_membership": (("unmeasured", 3, 3, 1.0), ("unmeasured", 4, 4, 1.0)),
}
ROW_FIELDS = ("status", "planned_cases", "graded_cases", "fixed_denominator_diagnostic")


def _changed_rows(fault: str, side: int) -> dict[str, tuple[object, ...]]:
    """The literal rows of the seven changed floors under binding v2 (``side`` 0) or binding v3 (``side`` 1)."""
    rows: dict[str, tuple[object, ...]] = {floor: ("passed", counts[side], counts[side], 1.0)
                                           for floor, counts in CHANGED_PLANNED.items()}
    return rows | {FTS_01: FTS_01_ROWS[fault][side]}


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
    first_floor = FTS_01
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
    # Under both allocations the unassigned route is slot 3's FTS-03 membership, whose planned count is unchanged.
    assert (unassigned[0], study.memberships[unassigned]) == (study.tasks[2].task_id, FTS_03)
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
    old = _graded(tmp_path / "v2", fault, v2)
    with v3.pinned():  # custody record v3 is read under the P1/P2 pins a real study sets (W2-SUPP-4)
        new = _graded(tmp_path / "v3", fault, v3)
    drift = new.pop("cell_drift")
    # The literal table is exactly the difference between the two allocation files.
    v1_planned, v2_planned = ({target["id"]: target["planned_distinct_positives"]
                               for target in strict_json(fixture.documents["allocation"])["targets"]}
                              for fixture in (v2, v3))
    assert {floor: (v1_planned[floor], v2_planned[floor]) for floor in v1_planned
            if v1_planned[floor] != v2_planned[floor]} == CHANGED_PLANNED
    # Binding v2's changed rows are the literal v1 rows; the golden replaces them with the literal v2 rows.
    assert "cell_drift" not in old
    assert {row["id"]: tuple(row[name] for name in ROW_FIELDS) for row in old["quality_requirements"]
            if row["id"] in CHANGED_PLANNED} == _changed_rows(fault, 0)
    changed = _changed_rows(fault, 1)
    golden = {**old, "quality_requirements": [
        {**row, **dict(zip(ROW_FIELDS, changed[row["id"]], strict=True))} if row["id"] in changed else row
        for row in old["quality_requirements"]]}
    assert new == golden
    # Each fault moves one planned route (three repetitions) off the record's cell: the unavailable route, or the
    # route planned for another floor that observes the first floor's cell.
    assert drift == (0 if fault == "none" else 3)
