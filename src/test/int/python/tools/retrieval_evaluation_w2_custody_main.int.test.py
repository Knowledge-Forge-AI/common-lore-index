"""Generated rehearsal of W2 attempt-2 run order R1 to R9 through the custodian CLI (W2-BUILD-12; W2-RERUN-5).

Every input is generated: ``w2_feasible_world.feasible_rows`` over the cohort world. Each step runs
``retrieval_evaluation_w2_custody_main.main`` in process with the approvals the previous steps printed
(``w2_custody_rehearsal``); every printed line must carry exactly its approval's digests (steps 3 to 9; ``cells`` adds
its iteration, verdict and census) and no path or case text. PostgreSQL is one labelled container. The run order is:

- R1 ``intake``. Then two generated ``select`` refusals that write nothing: an exclusions document excluding both
  candidates of one slot (``w2_selection:unfilled_slot``) and a fourth-iteration document with ``--iteration 5``
  (``w2_cell_feasibility:iteration``), each behind a generated ``cells`` approval naming its digest.
- Iteration 1: ``select``, ``setup``, ``witness``, then RD (``diagnose`` with iteration 1's own digests as the
  attempt digests, report mode 0600), then ``cells``. ``cells --iteration 5`` refuses first. The verdict must be
  ``infeasible``, by co-selected captured-text files on slot 10's native route. Then the retirement: iteration 1's
  outputs stay under ``iter-1/out``, its source and work roots are removed and its four databases dropped and checked
  gone.
- Iteration 2: ``select --iteration 2`` over iteration 1's exclusions and ``cells`` approval, ``setup``, ``witness``
  and ``cells``, which must print ``feasible``.
- R5 ``seal``: identical generated attempt-1 binding and scorecard files refuse ``w2_seal:prior_attempt`` with no
  root. Then the seal takes iteration 1's record and ``cells`` approval as the prior chain, generated attempt-1 files,
  the ten design-dispatch outcome runs and the generated supplement inputs (W2-SUPP-4: base ledger and disposition,
  pairs index, supplement pairs, attempt-1 selection, supplement journals and files, probe receipts and attempt 2's
  three files), and writes ten documents and the binding over custody record v3.
- R6 to R9 run through the ported ``execute_study`` on iteration 2's roots, as in W2-BUILD-12: the rank runs in a
  real role through the shipped live bootstrap (216 slots, 36 frames); a failing before-guard consumes nothing; the
  teardown removes the three roots and drops the eight databases before ``release``; the grade runs the shipped grade
  role through the generated pin bootstrap. No ``w2c_`` database survives, and the study-label census is empty.

Under the integration sandbox the role image is the run-managed canonical runtime image, which has no ``git`` for the
native baseline, so the role also binds the sandbox's own ``/usr/bin`` read-only (see ``w2_custody_world.role_image``).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import dataclasses
import json
import os
from pathlib import Path
import shutil
import stat
from typing import Any

import pytest

from common_lore_index_test_support.postgres_container_config import TEST_POSTGRES_IMAGE
from common_lore_index_test_support.w2_cohort_world import CRITERIA_PATH, CohortWorld
from common_lore_index_test_support.w2_council_intake_world import canon, descriptor
from common_lore_index_test_support.w2_custody_rehearsal import Iteration, Rehearsal, generated_approval
from common_lore_index_test_support.w2_custody_world import (
    anchor_hook, docker_wrapper, grade_role, labelled_postgres, role_image, world_pins,
)
from common_lore_index_test_support.w2_feasible_world import exclusions_chain, feasible_rows, slot_10
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH
import retrieval_evaluation_w2_custody_grade as custody_grade
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_custody_main as custody_main
import retrieval_evaluation_w2_custody_rank as custody_rank
from retrieval_evaluation_w2_rank_adapters import SEALED_STUDY_LABEL
from retrieval_evaluation_w2_rank_exit import read_rank_exit
from retrieval_evaluation_w2_rank_supervisor import DockerCli
from retrieval_evaluation_w2_setup import DATABASE_KEYS
from retrieval_supplement_primitives import digest_bytes

ATTEMPT = "generated-w2-seal"
OTHER_DIGEST = "sha256:" + "e" * 64


def _write(root: Path, name: str, raw: bytes) -> str:
    path = root / name
    path.write_bytes(raw)
    return str(path)


def _census(docker: DockerCli) -> list[str]:
    label = f"label=org.common-lore-index.phase={SEALED_STUDY_LABEL}"
    return docker("ps", "-aq", "--no-trunc", "--filter", label).decode("ascii").split()


@pytest.fixture
def docker(tmp_path: Path) -> tuple[DockerCli, str]:
    found = shutil.which("docker") or "/usr/local/bin/docker"
    if not Path(found).exists():
        pytest.fail("the W2 custody rehearsal needs a Docker CLI")
    path = str(docker_wrapper(tmp_path / "docker", found))
    cli = DockerCli(path)
    if cli("info", "--format", "{{.Architecture}}").strip() not in {b"aarch64", b"arm64"}:
        pytest.skip("the W2 study engine requires a native arm64 Docker engine")
    assert _census(cli) == []
    return cli, path


def _generated_refusals(run: Rehearsal, world: CohortWorld, inputs: dict[str, str]) -> None:
    """``select`` at k > 1 over generated exclusions: an unfilled slot and the iteration cap; nothing is written."""
    rows = world.rows
    probe = Iteration(run.path("refused"), 2)
    run.private("refused/iter-2/out")
    unfilled, = exclusions_chain((descriptor(rows[8]), descriptor(rows[9])))
    capped = exclusions_chain(*[(descriptor(rows[index]),) for index in (14, 15, 16, 17)])[-1]
    for name, document, iteration, code in (("unfilled", unfilled, 2, "w2_selection:unfilled_slot"),
                                            ("capped", capped, 5, "w2_cell_feasibility:iteration")):
        path = Path(_write(run.path("refused"), f"{name}.json", document))
        run.approvals[name] = generated_approval(run.path(f"approval-{name}.json"), "cells", {
            "cell_feasibility_sha256": OTHER_DIGEST, "cell_exclusions_sha256": digest_bytes(document)})
        options = dataclasses.replace(probe, k=iteration).select(inputs, ALLOCATION_PATH, CRITERIA_PATH,
                                                                 exclusions=path)
        run.refused("select", options, code, approvals=("intake", name))
    assert sorted(os.listdir(run.path("refused"))) == ["capped.json", "iter-2", "unfilled.json"]
    assert os.listdir(probe.out) == []


def _iteration(run: Rehearsal, cycle: Iteration, inputs: dict[str, str], database: Any, *,
               exclusions: Path | None, diagnose: bool) -> dict[str, Any]:
    """R2.k to R4b.k: select, setup, witness, RD at k = 1, cells; returns the ``cells`` line."""
    run.private(f"iter-{cycle.k}/out")
    select_approvals = ("intake",) if cycle.k == 1 else ("intake", f"cells-{cycle.k - 1}")
    selected = run.step("select", cycle.select(inputs, ALLOCATION_PATH, CRITERIA_PATH, exclusions=exclusions),
                        approvals=select_approvals, key=cycle.key("select"))
    assert selected["iteration"] == cycle.k and selected["selected"] == 12
    for name in cycle.databases.values():
        database.sql(f'CREATE DATABASE "{name}"')
    run.step("setup", cycle.setup(database.options()), approvals=cycle.approvals("select"), key=cycle.key("setup"))
    run.step("witness", cycle.witness(ALLOCATION_PATH, CRITERIA_PATH, database.psql),
             approvals=cycle.approvals("select", "setup"), key=cycle.key("witness"))
    live = cycle.approvals("select", "setup", "witness")
    if diagnose:
        tasks = [task["task_id"] for task in json.loads(cycle.file("catalog").read_bytes())["tasks"]]
        report = run.read_only("diagnose", cycle.diagnose(database.psql, selected, tasks[3:4]), approvals=live)
        assert report["reach_diagnosis_sha256"] == digest_bytes(cycle.file("reach-diagnosis").read_bytes())
        assert stat.S_IMODE(os.stat(cycle.file("reach-diagnosis")).st_mode) == 0o600
    cells = cycle.cells(ALLOCATION_PATH, CRITERIA_PATH, database.psql, inputs["inventory"], exclusions=exclusions)
    run.refused("cells", cycle.cells(ALLOCATION_PATH, CRITERIA_PATH, database.psql, inputs["inventory"], iteration=5,
                                     exclusions=exclusions, outputs="-refused"),
                "w2_cell_feasibility:iteration", approvals=live)
    return run.step("cells", cells, approvals=live, key=cycle.key("cells"))


def test_the_custodian_rehearses_attempt_two(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                            monkeypatch: pytest.MonkeyPatch, docker: tuple[DockerCli, str]) -> None:
    cli, docker_path = docker
    root = tmp_path.resolve()
    rows = feasible_rows()
    candidate_a, candidate_b = slot_10(rows)
    (root / "world").mkdir()
    world = CohortWorld(root / "world", rows)
    world.pin(monkeypatch)
    monkeypatch.setattr(custody_io, "check_interpreter", lambda: None)
    monkeypatch.setattr(custody_io, "candidate_sources",
                        lambda checkout: {"tools/generated_closure.py": b"generated closure member"})
    monkeypatch.setattr(custody_grade, "grade_role", lambda: grade_role(world_pins(world)))
    run = Rehearsal(root, capsys)
    files = run.private("files")
    intake_world, documents = world.sw.world, world.documents
    inputs = {name: _write(files, f"{name}.json", raw) for name, raw in documents.items()}
    inputs["screen-inputs"] = _write(files, "screen.json", canon(intake_world.screen))
    inputs["pair-ledger"] = str(run.path("pair-ledger.json"))
    sdk, borrowed = role_image(cli)
    if borrowed:
        shipped = custody_rank.live_rank_role
        monkeypatch.setattr(custody_rank, "live_rank_role", lambda *args: dataclasses.replace(
            shipped(*args), mounts=(*shipped(*args).mounts, *((path, False) for path in borrowed))))
    postgres_image = _image(cli, TEST_POSTGRES_IMAGE)

    # R1: attestation and intake; the eligible census is the generated world's 23.
    intake = run.step("intake", [
        "--pending-ledger", inputs["pending_ledger"], "--inventory", inputs["inventory"], "--history",
        inputs["history"], "--screen-inputs", inputs["screen-inputs"], "--body-root", str(intake_world.bodies),
        "--disposition", inputs["disposition"], "--label-map", inputs["label_map"],
        "--attestation-output", str(run.path("attestation.json")), "--pair-ledger-output", inputs["pair-ledger"]])
    assert intake["eligible"] == 23 and intake["pairs"] == 1140
    assert run.path("pair-ledger.json").read_bytes() == documents["pair_ledger"]
    _generated_refusals(run, world, inputs)
    first, second = Iteration(root, 1), Iteration(root, 2)

    with labelled_postgres(cli, docker_path, postgres_image, run.private("pg")) as database:
        cells_1 = _iteration(run, first, inputs, database, exclusions=None, diagnose=True)
        assert run.outputs["select-1"]["selection_sha256"] == digest_bytes(documents["selection"])
        # Allocation v2's census of 46 (ADR 0243), less slot 10's native route.
        assert cells_1["verdict"] == "infeasible" and cells_1["census"]["planned_feasible"] == 45
        assert json.loads(first.file("selection").read_bytes())["selected"][9] == candidate_a
        exclusions = first.file("cell-exclusions")
        assert cells_1["cell_exclusions_sha256"] == digest_bytes(exclusions.read_bytes())
        # Iteration recovery: keep iter-1/out, remove the roots and drop the four databases.
        for path in (first.work, first.sources):
            shutil.rmtree(path)
        for name in first.databases.values():
            database.sql(f'DROP DATABASE "{name}"')
        assert not set(first.databases.values()) & database.names()

        cells_2 = _iteration(run, second, inputs, database, exclusions=exclusions, diagnose=False)
        assert json.loads(second.file("selection").read_bytes())["selected"][9] == candidate_b
        assert cells_2["verdict"] == "feasible" and cells_2["cell_exclusions_sha256"] == digest_bytes(
            exclusions.read_bytes())
        assert not second.file("cell-exclusions").exists()

        # R5: the seal; identical attempt-1 files refuse first, and no custody root is made.
        custody = run.path("custody-root")
        seal_files = {"pair-ledger": run.path("pair-ledger.json"), "attestation": run.path("attestation.json"),
                      "allocation": ALLOCATION_PATH, "criteria": CRITERIA_PATH,
                      "cell-feasibility": second.file("cell-feasibility"), "cell-exclusions": exclusions}
        for name in ("overlap", "selection", "projection", "catalog", "catalog-receipt", "destinations",
                     "setup-receipt", "exposure", "witness-receipt"):
            seal_files[name] = second.file(name)
        for name in ("pending_ledger", "disposition", "inventory", "history", "label_map", "calibration",
                     "base_pending_ledger", "base_disposition", "pairs_index", "supplement_pairs", "prior_selection"):
            seal_files[name.replace("_", "-")] = Path(inputs[name])
        seal_files.update({name: path for name, path in world.supplement_files.items()})
        seal_options = [
            *[item for name, path in seal_files.items() for item in (f"--{name}", str(path))],
            *[item for name, path in world.journals for item in ("--member-journal", f"{name}={path}")],
            *[item for role, path in world.runs for item in ("--dispatch-run", f"{role}={path}")],
            *[item for role, path in world.outcome_runs for item in ("--outcome-run", f"{role}={path}")],
            *[item for name, path in world.supplement_journals for item in ("--supplement-journal", f"{name}={path}")],
            *[item for path in world.scenario.receipts for item in ("--probe-receipt", str(path))],
            "--prior-cells", str(first.file("cell-feasibility")), "--prior-cells-approval",
            str(run.approvals["cells-1"]), "--prompter-review", str(world.review), "--prompter", "generated-prompter",
            "--attempt-id", ATTEMPT, "--custody-root", str(custody)]
        seal_approvals = ("intake", *second.approvals("select", "setup", "witness", "cells"))
        run.refused("seal", [*seal_options, "--prior-binding", str(world.prior_binding), "--prior-scorecard",
                             str(world.prior_binding)], "w2_seal:prior_attempt", approvals=seal_approvals)
        assert not os.path.lexists(custody)
        run.step("seal", [*seal_options, "--prior-binding", str(world.prior_binding), "--prior-scorecard",
                          str(world.prior_scorecard)], approvals=seal_approvals)
        assert sorted(os.listdir(custody)) == sorted(
            [f"{name}.json" for name in ("criteria", "calibration", "allocation", "catalog", "freeze", "freshness",
                                         "exposure", "custody", "cell_feasibility", "cell_exclusions")] + ["binding.json"])
        sealed = json.loads((custody / "custody.json").read_bytes())
        assert sealed["cell_feasibility"]["iterations"] == 2
        assert sealed["prior_attempts"][0]["binding_sha256"] == digest_bytes(world.prior_binding.read_bytes())
        assert sealed["schema"] == "cloe-w2-matched-custody-record-v3"
        assert [row["attempt_id"] for row in sealed["prior_attempts"]] == ["rc010-w2-heldout-1", "rc010-w2-heldout-2"]
        assert sealed["prior_attempts"][1]["result_sha256"] == digest_bytes(
            world.supplement_files["attempt2-result"].read_bytes())
        assert (sealed["council"]["round1_settled"], sealed["council"]["round2_settled"],
                sealed["council"]["referred"]) == (1096, 44, 0)
        assert sealed["supplement"]["added"] == sorted(world.scenario.added)
        assert sealed["supplement"]["carried"]["pairs"] + sealed["supplement"]["judged"]["pairs"] == 1140
        assert sealed["outcome_exposure"]["repository_public"] is True
        _study(run, cli, docker_path, database, second, custody, sdk, postgres_image)
        assert not {name for name in database.names() if name.startswith("w2c_")}
    assert _census(cli) == []


def _study(run: Rehearsal, cli: DockerCli, docker_path: str, database: Any, final: Iteration, custody: Path, sdk: str,
           postgres_image: str) -> None:
    """R6 to R9 on the final iteration's roots through the ported ``execute_study``."""
    work, sources, setup_names = final.work, final.sources, final.databases
    control_names = {key: f"w2c_control_{key}" for key in DATABASE_KEYS}
    for name in control_names.values():
        database.sql(f'CREATE DATABASE "{name}"')
    request, inputs_root, control = run.private("request"), run.private("inputs"), run.path("control")
    attempts, ledger, exits = run.private("attempts"), run.private("ledger"), run.private("exits")
    release_root, grade_root, grade_exits = run.private("release"), run.private("grade"), run.private("grade-exits")
    guard_log = run.path("guard.log")
    passing, failing = anchor_hook(run.path("guard-pass"), guard_log, 0), anchor_hook(run.path("guard-fail"),
                                                                                     guard_log, 1)
    rank_roots = ["--inputs-root", str(inputs_root), "--request-root", str(request), "--attempts-root",
                  str(attempts), "--ledger-root", str(ledger), "--work-root", str(work), "--docker", docker_path,
                  "--postgres-image", postgres_image, "--database-container", database.container]
    approvals = final.approvals("setup")

    @contextmanager
    def admitted() -> Iterator[Any]:
        # R6: admission, setup-cost receipt and stale controls on stores of the step's own.
        run.step("admit", [
            "--setup-record", str(final.file("setup-record")), "--destinations", str(final.file("destinations")),
            "--projection", str(final.file("projection")), "--custody-root", str(custody), "--work-root",
            str(work), "--source-root", str(sources), "--request-root", str(request), "--inputs-root",
            str(inputs_root), "--control-root", str(control), "--attempt-id", ATTEMPT, *database.options(),
            *[item for key, name in control_names.items() for item in ("--control-database", f"{key}={name}")],
            "--setup-cost-output", str(run.path("setup-cost.json")),
            "--stale-controls-output", str(run.path("stale-controls.json"))], approvals=("seal", *approvals))
        yield lambda: _census(cli)

    def rank_release(observed: list[str]) -> dict[str, Any]:
        assert observed == []
        grant_options = [*rank_roots, "--setup-cost", str(run.path("setup-cost.json")), "--stale-controls",
                         str(run.path("stale-controls.json")), "--sdk-image", sdk, "--grant-serial",
                         "generated-grant-1", "--grant-output", str(run.path("grant.json"))]
        # Ruling (a): no grant without the step 6 approval of this admission's stale controls.
        run.refused("grant", grant_options, "w2_approval:missing", approvals=("seal",))
        return run.step("grant", grant_options, approvals=("seal", "admit"))

    def rank(observe: Any, granted: dict[str, Any]) -> dict[str, Any]:
        options = [*rank_roots, "--exit-root", str(exits), "--grant", str(run.path("grant.json"))]
        run.refused("rank", [*options, "--anchor-guard", str(failing)], "w2_custody:anchor_guard_before",
                    approvals=("grant",))
        assert os.listdir(ledger) == [] and os.listdir(attempts) == []
        ranked = run.step("rank", [*options, "--anchor-guard", str(passing)], approvals=("grant",))
        assert ranked["grant_sha256"] == granted["grant_sha256"] and observe() == []
        return ranked

    def verify_teardown(ranked: dict[str, Any]) -> Any:
        for path in (work, control, request):
            shutil.rmtree(path)
        for name in (*setup_names.values(), *control_names.values()):
            database.sql(f'DROP DATABASE "{name}"')
        exit_raw = (exits / f"{ATTEMPT}.json").read_bytes()
        record = read_rank_exit(exit_raw, ranked["rank_exit_sha256"])
        assert (record["observation_count"], record["delivered_frames"]) == (216, 36)
        return custody_main.RankTeardown(record["rank_terminal_sha256"], digest_bytes(exit_raw), len(_census(cli)))

    def grade_release(ranked: dict[str, Any], torn: Any) -> dict[str, Any]:
        released = run.step("release", [
            "--custody-root", str(custody), "--inputs-root", str(inputs_root), "--attempts-root", str(attempts),
            "--release-root", str(release_root), "--grade-root", str(grade_root),
            "--rank-exit", str(exits / f"{ATTEMPT}.json"), "--setup-cost", str(run.path("setup-cost.json")),
            "--stale-controls", str(run.path("stale-controls.json")), "--docker", docker_path,
            *database.options(), "--census-database", "postgres",
            *[item for path in (work, control, request) for item in ("--removed-root", str(path))],
            *[item for name in (*setup_names.values(), *control_names.values())
              for item in ("--dropped-database", name)]], approvals=("seal", "admit", "rank"))
        assert released["setup_cost_sha256"] == run.outputs["admit"]["setup_cost_sha256"]
        return released

    def grade(ranked: dict[str, Any], torn: Any, released: dict[str, Any]) -> dict[str, Any]:
        return run.step("grade", [
            "--custody-root", str(custody), "--inputs-root", str(inputs_root), "--attempts-root", str(attempts),
            "--release-root", str(release_root), "--grade-root", str(grade_root), "--exit-root", str(grade_exits),
            "--docker", docker_path, "--anchor-guard", str(passing)], approvals=("release",))

    graded = custody_main.execute_study(setup=admitted, require_rank_release=rank_release, run_rank=rank,
                                        verify_teardown=verify_teardown, require_grade_release=grade_release,
                                        grade_and_score=grade)
    assert graded["scorecard_sha256"] == digest_bytes((grade_exits / f"{ATTEMPT}.scorecard.json").read_bytes())
    assert guard_log.read_text().splitlines() == ["before rank", "before rank", "after rank", "before grade",
                                                  "after grade"]
    assert json.loads((grade_exits / f"{ATTEMPT}.scorecard.json").read_bytes())


def _image(cli: DockerCli, reference: str) -> str:
    if cli("image", "inspect", reference, "--format", "{{.Id}}", check=False).strip() == b"":
        cli("pull", "--platform", "linux/arm64", reference, timeout=600)
    identifier, architecture = cli("image", "inspect", reference, "--format", "{{.Id}} {{.Architecture}}").split()
    assert architecture == b"arm64"
    return identifier.decode("ascii")
