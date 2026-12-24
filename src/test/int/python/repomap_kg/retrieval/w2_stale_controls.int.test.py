"""W2-BUILD-8 stale controls on generated projected sources in one disposable PostgreSQL service.

Setup builds the 12 live destinations in four setup databases, a generated admission is projected over them, and
the stale controls build their own mirror stores in four further databases, advance them and probe the product
fences with the stale pins. One generated silent acceptance is injected by handing the sqlite generation-1
captured projection its own reference as the current one; it must be recorded as ``silent_acceptance``. The other
five routes must be refused by the real product fences. The receipt must pass the matched acceptance controls, and
the live setup must be unchanged. A mirror whose recorded generation did not move past its stale pin's is refused
(prompter ruling (b), W2-BUILD-12). Nothing here is custody data.
"""

from __future__ import annotations

from dataclasses import replace
from itertools import product
import json
from pathlib import Path
from typing import Any

import pytest

from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.retrieval_evaluation_generated_grade import generated_positive_catalog
from common_lore_index_test_support.w2_council_intake_world import refused, sha, words
from common_lore_index_test_support.w2_selection_world import candidate_rows, inventory_bytes, selection_bytes, source
from retrieval_evaluation_matched_acceptance import MatchedAcceptancePins, _controls
from retrieval_evaluation_matched_binding import SOURCE_MEMBER
from retrieval_evaluation_mixed_request_projection import bind_mixed_admission, project_mixed_requests
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_setup as setup
import retrieval_evaluation_w2_stale_controls as stale
from retrieval_evaluation_w2_store_roles import live_role_epoch

CASES = tuple((f"generated-{index:02d}", 1 + index % 2) for index in range(12))
BINDING = sha(b"generated binding")
ATTEMPT = "generated-w2-stale-controls"
SILENT = ("captured_projection_reference:sqlite", 1)


def _projected(root: Path) -> tuple[Path, bytes]:
    rows = candidate_rows()
    for index, row in enumerate(rows):
        row["source_records"].append(source("mailbox", f"fixture/c{index:02d}/mailbox.txt", 1, "distractor",
                                            words(f"cm{index}")))
    inventory = inventory_bytes(rows)
    chosen = selection_bytes(rows, inventory)
    target = root / "sources"
    return target, selection.project(inventory, chosen, expected_selection=sha(chosen), target=target)


def _admission(result: setup.SetupResult) -> dict[str, Any]:
    closure = seal_inputs.closure_digests(seal_inputs.REPO)
    catalog = generated_positive_catalog(CASES)
    projection = project_mixed_requests(catalog, expected_catalog_sha256=sha(catalog), expected_cases=CASES,
                                        attempt_id=ATTEMPT, destination_digests=dict(result.destinations))
    bundle = bind_mixed_admission(
        attempt_id=ATTEMPT, projection=projection, expected_schedule_sha256=sha(projection.schedule),
        expected_cases=CASES, command_digests={ordinal: sha(f"command {ordinal}".encode()) for ordinal in range(36)},
        candidate_source_digests=closure | {SOURCE_MEMBER: BINDING})
    return {"setup_record_raw": result.setup_record(), "destinations_raw": result.destinations_document(),
            "binding_sha256": BINDING, "admission_sha256": bundle.authority.admission_sha256,
            "declaration_raw": bundle.declaration, "schedule_raw": projection.schedule, "members": projection.members}


