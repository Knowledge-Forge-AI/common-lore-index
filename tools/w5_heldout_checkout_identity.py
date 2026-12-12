"""Read this checkout's commit and tree and require them to be the reviewed envelope's (CALLER6, finding e).

``checkout_source`` returns the clean checkout's ``(commit, tree)``; a dirty or untracked checkout refuses. The
operational entrypoint compares it with the envelope through ``bind_reviewed_runtime``. The two maintainer
computations (``w5_heldout_rank_plan`` and ``w5_heldout_grade_plan``) call ``require_checkout`` before they read
any checkout member, so the bootstrap and program closure they hash are the reviewed commit's bytes, not only
bytes whose digests happen to match. Only ``git`` is run, read-only, with a bounded timeout and with every
inherited ``GIT_*`` variable removed (so ``GIT_DIR``, ``GIT_WORK_TREE``, ``GIT_INDEX_FILE`` or ``GIT_CONFIG_*``
cannot redirect the check); a missing ``git``, a timeout or unparseable output refuses with the bounded
``w5_heldout_operational_source`` code. Nothing is written.

Limit: the clean check sees tracked and untracked files but not git-ignored ones, and the closure digest hashes
``.py`` source only. Ignored bytecode (``__pycache__``) or interpreter startup hooks can still change what runs, so
the custody checkout must hold no ignored files and the CLIs should run with ``python -B`` (NATIVE8 item 18).
Cohort-neutral: no test support and no qualification module is imported.
"""

import os
from pathlib import Path
import re
import subprocess

from retrieval_w5_matched_inputs import require_match
from w5_heldout_reviewed_runtime import RuntimePins

_GIT_OBJECT = re.compile(r"[0-9a-f]{40}\Z")


def checkout_source(root: Path) -> tuple[str, str]:
    """Return the clean checkout's commit and tree; a dirty or untracked checkout refuses."""

    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}

    def git(*args: str) -> str:
        try:
            result = subprocess.run(("git", "--no-optional-locks", "-C", str(root), *args), stdin=subprocess.DEVNULL,
                                    capture_output=True, timeout=30, check=False, env=env)
            if result.returncode != 0:
                raise RuntimeError("w5_heldout_operational_source")
            return result.stdout.decode("ascii")
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
            raise RuntimeError("w5_heldout_operational_source") from None

    if git("status", "--porcelain", "--untracked-files=all"):
        raise RuntimeError("w5_heldout_operational_source_dirty")
    parts = git("rev-parse", "HEAD", "HEAD^{tree}").split()
    if len(parts) != 2 or not all(_GIT_OBJECT.fullmatch(part) for part in parts):
        raise RuntimeError("w5_heldout_operational_source")
    return parts[0], parts[1]


def require_checkout(runtime: RuntimePins, root: Path, code: str, *, source=checkout_source) -> None:
    """Refuse with ``code`` (or ``code + "_dirty"``) unless ``root`` is the envelope's clean commit and tree."""
    require_match(type(runtime) is RuntimePins and isinstance(root, Path) and root.is_absolute(), code)
    try:
        observed = source(root)
    except RuntimeError as error:
        require_match(False, code + ("_dirty" if str(error).endswith("_dirty") else ""))
        raise AssertionError("unreachable") from None
    require_match(observed == (runtime.commit, runtime.tree), code)
