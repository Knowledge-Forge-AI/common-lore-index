"""The closed rank-terminal observation record and its joint rules (W5 recovery spec 3.4 and Appendix H; R6 rulings).

Ruling H2 adds ``refusal`` to observation v1 in place; ruling H3 makes the plan, manifest and rank-observation digests
nullable under the joint rules J1-J7. The record builder and parser moved here from ``w5_rank_floor_journal``, which
re-exports them. Generated values only.
"""

from dataclasses import replace
import json
from typing import Any, cast

import pytest

from retrieval_body_study_journal_io import JournalRefusal
from retrieval_supplement_primitives import canonical_bytes
import w5_native_rank_exit_witness as witness
import w5_rank_floor_journal as journal
from w5_rank_terminal_observation import (
    CONDITION, NON_COMPLETE, OBSERVATION_FIELDS, UNCLASSIFIED, RankTerminalObservation, observation_rules,
    parse_rank_terminal_observation, rank_terminal_observation_record, refusal_code,
)

RANK = "sha256:" + "6" * 64


def _observation(**changes) -> RankTerminalObservation:
    base = RankTerminalObservation("technical_failure", None, "1" * 64, "2" * 64, "3" * 64, "4" * 64, 72, 0, 0, (),
                                   ("T4_zero_token_record",), "5" * 64, "none")
    return replace(base, **changes)


UNWITNESSED = {"terminal_sha256": None, "planned_slots": None, "ranked_slots": None, "refused_slots": None,
               "technical_conditions": (), "measurement_sha256": None, "exposure": "ranks_produced_unopened",
               "refusal": "w5_rank_terminal_copy_absent"}
FLOOR = {"observed_status": "inconclusive_floor", "floor_conditions": ("F5_multi_entry_file",),
         "technical_conditions": ()}
EMPTY = UNWITNESSED | {"journal_sha256": None, "evidence_manifest_sha256": None}
UNAPPROVED = EMPTY | {"plan_sha256": None, "exposure": "none", "refusal": "w5_heldout_evidence_guest_overlap"}


def _raw(observation: RankTerminalObservation | None = None, rank: str | None = RANK, **changes) -> bytes:
    record = rank_terminal_observation_record(observation or _observation(), rank_observation_sha256=rank)
    return canonical_bytes(record | changes)


def _listed(changes: dict) -> dict:
    return {key: list(value) if type(value) is tuple else value for key, value in changes.items()}


@pytest.mark.parametrize("observation,rank", [
    (_observation(), RANK), (_observation(**UNWITNESSED), RANK),
    (_observation(**UNWITNESSED | {"journal_sha256": None, "exposure": "none"}), RANK),
    (_observation(**FLOOR), RANK), (_observation(ranked_slots=40, refused_slots=8, exposure="ranks_produced_unopened"), RANK),
    (_observation(observed_status="cleanup_unverified", refusal="w5_rank_terminal_copied"), RANK),
    (_observation(observed_status="inadmissible"), RANK), (_observation(**EMPTY), RANK),
    (_observation(**UNAPPROVED), RANK), (_observation(**UNAPPROVED), None),
    (_observation(**UNWITNESSED | {"terminal_sha256": "2" * 64, "refusal": "w5_rank_terminal_commitment"}), RANK),
], ids=("technical", "journal-unwitnessed", "chain-unwitnessed", "floor", "partly-ranked", "copied-cleanup",
        "inadmissible", "empty-copies", "before-rank-approval", "before-rank-observation", "refused-witness"))
def test_the_record_holds_exactly_the_section_3_4_fields(observation, rank):
    record = rank_terminal_observation_record(observation, rank_observation_sha256=rank)
    raw = canonical_bytes(record)
    assert tuple(sorted(record)) == tuple(sorted(OBSERVATION_FIELDS)) and len(OBSERVATION_FIELDS) == 15
    assert parse_rank_terminal_observation(raw) == record
    assert record["rank_observation_sha256"] == (None if rank is None else "6" * 64)
    assert b"/" not in raw and len(raw) < 2048


