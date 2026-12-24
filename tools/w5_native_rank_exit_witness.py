"""Issue the maintained rank-exit witness after native cleanup and terminal readback.

``issue_rank_exit_evidence`` accepts only a v1 ``ranking_complete`` terminal. ``issue_rank_terminal_evidence``
(W5 recovery spec sections 3.2 and 3.3, phase R3b) accepts only a v2 terminal with one of the four other statuses,
after the supervisor persisted the rank evidence and before any teardown. It records the exit and cleanup facts
rather than raising on them, and for ``inconclusive_floor`` it records the first failed pre-teardown floor check in
``floor_precheck``. The journal and event-chain checks run later, on the host, over the copies only
(``w5_rank_floor_journal``). No grade binder, grade plan or grading handoff accepts ``RankTerminalEvidence``.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass, fields
from hashlib import sha256
import os
from pathlib import Path
import re
from typing import Any, Protocol, cast

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, check_keys, digest_json, strict_json
from retrieval_w5_matched_authority import RankExitEvidence
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRankingTerminal
from w5_host_evidence_backing import host_evidence_identity
from w5_rank_evidence_custody import RankEvidence


class NativeRoleExit(Protocol):
    identifier: str
    image: str
    phase: str
    exit_code: int
    oom_killed: bool
    interrupted: bool


def issue_rank_exit_evidence(
    exit: NativeRoleExit, *, approved_container: tuple[str, str, str], plan: MatchedLaunchPlan,
    approved_plan_sha256: str, authority: Path, host_authority_owner: tuple[int, int], guest_uid: int,
    verify_rank_and_worker_cleanup: Callable[[], bool], observe_journal_sha256: Callable[[], str],
) -> RankExitEvidence:
    require_match((exit.identifier, exit.image, exit.phase) == approved_container
                  and type(exit.exit_code) is int and exit.exit_code == 0
                  and exit.oom_killed is False and exit.interrupted is False, "w5_native_rank_exit")
    require_match(type(plan) is MatchedLaunchPlan and plan.identity() == digest_value(approved_plan_sha256)
                  and plan.split_runtime is not None, "w5_native_rank_exit_plan")

    def verify_closed_custody() -> None:
        require_match(verify_rank_and_worker_cleanup() is True, "w5_native_rank_process_cleanup")
        require_match(host_evidence_identity(authority, guest_uid) == host_authority_owner,
                      "w5_native_rank_authority_backing")

    verify_closed_custody()
    maximum = 8192
    raw = read_member(authority, f"terminal-{approved_plan_sha256}.json", max_bytes=maximum)
    terminal = check_keys(strict_json(raw, maximum_bytes=maximum), ("schema", "mode", "stage", "report"),
                          "w5_native_rank_terminal")
    require_match(raw == canonical_bytes(terminal)
                  and terminal["schema"] == "cloe-w5-matched-ranking-terminal-v1"
                  and terminal["mode"] == plan.mode and terminal["stage"] == "cleanup",
                  "w5_native_rank_terminal")
    report = check_keys(terminal["report"], tuple(item.name for item in fields(MatchedRankingTerminal)),
                        "w5_native_rank_report")
    require_match(report["plan_sha256"] == approved_plan_sha256 and report["status"] == "ranking_complete"
                  and report["cleanup"] == "proven"
                  and all(type(report[key]) is int and report[key] == value for key, value in (
                      ("planned_slots", 72), ("ranked_slots", 64), ("refused_slots", 8),
                  )), "w5_native_rank_report")
    require_match(digest_value(report["journal_sha256"]) == digest_value(observe_journal_sha256()),
                  "w5_native_rank_journal_digest")
    verify_closed_custody()
    return RankExitEvidence(approved_plan_sha256, sha256(raw).hexdigest(), exit.exit_code, True)


TERMINAL_V1 = "cloe-w5-matched-ranking-terminal-v1"
TERMINAL_V2 = "cloe-w5-matched-ranking-terminal-v2"
WITNESS_SCHEMA = "cloe-w5-rank-terminal-witness-v1"
NON_COMPLETE = frozenset({"inconclusive_floor", "technical_failure", "inadmissible", "cleanup_unverified"})
_V2_KEYS = ("schema", "mode", "stage", "report", "preflight", "postflight", "detailed_preflight",
            "floor_conditions", "technical_conditions", "measurement_sha256")
_REPORT_KEYS = tuple(item.name for item in fields(MatchedRankingTerminal))
_STAGES = frozenset({"evaluator", "runtime", "ranking", "cleanup"})
_PREFLIGHTS = frozenset({"ready", "below_floor", "technical_failure", "inadmissible"})
_POSTFLIGHTS = frozenset({"verified", "technical_failure", "inadmissible"})
_CONDITION = re.compile(r"[FT][0-9]{1,2}_[a-z0-9_]{1,64}\Z")
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_TERMINAL_LIMIT = 16 * 1024
_RECORD_LIMIT = 16 * 1024


@dataclass(frozen=True, slots=True)
class RankTerminalEvidence:
    """The owner's digest-only witness of a non-complete v2 rank terminal and its persisted evidence."""

    plan_sha256: str
    terminal_sha256: str
    evidence_manifest_sha256: str
    commitment_sha256: str
    evaluation_sha256: str
    cases_sha256: str
    grading_sha256: str
    mode: str
    stage: str
    status: str
    cleanup: str
    planned_slots: int
    ranked_slots: int
    refused_slots: int
    journal_sha256: str | None
    preflight: str | None
    postflight: str | None
    detailed_preflight: str | None
    floor_conditions: tuple[str, ...]
    technical_conditions: tuple[str, ...]
    measurement_sha256: str | None
    exit_code: int
    oom_killed: bool
    interrupted: bool
    # True, False, or None when the cleanup check itself raised (unknown; O2 finding m7, W5REC-R9 reading J.R4).
    process_cleanup_verified: bool | None
    floor_precheck: str | None

    def record(self) -> bytes:
        return canonical_bytes({"schema": WITNESS_SCHEMA} | asdict(self) | {
            "floor_conditions": list(self.floor_conditions), "technical_conditions": list(self.technical_conditions)})


