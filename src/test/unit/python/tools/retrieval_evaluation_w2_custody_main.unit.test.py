"""W2-BUILD-12 custodian CLI: step table, approval gating, bounded refusals, guards and the ported study order.

Every refusal is ``retrieval_evaluation_w2_custody_main refused: <code>`` on stderr with exit status 2, an empty
stdout and no path. The interpreter guards are exercised in fresh interpreters. All inputs are generated.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import pytest

import retrieval_evaluation_w2_custody_approvals as approvals
import retrieval_evaluation_w2_custody_build as custody_build
import retrieval_evaluation_w2_custody_cells as custody_cells
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_custody_main as custody_main
from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_bytes

REPO = Path(custody_main.__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "retrieval_evaluation_w2_custody_main.py"
PG = ("pg-host", "pg-port", "pg-user", "pg-password-file", "psql")
OPTIONS: dict[str, tuple[str, ...]] = {
    "intake": ("pending-ledger", "inventory", "history", "screen-inputs", "body-root", "disposition", "label-map",
               "attestation-output", "pair-ledger-output"),
    "select": (*custody_build.SELECT_INPUTS, "iteration", *custody_build.SELECT_OUTPUTS),
    "setup": ("source-root", "projection", "work-root", *PG, "database", "destinations-output",
              "setup-record-output", "setup-receipt-output"),
    "witness": (*custody_build.WITNESS_INPUTS, "work-root", "source-root", "psql", "exposure-output",
                "evidence-output", "witness-receipt-output"),
    "cells": (*custody_cells.CELLS_INPUTS, "work-root", "source-root", "psql", "iteration",
              *custody_cells.CELLS_OUTPUTS),
    "seal": (*custody_build.SEAL_INPUTS, "prompter-review", "prompter", "attempt-id", "member-journal",
             "dispatch-run", "outcome-run", *custody_build.SEAL_SUPPLEMENT_PATHS, "supplement-journal",
             "probe-receipt", "custody-root"),
    "admit": ("setup-record", "destinations", "projection", "custody-root", "work-root", "source-root", "request-root",
              "inputs-root", "control-root", *PG, "attempt-id", "control-database", "setup-cost-output",
              "stale-controls-output"),
    "grant": ("inputs-root", "request-root", "attempts-root", "ledger-root", "work-root", "setup-cost",
              "stale-controls", "docker", "sdk-image", "postgres-image", "database-container", "grant-serial",
              "grant-output"),
    "rank": ("inputs-root", "request-root", "attempts-root", "ledger-root", "work-root", "exit-root", "grant", "docker",
             "anchor-guard", "postgres-image", "database-container"),
    "release": ("custody-root", "inputs-root", "attempts-root", "release-root", "grade-root", "rank-exit",
                "setup-cost", "stale-controls", "docker", *PG, "census-database", "removed-root",
                "dropped-database"),
    "grade": ("custody-root", "inputs-root", "attempts-root", "release-root", "grade-root", "exit-root", "docker",
              "anchor-guard"),
}
TEXTS = {"pg-host": "127.0.0.1", "pg-port": "5432", "pg-user": "postgres", "database": "graph_gen1=w2_db",
         "control-database": "graph_gen1=w2_control", "prompter": "generated", "attempt-id": "generated-attempt",
         "member-journal": "m=/nonexistent", "dispatch-run": "r=/nonexistent", "sdk-image": "sha256:" + "a" * 64,
         "postgres-image": "sha256:" + "b" * 64, "database-container": "c" * 64, "grant-serial": "generated-grant",
         "census-database": "postgres", "dropped-database": "w2_db", "iteration": "1", "outcome-run": "o=/nonexistent",
         "supplement-journal": "m=/nonexistent"}
DIGEST = "sha256:" + "d" * 64


def argv(step: str, root: Path, /, *skip: str, **overrides: str) -> list[str]:
    words = [step]
    for option in OPTIONS[step]:
        if option not in skip:
            words += [f"--{option}", overrides.get(option, TEXTS.get(option, str(root / "x" / option)))]
    return words


def approval(root: Path, step: str, **digests: str) -> Path:
    path = root / f"approval-{step}-{len(list(root.glob('approval-*')))}.json"
    approved = {field: digests.get(field, DIGEST) for field in approvals.APPROVAL_FIELDS[step]}
    path.write_bytes(canonical_bytes({"schema": approvals.APPROVAL_SCHEMA, "step": step, "approved": approved}))
    return path


def with_approvals(words: list[str], *paths: Path) -> list[str]:
    return [words[0], *[item for path in paths for item in ("--approval", str(path))], *words[1:]]


@pytest.fixture
def tmp_path(tmp_path: Path) -> Path:
    """Resolved, so a root is never refused for a linked prefix (macOS ``/var``)."""
    return tmp_path.resolve()


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path) -> Any:
    monkeypatch.setattr(custody_io, "check_interpreter", lambda: None)

    def refused(words: list[str], code: str) -> None:
        capsys.readouterr()
        status = custody_main.main(words)
        captured = capsys.readouterr()
        assert (status, captured.out, captured.err) == (2, "", f"retrieval_evaluation_w2_custody_main refused: {code}\n")
        assert str(tmp_path) not in captured.err

    return refused


def test_every_step_has_an_approval_row_and_a_prerequisite_row() -> None:
    steps = ("intake", "select", "setup", "witness", "cells", "seal", "admit", "grant", "rank", "release", "grade")
    assert tuple(custody_main.STEPS) == steps == tuple(approvals.APPROVAL_FIELDS) == tuple(approvals.PREREQUISITES)
    assert approvals.APPROVAL_FIELDS["cells"] == ("cell_feasibility_sha256", "cell_exclusions_sha256")
    assert approvals.PREREQUISITES["cells"] == ("select", "setup", "witness")
    assert approvals.PREREQUISITES["seal"] == ("intake", "select", "setup", "witness", "cells")
    assert dict(approvals.ITERATED_PREREQUISITES) == {"select": ("intake", "cells")}
    assert approvals.APPROVAL_FIELDS["admit"] == ("admission_sha256", "setup_cost_sha256", "stale_controls_sha256")
    assert approvals.APPROVAL_FIELDS["release"] == ("release_sha256", "teardown_sha256", "setup_cost_sha256",
                                                     "stale_controls_sha256")
    assert approvals.PREREQUISITES["grant"] == ("seal", "admit")
    assert all(prerequisite in steps[:steps.index(step)] for step, before in approvals.PREREQUISITES.items()
               for prerequisite in before)


def test_a_missing_or_unknown_step_or_option_is_a_usage_refusal(run: Any, tmp_path: Path) -> None:
    run([], "usage")
    run(["publish"], "usage")
    for step in custody_main.STEPS:
        run([step], "usage")
        run([*argv(step, tmp_path), "--unknown", "x"], "usage")


def test_each_step_refuses_without_exactly_its_prerequisite_approvals(run: Any, tmp_path: Path) -> None:
    for step, needed in approvals.PREREQUISITES.items():
        words = argv(step, tmp_path)
        records = [approval(tmp_path, name) for name in needed]
        if needed:
            run(with_approvals(words, *records[:-1]), "w2_approval:missing")
            run(with_approvals(words, *records, records[-1]), "w2_approval:unexpected")
        other = next(name for name in approvals.APPROVAL_FIELDS if name not in needed)
        run(with_approvals(words, *records, approval(tmp_path, other)), "w2_approval:unexpected")


def test_a_malformed_record_or_unknown_step_is_refused(run: Any, tmp_path: Path) -> None:
    words = argv("select", tmp_path)
    good = json.loads(approval(tmp_path, "intake").read_bytes())
    for name, document, code in (
            ("text", b"not json", "w2_approval:encoding"),
            ("schema", {**good, "schema": "other"}, "w2_approval:encoding"),
            ("extra", {**good, "extra": 1}, "w2_approval:encoding"),
            ("fields", {**good, "approved": {"pair_ledger_sha256": DIGEST}}, "w2_approval:encoding"),
            ("digest", {**good, "approved": {**good["approved"], "pair_ledger_sha256": "d" * 64}},
             "w2_approval:encoding"),
            ("step", {**good, "step": "publish"}, "w2_approval:step")):
        path = tmp_path / f"bad-{name}.json"
        path.write_bytes(document if isinstance(document, bytes) else canonical_bytes(document))
        run(with_approvals(words, path), code)
    run(with_approvals(words, tmp_path / "absent.json"), "w2_approval:encoding")
    (tmp_path / "link.json").symlink_to(approval(tmp_path, "intake"))
    run(with_approvals(words, tmp_path / "link.json"), "w2_approval:encoding")


def test_an_existing_or_nested_output_is_refused_before_any_input_is_read(run: Any, tmp_path: Path) -> None:
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "pair-ledger-output").write_bytes(b"{}")
    run(argv("intake", tmp_path), "w2_custody:output_exists")
    run(argv("intake", tmp_path, **{"pair-ledger-output": str(tmp_path / "x" / "attestation-output" / "inner")}),
        "w2_custody:output_overlap")


def _files(root: Path, names: tuple[str, ...], raw: bytes = b"{}") -> dict[str, str]:
    (root / "in").mkdir(exist_ok=True)
    paths = {name: root / "in" / name for name in names}
    for path in paths.values():
        path.write_bytes(raw)
    return {name: str(path) for name, path in paths.items()}


def test_a_consumed_document_must_carry_its_approved_digest(run: Any, tmp_path: Path) -> None:
    files = _files(tmp_path, custody_build.SELECT_INPUTS)
    words = argv("select", tmp_path, **files)
    run(with_approvals(words, approval(tmp_path, "intake")), "w2_approval:digests")
    ledger = canonical_bytes({"source_attestation_sha256": DIGEST.replace("d", "e")})
    Path(files["pair-ledger"]).write_bytes(ledger)
    run(with_approvals(words, approval(tmp_path, "intake", pair_ledger_sha256=digest_bytes(ledger))),
        "w2_approval:digests")


def _roots(root: Path, names: tuple[str, ...]) -> dict[str, str]:
    paths = {}
    for name in names:
        path = root / "roots" / name
        path.mkdir(parents=True, mode=0o700)
        paths[name] = str(path.resolve())
    return paths


def test_the_grant_needs_the_stale_controls_of_the_approved_admission(run: Any, tmp_path: Path) -> None:
    roots = _roots(tmp_path, ("inputs-root", "request-root", "attempts-root", "ledger-root", "work-root"))
    admission, binding = "sha256:" + "1" * 64, "sha256:" + "2" * 64
    cost = canonical_bytes({"admission_sha256": admission, "binding_sha256": binding, "destinations_sha256": DIGEST})
    stale = canonical_bytes({"admission_sha256": "sha256:" + "3" * 64, "binding_sha256": binding,
                             "destinations_sha256": DIGEST})
    files = {"setup-cost": tmp_path / "cost.json", "stale-controls": tmp_path / "stale.json"}
    files["setup-cost"].write_bytes(cost)
    files["stale-controls"].write_bytes(stale)
    words = argv("grant", tmp_path, **roots, **{name: str(path) for name, path in files.items()})
    seal = approval(tmp_path, "seal", binding_sha256=binding)
    run(with_approvals(words, seal), "w2_approval:missing")
    admit = approval(tmp_path, "admit", admission_sha256=admission, setup_cost_sha256=digest_bytes(cost),
                     stale_controls_sha256=digest_bytes(stale))
    run(with_approvals(words, seal, admit), "w2_approval:digests")
    other = approval(tmp_path, "admit", admission_sha256=admission, setup_cost_sha256=digest_bytes(cost),
                     stale_controls_sha256=DIGEST)
    run(with_approvals(words, seal, other), "w2_approval:digests")
    assert not (tmp_path / "x" / "grant-output").exists()


def test_a_failing_anchor_guard_refuses_the_rank_before_anything_runs(run: Any, tmp_path: Path) -> None:
    roots = _roots(tmp_path, ("inputs-root", "request-root", "attempts-root", "ledger-root", "work-root", "exit-root"))
    grant = canonical_bytes({"postgres_image": TEXTS["postgres-image"]})
    (tmp_path / "grant.json").write_bytes(grant)
    log = tmp_path / "guard.log"
    hook = tmp_path / "guard"
    hook.write_text(f'#!/bin/sh\nprintf "%s %s %s\\n" "$1" "$2" "${{PGPASSWORD:-unset}}" >> "{log}"\nexit 3\n')
    hook.chmod(0o700)
    words = argv("rank", tmp_path, **roots, grant=str(tmp_path / "grant.json"), **{"anchor-guard": str(hook)})
    record = approval(tmp_path, "grant", grant_sha256=digest_bytes(grant))
    run(with_approvals(words, record), "w2_custody:anchor_guard_before")
    assert log.read_text() == "before rank unset\n" and os.listdir(roots["ledger-root"]) == []
    hook.chmod(0o600)
    run(with_approvals(words, record), "w2_custody:anchor_guard")
    run(with_approvals(argv("rank", tmp_path, **roots, grant=str(tmp_path / "grant.json"),
                            **{"anchor-guard": str(hook), "postgres-image": "sha256:" + "f" * 64}), record),
        "w2_custody:image")


@pytest.mark.parametrize("step", ["rank", "grade"])
def test_the_after_guard_also_runs_when_the_sealed_step_refuses(run: Any, tmp_path: Path, step: str) -> None:
    """The launch refuses (no Docker CLI) after the before guard; the after guard still runs, and its own failure
    replaces the launch refusal."""
    names = ("inputs-root", "request-root", "attempts-root", "ledger-root", "work-root", "exit-root") \
        if step == "rank" else ("custody-root", "inputs-root", "attempts-root", "release-root", "grade-root",
                                "exit-root")
    roots = _roots(tmp_path, names)
    grant = canonical_bytes({"postgres_image": TEXTS["postgres-image"]})
    (tmp_path / "grant.json").write_bytes(grant)
    log, hook = tmp_path / "guard.log", tmp_path / "guard"
    hook.write_text(f'#!/bin/sh\nprintf "%s %s\\n" "$1" "$2" >> "{log}"\n')
    hook.chmod(0o700)
    extra = {"grant": str(tmp_path / "grant.json")} if step == "rank" else {}
    words = argv(step, tmp_path, **roots, **extra, **{"anchor-guard": str(hook)})
    record = (approval(tmp_path, "grant", grant_sha256=digest_bytes(grant)) if step == "rank"
              else approval(tmp_path, "release"))
    run(with_approvals(words, record), "w2_custody:docker")
    assert log.read_text() == f"before {step}\nafter {step}\n"
    hook.write_text('#!/bin/sh\n[ "$1" = before ]\n')
    run(with_approvals(words, record), "w2_custody:anchor_guard_after")


def test_the_release_takes_exactly_three_removed_roots_and_eight_dropped_databases(run: Any, tmp_path: Path) -> None:
    roots = _roots(tmp_path, ("custody-root", "inputs-root", "attempts-root", "release-root", "grade-root"))
    records = [approval(tmp_path, name) for name in ("seal", "admit", "rank")]
    base = argv("release", tmp_path, "removed-root", "dropped-database", **roots)
    removed = [item for index in range(3) for item in ("--removed-root", str(tmp_path / f"gone-{index}"))]
    dropped = [item for index in range(8) for item in ("--dropped-database", f"w2_db_{index}")]
    run(with_approvals([*base, *removed[:4], *dropped], *records), "w2_custody:teardown_roots")
    run(with_approvals([*base, *removed, *dropped[:-2]], *records), "w2_custody:teardown_databases")
    run(with_approvals([*base, *removed, *dropped[:-2], "--dropped-database", "w2_db_0"], *records),
        "w2_custody:teardown_databases")


def test_fewer_than_twelve_eligible_candidates_refuse_before_writing(run: Any, tmp_path: Path,
                                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    files = _files(tmp_path, ("pending-ledger", "inventory", "history", "screen-inputs", "disposition", "label-map"))
    (tmp_path / "bodies").mkdir()
    monkeypatch.setattr(custody_build.source_attestation, "attest", lambda inputs: type("A", (), {"raw": b"{}"})())
    monkeypatch.setattr(custody_build.council_intake, "intake",
                        lambda *args, **kwargs: type("I", (), {"eligible": 11, "raw": b"{}"})())
    intake = argv("intake", tmp_path, **files, **{"body-root": str(tmp_path / "bodies")})
    monkeypatch.setattr(custody_build.custody, "APPROVED_SCREEN_INPUTS_SHA256", None)  # as until W2-SUPP-P1
    run(intake, "w2_attestation:screen_inputs_unpinned")
    monkeypatch.setattr(custody_build.custody, "APPROVED_SCREEN_INPUTS_SHA256", digest_bytes(b"screen inputs"))
    run(intake, "w2_custody:eligible_census")
    assert not (tmp_path / "x").exists()


def _script(cwd: Path, *flags: str, environ: dict[str, str] | None = None) -> subprocess.CompletedProcess[bytes]:
    env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": f"{REPO / 'tools'}:{REPO / 'src/main/python'}", **(environ or {})}
    return subprocess.run([sys.executable, *flags, str(SCRIPT)], cwd=cwd, env=env, capture_output=True, timeout=120,
                          check=False)


def test_a_fresh_interpreter_runs_only_unoptimized_without_bytecode_outside_the_checkout(tmp_path: Path) -> None:
    for flags, cwd, environ, code in (
            (("-B",), tmp_path, None, "usage"),
            (("-B", "-O"), tmp_path, None, "w2_custody:interpreter"),
            ((), tmp_path, {"PYTHONPYCACHEPREFIX": str(tmp_path / "pycache")}, "w2_custody:interpreter"),
            (("-B",), tmp_path, {"PYTHONOPTIMIZE": "1"}, "w2_custody:interpreter"),
            (("-B",), REPO / "docs", None, "w2_custody:cwd")):
        result = _script(cwd, *flags, environ=environ)
        assert (result.returncode, result.stdout) == (2, b"")
        assert result.stderr == f"retrieval_evaluation_w2_custody_main refused: {code}\n".encode()


def test_the_product_must_be_imported_from_the_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTHONOPTIMIZE", raising=False)
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.chdir(tmp_path)
    custody_io.check_interpreter()
    fake = type(sys)("common_lore_index")
    fake.__file__ = str(tmp_path / "common_lore_index" / "__init__.py")
    monkeypatch.setitem(sys.modules, "common_lore_index", fake)
    with pytest.raises(SupplementError, match="^w2_custody:import_root$"):
        custody_io.check_interpreter()


def test_the_ported_study_order_runs_teardown_checks_before_the_grade_release() -> None:
    calls: list[str] = []

    def note(call: str, result: Any) -> Any:
        calls.append(call)
        return result

    @contextmanager
    def setup() -> Any:
        calls.append("setup")
        yield lambda: note("observe", "observed")
        calls.append("setup_exit")

    def teardown(count: int, terminal: str = DIGEST) -> Any:
        return lambda rank: note("teardown", custody_main.RankTeardown(terminal, DIGEST, count))

    def study(verify: Any) -> Any:
        return custody_main.execute_study(
            setup=setup, require_rank_release=lambda observed: note(f"release:{observed}", "granted"),
            run_rank=lambda observe, granted: note(f"rank:{granted}", "ranked"), verify_teardown=verify,
            require_grade_release=lambda rank, torn: note("grade_release", "released"),
            grade_and_score=lambda rank, torn, released: note(f"grade:{released}", "scorecard"))

    assert study(teardown(0)) == "scorecard"
    assert calls == ["setup", "observe", "release:observed", "rank:granted", "setup_exit", "teardown",
                     "grade_release", "grade:released"]
    for verify, code in ((teardown(1), "w2_controller:rank_resources_remain"),
                         (teardown(0, "not-a-digest"), "w2_controller:rank_terminal:invalid_sha256")):
        calls.clear()
        with pytest.raises(SupplementError, match=f"^{code}$"):
            study(verify)
        assert "grade_release" not in calls
