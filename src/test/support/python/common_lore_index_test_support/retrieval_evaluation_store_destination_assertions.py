"""Generated mixed-v1 destination assertions kept outside shared readback."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
import sys

import pytest

from common_lore_index.ops.config_local import load_graph_registry_config_home
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.ops.lexical_service import build_graph_lexical_generation
from common_lore_index.retrieval.projection_build import CapturedTextProjection, build_captured_text_projection
from common_lore_index_test_support.postgres_harness import PostgresContainerDatabase
from common_lore_index_test_support.retrieval_evaluation_fixture import (
    MIXED_V1_GRAPH_ID, binding_id_for_alias, write_mixed_v1_postgres_home, write_mixed_v1_sqlite_home,
)
from common_lore_index_test_support.retrieval_evaluation_publication import (
    publish_and_load_postgres_corpus, publish_and_load_sqlite_corpus,
)
from common_lore_index_test_support.w5_generator_support import GeneratorFixtureReader
from retrieval_evaluation_fts import execute_postgres_native_fts_task
from retrieval_evaluation_mixed_native_delivery import native_command_sha256
from retrieval_evaluation_mixed_ranking import MixedNativeRoute, NativeLaunch
from retrieval_evaluation_mixed_request import MixedExecutionRequest
from retrieval_evaluation_mixed_schedule import ScheduledMixedRequest
from retrieval_evaluation_mixed_store_destination import MixedStoreDestination, resolve_mixed_store_destination
from retrieval_evaluation_mixed_store_route import MixedStoreRoute
from retrieval_evaluation_repetitions import TaskOutcome
from retrieval_evaluation_views import MaterializedNativeView, materialize_native_search_view
from retrieval_semantic_provenance import VerifiedPublicationPin
from retrieval_supplement_primitives import canonical_bytes, digest_bytes


def prove_mixed_store_refusals(
    arm: str, reference_arm: str, pin: VerifiedPublicationPin,
    projection: CapturedTextProjection, expected_projection_sha256: str,
) -> None:
    """Keep wrong-generation, wrong-backend and projection drift cases with readback support."""
    with pytest.raises(ValueError, match="mixed_store_destination:generation"):
        resolve_mixed_store_destination(arm, 2, pin)
    inverse = "postgresql" if pin.backend == "sqlite" else "sqlite"
    with pytest.raises(ValueError, match="mixed_store_destination:backend"):
        resolve_mixed_store_destination(f"current_graph_baseline:{inverse}", 1, pin)
    with pytest.raises(ValueError, match="mixed_store_destination:projection_identity"):
        resolve_mixed_store_destination(
            reference_arm, 1, pin, projection=replace(projection, candidate_id="substituted"),
            expected_projection_sha256=expected_projection_sha256,
        )
    changed = replace(projection, aggregate_input_bytes_read=projection.aggregate_input_bytes_read + 1)
    with pytest.raises(ValueError, match="mixed_store_destination:projection_anchor"):
        resolve_mixed_store_destination(
            reference_arm, 1, pin, projection=changed, expected_projection_sha256=expected_projection_sha256,
        )


def execute_bound_fts(
    request: MixedExecutionRequest, *, home: Path, destination: MixedStoreDestination,
) -> TaskOutcome:
    assert destination.lexical_generation_id is not None
    return execute_postgres_native_fts_task(
        request, home, expected_publication=destination.accepted_reference,
        expected_lexical_generation_id=destination.lexical_generation_id,
    )


def prove_fts_refuses_other_generation(
    request: MixedExecutionRequest, home: Path, destination: MixedStoreDestination,
) -> None:
    wrong = "lexgen1:" + "0" * 64
    assert destination.lexical_generation_id != wrong
    with pytest.raises(ValueError, match="postgres_native_fts:lexical_generation_changed"):
        execute_postgres_native_fts_task(
            request, home, expected_publication=destination.accepted_reference,
            expected_lexical_generation_id=wrong,
        )


_GENERATED_NATIVE_CHILD = """
from pathlib import Path
import sys
source = Path(sys.argv[1])
sys.path[:0] = [str(source / "tools"), str(source / "src/main/python")]
from retrieval_body_study_files import publish_member
from retrieval_evaluation_mixed_request import decode_mixed_execution_request
from retrieval_evaluation_native import execute_native_baseline_task
from retrieval_evaluation_views import MaterializedNativeView, materialize_native_search_view
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, strict_json

