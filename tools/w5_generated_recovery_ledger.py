"""Generated reservation and recovery ledgers for generated diagnostics (ADR 0244; recovery spec section 5.4).

NATIVE10-C, R5b and R6 tests and R7's wiring meet the section 5.4 preconditions in generated form: a fresh
reservation ledger holding ``primary-<Pg>.json`` (written by the existing ``reserve_primary``), and a fresh
recovery ledger holding three O0 records, any superseding records, and disposition-1, every one written through
the validating writer. Values are deterministic digests of the generated cohort. There is no precondition bypass.

``extend_generated_ledger`` and ``complete_generated_attempt_2`` add the section 7.4 records (R4c) to such a
ledger, again only through the validating writer. Since R6 the attempt 2 terminal is a parsed record;
``write_generated_attempt_2_terminal`` places a generated one, through the same writer, for callers that do not run
the successor launcher itself.

``write_generated_diagnostic`` (R5b) writes the next parseable generated diagnostic, complete or incomplete, on a
given H, through the section 5.4 entry point (``record_diagnostic``), so it meets every precondition a real one
meets. Its measurement is fixed: a below-floor ``P_old`` from the at-most-one clause on one zero-entry measured
file, with no section 4 condition held. A review written here takes its ``head`` from the
diagnostics it cites, so section 7.4.5 holds.
"""

from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
from typing import Any

from retrieval_w5_matched_inputs import require_match
from w5_heldout_authority_channel import private_authority_backing
from w5_preflight_diagnostic_output import (
    CONDITIONS, EXCLUSION_CATEGORIES, MEASUREMENT_SCHEMA, PUBLICATION_FIELDS, PUBLICATION_INPUTS_FIELDS,
    T3_REFUSAL_CODES, diagnostic_record,
)
from w5_heldout_primary_reservation import reserve_primary
from w5_rank_terminal_observation import RankTerminalObservation
from w5_recovery_attempt_2_terminal import attempt_2_terminal_record
from w5_preflight_diagnostic_state import diagnostic_preconditions, record_diagnostic
from w5_recovery_ledger import load_recovery_ledger, refuse_qualification_home, write_recovery_record
from w5_recovery_records import (
    ATTEMPT_1_RECORD, ATTEMPT_2_DISPOSITION, ATTEMPT_2_DISPOSITION_SCHEMA, ATTEMPT_2_REVIEW, ATTEMPT_2_REVIEW_SCHEMA,
    ATTEMPT_2_TERMINAL, BRANCHES, CANDIDATE_COMMIT, DISPOSITION_1, EXPOSURE_CLASSES, INCOMPLETE_TECHNICAL, LAUNCHER,
    MAX_SUPERSESSIONS, O0_KINDS, O0_SCHEMAS, PROVENANCE, DISPOSITION_SCHEMA, TERMINAL_DISPOSITION,
    TERMINAL_DISPOSITION_SCHEMA, attempt_2_label, decision_name, o0_name, reservation_slot, review_name,
    successor_slot,
)
from w5_recovery_review import COMMON_DEFECT_CODES, DECISION_SCHEMA, REVIEW_SCHEMA


@dataclass(frozen=True, slots=True)
class GeneratedLedgers:
    reservation_identity: tuple[int, int]
    recovery_identity: tuple[int, int]
    primary_sha256: str
    o0_sha256: Mapping[str, str]
    disposition_1_sha256: str | None


def _value(cohort_sha256: str, label: str) -> str:
    return hashlib.sha256(f"cloe-w5-generated-recovery-ledger\n{label}\n{cohort_sha256}\n".encode("ascii")).hexdigest()


def _o0_record(kind: str, cohort_sha256: str, plan: str) -> dict[str, object]:
    terminal = _value(cohort_sha256, "terminal")
    body: dict[str, object]
    if kind == LAUNCHER:
        body = {"launcher_sha256": _value(cohort_sha256, "launcher"),
                "run_record_sha256": _value(cohort_sha256, "run-record"),
                "exported_members": [{"member": f"shared-rank-authority/terminal-{plan}.json", "sha256": terminal}],
                "supervisor_removed": True, "residual_journal": "none"}
    elif kind == PROVENANCE:
        body = {"approval_pin_sha256": plan, "terminal_name_sha256": plan, "report_plan_sha256": plan,
                "matched": True, "run_record_names_approved_image": True, "run_record_names_approved_wheel": True}
    else:
        body = {"scanned_member_sha256s": sorted([terminal, _value(cohort_sha256, "outbox")]),
                "class_counts": dict.fromkeys(EXPOSURE_CLASSES, 0)}
    return {"schema": O0_SCHEMAS[kind], **body}