def _hex(value: object, *, nullable: bool = False) -> bool:
    return (nullable and value is None) or (type(value) is str and _HEX.fullmatch(str(value)) is not None)


def _names(value: object) -> bool:
    return (type(value) is list and all(type(name) is str and _CONDITION.fullmatch(name) for name in value)
            and value == sorted(set(value)))


def _require_v2_shape(terminal: dict[str, Any], report: dict[str, Any], code: str) -> None:
    """The exact v2 value ranges; the status mapping itself is the guest's and is re-derived for a floor only."""
    counts = ("planned_slots", "ranked_slots", "refused_slots")
    owner = report["journal_owner"]
    require_match(terminal["stage"] in _STAGES and report["status"] in NON_COMPLETE
                  and report["cleanup"] in {"proven", "unverified", "unstarted"}
                  and type(report["elapsed_ns"]) is int and report["elapsed_ns"] >= 0
                  and all(type(report[key]) is int and 0 <= report[key] <= 72 for key in counts)
                  and report["planned_slots"] == 72 and _hex(report["journal_sha256"], nullable=True)
                  and (owner is None or (type(owner) is list and len(owner) == 2
                                         and all(type(item) is int for item in owner)))
                  and terminal["preflight"] in _PREFLIGHTS | {None} and terminal["postflight"] in _POSTFLIGHTS | {None}
                  and terminal["detailed_preflight"] in _PREFLIGHTS | {None}
                  and _names(terminal["floor_conditions"]) and _names(terminal["technical_conditions"])
                  and _hex(terminal["measurement_sha256"], nullable=True), code)


def rank_terminal_schema(authority: Path, plan_sha256: str) -> object:
    """The schema a present, canonical rank terminal names, read only to route it to the matching witness."""
    raw = read_member(authority, f"terminal-{digest_value(plan_sha256)}.json", max_bytes=_TERMINAL_LIMIT)
    terminal = strict_json(raw, maximum_bytes=_TERMINAL_LIMIT)
    return terminal.get("schema") if type(terminal) is dict and raw == canonical_bytes(terminal) else None


