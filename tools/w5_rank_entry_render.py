"""Render the W5 rank role entry and build the rank role capsule from the candidate checkout.

The template ``tools/w5_role_templates/rank-entry.template`` is the executed NATIVE7 (v11) ``entry/rank.py`` with
four sentinels, each present exactly once: the three digests the entry passes to ``run_rank_guest`` and the
diagnostic mode condition. Rendering it with the in-tree bootstrap digest, the rank runtime receipt digest, the
rank auxiliary digest and the held_out-capable mode set reproduces the source-map pin ``844a5184`` byte for byte;
the synthetic-only mode set reproduces the earlier v1 qualification render ``faf64d18``. The auxiliary is the
qualification attempt id, its private marker and the in-tree flat worker closure.

Every check raises ``ValueError`` through ``require_match``; nothing depends on ``assert``.
"""

import argparse
import ast
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from retrieval_body_study_files import read_member
from retrieval_public_text_sources import worker_closure
from retrieval_semantic_generator_worker_contracts import ATTEMPT_ID_PATTERN
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_inputs import require_match
from w5_native_source_projection import project_role_source
from w5_rank_auxiliary import read_rank_auxiliary
from w5_role_source_bootstrap import MANIFEST_LIMIT, MEMBER_LIMIT, verify_source

SOURCE = Path(__file__).resolve().parents[1]
TEMPLATE = "tools/w5_role_templates/rank-entry.template"
BOOTSTRAP = "tools/w5_role_source_bootstrap.py"
MAP = "tools/w5_role_sources/source-map-v1.json"
ENTRY = "entry/rank.py"
QUALIFICATION_ATTEMPT_ID = "rc010-w5-native-qualification1"
QUALIFICATION_PRIVATE_MARKERS = ("GENERATED_NATIVE_QUALIFICATION_PRIVATE_MARKER",)
SYNTHETIC_MODES = ("synthetic",)
QUALIFICATION_MODES = ("synthetic", "held_out")
MODE_CONDITIONS = {
    SYNTHETIC_MODES: "args[2:4] == ['--mode', 'synthetic']",
    QUALIFICATION_MODES: "args[2:4] in (['--mode', 'synthetic'], ['--mode', 'held_out'])",
}
RUNTIME_RECEIPT_FIELDS = frozenset({
    "artifact_profile_sha256", "release_wheel_sha256", "requirements_sha256", "role", "runtime_archive_sha256",
})
CONTROLS = ("rank-auxiliary.json", "role-runtime.json", "role-source-manifest.json")
_KEYWORDS = ("bootstrap_sha256", "runtime_receipt_sha256", "rank_auxiliary_sha256")
_HEX = re.compile(r"[0-9a-f]{64}")
_MAX_TEMPLATE = 64 * 1024
_MAX_MAP = 1024 * 1024


def sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _hex(value: object, code: str) -> str:
    require_match(type(value) is str and _HEX.fullmatch(value) is not None, code)
    return str(value)


def read_template(repo: Path) -> bytes:
    return read_member(repo, TEMPLATE, max_bytes=_MAX_TEMPLATE)


def _parse(rendered: bytes) -> ast.Module:
    try:
        tree = ast.parse(rendered, filename=ENTRY)
        compile(tree, ENTRY, "exec")
    except SyntaxError:
        raise ValueError("matched_input:w5_rank_entry_render_syntax") from None
    return tree


def render_rank_entry(template: bytes, *, bootstrap_sha256: str, runtime_receipt_sha256: str,
                      rank_auxiliary_sha256: str, diagnostic_modes: tuple[str, ...]) -> bytes:
    """Substitute each sentinel exactly once, then prove the entry's one call and one mode test."""
    require_match(type(diagnostic_modes) is tuple and diagnostic_modes in MODE_CONDITIONS, "w5_rank_entry_render_modes")
    keywords = {name: _hex(value, "w5_rank_entry_render_digest") for name, value in
                zip(_KEYWORDS, (bootstrap_sha256, runtime_receipt_sha256, rank_auxiliary_sha256), strict=True)}
    values = {f"@{name.upper()}@": value for name, value in keywords.items()}
    values["@MODE_CONDITION@"] = MODE_CONDITIONS[diagnostic_modes]
    require_match(type(template) is bytes and template.count(b"@") == 2 * len(values)
                  and all(template.count(sentinel.encode()) == 1 for sentinel in values),
                  "w5_rank_entry_render_template")
    rendered = template
    for sentinel, value in values.items():
        rendered = rendered.replace(sentinel.encode(), value.encode())
    require_match(b"@" not in rendered, "w5_rank_entry_render_template")
    tree = _parse(rendered)
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
             and node.func.id == "run_rank_guest"]
    literals = {} if len(calls) != 1 else {item.arg: item.value.value for item in calls[0].keywords
                                            if isinstance(item.value, ast.Constant)}
    require_match(len(calls) == 1 and len(literals) == len(calls[0].keywords) and literals == keywords,
                  "w5_rank_entry_render_call")
    tests = [ast.unparse(node.test) for node in ast.walk(tree) if isinstance(node, ast.If)
             and "args[2:4]" in ast.unparse(node.test)]
    require_match(tests == ["len(args) == 8 and " + MODE_CONDITIONS[diagnostic_modes]], "w5_rank_entry_render_mode")
    return rendered


def render_rank_auxiliary(repo: Path, *, attempt_id: str, private_markers: tuple[str, ...]) -> bytes:
    """The rank-only attempt controls: attempt id, private markers and the in-tree flat worker closure."""
    require_match(type(attempt_id) is str and ATTEMPT_ID_PATTERN.fullmatch(attempt_id) is not None,
                  "w5_rank_entry_render_attempt")
    require_match(type(private_markers) is tuple and all(type(item) is str and item for item in private_markers),
                  "w5_rank_entry_render_markers")
    closure = dict(worker_closure(repo).digests)
    return canonical_bytes({"attempt_id": attempt_id, "private_markers": list(private_markers),
                            "worker_source_closure": closure})


