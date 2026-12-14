"""W2-RERUN-5 custodian step 4b ``cells``, the iterated ``select`` and the seal's ``cells`` approvals, without a database.

The catalog is the generated ``CohortWorld`` catalog. ``open_setup``, the projected-source read, the password export
and ``cell_feasibility.assess`` are stubbed, so the approval gate, the digest checks before any live read (the
W2-RERUN-1 carry), the iteration rule, the ``open_setup`` code mapping, the bounded output and the seal's prior-cells
chain are proven here; the live step runs in the custody rehearsal. Every input is generated.
"""

from __future__ import annotations

import dataclasses
from itertools import product
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index_test_support import w2_cell_record_fixture as cells_fixture
from common_lore_index_test_support.w2_cohort_world import CRITERIA_PATH, CohortWorld
from common_lore_index_test_support.w2_council_intake_world import sha
from common_lore_index_test_support.w2_feasible_world import exclusions_chain
from common_lore_index_test_support.w2_selection_world import ALLOCATION_PATH, LEGACY_ALLOCATION_PATH
import retrieval_evaluation_matched_binding as binding
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cell_feasibility as cell_feasibility
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_custody_approvals as approvals
import retrieval_evaluation_w2_custody_build as custody_build
import retrieval_evaluation_w2_custody_cells as custody_cells
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_custody_main as custody_main
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_setup as setup
from retrieval_supplement_primitives import SupplementError, canonical_bytes

PREFIX = "retrieval_evaluation_w2_custody_main refused: "
ITERATION = "w2_cell_feasibility:iteration"
DIGESTS = "w2_approval:digests"
# The stubbed census is derived from the pinned allocation (46 under allocation v2, ADR 0243), never a literal.
PLANNED = cells_fixture.planned_census(json.loads(ALLOCATION_PATH.read_bytes()))
ONE, TWO = exclusions_chain((sha(b"generated excluded one"),), (sha(b"generated excluded two"),))


def _fake_setup(projection: bytes) -> setup.SetupResult:
    return setup.SetupResult(
        sha(projection), {key: sha(f"{key[0]}/{key[1]}".encode()) for key in product(W3_DEFAULT_ARMS, (1, 2))},
        dict.fromkeys(setup.MEASUREMENTS, 1), {key: sha(key.encode()) for key in setup.ROLE_KEYS}, {}, {})


def _write(path: Path, raw: bytes) -> Path:
    path.write_bytes(raw)
    return path


def _record(step: str, approved: dict[str, str], root: Path) -> Path:
    name = f"approval-{step}-{len(list(root.glob('approval-*')))}.json"
    return _write(root / name, canonical_bytes({"schema": approvals.APPROVAL_SCHEMA, "step": step,
                                                "approved": approved}))