def _floor_precheck(*, exit: NativeRoleExit, terminal: dict[str, Any], report: dict[str, Any],
                    evidence: RankEvidence, authority: Path, plan_sha256: str, grade_authority: Path,
                    assessment: Path | None, cleanup_verified: bool | None) -> str | None:
    """The first failed section 3.3 pre-teardown floor condition, or ``None``.

    The rank authority holds exactly the reservation, the rank custody envelope that ``execute_rank`` publishes
    before ranking (``native-custody-<plan>.json``) and the terminal; nothing else (ruling N10-1, spec J.7).
    """
    checks = (
        ("w5_rank_floor_exit", exit.exit_code == 0 and exit.oom_killed is False and exit.interrupted is False),
        ("w5_rank_floor_terminal", terminal["stage"] == "cleanup" and report["cleanup"] == "proven"
         and (report["planned_slots"], report["ranked_slots"], report["refused_slots"]) == (72, 0, 0)
         and terminal["preflight"] == terminal["detailed_preflight"] == "below_floor"
         and terminal["postflight"] == "verified" and bool(terminal["floor_conditions"])
         and not terminal["technical_conditions"]),
        ("w5_rank_floor_journal_absent", evidence.journal_sha256 is not None
         and report["journal_sha256"] == evidence.journal_sha256),
        ("w5_rank_floor_process_cleanup", cleanup_verified is True),
    )
    for code, passed in checks:
        if not passed:
            return code
    try:
        authority_members = sorted(os.listdir(authority))
        grade_members = os.listdir(grade_authority)
        assessment_members = None if assessment is None else os.listdir(assessment)
    except OSError:
        return "w5_rank_floor_roots_unreadable"
    if authority_members != sorted((f"reservation-{plan_sha256}.json", f"native-custody-{plan_sha256}.json",
                                    f"terminal-{plan_sha256}.json")):
        return "w5_rank_floor_rank_authority"
    if grade_members:
        return "w5_rank_floor_grade_authority"
    if assessment_members is None or assessment_members:
        return "w5_rank_floor_assessment"
    return None


def issue_rank_terminal_evidence(
    exit: NativeRoleExit, *, approved_container: tuple[str, str, str], plan: MatchedLaunchPlan,
    approved_plan_sha256: str, authority: Path, host_authority_owner: tuple[int, int], guest_uid: int,
    verify_rank_and_worker_cleanup: Callable[[], bool], evidence: RankEvidence, grade_authority: Path,
    assessment: Path | None,
) -> RankTerminalEvidence:
    """Witness a v2 non-complete terminal against its persisted copies, before any teardown."""
    require_match((exit.identifier, exit.image, exit.phase) == approved_container and type(exit.exit_code) is int
                  and type(exit.oom_killed) is bool and type(exit.interrupted) is bool, "w5_native_rank_exit")
    require_match(type(plan) is MatchedLaunchPlan and plan.identity() == digest_value(approved_plan_sha256)
                  and plan.split_runtime is not None, "w5_native_rank_exit_plan")
    require_match(host_evidence_identity(authority, guest_uid) == host_authority_owner,
                  "w5_native_rank_authority_backing")
    raw = read_member(authority, f"terminal-{approved_plan_sha256}.json", max_bytes=_TERMINAL_LIMIT)
    terminal = check_keys(strict_json(raw, maximum_bytes=_TERMINAL_LIMIT), _V2_KEYS, "w5_native_rank_terminal")
    require_match(raw == canonical_bytes(terminal) and terminal["schema"] == TERMINAL_V2
                  and terminal["mode"] == plan.mode, "w5_native_rank_terminal")
    report = check_keys(terminal["report"], _REPORT_KEYS, "w5_native_rank_report")
    require_match(report["plan_sha256"] == approved_plan_sha256, "w5_native_rank_report")
    _require_v2_shape(terminal, report, "w5_native_rank_report")
    terminal_sha256 = sha256(raw).hexdigest()
    require_match(type(evidence) is RankEvidence and evidence.plan_sha256 == approved_plan_sha256
                  and evidence.terminal_sha256 == terminal_sha256, "w5_native_rank_evidence")
    cleanup_verified: bool | None
    try:
        cleanup_verified = verify_rank_and_worker_cleanup() is True
    except Exception:
        cleanup_verified = None  # The check raised: unknown, not False; the floor is still not kept (m7).
    floor = None if report["status"] != "inconclusive_floor" else _floor_precheck(
        exit=exit, terminal=terminal, report=report, evidence=evidence, authority=authority,
        plan_sha256=approved_plan_sha256, grade_authority=grade_authority, assessment=assessment,
        cleanup_verified=cleanup_verified,
    )
    require_match(host_evidence_identity(authority, guest_uid) == host_authority_owner,
                  "w5_native_rank_authority_backing")
    require_match(sha256(read_member(authority, f"terminal-{approved_plan_sha256}.json",
                                     max_bytes=_TERMINAL_LIMIT)).hexdigest() == terminal_sha256,
                  "w5_native_rank_terminal")
    commitment = plan.commitment
    return RankTerminalEvidence(
        approved_plan_sha256, terminal_sha256, evidence.manifest_sha256, digest_json(asdict(commitment)),
        commitment.evaluation_sha256, commitment.cases_sha256, commitment.grading_sha256, plan.mode,
        terminal["stage"], report["status"], report["cleanup"], report["planned_slots"], report["ranked_slots"],
        report["refused_slots"], report["journal_sha256"], terminal["preflight"], terminal["postflight"],
        terminal["detailed_preflight"], tuple(terminal["floor_conditions"]), tuple(terminal["technical_conditions"]),
        terminal["measurement_sha256"], exit.exit_code, exit.oom_killed, exit.interrupted, cleanup_verified, floor,
    )


