"""Exercise the separate held-out qualification owner and its test observer without Docker."""

from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

import pytest

from retrieval_body_study_contracts import BodyStudyRefusal
from retrieval_supplement_primitives import canonical_bytes
from w5_heldout_study_scope import ScopeClosure
from w5_native_postgres_admission import LABEL
from w5_native_qualification_owner import QualificationApproval
import w5_heldout_qualification_owner as qualification

PHASE = "rc010-w5-native-qualification1"
IMAGE = "sha256:" + "5" * 64
PLAN = "7" * 64
RANK = "/cloe-w5-rank-" + "1" * 32
DATABASE = "d" * 64


def reservation(mode="held_out", plan=PLAN):
    return canonical_bytes({"schema": "cloe-w5-matched-reservation-v1", "plan_sha256": plan,
                            "mode": mode, "planned_slots": 72})


TERMINAL_V2_NULLS: dict[str, object] = {"preflight": None, "postflight": None, "detailed_preflight": None, "floor_conditions": [],
                     "technical_conditions": [], "measurement_sha256": None}


def rank_terminal(status, *, ranked=0, mode="held_out", plan=PLAN, schema=None):
    """The writer's real wire shape (retrieval_w5_matched_launch): v1 for ranking_complete, v2 otherwise."""
    version = schema or ("v1" if status == "ranking_complete" else "v2")
    return canonical_bytes({"schema": f"cloe-w5-matched-ranking-terminal-{version}", "mode": mode,
                            "stage": "runtime" if ranked == 0 else "cleanup", "report": {
                                "plan_sha256": plan, "elapsed_ns": 1, "status": status,
                                "cleanup": "unverified" if status == "cleanup_unverified" else "proven",
                                "planned_slots": 72, "ranked_slots": ranked, "refused_slots": 0,
                                "journal_sha256": None if ranked == 0 else "e" * 64, "journal_owner": None},
                            } | (TERMINAL_V2_NULLS if version == "v2" else {}))


class Engine:
    def __init__(self):
        self.rows = {}
        self.signals = []

    def add(self, name, *, labels=None, image=IMAGE, running=True, pid=77):
        identifier = sha256(name.encode()).hexdigest()
        self.rows[identifier] = {"Id": identifier, "Name": name, "Image": image,
                                 "Config": {"Labels": {LABEL: PHASE} if labels is None else labels},
                                 "State": {"Status": "running" if running else "created", "Running": running, "Pid": pid}}
        return identifier

    def bound(self):
        return {"census": lambda: set(self.rows), "inspect": lambda identifier: dict(self.rows[identifier])}


def observer(tmp_path, point, engine):
    authority = tmp_path / "rank-authority"
    authority.mkdir(exist_ok=True)
    return qualification.RankInterruptionObserver(point, engine.bound(), PHASE, IMAGE, authority, engine.signals.append)


def approval(home, **changes):
    def refuse(*_args):
        raise AssertionError("unexpected approval")

    return replace(QualificationApproval(b"{}", "sha256:" + "0" * 64, b"{}", b"{}", b"", home.ledger, home.approvals,
                                         refuse, lambda *_: True, lambda plan, *_: plan), **changes)


def test_home_is_private_marked_and_refused_by_the_operational_caller(tmp_path):
    from w5_heldout_operational_caller import QUALIFICATION_HOME_MARKER, STATIC_MEMBERS, load_operational_inputs

    home = qualification.create_qualification_home(tmp_path / "home")
    qualification.verify_home(home)
    assert (home.root / QUALIFICATION_HOME_MARKER).stat().st_mode & 0o777 == 0o600
    assert {path.name for path in home.root.iterdir()} == {QUALIFICATION_HOME_MARKER, "ledger", "approvals"}
    with pytest.raises(ValueError, match="w5_heldout_qualification_home_path"):
        qualification.create_qualification_home(home.root)
    with pytest.raises(ValueError, match="w5_heldout_qualification_home"):
        load_operational_inputs(authorization=home.approvals, ledger=home.ledger, outbox=tmp_path,
                                digests=dict.fromkeys(STATIC_MEMBERS, "sha256:" + "1" * 64),
                                expected_cohort="sha256:" + "1" * 64)
    (home.root / QUALIFICATION_HOME_MARKER).unlink()
    with pytest.raises(FileNotFoundError):
        qualification.verify_home(home)


