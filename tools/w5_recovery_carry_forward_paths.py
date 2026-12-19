"""Items 1, 2 and the path rules of 4(c) of the W5 carry-forward check (W5 recovery spec section 8.1; ADR 0245).

``allowed`` is the whole 4(c) allow-list (plan-review finding F8), written out once. The ADR 0245 table is checked
three ways: each path's status in the ``--no-renames`` diff, its H blob against INV4's, and the table constant
against its own constraints. The artifact search reads only tracked files that are new in H or differ from
``43d6659c``, outside ``*.py``, ``docs/**`` and the allow-list.

``post_h5_descent`` is not an item and the checker never calls it. It is the separate post-H5 descent check (ADR 0245
decision 10): H5 is an ancestor of the head, and every path changed in H5..head is on the post-H5 allow-list.
"""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Any

from w5_recovery_carry_forward_context import Context, Item
from w5_recovery_carry_forward_git import Git
from w5_recovery_carry_forward_profile import (
    ADR_0245_TABLE, BOUNDED_TOOLS, CENSUS, FROZEN_FILES, INVENTORY, ITEM_2_PATHSPEC, MAP, PROTOCOL,
    PUBLICATION_PROGRAM, TEMPLATES, TEST_DIRECTORIES, TEST_EXCLUDED_PREFIXES, W5_TOOL_EXCEPTIONS,
)

# H5, the commit the carry-forward check passed on (W5REC-R13); ADR 0245 decision 10.
H5 = "8b780635827638420867537e8f654bf9ee0ec958"
_POST_H5_FILES = ("CHANGELOG.md", "README.md", CENSUS)
_POST_H5_DIRECTORIES = ("docs/", "tools/ci/", ".github/workflows/")


def allowed(path: str) -> bool:
    """Section 8.1 item 4(c)'s allow-list, the ADR 0245 table included."""
    pure = PurePosixPath(path)
    name = pure.name
    if path in ADR_0245_TABLE or path in BOUNDED_TOOLS or path in (MAP, CENSUS, INVENTORY):
        return True
    if path.startswith(TEMPLATES):
        return True
    if str(pure.parent) == "tools" and name.endswith(".py") and (name.startswith("w5_") or name.startswith("run_w5_")):
        return path not in W5_TOOL_EXCEPTIONS and path not in PUBLICATION_PROGRAM
    if any(path.startswith(directory) and "/" not in path[len(directory):] for directory in TEST_DIRECTORIES):
        # Only Python test modules (R8 reading, plan question 7).
        return "w5" in name and name.endswith(".py") and not name.startswith(TEST_EXCLUDED_PREFIXES)
    return path.startswith("docs/") and path != PROTOCOL


def changed_names(paths) -> set[str]:
    """The names a reference to a changed path may use: the path, a module's stem, and ``ci.<stem>``."""
    names = set()
    for path in paths:
        names.add(path)
        if path.endswith(".py"):
            stem = PurePosixPath(path).name[:-3]
            names.add(stem)
            if path.startswith("tools/ci/"):
                names.add("ci." + stem)
    return names


def item_1(context: Context) -> Item:
    item = Item("1")
    if not context.git.is_ancestor(context.base, context.head):
        item.fail("not_descendant")
    return item


def item_2(context: Context) -> Item:
    item = Item("2")
    changed = context.git.name_only(context.base, context.head, *ITEM_2_PATHSPEC)
    item.details["changed"] = changed
    if changed:
        item.fail("product_changed", paths=changed)
    return item


def item_4c_paths(context: Context, item: Item) -> None:
    """Every changed path allowed; the protocol file unchanged; the ADR 0245 table exactly as recorded."""
    outside = sorted(path for path in context.changed if not allowed(path))
    if outside:
        item.fail("path_not_allowed", paths=outside)
    protocol = context.read("head", PROTOCOL)
    item.details["protocol_sha256"] = None if protocol is None else sha256(protocol).hexdigest()
    if PROTOCOL in context.changed or protocol is None:
        item.fail("protocol_changed")
    _table_constraints(item)
    if not context.git.is_ancestor(context.inv4, context.head):
        item.fail("inv4_not_ancestor")
    inv4 = context.git.ls_tree(context.inv4)
    for path, status in sorted(ADR_0245_TABLE.items()):
        if context.changed.get(path) != status:
            item.fail("table_status", path=path, expected=status, found=context.changed.get(path))
        head = context.listings["head"].get(path)
        if head is None or path not in inv4 or head != inv4[path]:
            item.fail("table_blob", path=path)
    # R8 reading: the INV commits changed nothing outside the table, the inventory and docs/**.
    since = context.git.name_only(context.base, context.inv4)
    extra = sorted(path for path in since
                   if path not in ADR_0245_TABLE and path != INVENTORY and not path.startswith("docs/"))
    if extra:
        item.fail("inv4_diff_outside_table", source="reading", paths=extra)
    _artifacts(context, item)