document = strict_json(bytes.fromhex(sys.argv[2]))
view = MaterializedNativeView(
    Path(document["root"]), tuple(document["paths"]),
    {key: tuple(value) for key, value in document["bindings"].items()},
    document["surfaces"], document["excluded"],
)
request = decode_mixed_execution_request(
    bytes.fromhex(sys.argv[3]), expected_sha256=sys.argv[4], destination_sha256=sys.argv[5],
)
state, envelope, elapsed, accounting = execute_native_baseline_task(request, view)
frame = canonical_bytes(envelope.to_dict(), ascii_only=True) + bytes((10,))
publish_member(Path(sys.argv[6]), "metadata.json", canonical_bytes({
    "request_sha256": sys.argv[4], "destination_sha256": sys.argv[5],
    "stdout_sha256": digest_bytes(frame), "state": state.value,
    "elapsed_ns": elapsed, "byte_accounting": accounting.to_dict(),
}))
sys.stdout.buffer.write(frame)
"""


def fixture_native_launch(
    metadata_root: Path, native_view: MaterializedNativeView, raw: bytes, destination: str,
) -> NativeLaunch:
    metadata_root.mkdir(mode=0o700)
    cwd = metadata_root.parent
    source_root = Path(__file__).resolve().parents[5]
    view_payload = canonical_bytes({
        "root": str(native_view.view_root), "paths": native_view.selected_relative_paths,
        "bindings": dict(native_view.path_to_binding), "surfaces": dict(native_view.path_to_surface),
        "excluded": dict(native_view.excluded_bindings),
    }).hex()
    argv = (
        sys.executable, "-I", "-B", "-c", _GENERATED_NATIVE_CHILD, str(source_root),
        view_payload, raw.hex(), digest_bytes(raw), destination, str(metadata_root),
    )
    return NativeLaunch(argv, cwd, metadata_root, native_command_sha256(argv, cwd), 10)



@contextmanager
def second_generation_routes(
    tmp_path: Path, work: Path, source: Path, primary_db: PostgresContainerDatabase,
) -> Iterator[tuple[dict[str, MixedStoreRoute], MixedNativeRoute]]:
    """Create a second current generation without advancing the first store pair."""
    aliases = ("core",)
    binding = binding_id_for_alias("core")
    db = primary_db.create_database("w2_rank_second_generation")
    try:
        pg_home = write_mixed_v1_postgres_home(
            tmp_path / "postgres-two", work, host=db.host, port=db.port, database=db.database,
            user=db.user, password=db.password, declared_aliases=aliases,
        )
        sqlite_home = write_mixed_v1_sqlite_home(tmp_path / "sqlite-two", work, declared_aliases=aliases)
        publish_and_load_postgres_corpus(pg_home, selected_aliases=aliases, psql_command=db.psql_command)
        publish_and_load_sqlite_corpus(sqlite_home, selected_aliases=aliases)
        source.write_text("# generation two\nclass SyntheticInvoice:\n    pass\n", encoding="utf-8")
        postgres = publish_and_load_postgres_corpus(pg_home, selected_aliases=aliases, psql_command=db.psql_command)
        sqlite = publish_and_load_sqlite_corpus(sqlite_home, selected_aliases=aliases)
        config = load_graph_registry_config_home(pg_home)
        assert isinstance(config, OpsConfig)
        assert build_graph_lexical_generation(
            config, MIXED_V1_GRAPH_ID, selected_binding_ids=(binding,), authorize_body=True,
        ).result == "published"

        stores: dict[str, MixedStoreRoute] = {}
        pins: dict[str, VerifiedPublicationPin] = {}
        for state in (sqlite, postgres):
            policy = replace(state.policy, bindings={binding: state.policy.bindings[binding]})
            pin = GeneratorFixtureReader(state, policy, state.backend, db.psql_command).read_pin()
            assert pin.generation == 2
            pins[state.backend] = pin
            arm = f"current_graph_baseline:{state.backend}"
            stores[arm] = MixedStoreRoute(arm, pin, state.home_root, psql_command=db.psql_command)
            projection = build_captured_text_projection(state.projection_inputs(), policy)
            arm = f"captured_projection_reference:{state.backend}"
            stores[arm] = MixedStoreRoute(
                arm, pin, state.home_root, projection=projection,
                expected_projection_sha256=digest_bytes(canonical_bytes(projection.to_dict())),
            )
        postgres_pin = pins["postgresql"]
        arm = "postgres_native_fts:postgresql"
        stores[arm] = MixedStoreRoute(arm, postgres_pin, pg_home)
        view = materialize_native_search_view(
            tmp_path / "native-two", manifest=postgres.manifest, bundle=postgres.bundle, store=postgres.store,
            policy=postgres.policy, selected_aliases=aliases,
        )
        witness = view.materialization_witness
        assert witness is not None

        def launch(entry: ScheduledMixedRequest, raw: bytes) -> NativeLaunch:
            return fixture_native_launch(tmp_path / f"native-positive-{entry.ordinal:03d}", view, raw, witness.witness_digest)

        yield stores, MixedNativeRoute(postgres_pin, view, postgres.projection_inputs(), postgres.policy, aliases, launch)
    finally:
        primary_db.psql_scalar('DROP DATABASE "w2_rank_second_generation";')
