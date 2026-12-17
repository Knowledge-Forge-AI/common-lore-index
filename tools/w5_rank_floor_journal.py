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

W5REC-R4a and the R6 rulings (spec sections 3.3 and 3.4, Appendix H): the observation, its outbox record and
``RankTerminalObserved`` live in ``w5_rank_terminal_observation`` and are re-exported here by name. The callers'
returned-witness, copied-terminal and no-witness paths live in ``w5_rank_terminal_copied``. Since R6 the copies also
hold ``terminal.json`` (ruling H1), so the floor census is the journal, the lock, ``00000``, ``00001`` and the
terminal.
"""

from itertools import permutations
from pathlib import Path
import re
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_body_study_journal_io import JournalRefusal, canonical
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_design import Arm
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_journal import revalidate_event_seal
from w5_native_rank_exit_witness import WITNESS_SCHEMA, RankTerminalEvidence, parse_rank_terminal_witness
from w5_rank_evidence_custody import (
    EVENTS, EVENT_LIMIT, JOURNAL, JOURNAL_LIMIT, LOCK, TERMINAL, RankEvidence, read_rank_evidence,
)
from w5_rank_terminal_observation import (
    OBSERVATION_FIELDS, OBSERVATION_SCHEMA, RANK_TERMINAL_CODE, RANK_TERMINAL_OBSERVATION, RankTerminalObservation,
    RankTerminalObserved, parse_rank_terminal_observation, rank_terminal_observation_record,
)

__all__ = [
    "OBSERVATION_FIELDS", "OBSERVATION_SCHEMA", "RANK_TERMINAL_CODE", "RANK_TERMINAL_OBSERVATION",
    "RankTerminalObservation", "RankTerminalObserved", "accept_rank_terminal", "chain_events", "is_rank_terminal_witness",
    "matched_schedule", "observe_rank_terminal", "parse_rank_terminal_observation", "rank_terminal_observation_record",
    "terminal_exposure", "verify_floor_chain", "verify_floor_journal", "verify_floor_rows",
]

JOURNAL_SCHEMA = "cloe-w5-matched-ranking-v1"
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
    require_match(set(members) == {JOURNAL, LOCK, TERMINAL, *_FIRST_TWO}, "w5_rank_floor_event_census")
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


def chain_events(evidence: RankEvidence) -> int:
    """The copied ``NNNNN.json`` census, counted from the manifest without opening any event."""
    return sum(1 for path, _digest in evidence.members if path != LOCK and path.startswith(EVENTS + "/"))


def terminal_exposure(ranked_slots: int, evidence: RankEvidence, *, rows_unverified: bool) -> str:
    """Section 3.3 exposure of a counted terminal: ranked slots, an unparsed long chain, or unverified floor rows."""
    unparsed = evidence.journal_sha256 is None and chain_events(evidence) > 2
    raised = ranked_slots > 0 or unparsed or (rows_unverified and evidence.journal_sha256 is not None)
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
        terminal_exposure(witness.ranked_slots, evidence, rows_unverified=rows_unverified),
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

    A witness that ``accept_rank_terminal`` refuses raises here; ``w5_rank_terminal_copied`` then records a
    no-witness observation carrying the refusal code (R4a ruling 2).
    """
    if not is_rank_terminal_witness(result):
        return None
    return accept_rank_terminal(result, evidence_root, expected_identity=expected_identity,
                                approved_plan_sha256=approved_plan_sha256,
                                expected_commitment_sha256=expected_commitment_sha256)
