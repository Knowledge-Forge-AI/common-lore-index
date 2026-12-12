"""Exercise the held-out grade entrypoint with a wholly generated catalog."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from common_lore_index_test_support.retrieval_evaluation_fixture import binding_id_for_alias
from common_lore_index_test_support.retrieval_evaluation_retained_fixture import proposal, receipt, retained_attempt
from retrieval_body_study_files import publish_member, read_member
from retrieval_body_study_journal_io import root_identity
from retrieval_evaluation_mixed_admission import MixedAdmission, _decode_admission
from retrieval_evaluation_mixed_heldout_grade import (
    RANK_EXIT_SCHEMA, RELEASE_SCHEMA, TERMINAL_SCHEMA, grade_heldout_mixed_attempt,
)
from retrieval_evaluation_mixed_ranking import NATIVE_LAUNCH_PLAN_MEMBER, _native_grants
from retrieval_evaluation_mixed_request_projection import bind_mixed_admission, project_mixed_requests
from retrieval_evaluation_mixed_terminal import VerifiedMixedObservationStream
from retrieval_evaluation_schema import (
    FREEZE_MANIFEST_SCHEMA_VERSION, TASK_CATALOG_SCHEMA_VERSION, TASK_FAMILIES,
    EvaluationTask, FreezeManifest, TaskCatalog,
)
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json


def _generated_catalog(gold_raw: bytes) -> TaskCatalog:
    held = iter(EvaluationTask.from_mapping(row) for row in strict_json(gold_raw))
    tasks: list[EvaluationTask] = []
    prototype = next(held)
    pending = iter((prototype, *held))
    for family, (_, calibration_count, held_count) in TASK_FAMILIES.items():
        tasks.extend(replace(
            prototype, family=family, task_id=f"calibration-{family}-{index}",
        ) for index in range(calibration_count))
        tasks.extend(replace(next(pending), family=family, split="held_out") for _ in range(held_count))
    return TaskCatalog(TASK_CATALOG_SCHEMA_VERSION, "generated-mixed-grade", tuple(tasks)).validate()


def _prove_custodian_projection(catalog: TaskCatalog, cases: tuple[tuple[str, int], ...]) -> None:
    ready = replace(catalog, tasks=tuple(
        replace(task, question="Find a generated invoice.", requested_mode="ranked_discovery",
                intended_match_surface="stored_metadata", permitted_query_plan={"query": "SyntheticInvoice"},
                gold_targets=tuple(replace(target, rationale="GRADE_SENTINEL") for target in task.gold_targets))
        for task in catalog.tasks
    ))
    direct, graph_seed = cases[0][0], cases[1][0]
    overrides = {
        direct: replace(
            ready.held_out_tasks()[0], requested_mode="exact_identity", intended_match_surface="direct_handoff",
            permitted_query_plan={
                "workflow": "direct_handoff", "binding_alias": "core", "binding_id": binding_id_for_alias("core"),
                "source_relative_path": "shared/caller.py", "start_line": 1, "end_line": 2,
                "expected_substring": "caller-authored check", "canonical_key": "source:caller-key",
            },
        ),
        graph_seed: replace(
            ready.held_out_tasks()[1], requested_mode="graph_investigation", intended_match_surface="canonical_graph",
            permitted_query_plan={"query": "Generated", "seed_node": "file:core/shared/caller.py"},
        ),
    }
    ready = replace(ready, tasks=tuple(overrides.get(task.task_id, task) for task in ready.tasks))
    raw = canonical_bytes(ready.to_dict(), ascii_only=True)
    pins = {(arm, generation): digest_bytes(f"{arm}/{generation}".encode())
            for arm in W3_DEFAULT_ARMS for _, generation in cases}
    plan = project_mixed_requests(
        raw, expected_catalog_sha256=digest_bytes(raw), expected_cases=cases,
        attempt_id="synthetic-graded-projection", destination_digests=pins,
    )
    assert len(plan.members) == 216
    assert all(b"GRADE_SENTINEL" not in raw and b"gold_targets" not in raw for _, raw in plan.members)
    for _, member in plan.members:
        parsed = strict_json(member)
        graph_arm = parsed["arm"].startswith("current_graph_baseline:")
        if parsed["task_id"] == direct:
            handoff = parsed["query_plan"]
            if parsed["arm"] == "native_tools_baseline":
                assert handoff["source_relative_path"] == "shared/caller.py"
                assert handoff["expected_substring"] == "caller-authored check" and "canonical_key" not in handoff
            elif graph_arm:
                assert handoff == {"canonical_key": "source:caller-key", "workflow": "direct_handoff"}
            else:
                assert handoff == {"workflow": "direct_handoff"}
        if parsed["task_id"] == graph_seed:
            assert parsed["intended_match_surface"] == "canonical_graph"
            assert ("seed_node" in parsed["query_plan"]) is graph_arm
    rows = strict_json(plan.schedule)["entries"]
    commands = {ordinal: digest_bytes(f"command:{ordinal}".encode())
                for ordinal, row in enumerate(rows) if row["arm"] == "native_tools_baseline"}
    provenance = {"runtime.py": digest_bytes(b"generated runtime")}
    bundle = bind_mixed_admission(
        attempt_id="synthetic-graded-projection",
        projection=plan, expected_schedule_sha256=digest_bytes(plan.schedule), expected_cases=cases, command_digests=commands,
        candidate_source_digests=provenance,
    )
    declaration, schedule = _decode_admission(bundle.declaration, plan.schedule, bundle.authority)
    grants = _native_grants(declaration, schedule, {NATIVE_LAUNCH_PLAN_MEMBER: bundle.native_launch_plan})
    assert len(grants) == 36
    assert all(grants[index].command_sha256 == digest and grants[index].destination_sha256 == plan.destinations[index]
               for index, digest in commands.items())
    with pytest.raises(ValueError, match="mixed_projection:admission_case_census"):
        bind_mixed_admission(
            attempt_id="synthetic-graded-projection", projection=plan, expected_cases=cases[::-1],
            expected_schedule_sha256=digest_bytes(plan.schedule), command_digests=commands,
            candidate_source_digests=provenance,
        )
    altered = replace(plan, destinations=(digest_bytes(b"swapped native destination"), *plan.destinations[1:]))
    with pytest.raises(ValueError, match="mixed_destination:mismatch"):
        bind_mixed_admission(
            attempt_id="synthetic-graded-projection", projection=altered,
            expected_schedule_sha256=digest_bytes(plan.schedule), expected_cases=cases, command_digests=commands,
            candidate_source_digests=provenance,
        )


def prove_heldout_grade(
    ranking: Path, declaration: bytes, schedule: bytes, authority: MixedAdmission,
    destinations: tuple[str, ...], terminal: str, stream: VerifiedMixedObservationStream,
    generated_gold: bytes,
) -> None:
    assert stream.native_stdout is not None
    home = ranking.parent.parent / "generated-heldout-runtime"
    gold_root = home / "gold"
    for path in (home, gold_root):
        path.mkdir(mode=0o700)
    catalog = _generated_catalog(generated_gold)
    _prove_custodian_projection(catalog, authority.cases)
    assert tuple((task.task_id, task.generation) for task in catalog.held_out_tasks()) == authority.cases
    freeze = FreezeManifest(
        FREEZE_MANIFEST_SCHEMA_VERSION, catalog.fixture_id, catalog.catalog_digest(),
        {"source.txt": digest_bytes(b"generated source")},
        {"source.txt": {"sha256": digest_bytes(b"generation one")}},
        {"source.txt": {"sha256": digest_bytes(b"generation two")}},
        "generated", digest_bytes(b"generated policy"),
    )
    calibration, artifacts, closure, report = retained_attempt(home, freeze=freeze, catalog=catalog)
    criteria = proposal(report, freeze=freeze, catalog=catalog)
    prerequisite = receipt(criteria, freeze, catalog, artifacts, closure).to_dict()
    members = {
        "catalog.json": canonical_bytes(catalog.to_dict(), ascii_only=True),
        "freeze.json": canonical_bytes(freeze.to_dict(), ascii_only=True),
        "criteria.json": canonical_bytes(criteria, ascii_only=True),
        "prerequisite.json": canonical_bytes(prerequisite, ascii_only=True),
        "native-delivery-criterion.md": b"Generated prospective native delivery criterion.\n",
        "native-delivery-calibration.json": canonical_bytes({"generated": True}),
    }
    for name, raw in members.items():
        publish_member(gold_root, name, raw)
    rank_exit = canonical_bytes({
        "schema": RANK_EXIT_SCHEMA, "attempt_id": ranking.name,
        "admission_sha256": authority.admission_sha256, "schedule_sha256": digest_bytes(schedule),
        "rank_terminal_sha256": terminal, "exit_code": 0, "rank_role_cleanup_proven": True,
    })
    release = {
        "schema": RELEASE_SCHEMA, "attempt_id": ranking.name, "admission_sha256": authority.admission_sha256,
        "schedule_sha256": digest_bytes(schedule), "rank_terminal_sha256": terminal,
        "rank_journal_sha256": stream.journal_sha256, "native_stdout_sha256": stream.native_stdout.sha256,
        "destinations_sha256": digest_bytes(canonical_bytes(destinations)),
        "gold_sha256": digest_bytes(members["catalog.json"]), "freeze_sha256": digest_bytes(members["freeze.json"]),
        "criteria_sha256": digest_bytes(members["criteria.json"]), "rank_exit_sha256": digest_bytes(rank_exit),
        "prerequisite_sha256": digest_bytes(members["prerequisite.json"]),
        "calibration_receipt_sha256": digest_bytes(canonical_bytes(artifacts, ascii_only=True)),
        "delivery_criterion_sha256": digest_bytes(members["native-delivery-criterion.md"]),
        "delivery_calibration_sha256": digest_bytes(members["native-delivery-calibration.json"]),
    }

    def grade(root: Path, *, exit_raw: bytes = rank_exit, **overrides: str) -> Path:
        raw = canonical_bytes(release | {"grade_root_identity": root_identity(root)} | overrides)
        return grade_heldout_mixed_attempt(
            ranking, gold_root, root, raw, declaration, schedule, authority,
            rank_exit_raw=exit_raw, calibration_directory=calibration, live_candidate_digests=closure,
            expected_release_sha256=digest_bytes(raw), destinations=destinations,
        )

    before_claim = home / "before-claim"
    accepted = home / "accepted"
    criteria_refusal = home / "criteria-refusal"
    calibration_refusal = home / "calibration-refusal"
    for path in (before_claim, accepted, criteria_refusal, calibration_refusal):
        path.mkdir(mode=0o700)
    grade_read = "retrieval_evaluation_mixed_heldout_grade.read_member"
    with patch(grade_read, side_effect=AssertionError("opened grade inputs")):
        with pytest.raises(ValueError, match="mixed_heldout:rank_exit_digest"):
            grade(before_claim, exit_raw=b"changed exit")
        with pytest.raises(ValueError, match="mixed_grade:rank_evidence"):
            grade(before_claim, rank_journal_sha256=digest_bytes(b"changed journal"))
    assert not list(before_claim.iterdir())
    result_path = grade(accepted)
    result_raw = result_path.read_bytes()
    result = strict_json(result_raw)
    assert result["status"] == "completed" and result["schema"] == TERMINAL_SCHEMA
    assert result["accepted_criteria_sha256"] == release["criteria_sha256"]
    assert result["calibration_receipt_sha256"] == release["calibration_receipt_sha256"]
    assert result["native_delivery"]["delivered_frames"] == 36
    assert result["native_delivery"]["meets_limit"] is True
    assert len(result["rows"]) == 216 and all(row["grading_state"] == "correct" for row in result["rows"])
    assert b"Find the generated invoice" not in result_raw
    with patch(grade_read, wraps=read_member) as reads:
        with pytest.raises(ValueError, match="grade_root_not_empty"):
            grade(accepted)
        assert not reads.called and result_path.read_bytes() == result_raw
    with pytest.raises(ValueError, match="mixed_heldout:prerequisite_binding"):
        grade(criteria_refusal, criteria_sha256=digest_bytes(b"changed criteria anchor"))
    assert strict_json((criteria_refusal / "terminal.json").read_bytes())["status"] == "failed"
    report_path = calibration / "report.json"
    report_path.unlink()
    report_path.symlink_to(gold_root / "criteria.json")
    with pytest.raises(ValueError, match="io:member_not_regular"):
        grade(calibration_refusal)
    assert strict_json((calibration_refusal / "terminal.json").read_bytes())["status"] == "failed"

    calibration_refusal = home / "changed-calibration"
    calibration_refusal.mkdir(mode=0o700)
    report_path.unlink()
    report_path.write_bytes(b"changed retained report")
    with pytest.raises(ValueError, match="terminal .* mismatch|terminal digest mismatch"):
        grade(calibration_refusal)
    assert strict_json((calibration_refusal / "terminal.json").read_bytes())["status"] == "failed"
