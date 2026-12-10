"""Retired: the older generated-execution1 rehearsal launcher.

This launcher started the ``rc010-w5-generated-execution1`` rehearsal supervisor. Its review pinned the digests of
the outer engine, supervisor envelope and supervisor lifecycle, which ``CLOE-RC010-W5-HOST-INTREE1`` replaced with
the NATIVE7 bytes, and its owner capsule needed ``tools/w5_generated_rehearsal_grant.py``, which the role-source map
no longer carries in the owner census. No rehearsal review made against the older bytes can match, so the launcher
refuses before touching the filesystem. Native qualification runs through ``tools/run_w5_generated_qualification.py``.
The rehearsal grant module stays in-tree for its own tests and the inner rehearsal.
"""

from collections.abc import Mapping
from pathlib import Path

from retrieval_w5_matched_inputs import require_match

RETIRED = "w5_generated_host_launch_retired"


def launch_generated_supervisor(
    root: Path, inputs: Mapping[str, Path], *, docker: Path, review_path: Path,
    review_sha256: str, bundle_sha256: str, grant_sha256: str, timeout: int = 1200,
):
    """Refuse: the generated-execution1 rehearsal path is retired (see the module docstring)."""
    require_match(False, RETIRED)
