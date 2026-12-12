"""Collect compact-context graph evidence without evaluation scoring."""

from dataclasses import dataclass
import time
from typing import Any

from common_lore_index.retrieval.context_assembly import ContextReadPort, build_compact_context
from common_lore_index.retrieval.context_budget import serialize_compact_json
from common_lore_index.retrieval.context_contracts import ContextRequest
from retrieval_supplement_primitives import require


@dataclass(frozen=True, slots=True)
class ContextGraphObservation:
    """Raw packet and measured delivery size, independent of grading."""

    packet: dict[str, Any]
    serialized_bytes: int
    elapsed_ms: int


def verify_current_literal_packet(request: ContextRequest, packet: dict[str, Any]) -> None:
    """Ensure a rankable literal observation carries only current, in-scope citations."""
    if request.mode != "current_literal_enumeration" or packet.get("status") not in {"complete", "partial"}:
        return
    require(packet.get("effective_mode") == request.mode, "context_literal_observation:mode")
    require(packet.get("neighbors") == [] and packet.get("relations") == [], "context_literal_observation:expansion")
    publication = packet.get("publication")
    require(isinstance(publication, dict) and publication.get("accepted_run_id") is not None,
            "context_literal_observation:publication")
    assert isinstance(publication, dict)
    items = packet.get("items")
    require(isinstance(items, list), "context_literal_observation:items")
    assert isinstance(items, list)
    for item in items:
        locations = item.get("locations") if isinstance(item, dict) else None
        require(isinstance(locations, list) and bool(locations), "context_literal_observation:locations")
        assert isinstance(locations, list)
        for location in locations:
            require(
                isinstance(location, dict)
                and location.get("publication_relation") == "accepted_run"
                and location.get("run_id") == publication["accepted_run_id"],
                "context_literal_observation:location_publication",
            )
            assert isinstance(location, dict)
            binding = location.get("source_binding_id")
            path = location.get("source_relative_path")
            require(isinstance(binding, str) and bool(binding) and isinstance(path, str) and bool(path),
                    "context_literal_observation:location_identity")
            assert isinstance(binding, str) and isinstance(path, str)
            require(not request.bindings or binding in request.bindings, "context_literal_observation:binding")
            prefixes = request.path_prefixes.get(binding, ())
            require(not prefixes or any(path == prefix.rstrip("/") or path.startswith(prefix.rstrip("/") + "/")
                                        for prefix in prefixes), "context_literal_observation:path_prefix")


def observe_context_graph(request: ContextRequest, adapter: ContextReadPort) -> ContextGraphObservation:
    """Run the selected graph query and measure the canonical packet."""
    started = time.monotonic()
    packet = build_compact_context(request, adapter)
    verify_current_literal_packet(request, packet)
    serialized_bytes = len(serialize_compact_json(packet))
    elapsed_ms = max(0, int((time.monotonic() - started) * 1000))
    return ContextGraphObservation(packet, serialized_bytes, elapsed_ms)
