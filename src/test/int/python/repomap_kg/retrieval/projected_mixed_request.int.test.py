"""Projected mixed-v1 slots reach real adapters with generated public data."""

from dataclasses import replace
from functools import partial
from inspect import getfile
from pathlib import Path

import pytest
from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_service import build_graph_lexical_generation, revoke_graph_lexical_generation
from common_lore_index.retrieval.projection_build import build_captured_text_projection
from common_lore_index.retrieval.query_contracts import MatchSurface
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.retrieval_evaluation_canaries import assert_canary_free
from common_lore_index_test_support.retrieval_evaluation_fixture import (
    MIXED_V1_GRAPH_ID, binding_id_for_alias, write_mixed_v1_postgres_home, write_mixed_v1_sqlite_home,
)
from common_lore_index_test_support.retrieval_evaluation_generated_grade import generated_positive_catalog, prove_generated_grading
from common_lore_index_test_support.retrieval_evaluation_publication import (
    publish_and_load_postgres_corpus, publish_and_load_sqlite_corpus,
)
from common_lore_index_test_support.retrieval_evaluation_store_destination_assertions import (
    execute_bound_fts, fixture_native_launch, prove_fts_refuses_other_generation,
    prove_mixed_store_refusals, second_generation_routes,
)
from common_lore_index_test_support.w5_generator_support import GeneratorFixtureReader
from retrieval_body_study_files import publish_member
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_graph import execute_graph_baseline_task
from retrieval_evaluation_mixed_admission import MixedAdmission, read_completed_mixed_attempt, run_claimed_mixed_attempt
from retrieval_evaluation_mixed_native_delivery import native_command_sha256, receive_native_execution
from retrieval_evaluation_mixed_ranking import (
    NATIVE_LAUNCH_PLAN_MEMBER, MixedNativeRoute, NativeLaunch, run_bound_mixed_attempt,
)
from retrieval_evaluation_mixed_request import SCHEMA, MixedExecutionRequest, decode_mixed_execution_request
from retrieval_evaluation_mixed_request_projection import bind_mixed_admission, project_mixed_requests
from retrieval_evaluation_mixed_schedule import ScheduledMixedRequest
from retrieval_evaluation_mixed_store_route import MixedStoreRoute
from retrieval_evaluation_native import execute_native_baseline_task
from retrieval_evaluation_observation_contracts import expected_publication_pin
from retrieval_evaluation_reference import execute_projection_reference_task
from retrieval_evaluation_repetitions import TaskOutcome, capture_task_repetitions
from retrieval_evaluation_views import materialize_native_search_view
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json


def _request_bytes(
    arm: str, destination: str, mode: str, surface: str, plan: dict[str, object],
    *, task_id: str = "synthetic-invoice", repetition: int = 1, generation: int = 1,
) -> bytes:
    key = "native_view_sha256" if arm == "native_tools_baseline" else "publication_sha256"
    return canonical_bytes({
        "schema": SCHEMA, "task_id": task_id, "arm": arm, "repetition": repetition,
        "graph_id": MIXED_V1_GRAPH_ID, "generation": generation, "selected_bindings": ["core"],
        "source_path_prefix": "shared/", "requested_mode": mode, "intended_match_surface": surface,
        "question": "Find the generated invoice.", "query_plan": plan, "destination": {key: destination},
    })


def _project(
    arm: str, destination: str, mode: str, surface: str, plan: dict[str, object],
) -> MixedExecutionRequest:
    raw = _request_bytes(arm, destination, mode, surface, plan)
    return decode_mixed_execution_request(raw, expected_sha256=digest_bytes(raw), destination_sha256=destination)


