"""Materialize typed publication controls from the admitted guest entry."""

from dataclasses import dataclass

from common_lore_index.ops.config_local import LocalSqliteConfig
from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy
from retrieval_public_text_study_catalog import StudyCatalog
from retrieval_w5_matched_rank_plan import decode_plan_fields
from w5_publication_catalog_loader import load_publication_catalog
from w5_publication_controls_binding import PublicationControlBinding, read_publication_binding, verify_publication_controls
from w5_publication_policy_loader import load_publication_policy
from w5_publication_route_loader import load_publication_route
from w5_retained_publication_runtime import PublicationRecipe


@dataclass(frozen=True, slots=True)
class GuestPublicationControls:
    recipe: PublicationRecipe
    sqlite_config: LocalSqliteConfig
    policy: BodyProjectionPolicy
    catalog: StudyCatalog
    binding: PublicationControlBinding


def load_guest_publication_controls(
    controls, publications, *, role, rank_plan, operator_decision_sha256, rank_terminal_sha256, entry_policy,
):
    """Verify role controls against the authenticated entry and approved plan."""
    pin = entry_policy.publication_binding_sha256
    raw = read_publication_binding(controls, pin)
    recorded = PublicationControlBinding(**decode_plan_fields(raw, PublicationControlBinding, "w5_publication_controls"))
    recipe, sqlite_config = load_publication_route(
        controls, publications, binding_sha256=pin, role=role, recipe_sha256=rank_plan.runtime.publication_recipe_sha256,
    )
    policy = load_publication_policy(controls, recorded.policy_sha256)
    catalog = load_publication_catalog(controls, recorded.catalog_sha256)
    binding = verify_publication_controls(
        raw, expected_binding_sha256=pin, role=role, operator_decision_sha256=operator_decision_sha256,
        evaluation_sha256=rank_plan.commitment.evaluation_sha256, rank_terminal_sha256=rank_terminal_sha256,
        recipe=recipe, policy=policy, catalog=catalog, sqlite_config=sqlite_config, publication_root=publications,
    )
    return GuestPublicationControls(recipe, sqlite_config, policy, catalog, binding)
