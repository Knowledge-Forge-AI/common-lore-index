"""Prove the in-tree qualification host turns each supervisor refusal into a clean exit-2 result.

Port of the NATIVE7 (v11) host refusal proof. The real exact-ID lifecycle, the adopted supervisor exchange and the
in-tree stage driver run against a fake engine; no Docker is used. The fail-closed expectations are the ones the
NATIVE7 proof recorded.
"""

import json
from pathlib import Path

import pytest

from retrieval_supplement_primitives import canonical_bytes, digest_bytes
from w5_generated_outer_engine import SOCKET, bind_qualification_outer_engine
from w5_generated_supervisor_envelope import (
    _QUALIFICATION_MEMBERS, _QUALIFICATION_PHASE, RANK_EVIDENCE, RANK_EVIDENCE_TARGET, TMPFS,
)
from w5_native_qualification_live_stages import bind_host_stage_driver
from w5_native_qualification_observation import OBSERVATION
from w5_native_qualification_stage_frames import (
    _STAGE_FIELDS, FAILURE_REFUSALS, SUPERVISOR_FAILURE_TERMINAL, failure_terminal_line, make_stage_frame,
)
from w5_native_qualification_supervisor import REFUSAL_RESULT, run_owned_qualification_supervisor

IDENTIFIER = "a" * 64
NAME = "cloe-w5-supervisor-" + "b" * 32
BUNDLE = "c" * 64
GRANT = "d" * 64
PIN = "sha256:" + BUNDLE
IMAGE = "sha256:" + GRANT
SOURCE = ("e" * 40, "f" * 40)
FRAME = canonical_bytes({
    "schema": OBSERVATION, "source": SOURCE, "cohort_sha256": PIN, "owner_plan_sha256": PIN,
    "recipe_sha256": PIN, "catalog_sha256": PIN, "endpoint_sha256": PIN, "route_sha256": PIN,
}) + b"\n"
TERMINAL = canonical_bytes({
    "schema": "cloe-w5-generated-supervisor-terminal-v1", "bundle_sha256": BUNDLE,
    "terminal_sha256": GRANT, "terminal_bytes": 100,
}) + b"\n"
STAGES = ("activation", "rank", "model", "grade")
ORDER = ("publication",) + STAGES
REASON = "matched_input:w5_grade_predecessor_plan"
NOTE = "generated supervisor refusal " + REASON


def refusal(reason: str = REASON) -> bytes:
    return json.dumps({"schema": "cloe-w5-generated-supervisor-refusal-v1", "reason": reason}).encode("ascii") + b"\n"


def stage_lines() -> list[bytes]:
    publication = digest_bytes(FRAME[:-1])
    previous, lines = publication, []
    for stage in STAGES:
        raw = make_stage_frame(stage, publication_sha256=publication, previous_sha256=previous,
                               observed=dict.fromkeys(_STAGE_FIELDS[stage], PIN))
        previous = digest_bytes(raw)
        lines.append(raw + b"\n")
    return lines


LINES = stage_lines()