def _prove_scheduled_mixed_observations(
    tmp_path: Path,
    store_routes: dict[tuple[str, int], MixedStoreRoute], native_routes: dict[int, MixedNativeRoute],
) -> None:
    cases = tuple((f"generated-{index:02d}", 1 + index % 2) for index in range(12))
    request_payloads: dict[tuple[str, str, int], bytes] = {}
    bound = {(arm, gen): route.destination(gen).sha256 for (arm, gen), route in store_routes.items()}
    bound.update({("native_tools_baseline", gen): route.destination(gen) for gen, route in native_routes.items()})
    attempt = "synthetic-w2-scheduled-adapters"
    catalog = generated_positive_catalog(cases)
    projection = project_mixed_requests(
        catalog, expected_catalog_sha256=digest_bytes(catalog), expected_cases=cases,
        attempt_id=attempt, destination_digests=bound,
    )
    destinations = projection.destinations
    projected = strict_json(projection.schedule)
    commands = {}
    for ordinal, (_, raw) in enumerate(projection.members):
        row = projected["entries"][ordinal]
        request_payloads[row["arm"], row["task_id"], row["repetition"]] = raw
        if row["arm"] == "native_tools_baseline":
            expected = fixture_native_launch(
                tmp_path / f"native-positive-{ordinal:03d}", native_routes[row["generation"]].view, raw, destinations[ordinal],
            )
            commands[ordinal] = native_command_sha256(expected.argv, expected.cwd)
    sources = {"integration.py": Path(__file__).read_bytes(), "controller.py": Path(getfile(run_claimed_mixed_attempt)).read_bytes()}
    closure = {key: digest_bytes(raw) for key, raw in sources.items()}

    def admit(name: str) -> tuple[bytes, bytes, MixedAdmission]:
        schedule = canonical_bytes(projected | {"attempt_id": name})
        bundle = bind_mixed_admission(
            attempt_id=name, projection=replace(projection, schedule=schedule),
            expected_schedule_sha256=digest_bytes(schedule), expected_cases=cases, command_digests=commands, candidate_source_digests=closure,
        )
        sources[NATIVE_LAUNCH_PLAN_MEMBER] = bundle.native_launch_plan
        return bundle.declaration, schedule, bundle.authority

    declaration, schedule_bytes, authority = admit(attempt)
    request_root = tmp_path / "generated-w2"
    request_root.mkdir(mode=0o700)
    attempts_root = tmp_path / "w2-attempts"
    attempts_root.mkdir(mode=0o700)
    for name, payload in projection.members:
        publish_member(request_root, name, payload)

    calls = 0

    def execute(request: MixedExecutionRequest) -> tuple[TaskOutcome, bytes | None]:
        nonlocal calls
        calls += 1
        if request.arm == "native_tools_baseline":
            raw = request_payloads[request.arm, request.task_id, request.repetition]
            launch = fixture_native_launch(
                tmp_path / f"native-negative-{calls:03d}", native_routes[request.generation].view, raw, request.destination_sha256,
            )
            launch.metadata_root.mkdir(mode=0o700)
            outcome, stdout = receive_native_execution(
                launch.argv, launch.cwd, launch.metadata_root, expected_command_sha256=native_command_sha256(launch.argv, launch.cwd),
                request_sha256=digest_bytes(raw), destination_sha256=request.destination_sha256, timeout_seconds=10,
            )
        else:
            outcome, stdout = store_routes[request.arm, request.generation].execute(request), None
        state, envelope, _, _ = outcome
        assert state == "completed" and envelope.hits[0].locator.source_relative_path == "shared/invoice.py"
        return outcome, stdout

    def resolve_fixture_destination(entry: ScheduledMixedRequest) -> str:
        if entry.arm == "native_tools_baseline":
            return native_routes[entry.generation].destination(entry.generation)
        return store_routes[entry.arm, entry.generation].destination(entry.generation).sha256

    def run(natives: dict[int, MixedNativeRoute], supplied=sources) -> Path:
        return run_bound_mixed_attempt(
            attempts_root, request_root, declaration, schedule_bytes, supplied, authority,
            store_routes=store_routes, native_routes=natives,
            validate_envelope=assert_canary_free,
        )

    with pytest.raises(ValueError, match="mixed_ranking:route_census"):
        run({})
    with pytest.raises(ValueError, match="mixed_ranking:native_plan_digest"):
        run(native_routes, sources | {NATIVE_LAUNCH_PLAN_MEMBER: b"substituted"})
    assert not list(attempts_root.iterdir())
    directory = run(native_routes)
    assert len(list(tmp_path.glob("native-positive-*"))) == 36
    with pytest.raises(FileExistsError):
        run(native_routes)
    assert len(list(tmp_path.glob("native-positive-*"))) == 36
    terminal_sha256 = digest_bytes((directory / "terminal.json").read_bytes())

    read = partial(read_completed_mixed_attempt, directory, declaration, schedule_bytes, authority,
                   expected_destinations=tuple(destinations))
    evidence = read(expected_terminal_sha256=terminal_sha256)
    assert evidence.observation_count == 216
    assert evidence.native_stdout is not None
    assert evidence.native_stdout.delivered_frames == 36 and evidence.native_stdout.meets_limit
    assert dict(evidence.native_stdout.execution_counts) == {
        "completed": 36, "failed": 0, "unavailable": 0, "refused": 0, "not_run": 0,
    }

    def unapproved_launch(entry: ScheduledMixedRequest, raw: bytes) -> NativeLaunch:
        launch = fixture_native_launch(tmp_path / "native-rejected", native_routes[1].view, raw, destinations[entry.ordinal])
        launch.metadata_root.mkdir(mode=0o700)
        return replace(launch, argv=(*launch.argv, "changed-command"))

    rejected, rejected_schedule, rejected_authority = admit(attempt + "-command")
    with pytest.raises(ValueError, match="mixed_admission:adapter_contract"):
        run_bound_mixed_attempt(
            attempts_root, request_root, rejected, rejected_schedule, sources, rejected_authority,
            store_routes=store_routes, native_routes=native_routes | {1: replace(native_routes[1], launch=unapproved_launch)},
            validate_envelope=assert_canary_free,
        )
    assert not list((tmp_path / "native-rejected").iterdir())
    failed = attempts_root / (attempt + "-command")
    assert strict_json((failed / "terminal.json").read_bytes())["status"] == "failed"
    assert not (failed / "native.stdout.jsonl").exists()

    drift_attempt = attempt + "-drift"
    drift_declaration, drift_schedule, drift_authority = admit(drift_attempt)

    def drift(entry: ScheduledMixedRequest) -> str:
        return resolve_fixture_destination(entry) if calls == 0 else digest_bytes(b"publication advanced")

    with pytest.raises(ValueError, match="destination_advanced"):
        run_claimed_mixed_attempt(
            attempts_root, request_root, drift_declaration, drift_schedule, sources, drift_authority,
            resolve_destination=drift, execute=execute, validate_envelope=assert_canary_free,
        )
    assert calls == 1
    drift_directory = attempts_root / drift_attempt
    assert strict_json((drift_directory / "report.json").read_bytes())["phase"] == "post_capture_destination"
    assert not (drift_directory / "native.stdout.jsonl").exists()

    def fail_run(name, executor, reason, error=ValueError):
        name = attempt + "-" + name
        failed_declaration, failed_schedule, failed_authority = admit(name)
        with pytest.raises(error, match=reason):
            run_claimed_mixed_attempt(
                attempts_root, request_root, failed_declaration, failed_schedule, sources, failed_authority,
                resolve_destination=resolve_fixture_destination, execute=executor, validate_envelope=assert_canary_free,
            )
        failed_directory = attempts_root / name
        assert strict_json((failed_directory / "terminal.json").read_bytes())["status"] == "failed"
        assert not (failed_directory / "native.stdout.jsonl").exists()
        return failed_directory, failed_declaration, failed_schedule, failed_authority

    def missing_delivery(request):
        outcome, _ = execute(request)
        return outcome, None

    def malformed_delivery(request):
        outcome, frame = execute(request)
        assert frame is not None
        return outcome, frame.rstrip(b"\n")

    def broken_non_native(request):
        if request.arm != "native_tools_baseline":
            raise RuntimeError("generated test callback failure")
        return execute(request)

    def interrupted(_request):
        raise KeyboardInterrupt("generated interruption")

    failed_rank = fail_run("missing-delivery", missing_delivery, "missing_native_stdout")
    fail_run("malformed-delivery", malformed_delivery, "native_stdout_frame")
    fail_run("broken-non-native", broken_non_native, "adapter_contract")
    fail_run("interruption", interrupted, "generated interruption", KeyboardInterrupt)
    prove_generated_grading(
        directory, declaration, schedule_bytes, authority, tuple(destinations), terminal_sha256, evidence, failed_rank,
    )
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        read(expected_terminal_sha256=digest_bytes(b"substituted terminal"))
    (directory / "native.stdout.jsonl").write_bytes(b"substituted capture")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        read(expected_terminal_sha256=terminal_sha256)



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

        store_routes: dict[str, MixedStoreRoute] = {}
        for backend, published in (("sqlite", sqlite), ("postgresql", postgres)):
            single_binding_policy = replace(published.policy, bindings={binding: published.policy.bindings[binding]})
            pin = GeneratorFixtureReader(published, single_binding_policy, backend, pg.psql_command).read_pin()
            arm = f"current_graph_baseline:{backend}"
            store_routes[arm] = MixedStoreRoute(arm, pin, published.home_root, psql_command=pg.psql_command)
            resolved = store_routes[arm].destination(1)
            destination = resolved.sha256
            assert resolved.graph_pin == expected_publication_pin(pin)
            assert resolved.accepted_reference == published.accepted_reference
            common: dict[str, object] = {"query": "SyntheticInvoice", "limit": 5}
            direct_key = None
            for mode, surface, plan, expected_surface in (
                ("ranked_discovery", "canonical_graph", common, MatchSurface.STORED_METADATA),
                ("current_literal_enumeration", "stored_metadata", common, MatchSurface.STORED_METADATA),
                ("graph_investigation", "canonical_graph",
                 common | {"seed_node": "file:core/shared/invoice.py"}, MatchSurface.GRAPH_TOPOLOGY),
            ):
                task = _project(arm, destination, mode, surface, plan)
                state, envelope, _, _ = execute_graph_baseline_task(
                    task, published.home_root, expected_pin=pin, psql_command=pg.psql_command,
                )
                assert state == "completed", (backend, mode, state, envelope.provenance)
                assert {hit.locator.source_relative_path for hit in envelope.hits} == {"shared/invoice.py"}
                assert envelope.match_surface is expected_surface
                assert all(hit.match_surface is expected_surface for hit in envelope.hits)
                if mode == "ranked_discovery":
                    direct_key = envelope.hits[0].locator.canonical_key
            assert direct_key
            handoff = _project(arm, destination, "exact_identity", "direct_handoff", {"canonical_key": direct_key})
            state, envelope, _, _ = execute_graph_baseline_task(
                handoff, published.home_root, expected_pin=pin, psql_command=pg.psql_command,
            )
            assert state == "completed", (backend, handoff.requested_mode, state, envelope.provenance)
            assert {hit.locator.source_relative_path for hit in envelope.hits} == {"shared/invoice.py"}

            reference_arm = f"captured_projection_reference:{backend}"
            projection = build_captured_text_projection(published.projection_inputs(), single_binding_policy)
            projection_sha256 = digest_bytes(canonical_bytes(projection.to_dict()))
            store_routes[reference_arm] = MixedStoreRoute(
                reference_arm, pin, published.home_root, projection=projection,
                expected_projection_sha256=projection_sha256,
            )
            reference = store_routes[reference_arm].destination(1)
            assert reference.accepted_reference == resolved.accepted_reference
            assert reference.sha256 != resolved.sha256
            prove_mixed_store_refusals(arm, reference_arm, pin, projection, projection_sha256)
            task = _project(reference_arm, reference.sha256, "ranked_discovery",
                            "canonical_graph", common)
            state, envelope, _, _ = execute_projection_reference_task(
                task, projection, current_accepted=reference.accepted_reference,
            )
            assert state == "completed" and envelope.hits[0].locator.source_relative_path == "shared/invoice.py"
            assert envelope.match_surface is MatchSurface.CAPTURED_TEXT
            assert all(hit.match_surface is MatchSurface.CAPTURED_TEXT for hit in envelope.hits)
            graph = _project(reference_arm, reference.sha256, "graph_investigation", "canonical_graph", common)
            state, envelope, _, _ = execute_projection_reference_task(
                graph, projection, current_accepted=reference.accepted_reference,
            )
            assert state == "unavailable" and envelope.match_surface is MatchSurface.NONE and not envelope.hits

        view = materialize_native_search_view(
            tmp_path / "native", manifest=postgres.manifest, bundle=postgres.bundle, store=postgres.store,
            policy=postgres.policy, selected_aliases=alias,
        )
        witness = view.materialization_witness
        assert witness is not None
        native_plans: tuple[tuple[str, str, dict[str, object]], ...] = (
            ("ranked_discovery", "canonical_graph",
             {"query": "SyntheticInvoice", "patterns": ["SyntheticInvoice"]}),
            ("exact_identity", "direct_handoff",
             {"binding_id": binding, "binding_alias": "core", "source_relative_path": "shared/invoice.py",
              "start_line": 1, "end_line": 1, "expected_substring": "class SyntheticInvoice"}),
        )
        for mode, surface, plan in native_plans:
            task = _project("native_tools_baseline", witness.witness_digest, mode, surface, plan)
            state, envelope, _, _ = execute_native_baseline_task(task, view)
            assert state == "completed" and envelope.hits[0].locator.source_relative_path == "shared/invoice.py"
            expected_surface = (MatchSurface.CAPTURED_TEXT if mode == "ranked_discovery" else MatchSurface.DIRECT_HANDOFF)
            assert envelope.match_surface is expected_surface
            assert all(hit.match_surface is expected_surface for hit in envelope.hits)
        graph_bytes = _request_bytes("native_tools_baseline", witness.witness_digest, "graph_investigation",
                               "canonical_graph", {"query": "SyntheticInvoice"})
        graph_launch = fixture_native_launch(tmp_path / "native-unavailable", view, graph_bytes, witness.witness_digest)
        graph_launch.metadata_root.mkdir(mode=0o700)
        (state, envelope, _, _), stdout = receive_native_execution(
            graph_launch.argv, graph_launch.cwd, graph_launch.metadata_root,
            expected_command_sha256=native_command_sha256(graph_launch.argv, graph_launch.cwd),
            request_sha256=digest_bytes(graph_bytes), destination_sha256=witness.witness_digest, timeout_seconds=10,
        )
        assert state == "unavailable" and envelope.match_surface is MatchSurface.NONE and not envelope.hits
        assert stdout == canonical_bytes(envelope.to_dict(), ascii_only=True) + b"\n"
        fts_arm = "postgres_native_fts:postgresql"
        postgres_reader = GeneratorFixtureReader(
            postgres, replace(postgres.policy, bindings={binding: postgres.policy.bindings[binding]}),
            "postgresql", pg.psql_command,
        )
        postgres_pin = postgres_reader.read_pin()
        store_routes[fts_arm] = MixedStoreRoute(fts_arm, postgres_pin, pg_home)
        fts_destination = store_routes[fts_arm].destination(1)
        fts = _project(fts_arm, fts_destination.sha256,
                       "ranked_discovery", "canonical_graph",
                       {"query": "SyntheticInvoice", "lexical_query_style": "ranked_terms", "projection_query_mode": "lexical"})
        graph = _project(fts_arm, fts_destination.sha256, "graph_investigation",
                         "canonical_graph", {"query": "SyntheticInvoice"})
        state, envelope, _, _ = execute_bound_fts(graph, home=pg_home, destination=fts_destination)
        assert state == "unavailable" and envelope.match_surface is MatchSurface.NONE and not envelope.hits
        prove_fts_refuses_other_generation(fts, pg_home, fts_destination)
        journal = admit_attempt(tmp_path, {"attempt_id": "synthetic-w2-projected", "candidate_closure_digests": {}}, {})
        observation = capture_task_repetitions(
            fts, fts.arm, fts.repetition, lambda: execute_bound_fts(fts, home=pg_home, destination=fts_destination),
            journal, validate_envelope=assert_canary_free,
        )
        assert observation.state == "completed" and not observation.divergent
        assert observation.envelope.hits[0].locator.source_relative_path == "shared/invoice.py"
        assert observation.envelope.match_surface is MatchSurface.CAPTURED_TEXT
        assert all(hit.match_surface is MatchSurface.CAPTURED_TEXT for hit in observation.envelope.hits)
        assert journal.observation_count == 2
        assert b"task_graded" not in (journal.directory / "observations.jsonl").read_bytes()

        def launch(entry: ScheduledMixedRequest, raw: bytes):
            launch = fixture_native_launch(tmp_path / f"native-positive-{entry.ordinal:03d}", view, raw, witness.witness_digest)
            launch.metadata_root.mkdir(mode=0o700)
            return launch

        native_route = MixedNativeRoute(postgres_pin, view, postgres.projection_inputs(), postgres.policy, alias, launch)
        with second_generation_routes(tmp_path, work, public_source, pg) as (next_routes, next_native):
            all_stores = {(arm, 1): route for arm, route in store_routes.items()}
            all_stores.update({(arm, 2): route for arm, route in next_routes.items()})
            _prove_scheduled_mixed_observations(tmp_path, all_stores, {1: native_route, 2: next_native})
        revoke_graph_lexical_generation(config, MIXED_V1_GRAPH_ID)
        postgres_pin.revalidate_current()
        with pytest.raises(ValueError, match="mixed_store_destination:lexical_authority"):
            store_routes[fts_arm].destination(1)
