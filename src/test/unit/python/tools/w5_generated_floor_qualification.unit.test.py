"""W5REC-R7: G carries a non-complete rank terminal's witness to the host, which accepts it as FLOOR-QUALIFIED.

W5 recovery spec sections 3.3, 3.4, 8.3 and 9 item 11; Appendix F, readings R1 and R6. The witness comes from a genuine
``F5`` floor: the real held-out ``run_matched_ranking`` with two lexical entries for one file, the real sequential
supervisor and the real R3b witness (``supervise_floor``). The inner module's ``write_rank_terminal_frame`` writes it
whole, and the unchanged startup's TERMINAL line binds its digest and length (``startup_output``). The real host
supervisor and stage driver read it from a fake outer engine, and ``accept_floor_terminal`` accepts it on the
persisted copies. The end-to-end run through the runner is in ``w5_generated_floor_end_to_end.unit.test.py``. No
Docker is used.
"""

import ast
from dataclasses import asdict
import io
import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.w5_native_qualification_host_cases import PHASE8
from retrieval_supplement_primitives import canonical_bytes, digest_json
from src.test.unit.python.tools.w5_generated_floor_fixtures import (
    PIN, STARTUP_TERMINAL, F5Run, OuterEngine, outer_inputs, startup_output,
)
from src.test.unit.python.tools.w5_rank_evidence_fixtures import identity
from src.test.unit.python.tools.w5_rank_floor_fixtures import FloorRun, shortfall_fit, supervise_floor
import run_w5_generated_qualification as runner
from w5_native_qualification_attempt import FLOOR_STAGES, STAGES, sha
from w5_native_qualification_floor import (
    FLOOR_QUALIFIED_SCHEMA, accept_floor_terminal, verify_floor_qualified_record, write_floor_qualified,
)
from w5_native_qualification_live_stages import bind_host_stage_driver
from w5_native_qualification_stage_frames import (
    FRAME_LIMIT, SUPERVISOR_RANK_TERMINAL, rank_terminal_line, read_rank_terminal_frame, write_rank_terminal_frame,
)
from w5_native_qualification_supervisor import run_owned_qualification_supervisor
from w5_native_rank_exit_witness import parse_rank_terminal_witness

BUNDLE, GRANT = "c" * 64, "d" * 64
SOURCE = ("e" * 40, "f" * 40)
HOST = "w5_qualification_host_"


@pytest.fixture
def floor(tmp_path: Path, monkeypatch) -> tuple[F5Run, bytes]:
    run = F5Run(tmp_path / "floor")
    record = supervise_floor(run, monkeypatch)
    witness = parse_rank_terminal_witness(record)
    assert (witness.status, witness.floor_conditions, witness.technical_conditions, witness.floor_precheck) == (
        "inconclusive_floor", ("F5_multi_entry_file",), (), None)
    return run, record


# The frame.


def test_the_rank_terminal_frame_round_trips_the_witness_whole(floor) -> None:
    _, record = floor
    line = rank_terminal_line(record, bundle_sha256=BUNDLE)
    assert line is not None and len(line) <= FRAME_LIMIT and line == canonical_bytes(json.loads(line))
    assert read_rank_terminal_frame(line, bundle_sha256=BUNDLE) == {
        "schema": SUPERVISOR_RANK_TERMINAL, "bundle_sha256": BUNDLE, "witness": record,
        "witness_sha256": sha(record), "witness_bytes": len(record)}


def test_other_inner_results_are_not_rank_terminal_frames(floor) -> None:
    terminal = canonical_bytes({"schema": "cloe-w5-matched-ranking-terminal-v1", "report": {}})
    for value in (terminal, b"not json", None, canonical_bytes({"schema": "cloe-w5-heldout-qualification-failure-v1"})):
        assert rank_terminal_line(value, bundle_sha256=BUNDLE) is None
    for raw in (b"{", canonical_bytes({"schema": "cloe-w5-generated-supervisor-terminal-v1"})):
        assert read_rank_terminal_frame(raw, bundle_sha256=BUNDLE) is None


def test_a_non_canonical_or_oversized_witness_refuses_instead_of_falling_through(floor) -> None:
    _, record = floor
    loose = json.dumps(json.loads(record), indent=1).encode()
    with pytest.raises(ValueError, match="w5_qualification_rank_terminal_record_bytes"):
        rank_terminal_line(loose, bundle_sha256=BUNDLE)
    large = canonical_bytes(json.loads(record) | {"padding": "x" * FRAME_LIMIT})
    with pytest.raises(ValueError, match="w5_qualification_rank_terminal_frame_binding"):
        rank_terminal_line(large, bundle_sha256=BUNDLE)


