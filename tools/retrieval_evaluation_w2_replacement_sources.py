"""W2 supplement source predicates behind ``lint``'s ``shape``, ``overlay`` and ``cross_source`` checks (W2-SUPP-1;
W2 supplement spec, "Lint"; ruling R6).

**Merge.** ``merge`` mirrors the projection merge ``selection._documents`` on a sequence of rows, each marked as the
draft's or not: every source record is read with the imported ``_source_entry``; a ``(generation, binding, path)``
seen twice with different bytes is ``conflicting_source``; then every generation-1 key is carried into generation 2
unless that key exists. Each key remembers whether it (or, for a carried key, its generation-1 key) came from the
draft. ``_documents`` is not edited: the overlay-agreement unit test binds the two.

**Collisions.** ``casefold_collision``: two keys with the same generation, binding and case-folded path.
``parent_collision``: a key whose case-folded parent directory, in the same generation and binding, is another key.
These are ``_documents``'s own predicates. A collision (or conflict) counts only when at least one of its keys came
from the draft. ``_documents``'s ``source_census`` and 2 MiB ``source_bytes`` limits depend on the whole cohort and stay
with the probe.

**Definitions (``cross_source``).** T is the last maximal run of ``[A-Za-z0-9_]`` in the query that is at least three
characters long. T is defined in a record when one of its suffix's multi-line patterns matches, with T regex-escaped;
no other suffix qualifies.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import PurePosixPath
import re
from typing import Any

from retrieval_evaluation_w2_selection import _source_entry

Key = tuple[int, str, str]
CONFLICT, CASEFOLD, PARENT = "conflicting_source", "casefold_collision", "parent_collision"
_RUN = re.compile(r"[A-Za-z0-9_]+")
TOKEN = "{T}"
_SHELL = (r"^[ \t]*(?:function[ \t]+)?{T}[ \t]*\(\)",
          r"^[ \t]*(?:export[ \t]+|readonly[ \t]+|declare(?:[ \t]+-[A-Za-z]+)*[ \t]+)?{T}=")
DEFINITIONS: dict[str, tuple[str, ...]] = {
    ".py": (r"^[ \t]*(?:async[ \t]+)?(?:def|class)[ \t]+{T}\b", r"^{T}[ \t]*(?::[^\n=]*)?=(?!=)"),
    ".sh": _SHELL, ".bash": _SHELL, ".zsh": _SHELL,
    ".nix": (r"^[ \t]*{T}[ \t]*=(?!=)",),
}


def merge(rows: Iterable[tuple[Mapping[str, Any], bool]]) -> tuple[dict[Key, bytes], dict[Key, bool], bool]:
    """The merged documents with the generation-1 carry, the draft origin of each key, and a counted conflict."""
    documents: dict[Key, bytes] = {}
    mine: dict[Key, bool] = {}
    conflict = False
    for row, own in rows:
        for record in row["source_records"]:
            alias, path, generation, raw = _source_entry(record)
            key = generation, alias, path.as_posix()
            if key in documents and documents[key] != raw and (own or mine[key]):
                conflict = True
            documents.setdefault(key, raw)
            mine[key] = mine.get(key, False) or own
    for (generation, alias, name), raw in tuple(documents.items()):
        if generation == 1 and (2, alias, name) not in documents:
            documents[2, alias, name] = raw
            mine[2, alias, name] = mine[1, alias, name]
    return documents, mine, conflict


def collisions(documents: Mapping[Key, bytes], mine: Mapping[Key, bool]) -> frozenset[str]:
    """The ``casefold_collision`` and ``parent_collision`` codes that involve a draft key."""
    groups: dict[Key, list[Key]] = {}
    for key in documents:
        groups.setdefault((key[0], key[1], key[2].casefold()), []).append(key)
    found = {CASEFOLD for keys in groups.values() if len(keys) > 1 and any(mine[key] for key in keys)}
    for key in documents:
        generation, alias, path = key
        for parent in PurePosixPath(path).parents:
            others = groups.get((generation, alias, parent.as_posix().casefold()), [])
            if others and (mine[key] or any(mine[other] for other in others)):
                found.add(PARENT)
    return frozenset(found)


def own_collisions(row: Mapping[str, Any]) -> frozenset[str]:
    """``shape``'s collision predicates over one draft's own records, with the generation-1 carry."""
    documents, mine, _ = merge([(row, True)])
    return collisions(documents, mine)


def overlay_codes(draft: Mapping[str, Any], other: Mapping[str, Any]) -> frozenset[str]:
    """The ``_documents`` refusals the pair would raise that involve a draft key."""
    documents, mine, conflict = merge([(draft, True), (other, False)])
    return collisions(documents, mine) | ({CONFLICT} if conflict else frozenset())


def defining_token(query: str) -> str | None:
    """T: the last maximal ``[A-Za-z0-9_]`` run of at least three characters, or ``None``."""
    runs = [run for run in _RUN.findall(query) if len(run) >= 3]
    return runs[-1] if runs else None


def defines(path: str, text: str, token: str) -> bool:
    """True when a pattern of the path's suffix defines ``token`` in ``text``."""
    return any(re.search(pattern.replace(TOKEN, re.escape(token)), text, re.MULTILINE)
               for pattern in DEFINITIONS.get(PurePosixPath(path).suffix, ()))
