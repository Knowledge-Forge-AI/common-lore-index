"""Projected mixed-v1 slots reach real adapters with generated public data."""

from dataclasses import asdict, replace
from itertools import product
from pathlib import Path
import subprocess
import sys

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_service import build_graph_lexical_generation
from common_lore_index.retrieval.projection_build import build_captured_text_projection
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.retrieval_evaluation_canaries import assert_canary_free
from common_lore_index_test_support.retrieval_evaluation_fixture import (
    MIXED_V1_GRAPH_ID, binding_id_for_alias, write_mixed_v1_postgres_home, write_mixed_v1_sqlite_home,
)
from common_lore_index_test_support.retrieval_evaluation_publication import (
    publish_and_load_postgres_corpus, publish_and_load_sqlite_corpus,
)
from common_lore_index_test_support.w5_generator_support import GeneratorFixtureReader
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_fts import execute_postgres_native_fts_task
from retrieval_evaluation_graph import execute_graph_baseline_task
from retrieval_evaluation_mixed_observation import capture_scheduled_mixed_observation
from retrieval_evaluation_mixed_request import SCHEMA, MixedExecutionRequest, decode_mixed_execution_request
from retrieval_evaluation_mixed_schedule import SCHEMA as SCHEDULE_SCHEMA, decode_mixed_execution_schedule
from retrieval_evaluation_mixed_terminal import NATIVE_STDOUT_DELIVERY_LIMIT_BYTES, verify_native_stdout_frame
from retrieval_evaluation_native import execute_native_baseline_task
from retrieval_evaluation_observation_contracts import expected_publication_pin
from retrieval_evaluation_reference import execute_projection_reference_task
from retrieval_evaluation_repetitions import capture_task_repetitions
from retrieval_evaluation_scope import W3_DEFAULT_ARMS
from retrieval_evaluation_views import MaterializedNativeView, materialize_native_search_view
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, digest_json, strict_json


def _request_bytes(
    arm: str, destination: str, mode: str, surface: str, plan: dict[str, object],
    *, task_id: str = "synthetic-invoice", repetition: int = 1,
) -> bytes:
    key = "native_view_sha256" if arm == "native_tools_baseline" else "publication_sha256"
    return canonical_bytes({
        "schema": SCHEMA, "task_id": task_id, "arm": arm, "repetition": repetition,
        "graph_id": MIXED_V1_GRAPH_ID, "generation": 1, "selected_bindings": ["core"],
        "source_path_prefix": "shared/", "requested_mode": mode, "intended_match_surface": surface,
        "question": "Find the generated invoice.", "query_plan": plan, "destination": {key: destination},
    })


def _project(
    arm: str, destination: str, mode: str, surface: str, plan: dict[str, object],
) -> MixedExecutionRequest:
    raw = _request_bytes(arm, destination, mode, surface, plan)
    return decode_mixed_execution_request(raw, expected_sha256=digest_bytes(raw), destination_sha256=destination)