@pytest.fixture
def cli(tmp_path: Path, monkeypatch: Any, capsys: pytest.CaptureFixture[str]) -> SimpleNamespace:
    root = tmp_path.resolve()
    for name in ("in", "work", "sources"):
        (root / name).mkdir()
    (root / "world").mkdir()
    world = CohortWorld(root / "world")
    world.pin(monkeypatch)
    chained = cohort.chain(world.catalog_documents())
    psql = _write(root / "psql", b"#!/bin/sh\nexit 1\n")
    psql.chmod(0o755)
    fake = _fake_setup(world.documents["projection"])
    documents = {"destinations": fake.destinations_document(), "setup-record": fake.setup_record(),
                 "catalog": chained.catalog, "criteria": CRITERIA_PATH.read_bytes(),
                 "allocation": ALLOCATION_PATH.read_bytes(), "projection": world.documents["projection"],
                 "selection": world.documents["selection"], "inventory": world.documents["inventory"],
                 "exposure": b'{"generated":"exposure"}\n'}
    paths = {name: _write(root / "in" / f"{name}.json", raw) for name, raw in documents.items()}
    digests = {"select": {"selection_sha256": sha(documents["selection"]), "catalog_sha256": sha(documents["catalog"])},
               "setup": {"setup_record_sha256": sha(documents["setup-record"]),
                         "destinations_sha256": seal_inputs.destinations_sha256(fake.destinations)},
               "witness": {"exposure_sha256": sha(documents["exposure"]),
                           "witness_evidence_sha256": sha(b"generated evidence")}}

    def approval(step: str, **override: str) -> Path:
        return _record(step, {**digests[step], **override}, root)

    def words(*, grants: list[Path] | None = None, skip: tuple[str, ...] = (), **override: str) -> list[str]:
        result = ["cells"]
        for path in ([approval(step) for step in approvals.PREREQUISITES["cells"]] if grants is None else grants):
            result += ["--approval", str(path)]
        options = {**{name: str(path) for name, path in paths.items()}, "work-root": str(root / "work"),
                   "source-root": str(root / "sources"), "psql": str(psql), "iteration": "1",
                   "record-output": str(root / "record.json"), "exclusions-output": str(root / "exclusions.json"),
                   **override}
        for name, value in options.items():
            if name not in skip:
                result += [f"--{name}", value]
        return result

    calls: list[str] = []
    verdict = {"value": "infeasible"}

    def open_setup(**kwargs: Any) -> setup.SetupResult:
        calls.append("open_setup")
        return fake

    def assess(**kwargs: Any) -> SimpleNamespace:
        calls.append("assess")
        assert kwargs["consumed_raw"] == EMPTY_EXCLUSIONS and kwargs["iteration"] == 1
        assert kwargs["criteria_raw"] == documents["criteria"] and kwargs["allocation_raw"] == documents["allocation"]
        record = b'{"generated":"record"}\n'
        exclusions = ONE if verdict["value"] == "infeasible" else None
        return SimpleNamespace(record=record, exclusions=exclusions, cell_feasibility_sha256=sha(record),
                               cell_exclusions_sha256=sha(exclusions or EMPTY_EXCLUSIONS),
                               census={"planned": cells_fixture.planned_census(json.loads(kwargs["allocation_raw"]))},
                               verdict=verdict["value"])

    monkeypatch.setattr(custody_io, "check_interpreter", lambda: None)
    monkeypatch.setattr(custody_cells, "open_setup", open_setup)
    monkeypatch.setattr(custody_cells, "export_store_password", lambda reopened: calls.append("export"))
    monkeypatch.setattr(custody_cells, "read_projected_sources", lambda *args, **kwargs: {})
    monkeypatch.setattr(cell_feasibility, "assess", assess)

    def run(argv: list[str]) -> tuple[int, str, str]:
        capsys.readouterr()
        status = custody_main.main(argv)
        captured = capsys.readouterr()
        assert str(root) not in captured.out + captured.err
        return status, captured.out, captured.err

    def refuses(argv: list[str], code: str, *, reached: tuple[str, ...] = ()) -> None:
        calls.clear()
        assert run(argv) == (2, "", f"{PREFIX}{code}\n")
        assert tuple(calls) == reached
        assert not os.path.lexists(root / "record.json") and not os.path.lexists(root / "exclusions.json")

    return SimpleNamespace(root=root, words=words, approval=approval, run=run, refuses=refuses, calls=calls,
                           paths=paths, documents=documents, fake=fake, verdict=verdict)


def test_the_criteria_and_allocation_files_are_the_binding_pins() -> None:
    assert sha(CRITERIA_PATH.read_bytes()) == binding.APPROVED_CRITERIA_SHA256
    assert sha(ALLOCATION_PATH.read_bytes()) == binding.APPROVED_ALLOCATION_SHA256


def test_an_infeasible_verdict_writes_the_record_and_the_next_exclusions(cli: SimpleNamespace) -> None:
    status, out, err = cli.run(cli.words())
    assert (status, err) == (0, "") and out.count("\n") == 1
    printed = json.loads(out)
    assert tuple(printed) == ("cell_exclusions_sha256", "cell_feasibility_sha256", "census", "iteration", "verdict")
    assert printed["verdict"] == "infeasible" and printed["iteration"] == 1 and printed["census"] == {"planned": PLANNED}
    assert printed["cell_feasibility_sha256"] == sha((cli.root / "record.json").read_bytes())
    assert printed["cell_exclusions_sha256"] == sha((cli.root / "exclusions.json").read_bytes()) == sha(ONE)
    assert cli.calls == ["open_setup", "export", "assess"]