@pytest.mark.parametrize("change", ("bundle", "loose", "schema", "extra", "witness"))
def test_a_frame_off_its_binding_is_refused(floor, change: str) -> None:
    _, record = floor
    row = json.loads(rank_terminal_line(record, bundle_sha256=BUNDLE))
    raw = {"bundle": lambda: canonical_bytes(row | {"bundle_sha256": "0" * 64}),
           "loose": lambda: json.dumps(row).encode(),
           "schema": lambda: canonical_bytes(row | {"witness": row["witness"] | {"schema": "other"}}),
           "extra": lambda: canonical_bytes(row | {"extra": 1}),
           "witness": lambda: canonical_bytes(row | {"witness": "text"})}[change]()
    with pytest.raises(ValueError, match="w5_qualification_rank_terminal_frame"):
        read_rank_terminal_frame(raw, bundle_sha256=BUNDLE)


def test_the_startup_is_unchanged_and_prints_this_terminal() -> None:
    """The startup is a declared dynamic boundary owner: R7 leaves it byte-identical and emits from the inner module."""
    startup = (runner.SOURCE / "tools/w5_native_qualification_startup.py").read_text()
    assert startup.count(STARTUP_TERMINAL) == 1 and "rank_terminal" not in startup
    inner = (runner.SOURCE / "tools/w5_native_qualification_inner.py").read_text()
    tree = ast.parse(inner)
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and getattr(node.func, "id", None) == "write_rank_terminal_frame"]
    assert len(calls) == 1
    assert ("terminal = run_heldout_qualification(home=home, observer=None, **qualification)\n"
            "            # W5REC-R7: a witness record reaches the host whole in this frame, before the startup's "
            "TERMINAL line.\n"
            "            write_rank_terminal_frame(terminal, bundle_sha256=sha256(raw).hexdigest(), "
            "stream=sys.stdout.buffer)\n"
            "            return terminal\n") in inner


def test_any_other_inner_result_writes_nothing_before_the_terminal(floor) -> None:
    _, record = floor
    for value in (canonical_bytes({"schema": "cloe-w5-matched-ranking-terminal-v1"}), b"not json"):
        stream = io.BytesIO()
        write_rank_terminal_frame(value, bundle_sha256=BUNDLE, stream=stream)
        assert stream.getvalue() == b""
    output = startup_output(record, BUNDLE).splitlines()
    assert len(output) == 2 and read_rank_terminal_frame(output[0], bundle_sha256=BUNDLE)["witness"] == record


# A fake outer engine over the real host supervisor and stage driver (``OuterEngine``).


def _exchange(root: Path, final: bytes | None, *, after: str, failure_point=None, exit_status: int = 0,
              partial: bool = False) -> tuple[Any, list, OuterEngine]:
    """The real host supervisor and driver over the fake engine; approvals only record their stage."""
    root.mkdir(mode=0o700)
    root = root.resolve()
    inputs = outer_inputs(root)
    engine = OuterEngine(root, inputs, bundle=BUNDLE, grant=GRANT, image="sha256:" + GRANT, source=SOURCE,
                         cohort=PIN, owner_plan=PIN, launch=PIN, after=after, final=final, exit_status=exit_status,
                         partial=partial)
    approvals: list[str] = []
    now = [0.0]

    def pause(seconds):
        now[0] += max(seconds, 0.01)

    def approve_stage(stage, frame, deadline, check_live):
        check_live()
        approvals.append(stage)
        return PIN

    def approve_publication(observation, deadline, check_live):
        approvals.append("publication")
        return PIN

    finish = bind_host_stage_driver(bundle_sha256=BUNDLE, grant_sha256=GRANT, approve=approve_stage,
                                    failure_point=failure_point, clock=lambda: now[0], pause=pause)
    try:
        result = run_owned_qualification_supervisor(
            engine=engine.bound(), root=root, inputs=inputs, image="sha256:" + GRANT, bundle_sha256=BUNDLE,
            grant_sha256=GRANT, name="cloe-w5-supervisor-" + "b" * 32, reserve_start=lambda *_: True, timeout=60,
            source=SOURCE, owner_plan=PIN, cohort=PIN, approve=approve_publication, finish=finish,
            failure_point=failure_point, clock=lambda: now[0], pause=pause)
    except Exception as error:  # the outcome under test
        return ("failed", str(error)), approvals, engine
    return ("result", result), approvals, engine


