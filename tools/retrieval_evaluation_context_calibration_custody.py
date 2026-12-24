"""Custodian-side verification of the W4 calibration archive."""

from pathlib import Path

from retrieval_evaluation_historical_evidence import verify_completed_attempt
from retrieval_supplement_primitives import digest_value, safe_id


def verify_context_calibration(directory: Path, expected_terminal_sha256: str) -> tuple[str, str]:
    """Return only the verified attempt ID and terminal digest for the projection."""
    expected = digest_value(expected_terminal_sha256, "context_calibration_terminal")
    retained = verify_completed_attempt(
        directory, expected_terminal_sha256=expected, context_calibration=True,
    )
    return safe_id(retained["declaration"]["attempt_id"], "context_calibration_attempt"), expected
