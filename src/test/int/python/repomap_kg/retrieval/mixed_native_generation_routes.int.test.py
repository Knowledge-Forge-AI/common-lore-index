"""Verify mixed-v1 destinations against two independently current fixture stores."""

from dataclasses import replace
from pathlib import Path

import pytest

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_service import build_graph_lexical_generation
from common_lore_index_test_support.postgres_harness import PostgresContainerDatabase, temporary_postgres
from common_lore_index_test_support.retrieval_evaluation_fixture import (
    MIXED_V1_GRAPH_ID, binding_id_for_alias, write_mixed_v1_postgres_home,
)
from common_lore_index_test_support.retrieval_evaluation_publication import (
    PublishedCorpusState, publish_and_load_postgres_corpus,
)
from common_lore_index_test_support.w5_generator_support import GeneratorFixtureReader
from retrieval_evaluation_mixed_native_destination import resolve_mixed_native_destination
from retrieval_evaluation_mixed_request import MixedExecutionRequest
from retrieval_evaluation_mixed_store_route import MixedStoreRoute
from retrieval_evaluation_views import materialize_native_search_view

_ALIASES = ("core",)
_FTS_ARM = "postgres_native_fts:postgresql"


def _write_home(path: Path, work: Path, database: PostgresContainerDatabase) -> Path:
    return write_mixed_v1_postgres_home(
        path, work, host=database.host, port=database.port, database=database.database,
        user=database.user, password=database.password, declared_aliases=_ALIASES,
    )


def _pin(published: PublishedCorpusState, command: str):
    binding = binding_id_for_alias("core")
    policy = replace(published.policy, bindings={binding: published.policy.bindings[binding]})
    return GeneratorFixtureReader(published, policy, "postgresql", command).read_pin()


def _publish_lexical(home: Path) -> None:
    config = load_graph_registry_config_home(home)
    assert isinstance(config, OpsConfig)
    assert build_graph_lexical_generation(
        config, MIXED_V1_GRAPH_ID, selected_binding_ids=(binding_id_for_alias("core"),), authorize_body=True,
    ).result == "published"


def _materialize(root: Path, published: PublishedCorpusState):
    return materialize_native_search_view(
        root, manifest=published.manifest, bundle=published.bundle, store=published.store,
        policy=published.policy, selected_aliases=_ALIASES,
    )


def test_mixed_destinations_keep_two_generations_current_in_disposable_stores(tmp_path: Path) -> None:
    work = tmp_path / "working"
    source = work / "core/shared/invoice.py"
    source.parent.mkdir(parents=True)
    source.write_text("class OriginalInvoice:\n    pass\n", encoding="utf-8")

    with temporary_postgres() as first_db:
        second_db = first_db.create_database("w2_native_generation_two")
        try:
            first_home = _write_home(tmp_path / "first", work, first_db)
            second_home = _write_home(tmp_path / "second", work, second_db)
            first = publish_and_load_postgres_corpus(first_home, psql_command=first_db.psql_command)
            initial = publish_and_load_postgres_corpus(second_home, psql_command=second_db.psql_command)
            assert first.accepted_reference.accepted_generation == initial.accepted_reference.accepted_generation == 1
            second_initial_pin = _pin(initial, second_db.psql_command)
            first_pin = _pin(first, first_db.psql_command)
            _publish_lexical(first_home)
            first_view = _materialize(tmp_path / "first-view", first)

            source.write_text("class RevisedInvoice:\n    pass\n", encoding="utf-8")
            second = publish_and_load_postgres_corpus(second_home, psql_command=second_db.psql_command)
            _publish_lexical(second_home)
            second_pin = _pin(second, second_db.psql_command)
            assert (first_pin.generation, second_pin.generation) == (1, 2)
            second_view = _materialize(tmp_path / "second-view", second)

            first_destination = resolve_mixed_native_destination(
                1, first_pin, first_view, inputs=first.projection_inputs(),
                policy=first.policy, selected_aliases=_ALIASES,
            )
            second_destination = resolve_mixed_native_destination(
                2, second_pin, second_view, inputs=second.projection_inputs(),
                policy=second.policy, selected_aliases=_ALIASES,
            )
            assert first_destination != second_destination
            first_route = MixedStoreRoute(_FTS_ARM, first_pin, first_home)
            second_route = MixedStoreRoute(_FTS_ARM, second_pin, second_home)
            first_fts = first_route.destination(1)
            second_fts = second_route.destination(2)
            assert first_fts.lexical_generation_id != second_fts.lexical_generation_id
            assert first_fts.sha256 != second_fts.sha256
            request = MixedExecutionRequest(
                task_id="generated-invoice", arm=_FTS_ARM, repetition=1, graph_id=MIXED_V1_GRAPH_ID,
                generation=1, selected_bindings=_ALIASES, source_path_prefix=None,
                requested_mode="literal_captured_text", intended_match_surface="captured_text",
                question="Find the generated invoice.", permitted_query_plan={"query": "OriginalInvoice"},
                destination_sha256=first_fts.sha256,
            )
            for route, matched, expected_generation_id in (
                (first_route, request, first_fts.lexical_generation_id),
                (second_route, replace(request, generation=2, permitted_query_plan={"query": "RevisedInvoice"},
                                       destination_sha256=second_fts.sha256), second_fts.lexical_generation_id),
            ):
                state, envelope, _, _ = route.execute(matched)
                assert state == "completed" and envelope.hits[0].locator.source_relative_path == "shared/invoice.py"
                assert envelope.provenance["lexical_generation_id"] == expected_generation_id
            with pytest.raises(ValueError, match="mixed_store_route:destination_changed"):
                second_route.execute(replace(request, generation=2))

            with pytest.raises(ValueError, match="mixed_native_destination:generation"):
                resolve_mixed_native_destination(
                    1, second_pin, second_view, inputs=second.projection_inputs(),
                    policy=second.policy, selected_aliases=_ALIASES,
                )
            with pytest.raises(ValueError, match="mixed_native_destination:publication"):
                resolve_mixed_native_destination(
                    2, second_pin, first_view, inputs=first.projection_inputs(),
                    policy=first.policy, selected_aliases=_ALIASES,
                )
            with pytest.raises(ValueError, match="native_witness_mismatch"):
                resolve_mixed_native_destination(
                    2, second_pin, first_view, inputs=second.projection_inputs(),
                    policy=second.policy, selected_aliases=_ALIASES,
                )
            with pytest.raises(ValueError, match="stale_publication_receipt"):
                second_initial_pin.revalidate_current()
        finally:
            first_db.psql_scalar('DROP DATABASE "w2_native_generation_two";')
