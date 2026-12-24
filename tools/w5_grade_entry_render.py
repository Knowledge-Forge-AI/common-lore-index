"""Render the W5 grade role entry and build the grade role capsule from the candidate checkout.

The template ``tools/w5_role_templates/grade-entry.template`` is the executed NATIVE7 (v11) ``entry/grade.py`` with
two sentinels, each present exactly once: the bootstrap digest and the grade runtime receipt digest the entry passes
to ``run_grade_guest``. Rendering it with the in-tree bootstrap digest (``83e5bb56``) and the v11 grade runtime
receipt digest (``97283454``) reproduces the executed NATIVE7 entry ``d0ee688c`` byte for byte; since PRIOR-REFRESH1
the source-map pin is the render of the CI176 receipt ``de9069f1`` (release wheel ``f378e4ce``), ``b9cba1fa``. The
grade receipt names public artifact digests only; its model profile and requirements are null, as the guest runtime
view requires for grade.

Every check raises ``ValueError`` through ``require_match``; nothing depends on ``assert``.
"""

import argparse
import ast
import json
from pathlib import Path
import symtable

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_inputs import require_match
from w5_native_source_projection import project_role_source
from w5_role_capsule_io import MAP, bare_hex, installed_members, require_new_output, role_census, sha, write_private
from w5_role_source_bootstrap import MANIFEST_LIMIT, MEMBER_LIMIT, verify_source

SOURCE = Path(__file__).resolve().parents[1]
TEMPLATE = "tools/w5_role_templates/grade-entry.template"
BOOTSTRAP = "tools/w5_role_source_bootstrap.py"
ENTRY = "entry/grade.py"
RUNTIME_RECEIPT_FIELDS = frozenset({
    "artifact_profile_sha256", "release_wheel_sha256", "requirements_sha256", "role", "runtime_archive_sha256",
})
CONTROLS = ("role-runtime.json", "role-source-manifest.json")
_KEYWORDS = ("bootstrap_sha256", "runtime_receipt_sha256")
_MAX_TEMPLATE = 64 * 1024


def read_template(repo: Path) -> bytes:
    return read_member(repo, TEMPLATE, max_bytes=_MAX_TEMPLATE)


def render_grade_entry(template: bytes, *, bootstrap_sha256: str, runtime_receipt_sha256: str) -> bytes:
    """Substitute each sentinel exactly once, then prove the entry's one ``run_grade_guest`` call."""
    keywords = {name: bare_hex(value, "w5_grade_entry_render_digest") for name, value in
                zip(_KEYWORDS, (bootstrap_sha256, runtime_receipt_sha256), strict=True)}
    values = {f"@{name.upper()}@": value for name, value in keywords.items()}
    require_match(type(template) is bytes and template.count(b"@") == 2 * len(values)
                  and all(template.count(sentinel.encode()) == 1 for sentinel in values),
                  "w5_grade_entry_render_template")
    rendered = template
    for sentinel, value in values.items():
        rendered = rendered.replace(sentinel.encode(), value.encode())
    require_match(b"@" not in rendered, "w5_grade_entry_render_template")
    try:
        tree = ast.parse(rendered, filename=ENTRY)
        # Scope analysis without code generation (CI175-FIXES3); the entry runs only in its guest.
        symtable.symtable(rendered.decode("utf-8"), ENTRY, "exec")
    except SyntaxError:
        raise ValueError("matched_input:w5_grade_entry_render_syntax") from None
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
             and node.func.id == "run_grade_guest"]
    literals = {} if len(calls) != 1 else {item.arg: item.value.value for item in calls[0].keywords
                                            if isinstance(item.value, ast.Constant)}
    require_match(len(calls) == 1 and len(literals) == len(calls[0].keywords) == len(keywords)
                  and literals == keywords and [ast.unparse(arg) for arg in calls[0].args] == ["sys.argv[1:]"],
                  "w5_grade_entry_render_call")
    return rendered


def runtime_receipt_sha256(raw: bytes) -> str:
    """The exact canonical grade receipt: public wheel and archive digests, null model profile and requirements."""
    require_match(type(raw) is bytes, "w5_grade_capsule_runtime_receipt")
    receipt = strict_json(raw, maximum_bytes=MANIFEST_LIMIT)
    require_match(type(receipt) is dict and set(receipt) == RUNTIME_RECEIPT_FIELDS and receipt["role"] == "grade"
                  and canonical_bytes(receipt) == raw
                  and receipt["artifact_profile_sha256"] is None and receipt["requirements_sha256"] is None,
                  "w5_grade_capsule_runtime_receipt")
    for name in ("release_wheel_sha256", "runtime_archive_sha256"):
        bare_hex(receipt[name], "w5_grade_capsule_runtime_receipt")
    return sha(raw)


def build_grade_capsule(repo: Path, map_raw: bytes, *, expected_map_sha256: str, installed: Path,
                        runtime_receipt: bytes, output: Path) -> dict:
    """Render, check against the map and the in-tree reader, and write one new grade role capsule."""
    rows, manifest_pin = role_census(map_raw, expected_map_sha256, "grade", "w5_grade_capsule_map")
    runtime_pin = runtime_receipt_sha256(runtime_receipt)
    entry = render_grade_entry(read_template(repo),
                               bootstrap_sha256=sha(read_member(repo, BOOTSTRAP, max_bytes=MEMBER_LIMIT)),
                               runtime_receipt_sha256=runtime_pin)
    require_match(rows.get(ENTRY) == {"artifact_source": "rendered_entry", "sha256": sha(entry)},
                  "w5_grade_capsule_entry_pin")
    manifest = canonical_bytes({member: "sha256:" + row["sha256"] for member, row in rows.items()})
    require_match(sha(manifest) == manifest_pin, "w5_grade_capsule_manifest")
    tracked = project_role_source(repo, map_raw, expected_map_sha256=expected_map_sha256, role="grade",
                                  manifest_bytes=manifest, expected_manifest_sha256=manifest_pin)
    members = {ENTRY: entry} | tracked | installed_members(rows, installed, "w5_grade_capsule_member")
    require_match(set(members) == set(rows), "w5_grade_capsule_member")
    require_new_output(output, "w5_grade_capsule_output")
    output.mkdir(mode=0o700)
    for member, raw in sorted(members.items()):
        write_private(output / "source" / member, raw)
    for name, raw in (("role-runtime.json", runtime_receipt), ("role-source-manifest.json", manifest)):
        write_private(output / "controls" / name, raw)
    verify_source(output / "source", manifest, "sha256:" + manifest_pin, "grade")
    return {"entry_sha256": sha(entry), "members": len(members), "runtime_receipt_sha256": runtime_pin,
            "source_manifest_sha256": manifest_pin}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--map-sha256", required=True, help="reviewed digest of the role-source map")
    parser.add_argument("--installed", required=True, type=Path, help="release-wheel installed tree for the grade role")
    parser.add_argument("--runtime-receipt", required=True, type=Path, help="grade role-runtime.json")
    parser.add_argument("--output", required=True, type=Path, help="new capsule directory (must not exist)")
    args = parser.parse_args(argv)
    report = build_grade_capsule(
        SOURCE, (SOURCE / MAP).read_bytes(), expected_map_sha256=args.map_sha256, installed=args.installed,
        runtime_receipt=args.runtime_receipt.read_bytes(), output=args.output,
    )
    print(json.dumps(report, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
