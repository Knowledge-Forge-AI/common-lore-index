"""Open the retained stores and verify a worker result inside the rank role."""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, cast

from common_lore_index.ops.config_local import LocalSqliteConfig
from common_lore_index.ops.config_records import OpsConfig
from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from retrieval_evaluation_views import materialize_native_search_view
from retrieval_public_text_contracts import PrivateMarkerScope, require_scope
from retrieval_public_text_sources import closure_identity
from retrieval_public_text_study_catalog import StudyCatalog
from retrieval_semantic_provenance import AcceptedStoreReadback, verify_publication_provenance_from_adapter
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_baselines import attest_matched_baselines
from retrieval_w5_matched_inputs import MatchedInput, digest_value, require_match
from retrieval_w5_matched_launch import MatchedLaunchPlan, MatchedRankingRuntime
from retrieval_w5_matched_postgres import MatchedPostgres
from retrieval_w5_matched_publications import (
    bind_matched_provisioning, bind_matched_publications, full_policy_digest, read_native_capture,
)
from retrieval_w5_publication_readback import read_postgres_matched_accepted_publication
from w5_matched_admission_bytes import expected_matched_worker_admission_sha256
from w5_native_entry_base import ATTEMPT, PUBLICATIONS, WORKER_EXCHANGE
from w5_native_rank_worker import bind_worker_ranking_runtime, publish_worker_request, read_worker_response
from w5_rank_public_text_readback import prepare_rank_public_text
from w5_retained_publication_runtime import PublicationRecipe, bind_retained_sqlite, retained_inputs

if TYPE_CHECKING:
    from w5_role_sources.rank.retrieval_w5_matched_postgres import bind_matched_postgres
    from w5_role_sources.rank.w5_retained_publication_runtime import RankPublicationObserver
else:
    # The generated rank capsule projects these two rank variants into its tools root.
    from retrieval_w5_matched_postgres import bind_matched_postgres
    from w5_retained_publication_runtime import RankPublicationObserver


@contextmanager
def open_live_rank_runtime(
    inputs: MatchedInput, *, plan: MatchedLaunchPlan, approved_plan_sha256: str,
    sqlite_config: LocalSqliteConfig, postgres_config: OpsConfig, recipe: PublicationRecipe, approved_recipe_sha256: str,
    policy: BodyProjectionPolicy, approved_policy_sha256: str, catalog: StudyCatalog, approved_catalog_sha256: str,
    scope: PrivateMarkerScope,
    attempt_id: str, source_closure: Mapping[str, str], check_owner: Callable[[], None], check_worker_cleanup: Callable,
) -> Iterator[MatchedRankingRuntime]:
    """Prepare, authenticate and bind a live ranking runtime under the verified role."""
    require_match(type(plan) is MatchedLaunchPlan and plan.split_runtime is not None
                  and plan.identity() == digest_value(approved_plan_sha256)
                  and type(inputs) is MatchedInput and inputs.is_factory_issued() and inputs.commitment == plan.commitment,
                  "w5_rank_runtime_plan")
    assert plan.split_runtime is not None
    authority = plan.split_runtime.rank
    require_match(type(catalog) is StudyCatalog and catalog.names.owner != authority.login
                  and sha256(canonical_bytes(catalog.to_private_dict())).hexdigest() == digest_value(approved_catalog_sha256),
                  "w5_rank_runtime_catalog")
    require_match(full_policy_digest(policy) == digest_value(approved_policy_sha256), "w5_rank_runtime_policy")
    scope = require_scope(scope)
    bound_sources = dict(source_closure)
    require_match(closure_identity("worker", bound_sources) == "sha256:" + plan.runtime.worker_source_sha256,
                  "w5_rank_runtime_worker_source")
    require_match(type(recipe) is PublicationRecipe, "w5_rank_runtime_recipe")
    recipe.verify(approved_recipe_sha256)
    check_owner()
    generated_study_owner = catalog.names.owner if plan.mode == "synthetic" else None
    observer = RankPublicationObserver(authority, generated_text_study_owner=generated_study_owner)
    with TemporaryDirectory(prefix="rank-runtime-", dir=ATTEMPT) as directory:
        work = Path(directory)
        sqlite_spool, pg_spool = work / "sqlite-spool", work / "postgres-spool"
        for spool in (sqlite_spool, pg_spool):
            spool.mkdir(mode=0o700)
        sqlite, projection = bind_retained_sqlite(
            recipe, approved_recipe_sha256=approved_recipe_sha256, config=sqlite_config,
            publication_root=PUBLICATIONS, spool=sqlite_spool, policy=policy,
        )
        view = materialize_native_search_view(
            work / "native", manifest=projection.manifest, bundle=projection.bundle, store=projection.store,
            policy=policy, selected_aliases=inputs.public_bindings, include_extracted_metadata_for_non_body=False,
        )

        def readback():
            check_owner()
            accepted, receipt, mapping = read_postgres_matched_accepted_publication(
                postgres_config, recipe.postgres_graph, observer=observer,
            )
            retained = retained_inputs(
                PUBLICATIONS / "postgres-attempts", pg_spool, accepted, receipt, recipe.postgres_result_sha256,
            )
            check_owner()
            return AcceptedStoreReadback(recipe.postgres_graph, str(accepted.repository_id), "postgresql",
                                         mapping, receipt, retained)

        pg_pin = verify_publication_provenance_from_adapter(readback, policy=policy)
        rank_postgres = bind_matched_postgres(
            postgres_config, pin=pg_pin, policy=policy, study_catalog=catalog,
            generated_rank_login=authority.login if plan.mode == "synthetic" else None,
        )
        # The capsule maps the rank variant onto the flat module used by the consumers.
        postgres = cast(MatchedPostgres, rank_postgres)

        def native_readback():
            return read_native_capture(view, sqlite, policy)

        sources = {
            "sqlite": sqlite, "postgres": pg_pin, "sqlite_policy": policy, "postgres_policy": policy,
            "expected_policy_sha256": approved_policy_sha256,
            "read_sqlite_capture": native_readback, "read_postgres_capture": postgres,
        }
        capture = bind_matched_provisioning(inputs, **sources)
        preparation = prepare_rank_public_text(
            postgres_config, pin=pg_pin, observer=observer, readback_adapter=readback, policy=policy, scope=scope,
        )
        check_owner()
        exchange = publish_worker_request(
            plan, approved_plan_sha256=approved_plan_sha256, capture=capture, preparation=preparation,
            scope=scope, attempt_id=attempt_id, source_closure=bound_sources, scratch=WORKER_EXCHANGE,
        )
        expected_admission = expected_matched_worker_admission_sha256(
            plan, approved_plan_sha256=approved_plan_sha256, request_raw=exchange.request_raw,
            expected_request_sha256=exchange.ready.request_sha256, worker_source_closure=bound_sources,
        )
        response = read_worker_response(
            plan, exchange, approved_plan_sha256=approved_plan_sha256, expected_request=exchange.request_raw,
            expected_admission_sha256=expected_admission,
        )
        check_owner()
        check_worker_cleanup(response)
        check_owner()
        result = bind_worker_ranking_runtime(
            plan, approved_plan_sha256=approved_plan_sha256, capture=capture, postgres=postgres, catalog=catalog,
            preparation=preparation, scope=scope, response=response, expected_request_sha256=exchange.ready.request_sha256,
            expected_admission_sha256=expected_admission, check_owner=check_owner,
            rebind_ranking=lambda: bind_matched_publications(inputs, **sources),
            attest_baselines=lambda pair: attest_matched_baselines(pair, view, postgres),
        )
        yield result
        check_owner()
