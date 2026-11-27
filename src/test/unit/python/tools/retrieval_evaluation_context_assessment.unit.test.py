"""Verify W4 assessment measurements and their retained custody."""

from dataclasses import asdict, replace
import json

import pytest

from common_lore_index_test_support.context_grade_fixture import (
    completed_grade_attempt as completed_grade_attempt,
    projection as projection,
    retention_projection_enabled as retention_projection_enabled,
)
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_context_assessment import (
    _classify_case_pair, _graph_metrics, _measured_pair_status, _paired_outcome, _positive_omissions, _summarize, _summarize_graph_pair,
    build_verified_context_assessment, classify_graph_packet_scope,
)
from retrieval_evaluation_context_grade_readback import ContextGradeIdentity, ContextRetentionGradeIdentity
from retrieval_evaluation_context_grade_release import run_released_context_grading
from retrieval_evaluation_context_graph_execution import ContextGraphObservation
from retrieval_supplement_primitives import canonical_bytes, digest_bytes


@pytest.mark.parametrize("retention_projection_enabled", [True], indirect=True)
def test_v2_assessment_requires_the_projection_bound_to_its_catalog(completed_grade_attempt, projection, tmp_path):
    completed, requests, gold, authority, schedule, release = completed_grade_attempt
    record, _, sources, admission_evidence, *_ = projection
    admission_raw = canonical_bytes(record)

    def grade(execution, selected, output):
        raw = canonical_bytes(selected)
        return run_released_context_grading(
            execution, requests, gold, output, schedule, raw, expected_release_sha256=digest_bytes(raw),
            projection_manifest_raw=admission_evidence.projection_manifest_raw, admission_raw=admission_raw,
        )

    raw = grade(completed, release, authority)
    trusted = release | {"release_sha256": digest_bytes(canonical_bytes(release))}
    identity = ContextRetentionGradeIdentity(**{
        key: trusted[key] for key in ContextRetentionGradeIdentity.__dataclass_fields__
    })

    def assess(execution, selected, **options):
        terminal = canonical_bytes(json.loads(raw) | asdict(selected))
        return build_verified_context_assessment(
            execution, requests, schedule, terminal, expected_identity=selected,
            expected_grade_sha256=digest_bytes(terminal), expected_case_ids=release["case_ids"],
            **options,
        )

    report = assess(completed, identity)
    assert report["catalog_sha256"] == release["catalog_sha256"]
    scoped = assess(completed, identity, include_packet_scope=True)
    assert scoped.pop("schema") == "cloe-context-assessment-evidence-v3"
    assert report.pop("schema") == "cloe-context-assessment-evidence-v2"
    outcomes = scoped.pop("packet_scope_by_arm")
    assert len(outcomes) == 6
    assert all(sum(arm.values()) == 30 for arm in outcomes.values())
    assert outcomes["compact_context_16k_sqlite"]["credited_locator"] == 3
    assert outcomes["compact_context_16k_sqlite"]["stale"] == 3
    pairs = scoped.pop("paired_graph_packet_scope")
    assert len(pairs) == 4
    assert all(sum(row["repeats"] for row in pair["counts"]) == 30 for pair in pairs)
    assert scoped == report
    measured = assess(completed, identity, include_packet_scope=True, require_measured_pairs=True)
    assert measured["schema"] == "cloe-context-assessment-evidence-v4"
    assert measured["packet_scope_by_arm"] == outcomes
    assert measured["paired_graph_packet_scope"] == pairs
    measurable = {"credited_locator", "complete_empty", "complete_uncredited"}
    for ranks, paired_scopes in zip(measured["paired_graph_ranks"], pairs, strict=True):
        assert sum(ranks["counts"].values()) == 30
        assert ranks["counts"]["unavailable"] == sum(
            row["repeats"] for row in paired_scopes["counts"]
            if row["candidate"] not in measurable or row["baseline"] not in measurable
        )
    with pytest.raises(ValueError, match="measured_pairs_require_packet_scope"):
        assess(completed, identity, require_measured_pairs=True)
    aggregate = canonical_bytes({"arms": outcomes, "pairs": pairs})
    assert all(value not in aggregate for value in (b"synthetic-20", b"sample.py"))
    with pytest.raises(ValueError, match="context_terminal:projection"):
        assess(completed, replace(identity, catalog_sha256=digest_bytes(b"foreign catalog")))

    legacy = admit_attempt(
        tmp_path / "legacy", record | {"admission_sha256": identity.admission_sha256}, sources,
        input_files={"admission.json": admission_raw, "schedule.json": schedule},
    )
    legacy.append({"synthetic": True})
    legacy.finish("completed", {"status": "completed", "attempt_id": identity.attempt_id})
    legacy_digest = digest_bytes((legacy.directory / "terminal.json").read_bytes())
    with pytest.raises(ValueError, match="context_terminal:projection"):
        grade(legacy.directory, release | {"terminal_sha256": legacy_digest}, tmp_path / "legacy-grades")
    with pytest.raises(ValueError, match="context_terminal:projection"):
        assess(legacy.directory, replace(identity, terminal_sha256=legacy_digest))


