"""Generated-only proof for W4 authority, one-use claims and terminal custody."""

from dataclasses import replace
import json
from typing import Any
import pytest

from retrieval_evaluation_attempts import admit_attempt
import retrieval_evaluation_context_admission as admission
from retrieval_evaluation_context_calibration_custody import verify_context_calibration
from retrieval_evaluation_context_assessment import build_verified_context_assessment
from retrieval_evaluation_context_grade_readback import ContextGradeIdentity, ContextRetentionGradeIdentity
import retrieval_evaluation_context_grade_release as grade_release
import retrieval_evaluation_context_observation as observation
from retrieval_evaluation_context_projection_manifest import context_projection_manifest
from retrieval_evaluation_context_terminal import read_verified_context_census, read_verified_context_index
from retrieval_evaluation_historical_evidence import verify_completed_attempt
from retrieval_supplement_primitives import canonical_bytes, digest_bytes

from common_lore_index_test_support.context_grade_fixture import (
    _graph, _native, _synthetic_capture,
    completed_grade_attempt as completed_grade_attempt,
    projection as projection,
    retention_projection_enabled as retention_projection_enabled,
)


def _run_grade(inputs, release, expected=None):
    completed, requests, gold_root, authority, schedule, _ = inputs
    raw = canonical_bytes(release)
    return grade_release.run_released_context_grading(
        completed, requests, gold_root, authority, schedule, raw, expected_release_sha256=expected or digest_bytes(raw),
    )


def test_w4_grade_release_checks_all_receipts_before_gold_and_reserves_once(completed_grade_attempt, monkeypatch) -> None:
    completed, requests, _, authority, schedule, release = completed_grade_attempt
    reads = []
    original_read = grade_release.read_member

    def read(root, member, **kwargs):
        assert (authority / "synthetic-attempt.reservation.json").is_file()
        reads.append(member)
        return original_read(root, member, **kwargs)

    monkeypatch.setattr(grade_release, "read_member", read)

    with pytest.raises(ValueError, match="release:digest"):
        _run_grade(completed_grade_attempt, release, expected=digest_bytes(b"foreign release"))
    for key, error in (
        ("criteria_sha256", "context_terminal:criteria"), ("admission_sha256", "context_terminal:admission"),
        ("terminal_sha256", "retained terminal digest"), ("schedule_sha256", "context_schedule:digest"),
    ):
        with pytest.raises(ValueError, match=error):
            _run_grade(completed_grade_attempt, release | {key: digest_bytes(b"foreign authority")})
    last = completed / "observations/209.json"
    good = last.read_bytes()
    last.write_bytes(b"foreign observation")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        _run_grade(completed_grade_attempt, release)
    last.write_bytes(good)
    assert reads == [] and not list(authority.iterdir())
    raw = _run_grade(completed_grade_attempt, release)
    result = json.loads(raw)
    sources = release | {"release_sha256": digest_bytes(canonical_bytes(release))}
    anchors = ContextGradeIdentity(**{key: sources[key] for key in ContextGradeIdentity.__dataclass_fields__})
    report: dict[str, Any] = build_verified_context_assessment(
        completed, requests, schedule, raw, expected_identity=anchors,
        expected_grade_sha256=digest_bytes(raw), expected_case_ids=release["case_ids"],
    )
    assert sum(arm["slots"] for arm in report["arms"].values()) == 210
    assert report["arms"]["current_graph_navigation_sqlite"]["first_ranks"] == {"1": 3}
    assert report["arms"]["native_tools_baseline"]["statuses"] == {"completed": 3, "unavailable": 27}
    assert b"synthetic-20" not in canonical_bytes(report) and b"request-only sentinel" not in canonical_bytes(report)
    assert result["status"] == "graded" and len(result["slots"]) == 210
    assert all(slot["status"] == "completed" and slot["first_rank"] == 1 for slot in result["slots"][:3])
    assert all(slot["status"] == "complete" and slot["first_rank"] == 1 for slot in result["slots"][3:6])
    assert all(slot["status"] == "partial" and slot["first_rank"] is None for slot in result["slots"][6:9])
    assert all(slot["first_rank"] is None for slot in result["slots"][9:])
    assert b"request-only sentinel" in (requests / "requests/000.json").read_bytes()
    assert all(value not in raw for value in (b'"core"', b"sample.py", b"synthetic-key", b"request-only sentinel"))
    with pytest.raises(ValueError, match="exists"):
        _run_grade(completed_grade_attempt, release)
    assert reads == [grade_release.GOLD_MEMBER]


