"""W2-SUPP-2 replacement ``probe``: the probe CLI's custody-order chain and teardown, and its receipt rounds.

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
import stat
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
import retrieval_evaluation_w2_selection as selection
from retrieval_evaluation_w2_source_attestation import descriptor_commitment
import retrieval_evaluation_w2_setup as setup
from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_bytes

REPO = Path(probe.__file__).resolve().parents[1]
ALLOCATION_V2 = REPO / "docs/specs/cloe-v010-w2-matched-allocation-v2.json"
PREFIX = "retrieval_evaluation_w2_replacement_probe refused: "
GRAPH = "current_graph_baseline:sqlite"
PLANNED = cells_fixture.planned_census(json.loads(ALLOCATION_V2.read_bytes()))


def _canon(value: Any) -> bytes:
    return canonical_bytes(value, ascii_only=True)


def _refused(code: str, action: Any, *args: Any, **kwargs: Any) -> None:
    with pytest.raises(SupplementError) as raised:
        action(*args, **kwargs)
    assert str(raised.value) == code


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


# Each slot's planned floor per arm under allocation v2, in ``W3_DEFAULT_ARMS`` order (the record's ``planned_floor``).
FLOORS = {slot: [route["planned_floor"] for route in receipts.planned_routes(json.loads(ALLOCATION_V2.read_bytes()),
                                                                             slot)]
          for slot in selection.SLOTS}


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


def _census(planned: int = PLANNED, **counts: int) -> dict[str, int]:
    """A full step 4b census: feasible over ``planned`` unless ``counts`` changes it."""
    return {**dict.fromkeys(cell_record.CENSUS_FIELDS, 0), "routes": cell_record.ROUTES, "planned": planned,
            "planned_feasible": planned, **counts}


def _record(routes: list[dict[str, Any]], planned: int = PLANNED, **counts: int) -> bytes:
    """A synthetic record; its verdict is step 4b's function of its census (``receipt.record_feasible``)."""
    census = _census(planned, **counts)
    return _canon({"census": census, "routes": routes,
                   "verdict": "feasible" if receipts.record_feasible(census) else "infeasible"})


def _planned(slot: int) -> list[dict[str, Any]]:
    return receipts.planned_routes(json.loads(ALLOCATION_V2.read_bytes()), slot)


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


def test_the_probe_runs_the_chain_in_the_custody_order_and_tears_everything_down(cli: SimpleNamespace) -> None:
    code, line, text = cli.run(cli.words())
    assert code == 0, text
    creates = [f"create:{name}" for name in probe.PROBE_DATABASES.values()]
    drops = [f"drop:{name}" for name in probe.PROBE_DATABASES.values()]
    assert cli.calls == [
        "require_allocation", "live_checkout", "consumed_exclusions", "projection_receipt", "catalog_bytes", "_tasks",
        "_allocation", "census", "project", *creates, "export_password", "build_setup", "open_setup",
        "export_store_password", "witness", "open_setup", "export_store_password", "read_projected_sources",
        "assess", *drops, "census"]
    assert cli.cluster.names == {"postgres"} and os.listdir(cli.probe_root) == ["probe-receipt-A-1.json"]
    assert set(line) == {"set", "round", "drafts_sha256", "commit", "tree", "closure_sha256", "drafts", "census",
                         "verdict", "cell_feasibility_sha256", "teardown", "receipt_sha256", "authors"}
    assert (line["set"], line["round"], line["teardown"]) == ("A", 1, {"databases": 0, "roots": 0})
    assert line["census"] == _census(baseline_unreachable_gold=1) and line["verdict"] == "infeasible"
    assert line["drafts"] == [
        {"slot": 1, "commitment": cli.drafts[0], "class": "feasible", "routes": _planned(1)},
        {"slot": 4, "commitment": cli.drafts[1], "class": "gold_reachability:graph_observations",
         "routes": _planned(4)},
        {"slot": 10, "commitment": cli.drafts[2], "class": "feasible", "routes": _planned(10)}]
    assert line["authors"] == [{"slot": 1, "verdict": "pass", "class": "feasible"},
                               {"slot": 4, "verdict": "fail", "class": "gold_reachability:graph_observations"},
                               {"slot": 10, "verdict": "pass", "class": "feasible"}]
    assert str(cli.root) not in text and "Generated draft" not in text and "generated-password" not in text


def _receipt(cli: SimpleNamespace, label: str = "A", round_number: int = 1) -> Path:
    return cli.probe_root / receipts.receipt_name(label, round_number)


def _kept(cli: SimpleNamespace) -> list[str]:
    chosen = _selected(cli.world)
    return [chosen[slot - 1] for slot in selection.SLOTS if slot not in probe_inputs.REPLACED_SLOTS]