def test_a_feasible_verdict_writes_no_exclusions(cli: SimpleNamespace) -> None:
    cli.verdict["value"] = "feasible"
    status, out, _ = cli.run(cli.words())
    assert status == 0 and json.loads(out)["cell_exclusions_sha256"] == sha(EMPTY_EXCLUSIONS)
    assert (cli.root / "record.json").exists() and not os.path.lexists(cli.root / "exclusions.json")


def test_the_approvals_are_exactly_select_setup_and_witness(cli: SimpleNamespace) -> None:
    needed = approvals.PREREQUISITES["cells"]
    for step in needed:
        cli.refuses(cli.words(grants=[cli.approval(name) for name in needed if name != step]), "w2_approval:missing")
    every = [cli.approval(name) for name in needed]
    cli.refuses(cli.words(grants=[*every, _record("intake", {"pair_ledger_sha256": sha(b"x"),
                                                             "source_attestation_sha256": sha(b"y")}, cli.root)]),
                "w2_approval:unexpected")
    assert "diagnose" not in approvals.PREREQUISITES["cells"]


def test_every_consumed_document_is_checked_before_the_setup_is_opened(cli: SimpleNamespace) -> None:
    """The W2-RERUN-1 carry: no live read and no ``probe_routes`` until every approval digest matches."""
    other = sha(b"generated other")
    for step, field in (("select", "selection_sha256"), ("select", "catalog_sha256"),
                        ("setup", "setup_record_sha256"), ("setup", "destinations_sha256"),
                        ("witness", "exposure_sha256")):
        grants = [cli.approval(name, **({field: other} if name == step else {}))
                  for name in approvals.PREREQUISITES["cells"]]
        cli.refuses(cli.words(grants=grants), DIGESTS)
    for name in ("criteria", "allocation", "inventory"):
        changed = _write(cli.root / f"other-{name}.json", cli.documents[name] + b"\n")
        cli.refuses(cli.words(**{name: str(changed)}), DIGESTS)
    # Step 4b's census checks follow whatever allocation they read; only this pin keeps allocation v1 out (ADR 0243).
    cli.refuses(cli.words(allocation=str(LEGACY_ALLOCATION_PATH)), DIGESTS)
    receipt = json.loads(cli.documents["projection"])
    receipt["source_commitment_sha256"] = sha(b"generated other commitment")
    stale = _write(cli.root / "stale-projection.json", canonical_bytes(receipt, ascii_only=True))
    cli.refuses(cli.words(projection=str(stale)), DIGESTS)


def test_the_iteration_must_follow_the_consumed_document(cli: SimpleNamespace) -> None:
    for text in ("0", "01", "x", "-1", "1000"):
        cli.refuses(cli.words(iteration=text), ITERATION)
    cli.refuses(cli.words(iteration="2"), ITERATION)
    cli.refuses(cli.words(iteration="5"), ITERATION)
    one = _write(cli.root / "one.json", ONE)
    cli.refuses(cli.words(iteration="1", **{"cell-exclusions": str(one)}), ITERATION)
    # A document the approved (v1) selection does not name.
    cli.refuses(cli.words(iteration="2", **{"cell-exclusions": str(one)}), "w2_selection:exclusions")
    cli.refuses(cli.words(**{"cell-exclusions": str(_write(cli.root / "bad.json", b"{}"))}),
                "w2_cell_exclusions:shape")


