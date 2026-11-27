"""Test applicability and exact context retention using generated locators."""

from dataclasses import asdict, replace

import pytest

from retrieval_evaluation_context_catalog import ContextGoldTarget
from retrieval_evaluation_context_retention import grade_context_retention
from retrieval_evaluation_context_retention_outcome import RetentionOutcome
from retrieval_supplement_primitives import canonical_bytes

_LEFT = ContextGoldTarget("canonical-left", "binding-left", "same/path.md", 3)
_RIGHT = ContextGoldTarget("canonical-right", "binding-right", "same/path.md", 3)
_TARGETS = (_LEFT, _RIGHT)
_OMISSION = "ambiguous_alternative_omitted_by_budget"


def _item(target, rank, *, affinity=1):
    return {
        "canonical_key": target.canonical_key,
        "rank": rank,
        "rank_tiers": {"exactness_tier": 1, "affinity_tier": affinity, "match_class_tier": 1},
        "locations": [{
            "source_binding_id": target.source_binding_id, "source_relative_path": target.source_relative_path,
        }],
    }


def _packet(items, *, tied=2, omitted=0):
    return {
        "status": "partial" if omitted else "complete",
        "items": items, "neighbors": [],
        "ordering": {"ambiguity": {"status": "ambiguous", "tied_top_count": tied}},
        "omission_counts": {_OMISSION: omitted},
    }


def test_retention_checks_expected_locations_and_exports_only_outcomes():
    output = grade_context_retention(
        _packet([_item(_LEFT, 1), _item(_RIGHT, 2)]), ambiguity_targets=_TARGETS, duplicate_path_targets=_TARGETS,
    )
    assert canonical_bytes(asdict(output)) == b'{"ambiguity":"retained","duplicate_path":"retained"}'


def test_an_unrelated_top_tie_cannot_credit_a_lower_expected_alternative():
    unrelated = replace(_RIGHT, canonical_key="third")
    packet = _packet([_item(_LEFT, 1), _item(unrelated, 2), _item(_RIGHT, 3, affinity=2)])
    graded = grade_context_retention(packet, ambiguity_targets=_TARGETS, duplicate_path_targets=_TARGETS)
    assert graded.ambiguity == RetentionOutcome.NOT_RETAINED
    assert graded.duplicate_path == RetentionOutcome.RETAINED


@pytest.mark.parametrize("items", [[], [_item(_LEFT, 1)]])
def test_disclosed_omissions_are_incomplete(items):
    packet = _packet(items, omitted=2 - len(items))
    evidence = grade_context_retention(packet, ambiguity_targets=_TARGETS)
    assert evidence.ambiguity == RetentionOutcome.INCOMPLETE
    assert evidence.duplicate_path == RetentionOutcome.NOT_APPLICABLE


@pytest.mark.parametrize("items", [
    [],
    [_item(_LEFT, 1), _item(_RIGHT, 2, affinity=2)],
    [_item(_LEFT, 1), _item(replace(_RIGHT, source_relative_path="other/path"), 2)],
])
def test_omission_count_cannot_explain_visible_or_insufficient_alternatives(items):
    evidence = grade_context_retention(_packet(items, omitted=1), ambiguity_targets=_TARGETS)
    assert evidence.ambiguity == RetentionOutcome.NOT_RETAINED


def test_unranked_baseline_reports_ambiguity_unavailable():
    packet = _packet([_item(_LEFT, 1), _item(_RIGHT, 2)])
    packet["requested_mode"] = "current_literal_enumeration"
    evidence = grade_context_retention(packet, ambiguity_targets=_TARGETS, duplicate_path_targets=_TARGETS)
    assert evidence.ambiguity == RetentionOutcome.UNAVAILABLE
    assert evidence.duplicate_path == RetentionOutcome.RETAINED


@pytest.mark.parametrize(
    "alternate",
    [replace(_RIGHT, source_binding_id=_LEFT.source_binding_id), replace(_RIGHT, source_relative_path="other/path.md")],
)
def test_collapsed_or_unrelated_locations_do_not_count(alternate):
    packet = _packet([_item(_LEFT, 1), _item(alternate, 2)])
    evidence = grade_context_retention(packet, ambiguity_targets=_TARGETS, duplicate_path_targets=_TARGETS)
    assert evidence.ambiguity == evidence.duplicate_path == RetentionOutcome.NOT_RETAINED


def test_impossible_disclosure_does_not_credit_retention():
    packet = _packet([_item(_LEFT, 1), _item(_RIGHT, 2)], tied=True)
    evidence = grade_context_retention(packet, ambiguity_targets=_TARGETS)
    assert evidence.ambiguity == RetentionOutcome.UNAVAILABLE


@pytest.mark.parametrize("status", ["budget_error", "stale", "unavailable"])
def test_unusable_packet_is_unavailable_only_for_applicable_checks(status):
    evidence = grade_context_retention({"status": status}, duplicate_path_targets=_TARGETS)
    assert evidence.ambiguity == RetentionOutcome.NOT_APPLICABLE
    assert evidence.duplicate_path == RetentionOutcome.UNAVAILABLE


@pytest.mark.parametrize(
    ("arguments", "error"),
    [
        ({"ambiguity_targets": (_LEFT, _LEFT)}, "ambiguous_expectation"),
        ({"duplicate_path_targets": (_LEFT, replace(_RIGHT, source_binding_id="binding-left"))},
         "duplicate_path_expectation"),
        ({"duplicate_path_targets": (_LEFT, replace(_RIGHT, source_relative_path="other/path"))},
         "duplicate_path_expectation"),
    ],
)
def test_invalid_expectations_refuse_grading(arguments, error):
    with pytest.raises(ValueError, match=f"context_retention:{error}"):
        grade_context_retention({"status": "budget_error"}, **arguments)
