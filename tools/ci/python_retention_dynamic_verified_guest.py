"""Closed retention recipe for digest-verified W5 guest execution (ADR 0066, CI175-FIXES3 amendment).

One record admits exactly one dynamic call in a ``tools/w5_*.py`` guest bootstrap or startup:

* ``run_path_entry``: ``run_path(str(<operand>))["<selector>"]``, preceded in the same statement list by the
  guard call ``<guard>(<operand>, <bundle>["<key>"], ...)``;
* ``exec_compiled``: ``exec(compile(<operand>, <filename>, "exec"), <namespace>)``, where the operand is bound
  once from ``<guard>(..., sys.argv[<n>], ...)`` in the same function, or reaches the function as one
  positional parameter from its only caller, which binds it that way; ``exec`` and ``compile`` are one pair;
* ``locked_import``: ``import_module("numpy" | "onnxruntime" | "tokenizers")`` in the only function whose only
  caller first installs the hash-locked offline requirements and inserts that site at ``sys.path`` index 0 or 1,
  ahead of the interpreter's own entries; all three are declared together and bind the supplement guest recipe's
  locked artifact and kernel identities.

Each guard is a module-level function of the owner, so ``owner_sha256`` binds its bytes. The full guard call is
bound by fingerprint, its digest argument must have the shape ``<name>["<key>"]`` or ``sys.argv[<n>]``, the guard
statement must dominate the call, and the operand is bound exactly once. The validator does not trace where
``<name>`` came from, nor whether ``sys`` is rebound; those stay with ``owner_sha256`` review. Any other dynamic
call in the owner has no record and stays uncertain. No project dependency edge is created.
"""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path
import re
from typing import Any, Iterator, Mapping, Sequence

from ci.python_retention_dynamic_recipes import fingerprint
from ci import python_retention_dynamic_supplement_guest as locked

SCHEMA = "verified-guest-execution-v1"
RECIPE = "verified_guest_execution"
OWNER = re.compile(r"tools/w5_[a-z0-9_]+\.py")
KINDS = {"run_path_entry": {"run_path"}, "exec_compiled": {"exec", "compile"}, "locked_import": {"import_module"}}
MODES = {"run_path_entry": {"same_block_call"}, "exec_compiled": {"same_function_assignment", "caller_assignment"},
         "locked_import": {"locked_site"}}
PARAMETER_KEYS = {"schema", "shape", "line", "operand", "selector", "guard", "artifacts"}
GUARD_KEYS = {"mode", "function", "call", "fingerprint", "digest"}
MODULES = locked.MODULES
INSTALL_FLAGS = ("--no-index", "--only-binary=:all:", "--require-hashes", "--no-deps")
ARTIFACTS = {
    "artifact_source_identity_sha256": locked.ARTIFACT_SOURCE_IDENTITY,
    "artifact_pin_document_sha256": locked.ARTIFACT_PIN_DOCUMENT,
    "artifacts_source_path": locked.ARTIFACTS_SOURCE_PATH,
    "artifacts_source_sha256": locked.ARTIFACTS_SOURCE_SHA256,
    "kernel_source_path": locked.KERNEL_SOURCE_PATH,
    "kernel_source_sha256": locked.KERNEL_SOURCE_SHA256,
    "versions": locked.VERSIONS,
}


