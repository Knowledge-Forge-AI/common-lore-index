"""W2-RERUN-3 cell exclusions: the owners overlay, the cumulative writer, stickiness, ``no_progress``, the iteration
cap and the reader's shape refusals (ADR 0241 decision 2; W2 rerun spec, "Cell exclusions v1").

Commitments are generated hex strings and source records are generated; nothing here is custody data.
"""

from __future__ import annotations

import json
from typing import Any, cast

import pytest

from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha
from common_lore_index_test_support.w2_selection_world import source
import retrieval_evaluation_w2_cell_feasibility as feasibility
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS, EXCLUSIONS_SCHEMA, parse_exclusions

A, B, C, D = ("a" * 64, "b" * 64, "c" * 64, "d" * 64)
SHAPE = "w2_cell_exclusions:shape"


def _doc(excluded: list[tuple[str, str, int]], incompatible: list[tuple[list[str], str, int]], iterations: int,
         previous: str | None = None, **extra: Any) -> bytes:
    return canon({"schema": EXCLUSIONS_SCHEMA, "iterations": iterations,
                  "previous_sha256": previous if previous is not None or iterations == 0 else sha(b"generated"),
                  "excluded": [{"commitment": name, "reason": reason, "iteration": number}
                               for name, reason, number in excluded],
                  "incompatible": [{"members": members, "reason": reason, "iteration": number}
                                   for members, reason, number in incompatible], **extra})


def test_owners_follow_the_projection_overlay() -> None:
    rows = {
        A: {"source_records": [source("companion", "fixture/shared.txt", 1, "eligible", "a\n"),
                               source("companion", "fixture/carried.txt", 1, "eligible", "c\n"),
                               source("core", "fixture/same.txt", 1, "eligible", "same\n")]},
        B: {"source_records": [source("companion", "fixture/shared.txt", 2, "distractor", "b\n"),
                               source("core", "fixture/same.txt", 1, "eligible", "same\n")]},
    }
    owners = feasibility.owners(rows, [A, B])
    assert owners[1, "companion", "fixture/shared.txt"] == {A}
    assert owners[2, "companion", "fixture/shared.txt"] == {B}  # A's generation-1 record is shadowed
    assert owners[2, "companion", "fixture/carried.txt"] == {A}  # carried into generation 2
    assert owners[1, "core", "fixture/same.txt"] == owners[2, "core", "fixture/same.txt"] == {A, B}
    refused("w2_projection:candidate_order", lambda: feasibility.owners({A: {"source_records": None}}, [A]))


def test_the_writer_is_cumulative_and_chains_to_the_consumed_digest() -> None:
    first = feasibility.next_exclusions(EMPTY_EXCLUSIONS, {(B, "pinned_mismatch"), (A, "gold_reachability")},
                                        {((A, C), "native_surface")}, 1)
    document = json.loads(first)
    assert first == canon(document)
    assert document == {"schema": EXCLUSIONS_SCHEMA, "previous_sha256": sha(EMPTY_EXCLUSIONS), "iterations": 1,
                        "excluded": [{"commitment": A, "reason": "gold_reachability", "iteration": 1},
                                     {"commitment": B, "reason": "pinned_mismatch", "iteration": 1}],
                        "incompatible": [{"members": [A, C], "reason": "native_surface", "iteration": 1}]}
    second = feasibility.next_exclusions(first, {(A, "gold_reachability"), (D, "not_completed")},
                                         {((A, C), "native_surface"), ((B, C, D), "unattributed")}, 2)
    parsed = parse_exclusions(second)
    assert parsed.previous_sha256 == sha(first) and parsed.iterations == 2
    assert parsed.excluded == ((A, "gold_reachability", 1), (B, "pinned_mismatch", 1), (D, "not_completed", 2))
    assert parsed.incompatible == (((A, C), "native_surface", 1), ((B, C, D), "unattributed", 2))
    feasibility.require_sticky(first, second)
    refused("w2_cell_exclusions:no_progress",
            lambda: feasibility.next_exclusions(first, {(A, "gold_reachability")}, {((A, C), "native_surface")}, 2))
    refused("w2_cell_exclusions:no_progress", lambda: feasibility.next_exclusions(EMPTY_EXCLUSIONS, set(), set(), 1))
    refused("w2_cell_feasibility:iteration",
            lambda: feasibility.next_exclusions(first, {(D, "not_completed")}, set(), 3))
    refused(SHAPE, lambda: feasibility.next_exclusions(EMPTY_EXCLUSIONS, set(), {((A,), "unattributed")}, 1))


