"""Prepare the grader's publication pair through the retired-rank observer."""

from hashlib import sha256

from retrieval_evaluation_views import materialize_native_search_view
from retrieval_public_text_study_catalog import StudyCatalog
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import digest_value, load_matched_input, require_match
from retrieval_w5_matched_launch import EVALUATOR_MEMBER, MatchedLaunchPlan
from retrieval_w5_matched_observer import config_bytes
from retrieval_w5_matched_postgres import bind_matched_postgres
from retrieval_w5_matched_publications import bind_matched_publications, full_policy_digest, read_native_capture
from w5_retained_publication_runtime import PublicationRecipe, bind_retained_postgres, bind_retained_sqlite


def bind_grade_prepare_observer(
    *, plan, expected_plan_sha256, recipe, expected_recipe_sha256, sqlite_config,
    policy, expected_policy_sha256, catalog, expected_catalog_sha256, check_owner,
):
    """Bind accepted controls before allowing the entry to open a grade readback."""
    require_match(type(plan) is MatchedLaunchPlan and plan.split_runtime is not None
                  and plan.identity() == digest_value(expected_plan_sha256), "w5_grade_publication_plan")
    split = plan.split_runtime
    require_match(type(recipe) is PublicationRecipe, "w5_grade_publication_recipe")
    recipe.verify(expected_recipe_sha256)
    require_match(full_policy_digest(policy) == digest_value(expected_policy_sha256), "w5_grade_publication_policy")
    require_match(type(catalog) is StudyCatalog and catalog.names.owner not in (split.rank.login, split.grade.login)
                  and sha256(canonical_bytes(catalog.to_private_dict())).hexdigest() == digest_value(expected_catalog_sha256),
                  "w5_grade_publication_catalog")

    def prepare(scratch, publications, evaluator, config):
        check_owner()
        require_match(config_bytes(config) == "sha256:" + split.grade.configuration_sha256,
                      "w5_grade_publication_config")
        inputs = load_matched_input(evaluator, EVALUATOR_MEMBER, plan.commitment)
        sqlite_spool, pg_spool = scratch / "sqlite-spool", scratch / "postgres-spool"
        for spool in (sqlite_spool, pg_spool):
            spool.mkdir(mode=0o700)
        sqlite, projection = bind_retained_sqlite(recipe, approved_recipe_sha256=expected_recipe_sha256,
                                                  config=sqlite_config, publication_root=publications,
                                                  spool=sqlite_spool, policy=policy)
        pg_pin, _ = bind_retained_postgres(recipe, approved_recipe_sha256=expected_recipe_sha256, config=config,
                                           publication_root=publications, spool=pg_spool, policy=policy,
                                           authority=split, catalog=catalog, grade=True)
        observer = bind_matched_postgres(config, pin=pg_pin, policy=policy, study_catalog=catalog,
                                         catalog_observer_role=split.grade.login, retired_rank_role=split.rank.login)
        view = materialize_native_search_view(
            scratch / "native", manifest=projection.manifest, bundle=projection.bundle, store=projection.store,
            policy=policy, selected_aliases=inputs.public_bindings, include_extracted_metadata_for_non_body=False,
        )

        def read_sqlite():
            check_owner()
            return read_native_capture(view, sqlite, policy)

        pair = bind_matched_publications(inputs, sqlite=sqlite, postgres=pg_pin, sqlite_policy=policy,
                                          postgres_policy=policy, expected_policy_sha256=expected_policy_sha256,
                                          read_sqlite_capture=read_sqlite, read_postgres_capture=observer)
        pair.require_postgres_reader(observer)
        check_owner()
        return pair, observer

    return prepare
