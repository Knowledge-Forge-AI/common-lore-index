"""Render or check the reviewed W5 native qualification host import census.

The census pins every repository module the host entry points (runner, supervisor, mailbox helper, runtime offer)
reach through static imports, resolved in the runtime ``sys.path`` order: ``tools/`` (the script directory) first,
then ``src/main/python`` and ``src/test/support/python`` as ``PYTHONPATH`` gives them. Bytes are read from the
working tree, so the census can be regenerated in the same change that edits a member; the runner and the mailbox
helper additionally require HEAD equality. ``--write`` creates the file only when it is absent; ``--check`` refuses
drift. The walk is static (see ``w5_static_import_closure``): a runtime ``importlib`` load would not be pinned, and
the runtime check refuses it as unpinned.
"""

import argparse
from pathlib import Path
import sys

from retrieval_w5_matched_inputs import require_match
from w5_native_qualification_attempt import HOST_CLOSURE, HOST_CLOSURE_SCHEMA, LOADED_SOURCE_ROOTS, enc, sha
from w5_static_import_closure import static_closure

SOURCE = Path(__file__).resolve().parents[1]
HOST_ENTRIES = (
    "run_w5_generated_qualification", "w5_native_qualification_supervisor", "w5_native_qualification_mailbox",
    "w5_native_qualification_runtime_offer",
)


def render_host_closure(repo: Path) -> bytes:
    """The canonical census bytes for this checkout's working tree."""
    files = static_closure(repo, LOADED_SOURCE_ROOTS, HOST_ENTRIES)
    return enc({"schema": HOST_CLOSURE_SCHEMA, "entries": list(HOST_ENTRIES), "roots": list(LOADED_SOURCE_ROOTS),
                "members": {name: sha(raw) for name, raw in sorted(files.items())}})


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="create the census (refuses if one exists)")
    mode.add_argument("--check", action="store_true", help="refuse unless the committed census is current")
    args = parser.parse_args(argv)
    raw, path = render_host_closure(SOURCE), SOURCE / HOST_CLOSURE
    if args.write:
        require_match(not path.exists(), "w5_host_closure_exists")
        path.write_bytes(raw)
    else:
        require_match(path.read_bytes() == raw, "w5_host_closure_drift")
    sys.stdout.write(f"{HOST_CLOSURE} {sha(raw)}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
