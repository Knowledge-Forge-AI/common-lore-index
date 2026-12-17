"""Accept a witnessed rank terminal on the host, parsing only a floor journal's persisted copies.

W5 recovery spec section 3.3 (ADR 0244, phase R3b). After teardown the host re-reads the evidence copies under
their manifest and binds them to the owner's ``RankTerminalEvidence``. Only an ``inconclusive_floor`` terminal
whose pre-teardown checks passed is parsed: its journal must be the schema-v1 ``ClosedRanking`` document with the
commitment's digests, preflight ``below_floor``, postflight ``verified`` and 72 ``unstarted`` rows in the case-free
schedule order; its chain must be exactly ``prepared`` then ``closed``, sealed by the journal's ``event_seal``
(checked without ``expected_events``), with the field values section 3.3 lists. Any failure records a
``technical_failure`` observation with the failing code, never a floor. Every other status is kept by digest and
never parsed. Exposure is ``ranks_produced_unopened`` when the terminal reports ranked slots, when no journal
was persisted and the copied chain holds more than the ``prepared`` and one further event (a journal-less chain
may hold ``observed`` rank events that the terminal cannot count; spec Appendix F), or when the host parsed a floor
journal and its census, shape or row-state checks failed (the copies may hold ranks the terminal denied; spec
Appendix F, reading R7); otherwise ``none``.

The checks run on the host because ``revalidate_event_seal`` requires the copies to be owned by the reading user,
which in G is the host user, not the root-run supervisor.

W5REC-R4a (spec sections 3.4 and 9 item 5; Appendix F, readings R5 and R8): the D1 caller publishes every observation
as the closed, digests-only outbox record ``rank-terminal-observation.json`` and exits with its own status. An
attempt with no witness still gets an observation when the owner raised after rank approval and the copies lack a
journal or a terminal (so a complete rank, which always has both, never does): status ``technical_failure``, null
counts, and exposure from the copied census without parsing (a persisted journal, or a journal-less chain of more
than two events, is ``ranks_produced_unopened``). The caller's raise path observes any ``Exception``, so a
programming error after rank approval with such copies also exits with that status, never a traceback.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from itertools import permutations
from pathlib import Path
import re
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_body_study_journal_io import JournalRefusal, canonical
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_design import Arm
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_journal import revalidate_event_seal
from w5_native_rank_exit_witness import (
    _CONDITION, NON_COMPLETE, WITNESS_SCHEMA, RankTerminalEvidence, parse_rank_terminal_witness,
)
from w5_rank_evidence_custody import (
    EVENTS, EVENT_LIMIT, JOURNAL, JOURNAL_LIMIT, LOCK, RankEvidence, describe_rank_evidence, read_rank_evidence,
)

JOURNAL_SCHEMA = "cloe-w5-matched-ranking-v1"
RANK_TERMINAL_CODE = "w5_heldout_operational_rank_terminal"
RANK_TERMINAL_OBSERVATION = "rank-terminal-observation.json"
OBSERVATION_SCHEMA = "cloe-w5-heldout-rank-terminal-observation-v1"
OBSERVATION_FIELDS = ("schema", "rank_observation_sha256", "plan_sha256", "terminal_sha256", "evidence_manifest_sha256",
                      "journal_sha256", "observed_status", "planned_slots", "ranked_slots", "refused_slots",
                      "floor_conditions", "technical_conditions", "measurement_sha256", "exposure")
_OBSERVATION_LIMIT = 16 * 1024
_EXPOSURES = frozenset({"none", "ranks_produced_unopened"})
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_JOURNAL_KEYS = frozenset({"schema", "evaluation_sha256", "cases_sha256", "grading_sha256", "publication_pair_sha256",
                           "event_seal", "preflight", "postflight", "slots"})
_ROW_KEYS = frozenset({"ordinal", "arm", "state", "hits", "coverage", "refusal_correct", "effective_mode", "fallback",
                       "observed_publication"})
_EVENT_KEYS = frozenset({"index", "previous", "kind", "payload"})
_PREPARED_KEYS = frozenset({"evaluation_sha256", "publication_pair_sha256", "sqlite_preflight", "postgres_preflight",
                            "preflight", "planned_slots", "launch_plan_sha256"})
_CLOSED_KEYS = frozenset({"postflight", "observed_slots", "pending_slot", "sqlite_postflight", "postgres_postflight"})
_FIRST_TWO = (f"{EVENTS}/00000.json", f"{EVENTS}/00001.json")
_CODE = re.compile(r"(?:matched_input:)?(w5_rank_floor_[a-z_]{1,40})\Z")


@dataclass(frozen=True, slots=True)
class RankTerminalObservation:
    """The host's observed terminal: what R4a's outbox record and R6's attempt 2 terminal carry.

    Without a witness (reading R8) the counts are ``None``: there is no terminal the host may count.
    """

    observed_status: str
    refusal: str | None
    plan_sha256: str
    terminal_sha256: str | None
    evidence_manifest_sha256: str
    journal_sha256: str | None
    planned_slots: int | None
    ranked_slots: int | None
    refused_slots: int | None
    floor_conditions: tuple[str, ...]
    technical_conditions: tuple[str, ...]
    measurement_sha256: str | None
    exposure: str


def matched_schedule() -> tuple[tuple[int, str], ...]:
    """The fixed 72-slot ``(ordinal, arm)`` order, recomputed from ordinals 1-24 and the arm permutations alone."""
    orders = tuple(permutations((Arm.NATIVE, Arm.LEXICAL, Arm.FUSION)))
    return tuple((ordinal, arm.value) for ordinal in range(1, 25) for arm in orders[(ordinal - 1) % len(orders)])


def _event(root: Path, member: str, digest: str) -> dict[str, Any]:
    raw = read_member(root, member, max_bytes=EVENT_LIMIT, expected_sha256="sha256:" + digest)
    value = strict_json(raw, maximum_bytes=EVENT_LIMIT)
    require_match(type(value) is dict and canonical(value) + b"\n" == raw and set(value) == _EVENT_KEYS
                  and type(value["payload"]) is dict, "w5_rank_floor_event_keys")
    return value


def verify_floor_rows(evidence_root: Path, evidence: RankEvidence) -> dict[str, Any]:
    """The census, shape and row-state checks: once they pass, the copies hold two events and 72 unranked rows."""
    require_match(type(evidence) is RankEvidence and evidence.journal_sha256 is not None, "w5_rank_floor_journal_absent")
    members = dict(evidence.members)
    require_match(set(members) == {JOURNAL, LOCK, *_FIRST_TWO}, "w5_rank_floor_event_census")
    raw = read_member(evidence_root, JOURNAL, max_bytes=JOURNAL_LIMIT,
                      expected_sha256="sha256:" + str(evidence.journal_sha256))
    journal = strict_json(raw, maximum_bytes=JOURNAL_LIMIT)
    require_match(type(journal) is dict and raw == canonical_bytes(journal) and set(journal) == _JOURNAL_KEYS
                  and journal["schema"] == JOURNAL_SCHEMA, "w5_rank_floor_journal_shape")
    rows = journal["slots"]
    require_match(type(rows) is list and len(rows) == 72 and all(type(row) is dict and set(row) == _ROW_KEYS
                                                                  for row in rows), "w5_rank_floor_rows")
    require_match(all(row["state"] == "unstarted" and row["hits"] == [] and row["fallback"] is False
                      and all(row[key] is None for key in ("coverage", "refusal_correct", "effective_mode",
                                                           "observed_publication"))
                      for row in rows), "w5_rank_floor_rows")
    return journal


def verify_floor_chain(
    evidence_root: Path, evidence: RankEvidence, journal: dict[str, Any], *, evaluation_sha256: str,
    cases_sha256: str, grading_sha256: str, approved_plan_sha256: str,
) -> None:
    """The binding, schedule, event-seal and field-by-field chain checks, after ``verify_floor_rows`` has passed."""
    require_match((journal["evaluation_sha256"], journal["cases_sha256"], journal["grading_sha256"])
                  == (evaluation_sha256, cases_sha256, grading_sha256), "w5_rank_floor_journal_binding")
    require_match((journal["preflight"], journal["postflight"]) == ("below_floor", "verified"),
                  "w5_rank_floor_journal_flight")
    rows = journal["slots"]
    require_match(tuple((row["ordinal"], row["arm"]) for row in rows) == matched_schedule()
                  and all(type(row["ordinal"]) is int for row in rows), "w5_rank_floor_schedule")
    members = dict(evidence.members)
    seal = journal["event_seal"]
    require_match(type(seal) is str and seal.startswith("sha256:"), "w5_rank_floor_event_seal")
    try:
        revalidate_event_seal(evidence_root / "ranking", seal)
    except (JournalRefusal, ValueError):
        raise ValueError("matched_input:w5_rank_floor_event_seal") from None
    prepared, closed = (_event(evidence_root, member, members[member]) for member in _FIRST_TWO)
    require_match((prepared["kind"], closed["kind"]) == ("prepared", "closed"), "w5_rank_floor_event_kinds")
    before, after = prepared["payload"], closed["payload"]
    require_match(set(before) == _PREPARED_KEYS and set(after) == _CLOSED_KEYS, "w5_rank_floor_event_keys")
    require_match(before["evaluation_sha256"] == evaluation_sha256
                  and before["publication_pair_sha256"] == journal["publication_pair_sha256"],
                  "w5_rank_floor_prepared_binding")
    require_match(before["preflight"] == "below_floor" and type(before["planned_slots"]) is int
                  and before["planned_slots"] == 72 and type(before["sqlite_preflight"]) is dict
                  and type(before["postgres_preflight"]) is dict, "w5_rank_floor_prepared")
    require_match(before["launch_plan_sha256"] == digest_value(approved_plan_sha256), "w5_rank_floor_launch_plan")
    require_match(after["postflight"] == "verified" and type(after["observed_slots"]) is int
                  and after["observed_slots"] == 0 and after["pending_slot"] is False, "w5_rank_floor_closed")
    require_match(after["sqlite_postflight"] == before["sqlite_preflight"]
                  and after["postgres_postflight"] == before["postgres_preflight"], "w5_rank_floor_postflight_pins")


def verify_floor_journal(
    evidence_root: Path, evidence: RankEvidence, *, evaluation_sha256: str, cases_sha256: str, grading_sha256: str,
    approved_plan_sha256: str,
) -> None:
    """Every section 3.3 floor-journal check, on the persisted copies only."""
    journal = verify_floor_rows(evidence_root, evidence)
    verify_floor_chain(evidence_root, evidence, journal, evaluation_sha256=evaluation_sha256,
                       cases_sha256=cases_sha256, grading_sha256=grading_sha256,
                       approved_plan_sha256=approved_plan_sha256)


def _events(evidence: RankEvidence) -> int:
    """The copied ``NNNNN.json`` census, counted from the manifest without opening any event."""
    return sum(1 for path, _digest in evidence.members if path != LOCK and path.startswith(EVENTS + "/"))


def _exposure(witness: RankTerminalEvidence, evidence: RankEvidence, *, rows_unverified: bool) -> str:
    unparsed = evidence.journal_sha256 is None and _events(evidence) > 2
    raised = witness.ranked_slots > 0 or unparsed or (rows_unverified and evidence.journal_sha256 is not None)
    return "ranks_produced_unopened" if raised else "none"


def accept_rank_terminal(
    witness_raw: object, evidence_root: Path, *, expected_identity: tuple[int, int], approved_plan_sha256: object,
    expected_commitment_sha256: object,
) -> RankTerminalObservation:
    """After teardown: bind the witness to the re-read copies and keep a floor only if every check passes."""
    witness = parse_rank_terminal_witness(witness_raw)
    evidence = read_rank_evidence(evidence_root, expected_identity=expected_identity)
    require_match(type(evidence) is RankEvidence and witness.plan_sha256 == approved_plan_sha256
                  and evidence.plan_sha256 == witness.plan_sha256
                  and evidence.manifest_sha256 == witness.evidence_manifest_sha256
                  and evidence.terminal_sha256 == witness.terminal_sha256, "w5_rank_terminal_evidence")
    assert evidence is not None
    require_match(expected_commitment_sha256 == witness.commitment_sha256, "w5_rank_terminal_commitment")
    status, refusal, rows_unverified = witness.status, None, False
    if status == "inconclusive_floor":
        refusal = witness.floor_precheck
        if refusal is None:
            # The host parsed this journal; until the row checks pass, it may hold ranks the terminal denied.
            rows_unverified = True
            try:
                journal = verify_floor_rows(evidence_root, evidence)
                rows_unverified = False
                verify_floor_chain(evidence_root, evidence, journal, evaluation_sha256=witness.evaluation_sha256,
                                   cases_sha256=witness.cases_sha256, grading_sha256=witness.grading_sha256,
                                   approved_plan_sha256=witness.plan_sha256)
            except (JournalRefusal, ValueError, OSError) as error:
                match = _CODE.fullmatch(str(error))
                refusal = match.group(1) if match else "w5_rank_floor_unverified"
        if refusal is not None:
            status = "technical_failure"
        require_match(read_rank_evidence(evidence_root, expected_identity=expected_identity) == evidence,
                      "w5_rank_terminal_evidence")
    return RankTerminalObservation(
        status, refusal, witness.plan_sha256, witness.terminal_sha256, evidence.manifest_sha256,
        evidence.journal_sha256, witness.planned_slots, witness.ranked_slots, witness.refused_slots,
        witness.floor_conditions, witness.technical_conditions, witness.measurement_sha256,
        _exposure(witness, evidence, rows_unverified=rows_unverified),
    )


def is_rank_terminal_witness(result: object) -> bool:
    """A returned owner result that claims to be a witness record (parsed strictly, then dispatched by schema)."""
    if type(result) is not bytes:
        return False
    try:
        value = strict_json(result, maximum_bytes=16 * 1024)
    except ValueError:
        return False
    return type(value) is dict and value.get("schema") == WITNESS_SCHEMA


def observe_rank_terminal(result: object, evidence_root: Path, *, expected_identity: tuple[int, int],
                          approved_plan_sha256: object,
                          expected_commitment_sha256: object) -> RankTerminalObservation | None:
    """D1, after teardown: the accepted observation of a returned witness, or ``None`` for any other result.

    A witness that ``accept_rank_terminal`` refuses stays a refusal; it never becomes an observation.
    """
    if not is_rank_terminal_witness(result):
        return None
    return accept_rank_terminal(result, evidence_root, expected_identity=expected_identity,
                                approved_plan_sha256=approved_plan_sha256,
                                expected_commitment_sha256=expected_commitment_sha256)


def observe_unwitnessed(evidence_root: Path, *, expected_identity: tuple[int, int],
                        approved_plan_sha256: object) -> RankTerminalObservation | None:
    """Reading R8: the observation of an attempt whose owner raised after copying, from the census alone.

    ``None`` for an empty root, and for copies holding both a journal and a terminal: a complete rank always has
    both, and a later raise on its grade path is not a rank terminal. Copies bound to another plan refuse.
    """
    evidence = read_rank_evidence(evidence_root, expected_identity=expected_identity)
    if evidence is None:
        return None
    require_match(evidence.plan_sha256 == approved_plan_sha256, "w5_rank_terminal_evidence")
    if evidence.journal_sha256 is not None and evidence.terminal_sha256 is not None:
        return None
    # No terminal counts the rows of a persisted journal, and a journal-less chain may hold observed ranks.
    raised = evidence.journal_sha256 is not None or _events(evidence) > 2
    return RankTerminalObservation(
        "technical_failure", None, evidence.plan_sha256, evidence.terminal_sha256, evidence.manifest_sha256,
        evidence.journal_sha256, None, None, None, (), (), None, "ranks_produced_unopened" if raised else "none",
    )


def rank_terminal_observation_record(observation: RankTerminalObservation, *,
                                    rank_observation_sha256: object) -> dict[str, Any]:
    """The outbox record (spec section 3.4): digests, status, counts, condition names and exposure only."""
    require_match(type(observation) is RankTerminalObservation and type(rank_observation_sha256) is str,
                  "w5_rank_terminal_observation")
    record = {
        "schema": OBSERVATION_SCHEMA,
        "rank_observation_sha256": str(rank_observation_sha256).removeprefix("sha256:"),
        "plan_sha256": observation.plan_sha256, "terminal_sha256": observation.terminal_sha256,
        "evidence_manifest_sha256": observation.evidence_manifest_sha256,
        "journal_sha256": observation.journal_sha256, "observed_status": observation.observed_status,
        "planned_slots": observation.planned_slots, "ranked_slots": observation.ranked_slots,
        "refused_slots": observation.refused_slots, "floor_conditions": list(observation.floor_conditions),
        "technical_conditions": list(observation.technical_conditions),
        "measurement_sha256": observation.measurement_sha256, "exposure": observation.exposure,
    }
    parse_rank_terminal_observation(canonical_bytes(record))
    return record


def _hex(value: object, *, nullable: bool = False) -> bool:
    return (nullable and value is None) or (type(value) is str and _HEX.fullmatch(str(value)) is not None)


def _names(value: object) -> bool:
    return (type(value) is list and all(type(name) is str and _CONDITION.fullmatch(name) for name in value)
            and value == sorted(set(value)))


def parse_rank_terminal_observation(raw: object) -> dict[str, Any]:
    """The closed outbox record; it never names a complete terminal or an opened rank."""
    require_match(type(raw) is bytes, "w5_rank_terminal_observation")
    assert isinstance(raw, bytes)
    require_match(len(raw) <= _OBSERVATION_LIMIT, "w5_rank_terminal_observation")
    value = check_keys(strict_json(raw, maximum_bytes=_OBSERVATION_LIMIT), OBSERVATION_FIELDS,
                       "w5_rank_terminal_observation")
    counts = tuple(value[key] for key in ("planned_slots", "ranked_slots", "refused_slots"))
    witnessed = all(type(count) is int for count in counts)
    floors, technical = value["floor_conditions"], value["technical_conditions"]
    require_match(
        raw == canonical_bytes(value) and value["schema"] == OBSERVATION_SCHEMA
        and all(_hex(value[key]) for key in ("rank_observation_sha256", "plan_sha256", "evidence_manifest_sha256"))
        and all(_hex(value[key], nullable=True) for key in ("terminal_sha256", "journal_sha256", "measurement_sha256"))
        and value["observed_status"] in NON_COMPLETE and value["exposure"] in _EXPOSURES
        and _names(floors) and _names(technical)
        and (witnessed or all(count is None for count in counts)), "w5_rank_terminal_observation")
    if witnessed:
        planned, ranked, refused = counts
        require_match(value["terminal_sha256"] is not None and planned == 72 and 0 <= ranked and 0 <= refused
                      and ranked + refused <= 72 and (ranked == 0 or value["exposure"] == "ranks_produced_unopened"),
                      "w5_rank_terminal_observation")
    else:
        # Reading R8: no terminal was counted, so a persisted journal is exposed and nothing more is claimed.
        require_match(value["observed_status"] == "technical_failure" and not floors and not technical
                      and value["measurement_sha256"] is None
                      and (value["terminal_sha256"] is None or value["journal_sha256"] is None)
                      and (value["journal_sha256"] is None or value["exposure"] == "ranks_produced_unopened"),
                      "w5_rank_terminal_observation")
    if value["observed_status"] == "inconclusive_floor":
        require_match(witnessed and bool(floors) and not technical and value["journal_sha256"] is not None
                      and counts == (72, 0, 0) and value["exposure"] == "none", "w5_rank_terminal_observation")
    return value


class RankTerminalObserved(Exception):
    """A non-complete rank terminal, observed and published to the outbox; deliberately not a ``ValueError``."""

    def __init__(self, observation: RankTerminalObservation, record_sha256: str) -> None:
        super().__init__("matched_input:" + RANK_TERMINAL_CODE)
        self.observation, self.record_sha256 = observation, record_sha256


def _published(publish: Callable[[str, dict[str, Any]], str], state: Mapping[str, str],
               observation: RankTerminalObservation) -> RankTerminalObserved:
    """Publish the record (the channel's exclusive create in the pinned outbox); note R3b's bounded summary."""
    require_match("rank_observation" in state, "w5_heldout_operational_order")
    published = publish(RANK_TERMINAL_OBSERVATION, rank_terminal_observation_record(
        observation, rank_observation_sha256=state["rank_observation"]))
    observed = RankTerminalObserved(observation, published)
    observed.add_note(f"w5_rank_terminal:{observation.observed_status}:{observation.evidence_manifest_sha256}"
                      f":{observation.exposure}" + ("" if observation.refusal is None else ":" + observation.refusal))
    return observed


def raise_observed_terminal(publish: Callable[[str, dict[str, Any]], str], state: Mapping[str, str], result: object,
                            evidence_root: Path, identity: tuple[int, int]) -> None:
    """D1, after the verified teardown: raise ``RankTerminalObserved`` for a returned witness the copies accept."""
    observation = observe_rank_terminal(result, evidence_root, expected_identity=identity,
                                        approved_plan_sha256=state.get("rank"),
                                        expected_commitment_sha256=state.get("commitment"))
    if observation is not None:
        raise _published(publish, state, observation)


def raise_observed_failure(publish: Callable[[str, dict[str, Any]], str], state: Mapping[str, str],
                           evidence_root: Path, identity: tuple[int, int], error: BaseException) -> None:
    """D1, after a raising owner: note the copies, then raise ``RankTerminalObserved`` from ``error`` if reading R8
    observes them. Otherwise ``error`` stays the outcome, noted when observing or publishing itself failed."""
    error.add_note(describe_rank_evidence(evidence_root, expected_identity=identity))
    if "rank" not in state or "rank_observation" not in state:
        return
    try:
        observation = observe_unwitnessed(evidence_root, expected_identity=identity, approved_plan_sha256=state["rank"])
        observed = None if observation is None else _published(publish, state, observation)
    except Exception as failure:
        error.add_note("w5_rank_terminal_unobserved:" + type(failure).__name__)
        return
    if observed is not None:
        raise observed from error