def _fresh(root: Path) -> tuple[int, int]:
    require_match(isinstance(root, Path), "w5_generated_recovery_root")
    refuse_qualification_home(root)
    backing = private_authority_backing(root)
    require_match(not os.listdir(root), "w5_generated_recovery_root_not_empty")
    return backing.identity


def build_generated_ledgers(
    reservation_root: Path, recovery_root: Path, *, cohort_sha256: str,
    supersessions: Mapping[str, int] | None = None, disposition_1: bool = True,
) -> GeneratedLedgers:
    """Populate two fresh, private, separate roots; ``supersessions`` maps an O0 kind to its count (0 to 3)."""
    counts = dict(supersessions or {})
    require_match(set(counts) <= set(O0_KINDS) and all(type(value) is int and 0 <= value <= MAX_SUPERSESSIONS
                                                       for value in counts.values()), "w5_generated_supersessions")
    reservation, recovery = _fresh(reservation_root), _fresh(recovery_root)
    require_match(not private_authority_backing(reservation_root).overlaps(private_authority_backing(recovery_root)),
                  "w5_generated_recovery_root_overlap")
    primary = reserve_primary(
        reservation_root, ledger_identity=reservation, cohort_sha256=cohort_sha256,
        decision_sha256="sha256:" + _value(cohort_sha256, "decision"),
        runtime_sha256="sha256:" + _value(cohort_sha256, "runtime"),
    )
    require_match(sorted(os.listdir(reservation_root)) == [reservation_slot(cohort_sha256)],
                  "w5_generated_reservation_census")
    plan = _value(cohort_sha256, "plan")
    latest: dict[str, str] = {}
    for kind in O0_KINDS:
        record = _o0_record(kind, cohort_sha256, plan)
        latest[kind] = write_recovery_record(recovery_root, o0_name(kind, cohort_sha256), record,
                                             identity=recovery, cohort_sha256=cohort_sha256)
        for index in range(1, counts.get(kind, 0) + 1):
            superseding = {**record, "supersedes_sha256": latest[kind], "reason": f"generated correction {index}"}
            latest[kind] = write_recovery_record(recovery_root, o0_name(kind, cohort_sha256, index), superseding,
                                                 identity=recovery, cohort_sha256=cohort_sha256)
    first = None
    if disposition_1:
        refs = {kind: {"name": o0_name(kind, cohort_sha256, counts.get(kind, 0)), "sha256": latest[kind]}
                for kind in O0_KINDS}
        first = write_recovery_record(recovery_root, DISPOSITION_1, {
            "schema": DISPOSITION_SCHEMA, "reservation_slot": reservation_slot(cohort_sha256),
            "candidate_commit": CANDIDATE_COMMIT, "attempt_record": ATTEMPT_1_RECORD,
            "classification": INCOMPLETE_TECHNICAL, "exposure": "none", "o0_records": refs,
        }, identity=recovery, cohort_sha256=cohort_sha256)
    return GeneratedLedgers(reservation, recovery, primary, latest, first)


def generated_head(cohort_sha256: str, label: str = "head") -> dict[str, str]:
    """A deterministic generated H ``{commit, tree}``; a different ``label`` stands for a superseded or later H."""
    return {"commit": _value(cohort_sha256, f"{label}-commit")[:40], "tree": _value(cohort_sha256, f"{label}-tree")[:40]}


