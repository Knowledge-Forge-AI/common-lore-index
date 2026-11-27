"""Single-use vector observations shared by the matched ranking paths."""

from dataclasses import dataclass, field
from threading import Lock

from retrieval_semantic_fusion import AdmittedArmObservation
from retrieval_w5_matched_attempt import SlotPlan
from retrieval_w5_matched_design import DRY_COHORT
from retrieval_w5_matched_inputs import require_match
from retrieval_w5_matched_publications import MatchedPublications, ObservedPublication


@dataclass(frozen=True, slots=True, eq=False)
class MatchedVectorRead:
    """A single result issued for the exact plan and publication pair."""

    _plan: SlotPlan = field(repr=False)
    _publications: MatchedPublications = field(repr=False)
    _arm: AdmittedArmObservation = field(repr=False)
    _observed: ObservedPublication = field(repr=False)
    _owned_sql: bool = field(repr=False)
    _issued_identity: int | None = field(default=None, init=False, repr=False)
    _consumed: bool = field(default=False, init=False, repr=False)
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)

    def consume(
        self, plan: SlotPlan, publications: MatchedPublications,
    ) -> tuple[AdmittedArmObservation, ObservedPublication]:
        require_match(
            self._issued_identity == id(self) and self._plan is plan and self._publications is publications,
            "vector_read_binding",
        )
        require_match(self._owned_sql or publications.inputs.commitment.cohort == DRY_COHORT,
                      "vector_read_owner")
        with self._lock:
            require_match(not self._consumed, "vector_read_consumed")
            object.__setattr__(self, "_consumed", True)
        return self._arm, self._observed


def _issue_vector_read(
    plan: SlotPlan, publications: MatchedPublications, arm: AdmittedArmObservation, observed: ObservedPublication,
    *, owned_sql: bool = False,
) -> MatchedVectorRead:
    result = MatchedVectorRead(plan, publications, arm, observed, owned_sql)
    object.__setattr__(result, "_issued_identity", id(result))
    return result
