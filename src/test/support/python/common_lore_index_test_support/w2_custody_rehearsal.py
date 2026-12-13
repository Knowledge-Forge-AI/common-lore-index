"""Generated W2 custody rehearsal driver (W2-BUILD-12, extended by W2-RERUN-5). Nothing here is custody data.

- ``Rehearsal`` runs ``retrieval_evaluation_w2_custody_main.main`` in process. ``step`` keeps each printed line as the
  custodian's approval record under a key (``select-1``, ``cells-2``...), so every iteration has its own approvals.
  For steps 3 to 9 the line must be exactly the approval's digests; ``cells`` also prints its iteration, verdict and
  census. ``refused`` requires the bounded refusal line and nothing on stdout. ``read_only`` runs ``diagnose``, which
  writes no approval.
- ``Iteration`` holds iteration ``k``'s paths: outputs under ``iter-k/out`` (kept as evidence after retirement),
  ``iter-k/sources`` and ``iter-k/work`` (removed on retirement), and its four ``w2c_i<k>_setup_*`` databases. It
  builds that iteration's ``select``, ``setup``, ``witness``, ``diagnose`` and ``cells`` options.
- ``generated_approval`` writes an approval record for generated digests, for the refusal cases that need a ``cells``
  approval of a generated exclusions document.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.w2_council_intake_world import canon
from common_lore_index_test_support.w2_custody_world import printed, write_approval
from retrieval_evaluation_w2_custody_approvals import APPROVAL_FIELDS, APPROVAL_SCHEMA
import retrieval_evaluation_w2_custody_main as custody_main
from retrieval_evaluation_w2_setup import DATABASE_KEYS

PROGRAM_REFUSAL = "retrieval_evaluation_w2_custody_main refused: {code}\n"
_LEAKS = ("fixture/", "cm0w", "generated-prompt-text", "generated-plan-text", "generated-gold-text")


def generated_approval(path: Path, step: str, approved: Mapping[str, str]) -> Path:
    """An approval record of ``step`` naming the given digests (exactly that step's fields)."""
    if set(approved) != set(APPROVAL_FIELDS[step]):
        raise ValueError("generated approval fields")
    path.write_bytes(canon({"schema": APPROVAL_SCHEMA, "step": step, "approved": dict(approved)}))
    return path


class Rehearsal:
    """The generated world's root, the custodian's approval records and the step runner."""

    def __init__(self, root: Path, capsys: pytest.CaptureFixture[str]) -> None:
        self.root, self.capsys = root, capsys
        self.approvals: dict[str, Path] = {}
        self.outputs: dict[str, dict[str, Any]] = {}

    def path(self, name: str) -> Path:
        return self.root / name

    def private(self, name: str) -> Path:
        path = self.path(name)
        path.mkdir(mode=0o700, parents=True)
        return path

    def run(self, step: str, options: Sequence[str], *, approvals: Sequence[str] = ()) -> int:
        self.capsys.readouterr()
        words = [step, *[item for name in approvals for item in ("--approval", str(self.approvals[name]))], *options]
        return custody_main.main(words)

    def _printed(self, step: str, options: Sequence[str], approvals: Sequence[str]) -> dict[str, Any]:
        status = self.run(step, options, approvals=approvals)
        captured = self.capsys.readouterr()
        if (status, captured.err) != (0, ""):
            raise AssertionError(f"{step} refused: {captured.err}")
        if str(self.root) in captured.out or any(leak in captured.out for leak in _LEAKS):
            raise AssertionError(f"{step} printed a path or generated case text")
        return printed(captured.out)

    def step(self, step: str, options: Sequence[str], *, approvals: Sequence[str] = (),
             key: str | None = None) -> dict[str, Any]:
        output = self._printed(step, options, approvals)
        extra = {"iteration", "verdict", "census"} if step == "cells" else set()
        if step not in ("intake", "select") and set(output) != set(APPROVAL_FIELDS[step]) | extra:
            raise AssertionError(f"{step} printed other fields than its approval's")
        name = key or step
        self.outputs[name] = output
        self.approvals[name] = write_approval(self.path(f"approval-{name}.json"), step, output)
        return output

    def read_only(self, step: str, options: Sequence[str], *, approvals: Sequence[str] = ()) -> dict[str, Any]:
        return self._printed(step, options, approvals)

    def refused(self, step: str, options: Sequence[str], code: str, *, approvals: Sequence[str] = ()) -> None:
        status = self.run(step, options, approvals=approvals)
        captured = self.capsys.readouterr()
        if (status, captured.out, captured.err) != (2, "", PROGRAM_REFUSAL.format(code=code)):
            raise AssertionError(f"{step}: expected {code}, got {status} {captured.err!r}")


@dataclass(frozen=True)
class Iteration:
    """Iteration ``k``'s output, source and work paths and its four setup databases."""

    root: Path
    k: int

    @property
    def out(self) -> Path:
        return self.root / f"iter-{self.k}" / "out"

    @property
    def sources(self) -> Path:
        return self.root / f"iter-{self.k}" / "sources"

    @property
    def work(self) -> Path:
        return self.root / f"iter-{self.k}" / "work"

    @property
    def databases(self) -> dict[str, str]:
        return {key: f"w2c_i{self.k}_setup_{key}" for key in DATABASE_KEYS}

    def file(self, name: str) -> Path:
        return self.out / f"{name}.json"

    def key(self, step: str) -> str:
        return f"{step}-{self.k}"

    def select(self, inputs: Mapping[str, str], allocation: Path, criteria: Path, *,
               exclusions: Path | None = None) -> list[str]:
        consumed = [] if exclusions is None else ["--cell-exclusions", str(exclusions)]
        return ["--pending-ledger", inputs["pending_ledger"], "--pair-ledger", inputs["pair-ledger"],
                "--disposition", inputs["disposition"], "--inventory", inputs["inventory"], "--history",
                inputs["history"], "--allocation", str(allocation), "--criteria", str(criteria),
                "--iteration", str(self.k), *consumed,
                "--overlap-output", str(self.file("overlap")), "--selection-output", str(self.file("selection")),
                "--projection-output", str(self.file("projection")), "--source-root", str(self.sources),
                "--catalog-output", str(self.file("catalog")), "--catalog-receipt-output", str(self.file("catalog-receipt"))]

    def setup(self, database_options: Sequence[str]) -> list[str]:
        return ["--source-root", str(self.sources), "--projection", str(self.file("projection")),
                "--work-root", str(self.work), *database_options,
                *[item for key, name in self.databases.items() for item in ("--database", f"{key}={name}")],
                "--destinations-output", str(self.file("destinations")),
                "--setup-record-output", str(self.file("setup-record")),
                "--setup-receipt-output", str(self.file("setup-receipt"))]

    def _live(self, allocation: Path, criteria: Path, psql: Path) -> list[str]:
        return ["--destinations", str(self.file("destinations")), "--setup-record", str(self.file("setup-record")),
                "--catalog", str(self.file("catalog")), "--criteria", str(criteria), "--allocation", str(allocation),
                "--projection", str(self.file("projection")), "--work-root", str(self.work),
                "--source-root", str(self.sources), "--psql", str(psql)]

    def witness(self, allocation: Path, criteria: Path, psql: Path) -> list[str]:
        return [*self._live(allocation, criteria, psql), "--exposure-output", str(self.file("exposure")),
                "--evidence-output", str(self.file("evidence")),
                "--witness-receipt-output", str(self.file("witness-receipt"))]

    def cells(self, allocation: Path, criteria: Path, psql: Path, inventory: str, *, iteration: int | None = None,
              exclusions: Path | None = None, outputs: str = "") -> list[str]:
        consumed = [] if exclusions is None else ["--cell-exclusions", str(exclusions)]
        return [*self._live(allocation, criteria, psql), "--selection", str(self.file("selection")),
                "--inventory", inventory, "--exposure", str(self.file("exposure")),
                "--iteration", str(iteration or self.k), *consumed,
                "--record-output", str(self.file(f"cell-feasibility{outputs}")),
                "--exclusions-output", str(self.file(f"cell-exclusions{outputs}"))]

    def diagnose(self, psql: Path, selected: Mapping[str, Any], tasks: Sequence[str]) -> list[str]:
        return ["--destinations", str(self.file("destinations")), "--setup-record", str(self.file("setup-record")),
                "--catalog", str(self.file("catalog")), "--selection", str(self.file("selection")),
                "--projection", str(self.file("projection")), "--work-root", str(self.work), "--psql", str(psql),
                "--attempt-selection-sha256", selected["selection_sha256"],
                "--attempt-projection-receipt-sha256", selected["source_projection_sha256"],
                "--attempt-catalog-sha256", selected["catalog_sha256"],
                *[item for task in tasks for item in ("--task", task)],
                "--report-output", str(self.file("reach-diagnosis"))]

    def approvals(self, *steps: str) -> tuple[str, ...]:
        return tuple(self.key(step) for step in steps)
