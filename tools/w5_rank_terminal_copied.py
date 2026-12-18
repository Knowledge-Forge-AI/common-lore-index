"""Give every spent attempt exactly one rank-terminal observation (W5REC-R4a and R6 rulings; spec 3.3, 3.4, App. H).

Both operational callers (primary and successor) run these paths after the owner returns or raises:

- **Returned witness.** ``accept_rank_terminal`` binds it to the copies. If it refuses, the host records a
  no-witness observation carrying the refusal code (R4a ruling 2).
- **Returned non-witness outside the grade path** (O2 finding M2, phase W5REC-R9). A returned owner result is always
  after the spend, so a result that is not a witness gets a no-witness observation too: refusal
  ``w5_rank_terminal_witness_oversize`` for bytes over the witness's 16 KiB parse limit, otherwise
  ``w5_rank_terminal_unwitnessed_return``. Only a result after the run entered the grade path returns quietly.
- **Owner raised, copies hold a terminal** (R4a ruling 1, ruling H1). After the verified teardown the host parses
  the copied ``terminal.json`` under its manifest digest, using only the shape rules the witness already applies.
  The pre-teardown facts are unknown, so the result never keeps a floor or a complete ranking:
  - a v2 non-complete terminal keeps its counts and is recorded with refusal ``w5_rank_terminal_copied``, a floor
    lowered to ``technical_failure``;
  - a lowered floor's journal still goes through ``verify_floor_rows``, and a failure there raises the exposure
    (reading R7);
  - a v1 ``ranking_complete`` terminal is recorded as a no-witness observation with refusal
    ``w5_rank_terminal_complete_unwitnessed`` (rulings H3 and F7).
- **No terminal, unparseable copies, or no rank approval yet:** a no-witness observation (reading R8). Exposure comes
  from the copied census, unparsed. After rank approval, empty or unreadable copies are ``ranks_produced_unopened``,
  because they do not show that no rank was produced (Appendix H).
- **Unrecordable observation:** if the chosen observation breaks a record rule (say J4's slot sum), the host records
  a no-witness observation whose refusal names the rule, with ``ranks_produced_unopened`` after rank approval.

There is no observation for a failure before the slot is spent (a refusal), nor once the run has entered the grade
path (``state["grade"] == "entered"``, set by the caller's grade-approval callback). The ``describe_rank_evidence``
note is always added. ``record_terminal``, when given, writes the successor's ledger terminal before the outbox
record; a failure there becomes a note and never changes the outcome.
"""

from collections.abc import Callable, Mapping
import os
from pathlib import Path
from typing import Any

from retrieval_body_study_files import read_member
from retrieval_body_study_journal_io import JournalRefusal
from retrieval_supplement_primitives import canonical_bytes, check_keys, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_cohort_markers import QUALIFICATION_HOME_MARKER
from w5_native_rank_exit_witness import _REPORT_KEYS, _V2_KEYS, TERMINAL_V1, TERMINAL_V2, _require_v2_shape
from w5_native_role_inspection import Backing
from w5_rank_evidence_custody import (
    TERMINAL, RankEvidence, describe_rank_evidence, read_rank_evidence, require_persisted_journal,
)
from w5_rank_floor_journal import (
    accept_rank_terminal, chain_events, is_rank_terminal_witness, terminal_exposure, verify_floor_rows,
)
from w5_rank_terminal_observation import (
    COMPLETE_UNWITNESSED, COPIED, RANK_TERMINAL_OBSERVATION, RankTerminalObservation, RankTerminalObserved,
    rank_terminal_observation_record, refusal_code,
)

Publish = Callable[[str, dict[str, Any]], str]
RecordTerminal = Callable[[RankTerminalObservation, "str | None"], object]
_TERMINAL_LIMIT = 16 * 1024
# O2 finding M2: the two no-witness refusals of a returned result that ``is_rank_terminal_witness`` does not accept.
WITNESS_OVERSIZE = "w5_rank_terminal_witness_oversize"
UNWITNESSED_RETURN = "w5_rank_terminal_unwitnessed_return"
_FAILURES = (ValueError, OSError, JournalRefusal)


def bind_operational_evidence_root(root: object, *, others: tuple[Path, ...]) -> Backing:
    """A private, empty evidence root outside any qualification home and apart from ``others``, before the spend."""
    require_match(isinstance(root, Path), "w5_heldout_evidence_root")
    assert isinstance(root, Path)
    for directory in (root, *root.parents):
        require_match(not os.path.lexists(directory / QUALIFICATION_HOME_MARKER), "w5_heldout_qualification_home")
    backing = private_authority_backing(root)
    require_match(not os.listdir(root), "w5_heldout_evidence_root_not_empty")
    require_match(not any(backing.overlaps(private_authority_backing(path)) for path in others),
                  "w5_heldout_evidence_root_overlap")
    return backing


