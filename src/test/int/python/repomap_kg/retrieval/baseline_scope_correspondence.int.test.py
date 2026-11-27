"""Actual lexical normalization requires publication-specific scope equality."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from contextlib import nullcontext
import shutil

import pytest

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.lexical_service import build_graph_lexical_generation, query_graph_lexical_generation
from common_lore_index.retrieval.lexical_envelopes import LexicalQueryRequest
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.retrieval.projection_build import build_captured_text_projection
from common_lore_index.storage.context_postgres_identity import postgres_repo_predicate_sql
from common_lore_index.storage.readback_driver import execute_json_readback
from common_lore_index_test_support.postgres_harness import temporary_postgres
from common_lore_index_test_support.retrieval_evaluation_canaries import assert_canary_free
from common_lore_index_test_support.retrieval_evaluation_fixture import (
    MIXED_V1_FIXTURE_ROOT, MIXED_V1_GRAPH_ID, binding_id_for_alias,
    materialize_mixed_v1_working_copy, write_mixed_v1_postgres_home,
    write_mixed_v1_sqlite_home,
)
from common_lore_index_test_support.retrieval_evaluation_publication import (
    publish_and_load_postgres_corpus, publish_and_load_sqlite_corpus,
)
from common_lore_index_test_support.w5_generator_support import GeneratorFixtureReader
from retrieval_evaluation_attempts import admit_attempt
from retrieval_evaluation_current_observations import (
    CurrentObservationQuery, _postgres_marker, _postgres_observation_sql, query_fenced_current_observations,
)
from retrieval_evaluation_fts import execute_postgres_native_fts_task
from retrieval_evaluation_graph import _execute_graph_baseline_task, execute_graph_baseline_task
from retrieval_evaluation_native import execute_native_baseline_task
from retrieval_evaluation_observation_contracts import CurrentObservationReadError, expected_publication_pin
from retrieval_evaluation_reference import execute_projection_reference_task
from retrieval_evaluation_repetitions import capture_task_repetitions
from retrieval_evaluation_schema import load_task_catalog
from retrieval_evaluation_views import materialize_native_search_view
from retrieval_semantic_baseline_capture import generation_aliases_for, make_baseline_correspondence_runner
from retrieval_semantic_experiment_contracts import ExperimentRefusal
from retrieval_semantic_experiment_scope import BaselineCorrespondenceSidecar, verify_baseline_correspondence_sidecar


@pytest.mark.parametrize("same_name_file", [False, True])
def test_actual_lexical_scope_normalization_cannot_admit_a_same_name_file(
    tmp_path: Path, same_name_file: bool,
) -> None:
    working = materialize_mixed_v1_working_copy(tmp_path / "working")
    if same_name_file:
        # A different binding can have a file named shared while core has a
        # shared/ directory. This is test corruption/variation, not a new corpus.
        target = working / "companion" / "shared"
        assert target.is_dir() and not target.is_symlink()
        shutil.rmtree(target)
        target.write_text("unrelated exact-name file\n", encoding="utf-8")
    aliases = ("core", "companion", "feeds")
    sqlite_home = write_mixed_v1_sqlite_home(tmp_path / "sqlite-home", working, declared_aliases=aliases)
    sqlite = publish_and_load_sqlite_corpus(sqlite_home, selected_aliases=aliases)
    view = materialize_native_search_view(
        tmp_path / "native", manifest=sqlite.manifest, bundle=sqlite.bundle,
        store=sqlite.store, policy=sqlite.policy,
        selected_aliases=generation_aliases_for(sqlite.manifest),
    )
    with temporary_postgres() as pg:
        postgres_home = write_mixed_v1_postgres_home(
            tmp_path / "postgres-home", working, host=pg.host, port=pg.port,
            database=pg.database, user=pg.user, password=pg.password,
            declared_aliases=aliases,
        )
        postgres = publish_and_load_postgres_corpus(postgres_home, selected_aliases=aliases, psql_command=pg.psql_command)
        config = load_graph_registry_config_home(postgres_home)
        assert isinstance(config, OpsConfig)
        assert build_graph_lexical_generation(
            config, MIXED_V1_GRAPH_ID,
            selected_binding_ids=(binding_id_for_alias("core"), binding_id_for_alias("companion")),
            authorize_body=True,
        ).result == "published"
        runner = make_baseline_correspondence_runner(
            BaselineCorrespondenceSidecar, generation_aliases_for(sqlite.manifest), view,
            GeneratorFixtureReader(sqlite, sqlite.policy, "sqlite"),
            GeneratorFixtureReader(postgres, postgres.policy, "postgresql", pg.psql_command),
            sqlite, postgres,
        )
        task = next(t for t in load_task_catalog(
            MIXED_V1_FIXTURE_ROOT / "tasks/catalog-v1.json",
        ).calibration_tasks() if t.task_id == "cal-19")
        state, envelope, _, _ = runner.execute(
            "postgres_native_fts:postgresql", task,
            lambda expected: execute_postgres_native_fts_task(task, postgres_home),
        )
        assert task.source_path_prefix == "shared/"
        assert envelope.scope.source_path_prefix == "shared"
        sidecar = runner.sidecar("postgres_native_fts:postgresql", task, envelope=envelope, projection=None)
        if same_name_file:
            assert any(e.source_relative_path == "shared" for e in postgres.manifest.entries)
            with pytest.raises(ExperimentRefusal, match="normalized_scope_would_widen_selection"):
                verify_baseline_correspondence_sidecar(
                    sidecar, task=task, arm_id="postgres_native_fts:postgresql", state=state, envelope=envelope,
                )
        else:
            verified, cost = verify_baseline_correspondence_sidecar(
                sidecar, task=task, arm_id="postgres_native_fts:postgresql", state=state, envelope=envelope,
            )
            assert verified.backend == "postgresql"
            assert cost.correspondence_failures == 0
            forged_policy = replace(postgres.policy, max_chunk_lines=postgres.policy.max_chunk_lines + 1)
            drifted = replace(sidecar, projection_policy=forged_policy)
            with pytest.raises(ExperimentRefusal, match="projection_policy_mismatch"):
                verify_baseline_correspondence_sidecar(
                    drifted, task=task, arm_id="postgres_native_fts:postgresql", state=state, envelope=envelope,
                )



def test_w2_query_only_adapters_preserve_public_locator_and_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    working = tmp_path / "working"
    src = working / "core" / "shared"
    src.mkdir(parents=True)
    (src / "invoice.py").write_text("class SyntheticInvoice:\n    pass\n", encoding="utf-8")
    binding = binding_id_for_alias("core", MIXED_V1_GRAPH_ID)
    with temporary_postgres() as pg:
        home = write_mixed_v1_postgres_home(
            tmp_path / "pg-home", working, host=pg.host, port=pg.port, database=pg.database, user=pg.user,
            password=pg.password, declared_aliases=("core",),
        )
        published = publish_and_load_postgres_corpus(home, selected_aliases=("core",), psql_command=pg.psql_command)
        config = load_graph_registry_config_home(home)
        assert isinstance(config, OpsConfig)
        assert build_graph_lexical_generation(
            config, MIXED_V1_GRAPH_ID, selected_binding_ids=(binding,), authorize_body=True,
        ).result == "published"
        task = SimpleNamespace(
            graph_id=MIXED_V1_GRAPH_ID, selected_bindings=("core",), source_path_prefix="shared/",
            requested_mode="literal_captured_text", intended_match_surface="captured_text",
            permitted_query_plan={"query": "SyntheticInvoice", "limit": 5},
            task_id="synthetic-invoice", question="SyntheticInvoice",
        )
        projection = build_captured_text_projection(published.projection_inputs(), published.policy)
        view = materialize_native_search_view(
            tmp_path / "native", manifest=published.manifest, bundle=published.bundle, store=published.store,
            policy=published.policy, selected_aliases=("core",),
        )
        journal = admit_attempt(tmp_path, {"attempt_id": "synthetic-w2", "candidate_closure_digests": {}}, {})
        lexical = capture_task_repetitions(
            task, "postgres_native_fts:postgresql", 1, lambda: execute_postgres_native_fts_task(task, home),
            journal, validate_envelope=assert_canary_free,
        )
        assert not lexical.divergent and journal.observation_count == 2
        assert b"task_graded" not in (journal.directory / "observations.jsonl").read_bytes()
        native_state, native_envelope, _, _ = execute_native_baseline_task(task, view)
        reference_state, reference_envelope, _, _ = execute_projection_reference_task(
            task, projection, current_accepted=published.accepted_reference,
        )
        for state, envelope in (
            (native_state, native_envelope), (lexical.state, lexical.envelope), (reference_state, reference_envelope),
        ):
            assert state == "completed"
            assert {(hit.locator.binding_id, hit.locator.source_relative_path) for hit in envelope.hits} == {
                (binding, "shared/invoice.py"),
            }
        expected = published.accepted_reference
        state, pinned, _, _ = execute_postgres_native_fts_task(task, home, expected_publication=expected)
        assert state == "completed" and pinned.hits == lexical.envelope.hits
        changes: tuple[dict, ...] = (
            {"run_id": "0"},
            {"publication_bundle_id": "different-bundle"},
            {"snapshot_manifest_id": "different-manifest"},
            {"extraction_receipt_id": "different-receipt"},
            {"job_id": "different-job"},
            {"attempt": expected.attempt + 1},
        )
        for changed in changes:
            state, stale, _, _ = execute_postgres_native_fts_task(
                task, home, expected_publication=replace(expected, **changed),
            )
            assert state == "unavailable"
            assert stale.capability_state == "stale" and not stale.hits
            assert stale.scope.publication_bundle_id == expected.publication_bundle_id
            assert stale.provenance["stale_detail"] == "stale_expected_publication_mismatch"
        invalid_references: tuple[dict, ...] = (
            {"graph_id": "other"}, {"backend": "sqlite"}, {"repository_id": "other-repository"},
            {"snapshot_manifest_id": None}, {"extraction_receipt_id": None}, {"trusted_caller": False},
        )

        def unexpected_connection(*args: object, **kwargs: object) -> None:
            pytest.fail("Invalid expected publication reached the lexical connection")

        with monkeypatch.context() as context:
            context.setattr(
                "common_lore_index.ops.lexical_service.lexical_connection_scope", unexpected_connection,
            )
            for changed in invalid_references:
                with pytest.raises(ValueError, match="lexical expected publication|untrusted_caller_reference"):
                    execute_postgres_native_fts_task(task, home, expected_publication=replace(expected, **changed))
        task.requested_mode = "ranked_discovery"
        task.intended_match_surface = "stored_metadata"
        state, graph, _, _ = _execute_graph_baseline_task(task, home, psql_command=pg.psql_command)
        assert state == "completed" and graph.scope.selected_binding_ids == (binding,)
        assert graph.scope.source_path_prefix == "shared/"
        task.requested_mode = "literal_captured_text"
        task.intended_match_surface = "captured_text"
        task.selected_bindings = ("mailbox",)
        state, refused, _, _ = execute_postgres_native_fts_task(task, home)
        assert state == "refused" and not refused.hits
        assert refused.provenance["policy_enforcement_layer"] == "evaluator_precheck"

        (src / "invoice.py").write_text("class SyntheticReceipt:\n    pass\n", encoding="utf-8")
        advanced = publish_and_load_postgres_corpus(home, selected_aliases=("core",), psql_command=pg.psql_command)
        assert advanced.accepted_reference.run_id != expected.run_id
        assert build_graph_lexical_generation(
            config, MIXED_V1_GRAPH_ID, selected_binding_ids=(binding,), authorize_body=True,
        ).result == "published"
        task.selected_bindings = ("core",)
        task.permitted_query_plan = {"query": "SyntheticReceipt", "limit": 5}
        state, stale, _, _ = execute_postgres_native_fts_task(task, home, expected_publication=expected)
        assert state == "unavailable" and not stale.hits
        assert stale.provenance["stale_detail"] == "stale_expected_publication_mismatch"
        assert stale.scope.publication_bundle_id == advanced.accepted_reference.publication_bundle_id
        state, current, _, _ = execute_postgres_native_fts_task(
            task, home, expected_publication=advanced.accepted_reference,
        )
        assert state == "completed"
        assert {hit.locator.source_relative_path for hit in current.hits} == {"shared/invoice.py"}
        for style in ("ranked_terms", "normalized_phrase"):
            query = LexicalQueryRequest(query="SyntheticReceipt", query_style=style, selected_binding_ids=(binding,))
            stale = query_graph_lexical_generation(
                config, MIXED_V1_GRAPH_ID, query, authorize_body=True, expected_publication=expected,
            )
            assert stale.capability_state == "stale" and not stale.hits
            assert stale.provenance["stale_detail"] == "stale_expected_publication_mismatch"
            current = query_graph_lexical_generation(
                config, MIXED_V1_GRAPH_ID, query, authorize_body=True, expected_publication=advanced.accepted_reference,
            )
            assert current.capability_state == "available"
            assert {hit.locator.source_relative_path for hit in current.hits} == {"shared/invoice.py"}


@pytest.mark.parametrize("backend", ("sqlite", "postgresql"))
def test_w2_ranked_and_direct_reads_refuse_old_graph_marker(tmp_path: Path, backend: str) -> None:
    working = tmp_path / "working"
    source = working / "core" / "shared" / "invoice.py"
    source.parent.mkdir(parents=True)
    source.write_text("class SyntheticInvoice:\n    pass\n", encoding="utf-8")
    home = tmp_path / "home"
    with (temporary_postgres() if backend == "postgresql" else nullcontext(None)) as pg:
        if pg is None:
            write_mixed_v1_sqlite_home(home, working, declared_aliases=("core",))

            def publish():
                return publish_and_load_sqlite_corpus(home, selected_aliases=("core",))
        else:
            write_mixed_v1_postgres_home(
                home, working, host=pg.host, port=pg.port, database=pg.database, user=pg.user,
                password=pg.password, declared_aliases=("core",),
            )
            psql_command = pg.psql_command

            def publish():
                return publish_and_load_postgres_corpus(home, selected_aliases=("core",), psql_command=psql_command)

        def pin(published):
            reference = published.accepted_reference
            return SimpleNamespace(
                graph_id=reference.graph_id, repository_identity=reference.repository_id, backend=reference.backend,
                run_id=reference.run_id, generation=reference.accepted_generation, receipt=published.receipt,
                publication_bundle_id=reference.publication_bundle_id, snapshot_manifest_id=reference.snapshot_manifest_id,
                extraction_receipt_id=reference.extraction_receipt_id,
                revalidate_current=lambda: None,
            )

        def run(task, expected=None):
            return execute_graph_baseline_task(
                task, home, psql_command=pg.psql_command if pg is not None else "psql", expected_pin=expected,
            )[:2]

        old = pin(publish())
        def read_observations(expected=None):
            return query_fenced_current_observations(
                home, graph_id=MIXED_V1_GRAPH_ID, query="SyntheticInvoice",
                expected_pin=expected, psql_command=pg.psql_command if pg is not None else "psql",
            )

        pinned_rows = read_observations(old).rows
        assert pinned_rows and pinned_rows == read_observations().rows
        if pg is not None:
            config = load_graph_registry_config_home(home)
            assert isinstance(config, OpsConfig)
            before, binding = _postgres_marker(config, MIXED_V1_GRAPH_ID, pg.psql_command)
            snapshots = {item[0]: (item[1], item[2]) for item in before["snapshot_vector"]}
            predicate = postgres_repo_predicate_sql(binding["repository_identity"], "", context_identity=True)
            request = CurrentObservationQuery("SyntheticInvoice").validate()
            accepted = expected_publication_pin(old)
            for marker in (accepted, replace(accepted, job_id="wrong'job")):
                sql = _postgres_observation_sql(request, before, snapshots, predicate, 11, marker)
                payload = execute_json_readback(
                    sql, psql_args=config.postgres.psql_args_for_database(binding["database"]),
                    psql_command=pg.psql_command, label="synthetic observation marker",
                    expected_shape="object", password=config.postgres.password,
                )
                assert isinstance(payload, dict)
                assert payload["accepted"]["run_id"] == old.run_id
                assert bool(payload["rows"]) == (marker == accepted)
                assert payload["invalid_rows"] == []
        for change in (
            {"extraction_receipt_id": "wrong-receipt"},
            {"receipt": replace(old.receipt, attempt=replace(old.receipt.attempt, job_id="wrong-job"))},
            {"receipt": replace(old.receipt, attempt=replace(old.receipt.attempt, attempt=old.receipt.attempt.attempt + 1))},
        ):
            with pytest.raises(CurrentObservationReadError, match="fenced_observation_pin_mismatch"):
                read_observations(SimpleNamespace(**(vars(old) | change)))
        ranked = SimpleNamespace(
            graph_id=MIXED_V1_GRAPH_ID, requested_mode="ranked_discovery", intended_match_surface="stored_metadata",
            selected_bindings=("core",), source_path_prefix="shared/",
            permitted_query_plan={"query": "SyntheticInvoice", "limit": 5},
        )
        state, matched = run(ranked, old)
        assert state == "completed"
        candidate = next(hit.locator for hit in matched.hits if hit.locator.source_relative_path == "shared/invoice.py")
        assert candidate.canonical_key
        no_seed = SimpleNamespace(
            **(vars(ranked) | {
                "requested_mode": "graph_investigation", "intended_match_surface": "graph_topology",
                "permitted_query_plan": {"query": "SyntheticInvoice", "seed_node": "node:never-published", "limit": 5},
            }),
        )
        state, empty = run(no_seed, old)
        assert state == "completed" and not empty.hits
        published_seed = SimpleNamespace(**(vars(no_seed) | {
            "permitted_query_plan": {"query": "SyntheticInvoice", "seed_node": "file:core/shared/invoice.py", "limit": 5},
        }))
        state, reached = run(published_seed, old)
        assert state == "completed" and reached.hits
        direct = SimpleNamespace(
            **(vars(ranked) | {
                "requested_mode": "exact_identity", "intended_match_surface": "direct_handoff",
                "permitted_query_plan": {"workflow": "direct_handoff", "canonical_key": candidate.canonical_key},
            }),
        )
        source.write_text("class SyntheticInvoice:\n    marker = 'changed'\n", encoding="utf-8")
        current = pin(publish())
        assert old.run_id != current.run_id
        with pytest.raises(CurrentObservationReadError, match="fenced_observation_pin_mismatch"):
            read_observations(old)
        assert read_observations(current).rows == read_observations().rows
        state, stale = run(no_seed, old)
        assert (state, stale.capability_state) == ("unavailable", "stale") and not stale.hits
        state, pinned_empty = run(no_seed, current)
        unpinned_state, unpinned_empty = run(no_seed)
        assert state == unpinned_state == "completed"
        assert pinned_empty == unpinned_empty and not pinned_empty.hits
        state, stale = run(published_seed, old)
        assert (state, stale.capability_state) == ("unavailable", "stale") and not stale.hits
        state, reached = run(published_seed, current)
        assert state == "completed" and reached.hits and reached.hits == run(published_seed)[1].hits
        altered_fields = (
            {"run_id": current.run_id + 1},
            {"generation": current.generation + 1},
            {"publication_bundle_id": "wrong-bundle"},
            {"snapshot_manifest_id": "wrong'manifest"},
            {"extraction_receipt_id": "wrong-receipt"},
            {"receipt": replace(current.receipt, attempt=replace(current.receipt.attempt, job_id="wrong-job"))},
            {"receipt": replace(current.receipt, attempt=replace(
                current.receipt.attempt, attempt=current.receipt.attempt.attempt + 1,
            ))},
        )
        for changed in ({"graph_id": "other"}, {"repository_identity": "wrong-repository"}, {"backend": "other"}):
            for task in (ranked, direct, no_seed):
                with pytest.raises(CurrentObservationReadError, match="graph_publication_scope_mismatch"):
                    run(task, SimpleNamespace(**(vars(current) | changed)))
        for task in (ranked, direct):
            state, stale = run(task, old)
            assert (state, stale.capability_state) == ("unavailable", "stale") and not stale.hits
            assert stale.provenance["stale_detail"] == "stale_expected_publication"
            for altered in altered_fields:
                state, stale = run(task, SimpleNamespace(**(vars(current) | altered)))
                assert (state, stale.capability_state) == ("unavailable", "stale") and not stale.hits
                assert stale.provenance["stale_detail"] == "stale_expected_publication"
            state, pinned = run(task, current)
            unpinned_state, unpinned = run(task)
            assert state == unpinned_state == "completed"
            assert pinned.hits and pinned.hits == unpinned.hits
            assert {hit.locator.source_relative_path for hit in pinned.hits} == {"shared/invoice.py"}
