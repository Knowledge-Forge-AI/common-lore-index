"""The operational held-out entrypoint spends once and completes end to end; fabricated inputs, no Docker.

Real here: the entrypoint, input loader, provisioning loader, operational provisioner, role-program stager (over
fabricated capsule and model origins), role provisioner, rank and grade control issuance, the deferred grade
release, the held-out owner and lease binders, the maintainer's rank and grade computations, and the held-out
rank check at the study boundary. Faked: the checkout identity, the disposable engine, owner measurement, the
catalog publisher (its files meet the pinned publication inputs), the database primitives and scope closer,
endpoint observation, and the guest study itself (it writes fabricated closed-rank evidence, then waits for the
grade authorization). Model admission is not exercised here; it stays unit-only.

W5REC-R3a: the record is v5. The fake study persists the closed rank through the real copy into the record's
``evidence_root`` (as the sequential supervisor does); the entry re-reads only those copies after teardown.

CALLER6: the rank origin is the real operational render over a synthetic checkout (``rank_source_inputs`` is
faked to bind it), the release wheel is fabricated and checked for real, the archive check is faked (its own unit
test proves it), and the fake study route answers the fresh ranking-retirement query. A grade staging failure
after approval, and a false or failed retirement read, each leave no grade plan, no pending control and a closed
scope.

W5REC-R4a: the run harness moved unchanged to ``w5_heldout_operational_run_fixtures`` (file-length bound). Generated
cohorts then rank for real through the entrypoint (spec sections 3.4 and 9 item 5): an ``F5`` and a partial-generation
``F8`` floor, and ``T4`` and partial ``T7`` technical failures, each exit 3 with ``rank-terminal-observation.json``
bound to the run, its copies and witness, one spent slot, no grade step and a closed scope; an owner raising after it
copied a journal without a terminal is observed under reading R8, with its own code on stderr.
"""

from dataclasses import replace
from hashlib import sha256

import pytest

from common_lore_index_test_support.retrieval_w5_matched_fixture import ready_fit
import w5_generated_capsule_staging
import w5_heldout_operational_caller as caller
from src.test.unit.python.tools.w5_heldout_operational_run_fixtures import GeneratedRun, Run, assert_no_grade_program
from src.test.unit.python.tools.w5_rank_evidence_fixtures import identity
from src.test.unit.python.tools.w5_rank_floor_fixtures import floor_service, shortfall_fit
from w5_rank_evidence_custody import read_rank_evidence
from w5_rank_floor_journal import RANK_TERMINAL_CODE, RANK_TERMINAL_OBSERVATION, parse_rank_terminal_observation


def test_the_operational_entrypoint_spends_once_and_completes_end_to_end(tmp_path, capsys):
    run = Run(tmp_path.resolve())
    w = run.world
    assert run.main() == 0, capsys.readouterr().err
    assert capsys.readouterr().out.strip() == "w5_heldout_operational_primary_complete"
    # One primary slot spent; both observations published and both replies consumed.
    assert len(w.spent()) == 1 and next(iter(w.spent())).startswith("primary-")
    assert sorted(path.name for path in w.outbox.iterdir()) == [caller.GRADE_OBSERVATION, caller.RANK_OBSERVATION]
    assert run.events == ["catalog-published", "maintainer-rank", "rank-admitted", "rank-closed",
                          "rank-evidence-persisted", "maintainer-grade", "grade-released", "scope-closed"]
    # The evidence root holds the persisted journal of the approved plan; the entry re-read it after teardown.
    evidence = w.root / "rank-evidence"
    persisted = read_rank_evidence(evidence, expected_identity=identity(evidence))
    assert persisted == run.study["evidence"] and persisted is not None and persisted.journal_sha256 is not None
    assert persisted.plan_sha256 == run.study["rank_plan"]
    # The maintainer's computed grade plan is the one the binder released, and grade-plan.json was written last.
    assert run.study["approved"] == run.study["maintainer_grade"]
    controls = run.study["grade_controls"]
    assert controls[-1].name == "grade-plan.json" and run.study["plan"] == controls[-1].read_bytes()
    # The grade program was staged from the pinned origin only after approval.
    assert "role-source-manifest.json" in {path.name for path in controls}
    assert {"entry", "grade.py", "tools", "grade_helper.py"} <= set(run.study["grade_source"])
    assert w.events == ["database-created", "database-started", "database-stopped", "database-removed"]
    # The archive was checked once, before the spend, against the record's path, the pin and the owner plan.
    [(path, pin, plan, inspect)] = run.archive_checks
    assert (path, pin, plan) == (w.archive_path, w.pins["oci_archive"], w.plan) and callable(inspect)