def unwitnessed(refusal: str, plan: str | None, evidence: RankEvidence | None) -> RankTerminalObservation:
    """Reading R8: nothing counted; exposure from the copied census without parsing (Appendix H, rule J3)."""
    if evidence is None:
        exposure = "none" if plan is None else "ranks_produced_unopened"
        return RankTerminalObservation("technical_failure", refusal, plan, None, None, None, None, None, None, (), (),
                                       None, exposure)
    raised = evidence.journal_sha256 is not None or chain_events(evidence) > 2
    return RankTerminalObservation(
        "technical_failure", refusal, evidence.plan_sha256, evidence.terminal_sha256, evidence.manifest_sha256,
        evidence.journal_sha256, None, None, None, (), (), None, "ranks_produced_unopened" if raised else "none",
    )


def _copied(root: Path, evidence: RankEvidence) -> dict[str, Any]:
    require_match(evidence.terminal_sha256 is not None, "w5_rank_terminal_copy_absent")
    raw = read_member(root, TERMINAL, max_bytes=_TERMINAL_LIMIT, expected_sha256="sha256:" + str(evidence.terminal_sha256))
    terminal = strict_json(raw, maximum_bytes=_TERMINAL_LIMIT)
    require_match(type(terminal) is dict and raw == canonical_bytes(terminal), "w5_rank_terminal_copy_shape")
    return terminal


def _require_complete(terminal: Mapping[str, Any], evidence: RankEvidence) -> None:
    """The v1 ``ranking_complete`` shape ``issue_rank_exit_evidence`` accepts, bound to the copies."""
    check_keys(terminal, ("schema", "mode", "stage", "report"), "w5_rank_terminal_copy_shape")
    report = check_keys(terminal["report"], _REPORT_KEYS, "w5_rank_terminal_copy_shape")
    require_match(terminal["schema"] == TERMINAL_V1 and terminal["stage"] == "cleanup"
                  and report["status"] == "ranking_complete" and report["cleanup"] == "proven"
                  and all(type(report[key]) is int and report[key] == value for key, value in (
                      ("planned_slots", 72), ("ranked_slots", 64), ("refused_slots", 8)))
                  and report["plan_sha256"] == evidence.plan_sha256 and evidence.journal_sha256 is not None
                  and report["journal_sha256"] == evidence.journal_sha256, "w5_rank_terminal_copy_shape")


def copied_observation(root: Path, evidence: RankEvidence) -> RankTerminalObservation:
    """R4a ruling 1 and ruling H1: a copied v2 non-complete terminal, never kept as a floor; raises otherwise."""
    terminal = _copied(root, evidence)
    if terminal.get("schema") == TERMINAL_V1:
        _require_complete(terminal, evidence)
        require_match(False, COMPLETE_UNWITNESSED)
    check_keys(terminal, _V2_KEYS, "w5_rank_terminal_copy_shape")
    report = check_keys(terminal["report"], _REPORT_KEYS, "w5_rank_terminal_copy_shape")
    require_match(terminal["schema"] == TERMINAL_V2 and terminal["mode"] in {"synthetic", "held_out"}
                  and report["plan_sha256"] == evidence.plan_sha256
                  and report["journal_sha256"] == evidence.journal_sha256, "w5_rank_terminal_copy_shape")
    _require_v2_shape(terminal, report, "w5_rank_terminal_copy_shape")
    status, rows_unverified = report["status"], False
    if status == "inconclusive_floor":
        status = "technical_failure"
        if evidence.journal_sha256 is not None:
            try:
                verify_floor_rows(root, evidence)
            except _FAILURES:
                rows_unverified = True
    return RankTerminalObservation(
        status, COPIED, evidence.plan_sha256, evidence.terminal_sha256, evidence.manifest_sha256,
        evidence.journal_sha256, report["planned_slots"], report["ranked_slots"], report["refused_slots"],
        tuple(terminal["floor_conditions"]), tuple(terminal["technical_conditions"]), terminal["measurement_sha256"],
        terminal_exposure(report["ranked_slots"], evidence, rows_unverified=rows_unverified),
    )


def complete_observation(root: Path, identity: tuple[int, int], *, plan_sha256: str,
                         terminal_sha256: object) -> RankTerminalObservation:
    """At the grade-approval callback (ruling H6): the witnessed complete rank's copies, for the attempt 2 terminal."""
    evidence = require_persisted_journal(root, expected_identity=identity, plan_sha256=plan_sha256)
    require_match(evidence.terminal_sha256 == digest_value(str(terminal_sha256).removeprefix("sha256:")),
                  "w5_rank_terminal_copy_terminal")
    _require_complete(_copied(root, evidence), evidence)
    return RankTerminalObservation("ranking_complete", None, plan_sha256, evidence.terminal_sha256,
                                   evidence.manifest_sha256, evidence.journal_sha256, 72, 64, 8, (), (), None,
                                   "ranks_produced_unopened")


def _copies(root: Path, identity: tuple[int, int], plan: str) -> RankEvidence | None:
    evidence = read_rank_evidence(root, expected_identity=identity)
    require_match(evidence is None or evidence.plan_sha256 == plan, "w5_rank_terminal_evidence")
    return evidence


