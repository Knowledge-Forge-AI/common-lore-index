"""Frozen-function driver for the W5 carry-forward check; run only as ``python -I -B <this> CODE TARGET KIND ARG``.

``CODE`` is an extracted tree whose own copies of the frozen functions run; ``TARGET`` is the tree they read.
``CODE``'s ``tools``, ``src/main/python`` and ``src/test/support/python`` go first on ``sys.path`` (the runtime
order), and every frozen module is imported statically from there, never through the checkout. The result is one
JSON document on stdout. Kinds (W5 recovery spec section 8.1):

- ``w2``: ``source_digests(matched_closure(TARGET))`` (item 3);
- ``closure``: ``static_closure(TARGET, roots, entries)`` as ``{path: sha256}`` (items 4(a) and 5);
- ``w4b``: ``context_candidate_source_files()`` of ``CODE`` itself, as ``{path: sha256}`` (item 4(b));
- ``program``: ``read_publication_program(TARGET)`` and the four program constants (item 7);
- ``imports``: ``import_names`` of one module file of ``TARGET`` (item 6, the floor module's import bound);
- ``resolve``: each dotted prefix of the given names resolved with ``ModuleResolver`` over the given roots.
"""

import hashlib
import json
from pathlib import Path
import sys


def _digests(files):
    return {path: hashlib.sha256(raw).hexdigest() for path, raw in sorted(files.items())}


def _w2(target, _argument):
    from retrieval_evaluation_source_closure import source_digests
    from retrieval_evaluation_w2_closure import matched_closure
    return source_digests(matched_closure(target))


def _closure(target, argument):
    from w5_static_import_closure import static_closure
    return _digests(static_closure(target, tuple(argument["roots"]), tuple(argument["entries"])))


def _w4b(_target, _argument):
    from retrieval_evaluation_context_custody import context_candidate_source_files
    return _digests(context_candidate_source_files())


def _program(target, _argument):
    import w5_heldout_publication_inputs as inputs
    return {"members": dict(inputs.read_publication_program(target)),
            "PROGRAM_ENTRIES": list(inputs.PROGRAM_ENTRIES), "PROGRAM_ROOTS": list(inputs.PROGRAM_ROOTS),
            "PUBLICATION_PROGRAM": list(inputs.PUBLICATION_PROGRAM),
            "OPERATIONAL_DATA": list(inputs.OPERATIONAL_DATA)}


def _imports(target, argument):
    from w5_static_import_closure import import_names
    raw = (target / argument["path"]).read_bytes()
    return sorted(set(import_names(raw, argument["module"], argument["path"].endswith("/__init__.py"))))


def _resolve(target, argument):
    from w5_static_import_closure import ModuleResolver
    resolver = ModuleResolver(target, tuple(argument["roots"]))
    resolved = {}
    for name in argument["names"]:
        parts = name.split(".")
        for length in range(1, len(parts) + 1):
            prefix = ".".join(parts[:length])
            found = resolver.file(prefix)
            resolved[prefix] = None if found is None else found.relative_to(target).as_posix()
    return resolved


_KINDS = {"w2": _w2, "closure": _closure, "w4b": _w4b, "program": _program, "imports": _imports,
          "resolve": _resolve}


def main(argv):
    code, target, kind, argument = Path(argv[1]), Path(argv[2]), argv[3], json.loads(argv[4])
    for root in reversed(("tools", "src/main/python", "src/test/support/python")):
        sys.path.insert(0, str(code / root))
    sys.stdout.write(json.dumps(_KINDS[kind](target, argument), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
