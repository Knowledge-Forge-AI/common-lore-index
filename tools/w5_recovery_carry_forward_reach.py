"""Items 4(d) and 4(e) of the W5 carry-forward check (W5 recovery spec section 8.1; ADR 0245).

4(d) scans every member of the W2 closure and the 4(a) closure on H. A Python member is scanned on its AST
(imports of and references to ``importlib`` and ``runpy``, calls of ``__import__``, ``exec`` and ``eval``, any
``sys.path`` reference, and string or bytes literals, f-string parts included, naming a changed module) and on its
raw bytes for the five dynamic tokens and ``sys.path`` (R8 reading). A non-Python member is scanned on its raw bytes
for the same tokens and the changed-module names (R8 reading, plan-review finding F1). A hit fails unless the
member is byte-identical at ``43d6659c`` and the hit names no changed module. The full hit list is emitted.

4(e) proves, on each tree, that no ADR 0245 path present in that tree is in any sealed-study set.
"""

from __future__ import annotations

import ast
from typing import Any, cast

from w5_recovery_carry_forward_closures import restricted_4b, w4_entries
from w5_recovery_carry_forward_context import Context, Item, error_of
from w5_recovery_carry_forward_paths import changed_names
from w5_recovery_carry_forward_profile import ADR_0245_TABLE, CENSUS, W4_ROOTS

TOKENS = (b"importlib", b"__import__", b"runpy", b"exec(", b"eval(", b"sys.path")
_DYNAMIC_MODULES = frozenset({"importlib", "runpy"})
_DYNAMIC_CALLS = frozenset({"__import__", "exec", "eval", "import_module", "run_module", "run_path"})


def ast_hits(raw: bytes, names: list[str]) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for node in ast.walk(ast.parse(raw)):
        line = getattr(node, "lineno", None)
        if isinstance(node, ast.Import):
            hits += [{"kind": "dynamic_import", "token": alias.name, "line": line} for alias in node.names
                     if alias.name.split(".")[0] in _DYNAMIC_MODULES]
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in _DYNAMIC_MODULES:
            hits.append({"kind": "dynamic_import", "token": node.module, "line": line})
        elif isinstance(node, ast.Name) and node.id in _DYNAMIC_MODULES | _DYNAMIC_CALLS:
            hits.append({"kind": "dynamic_name", "token": node.id, "line": line})
        elif isinstance(node, ast.Attribute) and node.attr in _DYNAMIC_CALLS:
            hits.append({"kind": "dynamic_name", "token": node.attr, "line": line})
        elif (isinstance(node, ast.Attribute) and node.attr == "path" and isinstance(node.value, ast.Name)
              and node.value.id == "sys"):
            hits.append({"kind": "sys_path", "token": "sys.path", "line": line})
        elif isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            text = node.value if isinstance(node.value, str) else node.value.decode("latin-1")
            hits += [{"kind": "literal", "token": name, "line": line} for name in names if name in text]
    return hits


def raw_hits(raw: bytes, names: list[str], python: bool) -> list[dict[str, Any]]:
    hits = [{"kind": "token", "token": token.decode(), "line": None} for token in TOKENS if token in raw]
    if not python:
        hits += [{"kind": "raw_literal", "token": name, "line": None} for name in names if name.encode() in raw]
    return hits


def item_4d(context: Context) -> Item:
    item = Item("4d")
    entries = w4_entries(context)
    w2 = context.frozen("base", "head", "w2")
    w4 = context.frozen("base", "head", "closure", {"roots": list(W4_ROOTS), "entries": entries})
    if error_of(w2) or error_of(w4) or not isinstance(w2, dict) or not isinstance(w4, dict):
        item.fail("frozen_error")
        return item
    modules = [path for path in context.changed if path.endswith(".py")]
    names = sorted(changed_names(modules))
    hits = []
    for path in sorted(set(w2) | set(w4)):
        raw = context.read("head", path)
        if raw is None:
            item.fail("member_unreadable", path=path)
            continue
        python = path.endswith(".py")
        found = raw_hits(raw, names, python)
        if python:
            try:
                found += ast_hits(raw, names)
            except SyntaxError:
                item.fail("member_unparseable", path=path)
        unchanged = context.read("base", path) == raw
        for hit in found:
            passed = unchanged and hit["kind"] not in ("literal", "raw_literal")
            hits.append({"path": path, **hit, "passed": passed})
            if not passed:
                source = "spec" if hit["kind"] not in ("token", "raw_literal") else "reading"
                item.fail("dynamic_reach", source=source, path=path, kind=hit["kind"], token=hit["token"])
    item.details = {"members": len(set(w2) | set(w4)), "names": len(names), "hits": hits}
    return item


def sets_on(context: Context, side: str) -> dict[str, set[str]]:
    """Every set 4(e) names, on one tree."""
    results = {
        "w2": context.frozen("base", side, "w2"),
        "4a": context.frozen("base", side, "closure", {"roots": list(W4_ROOTS), "entries": w4_entries(context)}),
        "4b": context.frozen(side, side, "w4b"),
        "5a": context.t_closure(side, False),
        "5b": context.t_closure(side, True),
        "7": context.frozen("base", side, "program"),
    }
    if side == "head":
        results["7_own"] = context.frozen("head", "head", "program")
    sets: dict[str, set[str]] = {}
    for name, result in results.items():
        if error_of(result) is not None or not isinstance(result, dict):
            sets[name] = {"<frozen_error>"}
        elif name.startswith("7"):
            sets[name] = set(result["members"])
        else:
            sets[name] = set(restricted_4b(result) if name == "4b" else result)
    roles = context.roles(side)
    rank = roles.get("rank", {})
    sets["5b"] |= cast(set[str], {entry.get("tracked_origin") for path, entry in rank.items() if path in sets["5b"]
                                  and isinstance(entry, dict)} - {None})
    for role in ("rank", "grade", "owner", "model"):
        keys = set(roles.get(role, {}))
        sets[f"roles.{role}"] = keys | ({f"tools/{key}" for key in keys} if role == "model" else set())
        sets[f"origins.{role}"] = cast(set[str], {entry.get("tracked_origin") for entry in roles.get(role, {}).values()
                                                  if isinstance(entry, dict)} - {None})
    census = context.json(side, CENSUS)
    sets["census"] = set(census.get("members", {})) if isinstance(census, dict) else {"<unreadable>"}
    return sets


def item_4e(context: Context) -> Item:
    item = Item("4e")
    for side in ("base", "head"):
        present = {path for path in ADR_0245_TABLE if path in context.listings[side]}
        sets = sets_on(context, side)
        sizes = {name: len(value) for name, value in sorted(sets.items())}
        item.details[side] = {"table_paths_present": len(present), "set_sizes": sizes}
        for name, members in sorted(sets.items()):
            if members & {"<frozen_error>", "<unreadable>"}:
                item.fail("set_unavailable", side=side, set=name)
            hit = sorted(present & members)
            if hit:
                item.fail("table_path_in_closure", side=side, set=name, paths=hit)
    return item
