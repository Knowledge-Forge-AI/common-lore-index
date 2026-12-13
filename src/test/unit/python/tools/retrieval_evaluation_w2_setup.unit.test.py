"""Prove the W2-BUILD-6 setup without a database: sources, documents, receipts and the setup-cost producer.

The projected tree comes from the W2-BUILD-3 projection over the generated selection world. The setup-cost receipt
is built over a generated catalog's projected admission (``project_mixed_requests`` and ``bind_mixed_admission``)
whose candidate closure is the live matched closure, and it must pass the matched acceptance controls. Live stores
are covered by ``w2_setup.int.test.py``. Every input is generated.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from itertools import product
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index_test_support.retrieval_evaluation_generated_grade import generated_positive_catalog
from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha
from common_lore_index_test_support.w2_selection_world import candidate_rows, inventory_bytes, selection_bytes
from retrieval_evaluation_matched_acceptance import MatchedAcceptancePins, _controls
from retrieval_evaluation_matched_binding import SOURCE_MEMBER
from retrieval_evaluation_mixed_ranking import NATIVE_LAUNCH_PLAN_MEMBER
from retrieval_evaluation_mixed_request_projection import (
    MixedAdmissionBundle, MixedRequestProjection, bind_mixed_admission, project_mixed_requests,
)
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_closure as w2_closure
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_setup as setup
from retrieval_supplement_primitives import canonical_bytes

CASES = tuple((f"generated-{index:02d}", 1 + index % 2) for index in range(12))
DESTINATIONS = {(arm, generation): sha(f"setup {arm}/{generation}".encode())
                for arm, generation in product(W3_DEFAULT_ARMS, (1, 2))}
BINDING = sha(b"generated binding")
ATTEMPT = "generated-w2-setup-cost"
DATABASES = {key: f"generated_{key}" for key in setup.DATABASE_KEYS}


def _projected(root: Path) -> tuple[Path, bytes]:
    rows = candidate_rows()
    inventory = inventory_bytes(rows)
    chosen = selection_bytes(rows, inventory)
    target = root / "sources"
    return target, selection.project(inventory, chosen, expected_selection=sha(chosen), target=target)


def _postgres(**changes: Any) -> setup.SetupPostgres:
    values: dict[str, Any] = {"host": "127.0.0.1", "port": 55433, "user": "generated_user",
                              "databases": DATABASES, "password": "generated-secret", "psql_command": "psql"}
    return setup.SetupPostgres(**(values | changes))


def _result(destinations: dict[tuple[str, int], str] | None = None, **changes: Any) -> setup.SetupResult:
    measurements = {name: 100 + index for index, name in enumerate(setup.MEASUREMENTS)}
    epochs = {key: sha(f"role {key}".encode()) for key in setup.ROLE_KEYS}
    result = setup.SetupResult(sha(b"generated projection"), destinations or DESTINATIONS, measurements, epochs, {}, {})
    return replace(result, **changes)


@pytest.fixture(scope="module")
def closure() -> dict[str, str]:
    return seal_inputs.closure_digests(seal_inputs.REPO)


def _admission(closure: dict[str, str], *, binding: str | None = BINDING) -> tuple[MixedRequestProjection,
                                                                                   MixedAdmissionBundle]:
    catalog = generated_positive_catalog(CASES)
    projection = project_mixed_requests(catalog, expected_catalog_sha256=sha(catalog), expected_cases=CASES,
                                        attempt_id=ATTEMPT, destination_digests=DESTINATIONS)
    sources = dict(closure) | ({} if binding is None else {SOURCE_MEMBER: binding})
    bundle = bind_mixed_admission(
        attempt_id=ATTEMPT, projection=projection, expected_schedule_sha256=sha(projection.schedule),
        expected_cases=CASES, command_digests={ordinal: sha(f"command {ordinal}".encode()) for ordinal in range(36)},
        candidate_source_digests=sources)
    return projection, bundle


def _cost_inputs(closure: dict[str, str], **changes: Any) -> dict[str, Any]:
    projection, bundle = _admission(closure)
    result = _result()
    return {"reopened": result, "setup_record_raw": result.setup_record(),
            "destinations_raw": result.destinations_document(),
            "binding_sha256": BINDING, "admission_sha256": bundle.authority.admission_sha256,
            "declaration_raw": bundle.declaration, "schedule_raw": projection.schedule,
            "members": projection.members} | changes


def test_the_projected_tree_is_read_back_against_its_receipt(tmp_path: Path) -> None:
    sources, receipt = _projected(tmp_path.resolve())
    documents = setup.read_projected_sources(sources, receipt, expected_projection_sha256=sha(receipt))
    counts = json.loads(receipt)["generation_counts"]
    assert len(documents) == counts["1"] + counts["2"]
    for (generation, alias, relative), raw in documents.items():
        assert (sources / str(generation) / alias / relative).read_bytes() == raw
    assert setup._declared(documents, 1) == ("core", "companion")
    assert setup._declared(documents, 2) == ("core", "companion", "feeds")
    refused("w2_setup:declared_aliases", lambda: setup._declared({(1, "feeds", "a.txt"): b"generated"}, 1))


def _tamper(sources: Path, fault: str) -> None:
    core = sources / "1/core/fixture/c00/core.txt"
    if fault == "changed":
        core.write_bytes(b"generated substitute\n")
    elif fault == "extra":
        (sources / "1/core/fixture/c00/extra.txt").write_bytes(b"generated extra\n")
    elif fault == "missing":
        core.unlink()
    elif fault == "empty":
        core.write_bytes(b"")
    elif fault == "file_link":
        raw = core.read_bytes()
        core.unlink()
        (sources / "outside.txt").write_bytes(raw)
        core.symlink_to(sources / "outside.txt")
    elif fault == "directory_link":
        os.rename(sources / "2/mailbox", sources / "mailbox-moved")
        (sources / "2/mailbox").symlink_to(sources / "mailbox-moved")
    elif fault == "missing_alias":
        (sources / "2/mailbox").rmdir()
    elif fault == "extra_generation":
        (sources / "3").mkdir()
    elif fault == "fifo":
        os.mkfifo(sources / "1/core/fixture/c00/pipe")


@pytest.mark.parametrize("fault", ["changed", "extra", "missing", "empty", "file_link", "directory_link",
                                   "missing_alias", "extra_generation", "fifo"])
def test_a_changed_projected_tree_is_refused_before_any_publication(tmp_path: Path, fault: str) -> None:
    root = tmp_path.resolve()
    sources, receipt = _projected(root)
    _tamper(sources, fault)
    work = root / "work"
    refused("w2_setup:source_tree", lambda: setup.build_setup(
        source_root=sources, projection_receipt_raw=receipt, expected_projection_sha256=sha(receipt),
        work_root=work, postgres=_postgres()))
    assert not work.exists()


def test_the_projection_receipt_and_source_root_are_checked(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    sources, receipt = _projected(root)

    def read(raw: bytes = receipt, *, expected: str | None = None, source: Path = sources) -> object:
        return setup.read_projected_sources(source, raw, expected_projection_sha256=expected or sha(raw))

    refused("w2_setup:projection_receipt", lambda: read(expected=sha(b"another receipt")))
    refused("w2_setup_projection:invalid_sha256", lambda: read(expected="generated"))
    document = json.loads(receipt)
    refused("w2_setup:projection_receipt", lambda: read(json.dumps(document, indent=1).encode()))
    refused("w2_setup:projection_receipt", lambda: read(canon(document | {"schema": "generated"})))
    refused("w2_setup:projection_receipt", lambda: read(canon(document | {"selected_cases": 11})))
    refused("w2_setup:projection_receipt:unknown_fields", lambda: read(canon(document | {"extra": 1})))
    refused("w2_setup:source_tree", lambda: read(canon(document | {"generation_counts": {"1": 1, "2": 1}})))
    refused("w2_setup:source_tree", lambda: read(canon(document | {"source_commitment_sha256": sha(b"other")})))
    refused("w2_setup:source_root", lambda: read(source=Path("sources")))
    (root / "linked").symlink_to(sources)
    refused("w2_setup:source_root", lambda: read(source=root / "linked"))


def test_the_work_root_must_be_absolute_resolved_and_empty(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    sources, receipt = _projected(root)

    def build(work: Path) -> object:
        return setup.build_setup(source_root=sources, projection_receipt_raw=receipt,
                                 expected_projection_sha256=sha(receipt), work_root=work, postgres=_postgres())

    occupied = root / "occupied"
    occupied.mkdir()
    (occupied / "kept.txt").write_bytes(b"generated")
    refused("w2_setup:work_root", lambda: build(occupied))
    assert sorted(path.name for path in occupied.iterdir()) == ["kept.txt"]
    refused("w2_setup:work_root", lambda: build(Path("work")))
    (root / "link").symlink_to(occupied)
    refused("w2_setup:work_root", lambda: build(root / "link"))
    refused("w2_setup:work_root", lambda: build(root / "missing-parent" / "work"))
    untyped_postgres: Any = DATABASES
    refused("w2_setup:postgres", lambda: setup.build_setup(
        source_root=sources, projection_receipt_raw=receipt, expected_projection_sha256=sha(receipt),
        work_root=root / "work", postgres=untyped_postgres))
    refused("w2_setup:work_root", lambda: setup.open_setup(
        work_root=root / "absent", psql_command="psql", destinations_raw=_result().destinations_document(),
        setup_record_raw=_result().setup_record()))


@pytest.mark.parametrize("changes", [
    {"databases": {key: value for key, value in DATABASES.items() if key != "lexical_gen2"}},
    {"databases": DATABASES | {"lexical_gen2": DATABASES["graph_gen2"]}},
    {"databases": DATABASES | {"extra": "generated_extra"}},
    {"databases": DATABASES | {"graph_gen1": "Generated-Name"}},
    {"port": 0}, {"port": True}, {"port": "55433"}, {"user": "generated user"}, {"user": 'generated"user'},
    {"host": 'generated"host'}, {"host": ""}, {"password": 7}, {"psql_command": ""},
])
def test_a_malformed_postgres_endpoint_is_refused(changes: dict[str, Any]) -> None:
    refused("w2_setup:postgres", lambda: _postgres(**changes))


def test_the_postgres_endpoint_repr_holds_no_password_or_command() -> None:
    text = repr(_postgres(psql_command="/generated/psql"))
    assert "generated-secret" not in text and "/generated/psql" not in text


def test_the_documents_round_trip_through_the_seal_readers() -> None:
    result = _result()
    destinations = result.destinations_document()
    assert seal_inputs.read_destinations(destinations) == DESTINATIONS
    record = setup.read_setup_record(result.setup_record())
    assert record["destinations_sha256"] == seal_inputs.destinations_sha256(DESTINATIONS)
    assert record["source_projection_sha256"] == sha(b"generated projection")
    assert set(record["measurements"]) == {f"{view}_gen{generation}" for view, generation in product(
        ("sqlite_projection", "postgres_projection", "postgres_lexical"), (1, 2))}
    assert set(record["role_epochs"]) == {f"{arm}/{generation}" for arm, generation in product(W3_DEFAULT_ARMS[3:],
                                                                                             (1, 2))}
    receipt = setup.setup_receipt(result, commit="a" * 40, tree="b" * 40, closure=sha(b"generated closure"))
    assert seal_inputs.read_step_receipt(receipt, "setup", commit="a" * 40, tree="b" * 40,
                                         closure=sha(b"generated closure")) == {
        "destinations_sha256": seal_inputs.destinations_sha256(DESTINATIONS)}


def _record(**changes: Any) -> bytes:
    return canon(json.loads(_result().setup_record()) | changes)


@pytest.mark.parametrize(("raw", "code"), [
    (_record(schema="generated"), "w2_setup:record"),
    (_record(destinations_sha256="generated"), "w2_setup:record"),
    (_record(source_projection_sha256=None), "w2_setup:record"),
    (json.dumps(json.loads(_record()), indent=1).encode(), "w2_setup:record"),
    (_record(extra=1), "w2_setup:record:unknown_fields"),
    (_record(measurements={name: 1 for name in setup.MEASUREMENTS[1:]}), "w2_setup:measurements:missing_fields"),
    (_record(measurements={name: 1 for name in (*setup.MEASUREMENTS, "native_gen1")}),
     "w2_setup:measurements:unknown_fields"),
    (_record(measurements=dict.fromkeys(setup.MEASUREMENTS, 0)), "w2_setup:measurement"),
    (_record(measurements=dict.fromkeys(setup.MEASUREMENTS, True)), "w2_setup:measurement"),
    (_record(measurements=dict.fromkeys(setup.MEASUREMENTS, 2**63)), "w2_setup:measurement"),
    (_record(measurements=dict.fromkeys(setup.MEASUREMENTS, 1.5)), "w2_setup:measurement"),
    (_record(role_epochs={f"{arm}/{generation}": sha(b"role") for arm, generation in product(
        W3_DEFAULT_ARMS[:3], (1, 2))}), "w2_setup:role_epochs:unknown_fields"),
    (_record(role_epochs=dict.fromkeys(setup.ROLE_KEYS, "generated")), "w2_setup:role_epochs"),
])
def test_a_malformed_setup_record_is_refused(raw: bytes, code: str) -> None:
    refused(code, lambda: setup.read_setup_record(raw))


def test_the_setup_cost_receipt_passes_the_acceptance_controls(closure: dict[str, str]) -> None:
    projection, bundle = _admission(closure)
    raw = setup.setup_cost_receipt(**_cost_inputs(closure))
    receipt = json.loads(raw)
    scope = {"binding_sha256": BINDING, "admission_sha256": bundle.authority.admission_sha256,
             "destinations_sha256": sha(canonical_bytes(tuple(projection.destinations))),
             "candidate_closure_digests": closure}
    assert {name: receipt[name] for name in scope} == scope
    assert receipt["destinations_sha256"] != seal_inputs.destinations_sha256(DESTINATIONS)
    assert receipt["candidate_closure_digests"].keys().isdisjoint({SOURCE_MEMBER, NATIVE_LAUNCH_PLAN_MEMBER})
    result = _result()
    assert receipt["measurements"] == dict(result.measurements) and receipt["role_epochs"] == dict(result.role_epochs)
    stale = canon({"schema": "cloe-w2-matched-stale-controls-v1", **scope, "routes": [
        {"arm": arm, "generation": generation, "outcome": "refused",
         "accepted_destination_sha256": DESTINATIONS[arm, generation],
         "stale_pin_sha256": sha(f"stale {arm}/{generation}".encode()),
         "role_epoch_sha256": result.role_epochs[f"{arm}/{generation}"], "outcome_sha256": sha(b"generated"),
         "expected_capability": "stale", "observed_capability": "stale"}
        for arm, generation in product(W3_DEFAULT_ARMS[3:], (1, 2))]})
    pins = MatchedAcceptancePins(BINDING, sha(b"grade"), sha(b"release"), sha(raw), sha(stale))
    assert _controls(raw, stale, pins, scope, DESTINATIONS) == (max(result.measurements.values()), 0, 0)


@pytest.mark.parametrize("admission", [None, "", "sha256:generated", sha(b"another admission")])
def test_the_setup_cost_receipt_is_refused_without_the_admission_digest(closure: dict[str, str],
                                                                      admission: object) -> None:
    refused("w2_setup_cost:admission", lambda: setup.setup_cost_receipt(
        **_cost_inputs(closure, admission_sha256=admission)))


def test_the_setup_cost_receipt_binds_the_binding_closure_and_declaration(closure: dict[str, str]) -> None:
    refused("w2_setup_cost:binding", lambda: setup.setup_cost_receipt(
        **_cost_inputs(closure, binding_sha256=sha(b"another binding"))))
    refused("w2_setup_cost:binding", lambda: setup.setup_cost_receipt(
        **_cost_inputs(closure, binding_sha256="generated")))
    for source, code in (({}, "w2_setup_cost:binding"),
                         ({"tools/generated.py": sha(b"generated")}, "w2_setup_cost:closure")):
        projection, bundle = _admission(closure | source, binding=None if not source else BINDING)
        refused(code, lambda bundle=bundle, projection=projection: setup.setup_cost_receipt(**_cost_inputs(
            closure, admission_sha256=bundle.authority.admission_sha256, declaration_raw=bundle.declaration,
            schedule_raw=projection.schedule, members=projection.members)))
    _, bundle = _admission(closure)
    declaration = json.loads(bundle.declaration)
    for raw in (json.dumps(declaration, indent=1).encode(), canonical_bytes(declaration | {"schema": "generated"}),
                canonical_bytes(declaration | {"candidate_closure_digests": {
                    name: value for name, value in declaration["candidate_closure_digests"].items()
                    if name != NATIVE_LAUNCH_PLAN_MEMBER}})):
        refused("w2_setup_cost:declaration", lambda raw=raw: setup.setup_cost_receipt(
            **_cost_inputs(closure, admission_sha256=sha(raw), declaration_raw=raw)))


def test_the_setup_cost_receipt_requires_every_member_to_name_its_setup_destination(closure: dict[str, str]) -> None:
    swapped = DESTINATIONS | {("postgres_native_fts:postgresql", 2): sha(b"another lexical store")}
    moved = _result(swapped)
    refused("w2_setup_cost:members", lambda: setup.setup_cost_receipt(**_cost_inputs(
        closure, reopened=moved, setup_record_raw=moved.setup_record(),
        destinations_raw=moved.destinations_document())))
    projection, _ = _admission(closure)
    renamed = (("requests/999.json", projection.members[0][1]), *projection.members[1:])
    refused("w2_setup_cost:members", lambda: setup.setup_cost_receipt(**_cost_inputs(closure, members=renamed)))
    refused("w2_setup_cost:members", lambda: setup.setup_cost_receipt(
        **_cost_inputs(closure, members=projection.members[:-1])))
    refused("w2_setup_cost:setup_record", lambda: setup.setup_cost_receipt(**_cost_inputs(
        closure, setup_record_raw=moved.setup_record())))
    refused("mixed_schedule:digest", lambda: setup.setup_cost_receipt(
        **_cost_inputs(closure, schedule_raw=projection.schedule + b" ")))
    refused("w2_setup_cost:schedule", lambda: setup.setup_cost_receipt(
        **_cost_inputs(closure, schedule_raw=b'{"entries": [1]}')))


def test_the_setup_cost_receipt_requires_the_reopened_setup_to_match_its_documents(closure: dict[str, str]) -> None:
    moved = _result(DESTINATIONS | {("postgres_native_fts:postgresql", 2): sha(b"another lexical store")})
    for reopened in (moved, _result(measurements={name: 7 for name in setup.MEASUREMENTS}),
                     _result(role_epochs={key: sha(b"another role") for key in setup.ROLE_KEYS})):
        refused("w2_setup_cost:reopened", lambda reopened=reopened: setup.setup_cost_receipt(
            **_cost_inputs(closure, reopened=reopened)))
    refused("w2_setup_cost:reopened", lambda: setup.setup_cost_receipt(
        **_cost_inputs(closure, reopened=_result().setup_record())))


def test_the_declared_aliases_are_checked_before_the_work_root_exists(tmp_path: Path,
                                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path.resolve()
    sources, receipt = _projected(root)
    documents = {(1, "core", "a.txt"): b"generated", (2, "feeds", "a.txt"): b"generated"}
    monkeypatch.setattr(setup, "read_projected_sources", lambda *_args, **_kwargs: documents)
    refused("w2_setup:declared_aliases", lambda: setup.build_setup(
        source_root=sources, projection_receipt_raw=receipt, expected_projection_sha256=sha(receipt),
        work_root=root / "work", postgres=_postgres()))
    assert not (root / "work").exists()


def _distinct(arm: str, generation: int) -> str:
    return sha(f"generated {arm}/{generation}".encode())


def _fake_open(monkeypatch: pytest.MonkeyPatch, *, pin_generation: int | None = None,
               destination: Callable[[str, int], str] = _distinct, projection_bytes: int = 5) -> setup.SetupResult:
    """Run ``_open`` over generated stand-ins for the stores, pins, projections, routes and native views."""

    class Route:
        def __init__(self, arm: str, pin: object, home: Path, **_kwargs: object) -> None:
            self.arm = arm

        def destination(self, generation: int) -> SimpleNamespace:
            return SimpleNamespace(sha256=destination(self.arm, generation))

    stand_ins: dict[str, object] = {
        "_layout": lambda _root, g: dict.fromkeys(("sqlite_graph", "postgres_graph", "postgres_lexical", "native"),
                                                  Path(f"/generated/{g}")),
        "load_state": lambda home, **_kwargs: SimpleNamespace(home_root=home, projection_inputs=lambda: None),
        "store_pin": lambda state, **_kwargs: SimpleNamespace(generation=pin_generation or int(state.home_root.name)),
        "load_graph_registry_config_home": lambda _home: None, "check_boundary": lambda *_args: None,
        "MixedStoreRoute": Route, "native_view": lambda *_args, **_kwargs: None,
        "NativeStore": lambda *_args: SimpleNamespace(destination=lambda g: destination("native_tools_baseline", g)),
        "build_captured_text_projection": lambda *_args: SimpleNamespace(
            aggregate_input_bytes_read=projection_bytes, to_dict=dict),
        "route_role": lambda route, g: f"{route.arm}/{g}",
        "role_epoch": lambda role, digest: sha(f"{role} {digest}".encode()),
    }
    for name, value in stand_ins.items():
        monkeypatch.setattr(setup, name, value)
    return setup._open(Path("/generated"), psql_command="psql", create_views=False,
                       source_projection_sha256=sha(b"generated projection"), lexical={1: 3, 2: 4})


def test_every_pin_reports_its_generation_and_the_twelve_destinations_are_distinct(
        monkeypatch: pytest.MonkeyPatch) -> None:
    result = _fake_open(monkeypatch)
    assert set(result.destinations) == set(DESTINATIONS) and len(set(result.destinations.values())) == 12
    assert set(result.role_epochs) == set(setup.ROLE_KEYS)
    assert result.measurements == {name: {1: 3, 2: 4}[int(name[-1])] if name.startswith("postgres_lexical") else 5
                                   for name in setup.MEASUREMENTS}
    refused("w2_setup:generation", lambda: _fake_open(monkeypatch, pin_generation=2))
    refused("w2_setup:destination_census", lambda: _fake_open(monkeypatch, destination=lambda arm, g: sha(b"one")))
    refused("w2_setup:destination_census", lambda: _fake_open(
        monkeypatch, destination=lambda arm, g: _distinct(arm, 1)))
    refused("w2_setup:measurement", lambda: _fake_open(monkeypatch, projection_bytes=0))


def test_the_setup_entry_is_registered_and_reaches_the_store_roles_without_test_support() -> None:
    assert "retrieval_evaluation_w2_setup" in w2_closure.W2_ENTRIES
    files = w2_closure.entry_closure(seal_inputs.REPO)
    assert {"tools/retrieval_evaluation_w2_setup.py", "tools/retrieval_evaluation_w2_store_roles.py",
            "tools/w5_study_publication_reader_core.py", "tools/retrieval_evaluation_mixed_homes.py"} <= set(files)
    assert not any(name.startswith("src/test/") for name in files)