def exercise(root: Path, *, after, final, exit_status=2, fault="", failure_point=None):
    """`after` names the last approved stage; `final` is what the supervisor prints next and then exits."""
    inputs, mounts = {}, []
    for key, (target, directory) in _QUALIFICATION_MEMBERS.items():
        path = root / target
        if directory:
            path.mkdir(mode=0o700)
        else:
            path.write_text(key)
        inputs[key] = path
        mounts.append({"Type": "bind", "Target": "/inputs/" + target, "Source": str(path), "ReadOnly": True,
                       "BindOptions": {"Propagation": "rprivate", "ReadOnlyForceRecursive": True}})
    # W5REC-R3a: the one writable member, bound read-write outside /inputs.
    inputs[RANK_EVIDENCE] = root / RANK_EVIDENCE
    inputs[RANK_EVIDENCE].mkdir(mode=0o700)
    mounts.append({"Type": "bind", "Target": RANK_EVIDENCE_TARGET, "Source": str(inputs[RANK_EVIDENCE]),
                   "BindOptions": {"Propagation": "rprivate"}})
    events: list[str] = []
    approvals: list[str] = []
    deliveries: list[str] = []
    state = None
    stream = b""
    now = 0.0

    def advance(stage):
        nonlocal stream, state
        index = 0 if stage == "publication" else STAGES.index(stage) + 1
        if stage == after:
            stream += final
            state = "running" if fault == "stay-running" else "exited"
        elif index < len(LINES):
            stream += LINES[index]
        else:
            stream += TERMINAL
            state = "exited"

    def create(arguments):
        nonlocal state
        assert events == ["reserve"]
        state = "created"
        events.append("create")
        return IDENTIFIER

    def inspect(value):
        assert value == IDENTIFIER
        return {
            "Id": value, "Name": "/" + NAME, "Image": IMAGE, "RestartCount": 0,
            "Mounts": [{"Destination": m["Target"], "Type": "bind", "Source": m["Source"], "RW": "ReadOnly" not in m}
                       for m in mounts],
            "Config": {"User": "", "OpenStdin": False, "Tty": False, "Env": ["LANG=C.UTF-8"],
                       "Labels": {"org.common-lore-index.phase": _QUALIFICATION_PHASE},
                       "Entrypoint": ["/usr/local/bin/python"], "Cmd": ["-I", "-B", "/inputs/startup.py", BUNDLE, GRANT]},
            "State": {"Status": state, "Pid": 12 if state == "running" else 0, "Running": state == "running"},
            "HostConfig": {
                "Mounts": mounts, "Tmpfs": dict(entry.split(":", 1) for entry in TMPFS),
                "NetworkMode": "none", "PortBindings": {}, "PublishAllPorts": False, "Privileged": True,
                "ReadonlyRootfs": True, "CgroupnsMode": "host", "AutoRemove": False,
                "RestartPolicy": {"Name": "no"}, "LogConfig": {"Type": "json-file"},
            },
        }

    def start(value):
        nonlocal state, stream
        assert value == IDENTIFIER and state == "created"
        state = "running"
        events.append("start")
        stream = final if after == "before-publication" else FRAME
        if after == "before-publication":
            state = "exited"

    def logs(value):
        assert value == IDENTIFIER
        if state is None:
            return b""
        if fault == "transcript" and state == "exited" and events[-1] == "wait":
            return stream + b"\n"
        return stream

    def wait(value, *, timeout):
        assert value == IDENTIFIER and state == "exited"
        events.append("wait")
        return exit_status

    def stop(value):
        nonlocal state
        assert value == IDENTIFIER and state == "running"
        state = "exited"

    def remove(value):
        nonlocal state
        assert value == IDENTIFIER
        if fault == "cleanup":
            raise RuntimeError("remove refused")
        state = None
        events.append("remove")

    def reserve(bundle, grant, _arguments):
        assert (bundle, grant) == (BUNDLE, GRANT)
        events.append("reserve")
        return True

    def approve_publication(observation, deadline, check_live):
        check_live()
        approvals.append("publication")
        return PIN

    def approve_stage(stage, frame, deadline, check_live):
        check_live()
        assert frame["stage"] == stage
        approvals.append(stage)
        return PIN

    def deliver(value, bundle, grant, stage, digest, *, timeout):
        assert (value, bundle, grant, digest, state) == (IDENTIFIER, BUNDLE, GRANT, PIN, "running")
        deliveries.append(stage)
        advance(stage)
        return True

    def pause(seconds):
        nonlocal now
        now += max(seconds, 0.01)

    engine = dict(legacy_census=lambda: set(), image_environment=lambda image: ("LANG=C.UTF-8",),
                  census=lambda: {IDENTIFIER} if state else set(), create=create, inspect=inspect, start=start,
                  wait=wait, stop=stop, logs=logs, remove_force=remove, deliver_approval_pin=deliver,
                  absent=lambda value: value == IDENTIFIER and state is None)
    finish = bind_host_stage_driver(bundle_sha256=BUNDLE, grant_sha256=GRANT, approve=approve_stage,
                                    failure_point=failure_point, clock=lambda: now, pause=pause)
    outcome: tuple
    try:
        result = run_owned_qualification_supervisor(
            engine=engine, root=root, inputs=inputs, image=IMAGE, bundle_sha256=BUNDLE, grant_sha256=GRANT,
            name=NAME, reserve_start=reserve, timeout=60, source=SOURCE, owner_plan=PIN, cohort=PIN,
            approve=approve_publication, finish=finish, failure_point=failure_point, clock=lambda: now, pause=pause,
        )
    except Exception as error:
        outcome = ("failed", type(error).__name__, str(error)[:80], tuple(getattr(error, "__notes__", ())))
    else:
        outcome = ("result", result)
    return outcome, approvals, deliveries, events


def _root(tmp_path: Path) -> Path:
    return tmp_path.resolve()


def test_success_control_verifies_the_terminal_after_all_five_stages(tmp_path: Path) -> None:
    outcome, approvals, deliveries, events = exercise(_root(tmp_path), after=None, final=b"", exit_status=0)
    assert outcome[0] == "result" and outcome[1]["schema"] == "cloe-w5-generated-supervisor-terminal-v1"
    assert approvals == deliveries == list(ORDER)
    assert events == ["reserve", "create", "start", "wait", "remove"]


