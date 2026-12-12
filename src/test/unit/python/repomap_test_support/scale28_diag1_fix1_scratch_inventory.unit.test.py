"""SCALE28-FIX12-DIAG1-FIX1: no behavior-bearing test may bypass the owner.

A behaviour-bearing hardcode is one that *allocates* somewhere outside the
centralized authority — ``TemporaryDirectory(dir=...)``, ``mkdtemp(dir=...)``,
``NamedTemporaryFile(dir=...)``. Synthetic path strings, negative tests, and
redaction fixtures legitimately mention ``/private/tmp`` without creating
anything there, so this regression targets allocation, not the substring.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[5]
SEARCH_ROOTS = ("src/test", "tools")

ALLOCATION_WITH_DIR = re.compile(
    r"(?:TemporaryDirectory|mkdtemp|NamedTemporaryFile|mkstemp)\s*\("
    r"[^)]*\bdir\s*=\s*[\"'](/private/tmp|/tmp)[\"']",
)

# Shipped kit entry points that run only inside their own disposable container, never
# on the test host, and cannot import test support. Each exemption pins the SHA-256 of
# the exact stripped source line and must still match exactly once, so an edited, moved
# or removed site cannot leave a stale exemption behind.
CONTAINER_ENTRY_POINTS = {
    # CLOE-RC010-W8-HOSTED-AMD64-1: the W8 Server kit runs under the SDK container's
    # /usr/local/bin/python3.12 with only /harness, /artifacts and the container /tmp.
    "tools/w8_native_kit/server/run.py": "627be425548787cb40d5a066e56f05b768dd675eed0013320fe1daad18d7cc1a",
}


def _line_sha256(text: str, offset: int) -> str:
    start = text.rfind("\n", 0, offset) + 1
    end = text.find("\n", offset)
    line = text[start:] if end < 0 else text[start:end]
    return hashlib.sha256(line.strip().encode("utf-8")).hexdigest()


def _python_files():
    for root in SEARCH_ROOTS:
        for path in sorted((REPO_ROOT / root).rglob("*.py")):
            yield path.relative_to(REPO_ROOT).as_posix(), path


def test_no_behavior_bearing_test_allocates_outside_the_scratch_owner():
    offenders = []
    exempted: dict[str, int] = {}
    for relative, path in _python_files():
        text = path.read_text(encoding="utf-8")
        for match in ALLOCATION_WITH_DIR.finditer(text):
            if CONTAINER_ENTRY_POINTS.get(relative) == _line_sha256(text, match.start()):
                exempted[relative] = exempted.get(relative, 0) + 1
                continue
            line = text[: match.start()].count("\n") + 1
            offenders.append(f"{relative}:{line}")

    assert exempted == dict.fromkeys(CONTAINER_ENTRY_POINTS, 1)
    assert offenders == [], (
        "these sites allocate outside the centralized test scratch owner; "
        "use common_lore_index_test_support.test_scratch.short_test_directory: "
        + ", ".join(offenders)
    )
