"""Item 6 of the W5 carry-forward check: role-source closures and AST bounds (W5 recovery spec 8.1 item 6; 3.1).

The rank and grade key sets, entries and origin bytes are identical except the bounded paths; the map's top level
changes only in ``base_head`` and the rank, grade and owner manifest pins; the owner diff is limited to the named
owner keys and the three shared paths (R8 reading, plan question 4) and emitted path by path; the named frozen
files are byte-identical; the three edited modules stay within their pinned allowances, and the launch statements
within the section 3.1 allow-list; and every import node of the floor module is inside the ``43d6659c`` bound.
"""

from __future__ import annotations

import ast
from hashlib import sha256
import json
import sys
from typing import Any

from w5_recovery_carry_forward_allowances import (
    ALLOWANCES, BOUNDED_ROLES, CLOSED_NAMES, FLOOR, FLOOR_FORBIDDEN, FLOOR_MODULE, GATE_NAME, LAUNCH,
    MAPPING_CALLS, PUBLISH_EXTRA_CALLS, RANKING_CLEANUP_OVERRIDE, RANKING_GATE_WHILE, RANKING_INITIALIZER,
    RANKING_PUBLISH, RANKING_STATUS_MAPPING, READ_ATTRIBUTES, READ_NAMES,
)
from w5_recovery_carry_forward_ast import Comparison, compare_module
from w5_recovery_carry_forward_context import Context, Item, error_of
from w5_recovery_carry_forward_profile import (
    FROZEN_FILES, MANIFEST_CHANGES, MAP, MAP_TOP_LEVEL_CHANGES, OWNER_KEYS, T_ROOTS,
)

_SHARED = frozenset(BOUNDED_ROLES) - {"tools/w5_native_rank_worker.py"}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _origin(context: Context, side: str, entry: Any) -> bytes | None:
    if isinstance(entry, dict) and isinstance(entry.get("tracked_origin"), str):
        return context.read(side, entry["tracked_origin"])
    return None


def _entry_changed(context: Context, role: str, key: str) -> bool:
    base, head = context.roles("base").get(role, {}).get(key), context.roles("head").get(role, {}).get(key)
    return _canonical(base) != _canonical(head) or _origin(context, "base", base) != _origin(context, "head", head)


def roles_and_map(context: Context, item: Item) -> None:
    base_map, head_map = context.json("base", MAP), context.json("head", MAP)
    if not isinstance(base_map, dict) or not isinstance(head_map, dict):
        item.fail("map_unreadable")
        return
    if set(base_map) != set(head_map) or set(base_map["roles"]) != set(head_map["roles"]):
        item.fail("map_shape_changed")
    for name in set(base_map) - {"roles", *MAP_TOP_LEVEL_CHANGES}:
        if _canonical(base_map.get(name)) != _canonical(head_map.get(name)):
            item.fail("map_top_level_changed", field=name)
    pins = base_map.get("manifest_sha256", {}), head_map.get("manifest_sha256", {})
    if set(pins[0]) != set(pins[1]) or any(pins[0].get(role) != pins[1].get(role)
                                            for role in set(pins[0]) - set(MANIFEST_CHANGES)):
        item.fail("map_manifest_pin_changed")
    for role in ("rank", "grade"):
        base, head = context.roles("base").get(role, {}), context.roles("head").get(role, {})
        bounded = {path for path, roles in BOUNDED_ROLES.items() if role in roles}
        if set(base) - set(head) or set(head) - set(base) - {FLOOR}:
            item.fail("role_keys_changed", role=role, added=sorted(set(head) - set(base)),
                      removed=sorted(set(base) - set(head)))
        if FLOOR not in head:
            item.fail("bounded_key_missing", role=role, path=FLOOR)
        for key in sorted(set(base) & set(head) - bounded):
            if _entry_changed(context, role, key):
                item.fail("role_entry_changed", role=role, path=key)
        for key in sorted(bounded & set(head)):
            entry, raw = head[key], context.read("head", key)
            if not isinstance(entry, dict) or entry.get("tracked_origin") != key:
                item.fail("bounded_entry_origin", source="reading", role=role, path=key)
            elif raw is None or entry.get("sha256") != sha256(raw).hexdigest():
                item.fail("bounded_entry_digest", source="reading", role=role, path=key)
    owner = context.roles("base").get("owner", {}), context.roles("head").get("owner", {})
    diff = []
    for key in sorted(set(owner[0]) | set(owner[1])):
        status = "A" if key not in owner[0] else "D" if key not in owner[1] else "M"
        if status != "M" or _entry_changed(context, "owner", key):
            diff.append({"path": key, "status": status})
            if status == "D" or (key not in OWNER_KEYS and key not in _SHARED):
                item.fail("owner_key_not_named", source="reading", path=key, status=status)
    item.details["owner_diff"] = diff
    for path in FROZEN_FILES:
        if path not in context.listings["head"] or context.listings["base"].get(path) != context.listings["head"][path]:
            item.fail("frozen_file_changed", path=path)


