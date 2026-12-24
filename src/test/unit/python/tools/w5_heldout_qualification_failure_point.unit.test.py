"""Exercise the qualification-only failure-point runner and its bundle selection; fabricated inputs, no Docker."""

from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import require_match
from w5_docker_role_launcher import DatabaseAttachment
from w5_heldout_authority_channel import HeldOutApprovalPins
from w5_heldout_study_scope import ScopeClosure, StudyScopeCloser
from w5_native_postgres_admission import LABEL
from w5_native_qualification_owner import QualificationApproval
import w5_heldout_qualification_diagnostic as diagnostic
import w5_heldout_qualification_owner as qualification
import w5_native_qualification_model_admission as admission
import w5_heldout_study_scope as study_scope

PHASE = "rc010-w5-native-qualification1"
IMAGE = "sha256:" + "5" * 64
PLAN = "7" * 64
RANK = "/cloe-w5-rank-" + "1" * 32
DATABASE = DatabaseAttachment("d" * 64, "sha256:" + "4" * 64, PHASE, ("-c", "fixture"), ())


class Engine:
    def __init__(self):
        self.rows, self.signals = {}, []

    def add(self, name, *, labels=None):
        identifier = sha256(name.encode()).hexdigest()
        self.rows[identifier] = {"Id": identifier, "Name": name, "Image": IMAGE,
                                 "Config": {"Labels": {LABEL: PHASE} if labels is None else labels},
                                 "State": {"Status": "running", "Running": True, "Pid": 77}}
        return identifier

    def bound(self):
        return {"census": lambda: set(self.rows), "inspect": lambda identifier: dict(self.rows[identifier])}


def _terminal(status, ranked):
    """v1 for ranking_complete, v2 for every other status (W5 recovery R2)."""
    complete = status == "ranking_complete"
    return canonical_bytes({"schema": f"cloe-w5-matched-ranking-terminal-{'v1' if complete else 'v2'}",
                            "mode": "held_out", "stage": "runtime" if ranked == 0 else "cleanup", "report": {
                                "plan_sha256": PLAN, "elapsed_ns": 1, "status": status, "cleanup": "proven",
                                "planned_slots": 72, "ranked_slots": ranked, "refused_slots": 0,
                                "journal_sha256": None if ranked == 0 else "e" * 64, "journal_owner": None},
                            } | ({} if complete else {
                                "preflight": None, "postflight": None, "detailed_preflight": None,
                                "floor_conditions": [], "technical_conditions": [], "measurement_sha256": None}))


