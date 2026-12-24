"""Prove the W2-BUILD-8 stale-control receipt and its refusals without a database.

The setup-cost receipt is built over a generated catalog's projected admission whose candidate closure is the live
matched closure, exactly as the W2-BUILD-6 unit test does, and the stale-control receipt must pass the matched
acceptance controls. Live role epochs, store roles, the mirror and adapters are generated stand-ins here; the live
stores, the real product fences and a generated silent acceptance are covered by ``w2_stale_controls.int.test.py``.
Every input is generated.
"""

from __future__ import annotations

from dataclasses import replace
from itertools import product
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index.retrieval.query_contracts import (
    CapabilityState, QueryMode, QueryScope, refused_envelope, stale_envelope, unavailable_envelope,
)
from common_lore_index_test_support.retrieval_evaluation_generated_grade import generated_positive_catalog
from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha
from retrieval_evaluation_matched_acceptance import MatchedAcceptancePins, _controls
from retrieval_evaluation_matched_binding import SOURCE_MEMBER
from retrieval_evaluation_mixed_request_projection import bind_mixed_admission, project_mixed_requests
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_closure as w2_closure
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_setup as setup
import retrieval_evaluation_w2_stale_controls as stale
from retrieval_supplement_primitives import canonical_bytes

CASES = tuple((f"generated-{index:02d}", 1 + index % 2) for index in range(12))
DESTINATIONS = {(arm, generation): sha(f"setup {arm}/{generation}".encode())
                for arm, generation in product(W3_DEFAULT_ARMS, (1, 2))}
BINDING = sha(b"generated binding")
ATTEMPT = "generated-w2-stale-controls"
PROJECTION = b"generated projection receipt"
EPOCHS = {key: sha(f"role {key}".encode()) for key in setup.ROLE_KEYS}
CONTROL_DATABASES = {key: f"generated_control_{key}" for key in setup.DATABASE_KEYS}


def _result(root: Path = Path("/generated-setup"), **changes: Any) -> setup.SetupResult:
    measurements = {name: 100 + index for index, name in enumerate(setup.MEASUREMENTS)}
    routes: dict[tuple[str, int], Any] = {(arm, generation): SimpleNamespace(arm=arm, home=root / str(generation) / arm.partition(":")[2])
              for arm, generation in stale.ROUTE_KEYS}
    result = setup.SetupResult(sha(PROJECTION), DESTINATIONS, measurements, EPOCHS, routes, {})
    return replace(result, **changes)


