"""W2-SUPP-2 replacement ``probe``: the probe CLI's receipt refusals, exclusive writes and chain carry.

These tests were split unchanged from ``retrieval_evaluation_w2_replacement_probe.unit.test.py``
by CLOE-RC010-W5REC-INV3 so that each module meets the 400-line file-length profile; no test, assertion
or helper was edited.
"""

from __future__ import annotations

import copy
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
import retrieval_evaluation_matched_binding as binding
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_cell_feasibility as cell_feasibility
import retrieval_evaluation_w2_cell_record as cell_record
import retrieval_evaluation_w2_cohort as cohort
import retrieval_evaluation_w2_custody_cells as custody_cells
import retrieval_evaluation_w2_custody_io as custody_io
import retrieval_evaluation_w2_replacement_probe as probe
import retrieval_evaluation_w2_replacement_probe_inputs as probe_inputs
import retrieval_evaluation_w2_replacement_receipt as receipts
from retrieval_evaluation_w2_reselect import EMPTY_EXCLUSIONS
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_source_attestation import descriptor_commitment
import retrieval_evaluation_w2_setup as setup
from retrieval_supplement_primitives import SupplementError, canonical_bytes

REPO = Path(probe.__file__).resolve().parents[1]
ALLOCATION_V2 = REPO / "docs/specs/cloe-v010-w2-matched-allocation-v2.json"
PREFIX = "retrieval_evaluation_w2_replacement_probe refused: "
GRAPH = "current_graph_baseline:sqlite"
PLANNED = cells_fixture.planned_census(json.loads(ALLOCATION_V2.read_bytes()))


def _canon(value: Any) -> bytes:
    return canonical_bytes(value, ascii_only=True)


# --- world, drafts and cohort --------------------------------------------------------------------------------------


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CohortWorld:
    (tmp_path / "world").mkdir()
    result = CohortWorld(tmp_path / "world")
    result.pin(monkeypatch)
    return result


def _selected(world: CohortWorld) -> list[str]:
    return list(json.loads(world.documents["selection"])["selected"])


def _draft_rows(world: CohortWorld, label: str = "A") -> list[dict[str, Any]]:
    rows = selection.inventory_rows(world.documents["inventory"])
    chosen = _selected(world)
    drafts = []
    for slot in probe_inputs.REPLACED_SLOTS:
        row = copy.deepcopy(rows[chosen[slot - 1]])
        row["question"] = f"{row['question']} Generated draft {label}{slot}."
        drafts.append(row)
    return drafts


def _draft_set(rows: list[dict[str, Any]], label: str = "A", **override: Any) -> bytes:
    return _canon({"schema": probe_inputs.DRAFT_SET_SCHEMA, "set": label, "drafts": rows, **override})


# --- classes -------------------------------------------------------------------------------------------------------

D1, D4, D10, KEPT = "d1" * 32, "d4" * 32, "da" * 32, "cc" * 32


# Each slot's planned floor per arm under allocation v2, in ``W3_DEFAULT_ARMS`` order (the record's ``planned_floor``).
FLOORS = {slot: [route["planned_floor"] for route in receipts.planned_routes(json.loads(ALLOCATION_V2.read_bytes()),
                                                                             slot)]
          for slot in selection.SLOTS}
# The record's task owners in slot order: the drafts in slots 1, 4 and 10, KEPT in slot 2, generated owners elsewhere.
OWNERS = [{1: D1, 2: KEPT, 4: D4, 10: D10}.get(slot, f"{slot:02x}" * 32) for slot in selection.SLOTS]


def _route(own: str, arm: str, status: str = "pinned_match", gold: list[str] | None = None,
           path: str = "native_grep", incompatible: tuple[tuple[str, ...], ...] = (),
           floor: str | None = None) -> dict[str, Any]:
    return {"own": own, "arm": arm, "planned_floor": floor, "cell_status": status, "gold": gold, "query_path": path,
            "attribution": {"excluded": [], "incompatible": [{"members": sorted(members), "reason": "native_surface"}
                                                             for members in incompatible]}}


def _layout(owners: list[str]) -> list[dict[str, Any]]:
    """72 clear routes, six per task in arm order, task s owned by ``owners[s - 1]``, each with its planned floor."""
    return [_route(own, arm, "unplanned_clear", floor=FLOORS[slot][position])
            for slot, own in zip(selection.SLOTS, owners, strict=True)
            for position, arm in enumerate(W3_DEFAULT_ARMS)]