class Harness:
    def __init__(self, tmp_path: Path, point: str):
        self.point: Any = point  # tests also drive unreviewed points through the runner
        tmp_path.mkdir(exist_ok=True)
        self.home = qualification.create_qualification_home(tmp_path / "home")
        self.mounts = {"rank": {"/rank-authority": tmp_path / "rank-authority"},
                       "grade": {name: tmp_path / ("grade" + name.replace("/", "-"))
                                 for name in ("/controls", "/grade-authority", "/assessment")}}
        for paths in self.mounts.values():
            for path in paths.values():
                path.mkdir()
        for name in qualification.GRADE_PROGRAM_MEMBERS:
            (self.mounts["grade"]["/controls"] / name).write_bytes(b"{}")
        self.engine = Engine()
        self.closure = ScopeClosure(True, True, point == "after_observer", True)

        @contextmanager
        def open_admin():
            yield object()

        self.closer = StudyScopeCloser(self.engine.bound()["inspect"], 5439, 70,
                                       supervise=lambda **_: (open_admin, lambda: True))

    def approval(self, observation):
        return QualificationApproval(
            b"{}", "sha256:" + "0" * 64, b"{}", b"{}", b"", self.home.ledger, self.home.approvals,
            lambda _observation: HeldOutApprovalPins(PLAN, "8" * 64), lambda *_: True, lambda plan, *_: plan,
        )

    def drive(self, *, fail=True, close=True, substitute=None):
        """A stand-in for the shared binders: reserve, rank, fail at the observer's point, close the scope."""

        def run(*, home, observer, approve_runtime, fixture, engine, docker, socket, close_scope, **rest):
            assert home is self.home and fixture.mounts is self.mounts and rest == {"attempt_id": PHASE}
            granted = approve_runtime("publication-observation")
            granted.approve_rank("rank-observation")
            # run_heldout_qualification wraps the approvals through the observer exactly like this.
            approve_model = observer.admit_model(granted.approve_model)
            approve_grade = observer.admit_grade(granted.approve_grade)
            (home.ledger / ("primary-" + "c" * 64 + ".json")).write_bytes(
                canonical_bytes({"schema": "cloe-w5-primary-reservation-v1"}))
            authority = self.mounts["rank"]["/rank-authority"]
            (authority / f"reservation-{PLAN}.json").write_bytes(canonical_bytes({
                "schema": "cloe-w5-matched-reservation-v1", "plan_sha256": PLAN, "mode": "held_out",
                "planned_slots": 72}))
            rank = self.engine.add(RANK)
            try:
                if observer.point == "before_observer":
                    assert approve_model(PLAN, "sha256:" + "6" * 64) is False
                    (authority / f"terminal-{PLAN}.json").write_bytes(_terminal("technical_failure", 0))
                    if substitute is not None:
                        raise substitute
                    if fail:
                        raise ValueError("matched_input:w5_qualification_model_approval")
                else:
                    raw = _terminal("ranking_complete", 72)
                    (authority / f"terminal-{PLAN}.json").write_bytes(raw)
                    if fail:
                        try:
                            approve_grade("9" * 64, sha256(raw).hexdigest(), "b" * 64)
                        except ValueError:
                            if substitute is None:
                                raise
                            raise substitute from None
                    else:
                        observer.events.append(("grade_refused", sha256(raw).hexdigest()))
            finally:
                del self.engine.rows[rank]
                if close:
                    close_scope(DATABASE)
            return b"terminal"

        return run

    def run(self, driver=None, **drive):
        with patch.object(qualification, "run_heldout_qualification", driver or self.drive(**drive)), \
                patch.object(qualification, "bind_docker_interrupt", lambda *_: self.engine.signals.append), \
                patch.object(study_scope, "close_study_scope", lambda *_a, **_k: self.closure):
            return qualification.run_failure_point_qualification(
                self.point, home=self.home, fixture=SimpleNamespace(mounts=self.mounts), engine=self.engine.bound(),
                docker=Path("/fixture/docker"), socket=Path("/fixture/socket"), image=IMAGE, phase=PHASE,
                close_scope=self.closer, approve_runtime=self.approval, attempt_id=PHASE,
            )


@pytest.mark.parametrize(("point", "refusal"), [
    ("before_observer", "matched_input:w5_qualification_model_approval"),
    ("after_observer", qualification.INTERRUPTED),
])
def test_each_point_fails_the_run_and_returns_its_verified_failure_record(tmp_path, point, refusal):
    harness = Harness(tmp_path, point)
    raw = harness.run()
    record = json.loads(raw)
    assert raw == canonical_bytes(record) and record["schema"] == qualification.FAILURE_SCHEMA
    assert record["point"] == point and record["refusal"] == refusal
    assert record["scope"] == {"catalog_absent": True, "observer_absent": True,
                               "observer_was_login": point == "after_observer", "logins_absent": True}
    terminal = (harness.mounts["rank"]["/rank-authority"] / f"terminal-{PLAN}.json").read_bytes()
    assert record["terminal_sha256"] == sha256(terminal).hexdigest()
    assert len(harness.engine.signals) == (point == "before_observer")


