"""Synthetic canary registry and leak scanner; re-exported from the tools-owned module.

The registry and scanner live in ``tools/retrieval_evaluation_canaries.py``
(CLOE-RC010-CI175-FIXES3) so tools never import test support.
"""

from retrieval_evaluation_canaries import CANARY_REGISTRY as CANARY_REGISTRY
from retrieval_evaluation_canaries import CanaryFinding as CanaryFinding
from retrieval_evaluation_canaries import assert_canary_free as assert_canary_free
from retrieval_evaluation_canaries import scan_for_canaries as scan_for_canaries

__all__ = [
    "CANARY_REGISTRY",
    "CanaryFinding",
    "assert_canary_free",
    "scan_for_canaries",
]