def _refuse(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError("verified guest: " + message)


def _parameters(parameters: Mapping[str, Any]) -> None:
    _refuse(set(parameters) == PARAMETER_KEYS and parameters["schema"] == SCHEMA
            and parameters["shape"] in KINDS and type(parameters["line"]) is int
            and isinstance(parameters["operand"], str) and parameters["operand"].isidentifier()
            and isinstance(parameters["guard"], dict) and set(parameters["guard"]) == GUARD_KEYS,
            "declaration parameters are not closed")
    guard, shape = parameters["guard"], parameters["shape"]
    _refuse(guard["mode"] in MODES[shape] and all(isinstance(guard[k], str) and guard[k].isidentifier()
                                                  for k in ("function", "call"))
            and isinstance(guard["fingerprint"], str) and isinstance(guard["digest"], dict), "guard declaration")
    selector = parameters["selector"]
    _refuse(isinstance(selector, str) if shape == "run_path_entry" else selector is None, "selector declaration")
    _refuse((parameters["artifacts"] == ARTIFACTS) if shape == "locked_import" else parameters["artifacts"] is None,
            "locked artifact identity differs")


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _module_function(tree: ast.Module, name: str) -> ast.FunctionDef:
    found = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
    _refuse(len(found) == 1 and _bindings(tree, name) == 1, f"{name} is not one unrebound module function")
    return found[0]


def _bindings(tree: ast.AST, name: str) -> int:
    """Every way ``name`` can be bound in ``tree``; a module function or import counts once."""
    count = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, (ast.Store, ast.Del)):
            count += 1
        elif isinstance(node, ast.arg) and node.arg == name:
            count += 1
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name:
            count += 1
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            count += sum((alias.asname or alias.name.split(".")[0]) == name for alias in node.names)
        elif isinstance(node, (ast.Global, ast.Nonlocal)) and name in node.names:
            count += 1
    return count


def _enclosing(tree: ast.Module, parents: Mapping[ast.AST, ast.AST], call: ast.AST) -> ast.FunctionDef:
    node = parents.get(call)
    while node is not None and not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda,
                                                     ast.ClassDef)):
        node = parents.get(node)
    _refuse(isinstance(node, ast.FunctionDef) and node in tree.body, "call is not in one module-level function")
    assert isinstance(node, ast.FunctionDef)
    return node


def _blocks(function: ast.FunctionDef) -> Iterator[list[ast.stmt]]:
    for node in ast.walk(function):
        for field in ("body", "orelse", "finalbody"):
            value = getattr(node, field, None)
            if isinstance(value, list) and value and all(isinstance(item, ast.stmt) for item in value):
                yield value


def _closed_try(node: ast.stmt) -> bool:
    return (isinstance(node, ast.Try) and not node.orelse and not node.finalbody and bool(node.handlers)
            and all(isinstance(handler.body[-1], (ast.Return, ast.Raise)) for handler in node.handlers))


def _dominates(function: ast.FunctionDef, guard: ast.stmt, *later: ast.AST) -> bool:
    """``guard`` (or a closed try holding it directly) precedes, in one list, distinct later statements holding
    each of ``later`` in order; a guard failure therefore never reaches them."""
    for block in _blocks(function):
        for index, statement in enumerate(block):
            if statement is guard or (_closed_try(statement) and guard in getattr(statement, "body", ())):
                rest = block[index + 1:]
                positions = [next((i for i, item in enumerate(rest) if target in set(ast.walk(item))), -1)
                             for target in later]
                if min(positions) >= 0 and all(a < b for a, b in zip(positions, positions[1:])):
                    return True
    return False


def _guard_call(node: ast.AST, guard: Mapping[str, Any]) -> ast.Call | None:
    value = node.value if isinstance(node, (ast.Expr, ast.Assign)) else None
    if (isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == guard["call"]
            and fingerprint(value) == guard["fingerprint"]):
        return value
    return None


def _digest(call: ast.Call, digest: Mapping[str, Any], operand: str) -> None:
    position = digest.get("position")
    _refuse(isinstance(position, int) and type(position) is int and 0 <= position < len(call.args) and not any(
        isinstance(arg, ast.Starred) for arg in call.args), "guard digest position")
    assert isinstance(position, int)
    arg = call.args[position]
    if digest.get("kind") == "bundle" and set(digest) == {"kind", "position", "name", "key"}:
        shape = isinstance(arg, ast.Subscript) and isinstance(arg.value, ast.Name) and arg.value.id == digest["name"] \
            and isinstance(arg.slice, ast.Constant) and arg.slice.value == digest["key"]
    elif digest.get("kind") == "argv" and set(digest) == {"kind", "position", "index"}:
        shape = isinstance(arg, ast.Subscript) and isinstance(arg.value, ast.Attribute) \
            and isinstance(arg.value.value, ast.Name) and arg.value.value.id == "sys" and arg.value.attr == "argv" \
            and isinstance(arg.slice, ast.Constant) and arg.slice.value == digest["index"]
    else:
        shape = False
    _refuse(shape and not any(isinstance(n, ast.Name) and n.id == operand for n in ast.walk(arg)),
            "guard digest is not a pinned bundle or argv value")