def test_a_run_that_does_not_fail_or_never_closes_its_scope_is_refused(tmp_path):
    with pytest.raises(ValueError, match="w5_heldout_qualification_failure_not_reached"):
        Harness(tmp_path / "a", "after_observer").run(fail=False)
    with pytest.raises(ValueError, match="w5_heldout_qualification_failure_scope"):
        Harness(tmp_path / "b", "after_observer").run(close=False)


def test_a_grade_plan_or_an_open_scope_after_the_failure_is_refused(tmp_path):
    harness = Harness(tmp_path / "a", "after_observer")
    (harness.mounts["grade"]["/controls"] / "grade-plan.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="w5_heldout_qualification_grade_plan") as refused:
        harness.run()
    # A coded verification refusal keeps its code as the prefix and names the run's own cause.
    assert str(refused.value) == ("matched_input:w5_heldout_qualification_grade_plan"
                                  "__at_observed__heldout_qualification_observer_interrupt")
    harness = Harness(tmp_path / "b", "before_observer")
    harness.closure = ScopeClosure(True, True, True, True)
    with pytest.raises(ValueError, match="w5_heldout_qualification_observer_login"):
        harness.run()


def test_only_the_two_reviewed_points_are_accepted(tmp_path):
    harness = Harness(tmp_path, "after_observer")
    harness.point = "fixture_control"
    with pytest.raises(ValueError, match="w5_heldout_qualification_failure_point"):
        harness.run()
    assert qualification.QUALIFICATION_FAILURE_POINTS == ("before_observer", "after_observer")


@pytest.mark.parametrize("point", qualification.QUALIFICATION_FAILURE_POINTS)
def test_each_point_requires_its_exact_refusal_code(tmp_path, point):
    """The other point's code, an unrelated code and a non-code exception all refuse after verification."""
    other = next(code for name, code in qualification.EXPECTED_REFUSALS.items() if name != point)
    substitutes = (ValueError(other), ValueError("matched_input:w5_heldout_unrelated_refusal"),
                   RuntimeError("not a bounded code"), ExceptionGroup("cleanup", [ValueError("w5_cleanup")]))
    assert qualification.EXPECTED_REFUSALS[point] != other
    causes = (other.removeprefix("matched_input:w5_"), "heldout_unrelated_refusal", None, "cleanup")
    for index, (substitute, cause) in enumerate(zip(substitutes, causes, strict=True)):
        harness = Harness(tmp_path / str(index), point)
        with pytest.raises(ValueError, match="w5_heldout_qualification_failure_refusal") as refused:
            harness.run(substitute=substitute)
        reason = str(refused.value)
        assert reason.startswith(qualification.FAILURE_REFUSAL + "__at_observed__")
        if cause is None:
            # An uncoded error is named by type and site, never by its message.
            assert "not_a_bounded" not in reason and "__type_runtimeerror_s" in reason
        else:
            assert reason == qualification.FAILURE_REFUSAL + "__at_observed__" + cause


def test_before_observer_code_is_the_native_model_admission_approval_refusal():
    """Tie the pinned code to the admission the observer refuses, not only to the fake that raises it."""
    seen: dict[str, Any] = {}

    def capture(**kwargs):
        seen.update(kwargs)
        return lambda *_args: None

    with patch.object(admission, "bind_heldout_model_admission", capture):
        admission.bind_native_qualification_model_admission(
            attempt_id="a" * 64, worker_source_closure={}, confirm_model_authorization=lambda *_args: False)
    # bind_heldout_model_admission refuses a declined confirmation with require_match(..., code + "_approval").
    with pytest.raises(ValueError) as refused:
        require_match(False, seen["code"] + "_approval")
    assert str(refused.value) == qualification.EXPECTED_REFUSALS["before_observer"]


def test_the_host_failure_reader_copies_the_owner_constants() -> None:
    from w5_native_qualification_stage_frames import FAILURE_POINT_STAGES, FAILURE_REFUSALS, QUALIFICATION_FAILURE

    assert QUALIFICATION_FAILURE == qualification.FAILURE_SCHEMA
    assert FAILURE_REFUSALS == qualification.EXPECTED_REFUSALS
    assert tuple(FAILURE_POINT_STAGES) == qualification.QUALIFICATION_FAILURE_POINTS


@pytest.mark.parametrize("point", qualification.QUALIFICATION_FAILURE_POINTS)
def test_the_host_reads_exactly_the_record_the_owner_returns(tmp_path, point):
    from w5_native_qualification_stage_frames import (
        failure_terminal_line, read_failure_terminal, verify_failure_record,
    )

    raw = Harness(tmp_path, point).run()
    assert verify_failure_record(json.loads(raw), failure_point=point) == raw
    line = failure_terminal_line(raw, bundle_sha256="c" * 64, failure_point=point)
    terminal = read_failure_terminal(line, bundle_sha256="c" * 64)
    assert terminal is not None and terminal["failure_point"] == point
    assert (terminal["failure_record_sha256"], terminal["failure_record_bytes"]) == (sha256(raw).hexdigest(), len(raw))
    other = next(name for name in qualification.QUALIFICATION_FAILURE_POINTS if name != point)
    with pytest.raises(ValueError, match="w5_qualification_failure_record_binding"):
        failure_terminal_line(raw, bundle_sha256="c" * 64, failure_point=other)


# FAILPOINT-DIAG1: a run that never reaches its point names how far it got and why -------------------------------


def _refusal(harness: Harness, driver) -> str:
    with pytest.raises(ValueError) as refused:
        harness.run(driver)
    return str(refused.value)


def _failing_driver(*, approve=True, reserve=False, stage=False, rank=False, close=True, error=None):
    """A run that fails before its point after the given progress, closing the scope as the owner does."""

    def run(*, home, approve_runtime, fixture, close_scope, **_rest):
        try:
            if approve:
                granted = approve_runtime("publication-observation")
                if reserve:
                    (home.ledger / ("primary-" + "c" * 64 + ".json")).write_bytes(b"{}")
                if stage:
                    (fixture.mounts["rank"]["/controls"] / "rank-plan.json").write_bytes(b"{}")
                if rank:
                    granted.approve_rank("rank-observation")
            raise error if error is not None else ValueError("matched_input:w5_fixture_stop")
        finally:
            if close:
                close_scope(DATABASE)

    return run


def test_the_attempt_one_refusal_names_its_stage_and_the_engine_cause(tmp_path):
    """NATIVE8 attempt 1: the owner probe's create was refused after reservation; its cause used to be discarded."""
    from w5_native_role_lifecycle import RoleOwnershipUnverified

    try:
        try:
            raise ValueError("matched_input:w5_engine_create_arguments")
        except ValueError as created:
            raise RoleOwnershipUnverified("", IMAGE, PHASE, "cloe-w5-owner-probe-rank-" + "0" * 32) from created
    except RoleOwnershipUnverified as wrapped:
        error = wrapped
    reason = _refusal(Harness(tmp_path, "before_observer"), _failing_driver(reserve=True, error=error))
    assert reason == qualification.FAILURE_SCOPE + "__at_reserved__engine_create_arguments"


@pytest.mark.parametrize(("progress", "stage"), [
    ({"approve": False, "close": False}, "start_nodb"),
    ({"approve": False}, "start"),
    ({}, "approved"),
    ({"reserve": True}, "reserved"),
    ({"reserve": True, "stage": True}, "staged"),
    ({"reserve": True, "close": False}, "reserved_nodb"),
])
def test_a_failure_before_rank_approval_reports_how_far_the_run_got(tmp_path, progress, stage):
    harness = Harness(tmp_path, "before_observer")
    harness.mounts["rank"]["/controls"] = tmp_path / "rank-controls"
    harness.mounts["rank"]["/controls"].mkdir()
    reason = _refusal(harness, _failing_driver(**progress))
    assert reason == f"{qualification.FAILURE_SCOPE}__at_{stage}__fixture_stop"


def test_a_failure_inside_rank_approval_and_an_uncoded_cause_are_bounded(tmp_path):
    def refuse_rank(_observation):
        raise RuntimeError("held-out text /private/path must not leak")

    class RefusingRank(Harness):
        def approval(self, observation):
            return replace(super().approval(observation), approve_rank=refuse_rank)

    reason = _refusal(RefusingRank(tmp_path, "before_observer"), _failing_driver(rank=True))
    assert re.fullmatch(re.escape(qualification.FAILURE_SCOPE) + r"__at_rankreq__type_runtimeerror_s[0-9a-f]{8}_l[0-9]+",
                        reason)
    assert "private" not in reason and "leak" not in reason


def test_the_cause_prefers_a_coded_group_leaf_and_the_deepest_coded_chained_error():
    grouped = ExceptionGroup("closure", [RuntimeError("plain"), ExceptionGroup("inner", [
        ValueError("matched_input:w5_role_lifecycle_cleanup")])])
    assert diagnostic.failure_cause(grouped) == "role_lifecycle_cleanup"
    assert diagnostic.failure_cause(ValueError("w5_reviewed_runtime:source_changed")) == "reviewed_runtime_source_changed"

    class Unprintable(Exception):
        def __str__(self):
            raise RuntimeError("no text")

    assert diagnostic.failure_cause(Unprintable()) == "unknown"


@pytest.mark.parametrize("code", [qualification.FAILURE_SCOPE, qualification.FAILURE_REFUSAL,
                                  "matched_input:w5_heldout_qualification_observer_login", "w5_authority_root_mode"])
@pytest.mark.parametrize("stage", [*diagnostic.PROGRESS, *(name + "_nodb" for name in diagnostic.PROGRESS),
                                   "unknown"])
def test_every_composed_reason_keeps_its_code_and_the_host_refusal_grammar(code, stage):
    from w5_native_qualification_stage_frames import read_supervisor_refusal
    from w5_native_qualification_startup import refusal_code

    long_cause = "engine_create_arguments_" * 8
    reason = diagnostic.diagnostic_reason(code, stage, long_cause)
    assert reason.startswith(f"{code}__at_{stage}__") and len(reason.removeprefix("matched_input:")) <= 123
    assert re.fullmatch(r"(?:matched_input:)?w5_[a-z0-9_]{1,120}", reason)
    # The cut cause keeps a digest of the whole cause, so two long causes never collapse into one reason.
    assert re.search(r"_[0-9a-f]{8}\Z", reason)
    assert diagnostic.diagnostic_reason(code, stage, "x" * 300) != reason
    # The startup reports it unchanged and the host's strict refusal reader accepts it.
    assert refusal_code(ValueError(reason)) == reason
    line = json.dumps({"schema": "cloe-w5-generated-supervisor-refusal-v1", "reason": reason}).encode("ascii")
    assert read_supervisor_refusal(line) == reason


def test_a_reason_that_cannot_fit_falls_back_and_the_host_still_refuses_overlong_codes():
    from w5_native_qualification_stage_frames import read_supervisor_refusal

    longest = "matched_input:w5_" + "a" * 120
    assert diagnostic.diagnostic_reason(longest, "staged", "cause") == longest
    assert diagnostic.diagnostic_reason("matched_input:w5_" + "a" * 100, "staged", "cause_of_it") == (
        "matched_input:w5_" + "a" * 100 + "__at_staged")
    assert diagnostic.diagnostic_reason("not a code", "start", "cause") == "not a code"
    line = json.dumps({"schema": "cloe-w5-generated-supervisor-refusal-v1", "reason": longest + "a"}).encode("ascii")
    with pytest.raises(ValueError, match="w5_qualification_refusal_frame"):
        read_supervisor_refusal(line)
