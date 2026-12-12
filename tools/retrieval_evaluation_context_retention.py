"""Grade case-specific graph retention without returning locations or queries."""

from collections.abc import Mapping, Sequence
from typing import Any

from common_lore_index.retrieval.intent_ranking import CANONICAL_KEY_ORDER_VERSION
from retrieval_evaluation_context_catalog import ContextGoldTarget
from retrieval_evaluation_context_grading import returned_graph_locators
from retrieval_evaluation_context_retention_outcome import ContextRetentionEvidence, RetentionOutcome
from retrieval_supplement_primitives import safe_relative_path

_TOP_TIERS = ("exactness_tier", "affinity_tier", "match_class_tier")
_TIED_OMISSION = "ambiguous_alternative_omitted_by_budget"

type _Identity = tuple[str, str, str]


def _expected_identities(targets: Sequence[ContextGoldTarget]) -> set[_Identity]:
    return {
        (target.canonical_key, target.source_binding_id, safe_relative_path(target.source_relative_path))
        for target in (item.validate() for item in targets)
    }


def _packet_identities(packet: Mapping[str, Any]) -> set[_Identity]:
    return {
        (locator.canonical_key, locator.binding_id, locator.source_relative_path)
        for locator in returned_graph_locators(packet)
        if locator.canonical_key is not None
    }


def _signature(item: Mapping[str, Any]) -> tuple[int, ...] | None:
    tiers = item.get("rank_tiers")
    if not isinstance(tiers, dict):
        return None
    signature: list[int] = []
    for name in _TOP_TIERS:
        value = tiers.get(name)
        if type(value) is not int:
            return None
        signature.append(value)
    return tuple(signature)


def _ambiguity_retention(packet: Mapping[str, Any], expected: set[_Identity]) -> RetentionOutcome:
    ordering = packet.get("ordering")
    if packet.get("requested_mode") == "current_literal_enumeration" or (
        isinstance(ordering, dict) and ordering.get("ordering_policy_version") == CANONICAL_KEY_ORDER_VERSION
    ):
        return RetentionOutcome.UNAVAILABLE
    disclosure = ordering.get("ambiguity") if isinstance(ordering, dict) else None
    if not isinstance(disclosure, dict) or disclosure.get("status") not in ("ambiguous", "unambiguous", "not_applicable"):
        return RetentionOutcome.UNAVAILABLE
    if disclosure["status"] != "ambiguous":
        return RetentionOutcome.NOT_RETAINED
    tied = disclosure.get("tied_top_count")
    if type(tied) is not int or tied < 2:
        return RetentionOutcome.UNAVAILABLE
    expected_keys = {key for key, _, _ in expected}
    if tied < len(expected_keys):
        return RetentionOutcome.NOT_RETAINED
    omissions = packet.get("omission_counts")
    omitted = omissions.get(_TIED_OMISSION) if isinstance(omissions, dict) else None
    omission_count = omitted if type(omitted) is int and omitted > 0 else 0
    seeds = packet.get("items")
    if not isinstance(seeds, list) or not seeds or not isinstance(seeds[0], dict):
        if seeds == [] and omission_count:
            return (RetentionOutcome.INCOMPLETE if omission_count >= len(expected_keys)
                    else RetentionOutcome.NOT_RETAINED)
        return RetentionOutcome.UNAVAILABLE
    first = seeds[0]
    top = _signature(first)
    if top is None or type(first.get("rank")) is not int or first["rank"] != 1:
        return RetentionOutcome.UNAVAILABLE
    top_items = [item for item in seeds if isinstance(item, dict) and _signature(item) == top]
    top_keys = {item.get("canonical_key") for item in top_items}
    if len(top_keys) > tied:
        return RetentionOutcome.UNAVAILABLE
    missing = expected - _packet_identities({"items": top_items})
    if not missing:
        return RetentionOutcome.RETAINED
    missing_keys = {key for key, _, _ in missing}
    visible_keys = {item.get("canonical_key") for item in seeds if isinstance(item, dict)}
    if not (missing_keys & visible_keys) and omission_count >= len(missing_keys):
        return RetentionOutcome.INCOMPLETE
    return RetentionOutcome.NOT_RETAINED


def _validated_expectations(
    ambiguity_targets: Sequence[ContextGoldTarget], duplicate_path_targets: Sequence[ContextGoldTarget],
) -> tuple[set[_Identity], set[_Identity]]:
    ambiguity = _expected_identities(ambiguity_targets)
    duplicate = _expected_identities(duplicate_path_targets)
    if ambiguity and len({key for key, _, _ in ambiguity}) < 2:
        raise ValueError("context_retention:ambiguous_expectation")
    if duplicate and (len({path for _, _, path in duplicate}) != 1 or len({binding for _, binding, _ in duplicate}) < 2):
        raise ValueError("context_retention:duplicate_path_expectation")
    return ambiguity, duplicate


def verify_context_retention_expectations(
    targets: Sequence[ContextGoldTarget], *, expect_ambiguous: bool, expect_duplicate_path: bool,
) -> None:
    """Require sufficient locator identities before issuing grade-only inputs."""
    _validated_expectations(targets if expect_ambiguous else (), targets if expect_duplicate_path else ())


def grade_context_retention(
    packet: Mapping[str, Any],
    *,
    ambiguity_targets: Sequence[ContextGoldTarget] = (),
    duplicate_path_targets: Sequence[ContextGoldTarget] = (),
) -> ContextRetentionEvidence:
    """Check declared alternatives against a verified graph packet on the grading side."""
    ambiguity, duplicate = _validated_expectations(ambiguity_targets, duplicate_path_targets)
    usable = packet.get("status") in {"complete", "partial"}
    ambiguity_outcome = RetentionOutcome.NOT_APPLICABLE
    duplicate_outcome = RetentionOutcome.NOT_APPLICABLE
    if ambiguity:
        ambiguity_outcome = _ambiguity_retention(packet, ambiguity) if usable else RetentionOutcome.UNAVAILABLE
    if duplicate:
        if not usable:
            duplicate_outcome = RetentionOutcome.UNAVAILABLE
        else:
            duplicate_outcome = (
                RetentionOutcome.RETAINED if duplicate <= _packet_identities(packet) else RetentionOutcome.NOT_RETAINED
            )
    return ContextRetentionEvidence(ambiguity_outcome, duplicate_outcome)
