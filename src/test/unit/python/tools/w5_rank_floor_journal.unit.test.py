"""W5 recovery R3b: the host's floor-journal checks over the persisted copies (spec section 3.3; section 9, R3b).

A genuine floor is produced by the real ``run_matched_ranking`` with an ``F1`` fit, copied by the R3a custody,
witnessed by ``issue_rank_terminal_evidence`` and accepted by ``accept_rank_terminal``. Every forged variant that
section 9 lists is rewritten guest-side so that only its own check fails, and each is lowered to a
``technical_failure`` observation with its own code, never a floor.

W5REC-R10 (ruling N10-3): the fixture's rank authority also holds the custody envelope the real rank entry
publishes, so a genuine floor reaches the census, ``verify_floor_rows``, ``verify_floor_chain`` and the
grade-authority and assessment checks, and each one-member root perturbation is refused.
"""

import ast
import inspect
import os
from pathlib import Path
import random

import pytest

from common_lore_index_test_support.retrieval_w5_matched_fixture import bind_synthetic_w5
from retrieval_body_study_files import publish_member
from retrieval_w5_matched_design import Case, plan_slots
from src.test.unit.python.tools.w5_rank_floor_fixtures import FloorRun, floor_service
from w5_rank_custody_envelope import read_rank_custody
import w5_rank_floor_journal as floor_journal
from w5_rank_floor_journal import matched_schedule


@pytest.fixture(autouse=True)
def _service(monkeypatch: pytest.MonkeyPatch) -> None:
    floor_service(monkeypatch)


def test_the_case_free_schedule_equals_plan_slots_on_generated_and_shuffled_cases(tmp_path: Path) -> None:
    pair = bind_synthetic_w5(tmp_path)[0]
    cases: list[Case] = [task.case for task in pair.inputs.tasks]
    expected = tuple((slot.ordinal, slot.arm.value) for slot in plan_slots(cases))
    assert matched_schedule() == expected and len(expected) == 72
    for seed in range(5):
        shuffled = list(cases)
        random.Random(seed).shuffle(shuffled)
        assert tuple((slot.ordinal, slot.arm.value) for slot in plan_slots(shuffled)) == matched_schedule()


def test_a_genuine_floor_is_kept_with_no_exposure(tmp_path: Path) -> None:
    run = FloorRun(tmp_path)
    assert run.run().status == "inconclusive_floor"
    evidence = run.persist()
    assert [path for path, _ in evidence.members] == [
        "ranking/events/.lock", "ranking/events/00000.json", "ranking/events/00001.json",
        "ranking/matched-ranking.json", "terminal.json"]
    witness = run.witness(evidence)
    assert witness.floor_precheck is None and witness.status == "inconclusive_floor"
    observation = run.accept(witness)
    assert (observation.observed_status, observation.refusal, observation.exposure) == (
        "inconclusive_floor", None, "none")
    assert observation.floor_conditions == ("F1_eligible_files",) and observation.technical_conditions == ()
    assert observation.evidence_manifest_sha256 == evidence.manifest_sha256 and observation.ranked_slots == 0


def _rows(run: FloorRun, change) -> None:
    journal = run.journal()
    change(journal["slots"])
    run.write_journal(journal)


def _ranked_row(run: FloorRun) -> None:
    _rows(run, lambda rows: rows[0].update(state="ranked"))


def _reordered(run: FloorRun) -> None:
    def swap(rows):
        rows[0], rows[1] = rows[1], rows[0]
    _rows(run, swap)


def _chain(run: FloorRun, *, prepared=None, closed=None, extra: bool = False) -> None:
    first, last = (event["payload"] for event in run.events())
    chain = [("prepared", (prepared or (lambda value: value))(dict(first)))]
    if extra:
        chain.append(("admitted", {"ordinal": 1, "arm": "native_tools_baseline", "disposition": "ranked"}))
    chain.append(("closed", (closed or (lambda value: value))(dict(last))))
    run.write_chain(chain)


def _set(**values):
    return lambda payload: payload | values


