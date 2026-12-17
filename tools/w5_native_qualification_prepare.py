"""Emit one W5 native qualification attempt binding and the mechanical exact-review fields the runner reads.

The binding is the reviewed draft re-encoded canonically and accepted by the runner's own parser against the live
filesystem. The review fields are derived, never asserted: the binding digest, the projection's bundle, grant and
preparation identity, the predecessor result digest (equal in the projection and on disk), the predecessor start
intent digest (``null`` for a refused predecessor), the binding's identity-rewritten predecessor commit
``predecessor_published_commit`` (``null`` when the binding names none; the runner proves the equivalence), the
in-tree host source census (each working file equal to its HEAD blob, including the host import census), the
projected bundle's ``qualification_failure_point`` (``null`` when absent; the projection evidence must agree), and
exactly one successor start. ``verdict`` is never emitted; the exact reviewer adds it to these fields to produce the review
file the runner takes with ``--review``. W5REC-R7: a bundle's ``qualification_expected_floor`` and
``expected_measurement_sha256`` are emitted too, only when the bundle carries them (the projection evidence must agree);
a draft may name them as optional fields, forwarded to the projection.

``--preparation-draft`` builds the attempt's inputs from this checkout instead: the rank and grade role capsules
(``guest/``), the owner and publisher capsules and the input projection with its evidence. Only run inputs come
from outside: the installed release-wheel tree, the rank and grade runtime receipts, the prior interruption inputs
and the predecessor records; an optional ``prior_successor_sha256`` names a reviewed prior-successor record in the
prior inputs (``tools/w5_native_qualification_prior_successor.py``). ``--source-checkout`` exists only to reproduce an earlier projection's candidate: it
moves only the projection's candidate, so the report carries ``reproduction_only: true`` and the runner's candidate
check refuses such a bundle at run time.
"""

import argparse
import json
from pathlib import Path

from retrieval_supplement_primitives import strict_json
from run_w5_generated_qualification import HOST_SOURCES
from w5_grade_entry_render import build_grade_capsule
from w5_native_qualification_attempt import (
    enc, git, load, parse_attempt_binding, put, read_attempt_binding, require_host, sha,
)
from w5_native_qualification_capsules import build_owner_capsule, build_publisher_capsule
from w5_native_qualification_projection import ProjectionInputs, project_supervisor_inputs
from w5_rank_entry_render import build_rank_capsule
from w5_role_capsule_io import MAP

SOURCE = Path(__file__).resolve().parents[1]
BINDING_NAME = "private/attempt-binding.json"
FIELDS_NAME = "private/exact-review-fields.json"
REVIEW_FIELDS = frozenset({
    "attempt_binding_sha256", "bundle_sha256", "grant_sha256", "host_source_sha256s", "predecessor_terminal_sha256",
    "predecessor_intent_sha256", "predecessor_published_commit", "preparation_identity_sha256", "successor_starts",
    "qualification_failure_point",
})
PREPARATION_SCHEMA = "cloe-w5-native-qualification-preparation-draft-v1"
PREPARATION_FIELDS = frozenset({
    "schema", "run_root", "map_sha256", "installed", "rank_runtime_receipt", "grade_runtime_receipt", "prior",
    "prior_bundle_sha256", "wheel_source_commit", "predecessor", "attempt", "spent_projection_evidence", "outputs",
})
# Optional: a reviewed NATIVE8 qualification failure point, written into the projected bundle only when present.
FAILURE_POINT_FIELD = "qualification_failure_point"
# Optional: the reviewed prior-successor record digest (PRIOR-REFRESH1), forwarded to the projection.
PRIOR_SUCCESSOR_FIELD = "prior_successor_sha256"
# Optional (W5REC-R7): a reviewed expected floor and expected measurement digest, emitted only when present.
EXPECTED_FIELDS = ("qualification_expected_floor", "expected_measurement_sha256")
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
    bundle = load(binding.projection / "bundle.json")
    point = bundle.get(FAILURE_POINT_FIELD) if type(bundle) is dict else None
    require_host(type(bundle) is dict and point == projection.get(FAILURE_POINT_FIELD), "prepare_failure_point")
    expected = {name: bundle[name] for name in EXPECTED_FIELDS if name in bundle}
    require_host(expected == {name: projection[name] for name in EXPECTED_FIELDS if name in projection},
                 "prepare_expected")
    intent = binding.predecessor.intent
    return {
        "attempt_binding_sha256": binding.sha256, "bundle_sha256": projection["bundle_sha256"],
        "grant_sha256": projection["draft_grant_sha256"], "host_source_sha256s": host_source_sha256s(repo),
        "predecessor_intent_sha256": None if intent is None else sha(intent.read_bytes()),
        "predecessor_published_commit": binding.predecessor.published_commit,
        "predecessor_terminal_sha256": terminal,
        "preparation_identity_sha256": projection["preparation_identity_sha256"], "successor_starts": 1,
        "qualification_failure_point": point,
    } | expected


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