@pytest.mark.parametrize("retention_projection_enabled", [True], indirect=True)
def test_w4_retention_release_binds_catalog_and_aggregates_applicable_outcomes(completed_grade_attempt, projection) -> None:
    completed, requests, gold, authority, schedule, release = completed_grade_attempt
    manifest = context_projection_manifest(
        schedule, attempt_id=release["attempt_id"], catalog_sha256=release["catalog_sha256"],
    )
    admission_raw = canonical_bytes(projection[0])
    def run_grade(active_release, active_manifest, supplied_admission=admission_raw):
        raw = canonical_bytes(active_release)
        return grade_release.run_released_context_grading(
            completed, requests, gold, authority, schedule, raw, expected_release_sha256=digest_bytes(raw),
            projection_manifest_raw=active_manifest, admission_raw=supplied_admission,
        )

    with pytest.raises(ValueError, match="projection_required"):
        run_grade(release, None)
    with pytest.raises(ValueError, match="projection:digest"):
        run_grade(release, manifest + b" ")
    with pytest.raises(ValueError, match="admission_digest"):
        run_grade(release, manifest, admission_raw + b" ")
    with pytest.raises(ValueError, match="projection:manifest"):
        run_grade(release | {"catalog_sha256": digest_bytes(b"other catalog")}, manifest)
    assert not list(authority.iterdir())
    grade_raw = run_grade(release, manifest)
    trusted = release | {"release_sha256": digest_bytes(canonical_bytes(release))}
    identity = ContextRetentionGradeIdentity(**{
        key: trusted[key] for key in ContextRetentionGradeIdentity.__dataclass_fields__
    })

    def assess(raw, expected_identity=identity):
        return build_verified_context_assessment(
            completed, requests, schedule, raw, expected_identity=expected_identity,
            expected_grade_sha256=digest_bytes(raw), expected_case_ids=release["case_ids"],
        )

    report = assess(grade_raw)
    assert report["schema"] == "cloe-context-assessment-evidence-v2"
    assert all(sum(pair["counts"].values()) == 30 for pair in report["paired_graph_ranks"])
    assert all(sum(pair["counts"].values()) == 10 for pair in report["paired_graph_cases"])
    assert [pair["counts"]["unavailable"] for pair in report["paired_graph_cases"]] == [9, 9, 9, 10]
    assert [pair["candidate_cases_with_partial"] for pair in report["paired_graph_cases"]] == [0, 1, 1, 0]
    assert [pair["baseline_cases_with_partial"] for pair in report["paired_graph_cases"]] == [0, 0, 1, 1]
    assert report["arms"]["compact_context_16k_sqlite"]["statuses"]["stale"] == 3
    omissions = report["arms"]["compact_context_16k_sqlite"]["omissions"]
    assert (omissions["measured_repeats"], omissions["unmeasured_repeats"]) == (3, 27)
    assert omissions["categories"] == {"ambiguous_alternative_omitted_by_budget": {"count": 3, "repeats": 3, "cases": 1}}
    assert [pair["paired_rank_repeats"] for pair in report["paired_graph_cases"]] == [3, 3, 3, 0]
    assert [pair["maximum_positions_lost"] for pair in report["paired_graph_cases"]] == [0, 0, 0, None]
    assert [pair["unverified_locator_repeats"] for pair in report["paired_graph_cases"]] == [0, 0, 0, 3]
    assert all(pair["cases_with_lost_locator"] == 0 for pair in report["paired_graph_cases"])
    for arm, ambiguity, duplicate in (
        ("current_graph_navigation_sqlite", "unavailable", "retained"),
        ("current_graph_navigation_postgres", "unavailable", "not_retained"),
        ("intent_navigation_sqlite", "retained", "retained"),
        ("intent_navigation_postgres", "not_retained", "not_retained"),
        ("compact_context_16k_sqlite", "incomplete", "not_retained"),
        ("native_tools_baseline", "unavailable", "unavailable"),
    ):
        for check, outcome in (("ambiguity", ambiguity), ("duplicate_path", duplicate)):
            counts = report["arms"][arm]["retention"][check]
            assert counts[outcome] == 3 and counts["not_applicable"] == 27
            assert sum(counts.values()) == 30
    assert b"request-only sentinel" not in grade_raw and b"synthetic-alternative" not in grade_raw
    assert b"sample.py" not in grade_raw and b"synthetic-21" not in canonical_bytes(report)
    rank_identity = ContextGradeIdentity(**{key: trusted[key] for key in ContextGradeIdentity.__dataclass_fields__})
    with pytest.raises(ValueError, match="unknown_fields"):
        assess(grade_raw, rank_identity)
    grade = json.loads(grade_raw)
    grade["slots"][0]["retention"]["ambiguity"] = "retained"
    with pytest.raises(ValueError, match="retention_status"):
        assess(canonical_bytes(grade))
    grade["slots"][0]["retention"]["ambiguity"] = "not_applicable"
    with pytest.raises(ValueError, match="retention_applicability"):
        assess(canonical_bytes(grade))
    for outcome, error in (("incomplete", "retention"), ("unavailable", "retention_status")):
        grade = json.loads(grade_raw)
        slot = next(row for row in grade["slots"] if row["status"] == "complete")
        slot["retention"]["duplicate_path"] = outcome
        with pytest.raises(ValueError, match=f"context_grade_readback:{error}$"):
            assess(canonical_bytes(grade))