def _without(key):
    return lambda payload: {name: value for name, value in payload.items() if name != key}


def _journal_field(**values):
    return lambda run: run.write_journal(run.journal() | values)


VARIANTS = {
    "ranked-row": (_ranked_row, "w5_rank_floor_rows"),
    "pending-slot": (lambda run: _chain(run, closed=_set(pending_slot=True)), "w5_rank_floor_closed"),
    "reordered-rows": (_reordered, "w5_rank_floor_schedule"),
    "digest-mismatch": (_journal_field(event_seal="sha256:" + "0" * 64), "w5_rank_floor_event_seal"),
    "technical-postflight": (_journal_field(postflight="technical_failure"), "w5_rank_floor_journal_flight"),
    "extra-event": (lambda run: _chain(run, extra=True), "w5_rank_floor_event_census"),
    "extra-event-key": (lambda run: _chain(run, prepared=_set(extra=1)), "w5_rank_floor_event_keys"),
    "missing-event-key": (lambda run: _chain(run, closed=_without("pending_slot")), "w5_rank_floor_event_keys"),
    "other-launch-plan": (lambda run: _chain(run, prepared=_set(launch_plan_sha256="0" * 64)),
                          "w5_rank_floor_launch_plan"),
    "postflight-pins": (lambda run: _chain(run, closed=_set(sqlite_postflight={"forged": True})),
                        "w5_rank_floor_postflight_pins"),
    "pair-digest": (_journal_field(publication_pair_sha256="sha256:" + "1" * 64), "w5_rank_floor_prepared_binding"),
    "other-cases": (_journal_field(cases_sha256="2" * 64), "w5_rank_floor_journal_binding"),
    "grade-authority": (lambda run: publish_member(run.grade, "litter.json", b"{}"), "w5_rank_floor_grade_authority"),
    "assessment": (lambda run: publish_member(run.assessment, "litter.json", b"{}"), "w5_rank_floor_assessment"),
    "rank-authority": (lambda run: publish_member(run.authority, "litter.json", b"{}"), "w5_rank_floor_rank_authority"),
    "missing-custody": (lambda run: (run.authority / f"native-custody-{run.digest}.json").unlink(),
                        "w5_rank_floor_rank_authority"),
}

RANK_BEARING = frozenset({"ranked-row", "extra-event"})


@pytest.mark.parametrize("name", sorted(VARIANTS))
def test_each_forged_floor_is_lowered_to_technical_failure_with_its_code(tmp_path: Path, name: str) -> None:
    forge, code = VARIANTS[name]
    run = FloorRun(tmp_path)
    run.run()
    forge(run)
    observation = run.observe()
    assert (observation.observed_status, observation.refusal) == ("technical_failure", code)
    # A host-parsed journal whose census or row-state checks failed may hold ranks the terminal denied.
    exposure = "ranks_produced_unopened" if name in RANK_BEARING else "none"
    assert observation.exposure == exposure and observation.floor_conditions == ("F1_eligible_files",)


@pytest.mark.parametrize(("change", "code"), (
    ({"exit": "exit_code"}, "w5_rank_floor_exit"),
    ({"exit": "oom_killed"}, "w5_rank_floor_exit"),
    ({"exit": "interrupted"}, "w5_rank_floor_exit"),
    ({"cleanup": False}, "w5_rank_floor_process_cleanup"),
    ({"assessment": None}, "w5_rank_floor_assessment"),
))
def test_each_pre_teardown_fact_lowers_the_floor(tmp_path: Path, change: dict, code: str) -> None:
    from src.test.unit.python.tools.w5_rank_floor_fixtures import Exit
    run = FloorRun(tmp_path)
    run.run()
    exit_ = Exit()
    if "exit" in change:
        setattr(exit_, change["exit"], 1 if change["exit"] == "exit_code" else True)
    run.cleanup_verified = change.get("cleanup", True)
    witness = run.witness(run.persist(), exit=exit_, assessment=change.get("assessment", True))
    assert witness.floor_precheck == code
    observation = run.accept(witness)
    assert (observation.observed_status, observation.refusal) == ("technical_failure", code)