def _assigned_by_guard(function: ast.FunctionDef, name: str, guard: Mapping[str, Any]) -> ast.Assign:
    """``name`` is bound exactly once, by an assignment from the declared guard call."""
    _refuse(_bindings(function, name) == 1, f"{name} is not bound exactly once")
    found = [node for node in ast.walk(function) if isinstance(node, ast.Assign) and len(node.targets) == 1
             and name in {n.id for n in ast.walk(node.targets[0]) if isinstance(n, ast.Name)}]
    _refuse(len(found) == 1 and _guard_call(found[0], guard) is not None, f"{name} is not bound by the guard")
    return found[0]


def _run_path(tree: ast.Module, function: ast.FunctionDef, call: ast.Call, parents: Mapping[ast.AST, ast.AST],
              parameters: Mapping[str, Any]) -> None:
    operand, guard = parameters["operand"], parameters["guard"]
    imports = [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "runpy" and n.level == 0]
    _refuse(len(imports) == 1 and [(a.name, a.asname) for a in imports[0].names] == [("run_path", None)]
            and _bindings(tree, "run_path") == 1 and _bindings(tree, "str") == 0, "run_path binding is not closed")
    arg = call.args[0] if len(call.args) == 1 and not call.keywords else None
    _refuse(isinstance(call.func, ast.Name) and call.func.id == "run_path" and isinstance(arg, ast.Call)
            and isinstance(arg.func, ast.Name) and arg.func.id == "str" and not arg.keywords
            and len(arg.args) == 1 and isinstance(arg.args[0], ast.Name) and arg.args[0].id == operand,
            "run_path call shape")
    selected = parents.get(call)
    _refuse(isinstance(selected, ast.Subscript) and selected.value is call and isinstance(selected.slice, ast.Constant)
            and selected.slice.value == parameters["selector"], "run_path entry selector")
    _refuse(guard["function"] == function.name and _bindings(function, operand) == 1
            and not any(a.arg == operand for a in ast.walk(function.args) if isinstance(a, ast.arg)),
            "run_path operand is not bound once in its function")
    assignment = [n for n in ast.walk(function) if isinstance(n, ast.Assign)
                  and [t.id for t in n.targets if isinstance(t, ast.Name)] == [operand] and len(n.targets) == 1]
    guards = [n for n in ast.walk(function) if isinstance(n, ast.Expr) and _guard_call(n, guard) is not None]
    _module_function(tree, guard["call"])
    _refuse(len(assignment) == 1 and len(guards) == 1, "run_path guard is not unique")
    guard_call = _guard_call(guards[0], guard)
    assert guard_call is not None
    _refuse(bool(guard_call.args) and isinstance(guard_call.args[0], ast.Name) and guard_call.args[0].id == operand,
            "run_path guard does not verify the operand")
    _digest(guard_call, guard["digest"], operand)
    _refuse(_dominates(function, assignment[0], guards[0], call), "run_path guard does not dominate the call")


def _exec_pair(call: ast.Call, kind: str, parents: Mapping[ast.AST, ast.AST]) -> tuple[ast.Call, ast.Call]:
    outer = call if kind == "exec" else parents.get(call)
    _refuse(isinstance(outer, ast.Call) and isinstance(outer.func, ast.Name) and outer.func.id == "exec"
            and len(outer.args) == 2 and not outer.keywords and isinstance(parents.get(outer), ast.Expr),
            "exec call shape")
    assert isinstance(outer, ast.Call)
    inner = outer.args[0]
    _refuse(isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id == "compile"
            and len(inner.args) == 3 and not inner.keywords and isinstance(inner.args[2], ast.Constant)
            and inner.args[2].value == "exec" and (kind == "exec" or inner is call), "compile call shape")
    assert isinstance(inner, ast.Call)
    return outer, inner


