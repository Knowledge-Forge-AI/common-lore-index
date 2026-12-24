"""Statement-by-statement comparison for item 6 of the W5 carry-forward check (W5 recovery spec section 8.1).

A ``Scope`` is the pinned allowance for one statement list owner: the module, a class body or a function body. The
module and class bodies are compared one level deep: every statement is ``ast.dump``-identical and in order, except
the statements the scope names and the definitions it opens. An opened definition keeps its header (a function's
name, arguments, return annotation, decorators and type parameters; a class's name, bases, keywords, decorators and
type parameters) and its body is compared under its own scope. Inside an opened function the comparison recurses
into compound statements (``if``, ``for``, ``while``, ``with``, ``try``) whose header is unchanged; a nested
definition is compared whole and can never be opened, so an allowance naming it or anything inside it stays unused.

An allowance lists statements inserted (by their index path in H), replaced (by their index path at ``43d6659c``,
mapped to the H path) and removed (by their ``43d6659c`` path; R8 reading, used only where the spec replaces a
whole body by one statement). A pinned text, where given, is the ``ast.unparse`` of the H statement; ``None``
leaves the statement to a rule check. Every allowance entry must be used exactly once.
"""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

StatementPath = tuple[Any, ...]
_COMPOUND = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.TryStar)
_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_EMPTY: MappingProxyType = MappingProxyType({})


@dataclass(frozen=True)
class Scope:
    inserted: MappingProxyType = _EMPTY  # H path -> pinned text or None
    replaced: MappingProxyType = _EMPTY  # 43d6659c path -> (H path, pinned text or None)
    removed: frozenset = frozenset()
    opened: MappingProxyType = _EMPTY  # definition name at this level -> Scope

    def describe(self) -> dict[str, Any]:
        return {
            "inserted": [[list(path), text] for path, text in sorted(self.inserted.items(), key=_key)],
            "replaced": [[list(old), list(new), text] for old, (new, text) in sorted(self.replaced.items(), key=_key)],
            "removed": [list(path) for path in sorted(self.removed, key=lambda item: _key((item,)))],
            "opened": {name: scope.describe() for name, scope in sorted(self.opened.items())},
        }


def _key(item: tuple) -> str:
    return repr(item[0])


@dataclass
class Comparison:
    """What one comparison found: failures, and the statements each allowance matched."""

    failures: list[dict[str, Any]] = field(default_factory=list)
    inserted: dict[tuple[str, StatementPath], ast.stmt] = field(default_factory=dict)
    replaced: dict[tuple[str, StatementPath], tuple[ast.stmt, ast.stmt]] = field(default_factory=dict)
    removed: dict[tuple[str, StatementPath], ast.stmt] = field(default_factory=dict)

    def fail(self, code: str, where: str, path: StatementPath, source: str = "spec") -> None:
        self.failures.append({"code": code, "source": source, "where": where, "path": list(path)})


def header(node: ast.AST) -> str:
    """``ast.dump`` of a statement with its statement lists emptied (a definition's or compound's header)."""
    shell = copy.copy(node)
    for name in ("body", "orelse", "finalbody", "handlers"):
        if hasattr(shell, name):
            setattr(shell, name, [])
    return ast.dump(shell)


def compare_module(old_source: str, new_source: str, scope: Scope, where: str) -> Comparison:
    result = Comparison()
    _compare_level(ast.parse(old_source).body, ast.parse(new_source).body, scope, where, result)
    return result


