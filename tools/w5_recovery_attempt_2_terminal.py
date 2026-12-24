"""The attempt 2 terminal ``w5r-attempt-2-terminal.json`` and the O8 checks against it (W5 recovery spec 3.4, 7.4.5).

R6 makes the terminal parseable. Its schema is ``cloe-w5-heldout-attempt-2-terminal-v1``, and it holds the outbox
observation's fields (with this schema) plus ``written_at``:

- ``grade_approval`` for a complete terminal: written at the grade-approval callback, after the owner's observer
  admission and before grade authorization is requested (ruling H6). It records counts 72/64/8, every digest, a null
  refusal and exposure ``ranks_produced_unopened``.
- ``after_teardown`` for every other status, including an attempt with no witness (reading R8).

The successor writes it once, by exclusive create. A terminal that was written stands, and is never rewritten
(ruling F7).

The O8 writer then checks the review against it:

- the review's ``observed_status`` and ``evidence_manifest_sha256`` equal the terminal's;
- a terminal with no manifest refuses O8 with ``w5_recovery_attempt_2_review_manifest_absent`` (ruling H4);
- the review's exposure is at least the terminal's;
- a kept ``inconclusive_floor`` names exactly the decision's ``floor_conditions``;
- a kept floor or complete ranking requires a non-null journal digest.

The module imports only the pure observation rules and the recovery record names, so it joins no import cycle.
"""

from collections.abc import Mapping
from typing import Any

from retrieval_supplement_primitives import check_keys
from retrieval_w5_matched_inputs import require_match
from w5_rank_terminal_observation import (
    NON_COMPLETE, OBSERVATION_FIELDS, RankTerminalObservation, observation_rules, observation_values,
)
from w5_recovery_records import EXPOSURE_STATES

ATTEMPT_2_TERMINAL_SCHEMA = "cloe-w5-heldout-attempt-2-terminal-v1"
ATTEMPT_2_TERMINAL_FIELDS = (*OBSERVATION_FIELDS, "written_at")
WRITTEN_AT = ("grade_approval", "after_teardown")
_STATUSES = NON_COMPLETE | {"ranking_complete"}


def validate_attempt_2_terminal(record: Mapping[str, Any]) -> None:
    """The closed record: the observation rules for any status, and the complete terminal's exact values."""
    check_keys(record, ATTEMPT_2_TERMINAL_FIELDS, "w5r_attempt_2_terminal")
    require_match(record["schema"] == ATTEMPT_2_TERMINAL_SCHEMA and record["written_at"] in WRITTEN_AT,
                  "w5r_attempt_2_terminal_schema")
    observation_rules(record, _STATUSES)
    complete = record["observed_status"] == "ranking_complete"
    require_match((record["written_at"] == "grade_approval") == complete, "w5r_attempt_2_terminal_written_at")
    if complete:
        require_match(
            tuple(record[key] for key in ("planned_slots", "ranked_slots", "refused_slots")) == (72, 64, 8)
            and record["journal_sha256"] is not None and record["refusal"] is None
            and not record["floor_conditions"] and not record["technical_conditions"]
            and record["measurement_sha256"] is None and record["exposure"] == "ranks_produced_unopened",
            "w5r_attempt_2_terminal_complete")


def attempt_2_terminal_record(observation: RankTerminalObservation, *, rank_observation_sha256: object,
                              written_at: str) -> dict[str, Any]:
    """The ledger record for one observation; validated before it is returned."""
    record = {"schema": ATTEMPT_2_TERMINAL_SCHEMA} | observation_values(
        observation, rank_observation_sha256=rank_observation_sha256) | {"written_at": written_at}
    validate_attempt_2_terminal(record)
    return record


def review_terminal_rules(terminal: Mapping[str, Any], review: Mapping[str, Any],
                          decision: Mapping[str, Any]) -> None:
    """Section 7.4.5, R6: O8 against the attempt 2 terminal it names (write and load)."""
    require_match(terminal["evidence_manifest_sha256"] is not None, "w5_recovery_attempt_2_review_manifest_absent")
    require_match(review["observed_status"] == terminal["observed_status"], "w5_recovery_attempt_2_review_status")
    require_match(review["evidence_manifest_sha256"] == terminal["evidence_manifest_sha256"],
                  "w5_recovery_attempt_2_review_manifest")
    require_match(EXPOSURE_STATES.index(review["exposure"]) >= EXPOSURE_STATES.index(terminal["exposure"]),
                  "w5_recovery_attempt_2_review_exposure")
    kept = review["reviewed_outcome"]
    require_match(kept != "inconclusive_floor" or terminal["floor_conditions"] == decision["floor_conditions"],
                  "w5_recovery_attempt_2_review_floor_names")
    require_match(kept not in ("inconclusive_floor", "ranking_complete") or terminal["journal_sha256"] is not None,
                  "w5_recovery_attempt_2_review_journal")