def _table_constraints(item: Item) -> None:
    """The table constant itself obeys the allowance's constraints (spec 8.1 item 4(c), ADR 0245)."""
    for path, status in ADR_0245_TABLE.items():
        name = PurePosixPath(path).name
        bad = (status not in ("A", "M")
               or (path.startswith("tools/") and not path.startswith("tools/ci/"))
               or (name.startswith("retrieval_evaluation") and path.startswith("tools/"))
               or path.startswith(("src/test/support/", "src/test/fixtures/", "src/main/"))
               or any(path == spec or path.startswith(spec + "/") for spec in ITEM_2_PATHSPEC)
               or not (path.startswith("tools/ci/") or path.startswith("src/test/unit/python/")
                       or path.startswith("src/test/int/python/")))
        if bad:
            item.fail("table_constraint", path=path)
    if len(ADR_0245_TABLE) != 29:
        item.fail("table_constraint", path=None, count=len(ADR_0245_TABLE))


def _artifacts(context: Context, item: Item) -> None:
    names = sorted(changed_names(context.changed), key=lambda name: (-len(name), name))
    hits = []
    for path, status in sorted(context.changed.items()):
        if status == "D" or path.endswith(".py") or path.startswith("docs/") or allowed(path):
            continue
        raw = context.read("head", path)
        if raw is None:
            continue
        named = sorted({name for name in names if name.encode() in raw})
        if named:
            hits.append({"path": path, "names": named})
    item.details["artifact_hits"] = hits
    if hits:
        item.fail("artifact_names_changed_path", paths=[hit["path"] for hit in hits])


def post_h5_allowed(path: str) -> bool:
    """ADR 0245 decision 10's post-H5 allow-list; everything else is refused.

    Refused first: the item 2 pathspec (``src/main/**`` and ``pyproject.toml`` among it), the protocol file and the
    item 6 frozen files, which the carry-forward check holds unchanged. Then allowed: ``docs/**``, ``CHANGELOG.md``,
    ``README.md``, ``tools/ci/**``, ``.github/workflows/**``, the host import census, Python test code under
    ``src/test/`` (not the W4 candidate test names) and the W5 tool files item 4(c) admits.
    """
    pure = PurePosixPath(path)
    name = pure.name
    if (any(path == spec or path.startswith(spec + "/") for spec in ITEM_2_PATHSPEC) or path == PROTOCOL
            or path in FROZEN_FILES):
        return False
    if path in _POST_H5_FILES or path.startswith(_POST_H5_DIRECTORIES):
        return True
    if path.startswith("src/test/"):
        return name.endswith(".py") and not name.startswith(TEST_EXCLUDED_PREFIXES)
    if str(pure.parent) == "tools" and name.endswith(".py") and name.startswith(("w5_", "run_w5_")):
        return path not in W5_TOOL_EXCEPTIONS and path not in PUBLICATION_PROGRAM
    return False


def post_h5_descent(repo: Path, head: str = "HEAD", h5: str = H5) -> dict[str, Any]:
    """H5 is an ancestor of ``head`` and every path in ``git diff --no-renames H5 head`` is ``post_h5_allowed``.

    An unknown revision raises ``CheckRefused``. ``refused`` lists every refused path, so that a failure names them.
    """
    git = Git(repo)
    base, tip = git.commit(h5), git.commit(head)
    ancestor = git.is_ancestor(base, tip)
    changed = git.name_status(base, tip) if ancestor else {}
    refused = sorted(path for path in changed if not post_h5_allowed(path))
    return {"h5": base, "head": tip, "ancestor": ancestor, "changed": dict(sorted(changed.items())),
            "refused": refused, "passed": ancestor and not refused}