def _clear_routes() -> list[dict[str, Any]]:
    return _layout(OWNERS)


def _census(planned: int = PLANNED, **counts: int) -> dict[str, int]:
    """A full step 4b census: feasible over ``planned`` unless ``counts`` changes it."""
    return {**dict.fromkeys(cell_record.CENSUS_FIELDS, 0), "routes": cell_record.ROUTES, "planned": planned,
            "planned_feasible": planned, **counts}


def _record(routes: list[dict[str, Any]], planned: int = PLANNED, **counts: int) -> bytes:
    """A synthetic record; its verdict is step 4b's function of its census (``receipt.record_feasible``)."""
    census = _census(planned, **counts)
    return _canon({"census": census, "routes": routes,
                   "verdict": "feasible" if receipts.record_feasible(census) else "infeasible"})


# --- the live chain with recording fakes ---------------------------------------------------------------------------


def _fake_setup(projection: bytes) -> setup.SetupResult:
    return setup.SetupResult(
        sha(projection), {key: sha(f"{key[0]}/{key[1]}".encode()) for key in product(W3_DEFAULT_ARMS, (1, 2))},
        dict.fromkeys(setup.MEASUREMENTS, 1), {key: sha(key.encode()) for key in setup.ROLE_KEYS}, {}, {})


class Cluster:
    """A fake PostgreSQL cluster: the census lists names, the runner applies CREATE and DROP statements."""

    def __init__(self, calls: list[str], existing: tuple[str, ...] = ()) -> None:
        self.names = {"postgres", *existing}
        self.calls = calls
        self.fail_drop = False

    def census(self) -> tuple[str, ...]:
        self.calls.append("census")
        return tuple(sorted(self.names))

    def run(self, statement: str) -> None:
        words = statement.split()
        self.calls.append(f"{words[0].lower()}:{words[-1] if words[0] == 'CREATE' else words[4]}")
        if words[0] == "CREATE":
            assert words[2] not in self.names
            self.names.add(words[2])
        else:
            assert words[:4] == ["DROP", "DATABASE", "IF", "EXISTS"] and words[5:] == ["WITH", "(FORCE)"]
            if self.fail_drop:
                raise RuntimeError("generated drop failure")
            self.names.discard(words[4])


def _write(path: Path, raw: bytes, mode: int = 0o600) -> Path:
    path.write_bytes(raw)
    path.chmod(mode)
    return path