def _check_finals(cli: SimpleNamespace, final: dict[str, Any]) -> None:
    """``ledger``'s check with ``final`` as both sets' final receipt, over the probe's own drafts and cohort."""
    retained = {commitment: {"slot": slot} for commitment, slot in zip(_kept(cli), receipts.COHORT_SLOTS, strict=True)}
    receipts.check_finals(final, {**final, "set": "B"}, drafts_a=cli.drafts, drafts_b=cli.drafts, retained=retained,
                          allocation_raw=ALLOCATION_V2.read_bytes(),
                          expected_allocation_sha256=selection.APPROVED_ALLOCATION_SHA256)


def test_a_successful_round_writes_its_receipt_exclusively_and_keeps_it(cli: SimpleNamespace) -> None:
    code, line, text = cli.run(cli.words())
    assert code == 0, text
    path = _receipt(cli)
    raw = path.read_bytes()
    assert stat.S_IMODE(os.lstat(path).st_mode) == 0o600 and stat.S_ISREG(os.lstat(path).st_mode)
    assert digest_bytes(raw) == line["receipt_sha256"]
    expected = {"schema": receipts.RECEIPT_SCHEMA, "set": "A", "round": 1,
                "probe_tool_sha256": receipts.probe_tool_sha256(), "allocation_sha256": sha(ALLOCATION_V2.read_bytes()),
                "census": line["census"], "verdict": line["verdict"], "cohort": _kept(cli),
                "drafts": [{"slot": row["slot"], "commitment": row["commitment"], "verdict": row["class"],
                            "routes": _planned(row["slot"])} for row in line["drafts"]]}
    assert raw == _canon(expected)
    assert expected["allocation_sha256"] == selection.APPROVED_ALLOCATION_SHA256
    named = (path.name, raw)
    assert receipts.read_receipt(*named) == expected and receipts.final_receipt([named], "A") == expected
    # The record charges slot 4, so ledger's final-receipt check refuses this round.
    _refused(receipts.RECEIPT, _check_finals, cli, expected)


def test_a_round_failing_only_on_retained_rows_is_infeasible_and_cannot_be_final(
        cli: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    def assess(**kwargs: Any) -> SimpleNamespace:
        selected = json.loads(kwargs["selection_raw"])["selected"]
        routes = _layout(selected)
        routes[6] = _route(selected[1], W3_DEFAULT_ARMS[0], "not_completed", floor=routes[6]["planned_floor"])
        return SimpleNamespace(record=_record(routes, planned_feasible=PLANNED - 1, not_completed=1))

    monkeypatch.setattr(cell_feasibility, "assess", assess)
    code, line, text = cli.run(cli.words())
    assert code == 0, text
    assert [row["class"] for row in line["drafts"]] == ["feasible"] * 3 and line["verdict"] == "infeasible"
    final = receipts.final_receipt([(_receipt(cli).name, _receipt(cli).read_bytes())], "A")
    assert final["verdict"] == "infeasible" and {row["verdict"] for row in final["drafts"]} == {"feasible"}
    _refused(receipts.RECEIPT, _check_finals, cli, final)
    _check_finals(cli, {**final, "census": _census(), "verdict": "feasible"})


def test_the_next_round_keeps_the_earlier_receipt_and_writes_after_it(cli: SimpleNamespace) -> None:
    assert cli.run(cli.words())[0] == 0
    first = _receipt(cli).read_bytes()
    code, line, text = cli.run(cli.words(round="2"))
    assert code == 0, text
    assert sorted(os.listdir(cli.probe_root)) == ["probe-receipt-A-1.json", "probe-receipt-A-2.json"]
    assert _receipt(cli).read_bytes() == first and line["teardown"] == {"databases": 0, "roots": 0}
    second = _receipt(cli, round_number=2).read_bytes()
    named = [(receipts.receipt_name("A", 2), second), (receipts.receipt_name("A", 1), first)]
    assert receipts.final_receipt(named, "A")["round"] == 2


@pytest.mark.parametrize(("present", "round_number"), [((), "2"), ((1,), "1"), ((1,), "3"), ((1, 2), "2"),
                                                       ((2,), "3"), ((1, 2, 3), "3")])
def test_a_rerun_round_or_a_gap_refuses_receipt_round_before_the_census(
        cli: SimpleNamespace, present: tuple[int, ...], round_number: str) -> None:
    for number in present:
        _write(_receipt(cli, round_number=number), b"generated receipt")
    code, _, text = cli.run(cli.words(round=round_number))
    assert (code, text) == (2, PREFIX + "w2_replacement:receipt_round\n")
    assert "census" not in cli.calls
    assert sorted(os.listdir(cli.probe_root)) == sorted(receipts.receipt_name("A", number) for number in present)


def test_the_step_is_exported_for_a_shared_supplement_cli() -> None:
    assert dict(probe.STEPS) == {"probe": probe.probe_step}
    assert probe.PROBE_DATABASES == {key: f"w2probe_{key}" for key in setup.DATABASE_KEYS}
