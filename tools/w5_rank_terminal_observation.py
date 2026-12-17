"""The host's observed rank terminal and its closed, digests-only outbox record (W5 recovery spec section 3.4).

W5REC-R4a defined the record; the R6 rulings (spec Appendix H) amend it in place, at schema v1, because no sealed run
wrote it. The changes are:

- H2: a ``refusal`` field, either null or a code matching ``w5_[a-z0-9_]{1,60}``. An error whose text yields no
  such code records ``w5_rank_refusal_unclassified``.
- H3: ``rank_observation_sha256``, ``plan_sha256`` and ``evidence_manifest_sha256`` become nullable, under the joint
  rules J1-J7 of ``observation_rules``. An attempt is a spent slot. A failure after the spend but before rank
  approval therefore still gets an observation, with null digests.

This module is pure validation: it performs no I/O and imports none of the witness, custody or recovery modules.
Its status and condition vocabularies equal the witness's; a unit test asserts that equality. The R6 attempt 2
terminal (``w5_recovery_attempt_2_terminal``) reuses ``observation_rules`` for the same fields.
"""

from collections.abc import Mapping
from dataclasses import dataclass
import re
from typing import Any

from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import require_match

RANK_TERMINAL_CODE = "w5_heldout_operational_rank_terminal"
RANK_TERMINAL_OBSERVATION = "rank-terminal-observation.json"
OBSERVATION_SCHEMA = "cloe-w5-heldout-rank-terminal-observation-v1"
OBSERVATION_FIELDS = ("schema", "rank_observation_sha256", "plan_sha256", "terminal_sha256", "evidence_manifest_sha256",
                      "journal_sha256", "observed_status", "refusal", "planned_slots", "ranked_slots",
                      "refused_slots", "floor_conditions", "technical_conditions", "measurement_sha256", "exposure")
NON_COMPLETE = frozenset({"inconclusive_floor", "technical_failure", "inadmissible", "cleanup_unverified"})
EXPOSURES = ("none", "ranks_produced_unopened")
UNCLASSIFIED = "w5_rank_refusal_unclassified"
COPIED = "w5_rank_terminal_copied"
COMPLETE_UNWITNESSED = "w5_rank_terminal_complete_unwitnessed"
CONDITION = re.compile(r"[FT][0-9]{1,2}_[a-z0-9_]{1,64}\Z")
REFUSAL = re.compile(r"w5_[a-z0-9_]{1,60}\Z")
_OBSERVATION_LIMIT = 16 * 1024
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_COUNTS = ("planned_slots", "ranked_slots", "refused_slots")


@dataclass(frozen=True, slots=True)
class RankTerminalObservation:
    """The host's observed terminal: what the outbox record and the attempt 2 terminal carry.

    Without a witness (reading R8) the counts are ``None``: there is no terminal the host may count. Without a rank
    approval the plan is ``None``; without readable copies the manifest is ``None`` (ruling H3).
    """

    observed_status: str
    refusal: str | None
    plan_sha256: str | None
    terminal_sha256: str | None
    evidence_manifest_sha256: str | None
    journal_sha256: str | None
    planned_slots: int | None
    ranked_slots: int | None
    refused_slots: int | None
    floor_conditions: tuple[str, ...]
    technical_conditions: tuple[str, ...]
    measurement_sha256: str | None
    exposure: str


def refusal_code(error: object) -> str:
    """The ``w5_*`` code an error carries (after any ``matched_input:`` prefix), else ``w5_rank_refusal_unclassified``.

    ``OSError``, ``JournalRefusal`` and parse errors whose text is not such a code all record the fallback.
    """
    code = str(error).removeprefix("matched_input:")
    return code if REFUSAL.fullmatch(code) is not None else UNCLASSIFIED


def _hex(value: object, *, nullable: bool = False) -> bool:
    return (nullable and value is None) or (type(value) is str and _HEX.fullmatch(str(value)) is not None)


def _names(value: object) -> bool:
    return (type(value) is list and all(type(name) is str and CONDITION.fullmatch(name) for name in value)
            and value == sorted(set(value)))