@pytest.mark.parametrize("retention_projection_enabled", [True], indirect=True)
@pytest.mark.parametrize(("change", "error"), (
    ("catalog", "context_gold:catalog"),
    ("insufficient_targets", "context_retention:ambiguous_expectation"),
))
def test_w4_retention_gold_refusal_is_terminal_and_single_use(completed_grade_attempt, projection, change, error) -> None:
    completed, requests, gold, authority, schedule, release = completed_grade_attempt
    manifest = context_projection_manifest(
        schedule, attempt_id=release["attempt_id"], catalog_sha256=release["catalog_sha256"],
    )
    member = gold / grade_release.GOLD_MEMBER
    document = json.loads(member.read_bytes())
    if change == "catalog":
        document["catalog_sha256"] = digest_bytes(b"other catalog")
    else:
        document["cases"][0]["targets"].pop()
    changed = canonical_bytes(document)
    member.write_bytes(changed)
    release |= {"gold_sha256": digest_bytes(changed)}
    raw_release = canonical_bytes(release)

    def grade():
        return grade_release.run_released_context_grading(
            completed, requests, gold, authority, schedule, raw_release, expected_release_sha256=digest_bytes(raw_release),
            projection_manifest_raw=manifest, admission_raw=canonical_bytes(projection[0]),
        )

    with pytest.raises(ValueError, match=error):
        grade()
    raw_terminal = (authority / "synthetic-attempt.terminal.json").read_bytes()
    terminal = json.loads(raw_terminal)
    assert terminal["status"] == "failed" and terminal["slots"] == []
    assert terminal["catalog_sha256"] == release["catalog_sha256"]
    assert b"request-only sentinel" not in raw_terminal and b"sample.py" not in raw_terminal
    with pytest.raises(ValueError, match="exists"):
        grade()
    assert (authority / "synthetic-attempt.terminal.json").read_bytes() == raw_terminal


def _assert_failed_grade_and_replay(inputs, release, read_count) -> None:
    authority = inputs[3]
    raw = (authority / "synthetic-attempt.terminal.json").read_bytes()
    terminal = json.loads(raw)
    assert terminal["status"] == "failed" and terminal["slots"] == []
    assert all(value not in raw for value in (b'"core"', b"sample.py", b"synthetic-key", b"request-only sentinel"))
    with pytest.raises(ValueError, match="exists"):
        _run_grade(inputs, release)
    assert read_count == [grade_release.GOLD_MEMBER]


@pytest.mark.parametrize(("change", "error"), (
    ("digest", "member_digest_mismatch"), ("noncanonical", "noncanonical"),
    ("wrong_schema", "context_gold:schema"), ("missing_case", "case_count"),
    ("case_order", "case_order"), ("unknown_field", "unknown_fields"),
    ("invalid_target", "path:traversal"),
))
def test_invalid_w4_gold_leaves_a_failed_grade_terminal(completed_grade_attempt, monkeypatch, change, error) -> None:
    _, _, gold_root, _, _, release = completed_grade_attempt
    member = gold_root / grade_release.GOLD_MEMBER
    raw = member.read_bytes()
    document = json.loads(raw)
    if change == "wrong_schema":
        document["schema"] = "foreign"
    elif change == "missing_case":
        document["cases"].pop()
    elif change == "case_order":
        document["cases"].reverse()
    elif change == "unknown_field":
        document["cases"][0]["extra"] = "generated"
    elif change == "invalid_target":
        document["cases"][0]["targets"][0]["source_relative_path"] = "../escape.py"
    changed = canonical_bytes(document) + (b"\n" if change in {"digest", "noncanonical"} else b"")
    member.write_bytes(changed)
    if change != "digest":
        release = release | {"gold_sha256": digest_bytes(changed)}
    reads = []
    original_read = grade_release.read_member

    def read(root, name, **kwargs):
        reads.append(name)
        return original_read(root, name, **kwargs)

    monkeypatch.setattr(grade_release, "read_member", read)
    with pytest.raises(ValueError, match=error):
        _run_grade(completed_grade_attempt, release)
    _assert_failed_grade_and_replay(completed_grade_attempt, release, reads)


