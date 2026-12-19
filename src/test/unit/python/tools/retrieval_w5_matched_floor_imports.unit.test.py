"""W5 recovery R1: the import bound of the floor module against the real ``43d6659c`` closures (spec section 8.1, item 6).

The ``43d6659c`` tree is rebuilt from raw git blobs (``git ls-tree`` and ``git cat-file --batch``, each blob re-hashed
against its tree id), so no checkout, attribute conversion or working-tree state enters it. Both treatment closures
are then taken exactly as section 8.1 item 5 defines them, and the floor module's imports are checked against them.

Spec/source note: item 5(b) says every rank-view closure member must be a ``roles.rank`` key. The role-source map has
no ``src/main/python`` keys (item 6 says so too; the wheel is keyed under ``installed/``), so that rule can only hold
for ``tools/`` members, and only those are checked here.
"""

import ast
from collections.abc import Iterator
from hashlib import sha1, sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import cast

import pytest

import retrieval_w5_matched_floor as floor
from w5_static_import_closure import ModuleResolver, import_names, static_closure

_REPO = Path(floor.__file__).resolve().parents[1]
_FLOOR = "tools/retrieval_w5_matched_floor.py"
_MAP = "tools/w5_role_sources/source-map-v1.json"
_POSTGRES = "tools/retrieval_w5_matched_postgres.py"
_ROOTS = ("tools", "src/main/python")
_T = tuple(f"retrieval_w5_matched_{name}" for name in (
    "baselines", "postgres", "exact", "publications", "worker_queries", "vector_read", "observer"))