@pytest.fixture(autouse=True)
def live(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Generated live role epochs and store roles; a test changes the mapping to move the live setup."""
    epochs = dict(EPOCHS)
    monkeypatch.setattr(stale, "live_role_epoch", lambda route, generation: epochs[f"{route.arm}/{generation}"])
    monkeypatch.setattr(stale, "route_role", lambda route, generation: SimpleNamespace(
        database=None if route.arm.endswith(":sqlite") else f"generated_setup_{route.arm[:8]}_{generation}"))
    return epochs


@pytest.fixture(scope="module")
def closure() -> dict[str, str]:
    return seal_inputs.closure_digests(seal_inputs.REPO)


def _cost_inputs(closure: dict[str, str], result: setup.SetupResult | None = None, **changes: Any) -> dict[str, Any]:
    catalog = generated_positive_catalog(CASES)
    projection = project_mixed_requests(catalog, expected_catalog_sha256=sha(catalog), expected_cases=CASES,
                                        attempt_id=ATTEMPT, destination_digests=DESTINATIONS)
    bundle = bind_mixed_admission(
        attempt_id=ATTEMPT, projection=projection, expected_schedule_sha256=sha(projection.schedule),
        expected_cases=CASES, command_digests={ordinal: sha(f"command {ordinal}".encode()) for ordinal in range(36)},
        candidate_source_digests=dict(closure) | {SOURCE_MEMBER: BINDING})
    result = result or _result()
    return {"reopened": result, "setup_record_raw": result.setup_record(),
            "destinations_raw": result.destinations_document(), "binding_sha256": BINDING,
            "admission_sha256": bundle.authority.admission_sha256, "declaration_raw": bundle.declaration,
            "schedule_raw": projection.schedule, "members": projection.members} | changes


@pytest.fixture(scope="module")
def cost_raw(closure: dict[str, str]) -> bytes:
    return setup.setup_cost_receipt(**_cost_inputs(closure))


def _observations(changes: dict[tuple[str, int], dict[str, Any]] | None = None) -> list[stale.StaleObservation]:
    rows = [stale.StaleObservation(arm, generation, sha(f"stale {arm}/{generation}".encode()), "refused", "stale",
                                   sha(f"outcome {arm}/{generation}".encode())) for arm, generation in stale.ROUTE_KEYS]
    return [replace(row, **(changes or {}).get((row.arm, row.generation), {})) for row in rows]


def _document(cost_raw: bytes, observations: list[stale.StaleObservation] | None = None, **changes: Any) -> bytes:
    return stale.stale_controls_document(setup_cost_raw=cost_raw, reopened=changes.pop("reopened", _result()),
                                         observations=_observations() if observations is None else observations)


def test_the_receipt_passes_the_acceptance_controls_with_the_setup_cost_scope(cost_raw: bytes) -> None:
    raw = _document(cost_raw)
    receipt, cost = json.loads(raw), json.loads(cost_raw)
    assert set(receipt) == {"schema", *stale.SCOPE, "routes"} and receipt["schema"] == stale.STALE_SCHEMA
    assert {name: receipt[name] for name in stale.SCOPE} == {name: cost[name] for name in stale.SCOPE}
    assert raw == canonical_bytes(receipt, ascii_only=True)
    assert [[row["arm"], row["generation"]] for row in receipt["routes"]] == [list(key) for key in stale.ROUTE_KEYS]
    assert all(row["role_epoch_sha256"] == EPOCHS[f"{row['arm']}/{row['generation']}"]
               and row["accepted_destination_sha256"] == DESTINATIONS[row["arm"], row["generation"]]
               for row in receipt["routes"])
    assert b'"/' not in raw and b"generated-setup" not in raw
    scope = {name: cost[name] for name in stale.SCOPE}
    pins = MatchedAcceptancePins(BINDING, sha(b"grade"), sha(b"release"), sha(cost_raw), sha(raw))
    maximum = max(cost["measurements"].values())
    assert _controls(cost_raw, raw, pins, scope, DESTINATIONS) == (maximum, 0, 0)
    silent = _document(cost_raw, _observations({
        ("captured_projection_reference:sqlite", 1): {"outcome": "silent_acceptance", "observed_capability": "available"},
        ("postgres_native_fts:postgresql", 2): {"outcome": "unmeasured", "observed_capability": None}}))
    pins = replace(pins, stale=sha(silent))
    assert _controls(cost_raw, silent, pins, scope, DESTINATIONS) == (maximum, 1, 1)


def test_reused_stale_pins_are_refused(cost_raw: bytes) -> None:
    key = ("captured_projection_reference:sqlite", 1)
    other = _observations()[1].stale_pin_sha256
    for pin in (other, DESTINATIONS[key], DESTINATIONS["native_tools_baseline", 2], "generated"):
        refused("w2_stale:stale_pin_reused", lambda pin=pin: _document(cost_raw, _observations({key: {
            "stale_pin_sha256": pin}})))


def test_a_role_epoch_that_differs_from_the_setup_is_refused(cost_raw: bytes, live: dict[str, str],
                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    live["postgres_native_fts:postgresql/2"] = sha(b"another role epoch")
    refused("w2_stale:role_epoch", lambda: _document(cost_raw))
    live.update(EPOCHS)

    def moved(route: object, generation: int) -> str:
        raise ValueError("mixed_store_destination:generation")

    monkeypatch.setattr(stale, "live_role_epoch", moved)
    refused("w2_stale:role_epoch", lambda: _document(cost_raw))
    monkeypatch.setattr(stale, "live_role_epoch", lambda route, generation: EPOCHS[f"{route.arm}/{generation}"])
    routes = dict(_result().store_routes)
    routes.pop(("captured_projection_reference:postgresql", 1))
    refused("w2_stale:role_epoch", lambda: _document(cost_raw, reopened=_result(store_routes=routes)))


def test_the_census_and_outcome_mapping_are_exact(cost_raw: bytes) -> None:
    rows = _observations()
    for broken in (rows[:-1], [*rows, rows[0]], [*rows[:-1], rows[0]], [*rows[:-1], json.loads("{}")]):
        refused("w2_stale:census", lambda broken=broken: _document(cost_raw, broken))
    key = ("captured_projection_reference:postgresql", 2)
    for change in ({"observed_capability": "available"}, {"outcome": "silent_acceptance"},
                   {"outcome": "unmeasured"}, {"outcome": "generated", "observed_capability": None},
                   {"outcome_sha256": "generated"}):
        refused("w2_stale:outcome", lambda change=change: _document(cost_raw, _observations({key: change})))


def test_the_setup_cost_receipt_is_read_exactly(cost_raw: bytes) -> None:
    cost = json.loads(cost_raw)
    for raw, code in ((json.dumps(cost, indent=1).encode(), "w2_stale:setup_cost"),
                      (canon(cost | {"schema": stale.STALE_SCHEMA}), "w2_stale:setup_cost"),
                      (canon(cost | {"routes": []}), "w2_stale:setup_cost:unknown_fields"),
                      (canon({name: value for name, value in cost.items() if name != "admission_sha256"}),
                       "w2_stale:setup_cost:missing_fields")):
        refused(code, lambda raw=raw: _document(raw))


def _scope() -> QueryScope:
    return QueryScope(graph_id="generated", backend="captured_reference")


def test_the_outcome_is_keyed_on_the_envelope_capability_state() -> None:
    mode = QueryMode.LITERAL_CAPTURED_TEXT
    assert stale.classify(stale_envelope(requested_mode=mode, scope=_scope(), detail="generated")) == ("refused", "stale")
    for state in (CapabilityState.AVAILABLE, CapabilityState.PARTIAL):
        accepted: Any = SimpleNamespace(capability_state=state)
        assert stale.classify(accepted) == ("silent_acceptance", "available")
    unmeasured: tuple[Any, ...] = (unavailable_envelope(requested_mode=mode, scope=_scope()),
                                   refused_envelope(requested_mode=mode, scope=_scope(), refusal_code="generated"),
                                   SimpleNamespace(capability_state=CapabilityState.FAILED), None)
    for envelope in unmeasured:
        assert stale.classify(envelope) == ("unmeasured", None)
    first = stale.outcome_sha256("generated", 1, sha(b"pin"), "unavailable", {"error": "ValueError"})
    assert first == stale.outcome_sha256("generated", 1, sha(b"pin"), "unavailable", {"error": "ValueError"})
    assert first != stale.outcome_sha256("generated", 2, sha(b"pin"), "unavailable", {"error": "ValueError"})


def test_the_probe_request_is_generated_and_bound_to_the_stale_destination() -> None:
    for arm, generation in stale.ROUTE_KEYS:
        request = stale.probe_request(arm, generation, "core", sha(b"stale destination"))
        assert (request.arm, request.generation, request.selected_bindings) == (arm, generation, ("core",))
        assert request.destination_sha256 == sha(b"stale destination")
        assert request.intended_match_surface == "captured_text" and request.requested_mode == "literal_captured_text"
        assert dict(request.permitted_query_plan) == {"query": stale.PROBE_QUERY, "limit": 10}


def test_an_adapter_value_error_is_unmeasured_and_other_errors_propagate(monkeypatch: pytest.MonkeyPatch) -> None:
    route: Any = SimpleNamespace(arm="captured_projection_reference:sqlite", projection=object(),
                                 home=Path("/generated"))
    destination: Any = SimpleNamespace(sha256=sha(b"stale"), accepted_reference=None)
    request: Any = SimpleNamespace(generation=1)
    no_reference: Any = None

    def raising(error: Exception) -> Any:
        def adapter(*_args: object, **_kwargs: object) -> object:
            raise error
        return adapter

    monkeypatch.setattr(stale, "execute_projection_reference_task", raising(ValueError("generated")))
    envelope, digest = stale._probe(route, destination, request, no_reference)
    assert envelope is None and digest == stale.outcome_sha256(
        route.arm, 1, sha(b"stale"), None, {"error": "ValueError"})
    monkeypatch.setattr(stale, "execute_projection_reference_task", raising(RuntimeError("generated")))
    with pytest.raises(RuntimeError):
        stale._probe(route, destination, request, no_reference)
    bare: Any = SimpleNamespace(**(vars(route) | {"projection": None}))
    refused("w2_stale:projection_route",
            lambda: stale._probe(bare, destination, request, no_reference))


class _Built(Exception):
    """Raised by the stand-in ``build_setup``: every pre-check passed."""


def _run(closure: dict[str, str], *, sources: Path, control: Path, result: setup.SetupResult | None = None,
         **changes: Any) -> bytes:
    inputs = _cost_inputs(closure, result) | {
        "source_root": sources, "projection_receipt_raw": PROJECTION, "control_root": control,
        "control_postgres": setup.SetupPostgres("127.0.0.1", 55433, "generated_user", CONTROL_DATABASES)}
    return stale.run_stale_controls(**(inputs | changes))


def test_every_precheck_refuses_before_the_control_stores_exist(tmp_path: Path, closure: dict[str, str],
                                                                live: dict[str, str],
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path.resolve()
    sources, control, work = root / "sources", root / "control", root / "setup"
    sources.mkdir()
    result = _result(work)

    def build(**_kwargs: object) -> object:
        raise _Built

    monkeypatch.setattr(setup, "build_setup", build)
    with pytest.raises(_Built):
        _run(closure, sources=sources, control=control, result=result)
    refused("w2_setup_cost:admission", lambda: _run(closure, sources=sources, control=control, result=result,
                                                    admission_sha256=None))
    refused("w2_stale:projection", lambda: _run(closure, sources=sources, control=control, result=result,
                                                projection_receipt_raw=b"another projection receipt"))
    for inside in (work, work / "control", root, sources / "control", Path("control")):
        refused("w2_stale:control_root", lambda inside=inside: _run(closure, sources=sources, control=inside,
                                                                    result=result))
    shared = CONTROL_DATABASES | {"lexical_gen2": "generated_setup_postgres_2"}
    refused("w2_stale:databases", lambda: _run(closure, sources=sources, control=control, result=result,
                                               control_postgres=setup.SetupPostgres(
                                                   "127.0.0.1", 55433, "generated_user", shared)))
    live["captured_projection_reference:sqlite/1"] = sha(b"another role epoch")
    refused("w2_stale:role_epoch", lambda: _run(closure, sources=sources, control=control, result=result))
    assert not control.exists() and sorted(path.name for path in root.iterdir()) == ["sources"]


def _role(route: Any, generation: int) -> SimpleNamespace:
    store, _, backend = route.arm.partition(":")
    return SimpleNamespace(arm=route.arm, generation=generation, store=store, backend=backend,
                           admitted_bindings=getattr(route, "admitted", ("core", "companion")), denied_bindings=(),
                           database=None if backend == "sqlite" else f"generated_{route.home.parent.parent.name}")


def _pin(arm: str, generation: int, **changes: str) -> SimpleNamespace:
    return SimpleNamespace(**{"policy_digest": sha(f"policy {arm}/{generation}".encode()),
                              "snapshot_vector": f"generated vector {arm}/{generation}"} | changes)


class _Mirror:
    """Generated stand-ins for the mirror store routes ``build_setup`` would return under the control root."""

    def __init__(self, root: Path) -> None:
        self.advanced = True
        self.live_generation: object = 2
        self.probed: list[tuple[str, int]] = []
        self.routes = {key: SimpleNamespace(arm=key[0], home=root / str(key[1]) / key[0].partition(":")[2],
                                            pin=_pin(*key), destination=self._destination(key))
                       for key in stale.ROUTE_KEYS}
        self.destinations = {key: sha(f"stale {key[0]}/{key[1]}".encode()) for key in stale.ROUTE_KEYS}

    def _destination(self, key: tuple[str, int]) -> Any:
        def destination(generation: int) -> SimpleNamespace:
            reference = SimpleNamespace(matches_current=lambda live: not self.advanced, accepted_generation=1)
            return SimpleNamespace(sha256=self.destinations[key], accepted_reference=reference)
        return destination

    def result(self) -> SimpleNamespace:
        return SimpleNamespace(store_routes=self.routes, destinations=self.destinations)


@pytest.fixture
def mirrored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[_Mirror, dict[str, Any]]:
    """A generated live setup whose routes carry pins, a stand-in mirror, and stand-in advancement and adapters."""
    root = tmp_path.resolve()
    sources, control, work = root / "sources", root / "control", root / "setup"
    sources.mkdir()
    routes = {key: SimpleNamespace(arm=key[0], home=work / str(key[1]) / key[0].partition(":")[2], pin=_pin(*key))
              for key in stale.ROUTE_KEYS}
    mirror = _Mirror(control)
    monkeypatch.setattr(stale, "route_role", _role)
    monkeypatch.setattr(setup, "build_setup", lambda **_kwargs: mirror.result())
    monkeypatch.setattr(stale, "_advance", lambda *_args: None)
    monkeypatch.setattr(stale, "_live_reference",
                        lambda route: SimpleNamespace(accepted_generation=mirror.live_generation))

    def probe(route: Any, pin: Any, request: Any, live: object) -> tuple[object, str]:
        mirror.probed.append((route.arm, request.generation))
        envelope = stale_envelope(requested_mode=QueryMode.LITERAL_CAPTURED_TEXT, scope=_scope(), detail="generated")
        return envelope, stale.outcome_sha256(route.arm, request.generation, pin.sha256, "unavailable", {})

    monkeypatch.setattr(stale, "_probe", probe)
    return mirror, {"sources": sources, "control": control, "result": _result(work, store_routes=routes)}


def test_the_controls_run_on_the_mirror_and_emit_the_receipt(closure: dict[str, str],
                                                             mirrored: tuple[_Mirror, dict[str, Any]]) -> None:
    mirror, run = mirrored
    receipt = json.loads(_run(closure, **run))
    assert receipt["schema"] == stale.STALE_SCHEMA
    assert mirror.probed == [(arm, generation) for generation in (1, 2) for arm in stale.ROLE_ROUTES]
    assert [row["stale_pin_sha256"] for row in receipt["routes"]] == [mirror.destinations[key]
                                                                      for key in stale.ROUTE_KEYS]
    assert {row["outcome"] for row in receipt["routes"]} == {"refused"}


def test_a_publication_that_did_not_advance_is_refused(closure: dict[str, str],
                                                       mirrored: tuple[_Mirror, dict[str, Any]]) -> None:
    mirror, run = mirrored
    mirror.advanced = False
    refused("w2_stale:not_advanced", lambda: _run(closure, **run))
    assert mirror.probed == []


@pytest.mark.parametrize("generation", [1, 0, True, "2", None])
def test_a_mirror_generation_not_beyond_the_pin_is_refused(closure: dict[str, str],
                                                           mirrored: tuple[_Mirror, dict[str, Any]],
                                                           generation: object) -> None:
    mirror, run = mirrored
    mirror.live_generation = generation
    refused("w2_stale:generation_not_advanced", lambda: _run(closure, **run))
    assert mirror.probed == []


def test_a_mirror_role_that_differs_from_the_live_role_is_refused(closure: dict[str, str],
                                                                  mirrored: tuple[_Mirror, dict[str, Any]]) -> None:
    mirror, run = mirrored
    key = ("postgres_native_fts:postgresql", 2)
    original = mirror.routes[key]
    for change in ({"admitted": ("core",)}, {"pin": _pin(*key, policy_digest=sha(b"another policy"))},
                   {"pin": _pin(*key, snapshot_vector="another vector")}):
        mirror.routes[key] = SimpleNamespace(**(vars(original) | change))
        refused("w2_stale:control_role", lambda: _run(closure, **run))
    mirror.routes[key] = SimpleNamespace(**(vars(original) | {"destination": lambda generation: SimpleNamespace(
        sha256=sha(b"not the mirror destination"), accepted_reference=None)}))
    refused("w2_stale:control_role", lambda: _run(closure, **run))
    assert mirror.probed == []


def test_the_stale_controls_entry_is_registered_and_reaches_no_test_support() -> None:
    assert "retrieval_evaluation_w2_stale_controls" in w2_closure.W2_ENTRIES
    files = w2_closure.entry_closure(seal_inputs.REPO)
    assert {"tools/retrieval_evaluation_w2_stale_controls.py", "tools/retrieval_evaluation_w2_setup.py",
            "tools/retrieval_evaluation_reference.py", "tools/retrieval_evaluation_fts.py"} <= set(files)
    assert not any(name.startswith("src/test/") for name in files)