@pytest.mark.parametrize("kind", ("request", "receipt"))
def test_w4_grading_detects_substitution_after_reservation(completed_grade_attempt, monkeypatch, kind) -> None:
    directory, requests, _, authority, _, release = completed_grade_attempt
    late = requests / "requests/209.json" if kind == "request" else directory / "observations/209.json"
    original = late.read_bytes()
    reads = []
    original_read = grade_release.read_member

    def replace_late_member(root, name, **kwargs):
        assert (authority / "synthetic-attempt.reservation.json").is_file()
        late.write_bytes(b"substitution")
        reads.append(name)
        return original_read(root, name, **kwargs)

    monkeypatch.setattr(grade_release, "read_member", replace_late_member)
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        _run_grade(completed_grade_attempt, release)
    late.write_bytes(original)
    _assert_failed_grade_and_replay(completed_grade_attempt, release, reads)


def test_claimed_w4_census_and_failed_attempt_are_one_use(projection, tmp_path, monkeypatch) -> None:
    record, schedule, source, trusted, request_root, calibration_root, _ = projection
    calibration_root.rename(tmp_path / "unmounted-calibration")
    reads = []
    original_read = admission.read_member

    def read(root, relative, **kwargs):
        assert (tmp_path / "attempts" / record["attempt_id"] / "declaration.json").is_file()
        reads.append(relative)
        return original_read(root, relative, **kwargs)

    monkeypatch.setattr(admission, "read_member", read)
    monkeypatch.setattr(observation, "_observe_admitted_graph", _graph)
    monkeypatch.setattr(observation, "_observe_admitted_native", _native)
    args = (tmp_path / "attempts", request_root, canonical_bytes(record), schedule, source, trusted)
    directory = admission.run_claimed_context_attempt(*args, capture=_synthetic_capture)
    anchors = dict(expected_terminal_sha256=digest_bytes((directory / "terminal.json").read_bytes()),
                   expected_schedule_sha256=record["schedule_sha256"], expected_attempt_id=record["attempt_id"],
                   expected_case_ids=record["case_ids"])
    closed = read_verified_context_census(directory, request_root, schedule, **anchors)
    archived = verify_completed_attempt(directory, expected_terminal_sha256=anchors["expected_terminal_sha256"])
    assert archived["manifest"]["input_files"]["projection.json"] == trusted.projection_sha256
    with pytest.raises(ValueError, match="context_terminal:projection"):
        read_verified_context_index(directory, schedule, expected_projection_sha256=digest_bytes(b"foreign"), **anchors)
    assert reads == [f"requests/{i:03d}.json" for i in range(210)]
    assert len(closed) == 210 and all((directory / slot.receipt_member).is_file() for slot in closed)
    for member in (request_root / "requests/209.json", directory / "observations/209.json"):
        original = member.read_bytes()
        member.write_bytes(b"substitution")
        with pytest.raises(ValueError, match="member_digest_mismatch"):
            read_verified_context_census(directory, request_root, schedule, **anchors)
        member.write_bytes(original)
    with pytest.raises(FileExistsError):
        admission.run_claimed_context_attempt(*args, capture=_synthetic_capture)
    assert len(reads) == 210

    schedule = canonical_bytes(json.loads(schedule) | {"attempt_id": "synthetic-failure"})
    manifest = context_projection_manifest(
        schedule, attempt_id="synthetic-failure", catalog_sha256=trusted.catalog_sha256,
    )
    record.update(attempt_id="synthetic-failure", schedule_sha256=digest_bytes(schedule),
                  projection_sha256=digest_bytes(manifest))
    trusted = replace(trusted, admission_sha256=digest_bytes(canonical_bytes(record)),
                      projection_manifest_raw=manifest, projection_sha256=digest_bytes(manifest))
    args = (tmp_path / "attempts", request_root, canonical_bytes(record), schedule, source, trusted)

    def fail_after_first(request, raw, digest):
        if len(reads) == 212:
            raise KeyboardInterrupt
        return _synthetic_capture(request, raw, digest)

    with pytest.raises(KeyboardInterrupt):
        admission.run_claimed_context_attempt(*args, capture=fail_after_first)
    failed = tmp_path / "attempts" / record["attempt_id"]
    events = [json.loads(line) for line in (failed / "observations.jsonl").read_bytes().splitlines()]
    assert [event["event"] for event in events] == ["opened", "closed", "opened"]
    assert not (failed / "observations/001.json").exists()
    with pytest.raises(ValueError, match="must be completed"):
        read_verified_context_index(
            failed, schedule, expected_terminal_sha256=digest_bytes((failed / "terminal.json").read_bytes()),
            expected_schedule_sha256=record["schedule_sha256"], expected_attempt_id=record["attempt_id"],
            expected_case_ids=record["case_ids"],
        )
    with pytest.raises(FileExistsError):
        admission.run_claimed_context_attempt(*args, capture=_synthetic_capture)
    assert len(reads) == 212


