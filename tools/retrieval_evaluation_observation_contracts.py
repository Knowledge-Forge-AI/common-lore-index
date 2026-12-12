"""Dependency-neutral contracts for accepted-publication observation readers."""

from __future__ import annotations

from typing import Protocol

from common_lore_index.retrieval.context_contracts import ExpectedPublicationPin
from common_lore_index.storage.publication import RunPublicationReceipt


class ObservationPublicationPin(Protocol):
    """Expected identity only; readers independently verify the actual store."""

    @property
    def backend(self) -> str: ...
    @property
    def graph_id(self) -> str: ...
    @property
    def repository_identity(self) -> str: ...
    @property
    def run_id(self) -> int: ...
    @property
    def generation(self) -> int: ...
    @property
    def publication_bundle_id(self) -> str: ...
    @property
    def snapshot_manifest_id(self) -> str: ...
    @property
    def extraction_receipt_id(self) -> str: ...
    @property
    def receipt(self) -> RunPublicationReceipt: ...

    def revalidate_current(self) -> object:
        """Refuse if the independently bound publication no longer matches."""
        ...


def expected_publication_pin(pin: ObservationPublicationPin) -> ExpectedPublicationPin:
    """Bind the read-store contract to the independently issued observation pin."""
    return ExpectedPublicationPin(
        accepted_run_id=pin.run_id, generation=pin.generation,
        publication_bundle_id=pin.publication_bundle_id, snapshot_manifest_id=pin.snapshot_manifest_id,
        job_id=pin.receipt.attempt.job_id, attempt=pin.receipt.attempt.attempt,
        extraction_receipt_id=pin.extraction_receipt_id,
    ).validate()


class CurrentObservationReadError(ValueError):
    """Public-safe refusal from a bounded current-observation read."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")