def _compare_level(old: list, new: list, scope: Scope, where: str, result: Comparison) -> None:
    """Module or class body: one level, opened definitions compared under their own scopes."""
    if any(len(path) != 1 for path in (*scope.inserted, *scope.replaced, *scope.removed)):
        result.fail("allowance_path_depth", where, ())
        return
    used_open: set[str] = set()

    def nested(before: ast.stmt, after: ast.stmt, path: StatementPath, _here: StatementPath) -> bool:
        name: Any = getattr(after, "name", None)
        if not (isinstance(after, _DEFINITIONS) and type(before) is type(after) and name in scope.opened
                and getattr(before, "name", None) == name):
            return False
        used_open.add(name)
        if header(before) != header(after):
            result.fail("definition_header_changed", f"{where}.{name}", path)
        elif isinstance(after, ast.ClassDef):
            _compare_level(before.body, after.body, scope.opened[name], f"{where}.{name}", result)
        else:
            _compare_function(before.body, after.body, (), (), scope.opened[name], f"{where}.{name}", result)
        return True

    _align(old, new, (), (), scope, where, result, nested)
    for name in sorted(set(scope.opened) - used_open):
        result.fail("allowance_unused", f"{where}.{name}", ())
    _unused(scope, where, result)


def _compare_function(old: list, new: list, old_path: StatementPath, new_path: StatementPath, scope: Scope,
                      where: str, result: Comparison) -> None:
    """Function body: recursion into compound statements with unchanged headers; nested definitions whole."""
    def nested(before: ast.stmt, after: ast.stmt, old_here: StatementPath, new_here: StatementPath) -> bool:
        if not (isinstance(after, _COMPOUND) and type(before) is type(after) and header(before) == header(after)):
            return False
        for name in ("body", "orelse", "finalbody"):
            _compare_function(getattr(before, name, []), getattr(after, name, []), old_here + (name,),
                              new_here + (name,), scope, where, result)
        handlers_old = before.handlers if isinstance(before, (ast.Try, ast.TryStar)) else []
        handlers_new = after.handlers if isinstance(after, (ast.Try, ast.TryStar)) else []
        if len(handlers_old) != len(handlers_new):
            result.fail("statement_changed", where, new_here)
            return True
        for index, (a, b) in enumerate(zip(handlers_old, handlers_new)):
            if header(a) != header(b):
                result.fail("statement_changed", where, new_here + ("handlers", index))
                continue
            _compare_function(a.body, b.body, old_here + ("handlers", index), new_here + ("handlers", index),
                              scope, where, result)
        return True

    _align(old, new, old_path, new_path, scope, where, result, nested)
    if not old_path:
        _unused(scope, where, result)


def _unused(scope: Scope, where: str, result: Comparison) -> None:
    """Every inserted, replaced and removed allowance entry of ``scope`` was matched."""
    for kind, keys in (("inserted", set(scope.inserted)), ("replaced", set(scope.replaced)),
                       ("removed", set(scope.removed))):
        matched = {key[1] for key in getattr(result, kind) if key[0] == where}
        for path in sorted(keys - matched, key=repr):
            result.fail("allowance_unused", where, path)


def _align(old: list, new: list, old_path: StatementPath, new_path: StatementPath, scope: Scope, where: str,
           result: Comparison, nested) -> None:
    i = 0

    def skip_removed() -> None:
        nonlocal i
        while i < len(old) and old_path + (i,) in scope.removed:
            result.removed[(where, old_path + (i,))] = old[i]
            i += 1

    for j, statement in enumerate(new):
        here = new_path + (j,)
        if here in scope.inserted:
            result.inserted[(where, here)] = statement
            _pinned(scope.inserted[here], statement, where, here, result)
            continue
        skip_removed()
        there = old_path + (i,)
        if i >= len(old):
            result.fail("statement_added", where, here)
            return
        if there in scope.replaced:
            target, text = scope.replaced[there]
            if target != here:
                result.fail("allowance_position", where, here)
            result.replaced[(where, there)] = (old[i], statement)
            _pinned(text, statement, where, here, result)
        elif ast.dump(old[i]) != ast.dump(statement) and not nested(old[i], statement, there, here):
            result.fail("statement_changed", where, here)
        i += 1
    skip_removed()
    if i != len(old):
        result.fail("statement_removed", where, old_path + (i,))


def _pinned(text: str | None, statement: ast.stmt, where: str, path: StatementPath, result: Comparison) -> None:
    if text is not None and ast.unparse(statement) != text:
        result.fail("allowance_text", where, path)