@pytest.mark.parametrize("position", range(len(ORDER)), ids=ORDER)
def test_refusal_after_each_stage_is_a_clean_exit_two_result(tmp_path: Path, position: int) -> None:
    outcome, approvals, deliveries, events = exercise(_root(tmp_path), after=ORDER[position], final=refusal())
    assert outcome[0] == "result", outcome
    assert outcome[1] == {
        "schema": REFUSAL_RESULT, "reason": REASON, "exit_status": 2, "frames": position + 2,
        "transcript_sha256": outcome[1]["transcript_sha256"], "bundle_sha256": BUNDLE, "cleanup_verified": True,
    }
    assert approvals == deliveries == list(ORDER[:position + 1])
    assert events[-2:] == ["wait", "remove"]


UNKNOWN = canonical_bytes({"schema": "cloe-w5-unknown-v1", "reason": REASON}) + b"\n"
EXTRA = json.dumps({"schema": "cloe-w5-generated-supervisor-refusal-v1", "reason": REASON, "x": 1}).encode() + b"\n"
SPACING = b'{"schema":"cloe-w5-generated-supervisor-refusal-v1","reason":"w5_x"}\n'
FAIL_CLOSED: dict[str, tuple[dict, tuple]] = {
    "unknown_frame_after_model": (dict(after="model", final=UNKNOWN),
                                  ("ValueError", "generated qualification stage state", ())),
    "unknown_frame_after_grade": (dict(after="grade", final=UNKNOWN),
                                  ("ValueError", "generated supervisor terminal identity", ())),
    "unknown_frame_while_running": (dict(after="rank", final=UNKNOWN, fault="stay-running"),
                                    ("SupplementError", "w5_qualification_stage_frame:unknown_fields", ())),
    "refusal_extra_field": (dict(after="model", final=EXTRA),
                            ("ValueError", "matched_input:w5_qualification_refusal_frame", (NOTE,))),
    "refusal_unbounded_reason": (dict(after="model", final=refusal("NotAnApprovedCode")),
                                 ("ValueError", "matched_input:w5_qualification_refusal_frame", ())),
    "refusal_noncanonical_spacing": (dict(after="model", final=SPACING),
                                     ("ValueError", "matched_input:w5_qualification_refusal_frame",
                                      ("generated supervisor refusal w5_x",))),
    "refusal_exit_zero": (dict(after="model", final=refusal(), exit_status=0),
                          ("ValueError", "generated qualification refusal exited zero", ())),
    "refusal_exit_one": (dict(after="model", final=refusal(), exit_status=1),
                         ("RuntimeError", "generated supervisor reported failure", (NOTE,))),
    "refusal_transcript_changed": (dict(after="model", final=refusal(), fault="transcript"),
                                   ("RuntimeError", "generated supervisor reported failure", ())),
    "refusal_cleanup_failed": (dict(after="model", final=refusal(), fault="cleanup"),
                               ("RuntimeError", "generated supervisor reported failure",
                                (NOTE, "generated supervisor cleanup failed: RuntimeError"))),
    "refusal_before_publication_approval": (dict(after="before-publication", final=refusal()),
                                            ("ValueError", "generated supervisor state changed unexpectedly", (NOTE,))),
    "terminal_exit_two": (dict(after=None, final=b"", exit_status=2),
                          ("RuntimeError", "generated supervisor reported failure", ())),
}


@pytest.mark.parametrize("label", sorted(FAIL_CLOSED))
def test_every_other_ending_fails_closed_as_recorded(tmp_path: Path, label: str) -> None:
    kwargs, expected = FAIL_CLOSED[label]
    outcome, *_ = exercise(_root(tmp_path), **kwargs)
    assert outcome == ("failed", *expected)


def test_the_fail_closed_census_has_exactly_twelve_cases() -> None:
    assert len(FAIL_CLOSED) == 12


def _engine(calls: list, output: bytes = b""):
    def run(argv, **kwargs):
        calls.append(tuple(argv[1:]))

        class Done:
            returncode = 0
            stdout = output
            stderr = b""
        return Done()
    return bind_qualification_outer_engine(Path("/usr/bin/docker"), run=run)


def test_qualification_engine_scopes_its_census_and_keeps_the_legacy_census() -> None:
    calls: list = []
    engine = _engine(calls)
    assert engine["census"]() == set() and engine["legacy_census"]() == set()
    assert calls[0][-1] == "label=org.common-lore-index.phase=" + _QUALIFICATION_PHASE
    assert calls[1][-1] != calls[0][-1] and "rc010-w5-generated-execution1" in calls[1][-1]


