"""Qualify the held-out wire for the fabricated cohort under one disposable qualification home.

The operational caller refuses any path under a home carrying ``QUALIFICATION_HOME_MARKER``. A separate
test observer, never a flag on an owner, may fail the run either by interrupting the ownership-verified
rank after its reservation is visible (before observer creation) or by refusing the grade approval after
the read-only observer was admitted.
"""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import subprocess
from typing import Any, Literal

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from w5_heldout_authority_channel import private_authority_backing
from w5_heldout_cohort_markers import QUALIFICATION_HOME_MARKER
from w5_heldout_qualification_diagnostic import diagnostic_reason, failure_cause, progress_stage
from w5_heldout_study_scope import ScopeClosure, StudyScopeCloser
from w5_native_postgres_admission import LABEL
from w5_native_qualification_owner import QualificationApproval, run_generated_native_qualification

_MARKER_BYTES = b"cloe-w5-heldout-qualification-home-v1\n"
_RANK_NAME = re.compile(r"/cloe-w5-rank-[0-9a-f]{32}\Z")
_GUEST_NAME = re.compile(r"/cloe-w5-(?:rank|grade|model)-[0-9a-f]{32}\Z")
_ID = re.compile(r"[0-9a-f]{64}\Z")
_IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
INTERRUPTED = "matched_input:w5_heldout_qualification_observer_interrupt"
# The qualification bundle's reviewed failure-point selection; the operational caller refuses the key.
QUALIFICATION_FAILURE_POINTS = ("before_observer", "after_observer")
# The exact refusal each point must produce: the observer's refused model admission surfaces through the
# shared admission's ``code + "_approval"``, and the refused grade approval raises ``INTERRUPTED`` itself.
EXPECTED_REFUSALS = {
    "before_observer": "matched_input:w5_qualification_model_approval",
    "after_observer": INTERRUPTED,
}
FAILURE_SCHEMA = "cloe-w5-heldout-qualification-failure-v1"
_CODE = re.compile(r"(?:matched_input:)?w5_[a-z0-9_]{1,120}\Z")
FAILURE_SCOPE = "matched_input:w5_heldout_qualification_failure_scope"
FAILURE_REFUSAL = "matched_input:w5_heldout_qualification_failure_refusal"
# The grade guest's staged program members; the released controls are written only after grade approval.
GRADE_PROGRAM_MEMBERS = frozenset({"role-source-manifest.json", "role-runtime.json"})


@dataclass(frozen=True, slots=True)
class QualificationHome:
    root: Path
    ledger: Path
    approvals: Path
    identity: tuple[int, int]


