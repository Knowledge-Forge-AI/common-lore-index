"""W2-SUPP-2 replacement ``probe``: the probe CLI's endpoint, psql and teardown refusals and its root rules.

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


def test_a_leftover_probe_database_refuses_before_anything_is_created(cli: SimpleNamespace) -> None:
    cli.cluster.names.add("w2probe_graph_gen1")
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:databases\n")
    assert not any(call.startswith(("create:", "drop:")) for call in cli.calls) and "project" not in cli.calls
    assert os.listdir(cli.probe_root) == []


def test_an_unreadable_census_refuses_endpoint_before_anything_is_created(cli: SimpleNamespace,
                                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    def down() -> tuple[str, ...]:
        cli.calls.append("census")
        raise OSError("generated unreachable endpoint")

    monkeypatch.setattr(probe, "database_census", lambda arguments: down)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + probe.ENDPOINT + "\n")
    assert not any(call.startswith(("create:", "drop:")) for call in cli.calls) and "project" not in cli.calls
    assert os.listdir(cli.probe_root) == []


def test_a_failed_statement_refuses_psql(monkeypatch: pytest.MonkeyPatch) -> None:
    endpoint = SimpleNamespace(psql_command="/generated/psql", host="127.0.0.1", port=5432, user="generated_user",
                               password="generated-password")
    monkeypatch.setattr(custody_io, "postgres", lambda arguments, databases: endpoint)
    monkeypatch.setattr(probe, "bounded_run", lambda command, **kwargs: (1, b"", b""))
    run = probe.sql_runner(SimpleNamespace(maintenance_database="postgres"))
    _refused("w2_replacement:psql", run, "CREATE DATABASE w2probe_generated")


def test_a_failed_create_keeps_the_psql_code_and_still_tears_down(cli: SimpleNamespace,
                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    def refusing(statement: str) -> None:
        if statement.startswith("CREATE"):
            cli.calls.append("create:refused")
            raise SupplementError("w2_replacement:psql")
        cli.cluster.run(statement)

    monkeypatch.setattr(probe, "sql_runner", lambda arguments: refusing)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:psql\n")
    assert cli.calls[-5:] == [*(f"drop:{name}" for name in probe.PROBE_DATABASES.values()), "census"]
    assert cli.cluster.names == {"postgres"} and os.listdir(cli.probe_root) == []


def test_a_static_refusal_precedes_the_census_and_every_write(cli: SimpleNamespace) -> None:
    cli.paths["drafts"].write_bytes(_draft_set(_draft_rows(cli.world)[:2]))
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:drafts\n")
    assert "census" not in cli.calls and os.listdir(cli.probe_root) == []


def test_a_refusal_inside_the_chain_still_tears_down_and_keeps_its_own_code(cli: SimpleNamespace,
                                                                           monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(**kwargs: Any) -> Any:
        cli.calls.append("witness")
        raise SupplementError("w2_witness:probe")

    monkeypatch.setattr(probe, "witness", refuse)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_witness:probe\n")
    assert cli.calls[-5:] == [*(f"drop:{name}" for name in probe.PROBE_DATABASES.values()), "census"]
    assert cli.cluster.names == {"postgres"} and os.listdir(cli.probe_root) == []


def test_an_interrupt_inside_the_chain_still_tears_down(cli: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupt(**kwargs: Any) -> Any:
        raise KeyboardInterrupt

    monkeypatch.setattr(cell_feasibility, "assess", interrupt)
    with pytest.raises(KeyboardInterrupt):
        probe.probe_step(cli.words()[1:])
    assert cli.cluster.names == {"postgres"} and os.listdir(cli.probe_root) == []


def test_a_failed_drop_refuses_teardown_and_replaces_the_chain_refusal(cli: SimpleNamespace,
                                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    cli.cluster.fail_drop = True
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:teardown\n")
    monkeypatch.setattr(probe, "witness", lambda **kwargs: (_ for _ in ()).throw(SupplementError("w2_witness:probe")))
    cli.cluster.names = {"postgres"}
    cli.cluster.fail_drop = True
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:teardown\n")


def test_a_leftover_root_or_unremovable_database_refuses_teardown(cli: SimpleNamespace,
                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    original = cell_feasibility.assess

    def stray(**kwargs: Any) -> Any:
        (cli.probe_root / "generated-stray").write_text("stray")
        return original(**kwargs)

    monkeypatch.setattr(cell_feasibility, "assess", stray)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:teardown\n")
    (cli.probe_root / "generated-stray").unlink()
    monkeypatch.setattr(cell_feasibility, "assess", original)
    cli.cluster.names = {"postgres"}
    census = cli.cluster.census
    states = iter((False, True))

    def sticky() -> tuple[str, ...]:
        return (*census(), "w2probe_lexical_gen2") if next(states) else census()

    monkeypatch.setattr(probe, "database_census", lambda arguments: sticky)
    code, _, text = cli.run(cli.words())
    assert (code, text) == (2, PREFIX + "w2_replacement:teardown\n")


@pytest.mark.parametrize(("extra", "override", "code"), [
    (("--approval", "/generated/approval.json"), {}, "usage"),
    ((), {"round": "0"}, "usage"),
    ((), {"round": "4"}, "usage"),
    ((), {"set": "C"}, "usage"),
    ((), {"set": "B"}, "w2_replacement:drafts"),
])
def test_cli_refusals_before_any_write(cli: SimpleNamespace, extra: tuple[str, ...], override: dict[str, str],
                                       code: str) -> None:
    status, _, text = cli.run(cli.words(*extra, **override))
    assert (status, text) == (2, PREFIX + code + "\n")
    assert "census" not in cli.calls and os.listdir(cli.probe_root) == []


def test_the_probe_root_must_be_private_hold_only_receipts_and_be_disjoint(cli: SimpleNamespace) -> None:
    roots = "w2_custody:roots"
    for override in ({"custody-root": str(cli.probe_root)}, {"custody-root": str(cli.probe_root / "custody")},
                     {"custody-root": str(cli.root)}):
        assert cli.run(cli.words(**override))[2] == PREFIX + roots + "\n"
    (cli.probe_root / "generated-entry").write_text("entry")
    assert cli.run(cli.words())[2] == PREFIX + roots + "\n"
    (cli.probe_root / "generated-entry").unlink()
    cli.probe_root.chmod(0o755)
    assert cli.run(cli.words())[2] == PREFIX + roots + "\n"
    assert "census" not in cli.calls