def generated_measurement(cohort_sha256: str) -> dict[str, Any]:
    """A valid section 5.3 measurement: 23 single-entry and one zero-entry measured file, 24 queries, P_old clause 3."""
    conditions: dict[str, Any] = {name: {"held": False, "count": 0} for name in CONDITIONS}
    conditions["F9_model_text"] = {"held": False}
    conditions["F6_document_records"]["count"] = 24
    conditions["F7_combined_records"]["count"] = 48
    conditions["T5_query_census"]["count"] = 24
    return {
        "schema": MEASUREMENT_SCHEMA, "commitment_sha256": _value(cohort_sha256, "commitment"),
        "publication": {name: _value(cohort_sha256, name) for name in PUBLICATION_FIELDS},
        "measurement_sha256": _value(cohort_sha256, "measurement"),
        "conditions": conditions, "t3_codes": dict.fromkeys(T3_REFUSAL_CODES, 0), "t3_scope_only": 0,
        "disclosures": {
            "files": 24, "eligible_files": 24, "public_bindings": 2, "bindings_without_eligible": 0,
            "lexical_table": {"zero": {"with_fit": 1, "without_fit": 0}, "one": {"with_fit": 23, "without_fit": 0},
                              "many": {"with_fit": 0, "without_fit": 0}},
            "exclusions": dict.fromkeys(EXCLUSION_CATEGORIES, 0), "gap": 0, "gap_covered": 0, "g4_fileless": 0,
            "zero_entry_measured": 1, "zero_entry_unmeasured": 0, "truncated": False,
        },
        "request_caps_passed": True, "p_old": {"verdict": "below_floor", "clauses": [i == 3 for i in range(10)]},
        "query_records": 24,
    }


def generated_diagnostic(
    cohort_sha256: str, index: int, *, head: Mapping[str, str] | None = None, cause: str | None = None,
) -> dict[str, Any]:
    """Diagnostic ``index`` as the controller would record it: complete unless an incomplete ``cause`` is given."""
    head = dict(head or generated_head(cohort_sha256))
    return diagnostic_record(
        generated_measurement(cohort_sha256) if cause is None else None, index=index,
        cohort_sha256=cohort_sha256.removeprefix("sha256:"),
        commitment_sha256=_value(cohort_sha256, "commitment"), plan_sha256=_value(cohort_sha256, f"plan-{index}"),
        envelope_sha256=_value(cohort_sha256, "diagnostic-envelope"), head_commit=head["commit"],
        head_tree=head["tree"], query_attempt_id=f"w5-generated-diagnostic-query-{index}",
        publication_inputs={name: _value(cohort_sha256, name) for name in PUBLICATION_INPUTS_FIELDS},
        incomplete_cause=cause,
    )


def write_generated_diagnostic(
    reservation_root: Path, recovery_root: Path, *, reservation_identity: tuple[int, int],
    recovery_identity: tuple[int, int], cohort_sha256: str, head: Mapping[str, str] | None = None,
    cause: str | None = None,
) -> str:
    """Write the next ``w5r-diagnostic-<n>-<Dn>.json`` and return its digest (hex).

    It goes through the section 5.4 entry point, ``record_diagnostic``, so a generated diagnostic meets every
    precondition a real one does (reservation slots included); there is no test-only bypass.
    """
    roots: dict[str, Any] = {
        "reservation_root": reservation_root, "reservation_identity": reservation_identity,
        "recovery_root": recovery_root, "recovery_identity": recovery_identity, "cohort_sha256": cohort_sha256,
    }
    index = diagnostic_preconditions(**roots)
    return record_diagnostic(generated_diagnostic(cohort_sha256, index, head=head, cause=cause), **roots)


_COMPARED = ("head", "p_old_verdict", "conditions", "disclosures", "request_caps_passed", "measurement_sha256")


def _review(cohort_sha256: str, branch: str, first: str, diagnostics: list[dict[str, str]],
            head: Mapping[str, str] | None) -> dict[str, Any]:
    """Review 1 reaching ``branch``: (a) a misfired at-most-one clause, (b) F5, (c) T3, (d), (e) a late O0 error."""
    pair = branch in ("a", "b", "c")
    rule = ["R_lexical_entries_exactly_one"] if branch == "a" else []
    return {
        "schema": REVIEW_SCHEMA, "index": 1, "disposition_1_sha256": first, "diagnostics": diagnostics if pair else [],
        "comparison": dict.fromkeys(_COMPARED, True) | {"p_old_clauses": [True] * 10} if pair else None,
        "p_old": {"verdict": "below_floor", "clauses": [index == 3 for index in range(10)]} if pair else None,
        "classification": {"floor": ["F5_multi_entry_file"] if branch == "b" else [],
                           "technical": ["T3_lexical_scope"] if branch == "c" else []} if pair else None,
        "request_caps_passed": True if pair else None,
        "disclosures": {"gap": 0, "gap_covered": 0, "zero_entry_measured": 1, "zero_entry_unmeasured": 0}
        if pair else None,
        "attributions": [{"subject": 3, "ruling": "T6"}] if branch == "a" else [], "branch": branch,
        "cause": "o0_error_after_disposition_1" if branch == "e" else None,
        "defect_codes": sorted([*COMMON_DEFECT_CODES, *rule]),
        "expected_measurement_sha256": _value(cohort_sha256, "measurement") if pair else None,
        "head": dict(head) if pair and head is not None else None,
    }


