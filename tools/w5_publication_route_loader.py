"""Load the retained publication recipe and verify the resulting Local route."""

from common_lore_index.ops.config_local import build_local_sqlite_config_from_payload
from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_rank_plan import PLAN_LIMIT, decode_plan_fields
from w5_publication_controls_binding import (
    PublicationControlBinding, measure_sqlite_route, read_publication_binding,
)
from w5_retained_publication_runtime import PublicationRecipe


RECIPE_MEMBER = "publication-recipe.json"
SQLITE_CONFIG_MEMBER = "publication-sqlite.json"


def load_publication_route(controls, publication_root, *, binding_sha256, role, recipe_sha256):
    """Authenticate the recipe and effective SQLite route without opening a store."""
    binding = PublicationControlBinding(**decode_plan_fields(
        read_publication_binding(controls, binding_sha256), PublicationControlBinding, "w5_publication_controls",
    ))
    require_match(role in ("rank", "grade") and binding.role == role, "w5_publication_route_role")
    require_match(digest_value(binding.recipe_sha256) == digest_value(recipe_sha256),
                  "w5_publication_route_recipe_pin")
    recipe_raw = read_member(
        controls, RECIPE_MEMBER, max_bytes=PLAN_LIMIT, expected_sha256="sha256:" + digest_value(recipe_sha256),
    )
    recipe = PublicationRecipe(**decode_plan_fields(recipe_raw, PublicationRecipe, "w5_publication_recipe"))
    require_match(all(type(value) is str and value for value in (recipe.sqlite_graph, recipe.postgres_graph)),
                  "w5_publication_route_graph_shape")
    digest_value(recipe.sqlite_result_sha256)
    digest_value(recipe.postgres_result_sha256)
    config_raw = read_member(controls, SQLITE_CONFIG_MEMBER, max_bytes=PLAN_LIMIT,
                             expected_sha256="sha256:" + digest_value(binding.sqlite_config_sha256))
    payload = strict_json(config_raw, maximum_bytes=PLAN_LIMIT)
    require_match(type(payload) is dict and canonical_bytes(payload) == config_raw,
                  "w5_publication_route_config_wire")
    config = build_local_sqlite_config_from_payload(
        payload, config_path=str(controls / SQLITE_CONFIG_MEMBER), config_home=str(publication_root / "sqlite-local"),
        config_files=(SQLITE_CONFIG_MEMBER,),
    )
    require_match(measure_sqlite_route(config, recipe.sqlite_graph, publication_root)
                  == digest_value(binding.sqlite_route_sha256), "w5_publication_route_sqlite_pin")
    return recipe, config
