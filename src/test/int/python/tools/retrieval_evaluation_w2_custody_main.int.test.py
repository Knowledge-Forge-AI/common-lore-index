"""Generated rehearsal of W2 run-order steps 1 to 9 through the custodian CLI (W2-BUILD-12).

Every input is the generated cohort world, with a generation-1 ``mailbox`` record per candidate as in the W2-BUILD-7
witness test. Each step runs ``retrieval_evaluation_w2_custody_main.main`` in process with the approvals the
previous steps printed; every printed line must carry exactly its approval's digests (steps 3 to 9) and no path or
case text. PostgreSQL is one labelled container. The rank runs in a real role through the shipped live bootstrap
with the real store and native routes over ``container:<database>`` networking (216 slots, 36 frames); the grade
runs the shipped grade role through the generated pin bootstrap. Steps 6 to 9 run through the ported
``execute_study``, whose teardown removes the three roots and drops the eight databases before ``release``. One
sealed-step refusal is exercised: a failing before-guard consumes nothing, and the same grant then ranks. Under the
integration sandbox the role image is the run-managed canonical runtime image, which has no ``git`` for the native
baseline, so the role also binds the sandbox's own ``/usr/bin`` read-only (see ``w2_custody_world.role_image``).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import dataclasses
import json
import os
from pathlib import Path
import shutil
from typing import Any

import pytest

from common_lore_index_test_support.postgres_container_config import TEST_POSTGRES_IMAGE
from common_lore_index_test_support.w2_cohort_world import CRITERIA_PATH, CohortWorld, cohort_rows
from common_lore_index_test_support.w2_council_intake_world import canon, words
from common_lore_index_test_support.w2_custody_world import (
    anchor_hook, docker_wrapper, grade_role, labelled_postgres, printed, role_image, world_pins, write_approval,
)
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, source
from retrieval_evaluation_w2_custody_approvals import APPROVAL_FIELDS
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


class Rehearsal:
    """The generated world, its files and the step runner."""

    def __init__(self, root: Path, capsys: pytest.CaptureFixture[str]) -> None:
        self.root, self.capsys = root, capsys
        self.approvals: dict[str, Path] = {}
        self.outputs: dict[str, dict[str, Any]] = {}

    def path(self, name: str) -> Path:
        return self.root / name

    def private(self, name: str) -> Path:
        path = self.path(name)
        path.mkdir(mode=0o700)
        return path

    def run(self, step: str, options: list[str], *, approvals: tuple[str, ...] = ()) -> int:
        self.capsys.readouterr()
        words = [step, *[item for name in approvals for item in ("--approval", str(self.approvals[name]))], *options]
        return custody_main.main(words)

    def step(self, step: str, options: list[str], *, approvals: tuple[str, ...] = ()) -> dict[str, Any]:
        status = self.run(step, options, approvals=approvals)
        captured = self.capsys.readouterr()
        assert (status, captured.err) == (0, ""), captured.err
        assert str(self.root) not in captured.out and "fixture/" not in captured.out and "cm0w" not in captured.out
        output = printed(captured.out)
        if step not in ("intake", "select"):
            assert set(output) == set(APPROVAL_FIELDS[step])
        self.outputs[step] = output
        self.approvals[step] = write_approval(self.path(f"approval-{step}.json"), step, output)
        return output

    def refused(self, step: str, options: list[str], code: str, *, approvals: tuple[str, ...] = ()) -> None:
        status = self.run(step, options, approvals=approvals)
        captured = self.capsys.readouterr()
        assert (status, captured.out, captured.err) == (2, "", f"retrieval_evaluation_w2_custody_main refused: {code}\n")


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


def test_the_custodian_rehearses_steps_one_to_nine(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                                    monkeypatch: pytest.MonkeyPatch,
                                                    docker: tuple[DockerCli, str]) -> None:
    cli, docker_path = docker
    root = tmp_path.resolve()
    rows = cohort_rows()
    for index, row in enumerate(rows):
        row["source_records"].append(source("mailbox", f"fixture/c{index:02d}/mailbox.txt", 1, "distractor",
                                            words(f"cm{index}")))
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
    sdk, borrowed = role_image(cli)
    if borrowed:
        shipped = custody_rank.live_rank_role
        monkeypatch.setattr(custody_rank, "live_rank_role", lambda *args: dataclasses.replace(
            shipped(*args), mounts=(*shipped(*args).mounts, *((path, False) for path in borrowed))))
    postgres_image = _image(cli, TEST_POSTGRES_IMAGE)

    # Step 1: attestation and intake; the eligible census is the generated world's 23.
    intake = run.step("intake", [
        "--pending-ledger", inputs["pending_ledger"], "--inventory", inputs["inventory"], "--history",
        inputs["history"], "--screen-inputs", inputs["screen-inputs"], "--body-root", str(intake_world.bodies),
        "--disposition", inputs["disposition"], "--label-map", inputs["label_map"],
        "--attestation-output", str(run.path("attestation.json")),
        "--pair-ledger-output", str(run.path("pair-ledger.json"))])
    assert intake["eligible"] == 23 and intake["pairs"] == 1140
    assert run.path("pair-ledger.json").read_bytes() == documents["pair_ledger"]

    # Step 2: one process reduces, selects, projects and builds the catalog.
    sources = run.path("sources")
    selected = run.step("select", [
        "--pending-ledger", inputs["pending_ledger"], "--pair-ledger", str(run.path("pair-ledger.json")),
        "--disposition", inputs["disposition"], "--inventory", inputs["inventory"], "--history", inputs["history"],
        "--allocation", str(ALLOCATION_PATH), "--criteria", str(CRITERIA_PATH),
        "--overlap-output", str(run.path("overlap.json")), "--selection-output", str(run.path("selection.json")),
        "--projection-output", str(run.path("projection.json")), "--source-root", str(sources),
        "--catalog-output", str(run.path("catalog.json")),
        "--catalog-receipt-output", str(run.path("catalog-receipt.json"))], approvals=("intake",))
    assert selected["selected"] == 12 and selected["selection_sha256"] == digest_bytes(documents["selection"])

    with labelled_postgres(cli, docker_path, postgres_image, run.private("pg")) as database:
        setup_names = {key: f"w2c_setup_{key}" for key in DATABASE_KEYS}
        control_names = {key: f"w2c_control_{key}" for key in DATABASE_KEYS}
        for name in (*setup_names.values(), *control_names.values()):
            database.sql(f'CREATE DATABASE "{name}"')
        work = run.path("work")

        # Step 3: setup prints exactly the setup record and destination census digests.
        run.step("setup", [
            "--source-root", str(sources), "--projection", str(run.path("projection.json")), "--work-root", str(work),
            *database.options(), *[item for key, name in setup_names.items() for item in ("--database", f"{key}={name}")],
            "--destinations-output", str(run.path("destinations.json")),
            "--setup-record-output", str(run.path("setup-record.json")),
            "--setup-receipt-output", str(run.path("setup-receipt.json"))], approvals=("select",))

        # Step 4: the witness prints exactly the exposure and evidence digests.
        run.step("witness", [
            "--destinations", str(run.path("destinations.json")), "--setup-record", str(run.path("setup-record.json")),
            "--catalog", str(run.path("catalog.json")), "--criteria", str(CRITERIA_PATH),
            "--allocation", str(ALLOCATION_PATH), "--projection", str(run.path("projection.json")),
            "--work-root", str(work), "--source-root", str(sources), "--psql", str(database.psql),
            "--exposure-output", str(run.path("exposure.json")), "--evidence-output", str(run.path("evidence.json")),
            "--witness-receipt-output", str(run.path("witness-receipt.json"))], approvals=("select", "setup"))
        assert digest_bytes(run.path("evidence.json").read_bytes()) == run.outputs["witness"]["witness_evidence_sha256"]

        # Step 5: the seal writes the eight documents and then the binding into a fresh custody root.
        custody = run.path("custody-root")
        seal_files = {"pair-ledger": run.path("pair-ledger.json"), "attestation": run.path("attestation.json"),
                      "overlap": run.path("overlap.json"), "selection": run.path("selection.json"),
                      "projection": run.path("projection.json"), "allocation": ALLOCATION_PATH,
                      "criteria": CRITERIA_PATH, "catalog": run.path("catalog.json"),
                      "catalog-receipt": run.path("catalog-receipt.json"), "destinations": run.path("destinations.json"),
                      "setup-receipt": run.path("setup-receipt.json"), "exposure": run.path("exposure.json"),
                      "witness-receipt": run.path("witness-receipt.json")}
        for name in ("pending_ledger", "disposition", "inventory", "history", "label_map", "calibration"):
            seal_files[name.replace("_", "-")] = Path(inputs[name])
        run.step("seal", [
            *[item for name, path in seal_files.items() for item in (f"--{name}", str(path))],
            *[item for name, path in world.journals for item in ("--member-journal", f"{name}={path}")],
            *[item for role, path in world.runs for item in ("--dispatch-run", f"{role}={path}")],
            "--prompter-review", str(world.review), "--prompter", "generated-prompter", "--attempt-id", ATTEMPT,
            "--custody-root", str(custody)], approvals=("intake", "select", "setup", "witness"))
        assert sorted(os.listdir(custody)) == sorted(
            [f"{name}.json" for name in ("criteria", "calibration", "allocation", "catalog", "freeze", "freshness",
                                         "exposure", "custody")] + ["binding.json"])

        request, inputs_root, control = run.private("request"), run.private("inputs"), run.path("control")
        attempts, ledger, exits = run.private("attempts"), run.private("ledger"), run.private("exits")
        release_root, grade_root, grade_exits = run.private("release"), run.private("grade"), run.private("grade-exits")
        guard_log = run.path("guard.log")
        passing, failing = anchor_hook(run.path("guard-pass"), guard_log, 0), anchor_hook(run.path("guard-fail"),
                                                                                         guard_log, 1)
        rank_roots = ["--inputs-root", str(inputs_root), "--request-root", str(request), "--attempts-root",
                      str(attempts), "--ledger-root", str(ledger), "--work-root", str(work), "--docker", docker_path,
                      "--postgres-image", postgres_image, "--database-container", database.container]

        @contextmanager
        def admitted() -> Iterator[Any]:
            # Step 6: admission, setup-cost receipt and stale controls on stores of the step's own.
            run.step("admit", [
                "--setup-record", str(run.path("setup-record.json")), "--destinations", str(run.path("destinations.json")),
                "--projection", str(run.path("projection.json")), "--custody-root", str(custody), "--work-root",
                str(work), "--source-root", str(sources), "--request-root", str(request), "--inputs-root",
                str(inputs_root), "--control-root", str(control), "--attempt-id", ATTEMPT, *database.options(),
                *[item for key, name in control_names.items() for item in ("--control-database", f"{key}={name}")],
                "--setup-cost-output", str(run.path("setup-cost.json")),
                "--stale-controls-output", str(run.path("stale-controls.json"))], approvals=("seal", "setup"))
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
    assert _census(cli) == []
    scorecard = json.loads((grade_exits / f"{ATTEMPT}.scorecard.json").read_bytes())
    assert scorecard


def _image(cli: DockerCli, reference: str) -> str:
    if cli("image", "inspect", reference, "--format", "{{.Id}}", check=False).strip() == b"":
        cli("pull", "--platform", "linux/arm64", reference, timeout=600)
    identifier, architecture = cli("image", "inspect", reference, "--format", "{{.Id}} {{.Architecture}}").split()
    assert architecture == b"arm64"
    return identifier.decode("ascii")