@pytest.mark.parametrize(
    ("candidate", "baseline", "result"),
    [
        (("complete", 1), ("complete", 2), "better_rank"),
        (("partial", 2), ("complete", 2), "equal_rank"),
        (("complete", 3), ("complete", 2), "worse_rank"),
        (("complete", 1), ("complete", None), "candidate_only"),
        (("partial", None), ("complete", 1), "baseline_only"),
        (("partial", None), ("complete", None), "both_miss"),
        (("budget_error", None), ("complete", None), "unavailable"),
        (("complete", 1), ("stale", None), "unavailable"),
    ],
)
def test_paired_ranks_distinguish_misses_from_unavailable_comparisons(candidate, baseline, result):
    assert _paired_outcome(candidate, baseline) == result


@pytest.mark.parametrize(
    ("repeats", "result"),
    [
        (("candidate_only", "better_rank", "candidate_only"), "consistent_win"),
        (("worse_rank", "baseline_only", "worse_rank"), "consistent_loss"),
        (("equal_rank",) * 3, "consistent_tie"),
        (("both_miss",) * 3, "both_miss"),
        (("better_rank", "equal_rank", "better_rank"), "mixed"),
        (("better_rank", "worse_rank", "both_miss"), "mixed"),
        (("equal_rank", "unavailable", "better_rank"), "unavailable"),
    ],
)
def test_repeat_outcomes_are_counted_once_per_case(repeats, result):
    assert _classify_case_pair(repeats) == result


def test_rank_safety_preserves_worst_loss_and_separates_missing_from_unavailable():
    pairs: dict[tuple[str, int], dict[str, tuple[str, int | None]]] = {
        ("a", 1): {"candidate": ("complete", 4), "baseline": ("complete", 2)},
        ("a", 2): {"candidate": ("complete", 1), "baseline": ("complete", 3)},
        ("a", 3): {"candidate": ("partial", None), "baseline": ("complete", 1)},
        ("b", 1): {"candidate": ("unavailable", None), "baseline": ("complete", 1)},
        ("b", 2): {"candidate": ("complete", 1), "baseline": ("complete", 1)},
        ("b", 3): {"candidate": ("complete", None), "baseline": ("complete", None)},
    }
    repeats, cases = _summarize_graph_pair(pairs, "candidate", "baseline")
    assert repeats["counts"] == {
        "better_rank": 1, "equal_rank": 1, "worse_rank": 1, "candidate_only": 0,
        "baseline_only": 1, "both_miss": 1, "unavailable": 1,
    }
    assert cases["counts"] == {
        "consistent_win": 0, "consistent_loss": 0, "consistent_tie": 0, "both_miss": 0, "unavailable": 1, "mixed": 1,
    }
    assert cases["maximum_positions_lost"] == 2
    assert cases["paired_rank_repeats"] == 3
    assert cases["cases_with_lost_locator"] == 1
    assert cases["unverified_locator_repeats"] == 1
    assert cases["candidate_cases_with_partial"] == 1
    assert cases["baseline_cases_with_partial"] == 0


@pytest.mark.parametrize(("rank", "expected"), [(None, None), (1, 0)])
def test_maximum_rank_loss_distinguishes_unmeasured_from_zero(rank, expected):
    _, cases = _summarize_graph_pair(
        {("a", 1): {"candidate": ("complete", rank), "baseline": ("complete", rank)}}, "candidate", "baseline",
    )
    assert cases["maximum_positions_lost"] == expected
    assert cases["paired_rank_repeats"] == int(rank is not None)


@pytest.mark.parametrize("value", [{"private_marker": 1}, {"output_budget": True}, {"output_budget": -1}])
def test_omission_evidence_rejects_unrecognized_categories_and_malformed_counts(value):
    with pytest.raises(ValueError, match="invalid_omissions"):
        _positive_omissions(value)


def test_omission_evidence_preserves_unmeasured_and_measured_zero():
    assert _positive_omissions(None) is None
    assert _positive_omissions({"output_budget": 0}) == {}
    assert _positive_omissions({"output_budget": 0, "location_limit": 3}) == {"location_limit": 3}


@pytest.mark.parametrize(("backend", "limit"), [("sqlite", 36), ("postgresql", 12)])
def test_graph_measurements_enforce_backend_statement_limits(backend, limit):
    packet = {
        "scope": {"backend": backend}, "work_ledger": {"sql_statements_executed": limit},
        "freshness": {"state": "not_requested", "files_checked": 0, "bytes_read": 0},
    }
    assert _graph_metrics(ContextGraphObservation(packet, 512, 0)) == {
        "graph_packet_bytes": 512, "sql_statements": limit, "freshness_files_checked": 0, "freshness_bytes_read": 0,
    }
    packet["work_ledger"]["sql_statements_executed"] += 1
    with pytest.raises(ValueError, match="context_assessment:sql_limit"):
        _graph_metrics(ContextGraphObservation(packet, 512, 0))


