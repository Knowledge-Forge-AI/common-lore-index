"""Project synthetic matched exact-vector rows without constructing a graded task."""
from collections.abc import Mapping, Sequence
from typing import Any

from common_lore_index.retrieval.query_contracts import QueryMode
from common_lore_index.storage.semantic_candidates import digest_json
from retrieval_public_text_contracts import PrivateMarkerScope
from retrieval_public_text_descriptors import PublicTextPreparation
from retrieval_public_text_fusion import _descriptor_map, _project_bound_rows, _verified_vector_arm
from retrieval_public_text_response import ArmSeal
from retrieval_semantic_fusion import AdmittedArmObservation
from retrieval_w5_matched_attempt import SlotPlan
from retrieval_w5_matched_design import DRY_COHORT, Arm, Slot
from retrieval_w5_matched_inputs import MatchedInput, require_match
from retrieval_w5_matched_publications import MatchedPublications, ObservedPublication, refusal_for
from retrieval_w5_matched_vector_read import MatchedVectorRead, _issue_vector_read


def read_synthetic_exact_arm(
    plan: SlotPlan, publications: MatchedPublications, rows: Sequence[Mapping[str, Any]], *,
    preparation: PublicTextPreparation, seal: ArmSeal, scope: PrivateMarkerScope, observed: ObservedPublication,
) -> MatchedVectorRead:
    """Issue the current slot's projected arm together with its observed publication."""
    arm = project_synthetic_exact_arm(plan, publications, rows, preparation=preparation, seal=seal, scope=scope)
    return _issue_vector_read(plan, publications, arm, observed)


def project_synthetic_exact_arm(
    plan: SlotPlan, publications: MatchedPublications, rows: Sequence[Mapping[str, Any]], *,
    preparation: PublicTextPreparation, seal: ArmSeal, scope: PrivateMarkerScope,
) -> AdmittedArmObservation:
    """Keep the sealed evaluation cohort outside the synthetic projection route."""
    require_match(type(publications) is MatchedPublications, "synthetic_vector_custody")
    inputs = publications.inputs
    require_match(
        type(inputs) is MatchedInput and publications.is_factory_issued() and inputs.is_factory_issued()
        and inputs.commitment.cohort == DRY_COHORT, "synthetic_vector_custody",
    )
    require_match(type(plan) is SlotPlan, "synthetic_vector_slot")
    slot = plan.slot
    require_match(type(slot) is Slot and slot.arm is Arm.FUSION and slot in inputs.slots, "synthetic_vector_slot")
    task = inputs.tasks[slot.ordinal - 1]
    require_match(
        plan.task is task and plan.refusal_code is None and plan.lexical_request is None
        and task.mode == QueryMode.RANKED_DISCOVERY.value and refusal_for(task, slot.arm) is None,
        "synthetic_vector_task",
    )
    pin = publications.postgres
    selected = tuple(publications.binding_ids[alias] for alias in task.bindings)
    require_match(
        selected == plan.selected_binding_ids and bool(selected)
        and all(binding in pin.admitted_public_bindings and binding not in pin.denied_bindings
                for binding in selected),
        "synthetic_vector_bindings",
    )
    publications.revalidate(Arm.FUSION)
    request_id = f"matched-{slot.ordinal:02}"
    request_digest = str(digest_json({
        "schema": "cloe-w5-synthetic-vector-projection-v1",
        "evaluator": inputs.commitment.evaluation_sha256,
        "case": slot.ordinal,
        "graph": pin.graph_id,
        "bindings": list(selected),
        "mode": task.mode,
    }))
    descriptors = _descriptor_map(preparation, seal, pin, scope)
    projection = _project_bound_rows(
        rows, preparation=preparation, descriptors=descriptors, seal=seal, pin=pin, scope=scope,
        task_id=request_id, task_sha256=request_digest, selected=selected,
    )
    require_match(
        all(hit.file_key() in publications.inventory for hit, _, _ in projection.hits),
        "synthetic_vector_hit_inventory",
    )
    publications.revalidate(Arm.FUSION)
    return _verified_vector_arm("exact_vector", projection, pin=pin, seal=seal)