def parse_rank_terminal_witness(raw: object) -> RankTerminalEvidence:
    """The canonical witness record, re-validated field by field; it never names a complete terminal."""
    require_match(type(raw) is bytes and len(raw) <= _RECORD_LIMIT, "w5_rank_terminal_witness")
    names = tuple(item.name for item in fields(RankTerminalEvidence))
    raw = cast(bytes, raw)
    value = check_keys(strict_json(raw, maximum_bytes=_RECORD_LIMIT), ("schema", *names), "w5_rank_terminal_witness")
    require_match(raw == canonical_bytes(value) and value["schema"] == WITNESS_SCHEMA, "w5_rank_terminal_witness")
    terminal = {key: value[key] for key in ("stage", "preflight", "postflight", "detailed_preflight",
                                            "floor_conditions", "technical_conditions", "measurement_sha256")}
    report = {key: value[key] for key in ("status", "cleanup", "planned_slots", "ranked_slots", "refused_slots",
                                          "journal_sha256")} | {"elapsed_ns": 0, "journal_owner": None}
    _require_v2_shape(terminal, report, "w5_rank_terminal_witness")
    require_match(all(_hex(value[key]) for key in ("plan_sha256", "terminal_sha256", "evidence_manifest_sha256",
                                                    "evaluation_sha256", "cases_sha256", "grading_sha256"))
                  and type(value["commitment_sha256"]) is str and value["commitment_sha256"].startswith("sha256:")
                  and _hex(value["commitment_sha256"].removeprefix("sha256:"))
                  and value["mode"] in {"synthetic", "held_out"} and type(value["exit_code"]) is int
                  and all(type(value[key]) is bool for key in ("oom_killed", "interrupted"))
                  and (value["process_cleanup_verified"] is None or type(value["process_cleanup_verified"]) is bool)
                  and (value["floor_precheck"] is None
                       or (type(value["floor_precheck"]) is str and value["status"] == "inconclusive_floor"
                           and re.fullmatch(r"w5_rank_floor_[a-z_]{1,40}", value["floor_precheck"]) is not None)),
                  "w5_rank_terminal_witness")
    return RankTerminalEvidence(**{key: value[key] for key in names} | {
        "floor_conditions": tuple(value["floor_conditions"]),
        "technical_conditions": tuple(value["technical_conditions"]),
    })
