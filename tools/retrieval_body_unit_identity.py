"""Unrelated unit-body canopy graph and study identity (CLOE-RC010-CI175-FIXES3).

Tools-owned so the W5 generated owner can stage it without importing test
support; ``retrieval_body_fixtures`` re-exports both names.
"""

from retrieval_body_values import BodyIdentity

GRAPH = "unit-body-canopy"


def make_body_identity() -> BodyIdentity:
    return BodyIdentity("unit-body-catalog", "unit-body-corpus", "CLOE-W5-BODY1-UNIT", GRAPH, "unit-body-")