def test_only_the_destination_recompute_refusal_is_remapped(cli: SimpleNamespace, monkeypatch: Any) -> None:
    def raising(code: str) -> Any:
        def open_setup(**kwargs: Any) -> Any:
            cli.calls.append("open_setup")
            raise SupplementError(code)
        return open_setup

    monkeypatch.setattr(custody_cells, "open_setup", raising("w2_setup:reopen_destinations"))
    cli.refuses(cli.words(), custody_cells.SETUP, reached=("open_setup",))
    monkeypatch.setattr(custody_cells, "open_setup", raising("w2_setup:reopen_record"))
    cli.refuses(cli.words(), "w2_setup:reopen_record", reached=("open_setup",))
    fake = _fake_setup(cli.documents["projection"])
    drifted = dataclasses.replace(fake, destinations={**fake.destinations,
                                                      (W3_DEFAULT_ARMS[0], 1): sha(b"generated drift")})
    monkeypatch.setattr(custody_cells, "open_setup", lambda **kwargs: cli.calls.append("open_setup") or drifted)
    cli.refuses(cli.words(), custody_cells.SETUP, reached=("open_setup",))


def test_a_missing_option_or_an_existing_output_refuses_before_any_read(cli: SimpleNamespace) -> None:
    for option in ("iteration", "exposure", "criteria", "record-output", "exclusions-output"):
        cli.refuses(cli.words(skip=(option,)), "usage")
    _write(cli.root / "exclusions.json", b"")
    assert cli.run(cli.words(grants=[]))[2] == f"{PREFIX}w2_custody:output_exists\n"


# ``select`` at k > 1 and the seal's ``cells`` approvals, through the CLI with generated placeholder inputs.

def _placeholders(root: Path, names: tuple[str, ...]) -> dict[str, str]:
    (root / "in").mkdir(exist_ok=True)
    return {name: str(_write(root / "in" / name, b"{}")) for name in names}


def _intake(root: Path) -> Path:
    return _record("intake", {"pair_ledger_sha256": sha(b"x"), "source_attestation_sha256": sha(b"y")}, root)


def _cells(root: Path, exclusions: bytes, record: bytes = b"{}") -> Path:
    return _record("cells", {"cell_feasibility_sha256": sha(record), "cell_exclusions_sha256": sha(exclusions)}, root)


def _select(root: Path, iteration: str, grants: list[Path], exclusions: bytes | None) -> list[str]:
    words = ["select", *[item for path in grants for item in ("--approval", str(path))], "--iteration", iteration]
    for name, value in _placeholders(root, custody_build.SELECT_INPUTS).items():
        words += [f"--{name}", value]
    if exclusions is not None:
        words += ["--cell-exclusions", str(_write(root / "in" / f"exclusions-{iteration}.json", exclusions))]
    return [*words, *[item for name in custody_build.SELECT_OUTPUTS for item in (f"--{name}", str(root / name))]]


@pytest.fixture
def refused(tmp_path: Path, monkeypatch: Any, capsys: pytest.CaptureFixture[str]) -> Any:
    monkeypatch.setattr(custody_io, "check_interpreter", lambda: None)

    def check(words: list[str], code: str) -> None:
        capsys.readouterr()
        assert custody_main.main(words) == 2
        assert capsys.readouterr() == ("", f"{PREFIX}{code}\n")

    return check


def test_select_after_iteration_one_consumes_the_previous_cells_approval(refused: Any, tmp_path: Path) -> None:
    root = tmp_path.resolve()
    refused(_select(root, "2", [_intake(root)], ONE), "w2_approval:missing")
    refused(_select(root, "1", [_intake(root), _cells(root, ONE)], None), "w2_approval:unexpected")
    refused(_select(root, "2", [_intake(root), _cells(root, TWO)], ONE), DIGESTS)
    # An omitted document is the canonical empty one, which the approval does not name.
    refused(_select(root, "2", [_intake(root), _cells(root, ONE)], None), DIGESTS)
    refused(_select(root, "3", [_intake(root), _cells(root, ONE)], ONE), ITERATION)
    # The approval check passes first, then the document refuses the iteration.
    capped = exclusions_chain(*[(sha(f"generated capped {number}".encode()),) for number in range(1, 5)])[-1]
    refused(_select(root, "5", [_intake(root), _cells(root, capped)], capped), ITERATION)
    # Iteration 2 with its approved document passes both and reaches the intake approval check.
    refused(_select(root, "2", [_intake(root), _cells(root, ONE)], ONE), DIGESTS)
    refused(_select(root, "2", [_intake(root), _cells(root, b"x")], b"x"), "w2_selection:exclusions")


