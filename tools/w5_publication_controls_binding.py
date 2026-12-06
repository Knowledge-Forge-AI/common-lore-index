"""Authenticate the publication inputs independently of the role callback."""

from dataclasses import dataclass
from hashlib import sha256

from common_lore_index.ops.config_local import LocalSqliteConfig, local_graph_binding, sqlite_graph_database_path
from retrieval_body_study_files import read_member
from retrieval_public_text_study_catalog import StudyCatalog
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import digest_value, require_match
from retrieval_w5_matched_publications import full_policy_digest
from retrieval_w5_matched_rank_plan import PLAN_LIMIT, decode_plan_fields
from w5_retained_publication_runtime import PublicationRecipe

PUBLICATION_BINDING_MEMBER = "publication-binding.json"


def read_publication_binding(root, expected_sha256):
    """Read the control named by the independently pinned command wrapper."""
    return read_member(root, PUBLICATION_BINDING_MEMBER, max_bytes=PLAN_LIMIT,
                       expected_sha256="sha256:" + digest_value(expected_sha256))


def identity(row):
    return sha256(canonical_bytes(row)).hexdigest()


@dataclass(frozen=True, slots=True)
class PublicationControlBinding:
    role: str
    operator_decision_sha256: str
    evaluation_sha256: str
    rank_terminal_sha256: str | None
    recipe_sha256: str
    policy_sha256: str
    catalog_sha256: str
    sqlite_route_sha256: str
    sqlite_config_sha256: str


def measure_sqlite_route(config, graph_id, publication_root):
    require_match(type(config) is LocalSqliteConfig, "w5_publication_control_sqlite_type")
    graphs = tuple(graph for graph in config.graphs if graph.id == graph_id and graph.enabled)
    require_match(len(graphs) == 1, "w5_publication_control_sqlite_graph")
    graph = graphs[0]
    database = sqlite_graph_database_path(config, graph)
    require_match(publication_root.is_absolute() and publication_root.is_dir()
                  and publication_root.resolve(strict=True) == publication_root
                  and database.resolve() == database and database.is_relative_to(publication_root),
                  "w5_publication_control_sqlite_scope")
    binding = local_graph_binding(graph)
    return identity({"graph_id": binding.graph_id, "repository_identity": binding.repository_identity,
                     "database_path": database.as_posix()})


def verify_publication_controls(
    raw, *, expected_binding_sha256, role, operator_decision_sha256, evaluation_sha256, rank_terminal_sha256,
    recipe, policy, catalog, sqlite_config, publication_root,
):
    """Verify approved control bytes and the exact inputs that the callback returned."""
    require_match(sha256(raw).hexdigest() == digest_value(expected_binding_sha256), "w5_publication_controls_digest")
    binding = PublicationControlBinding(**decode_plan_fields(raw, PublicationControlBinding, "w5_publication_controls"))
    digest_value(binding.sqlite_config_sha256)
    require_match(role in ("rank", "grade") and binding.role == role
                  and (rank_terminal_sha256 is not None) == (role == "grade")
                  and digest_value(binding.operator_decision_sha256) == digest_value(operator_decision_sha256)
                  and digest_value(binding.evaluation_sha256) == digest_value(evaluation_sha256)
                  and (binding.rank_terminal_sha256 is None if rank_terminal_sha256 is None else
                       digest_value(binding.rank_terminal_sha256) == digest_value(rank_terminal_sha256)),
                  "w5_publication_controls_scope")
    require_match(type(recipe) is PublicationRecipe and type(catalog) is StudyCatalog, "w5_publication_controls_shape")
    recipe.verify(binding.recipe_sha256)
    require_match(full_policy_digest(policy) == digest_value(binding.policy_sha256), "w5_publication_controls_policy")
    require_match(identity(catalog.to_private_dict()) == digest_value(binding.catalog_sha256),
                  "w5_publication_controls_catalog")
    require_match(measure_sqlite_route(sqlite_config, recipe.sqlite_graph, publication_root)
                  == digest_value(binding.sqlite_route_sha256), "w5_publication_controls_sqlite_route")
    return binding