def test_a_grade_staging_failure_after_approval_leaves_no_grade_program(tmp_path, capsys, monkeypatch):
    """Finding b, end to end: the real stager fails mid-way after the grade approval matched."""
    run = Run(tmp_path.resolve())
    real = w5_generated_capsule_staging.read_member
    calls = {"grade": 0}

    def failing(root, name, **kwargs):
        if root.name == "source" and root.parent.name == "grade":
            calls["grade"] += 1
            if calls["grade"] > 2:
                raise OSError("fixture: grade origin read failed")
        return real(root, name, **kwargs)

    monkeypatch.setattr(w5_generated_capsule_staging, "read_member", failing)
    assert run.main() == 1
    assert capsys.readouterr().err.strip() == "matched_input:w5_heldout_role_programs_grade_staging"
    assert "maintainer-grade" in run.events and calls["grade"] == 3
    assert_no_grade_program(run)


@pytest.mark.parametrize(("answer", "code"), [
    ((False, True), "matched_input:w5_heldout_grade_plan_retirement"),
    ((True, False), "matched_input:w5_heldout_grade_plan_retirement"),
    ((True, 1), "matched_input:w5_heldout_operational_retirement_query"),
    (None, "matched_input:w5_heldout_operational_retirement_query"),
])
def test_a_false_or_failed_retirement_read_is_observed_after_the_spend_and_closes_the_scope(tmp_path, capsys, answer,
                                                                                               code):
    """Finding d: the fresh read runs after the transition; it fails before the grade approval is requested.

    W5REC-R6b (ruling H3): the run has not entered the grade path, so the spent attempt is observed under reading R8
    from its copies, exit 3, with the read's own code on stderr. The copied v1 terminal is never kept."""
    run = Run(tmp_path.resolve())
    run.retirement = lambda: answer
    assert run.main() == 3
    captured = capsys.readouterr()
    assert captured.err.strip() == code and captured.out.strip() == RANK_TERMINAL_CODE
    assert "maintainer-grade" not in run.events
    names = {path.name for path in run.world.outbox.iterdir()}
    assert caller.GRADE_OBSERVATION not in names and RANK_TERMINAL_OBSERVATION in names
    record = parse_rank_terminal_observation((run.world.outbox / RANK_TERMINAL_OBSERVATION).read_bytes())
    assert record["observed_status"] == "technical_failure" and record["ranked_slots"] is None
    assert record["exposure"] == "ranks_produced_unopened" and record["refusal"].startswith("w5_rank_terminal_")
    assert_no_grade_program(run)


def test_a_replayed_run_refuses_before_any_setup(tmp_path, capsys):
    """The consumed authorization directory (it now holds the replies) refuses before the ledger is read."""
    run = Run(tmp_path.resolve())
    assert run.main() == 0
    capsys.readouterr()
    spent = run.world.spent()
    assert run.main() == 1
    assert capsys.readouterr().err.strip() == "matched_input:w5_heldout_authorization_members"
    assert run.world.spent() == spent


@pytest.mark.parametrize("member", ["rank/controls/role-runtime.json", "grade/source/entry/grade.py"])
def test_a_changed_origin_refuses_before_the_spend(tmp_path, capsys, member):
    run = Run(tmp_path.resolve())
    target = tmp_path.resolve() / "origins" / "capsules" / member
    target.write_bytes(target.read_bytes() + b"# changed\n")
    assert run.main() == 1
    assert capsys.readouterr().err.strip().startswith("matched_input:w5_heldout_role_programs_")
    assert not run.world.spent() and run.events == []


# W5REC-R4a: a generated non-complete rank through the entrypoint (spec sections 3.4 and 9 item 5).