def _seal(root: Path, cells: bytes, exclusions: bytes | None, prior: list[Path], prior_approvals: list[Path],
          approved: bytes | None = None) -> list[str]:
    files = _placeholders(root, (*custody_build.SEAL_INPUTS, *custody_build.SEAL_SUPPLEMENT_PATHS, "probe-receipt"))
    fake = _fake_setup(b"generated projection")
    files["destinations"] = str(_write(root / "in" / "destinations", fake.destinations_document()))
    files["cell-feasibility"] = str(_write(root / "in" / "cell-feasibility", cells))
    placeholder = sha(b"{}")
    grants = [_record("intake", {"pair_ledger_sha256": placeholder, "source_attestation_sha256": placeholder}, root),
              _record("select", {"selection_sha256": placeholder, "catalog_sha256": placeholder}, root),
              _record("setup", {"setup_record_sha256": placeholder,
                                "destinations_sha256": seal_inputs.destinations_sha256(fake.destinations)}, root),
              _record("witness", {"exposure_sha256": placeholder, "witness_evidence_sha256": placeholder}, root),
              _cells(root, ONE, cells if approved is None else approved)]
    words = ["seal", *[item for path in grants for item in ("--approval", str(path))]]
    for name, value in files.items():
        words += [f"--{name}", value]
    if exclusions is not None:
        words += ["--cell-exclusions", str(_write(root / "in" / "consumed", exclusions))]
    for path in prior:
        words += ["--prior-cells", str(path)]
    for path in prior_approvals:
        words += ["--prior-cells-approval", str(path)]
    return [*words, "--prompter-review", files["criteria"], "--prompter", "generated", "--attempt-id", "generated",
            "--member-journal", "m=/nonexistent", "--dispatch-run", "r=/nonexistent", "--outcome-run", "o=/nonexistent",
            "--supplement-journal", "m=/nonexistent", "--custody-root", str(root / "custody")]


def test_the_seal_consumes_the_final_cells_approval_and_pins_every_earlier_record(refused: Any,
                                                                                  tmp_path: Path) -> None:
    root = tmp_path.resolve()
    final = b'{"generated":"final record"}'
    refused(_seal(root, final, ONE, [], [], approved=b'{"other":1}'), DIGESTS)
    refused(_seal(root, final, None, [], []), DIGESTS)
    earlier = _write(root / "earlier.json", b'{"generated":"iteration 1"}')
    refused(_seal(root, final, ONE, [earlier], []), "w2_approval:missing")
    refused(_seal(root, final, ONE, [], [_cells(root, ONE, earlier.read_bytes())]), "w2_approval:unexpected")
    wrong_step = _record("witness", {"exposure_sha256": sha(b"x"), "witness_evidence_sha256": sha(b"y")}, root)
    refused(_seal(root, final, ONE, [earlier], [wrong_step]), "w2_approval:unexpected")
    refused(_seal(root, final, ONE, [earlier], [_cells(root, TWO, earlier.read_bytes())]), DIGESTS)
    refused(_seal(root, final, ONE, [earlier], [_cells(root, ONE, b"other record")]), DIGESTS)


def test_prior_cells_chains_each_approval_to_the_document_its_record_handed_on(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    first = b'{"generated":"iteration 1"}'
    second = canonical_bytes({"prior_exclusions_sha256": sha(ONE)})
    grants = [_cells(root, ONE, first), _cells(root, TWO, second)]
    approvals.prior_cells([first, second], grants, sha(TWO))
    approvals.prior_cells([], [], sha(EMPTY_EXCLUSIONS))
    for records, paths, consumed in (([first, second], grants, sha(ONE)), ([first, second], grants[::-1], sha(TWO)),
                                     ([first, b"not json"], grants, sha(TWO))):
        with pytest.raises(SupplementError, match=DIGESTS):
            approvals.prior_cells(records, paths, consumed)
    with pytest.raises(SupplementError, match="w2_approval:missing"):
        approvals.prior_cells([first, second], grants[:1], sha(TWO))
    with pytest.raises(SupplementError, match="w2_approval:unexpected"):
        approvals.prior_cells([first], grants, sha(TWO))