def _draft_path(root, value, code, *, new=False):
    """A run-root member named relatively, with no traversal; outputs must not exist, inputs must resolve to self."""
    require_host(type(value) is str and value and not value.startswith("/")
                 and not any(part in {"", ".", ".."} for part in value.split("/"))
                 and not any(ord(c) < 32 or c in "\\:" for c in value), code)
    path = root / value
    if new:
        require_host(not path.exists() and not path.is_symlink()
                     and path.parent.resolve(strict=True) == path.parent, code)
    else:
        try:
            resolved = path.resolve(strict=True)
        except OSError:
            resolved = None
        require_host(resolved == path, code)
    return path


def prepare_inputs(draft, repo=SOURCE, *, source_checkout=None):
    """Build guest/rank, guest/grade, owner, publisher and the input projection from this checkout."""
    require_host(type(draft) is dict and PREPARATION_FIELDS <= set(draft)
                 <= PREPARATION_FIELDS | {FAILURE_POINT_FIELD, PRIOR_SUCCESSOR_FIELD, *EXPECTED_FIELDS}
                 and draft["schema"] == PREPARATION_SCHEMA, "prepare_draft_fields")
    require_host(type(draft["run_root"]) is str and Path(draft["run_root"]).is_absolute()
                 and Path(draft["run_root"]).resolve(strict=True) == Path(draft["run_root"]), "prepare_run_root")
    root = Path(draft["run_root"])
    outputs, predecessor = draft["outputs"], draft["predecessor"]
    require_host(type(outputs) is dict and set(outputs) == {"guest", "owner", "publisher", "projection", "evidence"}
                 and type(predecessor) is dict and set(predecessor) == {"result", "projection_evidence", "projection"}
                 and type(draft["spent_projection_evidence"]) is list, "prepare_draft_fields")
    out = {name: _draft_path(root, value, "prepare_output_" + name, new=True) for name, value in outputs.items()}
    given = {name: _draft_path(root, draft[name], "prepare_input_" + name)
             for name in ("installed", "rank_runtime_receipt", "grade_runtime_receipt", "prior")}
    map_raw = (repo / MAP).read_bytes()
    mapping = {"expected_map_sha256": draft["map_sha256"], "installed": given["installed"]}
    out["guest"].mkdir(mode=0o700)
    report: dict[str, object] = {
        "rank": build_rank_capsule(repo, map_raw, runtime_receipt=given["rank_runtime_receipt"].read_bytes(),
                                   output=out["guest"] / "rank", **mapping),
        "grade": build_grade_capsule(repo, map_raw, runtime_receipt=given["grade_runtime_receipt"].read_bytes(),
                                     output=out["guest"] / "grade", **mapping),
        "owner": build_owner_capsule(repo, map_raw, output=out["owner"], **mapping),
        "publisher": build_publisher_capsule(repo, map_raw, output=out["publisher"], **mapping),
    }
    report["projection"] = project_supervisor_inputs(repo if source_checkout is None else source_checkout,
                                                     ProjectionInputs(
        run_root=root, prior=given["prior"], prior_bundle_sha256=draft["prior_bundle_sha256"],
        wheel_source_commit=draft["wheel_source_commit"], owner=out["owner"], publisher=out["publisher"],
        guest=out["guest"], attempt=draft["attempt"], output=out["projection"], evidence=out["evidence"],
        predecessor_result=_draft_path(root, predecessor["result"], "prepare_predecessor"),
        predecessor_projection_evidence=_draft_path(root, predecessor["projection_evidence"], "prepare_predecessor"),
        predecessor_projection=_draft_path(root, predecessor["projection"], "prepare_predecessor"),
        spent_projection_evidence=tuple(_draft_path(root, value, "prepare_spent")
                                        for value in draft["spent_projection_evidence"]),
        failure_point=draft.get(FAILURE_POINT_FIELD), prior_successor_sha256=draft.get(PRIOR_SUCCESSOR_FIELD),
        expected_floor=draft.get(EXPECTED_FIELDS[0], False), expected_measurement_sha256=draft.get(EXPECTED_FIELDS[1]),
    ))
    report["reproduction_only"] = source_checkout is not None
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--binding-draft", type=Path, help="attempt binding JSON to validate and emit")
    mode.add_argument("--preparation-draft", type=Path, help="preparation JSON: build capsules and the projection")
    parser.add_argument("--source-checkout", type=Path,
                        help="reproduction only: a clean checkout whose HEAD is the projected candidate")
    args = parser.parse_args(argv)
    if args.binding_draft is not None:
        require_host(args.source_checkout is None, "prepare_source_checkout")
        report = prepare(strict_json(args.binding_draft.read_bytes(), maximum_bytes=_MAX_DRAFT))
    else:
        report = prepare_inputs(strict_json(args.preparation_draft.read_bytes(), maximum_bytes=_MAX_DRAFT),
                                source_checkout=args.source_checkout)
    print(json.dumps(report, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