def _runtime_receipt(raw: bytes) -> str:
    require_match(type(raw) is bytes, "w5_rank_capsule_runtime_receipt")
    receipt = strict_json(raw, maximum_bytes=MANIFEST_LIMIT)
    require_match(type(receipt) is dict and set(receipt) == RUNTIME_RECEIPT_FIELDS and receipt["role"] == "rank"
                  and canonical_bytes(receipt) == raw
                  and all(type(value) is str and _HEX.fullmatch(value) is not None
                          for name, value in receipt.items() if name != "role"), "w5_rank_capsule_runtime_receipt")
    return sha(raw)


def _write(path: Path, raw: bytes) -> None:
    for parent in reversed(path.parents):
        if not parent.exists():
            parent.mkdir(mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)


def build_rank_capsule(repo: Path, map_raw: bytes, *, expected_map_sha256: str, installed: Path,
                       runtime_receipt: bytes, output: Path, attempt_id: str = QUALIFICATION_ATTEMPT_ID,
                       private_markers: tuple[str, ...] = QUALIFICATION_PRIVATE_MARKERS,
                       diagnostic_modes: tuple[str, ...] = QUALIFICATION_MODES) -> dict:
    """Render, check against the map and the in-tree reader, and write one new rank role capsule."""
    require_match(type(map_raw) is bytes and sha(map_raw) == _hex(expected_map_sha256, "w5_rank_capsule_map"),
                  "w5_rank_capsule_map")
    mapping = strict_json(map_raw, maximum_bytes=_MAX_MAP)
    require_match(type(mapping) is dict and type(mapping.get("roles")) is dict
                  and type(mapping.get("manifest_sha256")) is dict and type(mapping["roles"].get("rank")) is dict,
                  "w5_rank_capsule_map")
    rows, manifest_pin = mapping["roles"]["rank"], _hex(mapping["manifest_sha256"].get("rank"), "w5_rank_capsule_map")
    runtime_pin = _runtime_receipt(runtime_receipt)
    auxiliary = render_rank_auxiliary(repo, attempt_id=attempt_id, private_markers=private_markers)
    entry = render_rank_entry(
        read_template(repo), bootstrap_sha256=sha(read_member(repo, BOOTSTRAP, max_bytes=MEMBER_LIMIT)),
        runtime_receipt_sha256=runtime_pin, rank_auxiliary_sha256=sha(auxiliary), diagnostic_modes=diagnostic_modes,
    )
    require_match(rows.get(ENTRY) == {"artifact_source": "rendered_entry", "sha256": sha(entry)},
                  "w5_rank_capsule_entry_pin")
    require_match(all(type(row) is dict and type(row.get("sha256")) is str for row in rows.values()),
                  "w5_rank_capsule_manifest")
    manifest = canonical_bytes({member: "sha256:" + row["sha256"] for member, row in rows.items()})
    require_match(sha(manifest) == manifest_pin, "w5_rank_capsule_manifest")
    tracked = project_role_source(repo, map_raw, expected_map_sha256=expected_map_sha256, role="rank",
                                  manifest_bytes=manifest, expected_manifest_sha256=manifest_pin)
    members = {ENTRY: entry} | tracked
    for member, row in sorted(rows.items()):
        if member not in members:
            require_match(member.startswith("installed/") and row.get("artifact_source") == "release_wheel",
                          "w5_rank_capsule_member")
            members[member] = read_member(installed, member.removeprefix("installed/"), max_bytes=MEMBER_LIMIT,
                                          expected_sha256="sha256:" + row["sha256"])
    require_match(set(members) == set(rows), "w5_rank_capsule_member")
    require_match(isinstance(output, Path) and output.is_absolute() and not output.is_symlink() and not output.exists()
                  and output.parent.resolve(strict=True) == output.parent, "w5_rank_capsule_output")
    output.mkdir(mode=0o700)
    for member, raw in sorted(members.items()):
        _write(output / "source" / member, raw)
    controls = {"rank-auxiliary.json": auxiliary, "role-runtime.json": runtime_receipt,
                "role-source-manifest.json": manifest}
    for name, raw in controls.items():
        _write(output / "controls" / name, raw)
    verify_source(output / "source", manifest, "sha256:" + manifest_pin, "rank")
    require_match(read_rank_auxiliary(output / "controls", sha(auxiliary)).attempt == attempt_id,
                  "w5_rank_capsule_auxiliary")
    return {"entry_sha256": sha(entry), "members": len(members), "rank_auxiliary_sha256": sha(auxiliary),
            "runtime_receipt_sha256": runtime_pin, "source_manifest_sha256": manifest_pin,
            "diagnostic_modes": list(diagnostic_modes)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--map-sha256", required=True, help="reviewed digest of the role-source map")
    parser.add_argument("--installed", required=True, type=Path, help="release-wheel installed tree for the rank role")
    parser.add_argument("--runtime-receipt", required=True, type=Path, help="rank role-runtime.json")
    parser.add_argument("--output", required=True, type=Path, help="new capsule directory (must not exist)")
    args = parser.parse_args(argv)
    report = build_rank_capsule(
        SOURCE, (SOURCE / MAP).read_bytes(), expected_map_sha256=args.map_sha256, installed=args.installed,
        runtime_receipt=args.runtime_receipt.read_bytes(), output=args.output,
    )
    print(json.dumps(report, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