def ast_bounds(context: Context, item: Item) -> None:
    for path, scope in ALLOWANCES.items():
        old, new = context.read("base", path), context.read("head", path)
        if old is None or new is None:
            item.fail("bounded_file_missing", path=path)
            continue
        try:
            comparison = compare_module(old.decode(), new.decode(), scope, path)
        except SyntaxError:
            item.fail("bounded_file_unparseable", path=path)
            continue
        for failure in comparison.failures:
            detail = {key: value for key, value in failure.items() if key not in ("code", "source")}
            item.fail("ast_bound", source=failure["source"], ast_code=failure["code"], **detail)
        if path == LAUNCH:
            for rule in launch_rules(ast.parse(new), comparison):
                item.fail("launch_allowance_rule", rule=rule)


def _calls(node: ast.AST) -> set[str]:
    names = set()
    for call in (child for child in ast.walk(node) if isinstance(child, ast.Call)):
        func = call.func
        names.add(func.id if isinstance(func, ast.Name) else "." + func.attr if isinstance(func, ast.Attribute)
                  else "<expression>")
    return names


def launch_rules(module: ast.Module, comparison: Comparison) -> list[str]:
    """The section 3.1 allow-list on the matched ``run_matched_ranking`` statements (ported from R2's test)."""
    where = f"{LAUNCH}.run_matched_ranking"
    inserted = {path: node for (scope, path), node in comparison.inserted.items() if scope == where}
    replaced = {path: pair for (scope, path), pair in comparison.replaced.items() if scope == where}
    broken: list[str] = []
    floor_names = {alias.asname or alias.name for node in module.body if isinstance(node, ast.ImportFrom)
                   and node.module == FLOOR_MODULE for alias in node.names}
    initializer = inserted.get(RANKING_INITIALIZER)
    if not (isinstance(initializer, ast.Assign) and isinstance(initializer.value, ast.Tuple) and all(
            isinstance(value, ast.Constant) and value.value is None for value in initializer.value.elts)):
        broken.append("initializer")
    for statement in inserted.values():
        targets = statement.targets if isinstance(statement, ast.Assign) else []
        names = [] if len(targets) != 1 else [targets[0]] if isinstance(targets[0], ast.Name) else getattr(
            targets[0], "elts", [None])
        if not names or not isinstance(statement, ast.Assign) or not all(
                isinstance(name, ast.Name) and name.id in CLOSED_NAMES for name in names):
            broken.append("inserted_targets")
            continue
        value = statement.value
        if any(isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, ast.Store)
               for node in ast.walk(statement)):
            broken.append("inserted_store")
        if not _calls(value) <= floor_names:
            broken.append("inserted_calls")
        reads = {node.id for node in ast.walk(value) if isinstance(node, ast.Name)}
        if not reads <= READ_NAMES | CLOSED_NAMES | floor_names:
            broken.append("inserted_reads")
        for node in ast.walk(value):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and not (
                    node.value.id == "Preflight" or (node.value.id, node.attr) in READ_ATTRIBUTES):
                broken.append("inserted_attribute_read")
    gate_pair = replaced.get(RANKING_GATE_WHILE)
    gate = gate_pair[1] if gate_pair else None
    if not (gate_pair and isinstance(gate, ast.If) and isinstance(gate.test, ast.Name) and gate.test.id == GATE_NAME
            and not gate.orelse and len(gate.body) == 1 and ast.dump(gate.body[0]) == ast.dump(gate_pair[0])):
        broken.append("gate")
    for path in (RANKING_STATUS_MAPPING, RANKING_CLEANUP_OVERRIDE):
        new = replaced[path][1] if path in replaced else None
        kinds = set() if new is None else {type(node) for node in ast.walk(new) if isinstance(node, ast.stmt)}
        if new is None or not kinds <= {ast.If, ast.Assign}:
            broken.append("mapping_statements")
            continue
        assigned = {getattr(target, "id", None) for node in ast.walk(new) if isinstance(node, ast.Assign)
                    for target in node.targets}
        if assigned != {"status"} or not _calls(new) <= MAPPING_CALLS:
            broken.append("mapping_assignments")
    publish = replaced.get(RANKING_PUBLISH)
    if publish is None or not _calls(publish[1]) <= _calls(publish[0]) | PUBLISH_EXTRA_CALLS:
        broken.append("publish_calls")
    def runs(tree: ast.AST) -> int:
        return sum(isinstance(node, ast.Attribute) and node.attr == "run_next" for node in ast.walk(tree))

    if runs(module) != 1 or gate is None or runs(gate) != 1:
        broken.append("run_next")
    return sorted(set(broken))