def create_qualification_home(root: Path) -> QualificationHome:
    """Create a fresh private home whose marker the operational caller refuses."""
    require_match(isinstance(root, Path) and root.is_absolute() and not os.path.lexists(root)
                  and root.parent.resolve(strict=True) == root.parent, "w5_heldout_qualification_home_path")
    root.mkdir(mode=0o700)
    descriptor = os.open(root / QUALIFICATION_HOME_MARKER, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        os.write(descriptor, _MARKER_BYTES)
    finally:
        os.close(descriptor)
    for name in ("ledger", "approvals"):
        (root / name).mkdir(mode=0o700)
    return QualificationHome(root, root / "ledger", root / "approvals", private_authority_backing(root).identity)


def verify_home(home: QualificationHome) -> None:
    require_match(type(home) is QualificationHome and private_authority_backing(home.root).identity == home.identity,
                  "w5_heldout_qualification_home")
    marker = os.stat(home.root / QUALIFICATION_HOME_MARKER, follow_symlinks=False)
    require_match(stat.S_ISREG(marker.st_mode) and (home.root / QUALIFICATION_HOME_MARKER).read_bytes() == _MARKER_BYTES,
                  "w5_heldout_qualification_home_marker")
    for path in (home.ledger, home.approvals):
        require_match(path.parent == home.root, "w5_heldout_qualification_home")
        private_authority_backing(path)


def bind_docker_interrupt(docker: Path, socket: Path, *, run=subprocess.run) -> Callable[[str], None]:
    """Deliver SIGINT to one exact container through the selected local endpoint."""
    require_match(isinstance(docker, Path) and docker.is_absolute() and isinstance(socket, Path)
                  and socket.is_absolute(), "w5_heldout_qualification_endpoint")

    def interrupt(identifier: str) -> None:
        require_match(type(identifier) is str and _ID.fullmatch(identifier) is not None, "w5_engine_identifier")
        result = run((str(docker), "--host", "unix://" + str(socket), "container", "kill", "--signal", "INT",
                      identifier), stdin=subprocess.DEVNULL, capture_output=True, timeout=35, check=False)
        require_match(result.returncode == 0 and result.stdout.decode("ascii", "replace").strip() == identifier,
                      "w5_heldout_qualification_signal")

    return interrupt


@dataclass(slots=True)
class RankInterruptionObserver:
    """Separate test observer; the operational caller never constructs or accepts one."""

    point: Literal["before_observer", "after_observer"]
    engine: Mapping[str, Callable[..., Any]]
    phase: str
    image: str
    rank_authority: Path
    signal_rank: Callable[[str], None]
    events: list[tuple[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        require_match(self.point in ("before_observer", "after_observer") and type(self.phase) is str
                      and type(self.image) is str and _IMAGE.fullmatch(self.image) is not None,
                      "w5_heldout_qualification_observer")

    def _reservation(self, plan: str) -> bytes:
        raw = read_member(self.rank_authority, f"reservation-{plan}.json", max_bytes=4096)
        require_match(raw == canonical_bytes({"schema": "cloe-w5-matched-reservation-v1", "plan_sha256": plan,
                                              "mode": "held_out", "planned_slots": 72}),
                      "w5_heldout_qualification_reservation")
        return raw

    def _owned_rank(self) -> tuple[str, int]:
        owned = []
        for identifier in sorted(self.engine["census"]()):
            item = self.engine["inspect"](identifier)
            labels = (item.get("Config") or {}).get("Labels") or {}
            if labels.get(LABEL) == self.phase and _RANK_NAME.fullmatch(str(item.get("Name", ""))):
                owned.append((identifier, item))
        require_match(len(owned) == 1, "w5_heldout_qualification_rank_owner")
        identifier, item = owned[0]
        state: dict[str, Any] = item.get("State") or {}
        pid: Any = state.get("Pid")
        require_match(item.get("Id") == identifier and item.get("Image") == self.image
                      and state.get("Running") is True and state.get("Status") == "running"
                      and type(pid) is int and pid > 1, "w5_heldout_qualification_rank_owner")
        return identifier, pid

    def interrupt(self, rank_sha256: str) -> str:
        """Signal only the verified rank, and only after its held-out reservation is visible."""
        require_match(not self.events, "w5_heldout_qualification_observer_replay")
        plan = digest_value(rank_sha256)
        reservation = self._reservation(plan)
        identifier, pid = self._owned_rank()
        require_match(self._owned_rank() == (identifier, pid) and self._reservation(plan) == reservation,
                      "w5_heldout_qualification_rank_drift")
        self.signal_rank(identifier)
        self.events.append(("interrupted", identifier))
        return sha256(reservation).hexdigest()

    def admit_model(self, approve_model: Callable[[str, str], bool]) -> Callable[[str, str], bool]:
        def admit(rank_sha256: str, request_sha256: str) -> bool:
            if self.point == "before_observer":
                self.interrupt(rank_sha256)
                return False
            return approve_model(rank_sha256, request_sha256)

        return admit

    def admit_grade(self, approve_grade: Callable[[str, str, str], str]) -> Callable[[str, str, str], str]:
        def admit(plan: str, terminal: str, database: str) -> str:
            if self.point == "after_observer":
                require_match(not self.events, "w5_heldout_qualification_observer_replay")
                digest_value(plan)
                # Record the verified terminal digest so the failure check can prove it stayed intact.
                self.events.append(("grade_refused", digest_value(terminal)))
                raise ValueError(INTERRUPTED)
            return approve_grade(plan, terminal, database)

        return admit


def run_heldout_qualification(*, home: QualificationHome, observer: RankInterruptionObserver | None,
                              approve_runtime: Callable[..., QualificationApproval], **qualification: Any):
    """Drive the shared held-out binders with custody and approvals confined to the disposable home."""
    verify_home(home)
    require_match(observer is None or type(observer) is RankInterruptionObserver, "w5_heldout_qualification_observer")

    def approve(observation):
        approval = approve_runtime(observation)
        require_match(type(approval) is QualificationApproval and approval.ledger == home.ledger
                      and approval.approval_root == home.approvals, "w5_heldout_qualification_custody")
        verify_home(home)
        if observer is None:
            return approval
        return replace(approval, approve_model=observer.admit_model(approval.approve_model),
                       approve_grade=observer.admit_grade(approval.approve_grade))

    result = run_generated_native_qualification(approve_runtime=approve, **qualification)
    verify_home(home)
    return result


@dataclass(frozen=True, slots=True)
class QualificationFailure:
    reservation_sha256: str
    terminal_sha256: str
    scope: ScopeClosure


_FAILURE_STATUSES = ("technical_failure", "cleanup_unverified")
# A ranking_complete terminal keeps v1; every other status is v2 (W5 recovery spec section 3.1).
_TERMINAL_V1 = "cloe-w5-matched-ranking-terminal-v1"
# The rank terminal's read limit, equal to the witness's and the custody copy's (O2 finding m6, W5REC-R9).
_TERMINAL_LIMIT = 16 * 1024
_TERMINAL_V2 = "cloe-w5-matched-ranking-terminal-v2"
_TERMINAL_V1_KEYS = frozenset({"schema", "mode", "stage", "report"})
_TERMINAL_V2_KEYS = _TERMINAL_V1_KEYS | {"preflight", "postflight", "detailed_preflight", "floor_conditions",
                                         "technical_conditions", "measurement_sha256"}


def _verify_rank_terminal(rank_authority: Path, plan: str, observer: RankInterruptionObserver) -> str:
    """Require the rank terminal both failure points must leave intact, bound to the observer's view."""
    raw = read_member(rank_authority, f"terminal-{plan}.json", max_bytes=_TERMINAL_LIMIT)
    terminal = strict_json(raw, maximum_bytes=_TERMINAL_LIMIT)
    require_match(type(terminal) is dict and raw == canonical_bytes(terminal) and "schema" in terminal
                  and type(terminal.get("report")) is dict
                  and ((terminal["schema"] == _TERMINAL_V1 and set(terminal) == _TERMINAL_V1_KEYS
                        and terminal["report"].get("status") == "ranking_complete")
                       or (terminal["schema"] == _TERMINAL_V2 and set(terminal) == _TERMINAL_V2_KEYS
                           and terminal["report"].get("status") != "ranking_complete"))
                  and terminal["mode"] == "held_out"
                  and terminal["report"].get("plan_sha256") == plan, "w5_heldout_qualification_terminal")
    report = terminal["report"]
    digest = sha256(raw).hexdigest()
    if observer.point == "before_observer":
        # An interrupt before model admission must not let the rank finish or rank any slot.
        require_match(report.get("status") in _FAILURE_STATUSES and report.get("ranked_slots") == 0,
                      "w5_heldout_qualification_terminal_status")
    else:
        require_match(observer.events[:1] == [("grade_refused", digest)], "w5_heldout_qualification_terminal_drift")
    return digest


def verify_qualification_failure(
    *, home: QualificationHome, rank_sha256: str, rank_authority: Path, grade_controls: Path,
    grade_authority: Path, assessment: Path, census: Callable[[], set[str]], inspect: Callable[[str], dict],
    database: str, phase: str, observer: RankInterruptionObserver, scope: ScopeClosure | None,
) -> QualificationFailure:
    """After either failure: spent record kept, no grade plan or output, catalog and observer login queried absent.

    ``scope`` is the owner's direct closure observation, recorded by its scope closer while the database
    container still ran; a missing record refuses.
    """
    verify_home(home)
    spent = sorted(os.listdir(home.ledger))
    require_match(len(spent) == 1 and spent[0].startswith("primary-"), "w5_heldout_qualification_spent_record")
    record = read_member(home.ledger, spent[0], max_bytes=4096)
    require_match(strict_json(record, maximum_bytes=4096).get("schema") == "cloe-w5-primary-reservation-v1",
                  "w5_heldout_qualification_spent_record")
    plan = digest_value(rank_sha256)
    require_match(len(observer.events) == 1, "w5_heldout_qualification_observer_signal")
    observer._reservation(plan)
    terminal = _verify_rank_terminal(rank_authority, plan, observer)
    # Grade controls are written only after approval, so neither failure point may leave a grade plan.
    require_match(not os.path.lexists(grade_controls / "grade-plan.json")
                  and set(os.listdir(grade_controls)) <= GRADE_PROGRAM_MEMBERS, "w5_heldout_qualification_grade_plan")
    require_match(not any(assessment.iterdir()) and not any(grade_authority.iterdir()),
                  "w5_heldout_qualification_grade_output")
    require_match(type(scope) is ScopeClosure and scope.catalog_absent is True and scope.observer_absent is True
                  and scope.logins_absent is True, "w5_heldout_qualification_scope")
    assert scope is not None
    # The closer reads the observer's login flag once, just before it drops the roles. Grade approval is asked
    # only after the observer was enabled and verified, and nothing disables it before closure, so an
    # after_observer failure must show it enabled and a before_observer failure must show it disabled.
    require_match(scope.observer_was_login is (observer.point == "after_observer"),
                  "w5_heldout_qualification_observer_login")
    current = census()
    require_match(database not in current, "w5_heldout_qualification_database_scope")
    for identifier in sorted(current):
        item = inspect(identifier)
        labels = (item.get("Config") or {}).get("Labels") or {}
        require_match(labels.get(LABEL) != phase and _GUEST_NAME.fullmatch(str(item.get("Name", ""))) is None,
                      "w5_heldout_qualification_guest_residue")
    return QualificationFailure(sha256(record).hexdigest(), terminal, scope)


def run_failure_point_qualification(
    point: Literal["before_observer", "after_observer"], *, home: QualificationHome, fixture, engine: Mapping[str, Callable[..., Any]], docker: Path,
    socket: Path, image: str, phase: str, close_scope: StudyScopeCloser,
    approve_runtime: Callable[..., QualificationApproval], **qualification: Any,
) -> bytes:
    """Fail one qualification run at the selected point and return its verified, bounded failure record.

    Only the qualification startup reaches this, from a failure point carried in the approved bundle. The run must
    fail; ``verify_qualification_failure`` then checks the spent record, the rank terminal, the absent grade plan
    and output, the owner's direct scope closure and the Docker residue, while the inner engine still runs. The
    refusal must then be exactly the point's ``EXPECTED_REFUSALS`` code.

    Every refusal after a failed run keeps its code as the exact prefix and appends ``__at_<stage>__<cause>``
    (``w5_heldout_qualification_diagnostic``): how far the run got and its own error, never its message text.
    """
    require_match(point in QUALIFICATION_FAILURE_POINTS and type(close_scope) is StudyScopeCloser,
                  "w5_heldout_qualification_failure_point")
    mounts = fixture.mounts
    observer = RankInterruptionObserver(point, engine, phase, image, mounts["rank"]["/rank-authority"],
                                        bind_docker_interrupt(docker, socket))
    seen: dict[str, str] = {}

    def approve(observation):
        seen["runtime"] = "entered"
        approval = approve_runtime(observation)
        require_match(type(approval) is QualificationApproval, "w5_heldout_qualification_custody")

        def approve_rank(rank_observation):
            seen["rank_request"] = "entered"
            pins = approval.approve_rank(rank_observation)
            seen["rank_sha256"] = pins.rank_sha256
            return pins

        seen["approved"] = "returned"
        return replace(approval, approve_rank=approve_rank)

    def close(database):
        seen["database"] = database.identifier
        return close_scope(database)

    try:
        run_heldout_qualification(home=home, observer=observer, approve_runtime=approve, fixture=fixture,
                                  engine=engine, docker=docker, socket=socket, close_scope=close, **qualification)
    except Exception as error:
        message = str(error)
        refusal = message if _CODE.fullmatch(message) else type(error).__name__
        cause = failure_cause(error)
    else:
        raise ValueError("matched_input:w5_heldout_qualification_failure_not_reached")
    stage = progress_stage(seen, ledger=home.ledger, rank_controls=lambda: mounts["rank"]["/controls"],
                           observed=bool(observer.events))
    if "rank_sha256" not in seen or "database" not in seen:
        raise ValueError(diagnostic_reason(FAILURE_SCOPE, stage, cause))
    try:
        failure = verify_qualification_failure(
            home=home, rank_sha256=seen["rank_sha256"], rank_authority=mounts["rank"]["/rank-authority"],
            grade_controls=mounts["grade"]["/controls"], grade_authority=mounts["grade"]["/grade-authority"],
            assessment=mounts["grade"]["/assessment"], census=engine["census"], inspect=engine["inspect"],
            database=seen["database"], phase=phase, observer=observer, scope=close_scope.closure,
        )
    except ValueError as error:
        # A coded verification refusal also names the run's own cause; any other error is unchanged.
        if not _CODE.fullmatch(str(error)):
            raise
        raise ValueError(diagnostic_reason(str(error), stage, cause)) from error
    # Residue, scope and terminal are verified first; any other refusal (another point's code, an unrelated
    # code, or a non-code exception such as a cleanup ``BaseExceptionGroup``) then refuses the record.
    if refusal != EXPECTED_REFUSALS[point]:
        raise ValueError(diagnostic_reason(FAILURE_REFUSAL, stage, cause))
    return canonical_bytes({
        "schema": FAILURE_SCHEMA, "point": point, "refusal": refusal,
        "reservation_sha256": failure.reservation_sha256, "terminal_sha256": failure.terminal_sha256,
        "scope": asdict(failure.scope),
    })
