"""W2 supplement ``echo``: how much of a case's query and gold location its question quotes (W2-SUPP-1; W2 supplement
spec, "Lint", ``echo``; ruling R3).

**Inputs.** A case's ``question``, its query set and its gold paths. For a draft the query set is the distinct,
non-empty ``query`` strings of its six ``query_plan`` arms and the gold paths are every gold's ``relative_path``; for
a catalog task they are ``{permitted_query_plan.query}`` and every ``gold_targets[].locator.source_relative_path``.

**Computation.** With ``s = question.casefold()``, q is the largest non-overlapping ``s.count(Q.casefold())`` over the
query set (0 when it is empty) and p is the number of distinct gold paths P whose ``P.casefold()`` or
``PurePosixPath(P).name.casefold()`` is a substring of s. ``echo = q + p``.

**Calibration.** The echo catalog is the public mixed-v1 calibration catalog; its canonical ASCII digest must be the
caller's pin (``ECHO_CATALOG_SHA256`` in the CLI) and every template task must be present, or the read refuses
``w2_replacement:echo_calibration``. A slot's threshold is its templates' lowest echo (slot 1: cal-11; slot 4: cal-01,
cal-02 and cal-03; slot 10: cal-16, cal-17 and cal-23), and a threshold below 1 also refuses. A draft passes when
p = 0 and q <= 1 (brief rule 5), which is never looser than a threshold of at least 1. A failure names its part:
``echo:query`` when q > 1 and ``echo:gold_path`` when p > 0.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import PurePosixPath
from typing import Any

from retrieval_evaluation_w2_bounded_cli import MAX_JSON_BYTES
from retrieval_supplement_primitives import SupplementError, canonical_bytes, digest_bytes, fail, require, strict_json

CALIBRATION = "w2_replacement:echo_calibration"
TEMPLATES: dict[int, tuple[str, ...]] = {1: ("cal-11",), 4: ("cal-01", "cal-02", "cal-03"),
                                         10: ("cal-16", "cal-17", "cal-23")}


def echo_counts(question: str, queries: Iterable[str], gold_paths: Iterable[str]) -> tuple[int, int]:
    """(q, p) for one case."""
    text = question.casefold()
    q = max((text.count(query.casefold()) for query in set(queries) if query), default=0)
    p = sum(1 for path in set(gold_paths)
            if path.casefold() in text or PurePosixPath(path).name.casefold() in text)
    return q, p


def draft_counts(row: Mapping[str, Any]) -> tuple[int, int]:
    """(q, p) for a draft row that holds the row contract."""
    queries = {plan["query"] for plan in row["query_plan"].values() if plan["query"]}
    return echo_counts(row["question"], queries, (gold["relative_path"] for gold in row["gold_targets"]))


def draft_failures(row: Mapping[str, Any]) -> list[str]:
    """The failing echo parts of a draft: none when p = 0 and q <= 1."""
    q, p = draft_counts(row)
    return [*(["echo:query"] if q > 1 else []), *(["echo:gold_path"] if p > 0 else [])]


def task_counts(task: Mapping[str, Any]) -> tuple[int, int]:
    """(q, p) for a catalog task."""
    query = task["permitted_query_plan"].get("query")
    paths = [target["locator"]["source_relative_path"] for target in task["gold_targets"]]
    return echo_counts(task["question"], [query] if type(query) is str else [], paths)


def read_echo_catalog(raw: bytes, *, expected_sha256: str) -> dict[int, int]:
    """Each slot's threshold from the pinned catalog; refuses a wrong digest, a missing template or a threshold < 1."""
    try:
        document = strict_json(raw, maximum_bytes=MAX_JSON_BYTES)
        require(digest_bytes(canonical_bytes(document, ascii_only=True)) == expected_sha256, CALIBRATION)
        tasks = {task["task_id"]: task for task in document["tasks"]}
        thresholds = {slot: min(sum(task_counts(tasks[name])) for name in names)
                      for slot, names in TEMPLATES.items()}
    except (SupplementError, AttributeError, KeyError, TypeError):
        fail(CALIBRATION)
    require(all(threshold >= 1 for threshold in thresholds.values()), CALIBRATION)
    return thresholds
