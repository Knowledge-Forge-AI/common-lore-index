"""W2-BUILD-6 setup on generated projected sources in one disposable PostgreSQL service.

The projected tree comes from the W2-BUILD-3 projection over the generated selection world, with a generation-1
``mailbox`` record added to every candidate. ``feeds`` has files only at generation 2, so generation-1 stores do not
declare it and the generation-2 stores' first publication takes its generation-2 files. Setup builds the 12
destinations in six stores (three per generation) and four disposable databases, and the test checks them against
the live routes, the generation of every pin, the six measurements, the six role epochs and a reopen in the same
process. Nothing here is custody data.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.w2_council_intake_world import canon, refused, sha
from common_lore_index_test_support.w2_council_intake_world import words
from common_lore_index_test_support.w2_selection_world import candidate_rows, inventory_bytes, selection_bytes, source
from retrieval_evaluation_mixed_policy import MIXED_V1_BINDING_IDS
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
import retrieval_evaluation_w2_seal_inputs as seal_inputs
import retrieval_evaluation_w2_selection as selection
import retrieval_evaluation_w2_setup as setup
from retrieval_evaluation_w2_store_roles import ROLE_ROUTES, live_role_epoch, route_role
from retrieval_supplement_primitives import strict_json


def _projected(root: Path) -> tuple[Path, bytes]:
    rows = candidate_rows()
    for index, row in enumerate(rows):
        row["source_records"].append(source("mailbox", f"fixture/c{index:02d}/mailbox.txt", 1, "distractor",
                                            words(f"cm{index}")))
    inventory = inventory_bytes(rows)
    chosen = selection_bytes(rows, inventory)
    target = root / "sources"
    return target, selection.project(inventory, chosen, expected_selection=sha(chosen), target=target)


def test_setup_builds_twelve_live_destinations_and_reopens_them(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    sources, receipt = _projected(root)
    with temporary_postgres() as service:
        names = {key: f"w2_setup_{key}" for key in setup.DATABASE_KEYS}
        for name in names.values():
            service.create_database(name)
        try:
            postgres = setup.SetupPostgres(service.host, service.port, service.user, names,
                                           password=service.password, psql_command=service.psql_command)
            work = root / "work"
            result = setup.build_setup(source_root=sources, projection_receipt_raw=receipt,
                                       expected_projection_sha256=sha(receipt), work_root=work, postgres=postgres)

            assert set(result.destinations) == {(arm, generation) for arm in W3_DEFAULT_ARMS for generation in (1, 2)}
            assert len(set(result.destinations.values())) == 12
            for (arm, generation), route in result.store_routes.items():
                assert route.pin.generation == generation
                assert route.destination(generation).sha256 == result.destinations[arm, generation]
            for generation, native in result.native_stores.items():
                assert native.pin.generation == generation
                assert native.destination(generation) == result.destinations["native_tools_baseline", generation]
                assert set(native.view.excluded_bindings) == {
                    MIXED_V1_BINDING_IDS[alias] for alias in (("mailbox",) if generation == 1 else ("feeds", "mailbox"))}
                assert not any(path.startswith("mailbox/") for path in native.view.selected_relative_paths)
                assert any(path.startswith("feeds/.extracted-metadata/")
                           for path in native.view.selected_relative_paths) == (generation == 2)
            overlay = (work / "1/native/core/fixture/c00/core.txt", work / "2/native/core/fixture/c00/core.txt")
            assert overlay[0].read_bytes() != overlay[1].read_bytes()
            assert overlay[1].read_bytes() == (sources / "2/core/fixture/c00/core.txt").read_bytes()

            assert set(result.measurements) == set(setup.MEASUREMENTS)
            assert all(type(value) is int and value >= 1 for value in result.measurements.values())
            assert set(result.role_epochs) == {f"{arm}/{generation}" for arm in W3_DEFAULT_ARMS[3:] for generation in (1, 2)}
            for arm, generation in ((arm, generation) for arm in ROLE_ROUTES for generation in (1, 2)):
                route = result.store_routes[arm, generation]
                assert live_role_epoch(route, generation) == result.role_epochs[f"{arm}/{generation}"]
                role = route_role(route, generation)
                assert role.denied_bindings == ("mailbox",) and "password" not in str(role.to_dict())
                assert role.admitted_bindings == (
                    ("companion", "core") if arm.startswith("postgres_native_fts") or generation == 1
                    else ("companion", "core", "feeds"))
                assert (role.login is None) == (arm.endswith(":sqlite"))
            assert route_role(result.store_routes["postgres_native_fts:postgresql", 1], 1).database == names["lexical_gen1"]

            destinations_raw, record_raw = result.destinations_document(), result.setup_record()
            assert seal_inputs.read_destinations(destinations_raw) == dict(result.destinations)
            record = setup.read_setup_record(record_raw)
            assert record["destinations_sha256"] == seal_inputs.destinations_sha256(result.destinations)
            assert record["source_projection_sha256"] == sha(receipt)
            receipt_raw = setup.setup_receipt(result, commit="a" * 40, tree="b" * 40, closure=sha(b"generated"))
            assert seal_inputs.read_step_receipt(receipt_raw, "setup", commit="a" * 40, tree="b" * 40,
                                                 closure=sha(b"generated")) == {
                "destinations_sha256": seal_inputs.destinations_sha256(result.destinations)}

            reopened = setup.open_setup(work_root=work, psql_command=service.psql_command,
                                        destinations_raw=destinations_raw, setup_record_raw=record_raw)
            assert dict(reopened.destinations) == dict(result.destinations)
            assert dict(reopened.role_epochs) == dict(result.role_epochs)
            assert reopened.setup_record() == record_raw
            changed = strict_json(record_raw)
            changed["role_epochs"]["postgres_native_fts:postgresql/1"] = sha(b"another epoch")
            refused("w2_setup:reopen_record", lambda: setup.open_setup(
                work_root=work, psql_command=service.psql_command, destinations_raw=destinations_raw,
                setup_record_raw=canon(changed)))
            other = dict(result.destinations) | {("native_tools_baseline", 1): sha(b"another view")}
            moved = replace(result, destinations=other)
            refused("w2_setup:reopen_destinations", lambda: setup.open_setup(
                work_root=work, psql_command=service.psql_command, destinations_raw=moved.destinations_document(),
                setup_record_raw=moved.setup_record()))
            with pytest.raises(ValueError):
                setup.build_setup(source_root=sources, projection_receipt_raw=receipt,
                                  expected_projection_sha256=sha(receipt), work_root=work, postgres=postgres)
        finally:
            for name in names.values():
                service.psql_scalar(f'DROP DATABASE IF EXISTS "{name}";')