def _prove_scheduled_native_observations(tmp_path: Path, view: MaterializedNativeView, destination: str) -> None:
    cases = tuple((f"generated-{index:02d}", 1) for index in range(12))
    entries = []
    payloads = []
    for arm, (task_id, generation), repetition in product(W3_DEFAULT_ARMS, cases, (1, 2, 3)):
        raw = _request_bytes(
            arm, destination, "literal_captured_text", "captured_text", {"query": "SyntheticInvoice"},
            task_id=task_id, repetition=repetition,
        )
        entries.append({"arm": arm, "task_id": task_id, "generation": generation, "repetition": repetition,
                        "request_sha256": digest_bytes(raw)})
        payloads.append(raw)
    attempt = "synthetic-w2-scheduled-native"
    schedule_bytes = canonical_bytes({"schema": SCHEDULE_SCHEMA, "attempt_id": attempt, "entries": entries})
    schedule = decode_mixed_execution_schedule(
        schedule_bytes, expected_sha256=digest_bytes(schedule_bytes), expected_attempt_id=attempt, expected_cases=cases,
    )
    journal = admit_attempt(tmp_path, {"attempt_id": attempt, "candidate_closure_digests": {}}, {})
    for repetition, raw in enumerate(payloads[:3], 1):
        (state, envelope, _, _), observation = capture_scheduled_mixed_observation(
            schedule, raw, destination_sha256=destination, declaration_sha256=journal.declaration_sha256,
            execute=lambda task: execute_native_baseline_task(task, view),
            journal=journal, validate_envelope=assert_canary_free,
        )
        assert state == "completed"
        frame = canonical_bytes(envelope.to_dict(), ascii_only=True) + b"\n"
        delivered = subprocess.run(
            [sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"],
            input=frame, capture_output=True, check=True, timeout=5,
        ).stdout
        last_row = (journal.directory / "observations.jsonl").read_bytes().splitlines()[-1]
        retained = strict_json(last_row)["envelope"]
        assert verify_native_stdout_frame(delivered, retained) <= NATIVE_STDOUT_DELIVERY_LIMIT_BYTES
        assert envelope.hits[0].locator.source_relative_path == "shared/invoice.py"
        assert observation["repetition"] == repetition and observation["request_sha256"] == digest_bytes(raw)
    assert journal.record_count == 6


def test_projected_requests_reach_six_real_adapters(tmp_path: Path) -> None:
    work = tmp_path / "working"
    public_source = work / "core/shared/invoice.py"
    public_source.parent.mkdir(parents=True)
    public_source.write_text("class SyntheticInvoice:\n    pass\n", encoding="utf-8")
    alias = ("core",)
    binding = binding_id_for_alias("core")
    sqlite_home = write_mixed_v1_sqlite_home(tmp_path / "sqlite", work, declared_aliases=alias)
    sqlite = publish_and_load_sqlite_corpus(sqlite_home, selected_aliases=alias)
    with temporary_postgres() as pg:
        pg_home = write_mixed_v1_postgres_home(
            tmp_path / "postgres", work, host=pg.host, port=pg.port, database=pg.database, user=pg.user,
            password=pg.password, declared_aliases=alias,
        )
        postgres = publish_and_load_postgres_corpus(pg_home, selected_aliases=alias, psql_command=pg.psql_command)
        config = load_graph_registry_config_home(pg_home)
        assert isinstance(config, OpsConfig)
        assert build_graph_lexical_generation(
            config, MIXED_V1_GRAPH_ID, selected_binding_ids=(binding,), authorize_body=True,
        ).result == "published"

        for backend, published in (("sqlite", sqlite), ("postgresql", postgres)):
            single_binding_policy = replace(published.policy, bindings={binding: published.policy.bindings[binding]})
            pin = GeneratorFixtureReader(published, single_binding_policy, backend, pg.psql_command).read_pin()
            destination = digest_json(asdict(expected_publication_pin(pin)))
            arm = f"current_graph_baseline:{backend}"
            common: dict[str, object] = {"query": "SyntheticInvoice", "limit": 5}
            direct_key = None
            for mode, surface, plan in (
                ("ranked_discovery", "stored_metadata", common),
                ("current_literal_enumeration", "stored_metadata", common),
                ("graph_investigation", "graph_topology", common | {"seed_node": "file:core/shared/invoice.py"}),
            ):
                task = _project(arm, destination, mode, surface, plan)
                state, envelope, _, _ = execute_graph_baseline_task(
                    task, published.home_root, expected_pin=pin, psql_command=pg.psql_command,
                )
                assert state == "completed", (backend, mode, state, envelope.provenance)
                assert {hit.locator.source_relative_path for hit in envelope.hits} == {"shared/invoice.py"}
                if mode == "ranked_discovery":
                    direct_key = envelope.hits[0].locator.canonical_key
            assert direct_key
            handoff = _project(arm, destination, "exact_identity", "direct_handoff", {"canonical_key": direct_key})
            state, envelope, _, _ = execute_graph_baseline_task(
                handoff, published.home_root, expected_pin=pin, psql_command=pg.psql_command,
            )
            assert state == "completed", (backend, handoff.requested_mode, state, envelope.provenance)
            assert {hit.locator.source_relative_path for hit in envelope.hits} == {"shared/invoice.py"}


            projection = build_captured_text_projection(published.projection_inputs(), published.policy)
            task = _project(f"captured_projection_reference:{backend}", destination, "literal_captured_text",
                            "captured_text", common)
            state, envelope, _, _ = execute_projection_reference_task(
                task, projection, current_accepted=published.accepted_reference,
            )
            assert state == "completed" and envelope.hits[0].locator.source_relative_path == "shared/invoice.py"

        view = materialize_native_search_view(
            tmp_path / "native", manifest=postgres.manifest, bundle=postgres.bundle, store=postgres.store,
            policy=postgres.policy, selected_aliases=alias,
        )
        witness = view.materialization_witness
        assert witness is not None
        _prove_scheduled_native_observations(tmp_path, view, witness.witness_digest)
        native_plans: tuple[tuple[str, str, dict[str, object]], ...] = (
            ("literal_captured_text", "captured_text", {"query": "SyntheticInvoice", "patterns": ["SyntheticInvoice"]}),
            ("exact_identity", "direct_handoff",
             {"binding_id": binding, "binding_alias": "core", "source_relative_path": "shared/invoice.py",
              "start_line": 1, "end_line": 1, "expected_substring": "class SyntheticInvoice"}),
        )
        for mode, surface, plan in native_plans:
            task = _project("native_tools_baseline", witness.witness_digest, mode, surface, plan)
            state, envelope, _, _ = execute_native_baseline_task(task, view)
            assert state == "completed" and envelope.hits[0].locator.source_relative_path == "shared/invoice.py"

        fts = _project("postgres_native_fts:postgresql", digest_json(asdict(postgres.accepted_reference)),
                       "literal_captured_text", "captured_text",
                       {"query": "SyntheticInvoice", "lexical_query_style": "ranked_terms", "projection_query_mode": "lexical"})
        journal = admit_attempt(tmp_path, {"attempt_id": "synthetic-w2-projected", "candidate_closure_digests": {}}, {})
        observation = capture_task_repetitions(
            fts, fts.arm, fts.repetition, lambda: execute_postgres_native_fts_task(
                fts, pg_home, expected_publication=postgres.accepted_reference,
            ), journal, validate_envelope=assert_canary_free,
        )
        assert observation.state == "completed" and not observation.divergent
        assert observation.envelope.hits[0].locator.source_relative_path == "shared/invoice.py"
        assert journal.observation_count == 2
        assert b"task_graded" not in (journal.directory / "observations.jsonl").read_bytes()