@pytest.mark.parametrize("after", ("rank", "model"))
def test_the_host_supervisor_returns_the_frame_in_place_of_the_next_stage_frame(tmp_path: Path, floor,
                                                                                after: str) -> None:
    # The guest prints the frame and its TERMINAL line and exits before the driver polls (the exit-before-poll
    # race): the model and grade slots read with terminal semantics and admit the TERMINAL line already following.
    _, record = floor
    output = startup_output(record, BUNDLE)
    outcome, approvals, engine = _exchange(tmp_path / "x", output, after=after)
    assert outcome == ("result", read_rank_terminal_frame(output.splitlines()[0], bundle_sha256=BUNDLE))
    stages = list(STAGES[:STAGES.index(after) + 1])
    assert approvals == stages and engine.deliveries == stages
    assert engine.events == ["create", "start", "wait", "remove"]


@pytest.mark.parametrize(("after", "failure_point", "final", "exit_status", "partial", "message"), (
    ("publication", None, "pair", 0, False, "stage stream"),
    ("activation", None, "pair", 0, False, "stage stream"),
    ("grade", None, "pair", 0, False, "stage stream"),
    ("publication", None, "frame", 0, False, "rank terminal out of place"),
    ("activation", None, "frame", 0, False, "rank terminal out of place"),
    ("grade", None, "frame", 0, False, "rank terminal out of place"),
    ("model", "after_observer", "frame", 0, False, "rank terminal out of place"),
    ("model", "after_observer", "pair", 0, False, "stage stream"),
    ("rank", "before_observer", "frame", 0, False, "rank terminal out of place"),
    ("model", None, "frame", 0, False, "exited without terminal"),
    ("model", None, "pair", 0, True, "exited with partial terminal"),
    ("model", None, "pair", 2, False, "generated supervisor reported failure"),
    ("model", None, "other-terminal", 0, False, "generated qualification rank terminal"),
    ("model", None, "trailing", 0, False, "stage stream"),
    ("model", None, "refusal-terminal", 0, False, "generated supervisor terminal identity"),
))
def test_the_frame_anywhere_else_or_with_a_failure_point_or_a_failed_exit_fails_closed(
        tmp_path: Path, floor, after, failure_point, final, exit_status, partial, message) -> None:
    _, record = floor
    output = {
        "pair": lambda: startup_output(record, BUNDLE),
        "frame": lambda: startup_output(record, BUNDLE).splitlines(keepends=True)[0],
        "other-terminal": lambda: startup_output(record, BUNDLE, terminal=record + b" "),
        "trailing": lambda: startup_output(record, BUNDLE) + b"{}\n",
        "refusal-terminal": lambda: startup_output(record, BUNDLE).splitlines(keepends=True)[0] + canonical_bytes(
            {"schema": "cloe-w5-generated-supervisor-refusal-v1", "reason": "w5_generated_refusal"}) + b"\n",
    }[final]()
    outcome, approvals, engine = _exchange(tmp_path / "x", output, after=after, failure_point=failure_point,
                                           exit_status=exit_status, partial=partial)
    assert outcome[0] == "failed" and message in outcome[1]
    assert "grade" not in approvals or after == "grade"


def test_a_stage_frame_followed_by_anything_at_a_witness_slot_fails_closed(tmp_path: Path) -> None:
    # The model slot reads two lines for the frame's sake; any other first line must stand alone, before approval.
    outcome, approvals, _ = _exchange(tmp_path / "x", None, after="rank")
    assert outcome[0] == "failed" and "stage stream" in outcome[1] and "model" not in approvals


def test_a_frame_for_another_bundle_fails_closed(tmp_path: Path, floor) -> None:
    _, record = floor
    outcome, _, _ = _exchange(tmp_path / "x", startup_output(record, "0" * 64), after="model")
    assert outcome[0] == "failed" and "w5_qualification_rank_terminal_frame_binding" in outcome[1]


# Host acceptance after teardown, on the persisted copies.


def _terminal(record: bytes, bundle: str = BUNDLE) -> dict:
    frame = read_rank_terminal_frame(rank_terminal_line(record, bundle_sha256=bundle), bundle_sha256=bundle)
    assert frame is not None
    return frame


def _accept(run: F5Run, terminal: dict, **changes) -> dict:
    return dict(bundle_sha256=BUNDLE, approved=list(FLOOR_STAGES), expected_floor=True,
                rank_plan_sha256="sha256:" + run.digest, rank_observation_sha256="sha256:" + "7" * 64,
                evidence_root=run.evidence, evidence_identity=identity(run.evidence),
                commitment_sha256=run.commitment) | changes


