"""Mixed-v1 binding identity and capture policy shared by evaluation adapters."""

from collections.abc import Sequence

from common_lore_index.graph.multi_source import graph_source_binding_id
from common_lore_index.retrieval.projection_policy import BodyProjectionPolicy, ResolvedBindingPolicy


MIXED_V1_GRAPH_ID = "mixed-v1"

MIXED_V1_BODY_BINDINGS = ("core", "companion")
MIXED_V1_BINDINGS = (*MIXED_V1_BODY_BINDINGS, "feeds", "mailbox")

def binding_id_for_alias(alias: str, graph_id: str = MIXED_V1_GRAPH_ID) -> str:
    """Compute the canonical bind1: identifier for a mixed-v1 binding alias."""
    return graph_source_binding_id(graph_id, alias)

MIXED_V1_BINDING_IDS: dict[str, str] = {
    alias: binding_id_for_alias(alias) for alias in MIXED_V1_BINDINGS
}

MIXED_V1_ALIAS_BY_BINDING_ID: dict[str, str] = {
    binding_id: alias for alias, binding_id in MIXED_V1_BINDING_IDS.items()
}

def build_mixed_v1_projection_policy(
    graph_id: str = MIXED_V1_GRAPH_ID,
    *,
    selected_aliases: Sequence[str] = MIXED_V1_BODY_BINDINGS,
) -> BodyProjectionPolicy:
    """Build the canonical W2 BodyProjectionPolicy for mixed-v1."""
    core_id = binding_id_for_alias("core", graph_id)
    companion_id = binding_id_for_alias("companion", graph_id)
    feeds_id = binding_id_for_alias("feeds", graph_id)
    mailbox_id = binding_id_for_alias("mailbox", graph_id)

    bindings = {
        core_id: ResolvedBindingPolicy(
            binding_id=core_id,
            alias="core",
            role="source",
            source_kind="folder",
            original_graph_privacy="public-dev",
            resolved_graph_privacy="public-dev",
            original_binding_privacy="public-dev",
            resolved_binding_privacy="public-dev",
            original_evidence_retention="full-authorized",
            resolved_evidence_retention="full-authorized",
        ),
        companion_id: ResolvedBindingPolicy(
            binding_id=companion_id,
            alias="companion",
            role="companion",
            source_kind="folder",
            original_graph_privacy="public-dev",
            resolved_graph_privacy="public-dev",
            original_binding_privacy="public-dev",
            resolved_binding_privacy="public-dev",
            original_evidence_retention="full-authorized",
            resolved_evidence_retention="full-authorized",
        ),
        feeds_id: ResolvedBindingPolicy(
            binding_id=feeds_id,
            alias="feeds",
            role="feeds",
            source_kind="folder",
            original_graph_privacy="public-dev",
            resolved_graph_privacy="public-dev",
            original_binding_privacy="public-dev",
            resolved_binding_privacy="public-dev",
            original_evidence_retention="metadata-only",
            resolved_evidence_retention="metadata-only",
        ),
        mailbox_id: ResolvedBindingPolicy(
            binding_id=mailbox_id,
            alias="mailbox",
            role="mailbox",
            source_kind="folder",
            original_graph_privacy="public-dev",
            resolved_graph_privacy="public-dev",
            original_binding_privacy="private-memory",
            resolved_binding_privacy="private-memory",
            original_evidence_retention="metadata-only",
            resolved_evidence_retention="metadata-only",
        ),
    }
    selected_ids = frozenset(binding_id_for_alias(a, graph_id) for a in selected_aliases)
    return BodyProjectionPolicy(
        graph_id=graph_id,
        selected_binding_ids=selected_ids,
        bindings=bindings,
    ).validate()