def floor_imports(context: Context, item: Item) -> None:
    """Every import node of the floor module, wherever it is, against the ``43d6659c`` five-set intersection."""
    raw = context.read("head", FLOOR)
    if raw is None:
        item.fail("floor_missing")
        return
    nodes = [node for node in ast.walk(ast.parse(raw)) if isinstance(node, (ast.Import, ast.ImportFrom))]
    if any(isinstance(node, ast.ImportFrom) and node.level for node in nodes):
        item.fail("floor_relative_import")
    names = context.frozen("base", "head", "imports", {"path": FLOOR, "module": FLOOR_MODULE})
    roots = list(T_ROOTS)
    if not isinstance(names, list):
        item.fail("frozen_error")
        return
    resolved = {side: context.frozen("base", side, "resolve", {"roots": roots, "names": names})
                for side in ("base", "head")}
    host, rank = context.t_closure("base", False), context.t_closure("base", True)
    if any(error_of(value) or not isinstance(value, dict) for value in (*resolved.values(), host, rank)):
        item.fail("frozen_error")
        return
    if resolved["base"] != resolved["head"]:
        item.fail("floor_import_resolution_drift", names=sorted(
            key for key in resolved["base"] if resolved["base"][key] != resolved["head"].get(key)))
    keys = [set(context.roles("base").get(role, {})) for role in ("rank", "grade", "owner")]
    checked = []
    for name in names:
        parts = name.split(".")
        found = [len(prefix.split(".")) for prefix, path in resolved["base"].items()
                 if path is not None and (name == prefix or name.startswith(prefix + "."))]
        if not found:
            if parts[0] not in sys.stdlib_module_names:
                item.fail("floor_import_unresolved", name=name)
            continue
        if len(parts) - max(found) > 1:
            item.fail("floor_import_unresolved_submodule", name=name)
        for length in range(1, len(parts) + 1):
            path = resolved["base"].get(".".join(parts[:length]))
            if path is None:
                continue
            checked.append(path)
            in_t = path in host and path in rank
            in_roles = all(path in role_keys for role_keys in keys)
            if not (in_t and (in_roles if path.startswith("tools/") else path.startswith("src/main/python/"))):
                item.fail("floor_import_outside_bound", name=name, path=path)
    item.details["floor_imports"] = sorted(set(checked))
    reach = context.frozen("base", "head", "closure", {"roots": roots, "entries": [FLOOR_MODULE]})
    if error_of(reach) or not isinstance(reach, dict):
        item.fail("frozen_error")
    elif set(FLOOR_FORBIDDEN) & set(reach):
        item.fail("floor_reaches_attempt", paths=sorted(set(FLOOR_FORBIDDEN) & set(reach)))


def item_6(context: Context) -> Item:
    item = Item("6")
    roles_and_map(context, item)
    ast_bounds(context, item)
    floor_imports(context, item)
    item.details["allowances"] = {path: scope.describe() for path, scope in ALLOWANCES.items()}
    return item