def test_before_observer_interrupts_only_the_verified_rank_after_its_reservation(tmp_path):
    engine = Engine()
    engine.add("/unrelated", labels={})
    rank = engine.add(RANK)
    watcher = observer(tmp_path, "before_observer", engine)
    admit = watcher.admit_model(lambda *_: pytest.fail("model approved"))
    with pytest.raises(BodyStudyRefusal, match="member_missing"):
        admit(PLAN, "8" * 64)
    (watcher.rank_authority / f"reservation-{PLAN}.json").write_bytes(reservation())
    assert admit(PLAN, "8" * 64) is False
    assert engine.signals == [rank] and watcher.events == [("interrupted", rank)]
    with pytest.raises(ValueError, match="w5_heldout_qualification_observer_replay"):
        admit(PLAN, "8" * 64)


@pytest.mark.parametrize(("arrange", "code"), [
    (lambda engine, root: (root / f"reservation-{PLAN}.json").write_bytes(reservation("synthetic")),
     "w5_heldout_qualification_reservation"),
    (lambda engine, root: engine.add("/cloe-w5-rank-" + "2" * 32), "w5_heldout_qualification_rank_owner"),
    (lambda engine, root: engine.rows.clear(), "w5_heldout_qualification_rank_owner"),
    (lambda engine, root: engine.rows[next(iter(engine.rows))].update(Image="sha256:" + "6" * 64),
     "w5_heldout_qualification_rank_owner"),
    (lambda engine, root: engine.rows[next(iter(engine.rows))]["State"].update(Running=False),
     "w5_heldout_qualification_rank_owner"),
    (lambda engine, root: engine.rows[next(iter(engine.rows))]["Config"].update(Labels={LABEL: "other"}),
     "w5_heldout_qualification_rank_owner"),
])
def test_observer_never_signals_an_unverified_rank(tmp_path, arrange, code):
    engine = Engine()
    engine.add(RANK)
    watcher = observer(tmp_path, "before_observer", engine)
    (watcher.rank_authority / f"reservation-{PLAN}.json").write_bytes(reservation())
    arrange(engine, watcher.rank_authority)
    with pytest.raises(ValueError, match=code):
        watcher.interrupt(PLAN)
    assert not engine.signals and not watcher.events


def test_after_observer_refuses_grade_approval_and_passes_the_model_through(tmp_path):
    engine = Engine()
    watcher = observer(tmp_path, "after_observer", engine)
    assert watcher.admit_model(lambda plan, request: (plan, request) == (PLAN, "8" * 64))(PLAN, "8" * 64) is True
    grade = watcher.admit_grade(lambda *_: pytest.fail("grade approved"))
    with pytest.raises(ValueError, match="w5_heldout_qualification_observer_interrupt"):
        grade("9" * 64, "a" * 64, "b" * 64)
    assert watcher.events == [("grade_refused", "a" * 64)] and not engine.signals


def test_qualification_owner_confines_custody_to_the_home_and_wraps_only_through_the_observer(tmp_path):
    home = qualification.create_qualification_home(tmp_path / "home")
    engine = Engine()
    watcher = observer(tmp_path, "after_observer", engine)
    seen = []

    def drive(*, approve_runtime, **kwargs):
        granted = approve_runtime("observation")
        seen.append((kwargs, granted.approve_model(PLAN, "8" * 64)))
        granted.approve_grade("9" * 64, "a" * 64, "b" * 64)

    with patch.object(qualification, "run_generated_native_qualification", drive):
        with pytest.raises(ValueError, match="w5_heldout_qualification_observer_interrupt"):
            qualification.run_heldout_qualification(home=home, observer=watcher, approve_runtime=lambda _o: approval(home),
                                                    fixture="fixture")
        assert seen == [({"fixture": "fixture"}, True)]
        outside = tmp_path / "outside"
        outside.mkdir(mode=0o700)
        for changed in ({"ledger": outside}, {"approval_root": outside}):
            with pytest.raises(ValueError, match="w5_heldout_qualification_custody"):
                qualification.run_heldout_qualification(home=home, observer=None,
                                                        approve_runtime=lambda _o: approval(home, **changed))
        with pytest.raises(ValueError, match="w5_heldout_qualification_observer"):
            qualification.run_heldout_qualification(home=home, observer=cast(Any, SimpleNamespace()),
                                                    approve_runtime=cast(Any, None))