def _git(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(("git", "-C", str(_REPO), *args), input=data, check=True, capture_output=True).stdout


def _blobs(commit: str, extra: frozenset[str]) -> Iterator[tuple[str, bytes]]:
    """``(path, raw bytes)`` for every regular ``*.py`` blob under the two roots, and for the ``extra`` paths."""
    listing = [line.split(b"\t", 1) for line in _git("ls-tree", "-r", "-z", commit, "--", *_ROOTS).split(b"\0") if line]
    wanted = [(meta.split(), path.decode()) for meta, path in listing]
    wanted = [(meta, path) for meta, path in wanted
              if meta[0] in (b"100644", b"100755") and (path.endswith(".py") or path in extra)]
    assert extra <= {path for _, path in wanted}
    batch = _git("cat-file", "--batch", data=b"".join(meta[2] + b"\n" for meta, _ in wanted))
    offset = 0
    for meta, path in wanted:
        end = batch.index(b"\n", offset)
        oid, kind, size = batch[offset:end].split()
        raw = batch[end + 1:end + 1 + int(size)]
        offset = end + 2 + int(size)
        assert (oid, kind) == (meta[2], b"blob") and sha1(b"blob %d\0" % len(raw) + raw).hexdigest().encode() == oid, path
        yield path, raw
    assert offset == len(batch)


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """The ``43d6659c`` tree, its role-source map, and both item 5 closures of T."""
    commit = _git("rev-parse", "--verify", "43d6659c^{commit}").decode().strip()
    old = tmp_path_factory.mktemp("base") / "tree"
    roles = json.loads(dict(_blobs(commit, frozenset((_MAP,))))[_MAP])["roles"]
    origins = frozenset(entry["tracked_origin"] for key, entry in roles["rank"].items() if key.startswith("tools/"))
    for path, raw in _blobs(commit, origins | {_MAP}):
        (old / path).parent.mkdir(parents=True, exist_ok=True)
        (old / path).write_bytes(raw)
    view = old.parent / "rank-view"
    shutil.copytree(old, view)
    placed = {}
    for key, entry in roles["rank"].items():
        if key.startswith("tools/"):
            placed[key] = (old / entry["tracked_origin"]).read_bytes()
            (view / key).write_bytes(placed[key])
    return {"tree": old, "roles": roles, "placed": placed, "host": static_closure(old, _ROOTS, _T),
            "rank": static_closure(view, _ROOTS, _T)}


def test_the_43d6659c_closures_are_the_ones_the_spec_measured(base: dict) -> None:
    """Section 8.1 item 5: 90 host-view and 92 rank-view ``tools/`` files, the two overlay imports, digests that match."""
    host, rank, roles, placed = base["host"], base["rank"], base["roles"], base["placed"]
    host_tools = {path for path in host if path.startswith("tools/")}
    rank_tools = {path for path in rank if path.startswith("tools/")}
    assert (len(host_tools), len(rank_tools)) == (90, 92)
    assert rank_tools - host_tools == {"tools/w5_matched_vector_batch.py", "tools/w5_rank_existing_study_role_read.py"}
    assert host_tools <= rank_tools
    assert {"tools/retrieval_w5_matched_attempt.py", "tools/retrieval_w5_matched_journal.py",
            "tools/retrieval_w5_matched_design.py"} <= host_tools
    overlay = (base["tree"] / roles["rank"][_POSTGRES]["tracked_origin"]).read_bytes()
    assert rank[_POSTGRES] == overlay != host[_POSTGRES]
    for path in rank_tools:
        assert path in roles["rank"] and rank[path] == placed[path], path
        assert sha256(rank[path]).hexdigest() == roles["rank"][path]["sha256"], path
    assert {path for path in host if not path.startswith("tools/")} == {
        path for path in rank if not path.startswith("tools/")}


def test_every_floor_import_is_within_the_43d6659c_bound(base: dict) -> None:
    """Section 8.1 item 6 (Appendix C, M2): every import node, wherever it is, with no ``TYPE_CHECKING`` exemption."""
    raw = (_REPO / _FLOOR).read_bytes()
    nodes = [node for node in ast.walk(ast.parse(raw)) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert nodes and all(not isinstance(node, ast.ImportFrom) or node.level == 0 for node in nodes)
    assert b"TYPE_CHECKING" not in raw
    old, head = ModuleResolver(base["tree"], _ROOTS), ModuleResolver(_REPO, _ROOTS)
    host, rank, roles = base["host"], base["rank"], base["roles"]
    resolved: set[str] = set()
    for name in set(import_names(raw, "retrieval_w5_matched_floor", False)):
        parts = name.split(".")
        files = {}
        for length in range(1, len(parts) + 1):
            prefix = ".".join(parts[:length])
            found = old.file(prefix)
            assert (found is None) is (head.file(prefix) is None), prefix
            if found is not None:
                files[prefix] = found.relative_to(base["tree"]).as_posix()
                assert files[prefix] == cast(Path, head.file(prefix)).relative_to(_REPO).as_posix(), prefix
        if not files:
            assert parts[0] in sys.stdlib_module_names, name
            continue
        # At most the last component is unresolved: a name imported from the module, never an unresolved submodule.
        assert len(parts) - max(len(prefix.split(".")) for prefix in files) <= 1, name
        for path in files.values():
            resolved.add(path)
            assert path in host and path in rank, path
            if path.startswith("tools/"):
                assert all(path in roles[role] for role in ("rank", "grade", "owner")), path
            else:
                assert path.startswith("src/main/python/"), path
    assert {path for path in resolved if path.startswith("tools/")} == {
        "tools/retrieval_supplement_primitives.py", "tools/retrieval_w5_matched_design.py",
        "tools/retrieval_w5_matched_inputs.py", "tools/retrieval_w5_matched_publications.py"}
    assert "src/main/python/common_lore_index/retrieval/lexical_envelopes.py" in resolved


def test_the_floor_module_reaches_no_module_that_imports_attempt() -> None:
    """No import cycle through ``attempt.py``'s new import: not attempt, baselines, postgres or launch, at any depth."""
    closure = static_closure(_REPO, _ROOTS, ("retrieval_w5_matched_floor",))
    forbidden = {f"tools/retrieval_w5_matched_{name}.py" for name in ("attempt", "baselines", "postgres", "launch")}
    assert "tools/retrieval_w5_matched_floor.py" in closure and not forbidden & set(closure)