@pytest.mark.parametrize("arguments", (
    ("not-a-digest", GRANT, "publication", PIN, 5), (BUNDLE, GRANT, "retire", PIN, 5),
    (BUNDLE, GRANT, "rank", "sha256:short", 5), (BUNDLE, GRANT, "rank", PIN, 11), (BUNDLE, GRANT, "rank", PIN, True),
))
def test_approval_delivery_refuses_malformed_arguments_before_any_command(arguments: tuple) -> None:
    calls: list = []
    bundle, grant, stage, pin, timeout = arguments
    with pytest.raises(ValueError, match="invalid generated qualification approval command"):
        _engine(calls)["deliver_approval_pin"](IDENTIFIER, bundle, grant, stage, pin, timeout=timeout)
    assert calls == []


def test_approval_delivery_runs_one_exact_exec_and_requires_silence() -> None:
    calls: list = []
    assert _engine(calls)["deliver_approval_pin"](IDENTIFIER, BUNDLE, GRANT, "model", PIN, timeout=5) is True
    assert calls == [("--host", SOCKET, "container", "exec", IDENTIFIER, "/usr/local/bin/python", "-I", "-B",
                      "/inputs/startup.py", BUNDLE, GRANT, "deliver-pin", "model", PIN)]
    assert _engine([], b"noise")["deliver_approval_pin"](IDENTIFIER, BUNDLE, GRANT, "model", PIN, timeout=5) is False


# CLOE-RC010-W5-FAILPOINT-TERMINAL1: a declared failure point ends with its failure terminal and a clean exit 0.
def failure_line(point: str) -> bytes:
    record = canonical_bytes({
        "schema": "cloe-w5-heldout-qualification-failure-v1", "point": point, "refusal": FAILURE_REFUSALS[point],
        "reservation_sha256": "1" * 64, "terminal_sha256": "2" * 64,
        "scope": {"catalog_absent": True, "observer_absent": True, "observer_was_login": point == "after_observer",
                  "logins_absent": True}})
    return failure_terminal_line(record, bundle_sha256=BUNDLE, failure_point=point) + b"\n"


@pytest.mark.parametrize("point, after", (("before_observer", "rank"), ("after_observer", "model")))
def test_a_declared_failure_point_returns_its_verified_failure_terminal(tmp_path: Path, point: str, after: str) -> None:
    outcome, approvals, deliveries, events = exercise(_root(tmp_path), after=after, final=failure_line(point),
                                                      exit_status=0, failure_point=point)
    assert outcome[0] == "result", outcome
    assert outcome[1]["schema"] == SUPERVISOR_FAILURE_TERMINAL and outcome[1]["failure_point"] == point
    assert outcome[1]["bundle_sha256"] == BUNDLE and outcome[1]["failure_record"]["point"] == point
    assert approvals == deliveries == list(ORDER[:ORDER.index(after) + 1])
    assert events == ["reserve", "create", "start", "wait", "remove"]


FAILURE_FAIL_CLOSED: dict[str, tuple[dict, tuple]] = {
    "failure_terminal_exit_one": (dict(after="rank", final=failure_line("before_observer"), exit_status=1,
                                       failure_point="before_observer"),
                                  ("RuntimeError", "generated supervisor reported failure", ())),
    "failure_terminal_exit_two": (dict(after="model", final=failure_line("after_observer"), exit_status=2,
                                       failure_point="after_observer"),
                                  ("RuntimeError", "generated supervisor reported failure", ())),
    "failure_terminal_undeclared": (dict(after="rank", final=failure_line("before_observer"), exit_status=0),
                                    ("ValueError", "generated qualification failure terminal out of place", ())),
    "failure_terminal_undeclared_final": (dict(after="grade", final=failure_line("after_observer"), exit_status=0),
                                          ("ValueError", "generated qualification failure terminal undeclared", ())),
    "failure_terminal_other_point": (dict(after="rank", final=failure_line("after_observer"), exit_status=0,
                                          failure_point="before_observer"),
                                     ("ValueError", "generated qualification failure terminal point", ())),
    "declared_point_full_run": (dict(after=None, final=b"", exit_status=0, failure_point="after_observer"),
                                ("ValueError", "generated qualification failure point not reached", ())),
}


@pytest.mark.parametrize("label", sorted(FAILURE_FAIL_CLOSED))
def test_every_other_failure_point_ending_fails_closed(tmp_path: Path, label: str) -> None:
    kwargs, expected = FAILURE_FAIL_CLOSED[label]
    outcome, *_ = exercise(_root(tmp_path), **kwargs)
    assert outcome == ("failed", *expected)


def test_the_supervisor_refuses_an_unknown_failure_point_before_reserving(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="generated qualification failure point$"):
        run_owned_qualification_supervisor(
            engine={}, root=tmp_path, inputs={}, image=IMAGE, bundle_sha256=BUNDLE, grant_sha256=GRANT, name=NAME,
            reserve_start=None, timeout=60, source=SOURCE, owner_plan=PIN, cohort=PIN, approve=None, finish=None,
            failure_point="grade")
