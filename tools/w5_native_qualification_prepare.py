"""Emit one W5 native qualification attempt binding and the mechanical exact-review fields the runner reads.

The binding is the reviewed draft re-encoded canonically and accepted by the runner's own parser against the live
filesystem. The review fields are derived, never asserted: the binding digest, the projection's bundle, grant and
preparation identity, the predecessor result digest (equal in the projection and on disk), the in-tree host source
census (each working file equal to its HEAD blob), and exactly one successor start. ``verdict`` is never emitted;
the exact reviewer adds it to these fields to produce the review file the runner takes with ``--review``.
"""

import argparse
import json
from pathlib import Path

from retrieval_supplement_primitives import strict_json
from run_w5_generated_qualification import HOST_SOURCES
from w5_native_qualification_attempt import (
    enc, git, load, parse_attempt_binding, put, read_attempt_binding, require_host, sha,
)

SOURCE = Path(__file__).resolve().parents[1]
BINDING_NAME = "private/attempt-binding.json"
FIELDS_NAME = "private/exact-review-fields.json"
REVIEW_FIELDS = frozenset({
    "attempt_binding_sha256", "bundle_sha256", "grant_sha256", "host_source_sha256s", "predecessor_terminal_sha256",
    "preparation_identity_sha256", "successor_starts",
})
_MAX_DRAFT = 16384


def render_attempt_binding(value):
    """The canonical binding bytes, refused unless the runner's parser accepts them as they stand."""
    raw = enc(value)
    return raw, parse_attempt_binding(raw, expected_sha256=sha(raw))


def host_source_sha256s(repo):
    """The runner's exact host census: every working file must equal its HEAD blob."""
    rows = {}
    for name in sorted(HOST_SOURCES):
        head = git(repo, "show", "HEAD:" + name)
        require_host((repo / name).read_bytes() == head, "prepare_host_source:" + name)
        rows[name] = sha(head)
    return rows


def review_fields(binding, repo):
    """Every exact-review field the runner reads except the reviewer's verdict."""
    projection = load(binding.projection_evidence)
    require_host(type(projection) is dict and all(type(projection.get(name)) is str for name in (
        "bundle_sha256", "draft_grant_sha256", "predecessor_terminal_sha256", "preparation_identity_sha256")),
        "prepare_projection_evidence")
    require_host(sha((binding.projection / "bundle.json").read_bytes()) == projection["bundle_sha256"]
                 and sha((binding.projection / "grant-review-draft.json").read_bytes())
                 == projection["draft_grant_sha256"], "prepare_projection")
    terminal = sha(binding.predecessor.terminal.read_bytes())
    require_host(projection["predecessor_terminal_sha256"] == terminal, "prepare_predecessor_terminal")
    return {
        "attempt_binding_sha256": binding.sha256, "bundle_sha256": projection["bundle_sha256"],
        "grant_sha256": projection["draft_grant_sha256"], "host_source_sha256s": host_source_sha256s(repo),
        "predecessor_terminal_sha256": terminal,
        "preparation_identity_sha256": projection["preparation_identity_sha256"], "successor_starts": 1,
    }


def prepare(draft, repo=SOURCE):
    """Write the binding and the review fields as new private records under the bound run root."""
    raw, binding = render_attempt_binding(draft)
    require_host(len(binding.protected_checkouts) > 0, "protected_empty")
    fields = enc(review_fields(binding, repo))
    put(binding.run_root, BINDING_NAME, raw)
    try:
        read_attempt_binding(binding.run_root / BINDING_NAME, sha(raw))
    except BaseException:
        (binding.run_root / BINDING_NAME).unlink()
        raise
    put(binding.run_root, FIELDS_NAME, fields)
    return {"attempt_binding_sha256": sha(raw), "exact_review_fields_sha256": sha(fields),
            "run_root": str(binding.run_root)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--binding-draft", required=True, type=Path, help="attempt binding JSON to validate and emit")
    args = parser.parse_args(argv)
    report = prepare(strict_json(args.binding_draft.read_bytes(), maximum_bytes=_MAX_DRAFT))
    print(json.dumps(report, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