def _failed_world(tmp_path, point):
    home = qualification.create_qualification_home(tmp_path / "home")
    (home.ledger / ("primary-" + "c" * 64 + ".json")).write_bytes(canonical_bytes(
        {"schema": "cloe-w5-primary-reservation-v1"}))
    roots = {name: tmp_path / name for name in ("grade-controls", "grade-authority", "assessment")}
    for path in roots.values():
        path.mkdir()
    # The grade guest's staged program members are the only grade-controls members before approval.
    for name in sorted(qualification.GRADE_PROGRAM_MEMBERS):
        (roots["grade-controls"] / name).write_bytes(b"{}")
    engine = Engine()
    rank = engine.add(RANK)
    watcher = observer(tmp_path, point, engine)
    (watcher.rank_authority / f"reservation-{PLAN}.json").write_bytes(reservation())
    if point == "before_observer":
        watcher.interrupt(PLAN)
        (watcher.rank_authority / f"terminal-{PLAN}.json").write_bytes(rank_terminal("cleanup_unverified"))
    else:
        raw = rank_terminal("ranking_complete", ranked=72)
        (watcher.rank_authority / f"terminal-{PLAN}.json").write_bytes(raw)
        with pytest.raises(ValueError):
            watcher.admit_grade(lambda *_: "")("9" * 64, sha256(raw).hexdigest(), "b" * 64)
    del engine.rows[rank]
    engine.add("/unrelated", labels={})
    arguments = dict(home=home, rank_sha256=PLAN, rank_authority=watcher.rank_authority,
                     grade_controls=roots["grade-controls"], grade_authority=roots["grade-authority"],
                     assessment=roots["assessment"], census=engine.bound()["census"], inspect=engine.bound()["inspect"],
                     database=DATABASE, phase=PHASE, observer=watcher,
                     scope=ScopeClosure(True, True, point == "after_observer", True))
    return engine, roots, arguments