def _ref(name: str, digest: str) -> dict[str, str]:
    return {"name": name, "sha256": digest}


def extend_generated_ledger(
    recovery_root: Path, *, identity: tuple[int, int], cohort_sha256: str, branch: str,
) -> dict[str, str]:
    """Write review 1 for ``branch`` and the record it leads to; return each written member's digest.

    The ledger holds disposition-1 and no review. Branches (c), (d) and (e) end in the terminal disposition (O6),
    citing every present diagnostic; (c) needs exactly two present. Branches (a) and (b) need exactly two, and end in
    the decision; ``complete_generated_attempt_2`` continues once the caller has placed the attempt 2 terminal.
    """
    require_match(branch in BRANCHES, "w5_generated_recovery_branch")
    ledger = load_recovery_ledger(recovery_root, identity=identity, cohort_sha256=cohort_sha256)
    first = ledger.disposition_1
    require_match(first is not None and not ledger.reviews, "w5_generated_recovery_extension_state")
    assert first is not None
    present = [_ref(item.name.name, item.sha256) for item in ledger.diagnostics]
    require_match(len(present) == 2 or branch in ("d", "e"), "w5_generated_recovery_diagnostics")
    head = ledger.diagnostics[-1].record["head"] if ledger.diagnostics and ledger.diagnostics[-1].record else None
    review = _review(cohort_sha256, branch, first.sha256, present, head)
    digests = {review_name(1): write_recovery_record(recovery_root, review_name(1), review, identity=identity,
                                                     cohort_sha256=cohort_sha256)}
    review_ref = _ref(review_name(1), digests[review_name(1)])
    if branch in ("c", "d", "e"):
        name, record = TERMINAL_DISPOSITION, {
            "schema": TERMINAL_DISPOSITION_SCHEMA, "reservation_slot": reservation_slot(cohort_sha256),
            "previous": _ref(DISPOSITION_1, first.sha256), "review": review_ref, "diagnostics": present,
            "branch": branch, "cause": review["cause"], "classification": review["classification"],
            "defect_codes": review["defect_codes"], "reviewed_outcome": INCOMPLETE_TECHNICAL, "exposure": "none",
            "maintainer_decision_sha256": _value(cohort_sha256, "maintainer-decision") if branch == "e" else None,
        }
    else:
        name, record = decision_name(cohort_sha256), {
            "schema": DECISION_SCHEMA, "index": 1, "reservation_slot": reservation_slot(cohort_sha256),
            "disposition_1_sha256": first.sha256, "branch": branch, "review": review_ref, "diagnostics": present,
            "defect_codes": review["defect_codes"], "floor_conditions": review["classification"]["floor"],
            "expected_measurement_sha256": review["expected_measurement_sha256"], "head": review["head"],
        }
    digests[name] = write_recovery_record(recovery_root, name, record, identity=identity, cohort_sha256=cohort_sha256)
    return digests


def generated_attempt_2_observation(cohort_sha256: str, status: str,
                                    floor_conditions: tuple[str, ...] = ()) -> RankTerminalObservation:
    """A generated observation for ``status``: complete 72/64/8, a kept floor 72/0/0, else a counted 72/0/72."""
    plan, terminal, journal = (_value(cohort_sha256, label) for label in ("attempt-2-plan", "attempt-2-terminal",
                                                                          "attempt-2-journal"))
    manifest = _value(cohort_sha256, "evidence-manifest")
    if status == "ranking_complete":
        return RankTerminalObservation(status, None, plan, terminal, manifest, journal, 72, 64, 8, (), (), None,
                                       "ranks_produced_unopened")
    if status == "inconclusive_floor":
        return RankTerminalObservation(status, None, plan, terminal, manifest, journal, 72, 0, 0,
                                       tuple(floor_conditions), (), _value(cohort_sha256, "attempt-2-measurement"),
                                       "none")
    return RankTerminalObservation(status, None, plan, terminal, manifest, None, 72, 0, 72, (),
                                   ("T4_generated_technical",), None, "none")


