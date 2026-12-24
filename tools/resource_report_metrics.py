"""Resource-report metric lookup shared by tools and test support (CLOE-RC010-CI175-FIXES3).

``common_lore_index_test_support.resource_report_cli_files`` re-exports ``metric``.
"""

from collections.abc import Mapping
from typing import Any


def metric(payload: Mapping[str, Any], name: str) -> dict[str, Any]:
    return next(item for item in payload["metrics"] if item["name"] == name)
