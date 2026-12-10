"""Resolve the static import closure of repository modules in the order Python searches the roots at run time.

Adopted from the reviewed NATIVE7 (v9/v11) capsule recipe walk (module names, ``import_names`` and a breadth-first
walk that enqueues every dotted prefix). Two things are explicit here that the recipe left to ``git ls-tree`` sort
order: root precedence follows the runtime ``sys.path`` order the caller passes (first root wins, as Python's path
finder does, with namespace portions used only when no regular module or package is found), and module bytes are
read from the working tree, so a census can be regenerated in the same change that edits a member. Callers that
need HEAD identity check it separately. The walk is static: it reads ``import`` statements, including ones inside
functions, and does not follow ``importlib`` calls.
"""

import ast
from collections import deque
from importlib.util import resolve_name
from pathlib import Path

from retrieval_w5_matched_inputs import require_match

_MAX_MODULE = 1024 * 1024


def import_names(raw: bytes, module: str, is_package: bool):
    """Every absolute module name an ``import`` statement in ``raw`` may bind, relative imports resolved."""
    package = module if is_package else module.rpartition(".")[0]
    for node in ast.walk(ast.parse(raw)):
        if isinstance(node, ast.Import):
            yield from (item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            name = node.module or ""
            base = resolve_name("." * node.level + name, package) if node.level else name
            yield base
            yield from (base + "." + item.name for item in node.names if item.name != "*")


def _find(directories: tuple[Path, ...], name: str):
    """One path-finder step: a regular package or a module file in the first directory wins; else namespace."""
    portions = []
    for directory in directories:
        package = directory / name
        if (package / "__init__.py").is_file():
            return package / "__init__.py", (package,)
        if (directory / (name + ".py")).is_file():
            return directory / (name + ".py"), None
        if package.is_dir():
            portions.append(package)
    return (None, tuple(portions)) if portions else None


class ModuleResolver:
    """Resolve dotted module names to repository files under an ordered tuple of roots."""

    def __init__(self, repo: Path, roots: tuple[str, ...]):
        require_match(type(roots) is tuple and bool(roots) and all(type(root) is str for root in roots),
                      "w5_static_closure_roots")
        self.repo = repo
        self.roots = tuple(repo / root for root in roots)
        self._cache: dict[str, tuple | None] = {}

    def find(self, module: str):
        """``(file or None, search path or None)`` for a resolvable name, else ``None``."""
        if module not in self._cache:
            parent, _dot, name = module.rpartition(".")
            if not parent:
                found = _find(self.roots, name)
            else:
                outer = self.find(parent)
                found = None if outer is None or outer[1] is None else _find(outer[1], name)
            self._cache[module] = found
        return self._cache[module]

    def file(self, module: str) -> Path | None:
        found = self.find(module)
        return None if found is None else found[0]


def static_closure(repo: Path, roots: tuple[str, ...], entries: tuple[str, ...]) -> dict[str, bytes]:
    """Repository-relative path to working-tree bytes for every module the entries reach statically."""
    resolver = ModuleResolver(repo, roots)
    require_match(type(entries) is tuple and bool(entries) and all(resolver.file(entry) is not None for entry in entries),
                  "w5_static_closure_entry")
    pending, files, checked = deque(entries), {}, set()
    while pending:
        module = pending.popleft()
        if module in checked:
            continue
        checked.add(module)
        path = resolver.file(module)
        if path is None:
            continue
        require_match(not path.is_symlink() and path.stat().st_size <= _MAX_MODULE, "w5_static_closure_member")
        raw = path.read_bytes()
        files[path.relative_to(repo).as_posix()] = raw
        for dependency in (module, *import_names(raw, module, path.name == "__init__.py")):
            parts = dependency.split(".")
            pending.extend(".".join(parts[:length]) for length in range(1, len(parts) + 1)
                           if ".".join(parts[:length]) not in checked)
    return files