def write_generated_attempt_2_terminal(
    recovery_root: Path, *, identity: tuple[int, int], cohort_sha256: str, status: str | None = None,
    observation: RankTerminalObservation | None = None,
) -> str:
    """Place the attempt 2 terminal after the decision, through the validating writer; return its digest (hex).

    Without ``status`` or ``observation`` it is the outcome the decision's branch expects: a complete ranking under
    (a) (written at the grade approval, ruling H6) or the decision's floor under (b).
    """
    ledger = load_recovery_ledger(recovery_root, identity=identity, cohort_sha256=cohort_sha256)
    decision = ledger.decision
    require_match(decision is not None and decision.record is not None, "w5_generated_attempt_2_decision_missing")
    assert decision is not None and decision.record is not None
    if observation is None:
        expected = "ranking_complete" if decision.record["branch"] == "a" else "inconclusive_floor"
        observation = generated_attempt_2_observation(cohort_sha256, status or expected,
                                                      tuple(decision.record["floor_conditions"]))
    return write_recovery_record(recovery_root, ATTEMPT_2_TERMINAL, generated_attempt_2_terminal(
        cohort_sha256, observation), identity=identity, cohort_sha256=cohort_sha256)


def generated_attempt_2_terminal(cohort_sha256: str, observation: RankTerminalObservation) -> dict[str, Any]:
    """The validated attempt 2 terminal record for ``observation`` (written at the grade approval only if complete)."""
    written_at = "grade_approval" if observation.observed_status == "ranking_complete" else "after_teardown"
    rank = None if observation.plan_sha256 is None else _value(cohort_sha256, "attempt-2-rank")
    return attempt_2_terminal_record(observation, rank_observation_sha256=rank, written_at=written_at)


def complete_generated_attempt_2(
    recovery_root: Path, *, identity: tuple[int, int], cohort_sha256: str, disposition: bool = True,
) -> dict[str, str]:
    """After the decision and the attempt 2 terminal, write O8 and (unless told not to) O9.

    O8 takes the terminal's status, manifest and exposure (raised to ranks produced and unopened for a complete
    ranking, in D2). It keeps a complete ranking or a floor, and lowers every other status to incomplete_technical.
    O9 takes its label from the section 7.4.4 rules.
    """
    ledger = load_recovery_ledger(recovery_root, identity=identity, cohort_sha256=cohort_sha256)
    decision, terminal, first = ledger.decision, ledger.member(ATTEMPT_2_TERMINAL), ledger.disposition_1
    require_match(decision is not None and terminal is not None and first is not None,
                  "w5_generated_attempt_2_terminal_missing")
    assert decision is not None and decision.record is not None and terminal is not None and first is not None
    assert terminal.record is not None
    observed = terminal.record["observed_status"]
    outcome = observed if observed in ("ranking_complete", "inconclusive_floor") else INCOMPLETE_TECHNICAL
    exposure = terminal.record["exposure"]
    decision_ref = _ref(decision.name.name, decision.sha256)
    digests = {ATTEMPT_2_REVIEW: write_recovery_record(recovery_root, ATTEMPT_2_REVIEW, {
        "schema": ATTEMPT_2_REVIEW_SCHEMA, "decision": decision_ref,
        "attempt_2_terminal": _ref(ATTEMPT_2_TERMINAL, terminal.sha256), "observed_status": observed,
        "deployment": "D2", "evidence_manifest_sha256": terminal.record["evidence_manifest_sha256"],
        "launcher_export_record_sha256": _value(cohort_sha256, "launcher-export"), "evidence_checks_passed": True,
        "reviewed_outcome": outcome, "exposure": exposure, "o0_error_after_decision": False,
    }, identity=identity, cohort_sha256=cohort_sha256)}
    if not disposition:
        return digests
    label, w5_outcome, maintainer_decides = attempt_2_label(outcome, False)
    digests[ATTEMPT_2_DISPOSITION] = write_recovery_record(recovery_root, ATTEMPT_2_DISPOSITION, {
        "schema": ATTEMPT_2_DISPOSITION_SCHEMA, "reservation_slot": successor_slot(cohort_sha256),
        "previous": _ref(DISPOSITION_1, first.sha256), "review": _ref(ATTEMPT_2_REVIEW, digests[ATTEMPT_2_REVIEW]),
        "decision": decision_ref, "head": decision.record["head"], "reviewed_outcome": outcome, "exposure": exposure,
        "label": label, "w5_outcome": w5_outcome, "maintainer_decides": maintainer_decides,
    }, identity=identity, cohort_sha256=cohort_sha256)
    return digests
