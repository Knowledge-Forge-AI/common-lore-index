"""Graph request parameters shared by W4 calibration and projection."""

from typing import Protocol

from common_lore_index.retrieval.context_contracts import ContextRequest
from common_lore_index.retrieval.intent_policy import NavigationIntent


class ContextArmTask(Protocol):
    @property
    def query(self) -> str | None: ...
    @property
    def canonical_key(self) -> str | None: ...
    @property
    def mode(self) -> str: ...
    @property
    def intent(self) -> NavigationIntent: ...
    @property
    def kind(self) -> str | None: ...
    @property
    def budget_bytes(self) -> int: ...
    @property
    def expand_depth(self) -> int: ...


def context_graph_arm_request(arm: str, task: ContextArmTask, *, graph_id: str) -> ContextRequest:
    """Use the same query, filters, limits and expansion for each graph arm."""
    if arm.startswith("current_graph_navigation_"):
        return ContextRequest(
            graph_id=graph_id, mode="current_literal_enumeration", query=task.query,
            canonical_key=task.canonical_key, intent=None, budget_bytes=65536,
            max_items=16, expand_depth=0,
        )
    compact = arm.startswith("compact_context_")
    return ContextRequest(
        graph_id=graph_id, mode=task.mode, query=task.query, canonical_key=task.canonical_key,
        intent=task.intent, kinds=(task.kind,) if task.kind else (),
        budget_bytes=task.budget_bytes if compact else 65536,
        max_items=16, expand_depth=task.expand_depth if compact else 0,
    )