def test_a_terminal_that_is_not_floor_shaped_lowers_the_floor(tmp_path: Path) -> None:
    run = FloorRun(tmp_path)
    run.run()
    terminal = run.terminal()
    run.write_terminal(terminal | {"technical_conditions": ["T10_measurement_drift"]})
    observation = run.observe()
    assert (observation.observed_status, observation.refusal) == ("technical_failure", "w5_rank_floor_terminal")


def _spy(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """Count the host's row and chain checks; ``accept_rank_terminal`` calls them by bare module name."""
    calls = {"verify_floor_rows": 0, "verify_floor_chain": 0}
    for name in calls:
        def counted(*args, _name=name, _real=getattr(floor_journal, name), **kwargs):
            calls[_name] += 1
            return _real(*args, **kwargs)
        monkeypatch.setattr(floor_journal, name, counted)
    return calls


def test_a_genuine_floor_with_the_published_rank_custody_runs_every_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """N10-3: the rank authority holds the custody file ``execute_rank`` publishes, and every floor check runs."""
    calls = _spy(monkeypatch)
    run = FloorRun(tmp_path)
    assert run.run().status == "inconclusive_floor"
    assert sorted(os.listdir(run.authority)) == sorted(
        f"{kind}-{run.digest}.json" for kind in ("native-custody", "reservation", "terminal"))
    custody = read_rank_custody(run.authority, approved_rank_plan_sha256=run.digest,
                                approved_rank_custody_sha256=run.generated.custody_sha256)
    assert custody.plan_sha256 == run.digest
    witness = run.witness(run.persist())
    # None: the exit, terminal, journal, cleanup, census, grade-authority and assessment checks all passed.
    assert witness.floor_precheck is None and calls == {"verify_floor_rows": 0, "verify_floor_chain": 0}
    observation = run.accept(witness)
    assert (observation.observed_status, observation.refusal, observation.exposure) == (
        "inconclusive_floor", None, "none")
    assert calls == {"verify_floor_rows": 1, "verify_floor_chain": 1}


@pytest.mark.parametrize(("name", "code"), (
    ("rank-authority", "w5_rank_floor_rank_authority"), ("missing-custody", "w5_rank_floor_rank_authority"),
    ("grade-authority", "w5_rank_floor_grade_authority"), ("assessment", "w5_rank_floor_assessment"),
))
def test_each_one_member_root_perturbation_refuses_the_genuine_floor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, code: str,
) -> None:
    calls = _spy(monkeypatch)
    run = FloorRun(tmp_path)
    run.run()
    VARIANTS[name][0](run)
    witness = run.witness(run.persist())
    assert witness.floor_precheck == code
    observation = run.accept(witness)
    assert (observation.observed_status, observation.refusal, observation.exposure) == ("technical_failure", code, "none")
    assert calls == {"verify_floor_rows": 0, "verify_floor_chain": 0}


def test_the_fixture_publishes_custody_where_and_when_the_rank_entry_does() -> None:
    """``execute_rank`` publishes custody to the rank authority before ``run_matched_ranking`` ranks there."""
    import w5_native_rank_entry
    tree = ast.parse(inspect.getsource(w5_native_rank_entry.execute_rank))
    calls = {node.func.id: node for node in ast.walk(tree)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    publish, rank = calls["publish_rank_custody"], calls["run_matched_ranking"]
    assert ast.unparse(publish.args[0]) == "RANK_AUTHORITY" and publish.lineno < rank.lineno
    assert {item.arg: ast.unparse(item.value) for item in rank.keywords}["authority_root"] == "RANK_AUTHORITY"


def test_the_floor_checks_never_run_twice_on_a_changed_copy(tmp_path: Path) -> None:
    run = FloorRun(tmp_path)
    run.run()
    witness = run.witness(run.persist())
    (run.evidence / "ranking/events/00001.json").chmod(0o644)
    with pytest.raises(ValueError, match="w5_rank_evidence_member_mode"):
        run.accept(witness)