@pytest.mark.parametrize("prefixed", (True, False))
def test_an_expected_floor_writes_the_floor_qualified_record(tmp_path: Path, floor, capsys, prefixed: bool) -> None:
    run, record = floor
    root = (tmp_path / "run").resolve()
    root.mkdir()
    plan = "sha256:" + run.digest if prefixed else run.digest
    write_floor_qualified(root, PHASE8, _terminal(record), **_accept(run, _terminal(record), rank_plan_sha256=plan))
    raw = (root / f"evidence/{PHASE8}-FLOOR-QUALIFIED.json").read_bytes()
    value = json.loads(raw)
    assert value["schema"] == FLOOR_QUALIFIED_SCHEMA and value["stages_approved"] == list(FLOOR_STAGES)
    assert canonical_bytes(value["witness"]) == record and value["witness_sha256"] == sha(record)
    assert value["observation"]["observed_status"] == "inconclusive_floor"
    assert value["observation"]["floor_conditions"] == ["F5_multi_entry_file"]
    assert value["observation"]["plan_sha256"] == run.digest and value["observation"]["rank_observation_sha256"] == "7" * 64
    verify_floor_qualified_record(raw, {"bundle_sha256": BUNDLE,
                                        "evidence_manifest_sha256": value["evidence_manifest_sha256"]})
    printed = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert printed[-1] == {"floor_qualified": sha(raw), "stages_approved": list(FLOOR_STAGES)}
    assert printed[-2]["refusal"] is None and printed[-2]["rank_terminal"]["exposure"] == "none"
    with pytest.raises(FileExistsError):
        write_floor_qualified(root, PHASE8, _terminal(record), **_accept(run, _terminal(record)))


@pytest.mark.parametrize("change", (
    {"expected_floor": None}, {"expected_floor": False}, {"approved": list(STAGES[:3])}, {"approved": list(STAGES)},
    {"bundle_sha256": "0" * 64},
))
def test_anything_but_an_expected_floor_after_four_approvals_refuses_without_a_record(tmp_path: Path, floor,
                                                                                    change: dict) -> None:
    run, record = floor
    root = (tmp_path / "run").resolve()
    root.mkdir()
    with pytest.raises(ValueError, match=HOST + "rank_terminal$"):
        write_floor_qualified(root, PHASE8, _terminal(record), **_accept(run, _terminal(record), **change))
    assert not (root / "evidence").exists()


@pytest.mark.parametrize(("change", "code"), (
    ({"rank_plan_sha256": "sha256:" + "0" * 64}, "w5_rank_terminal"),
    ({"commitment_sha256": "sha256:" + "0" * 64}, "w5_rank_terminal_commitment"),
    ({"rank_plan_sha256": "plan"}, HOST + "rank_terminal_digest"),
    ({"rank_observation_sha256": None}, HOST + "rank_terminal_digest"),
))
def test_another_plan_or_commitment_refuses_without_a_record(tmp_path: Path, floor, change: dict, code: str) -> None:
    run, record = floor
    with pytest.raises(ValueError, match=code):
        accept_floor_terminal(_terminal(record), **_accept(run, _terminal(record), **change))


@pytest.mark.parametrize("make_fit", ("below_floor", "shortfall"))
def test_another_floor_condition_or_a_technical_condition_refuses(tmp_path: Path, monkeypatch, make_fit: str) -> None:
    run = FloorRun(tmp_path / "other") if make_fit == "below_floor" else FloorRun(
        tmp_path / "other", make_fit=lambda pair: shortfall_fit()(pair, run.digest))
    record = supervise_floor(run, monkeypatch)
    witness = parse_rank_terminal_witness(record)
    assert witness.floor_conditions != ("F5_multi_entry_file",) or witness.technical_conditions
    terminal = _terminal(record)
    with pytest.raises(ValueError, match=HOST + "rank_terminal$"):
        accept_floor_terminal(terminal, bundle_sha256=BUNDLE, approved=list(FLOOR_STAGES), expected_floor=True,
                              rank_plan_sha256=run.digest, rank_observation_sha256="7" * 64, evidence_root=run.evidence,
                              evidence_identity=identity(run.evidence),
                              commitment_sha256=digest_json(asdict(run.plan.commitment)))


def test_a_lowered_floor_on_a_rank_bearing_journal_refuses(tmp_path: Path, monkeypatch, capsys) -> None:
    """Appendix F reading R7: a forged ranked row lowers the floor and is exposed, so it never qualifies."""
    run = F5Run(tmp_path / "lowered")

    def ranked_row(floor_run: FloorRun) -> None:
        journal = floor_run.journal()
        journal["slots"][0].update(state="ranked")
        floor_run.write_journal(journal)

    record = supervise_floor(run, monkeypatch, guest=ranked_row)
    with pytest.raises(ValueError, match=HOST + "rank_terminal$"):
        accept_floor_terminal(_terminal(record), **_accept(run, _terminal(record)))
    printed = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert printed["refusal"] == "w5_rank_floor_rows"
    assert (printed["rank_terminal"]["observed_status"], printed["rank_terminal"]["exposure"]) == (
        "technical_failure", "ranks_produced_unopened")