def test_stale_controls_refuse_on_owned_stores_and_record_a_generated_silent_acceptance(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path.resolve()
    sources, receipt = _projected(root)
    original = stale.execute_projection_reference_task

    def silent(request: Any, projection: Any, *, current_accepted: Any) -> Any:
        if (request.arm, request.generation) == SILENT:
            current_accepted = projection.accepted_reference
        return original(request, projection, current_accepted=current_accepted)

    monkeypatch.setattr(stale, "execute_projection_reference_task", silent)
    with temporary_postgres() as service:
        names = {(role, key): f"w2_stale_{role}_{key}" for role, key in product(("setup", "control", "advance"),
                                                                                 setup.DATABASE_KEYS)}
        for name in names.values():
            service.create_database(name)
        try:
            def endpoint(role: str) -> setup.SetupPostgres:
                return setup.SetupPostgres(service.host, service.port, service.user,
                                           {key: names[role, key] for key in setup.DATABASE_KEYS},
                                           password=service.password, psql_command=service.psql_command)

            work = root / "work"
            built = setup.build_setup(source_root=sources, projection_receipt_raw=receipt,
                                      expected_projection_sha256=sha(receipt), work_root=work,
                                      postgres=endpoint("setup"))
            result = setup.open_setup(work_root=work, psql_command=service.psql_command,
                                      destinations_raw=built.destinations_document(),
                                      setup_record_raw=built.setup_record())
            inputs = _admission(result) | {"reopened": result, "source_root": sources,
                                           "projection_receipt_raw": receipt, "control_postgres": endpoint("control")}
            raw = stale.run_stale_controls(**inputs, control_root=root / "control")

            document = json.loads(raw)
            outcomes = {(row["arm"], row["generation"]): (row["outcome"], row["observed_capability"])
                        for row in document["routes"]}
            assert outcomes == {key: ("silent_acceptance", "available") if key == SILENT else ("refused", "stale")
                                for key in stale.ROUTE_KEYS}
            cost_raw = setup.setup_cost_receipt(**{name: value for name, value in inputs.items() if name in (
                "reopened", "setup_record_raw", "destinations_raw", "binding_sha256", "admission_sha256",
                "declaration_raw", "schedule_raw", "members")})
            cost = json.loads(cost_raw)
            scope = {name: cost[name] for name in stale.SCOPE}
            assert {name: document[name] for name in stale.SCOPE} == scope
            pins = MatchedAcceptancePins(BINDING, sha(b"grade"), sha(b"release"), sha(cost_raw), sha(raw))
            assert _controls(cost_raw, raw, pins, scope, result.destinations) == (
                max(cost["measurements"].values()), 1, 0)
            assert str(root).encode() not in raw and b'"/' not in raw
            for arm, generation in stale.ROUTE_KEYS:
                route = result.store_routes[arm, generation]
                assert live_role_epoch(route, generation) == result.role_epochs[f"{arm}/{generation}"]
                assert (root / "control" / str(generation) / "source" / "core" / stale.MARKER_NAME).is_file()

            refused("w2_setup:work_root", lambda: stale.run_stale_controls(**inputs, control_root=root / "control"))
            observations = [stale.StaleObservation(row["arm"], row["generation"], row["stale_pin_sha256"],
                                                   row["outcome"], row["observed_capability"], row["outcome_sha256"])
                            for row in document["routes"]]
            assert stale.stale_controls_document(setup_cost_raw=cost_raw, reopened=result,
                                                 observations=observations) == raw
            for pin in (observations[1].stale_pin_sha256, result.destinations[SILENT]):
                reused = [replace(observations[0], stale_pin_sha256=pin), *observations[1:]]
                refused("w2_stale:stale_pin_reused", lambda reused=reused: stale.stale_controls_document(
                    setup_cost_raw=cost_raw, reopened=result, observations=reused))
            moved = replace(result, role_epochs=dict(result.role_epochs) | {
                "postgres_native_fts:postgresql/1": sha(b"another role epoch")})
            refused("w2_stale:role_epoch", lambda: stale.run_stale_controls(**(inputs | {
                "reopened": moved, "setup_record_raw": moved.setup_record(),
                "destinations_raw": moved.destinations_document()}), control_root=root / "control-2"))
            assert not (root / "control-2").exists()

            live_reference = stale._live_reference
            monkeypatch.setattr(stale, "_live_reference",
                                lambda route: replace(live_reference(route), accepted_generation=0))
            refused("w2_stale:generation_not_advanced", lambda: stale.run_stale_controls(
                **(inputs | {"control_postgres": endpoint("advance")}), control_root=root / "control-3"))
        finally:
            for name in names.values():
                service.psql_scalar(f'DROP DATABASE IF EXISTS "{name}";')