@pytest.mark.parametrize("point", ["before_observer", "after_observer"])
def test_failure_keeps_spent_record_and_leaves_no_grade_output_or_owned_residue(tmp_path, point):
    engine, roots, arguments = _failed_world(tmp_path, point)
    first = qualification.verify_qualification_failure(**arguments)
    assert first == qualification.verify_qualification_failure(**arguments)
    terminal = (arguments["rank_authority"] / f"terminal-{PLAN}.json").read_bytes()
    assert first.terminal_sha256 == sha256(terminal).hexdigest()
    assert first.reservation_sha256 == sha256(
        (arguments["home"].ledger / ("primary-" + "c" * 64 + ".json")).read_bytes()).hexdigest()
    assert first.scope == arguments["scope"]
    engine.rows[DATABASE] = {"Id": DATABASE, "Name": "/cloe-w5-database-" + "0" * 32, "Config": {"Labels": {}}}
    with pytest.raises(ValueError, match="w5_heldout_qualification_database_scope"):
        qualification.verify_qualification_failure(**arguments)
    del engine.rows[DATABASE]
    engine.add("/cloe-w5-model-" + "3" * 32, labels={}, running=False)
    with pytest.raises(ValueError, match="w5_heldout_qualification_guest_residue"):
        qualification.verify_qualification_failure(**arguments)
    engine.rows.clear()
    (roots["assessment"] / "assessment.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="w5_heldout_qualification_grade_output"):
        qualification.verify_qualification_failure(**arguments)
    (roots["assessment"] / "assessment.json").unlink()
    (arguments["home"].ledger / ("primary-" + "c" * 64 + ".json")).unlink()
    with pytest.raises(ValueError, match="w5_heldout_qualification_spent_record"):
        qualification.verify_qualification_failure(**arguments)


@pytest.mark.parametrize(("raw", "code"), [
    (rank_terminal("ranking_complete", ranked=72), "w5_heldout_qualification_terminal_status"),
    (rank_terminal("inadmissible"), "w5_heldout_qualification_terminal_status"),
    (rank_terminal("inconclusive_floor"), "w5_heldout_qualification_terminal_status"),
    (rank_terminal("cleanup_unverified", ranked=3), "w5_heldout_qualification_terminal_status"),
    (rank_terminal("cleanup_unverified", mode="synthetic"), "w5_heldout_qualification_terminal"),
    (rank_terminal("cleanup_unverified", plan="8" * 64), "w5_heldout_qualification_terminal"),
    (b'{"report":{"status":"cleanup_unverified"}}', "w5_heldout_qualification_terminal"),
    # W5 recovery R2: v1 is only ranking_complete and v2 is every other status, each with its exact key set.
    (rank_terminal("cleanup_unverified", schema="v1"), "w5_heldout_qualification_terminal$"),
    (rank_terminal("ranking_complete", ranked=72, schema="v2"), "w5_heldout_qualification_terminal$"),
    (canonical_bytes(json.loads(rank_terminal("technical_failure")) | {"extra": None}),
     "w5_heldout_qualification_terminal$"),
    (canonical_bytes({key: value for key, value in json.loads(rank_terminal("technical_failure")).items()
                      if key != "measurement_sha256"}), "w5_heldout_qualification_terminal$"),
])
def test_before_observer_failure_refuses_an_ineffective_interrupt(tmp_path, raw, code):
    _engine, _roots, arguments = _failed_world(tmp_path, "before_observer")
    (arguments["rank_authority"] / f"terminal-{PLAN}.json").write_bytes(raw)
    with pytest.raises(ValueError, match=code):
        qualification.verify_qualification_failure(**arguments)


def _padded_terminal(names: int) -> bytes:
    value = json.loads(rank_terminal("cleanup_unverified"))
    value["technical_conditions"] = [f"T7_{index:03d}_" + "x" * 60 for index in range(names)]
    return canonical_bytes(value)


def test_a_terminal_over_8_kib_within_the_16_kib_limit_is_read(tmp_path):
    """O2 finding m6 (W5REC-R9): the owner reads the rank terminal under the 16 KiB limit the witness and the custody
    copy use, not 8192 bytes."""
    raw = _padded_terminal(130)
    assert 8192 < len(raw) <= qualification._TERMINAL_LIMIT == 16 * 1024
    _engine, _roots, arguments = _failed_world(tmp_path, "before_observer")
    (arguments["rank_authority"] / f"terminal-{PLAN}.json").write_bytes(raw)
    assert qualification.verify_qualification_failure(**arguments).terminal_sha256 == sha256(raw).hexdigest()
    (arguments["rank_authority"] / f"terminal-{PLAN}.json").write_bytes(_padded_terminal(240))
    with pytest.raises(BodyStudyRefusal):
        qualification.verify_qualification_failure(**arguments)


@pytest.mark.parametrize("point", ["before_observer", "after_observer"])
def test_failure_requires_the_rank_terminal_and_reservation_to_stay_present(tmp_path, point):
    _engine, _roots, arguments = _failed_world(tmp_path, point)
    (arguments["rank_authority"] / f"terminal-{PLAN}.json").unlink()
    with pytest.raises(BodyStudyRefusal, match="member_missing"):
        qualification.verify_qualification_failure(**arguments)
    (tmp_path / "again").mkdir()
    _engine, _roots, arguments = _failed_world(tmp_path / "again", point)
    (arguments["rank_authority"] / f"reservation-{PLAN}.json").unlink()
    with pytest.raises(BodyStudyRefusal, match="member_missing"):
        qualification.verify_qualification_failure(**arguments)


def test_after_observer_failure_refuses_a_terminal_changed_since_grade_admission(tmp_path):
    _engine, _roots, arguments = _failed_world(tmp_path, "after_observer")
    (arguments["rank_authority"] / f"terminal-{PLAN}.json").write_bytes(rank_terminal("ranking_complete", ranked=71))
    with pytest.raises(ValueError, match="w5_heldout_qualification_terminal_drift"):
        qualification.verify_qualification_failure(**arguments)


@pytest.mark.parametrize("point", ["before_observer", "after_observer"])
@pytest.mark.parametrize("member", ["grade-plan.json", "rank-exit.json", "entry-policy.json"])
def test_either_failure_refuses_any_grade_plan_or_released_grade_control(tmp_path, point, member):
    _engine, roots, arguments = _failed_world(tmp_path, point)
    (roots["grade-controls"] / member).write_bytes(b"{}")
    with pytest.raises(ValueError, match="w5_heldout_qualification_grade_plan"):
        qualification.verify_qualification_failure(**arguments)


@pytest.mark.parametrize("point", ["before_observer", "after_observer"])
@pytest.mark.parametrize("scope", [None, ScopeClosure(False, True, False, True), ScopeClosure(True, False, False, True),
                                   ScopeClosure(True, True, False, False)])
def test_either_failure_requires_the_directly_queried_scope_closure(tmp_path, point, scope):
    _engine, _roots, arguments = _failed_world(tmp_path, point)
    with pytest.raises(ValueError, match="w5_heldout_qualification_scope"):
        qualification.verify_qualification_failure(**(arguments | {"scope": scope}))


@pytest.mark.parametrize(("point", "was_login"), [("before_observer", True), ("after_observer", False)])
def test_the_observer_login_at_closure_must_match_the_failure_point(tmp_path, point, was_login):
    _engine, _roots, arguments = _failed_world(tmp_path, point)
    with pytest.raises(ValueError, match="w5_heldout_qualification_observer_login"):
        qualification.verify_qualification_failure(
            **(arguments | {"scope": ScopeClosure(True, True, was_login, True)}))


def test_docker_interrupt_addresses_one_exact_container():
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, ("f" * 64 + "\n").encode(), b"")

    interrupt = qualification.bind_docker_interrupt(Path("/fixture/docker"), Path("/fixture/socket"), run=run)
    interrupt("f" * 64)
    assert calls == [("/fixture/docker", "--host", "unix:///fixture/socket", "container", "kill", "--signal", "INT",
                      "f" * 64)]
    with pytest.raises(ValueError, match="w5_heldout_qualification_signal"):
        interrupt("e" * 64)
    with pytest.raises(ValueError, match="w5_engine_identifier"):
        interrupt("not-a-container")
