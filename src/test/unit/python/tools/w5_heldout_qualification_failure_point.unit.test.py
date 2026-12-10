"""Exercise the qualification-only failure-point runner and its bundle selection; fabricated inputs, no Docker."""

from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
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
    return canonical_bytes({"schema": "cloe-w5-matched-ranking-terminal-v1", "mode": "held_out",
                            "stage": "runtime" if ranked == 0 else "cleanup", "report": {
                                "plan_sha256": PLAN, "elapsed_ns": 1, "status": status, "cleanup": "proven",
                                "planned_slots": 72, "ranked_slots": ranked, "refused_slots": 0,
                                "journal_sha256": None if ranked == 0 else "e" * 64, "journal_owner": None}})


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

    def run(self, **drive):
        with patch.object(qualification, "run_heldout_qualification", self.drive(**drive)), \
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
    with pytest.raises(ValueError, match="w5_heldout_qualification_grade_plan"):
        harness.run()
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
    for index, substitute in enumerate(substitutes):
        harness = Harness(tmp_path / str(index), point)
        with pytest.raises(ValueError, match="w5_heldout_qualification_failure_refusal"):
            harness.run(substitute=substitute)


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