@pytest.mark.parametrize(
    ("field", "block", "error"),
    [
        ("work_ledger", {"sql_statements_executed": True}, "invalid_metric:sql_statements_executed"),
        ("freshness", {"files_checked": -1}, "invalid_metric:files_checked"),
        ("freshness", {"state": "not_requested", "bytes_read": 1}, "freshness_disabled"),
        ("freshness", {"state": "checked"}, "freshness_disabled"),
    ],
)
def test_graph_measurements_reject_malformed_values_and_unrequested_source_reads(field, block, error):
    packet = {"scope": {"backend": "sqlite"}, field: block}
    with pytest.raises(ValueError, match=f"context_assessment:{error}"):
        _graph_metrics(ContextGraphObservation(packet, 512, 0))


def test_graph_budget_refusal_and_unmeasured_values_preserve_accounting():
    assert _graph_metrics(ContextGraphObservation({"status": "budget_error"}, 210, 0)) == {
        "graph_packet_bytes": 210, "sql_statements": None, "freshness_files_checked": None,
        "freshness_bytes_read": None,
    }
    assert _summarize([None, 0, 4]) == {"measured": 2, "unmeasured": 1, "minimum": 0, "maximum": 4}
    assert _summarize([None]) == {"measured": 0, "unmeasured": 1, "minimum": None, "maximum": None}


@pytest.mark.parametrize(("change", "expected"), [
    ({}, "complete_empty"),
    ({"status": "partial"}, "partial_uncredited"),
    ({"status": "partial", "omission_counts": {"candidate_scan_incomplete": 1}}, "scan_incomplete"),
    ({"status": "partial", "omission_counts": {"candidate_scan_incomplete": 0}}, "partial_uncredited"),
    ({"status": "stale"}, "stale"),
    ({"status": "budget_error"}, "budget_error"),
    ({"scope": {"scope_complete": False}}, "complete_scope_unverified"),
    ({"request": {"offset": 1}}, "complete_scope_unverified"),
    ({"request": {"offset": False}}, "complete_scope_unverified"),
    ({"omission_counts": None}, "complete_scope_unverified"),
    ({"omission_counts": {"output_budget": 1}}, "complete_scope_unverified"),
    ({"absence_basis": "stored_metadata_fields_in_selected_scope"}, "complete_scope_unverified"),
    ({"absence_basis": None}, "complete_scope_unverified"),
    ({"publication": None}, "complete_scope_unverified"),
    ({"publication": {"accepted_run_id": False}}, "complete_scope_unverified"),
    ({"publication": {"accepted_run_id": 0}}, "complete_scope_unverified"),
    ({"items": [{"canonical_key": "different"}]}, "complete_uncredited"),
])
def test_packet_scope_distinguishes_verified_empty_from_uncredited_evidence(change, expected):
    packet = {
        "status": "complete", "effective_mode": "exact_identity",
        "scope": {"scope_complete": True, "selected_binding_count": 1, "path_prefix_count": 0},
        "request": {"offset": 0}, "publication": {"accepted_run_id": 1},
        "items": [], "neighbors": [], "relations": [], "omission_counts": {},
        "absence_basis": "stored_direct_locatable_metadata_fields_in_selected_scope",
    }
    assert classify_graph_packet_scope(packet | change, None) == expected



def test_packet_scope_refuses_unrecognized_status():
    with pytest.raises(ValueError, match="context_assessment:packet_status"):
        classify_graph_packet_scope({"status": "unrecognized"}, None)



def test_packet_scope_requires_retention_identity_before_reading_attempt(tmp_path):
    digest = digest_bytes(b"synthetic anchor")
    identity = ContextGradeIdentity(
        attempt_id="synthetic", release_sha256=digest, admission_sha256=digest, terminal_sha256=digest,
        schedule_sha256=digest, criteria_sha256=digest, gold_sha256=digest,
    )
    with pytest.raises(ValueError, match="packet_scope_requires_retention"):
        build_verified_context_assessment(
            tmp_path / "absent-attempt", tmp_path / "absent-requests", b"", b"",
            expected_identity=identity, expected_grade_sha256=digest,
            expected_case_ids=(), include_packet_scope=True,
        )


@pytest.mark.parametrize("partial_scope", ("scan_incomplete", "partial_uncredited"))
def test_measured_pair_does_not_credit_absence_in_an_incomplete_packet(partial_scope):
    partial = (_measured_pair_status("partial", partial_scope), None)
    assert _paired_outcome(partial, ("complete", 1)) == "unavailable"
    assert _paired_outcome(("complete", None), partial) == "unavailable"
    assert _paired_outcome((_measured_pair_status("partial", "credited_locator"), 1), ("complete", 2)) == "better_rank"
    assert _paired_outcome((_measured_pair_status("complete", "complete_empty"), None), ("complete", None)) == "both_miss"
