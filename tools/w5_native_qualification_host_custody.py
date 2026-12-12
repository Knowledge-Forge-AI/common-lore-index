"""Host custody primitives and loaded-source provenance for the in-tree W5 native qualification host.

Extracted unchanged from ``w5_native_qualification_attempt`` (CLOE-RC010-CI175-FIXES1) to keep that module within the
file-length profile; ``w5_native_qualification_attempt`` re-exports every name, and the exact review pins this file
as a host source. ``read_host_closure`` reads the reviewed host import census only as committed at HEAD, and
``verify_loaded_sources`` requires every loaded repository module to be pinned there, equal to its HEAD blob and
compiled from source. Every host safety check raises ValueError through ``require_host``.
"""

import sys

if not __debug__ or sys.flags.optimize:
    raise RuntimeError("generated qualification requires non-optimized Python")

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess

from retrieval_supplement_primitives import strict_json
from retrieval_w5_matched_inputs import require_match

LOADED_SOURCE_ROOTS = ("tools", "src/main/python", "src/test/support/python")
HOST_CLOSURE = "tools/w5_native_qualification_host_closure.json"
HOST_CLOSURE_SCHEMA = "cloe-w5-native-qualification-host-closure-v1"
HOST_CLOSURE_FIELDS = frozenset({"schema", "entries", "roots", "members"})
_OBJECT = re.compile(r"[0-9a-f]{40}")
_HEX = re.compile(r"[0-9a-f]{64}")

sha = lambda raw: hashlib.sha256(raw).hexdigest()
enc = lambda value: (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
load = lambda path: json.loads(path.read_bytes())


def require_host(condition, code):
    """Every host safety check raises ValueError, never RuntimeError, and never depends on assert."""
    require_match(condition, "w5_qualification_host_" + code)


def git(root, *args):
    result = subprocess.run(["git", *args], cwd=root,
                            env=os.environ | {"GIT_OPTIONAL_LOCKS": "0"},
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=False)
    if result.returncode:
        raise RuntimeError("bounded Git observation failed")
    return result.stdout


def git_blob_id(raw):
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest()


def head_blobs(repo):
    """Exact HEAD blob identities for every file under the loaded-source roots."""
    rows = {}
    for entry in git(repo, "ls-tree", "-r", "-z", "--full-tree", "HEAD", "--", *LOADED_SOURCE_ROOTS).split(b"\0"):
        if entry:
            meta, name = entry.split(b"\t", 1)
            _mode, kind, oid = meta.decode("ascii").split(" ")
            require_host(kind in ("blob", "commit") and _OBJECT.fullmatch(oid) is not None, "head_tree")
            rows[name.decode("utf-8")] = oid
    return rows


def parse_host_closure(raw):
    """The reviewed host import census: canonical bytes, the runtime roots, and a repository path to sha256 map."""
    try:
        value = strict_json(raw, maximum_bytes=1024 * 1024) if type(raw) is bytes else None
    except ValueError:
        value = None
    require_host(type(value) is dict and set(value) == HOST_CLOSURE_FIELDS and raw == enc(value)
                 and value["schema"] == HOST_CLOSURE_SCHEMA and value["roots"] == list(LOADED_SOURCE_ROOTS)
                 and type(value["entries"]) is list and type(value["members"]) is dict and value["members"]
                 and all(type(name) is str and name.endswith(".py") and name.startswith(tuple(
                     root + "/" for root in LOADED_SOURCE_ROOTS)) and type(pin) is str and _HEX.fullmatch(pin)
                         for name, pin in value["members"].items()), "host_closure")
    return dict(value["members"]) if type(value) is dict else {}


def read_host_closure(repo):
    """The census as committed: the working file must equal its HEAD blob (the review or the tree pins HEAD)."""
    raw = (repo / HOST_CLOSURE).read_bytes()
    require_host(git(repo, "show", "HEAD:" + HOST_CLOSURE) == raw, "host_closure_head")
    return parse_host_closure(raw)


def verify_loaded_sources(repo, *, pins, modules=None, dont_write_bytecode=None, blobs=None, prefixes=None):
    """Every loaded repository module is pinned, the HEAD blob compiled from source; nothing shadows the repository.

    Modules come only from the three repository roots or from the interpreter's own prefixes. A module from any
    other origin, an interpreter-side module whose top-level name the repository also provides, a repository
    module missing from the reviewed host import census ``pins`` or differing from its pin, a repository module
    that differs from HEAD, and a repository module with a bytecode cache present all refuse.
    """
    require_host(type(pins) is dict and bool(pins), "loaded_source_pins")
    modules = sys.modules if modules is None else modules
    require_host(sys.dont_write_bytecode if dont_write_bytecode is None else dont_write_bytecode, "bytecode_writes")
    roots = tuple(repo / root for root in LOADED_SOURCE_ROOTS)
    if prefixes is None:
        prefixes = {Path(p).resolve() for p in (sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix)}
    blobs = head_blobs(repo) if blobs is None else blobs
    checked = 0
    for name, module in sorted(list(modules.items()), key=lambda item: item[0]):
        filename = getattr(module, "__file__", None)
        if filename is None:
            continue
        path = Path(filename)
        require_host(path.is_absolute() and path.resolve() == path, "loaded_source_path:" + name)
        if any(path.is_relative_to(root) for root in roots):
            relative = path.relative_to(repo).as_posix()
            raw = path.read_bytes()
            require_host(relative in pins, "loaded_source_unpinned:" + relative)
            require_host(pins[relative] == sha(raw), "loaded_source_pin:" + relative)
            require_host(blobs.get(relative) == git_blob_id(raw), "loaded_source_head:" + relative)
            require_host(not Path(importlib.util.cache_from_source(str(path))).exists(),
                         "loaded_source_bytecode:" + relative)
            checked += 1
        else:
            require_host(not path.is_relative_to(repo) and any(path.is_relative_to(p) for p in prefixes),
                         "loaded_source_origin:" + name)
            top = name.split(".")[0]
            require_host(not any((root / (top + ".py")).exists() or (root / top).is_dir() for root in roots),
                         "loaded_source_shadow:" + name)
    require_host(checked > 0, "loaded_source_empty")
    return checked
