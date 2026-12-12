"""Bind the authorized decision and spend its primary slot before setup."""

from pathlib import Path
from dataclasses import dataclass, field
from _thread import LockType
from threading import Lock

from w5_heldout_activation_decision import PrimaryActivation, bind_primary_activation
from w5_heldout_primary_reservation import reserve_primary
from w5_heldout_reviewed_runtime import ReviewedRuntime, bind_reviewed_runtime


@dataclass(frozen=True, slots=True)
class PreparedPrimary:
    activation: PrimaryActivation
    runtime: ReviewedRuntime
    reservation_sha256: str
    _launcher: LockType = field(default_factory=Lock, init=False, repr=False, compare=False)

    def claim_launch(self) -> bool:
        """Hand this spent reservation to one owner in the current process."""
        return self._launcher.acquire(blocking=False)


def prepare_primary(
    ledger: Path, *, decision_raw: bytes, expected_decision: str, runtime_envelope: bytes,
    review_receipt: bytes, expected_cohort: str, source: tuple[str, str],
) -> PreparedPrimary:
    """Return the bound activation, runtime pins and durable reservation digest."""
    activation = bind_primary_activation(
        decision_raw, expected_decision=expected_decision, runtime_envelope=runtime_envelope,
        review_receipt=review_receipt, expected_cohort=expected_cohort,
    )
    runtime = bind_reviewed_runtime(
        runtime_envelope, review_receipt, expected_cohort=activation.cohort_sha256, source=source,
    )
    reservation = reserve_primary(
        ledger, ledger_identity=activation.ledger_identity, cohort_sha256=activation.cohort_sha256,
        decision_sha256=activation.decision_sha256, runtime_sha256=activation.runtime_envelope_sha256,
    )
    return PreparedPrimary(activation, runtime, reservation)
