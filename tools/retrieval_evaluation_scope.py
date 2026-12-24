"""Literal evaluator path scopes, preserving a caller's directory-only suffix."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from common_lore_index.retrieval.lexical_policy import normalize_lexical_path_prefix


W3_DEFAULT_ARMS: tuple[str, ...] = (
    "native_tools_baseline",
    "current_graph_baseline:sqlite",
    "current_graph_baseline:postgresql",
    "captured_projection_reference:sqlite",
    "captured_projection_reference:postgresql",
    "postgres_native_fts:postgresql",
)


@dataclass(frozen=True, slots=True)
class EvaluationPathPrefix:
    raw: str
    canonical: str
    descendants_only: bool

    def matches(self, relative_path: str) -> bool:
        return relative_path.startswith(self.canonical + "/") or (
            not self.descendants_only and relative_path == self.canonical
        )


def evaluation_path_prefix(value: str | None) -> EvaluationPathPrefix | None:
    """Admit canonical segments or exactly one trailing directory separator."""
    if value is None:
        return None
    if type(value) is not str:
        raise ValueError("evaluation source prefix must be text")
    canonical = normalize_lexical_path_prefix(value)
    if value not in (canonical, canonical + "/"):
        raise ValueError("evaluation source prefix must preserve literal segments")
    return EvaluationPathPrefix(value, canonical, value.endswith("/"))


def source_path_matches_prefix(relative_path: str, prefix: str | None) -> bool:
    scope = evaluation_path_prefix(prefix)
    return scope is None or scope.matches(relative_path)


class EvaluationQueryRequest(Protocol):
    """Query-only execution shape shared by the mixed-v1 observation adapters."""

    @property
    def graph_id(self) -> str: ...
    @property
    def selected_bindings(self) -> tuple[str, ...]: ...
    @property
    def source_path_prefix(self) -> str | None: ...
    @property
    def requested_mode(self) -> str: ...
    @property
    def intended_match_surface(self) -> str: ...
    @property
    def permitted_query_plan(self) -> Mapping[str, Any]: ...


class NativeEvaluationRequest(EvaluationQueryRequest, Protocol):
    """Native baseline adds input text and an opaque task identity."""

    @property
    def task_id(self) -> str: ...
    @property
    def question(self) -> str: ...
