"""Content-free retention outcomes shared by grading and assessment."""

from dataclasses import dataclass
from enum import StrEnum


class RetentionOutcome(StrEnum):
    NOT_APPLICABLE = "not_applicable"
    UNAVAILABLE = "unavailable"
    INCOMPLETE = "incomplete"
    NOT_RETAINED = "not_retained"
    RETAINED = "retained"


@dataclass(frozen=True, slots=True)
class ContextRetentionEvidence:
    ambiguity: RetentionOutcome
    duplicate_path: RetentionOutcome
