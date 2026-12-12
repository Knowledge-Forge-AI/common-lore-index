"""Create the W4 execution request projection on the catalog custodian side."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass

from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin
from retrieval_evaluation_context_arm_request import context_graph_arm_request
from retrieval_evaluation_context_custodian_catalog import load_pinned_context_tasks
from retrieval_evaluation_context_projection_manifest import context_projection_manifest
from retrieval_evaluation_context_request import SCHEMA as REQUEST_SCHEMA, _GRAPH_ARMS, _NATIVE_ARM
from retrieval_evaluation_context_schedule import (
    SCHEMA as SCHEDULE_SCHEMA, ScheduledContextRequest, decode_context_execution_schedule,
    decode_scheduled_context_request, iter_context_schedule_slots,
)
from retrieval_supplement_primitives import canonical_bytes, digest_bytes, require, safe_id

@dataclass(frozen=True, slots=True)
class GraphRequestDestination:
    """Graph scope and publication measured by the activation owner."""

    backend: str
    graph_id: str
    binding_ids: tuple[str, ...]
    publication: ExpectedPublicationPin


@dataclass(frozen=True, slots=True)
class NativeRequestDestination:
    """Scope and manifest identity of the separately verified native view."""

    graph_id: str
    binding_ids: tuple[str, ...]
    view_sha256: str


@dataclass(frozen=True, slots=True)
class ContextRequestProjection:
    manifest: bytes
    schedule: bytes
    members: tuple[tuple[str, bytes], ...]

    @property
    def sha256(self) -> str:
        return digest_bytes(self.manifest)


def project_context_requests(
    catalog_raw: bytes,
    *,
    expected_catalog_sha256: str,
    expected_case_ids: Sequence[str],
    attempt_id: str,
    graphs: Mapping[str, GraphRequestDestination],
    native: NativeRequestDestination,
) -> ContextRequestProjection:
    """Produce only the exact 210 query members and their digest-bound schedule."""
    tasks = {
        task.task_id: task for task in load_pinned_context_tasks(
            catalog_raw, expected_catalog_sha256=expected_catalog_sha256, expected_case_ids=expected_case_ids,
        )
    }
    attempt = safe_id(attempt_id, "context_projection_attempt")
    require(set(graphs) == {"sqlite", "postgresql"}, "context_projection:graph_backends")
    require(all(key == target.backend for key, target in graphs.items()), "context_projection:graph_backend")
    entries = []
    members = []
    for ordinal, slot in enumerate(iter_context_schedule_slots(expected_case_ids)):
        task = tasks[slot.case_id]
        scope: dict[str, object]
        request: dict[str, object]
        if slot.arm == _NATIVE_ARM:
            graph_id, bindings = native.graph_id, native.binding_ids
            scope = {"view_sha256": native.view_sha256}
            request = {"mode": task.mode, "query": task.query, "expand_depth": task.expand_depth}
        else:
            destination = graphs[_GRAPH_ARMS[slot.arm]]
            graph_id, bindings = destination.graph_id, destination.binding_ids
            scope = {"expected_publication": destination.publication.to_dict()}
            graph_request = context_graph_arm_request(slot.arm, task, graph_id=graph_id)
            request = {
                "mode": graph_request.mode, "query": graph_request.query, "canonical_key": graph_request.canonical_key,
                "intent": graph_request.intent, "kinds": graph_request.kinds, "budget_bytes": graph_request.budget_bytes,
                "expand_depth": graph_request.expand_depth,
            }
        raw = canonical_bytes({
            "schema": REQUEST_SCHEMA, **asdict(slot), "graph_id": graph_id,
            "bindings": bindings, "scope": scope, "request": request,
        })
        entry = ScheduledContextRequest(ordinal, slot, digest_bytes(raw))
        decode_scheduled_context_request(entry, raw)
        entries.append(asdict(slot) | {"request_sha256": entry.request_sha256})
        members.append((entry.request_member, raw))
    schedule = canonical_bytes({"schema": SCHEDULE_SCHEMA, "attempt_id": attempt, "entries": entries})
    schedule_sha256 = digest_bytes(schedule)
    decode_context_execution_schedule(
        schedule, expected_sha256=schedule_sha256, expected_attempt_id=attempt, expected_case_ids=expected_case_ids,
    )
    return ContextRequestProjection(
        context_projection_manifest(schedule, attempt_id=attempt, catalog_sha256=expected_catalog_sha256),
        schedule, tuple(members),
    )