def observation_rules(value: Mapping[str, Any], statuses: frozenset[str]) -> None:
    """The field rules and the joint rules J1-J7 of spec Appendix H, shared by both records."""
    counts = tuple(value[key] for key in _COUNTS)
    witnessed = all(type(count) is int for count in counts)
    floors, technical, refusal = value["floor_conditions"], value["technical_conditions"], value["refusal"]
    require_match(
        all(_hex(value[key], nullable=True) for key in ("rank_observation_sha256", "plan_sha256", "terminal_sha256",
                                                         "evidence_manifest_sha256", "journal_sha256",
                                                         "measurement_sha256"))
        and value["observed_status"] in statuses and value["exposure"] in EXPOSURES
        and (refusal is None or (type(refusal) is str and REFUSAL.fullmatch(refusal) is not None))
        and _names(floors) and _names(technical)
        and (witnessed or all(count is None for count in counts)), "w5_rank_terminal_observation")
    # J1, J2: no rank observation means no plan; no plan means nothing was copied and no rank guest started.
    require_match(value["rank_observation_sha256"] is not None or value["plan_sha256"] is None,
                  "w5_rank_terminal_observation_j1")
    if value["plan_sha256"] is None:
        require_match(value["evidence_manifest_sha256"] is None and not witnessed and value["exposure"] == "none",
                      "w5_rank_terminal_observation_j2")
    # J3: no manifest means no copied member; after rank approval, empty or unreadable copies prove nothing.
    if value["evidence_manifest_sha256"] is None:
        require_match(value["terminal_sha256"] is None and value["journal_sha256"] is None and not witnessed
                      and (value["plan_sha256"] is None or value["exposure"] == "ranks_produced_unopened"),
                      "w5_rank_terminal_observation_j3")
    if witnessed:
        # J4: counts come only from a terminal, whose plan and copies are all named.
        planned, ranked, refused = counts
        require_match(all(value[key] is not None for key in ("rank_observation_sha256", "plan_sha256",
                                                              "evidence_manifest_sha256", "terminal_sha256"))
                      and planned == 72 and 0 <= ranked and 0 <= refused and ranked + refused <= 72
                      and (ranked == 0 or value["exposure"] == "ranks_produced_unopened"),
                      "w5_rank_terminal_observation_j4")
    else:
        # J5 (reading R8): nothing was counted, so the record names a refusal and no condition or measurement.
        require_match(value["observed_status"] == "technical_failure" and not floors and not technical
                      and value["measurement_sha256"] is None and refusal is not None
                      and (value["journal_sha256"] is None or value["exposure"] == "ranks_produced_unopened"),
                      "w5_rank_terminal_observation_j5")
    if value["observed_status"] == "inconclusive_floor":
        # J6: a kept floor is a witnessed, fully checked floor journal with nothing ranked.
        require_match(witnessed and bool(floors) and not technical and value["journal_sha256"] is not None
                      and counts == (72, 0, 0) and value["exposure"] == "none" and refusal is None,
                      "w5_rank_terminal_observation_j6")


def observation_values(observation: RankTerminalObservation, *, rank_observation_sha256: object) -> dict[str, Any]:
    """The record's fields other than ``schema``, from one observation."""
    require_match(type(observation) is RankTerminalObservation
                  and (rank_observation_sha256 is None or type(rank_observation_sha256) is str),
                  "w5_rank_terminal_observation")
    return {
        "rank_observation_sha256": None if rank_observation_sha256 is None
        else str(rank_observation_sha256).removeprefix("sha256:"),
        "plan_sha256": observation.plan_sha256, "terminal_sha256": observation.terminal_sha256,
        "evidence_manifest_sha256": observation.evidence_manifest_sha256,
        "journal_sha256": observation.journal_sha256, "observed_status": observation.observed_status,
        "refusal": observation.refusal, "planned_slots": observation.planned_slots,
        "ranked_slots": observation.ranked_slots, "refused_slots": observation.refused_slots,
        "floor_conditions": list(observation.floor_conditions),
        "technical_conditions": list(observation.technical_conditions),
        "measurement_sha256": observation.measurement_sha256, "exposure": observation.exposure,
    }


def rank_terminal_observation_record(observation: RankTerminalObservation, *,
                                     rank_observation_sha256: object) -> dict[str, Any]:
    """The outbox record (spec section 3.4): digests, status, refusal, counts, condition names and exposure only."""
    record = {"schema": OBSERVATION_SCHEMA} | observation_values(
        observation, rank_observation_sha256=rank_observation_sha256)
    parse_rank_terminal_observation(canonical_bytes(record))
    return record


def parse_rank_terminal_observation(raw: object) -> dict[str, Any]:
    """The closed outbox record; J7: it never names a complete terminal or an opened rank."""
    require_match(type(raw) is bytes, "w5_rank_terminal_observation")
    assert isinstance(raw, bytes)
    require_match(len(raw) <= _OBSERVATION_LIMIT, "w5_rank_terminal_observation")
    value = check_keys(strict_json(raw, maximum_bytes=_OBSERVATION_LIMIT), OBSERVATION_FIELDS,
                       "w5_rank_terminal_observation")
    require_match(raw == canonical_bytes(value) and value["schema"] == OBSERVATION_SCHEMA,
                  "w5_rank_terminal_observation")
    observation_rules(value, NON_COMPLETE)
    return value


class RankTerminalObserved(Exception):
    """A non-complete rank terminal, observed and published to the outbox; deliberately not a ``ValueError``."""

    def __init__(self, observation: RankTerminalObservation, record_sha256: str) -> None:
        super().__init__("matched_input:" + RANK_TERMINAL_CODE)
        self.observation, self.record_sha256 = observation, record_sha256