def failure_observation(state: Mapping[str, str], root: Path, identity: tuple[int, int],
                        error: BaseException) -> RankTerminalObservation:
    """The observation of an attempt whose owner raised after the spend (R4a rulings 1 and 2, ruling H3)."""
    plan = state.get("rank")
    if plan is None:
        return unwitnessed(refusal_code(error), None, None)
    try:
        evidence = _copies(root, identity, plan)
    except _FAILURES as failure:
        return unwitnessed(refusal_code(failure), plan, None)
    if evidence is None or evidence.terminal_sha256 is None:
        return unwitnessed(refusal_code(error), plan, evidence)
    try:
        return copied_observation(root, evidence)
    except _FAILURES as failure:
        return unwitnessed(refusal_code(failure), plan, evidence)


def _recordable(observation: RankTerminalObservation, rank_observation: str | None) -> RankTerminalObservation:
    """The observation, or a no-witness one naming the failed joint rule when its record would be refused.

    A terminal can pass the witness's shape rules yet break a record rule (for example J4's slot sum); the attempt
    still gets exactly one observation (R4a), counting nothing and keeping the copies' digests (reading R8).
    """
    try:
        rank_terminal_observation_record(observation, rank_observation_sha256=rank_observation)
        return observation
    except ValueError as failure:
        if observation.plan_sha256 is None:
            return unwitnessed(refusal_code(failure), None, None)
        manifest = observation.evidence_manifest_sha256
        return RankTerminalObservation(
            "technical_failure", refusal_code(failure), observation.plan_sha256,
            None if manifest is None else observation.terminal_sha256, manifest,
            None if manifest is None else observation.journal_sha256, None, None, None, (), (), None,
            "ranks_produced_unopened")


def _published(publish: Publish, state: Mapping[str, str], observation: RankTerminalObservation,
               record_terminal: RecordTerminal | None) -> RankTerminalObserved:
    """Write the ledger terminal (successor only), then publish the outbox record by exclusive create."""
    rank_observation = state.get("rank_observation")
    observation = _recordable(observation, rank_observation)
    notes = []
    if record_terminal is not None:
        try:
            record_terminal(observation, rank_observation)
        except Exception as failure:
            notes.append("w5_recovery_attempt_2_terminal_unwritten:" + refusal_code(failure))
    published = publish(RANK_TERMINAL_OBSERVATION, rank_terminal_observation_record(
        observation, rank_observation_sha256=rank_observation))
    observed = RankTerminalObserved(observation, published)
    observed.add_note(f"w5_rank_terminal:{observation.observed_status}:{observation.evidence_manifest_sha256}"
                      f":{observation.exposure}" + ("" if observation.refusal is None else ":" + observation.refusal))
    for note in notes:
        observed.add_note(note)
    return observed


def observe_returned(publish: Publish, state: Mapping[str, str], result: object, root: Path,
                     identity: tuple[int, int], *, record_terminal: RecordTerminal | None = None) -> None:
    """After the verified teardown: raise ``RankTerminalObserved`` for any returned witness, accepted or refused,
    and for any other result outside the grade path (R4a: exactly one observation per spent attempt)."""
    if not is_rank_terminal_witness(result):
        if state.get("grade") == "entered":
            return
        oversize = type(result) is bytes and len(result) > _TERMINAL_LIMIT
        raise _published(publish, state, _no_witness(WITNESS_OVERSIZE if oversize else UNWITNESSED_RETURN,
                                                     state, root, identity), record_terminal)
    try:
        observation = accept_rank_terminal(result, root, expected_identity=identity,
                                           approved_plan_sha256=state.get("rank"),
                                           expected_commitment_sha256=state.get("commitment"))
    except _FAILURES as refused:
        observation = _no_witness(refusal_code(refused), state, root, identity)
    raise _published(publish, state, observation, record_terminal)


def _no_witness(code: str, state: Mapping[str, str], root: Path, identity: tuple[int, int]) -> RankTerminalObservation:
    """Reading R8 for a returned result: the copies' census when they read, else the copy failure's code."""
    plan = state.get("rank")
    try:
        evidence = None if plan is None else _copies(root, identity, plan)
        return unwitnessed(code, plan, evidence)
    except _FAILURES as failure:
        return unwitnessed(refusal_code(failure), plan, None)


def observe_failure(publish: Publish, state: Mapping[str, str], root: Path, identity: tuple[int, int],
                    error: BaseException, *, spent: bool, record_terminal: RecordTerminal | None = None) -> None:
    """After a raising owner: note the copies, then raise ``RankTerminalObserved`` from ``error`` for a spent attempt
    outside the grade path. Otherwise ``error`` stays the outcome, noted when observing or publishing failed."""
    error.add_note(describe_rank_evidence(root, expected_identity=identity))
    if not spent or state.get("grade") == "entered":
        return
    try:
        observed = _published(publish, state, failure_observation(state, root, identity, error), record_terminal)
    except Exception as failure:
        error.add_note("w5_rank_terminal_unobserved:" + type(failure).__name__)
        return
    raise observed from error