def _exec_compiled(tree: ast.Module, function: ast.FunctionDef, call: ast.Call, parents: Mapping[ast.AST, ast.AST],
                   parameters: Mapping[str, Any], kind: str) -> tuple[ast.Call, ast.Call]:
    operand, guard = parameters["operand"], parameters["guard"]
    outer, inner = _exec_pair(call, kind, parents)
    _refuse(_bindings(tree, "exec") == 0 and _bindings(tree, "compile") == 0, "exec or compile is rebound")
    _refuse(isinstance(inner.args[0], ast.Name) and inner.args[0].id == operand, "compile operand")
    _module_function(tree, guard["call"])
    if guard["mode"] == "same_function_assignment":
        _refuse(guard["function"] == function.name and operand not in {a.arg for a in ast.walk(function.args)
                                                                        if isinstance(a, ast.arg)},
                "guarded operand must be local")
        holder, bound, site = function, operand, outer
    else:
        positional = [a.arg for a in function.args.args]
        _refuse(operand in positional and _bindings(function, operand) == 1, "operand parameter is rebound")
        holder = _module_function(tree, guard["function"])
        _module_function(tree, function.name)
        callers = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                   and n.func.id == function.name]
        _refuse(len(callers) == 1 and _enclosing(tree, parents, callers[0]) is holder and not callers[0].keywords
                and len(callers[0].args) == len(positional), "operand caller is not unique")
        passed = callers[0].args[positional.index(operand)]
        _refuse(isinstance(passed, ast.Name), "operand caller does not pass one name")
        assert isinstance(passed, ast.Name)
        bound, site = passed.id, callers[0]
    assignment = _assigned_by_guard(holder, bound, guard)
    guard_call = _guard_call(assignment, guard)
    assert guard_call is not None
    _digest(guard_call, guard["digest"], bound)
    _refuse(_dominates(holder, assignment, site), "exec guard does not dominate the call")
    return outer, inner


def _locked_import(tree: ast.Module, function: ast.FunctionDef, call: ast.Call, parents: Mapping[ast.AST, ast.AST],
                   parameters: Mapping[str, Any], repo_root: Path) -> list[ast.Call]:
    guard = parameters["guard"]
    for key in ("artifacts_source", "kernel_source"):
        path, digest = ARTIFACTS[key + "_path"], ARTIFACTS[key + "_sha256"]
        source = repo_root / str(path)
        _refuse(source.is_file() and not source.is_symlink()
                and hashlib.sha256(source.read_bytes()).hexdigest() == digest, "locked artifact source drift")
    local = [n for n in function.body if isinstance(n, ast.ImportFrom) and n.module == "importlib" and n.level == 0]
    _refuse(len(local) == 1 and [(a.name, a.asname) for a in local[0].names] == [("import_module", None)]
            and _bindings(tree, "import_module") == 1 and _bindings(tree, "importlib") == 0,
            "import_module binding is not closed")
    sites = sorted((n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id == "import_module"), key=lambda n: n.lineno)
    _refuse(tuple(n.args[0].value if len(n.args) == 1 and not n.keywords and isinstance(n.args[0], ast.Constant)
                  else None for n in sites) == MODULES
            and all(_enclosing(tree, parents, n) is function and isinstance(parents.get(n), ast.Assign)
                    and parents.get(parents[n]) is function for n in sites)
            and call in sites and parameters["operand"] == MODULES[sites.index(call)], "locked import sites")
    prepare = _module_function(tree, guard["call"])
    constants = {n.value for n in ast.walk(prepare) if isinstance(n, ast.Constant)}
    imported = {(n.module, a.name) for n in ast.walk(prepare) if isinstance(n, ast.ImportFrom) for a in n.names}
    _refuse(set(INSTALL_FLAGS) <= constants and {("retrieval_semantic_generator_artifacts", "derive_offline_requirements"),
                                                 ("retrieval_semantic_generator_artifacts", "verify_artifact_directory")}
            <= imported, "offline requirements are not hash-locked")
    holder = _module_function(tree, guard["function"])
    _module_function(tree, function.name)
    callers = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == function.name]
    _refuse(len(callers) == 1 and _enclosing(tree, parents, callers[0]) is holder, "locked caller is not unique")
    named = [node.targets[0] for node in ast.walk(holder) if isinstance(node, ast.Assign) and len(node.targets) == 1
             and isinstance(node.targets[0], ast.Name) and _guard_call(node, guard) is not None]
    _refuse(len(named) == 1 and isinstance(named[0], ast.Name), "locked site is not one guarded name")
    assert isinstance(named[0], ast.Name)
    name = named[0].id
    site = _assigned_by_guard(holder, name, guard)
    guard_call = _guard_call(site, guard)
    assert guard_call is not None
    _digest(guard_call, guard["digest"], name)
    inserts = [n for n in ast.walk(holder) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr == "insert" and ast.unparse(n.func.value) == "sys.path" and len(n.args) == 2
               and isinstance(n.args[0], ast.Constant) and type(n.args[0].value) is int and n.args[0].value in (0, 1)
               and ast.unparse(n.args[1]) == f"str({name})"]
    _refuse(len(inserts) == 1 and _dominates(holder, site, inserts[0], callers[0]),
            "locked site is not installed before the guest imports")
    return sites