def _observed(run: GeneratedRun, capsys, *, err: str = "") -> dict:
    """Exit 3 with the code; one spent slot; the record bound to the run, the copies and the closed scope."""
    w = run.world
    assert run.main() == 3
    printed = capsys.readouterr()
    assert (printed.out, printed.err) == (RANK_TERMINAL_CODE + "\n", err)
    assert sorted(path.name for path in w.outbox.iterdir()) == [caller.RANK_OBSERVATION, RANK_TERMINAL_OBSERVATION]
    record = parse_rank_terminal_observation((w.outbox / RANK_TERMINAL_OBSERVATION).read_bytes())
    evidence = w.root / "rank-evidence"
    persisted = read_rank_evidence(evidence, expected_identity=identity(evidence))
    assert persisted == run.study["evidence"] and persisted is not None
    assert (record["plan_sha256"], record["evidence_manifest_sha256"], record["journal_sha256"]) == (
        run.study["rank_plan"], persisted.manifest_sha256, persisted.journal_sha256)
    assert record["rank_observation_sha256"] == sha256((w.outbox / caller.RANK_OBSERVATION).read_bytes()).hexdigest()
    assert run.events == ["catalog-published", "maintainer-rank", "rank-admitted", "rank-closed",
                          "rank-evidence-persisted", "scope-closed"]
    assert_no_grade_program(run)
    assert caller.GRADE_OBSERVATION not in {path.name for path in w.outbox.iterdir()}
    return record


def _witnessed(record: dict, run: GeneratedRun) -> None:
    witness = run.study["witness"]
    assert (record["terminal_sha256"], record["observed_status"], record["measurement_sha256"]) == (
        witness.terminal_sha256, witness.status, witness.measurement_sha256)
    assert (record["planned_slots"], record["ranked_slots"], record["refused_slots"]) == (72, 0, 0)


@pytest.mark.parametrize(("rank", "floor"), [
    ({"entries": {0: 2}}, "F5_multi_entry_file"),
    ({"unprovisioned": True, "make_fit": shortfall_fit(query_tokens=513)}, "F8_record_tokens"),
], ids=("F5", "partial-generation-F8"))
def test_a_generated_below_floor_run_publishes_the_floor_and_exits_3(tmp_path, capsys, monkeypatch, rank, floor):
    floor_service(monkeypatch)
    run = GeneratedRun(tmp_path.resolve(), **rank)
    record = _observed(run, capsys)
    _witnessed(record, run)
    assert (record["observed_status"], record["floor_conditions"], record["technical_conditions"]) == (
        "inconclusive_floor", [floor], [])
    assert record["exposure"] == "none" and run.study["witness"].floor_precheck is None


@pytest.mark.parametrize(("rank", "technical"), [
    ({"make_fit": lambda pair, _plan: replace(ready_fit(pair), query_tokens=dict(ready_fit(pair).query_tokens)
                                              | {min(ready_fit(pair).query_tokens): 0})}, "T4_zero_token_record"),
    ({"unprovisioned": True, "make_fit": shortfall_fit()}, "T7_fusion_component_unready"),
], ids=("T4", "partial-T7"))
def test_a_generated_technical_failure_publishes_its_condition_and_exits_3(tmp_path, capsys, monkeypatch, rank,
                                                                           technical):
    floor_service(monkeypatch)
    run = GeneratedRun(tmp_path.resolve(), **rank)
    record = _observed(run, capsys)
    _witnessed(record, run)
    assert (record["observed_status"], record["floor_conditions"], record["technical_conditions"]) == (
        "technical_failure", [], [technical])
    assert record["exposure"] == "none"


def test_an_owner_raising_after_copying_a_journal_without_a_terminal_is_observed(tmp_path, capsys, monkeypatch):
    """Reading R8 through the entrypoint: no witness, so null counts, and the unread journal is exposed."""
    floor_service(monkeypatch)
    run = GeneratedRun(tmp_path.resolve(), entries={0: 2}, raise_after_copy=True)
    record = _observed(run, capsys, err="matched_input:w5_generated_guest_failure\n")
    assert record["terminal_sha256"] is None and record["journal_sha256"] is not None
    assert (record["observed_status"], record["planned_slots"], record["ranked_slots"]) == (
        "technical_failure", None, None)
    assert record["exposure"] == "ranks_produced_unopened"