def test_w4_admission_refusals_never_open_requests(projection, tmp_path, monkeypatch) -> None:
    record, schedule, source, trusted, request_root, calibration_root, _ = projection
    root = tmp_path / "attempts"
    monkeypatch.setattr(admission, "read_member", lambda *_a, **_k: pytest.fail("opened unadmitted request"))
    with pytest.raises(ValueError, match="identity mismatch"):
        verify_completed_attempt(calibration_root)
    for changed, pin_matches, error in (
        (record | {"projection_sha256": digest_bytes(b"other")}, False, "admission:digest"),
        (record | {"projection_sha256": digest_bytes(b"other")}, True, "projection_sha256"),
        (record | {"schema": "cloe-retrieval-held-out-prerequisite-v2"}, True, "protocol"),
        (record | {"case_ids": record["case_ids"][::-1]}, True, "slot_order"),
        (record | {"calibration_attempt_id": "other"}, True, "admission:calibration"),
        (record | {"calibration_terminal_sha256": digest_bytes(b"other terminal")}, True, "admission:calibration"),
        (record | {"schedule_sha256": digest_bytes(b"other")}, True, "schedule:digest"),
        (record | {"candidate_closure_digests": {"sample.py": digest_bytes(b"drift")}}, True,
         "source digest mismatch"),
    ):
        raw = canonical_bytes(changed)
        evidence = replace(trusted, admission_sha256=digest_bytes(raw)) if pin_matches else trusted
        with pytest.raises(ValueError, match=error):
            admission.run_claimed_context_attempt(root, request_root, raw, schedule, source, evidence,
                                                  capture=_synthetic_capture)
    edited = json.loads(schedule)
    edited["entries"][0]["request_sha256"] = digest_bytes(b"other request")
    new_schedule = canonical_bytes(edited)
    raw = canonical_bytes(record | {"schedule_sha256": digest_bytes(new_schedule)})
    with pytest.raises(ValueError, match="projection:manifest"):
        admission.run_claimed_context_attempt(
            root, request_root, raw, new_schedule, source, replace(trusted, admission_sha256=digest_bytes(raw)),
            capture=_synthetic_capture,
        )
    with pytest.raises(ValueError, match="projection:digest"):
        admission.run_claimed_context_attempt(
            root, request_root, canonical_bytes(record), schedule, source,
            replace(trusted, projection_manifest_raw=trusted.projection_manifest_raw + b" "), capture=_synthetic_capture,
        )
    assert not root.exists()
    foreign = admit_attempt(tmp_path / "foreign", {
        "schema_version": "cloe-context-attempt-declaration-v1", "attempt_id": record["calibration_attempt_id"],
        "split": "calibration", "candidate_closure_digests": {},
    }, {})
    foreign.append({"event": "generated"})
    foreign.finish("completed", {
        "schema_version": "cloe-retrieval-baseline-summary-v2", "split": "calibration",
        "attempt_id": record["calibration_attempt_id"], "held_out_context_v1_tasks_executed": 0,
        "held_out_mixed_v1_tasks_executed": 0,
    })
    with pytest.raises(ValueError, match="W4 calibration report"):
        verify_context_calibration(
            foreign.directory, digest_bytes((foreign.directory / "terminal.json").read_bytes()),
        )
    root.write_text("existing regular file", encoding="utf-8")
    with pytest.raises(FileExistsError):
        admission.run_claimed_context_attempt(root, request_root, canonical_bytes(record), schedule, source,
                                              trusted, capture=_synthetic_capture)
