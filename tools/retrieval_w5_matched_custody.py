"""Verify physical separation for the matched ranking and grading roots."""

from pathlib import Path

from retrieval_body_study_journal_io import root_identity
from retrieval_w5_matched_inputs import require_match


def check_matched_custody(
    roots: tuple[Path, ...], owners: tuple[tuple[int, int], ...], *, operation: str,
) -> None:
    """Refuse exact aliases and physical ancestors, including differently spelled paths."""
    observed = tuple(root_identity(root) for root in roots)
    require_match(len(set(observed)) == len(roots), operation + "_custody_separation")
    identities = set(observed)
    for root in roots:
        for parent in root.parents:
            try:
                meta = parent.stat()
            except OSError:
                raise ValueError(f"matched_input:{operation}_custody_drift") from None
            require_match((meta.st_dev, meta.st_ino) not in identities, operation + "_custody_separation")
    require_match(observed == owners, operation + "_custody_drift")