def test_a_document_that_drops_alters_or_misses_a_chain_is_not_sticky() -> None:
    first = _doc([(A, "pinned_mismatch", 1)], [([B, C], "unattributed", 1)], 1, sha(EMPTY_EXCLUSIONS))
    feasibility.require_sticky(EMPTY_EXCLUSIONS, first)
    good = _doc([(A, "pinned_mismatch", 1), (D, "not_completed", 2)], [([B, C], "unattributed", 1)], 2, sha(first))
    feasibility.require_sticky(first, good)
    for bad in (
        _doc([(D, "not_completed", 2), (D, "pinned_mismatch", 1)], [([B, C], "unattributed", 1)], 2, sha(first)),
        _doc([(A, "pinned_mismatch", 1), (D, "not_completed", 2)], [], 2, sha(first)),
        _doc([(A, "not_completed", 1), (D, "not_completed", 2)], [([B, C], "unattributed", 1)], 2, sha(first)),
        _doc([(A, "pinned_mismatch", 1), (D, "not_completed", 2)], [([B, C], "unattributed", 1)], 2,
             sha(b"generated other")),
        _doc([(A, "pinned_mismatch", 1), (D, "not_completed", 2), (D, "unplanned_floor_hit", 3)],
             [([B, C], "unattributed", 1)], 3, sha(first)),
    ):
        refused("w2_cell_exclusions:not_sticky", lambda bad=bad: feasibility.require_sticky(first, bad))


def test_the_iteration_follows_the_consumed_document_and_stops_at_four() -> None:
    empty = parse_exclusions(EMPTY_EXCLUSIONS)
    assert feasibility.check_iteration(empty, 1) == 1
    for iteration in (0, 2, 5, True, "1", None):
        refused("w2_cell_feasibility:iteration", lambda iteration=iteration: feasibility.check_iteration(
            empty, cast(Any, iteration)))
    fourth = parse_exclusions(_doc([(name, "pinned_mismatch", number) for number, name in enumerate((A, B, C, D), 1)],
                                   [], 4))
    assert fourth.iterations == 4
    refused("w2_cell_feasibility:iteration", lambda: feasibility.check_iteration(fourth, 5))
    refused("w2_cell_feasibility:iteration", lambda: feasibility.check_iteration(fourth, 4))


@pytest.mark.parametrize("raw", [
    b"not json",
    b"[]",
    EMPTY_EXCLUSIONS.replace(b'"excluded":[]', b'"excluded": []'),
    _doc([], [], 0, extra="generated"),
    _doc([], [], 0, previous=sha(b"generated")),
    _doc([(A, "pinned_mismatch", 1)], [], 1, previous="generated"),
    _doc([(A, "pinned_mismatch", 1)], [], 5),
    _doc([(A, "generated_reason", 1)], [], 1),
    _doc([(A, "pinned_mismatch", 2)], [], 1),
    _doc([(A, "pinned_mismatch", 0)], [], 1),
    _doc([(A, "pinned_mismatch", 1)], [], 2),
    _doc([(B, "pinned_mismatch", 1), (A, "pinned_mismatch", 1)], [], 1),
    _doc([(A, "pinned_mismatch", 1), (A, "pinned_mismatch", 1)], [], 1),
    _doc([("", "pinned_mismatch", 1)], [], 1),
    _doc([], [([A], "unattributed", 1)], 1),
    _doc([], [([B, A], "unattributed", 1)], 1),
    _doc([], [([A, A], "unattributed", 1)], 1),
    _doc([], [([A, B, C], "native_surface", 1)], 1),
    _doc([], [([A, B], "generated_reason", 1)], 1),
    _doc([], [([A, B], "unattributed", 1), ([A, B], "unattributed", 1)], 1),
    _doc([], [([A, C], "unattributed", 1), ([A, B], "unattributed", 1)], 1),
    canon({"schema": EXCLUSIONS_SCHEMA, "iterations": 1, "previous_sha256": sha(b"generated"),
           "excluded": [{"commitment": A, "reason": "pinned_mismatch", "iteration": 1, "generated": 1}],
           "incompatible": []}),
    canon({"schema": "generated-schema", "iterations": 0, "previous_sha256": None, "excluded": [],
           "incompatible": []}),
])
def test_malformed_exclusions_are_refused_as_shape(raw: bytes) -> None:
    refused(SHAPE, lambda: parse_exclusions(raw))
    refused("w2_selection:exclusions", lambda: parse_exclusions(raw, "w2_selection:exclusions"))
    refused(SHAPE, lambda: parse_exclusions(cast(Any, raw.decode("utf-8", "replace"))))


def test_well_formed_exclusions_parse_with_both_reasons_and_member_counts() -> None:
    raw = _doc([(A, "gold_reachability", 1), (A, "pinned_mismatch", 1), (B, "not_completed", 2)],
               [([A, B], "native_surface", 1), ([A, B], "unattributed", 2), ([B, C, D], "unattributed", 2)], 2)
    parsed = parse_exclusions(raw)
    assert parsed.sha256 == sha(raw) and parsed.excluded_commitments() == {A, B}
    assert parsed.incompatible_sets() == (frozenset({A, B}), frozenset({A, B}), frozenset({B, C, D}))