def _peers(record: Mapping[str, Any], active: Sequence[Mapping[str, Any]], parameters: Mapping[str, Any],
           expected: Mapping[str, str]) -> None:
    """The declaration group is complete: each expected (fingerprint, kind) appears once with shared parameters."""
    shared = {k: v for k, v in parameters.items() if k not in {"operand", "line"}}
    peers = [r for r in active if r.get("recipe") == RECIPE and r.get("owner") == record.get("owner")
             and r.get("symbol") == record.get("symbol") and r.get("parameters", {}).get("shape") == parameters["shape"]
             and (parameters["shape"] == "locked_import" or r.get("parameters", {}).get("line") == parameters["line"])]
    _refuse(sorted((str(r.get("fingerprint")), str(r.get("kind"))) for r in peers) == sorted(expected.items())
            and all({k: v for k, v in r["parameters"].items() if k not in {"operand", "line"}} == shared
                    and r.get("targets") == [] for r in peers), "declaration group is partial or differs")


def verified_guest_execution(
    call: ast.Call, tree: ast.AST, parameters: Mapping[str, Any], repo_root: Path,
    module_paths: Mapping[str, str], *, record: Mapping[str, Any], active_records: Sequence[Mapping[str, Any]],
) -> set[tuple[str, str]]:
    """Admit one digest-verified guest call; return no project targets."""
    _parameters(parameters)
    _refuse(isinstance(tree, ast.Module) and OWNER.fullmatch(str(record.get("owner"))) is not None
            and record.get("targets") == [] and str(record.get("test")).startswith("src/test/unit/python/tools/"),
            "owner, test or targets outside the recipe")
    assert isinstance(tree, ast.Module)
    shape, kind = parameters["shape"], str(record.get("kind"))
    _refuse(kind in KINDS[shape] and call.lineno == parameters["line"], "record kind or line")
    parents = _parents(tree)
    function = _enclosing(tree, parents, call)
    _refuse(function.name == record.get("symbol"), "record symbol")
    # Discharge is keyed on (kind, symbol, fingerprint): an identical second call in the function would ride along.
    _refuse(sum(isinstance(node, ast.Call) and fingerprint(node) == record.get("fingerprint")
                for node in ast.walk(function)) == 1, "an identical dynamic call shares the declared function")
    if shape == "run_path_entry":
        _run_path(tree, function, call, parents, parameters)
        expected = {fingerprint(call): "run_path"}
    elif shape == "exec_compiled":
        outer, inner = _exec_compiled(tree, function, call, parents, parameters, kind)
        expected = {fingerprint(outer): "exec", fingerprint(inner): "compile"}
    else:
        expected = {fingerprint(site): "import_module"
                    for site in _locked_import(tree, function, call, parents, parameters, repo_root)}
    _refuse(expected.get(str(record.get("fingerprint"))) == kind, "record fingerprint")
    _peers(record, active_records, parameters, expected)
    return set()


__all__ = ["RECIPE", "SCHEMA", "verified_guest_execution"]