@pytest.fixture
def cli(tmp_path: Path, world: CohortWorld, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> SimpleNamespace:
    root = tmp_path.resolve()
    (root / "in").mkdir()
    probe_root = root / "probe"
    probe_root.mkdir(mode=0o700)
    probe_root.chmod(0o700)
    rows = _draft_rows(world)
    drafts = [descriptor_commitment(row) for row in rows]
    paths = {
        "drafts": _write(root / "in/drafts.json", _draft_set(rows)),
        "base-inventory": _write(root / "in/inventory.json", world.documents["inventory"]),
        "base-selection": _write(root / "in/selection.json", world.documents["selection"]),
        "allocation": _write(root / "in/allocation.json", world.documents["allocation"]),
        "criteria": _write(root / "in/criteria.json", CRITERIA_PATH.read_bytes()),
        "pg-password-file": _write(root / "in/password", b"generated-password\n"),
        "psql": _write(root / "psql", b"#!/bin/sh\nexit 1\n", 0o755),
    }
    calls: list[str] = []
    cluster = Cluster(calls)
    seen: dict[str, Any] = {}
    fake: dict[str, setup.SetupResult] = {}
    exposure = b'{"generated":"exposure"}\n'

    def spy(module: Any, name: str, label: str | None = None) -> None:
        original = getattr(module, name)

        def wrapper(*args: Any, **kwargs: Any) -> Any:
            calls.append(label or name)
            result = original(*args, **kwargs)
            seen[label or name] = result
            return result

        monkeypatch.setattr(module, name, wrapper)

    for module, name in ((probe_inputs, "require_allocation"), (selection, "projection_receipt"),
                         (cohort, "consumed_exclusions"),
                         (probe, "catalog_bytes"), (binding, "_tasks"), (binding, "_allocation"),
                         (selection, "project"), (probe, "read_projected_sources"), (cohort, "live_checkout")):
        spy(module, name)

    def build_setup(**kwargs: Any) -> setup.SetupResult:
        calls.append("build_setup")
        seen["build_setup"] = kwargs
        kwargs["work_root"].mkdir(mode=0o700)
        (kwargs["work_root"] / "generated-store").write_text("generated")
        fake["setup"] = _fake_setup(kwargs["projection_receipt_raw"])
        return fake["setup"]

    def open_setup(**kwargs: Any) -> setup.SetupResult:
        calls.append("open_setup")
        return fake["setup"]

    def witness(**kwargs: Any) -> SimpleNamespace:
        calls.append("witness")
        seen["witness"] = kwargs
        return SimpleNamespace(exposure=exposure, evidence=b"generated evidence")

    def record_routes(selected: list[str]) -> list[dict[str, Any]]:
        routes = _layout(selected)
        graph = 18 + W3_DEFAULT_ARMS.index(GRAPH)
        routes[graph] = _route(selected[3], GRAPH, gold=["path_absent"], path="graph_observations",
                               floor=routes[graph]["planned_floor"])
        return routes

    def assess(**kwargs: Any) -> SimpleNamespace:
        calls.append("assess")
        seen["assess"] = kwargs
        # Slot 4's unreachable baseline gold makes the record infeasible (ruling F3).
        record = _record(record_routes(json.loads(kwargs["selection_raw"])["selected"]), baseline_unreachable_gold=1)
        return SimpleNamespace(record=record)

    monkeypatch.setattr(probe, "database_census", lambda arguments: cluster.census)
    monkeypatch.setattr(probe, "sql_runner", lambda arguments: cluster.run)
    monkeypatch.setattr(probe, "build_setup", build_setup)
    monkeypatch.setattr(probe, "open_setup", open_setup)
    monkeypatch.setattr(custody_cells, "open_setup", open_setup)
    monkeypatch.setattr(probe, "export_store_password", lambda reopened: calls.append("export_store_password"))
    monkeypatch.setattr(custody_io, "export_password", lambda endpoint: calls.append("export_password"))
    monkeypatch.setattr(probe, "witness", witness)
    monkeypatch.setattr(cell_feasibility, "assess", assess)
    monkeypatch.setattr(custody_io, "check_interpreter", lambda: None)

    def words(*extra: str, skip: tuple[str, ...] = (), **override: str) -> list[str]:
        options = {**{name: str(path) for name, path in paths.items()}, "probe-root": str(probe_root),
                   "custody-root": str(root / "custody"), "set": "A", "round": "1",
                   "maintenance-database": "postgres", "pg-host": "127.0.0.1", "pg-port": "5432",
                   "pg-user": "generated_user", **override}
        result = ["probe", *extra]
        for name, value in options.items():
            if name not in skip:
                result += [f"--{name}", value]
        return result

    def run(argv: list[str]) -> tuple[int, Any, str]:
        code = probe.main(argv)
        captured = capsys.readouterr()
        return code, json.loads(captured.out) if code == 0 else None, captured.out + captured.err

    return SimpleNamespace(root=root, probe_root=probe_root, paths=paths, calls=calls, cluster=cluster, seen=seen,
                           words=words, run=run, drafts=drafts, world=world, exposure=exposure)


def _receipt(cli: SimpleNamespace, label: str = "A", round_number: int = 1) -> Path:
    return cli.probe_root / receipts.receipt_name(label, round_number)


def test_another_sets_receipt_or_a_non_regular_receipt_entry_refuses_roots(cli: SimpleNamespace) -> None:
    roots = PREFIX + "w2_custody:roots\n"
    other = _write(_receipt(cli, "B"), b"generated receipt")
    assert cli.run(cli.words())[2] == roots
    other.unlink()
    _receipt(cli).mkdir()
    assert cli.run(cli.words(round="2"))[2] == roots
    _receipt(cli).rmdir()
    _receipt(cli).symlink_to(cli.paths["drafts"])
    assert cli.run(cli.words(round="2"))[2] == roots
    assert "census" not in cli.calls


@pytest.mark.parametrize("damage", ["truncated", "other_round", "other_set"])
def test_an_unreadable_or_misnamed_earlier_receipt_refuses_probe_receipt_before_the_census(
        cli: SimpleNamespace, damage: str) -> None:
    assert cli.run(cli.words())[0] == 0
    path = _receipt(cli)
    raw = path.read_bytes()
    document = json.loads(raw)
    damaged = {"truncated": raw[:-7], "other_round": _canon({**document, "round": 2}),
               "other_set": _canon({**document, "set": "B"})}[damage]
    path.write_bytes(damaged)
    cli.calls.clear()
    code, _, text = cli.run(cli.words(round="2"))
    assert (code, text) == (2, PREFIX + "w2_replacement:probe_receipt\n")
    assert "census" not in cli.calls and os.listdir(cli.probe_root) == ["probe-receipt-A-1.json"]


def test_the_receipt_name_never_holds_partial_bytes_and_no_partial_name_is_left(
        cli: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_link(*args: Any, **kwargs: Any) -> None:
        assert sorted(os.listdir(cli.probe_root)) == [".probe-receipt-A-1.json.partial"]
        raise OSError("generated link failure")

    monkeypatch.setattr(probe.os, "link", no_link)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "held:OSError\n")
    assert os.listdir(cli.probe_root) == []


def test_an_existing_receipt_name_is_never_replaced(cli: SimpleNamespace) -> None:
    target = _write(cli.probe_root / "generated", b"generated receipt")
    with pytest.raises(FileExistsError):
        probe.write_receipt(cli.probe_root, "generated", b"other bytes")
    assert target.read_bytes() == b"generated receipt" and os.listdir(cli.probe_root) == ["generated"]


@pytest.mark.parametrize("failure", ["chain", "teardown", "census"])
def test_a_refused_run_writes_no_receipt(cli: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    if failure == "chain":
        monkeypatch.setattr(probe, "witness", lambda **kwargs: (_ for _ in ()).throw(SupplementError("w2_witness:probe")))
    elif failure == "teardown":
        cli.cluster.fail_drop = True
    else:
        monkeypatch.setattr(cell_feasibility, "assess", lambda **kwargs: SimpleNamespace(
            record=_record(_clear_routes(), planned=PLANNED + 1)))
    code, _, text = cli.run(cli.words())
    assert code == 2, text
    assert os.listdir(cli.probe_root) == []


def test_a_kept_receipt_lost_during_the_chain_refuses_teardown(cli: SimpleNamespace,
                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    assert cli.run(cli.words())[0] == 0
    original = cell_feasibility.assess

    def lose(**kwargs: Any) -> Any:
        _receipt(cli).unlink()
        return original(**kwargs)

    monkeypatch.setattr(cell_feasibility, "assess", lose)
    code, _, text = cli.run(cli.words(round="2"))
    assert (code, text) == (2, PREFIX + "w2_replacement:teardown\n")
    assert os.listdir(cli.probe_root) == []


def test_the_chain_carries_the_catalog_receipt_exposure_sources_and_probe_selection(cli: SimpleNamespace) -> None:
    code, _, text = cli.run(cli.words())
    assert code == 0, text
    seen = cli.seen
    projected = seen["project"]
    assert projected == seen["projection_receipt"]
    assert seen["build_setup"]["projection_receipt_raw"] == projected
    assert seen["build_setup"]["work_root"] == cli.probe_root / probe.WORK
    assert seen["build_setup"]["postgres"].databases == probe.PROBE_DATABASES
    witnessed = seen["witness"]
    assert witnessed["catalog_raw"] == seen["catalog_bytes"] and witnessed["projection_receipt_raw"] == projected
    assert witnessed["source_root"] == cli.probe_root / probe.SOURCES
    assessed = seen["assess"]
    assert assessed["exposure_raw"] == cli.exposure and assessed["documents"] == seen["read_projected_sources"]
    assert assessed["catalog_raw"] == seen["catalog_bytes"]
    assert (assessed["consumed_raw"], assessed["iteration"]) == (EMPTY_EXCLUSIONS, 1)
    chosen = json.loads(assessed["selection_raw"])
    assert chosen["schema"] == selection.SELECTION_SCHEMA and assessed["expected_selection"] == sha(
        assessed["selection_raw"])
    assert [chosen["selected"][slot - 1] for slot in probe_inputs.REPLACED_SLOTS] == cli.drafts
    kept = [slot for slot in selection.SLOTS if slot not in probe_inputs.REPLACED_SLOTS]
    base = _selected(cli.world)
    assert [chosen["selected"][slot - 1] for slot in kept] == [base[slot - 1] for slot in kept]
    assert chosen["inventory_sha256"] == sha(assessed["inventory_raw"])
    assert seen["read_projected_sources"].keys() == cohort_projection_keys(cli.world)


def cohort_projection_keys(world: CohortWorld) -> set[tuple[int, str, str]]:
    """The drafts copy the replaced rows' records, so the probe projects exactly the world's merged tree."""
    documents = selection._selected_documents(world.documents["inventory"], world.documents["selection"],
                                              sha(world.documents["selection"]))
    return {(generation, alias, path.as_posix()) for generation, alias, path in documents}