@pytest.mark.parametrize("raw", [
    _raw(extra=1), canonical_bytes({k: v for k, v in json.loads(_raw()).items() if k != "refusal"}),
    _raw() + b"\n", _raw().replace(b'":', b'": ', 1), _raw(plan_sha256="A" * 64), _raw(terminal_sha256="sha256:" + "2" * 64),
    _raw(schema="cloe-w5-heldout-rank-terminal-observation-v2"), _raw(observed_status="ranking_complete"),
    _raw(ranked_slots=None), _raw(planned_slots=71), _raw(ranked_slots=70, refused_slots=8), _raw(refused_slots=-1),
    _raw(ranked_slots=True), _raw(ranked_slots=1), _raw(terminal_sha256=None), _raw(exposure="ranks_opened"),
    _raw(exposure="scores_exposed"), _raw(technical_conditions=["T9_reachability_disagreement", "T4_zero_token_record"]),
    _raw(technical_conditions=["T4_zero_token_record"] * 2), _raw(floor_conditions=["../F5"]),
    # Ruling H2: a refusal is null or a bounded w5_ code.
    _raw(refusal="matched_input:w5_rank_terminal_copied"), _raw(refusal="w5_" + "a" * 61), _raw(refusal=""),
    _raw(refusal=7), _raw(refusal="w5_Rank"),
    # J1: no rank observation, no plan. J2: no plan, nothing copied or counted, exposure none.
    _raw(rank_observation_sha256=None), _raw(_observation(**UNAPPROVED), exposure="ranks_produced_unopened"),
    _raw(_observation(**UNAPPROVED), evidence_manifest_sha256="3" * 64),
    # J3: no manifest, no copied member or count; after rank approval the exposure is raised.
    _raw(_observation(**EMPTY), journal_sha256="4" * 64), _raw(_observation(**EMPTY), exposure="none"),
    _raw(_observation(**EMPTY), terminal_sha256="2" * 64),
    # J4 and J5 (reading R8).
    _raw(**_listed(UNWITNESSED | {"observed_status": "inconclusive_floor"})),
    _raw(**_listed(UNWITNESSED | {"technical_conditions": ("T4_zero_token_record",)})),
    _raw(**_listed(UNWITNESSED | {"measurement_sha256": "5" * 64})),
    _raw(**_listed(UNWITNESSED | {"exposure": "none"})), _raw(**_listed(UNWITNESSED | {"refusal": None})),
    # J6: a kept floor is fully witnessed, nothing ranked, no refusal.
    _raw(**_listed(FLOOR | {"technical_conditions": ("T4_zero_token_record",)})),
    _raw(**_listed(FLOOR | {"floor_conditions": ()})), _raw(**_listed(FLOOR | {"journal_sha256": None})),
    _raw(**_listed(FLOOR | {"exposure": "ranks_produced_unopened"})), _raw(**_listed(FLOOR | {"refused_slots": 8})),
    _raw(**_listed(FLOOR | {"refusal": "w5_rank_terminal_copied"})),
    b"{" + b" " * (16 * 1024) + b"}", "not bytes",
])
def test_the_parser_refuses_every_record_outside_its_rules(raw):
    with pytest.raises(ValueError):
        parse_rank_terminal_observation(raw)


def test_the_record_builder_refuses_an_invalid_observation():
    for observation, rank in ((_observation(observed_status="ranking_complete"), RANK), (_observation(), "sha256:short"),
                              (object(), RANK), (_observation(**UNWITNESSED | {"refusal": None}), RANK)):
        with pytest.raises(ValueError, match="w5_rank_terminal_observation"):
            rank_terminal_observation_record(cast(Any, observation), rank_observation_sha256=rank)


@pytest.mark.parametrize("error,code", [
    (ValueError("matched_input:w5_rank_terminal_commitment"), "w5_rank_terminal_commitment"),
    (ValueError("w5_rank_floor_event_census"), "w5_rank_floor_event_census"),
    (OSError(2, "No such file or directory"), UNCLASSIFIED), (JournalRefusal("journal torn"), UNCLASSIFIED),
    (ValueError("Expecting value: line 1 column 1"), UNCLASSIFIED), (KeyError("report"), UNCLASSIFIED),
    (ValueError("w5_" + "a" * 61), UNCLASSIFIED), (ValueError("w5_rank/../path"), UNCLASSIFIED),
])
def test_a_refusal_code_is_the_errors_code_or_the_unclassified_fallback(error, code):
    """Ruling H2 and plan-review finding F4: text that is not a bounded ``w5_`` code never enters the record."""
    assert refusal_code(error) == code


def test_the_vocabulary_is_the_witnesses_and_the_floor_module_re_exports_the_record():
    assert NON_COMPLETE == witness.NON_COMPLETE and CONDITION.pattern == witness._CONDITION.pattern
    for name in ("OBSERVATION_FIELDS", "RankTerminalObservation", "parse_rank_terminal_observation",
                 "rank_terminal_observation_record"):
        assert getattr(journal, name) is globals()[name]
    with pytest.raises(ValueError, match="w5_rank_terminal_observation"):
        observation_rules(json.loads(_raw()), frozenset({"inadmissible"}))
