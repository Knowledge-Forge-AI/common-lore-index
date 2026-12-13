"""Render the W5 rank role entry and build the rank role capsule from the candidate checkout.

The template ``tools/w5_role_templates/rank-entry.template`` is the executed NATIVE7 (v11) ``entry/rank.py`` with
four sentinels, each present exactly once: the three digests the entry passes to ``run_rank_guest`` and the
diagnostic mode condition. Rendering it with the in-tree bootstrap digest, the v11 rank runtime receipt digest, the
rank auxiliary digest and the held_out-capable mode set reproduces the executed NATIVE7 entry ``844a5184`` byte for
byte; the synthetic-only mode set reproduces the earlier v1 qualification render ``faf64d18``. Since PRIOR-REFRESH1
the source-map pin is the render of the CI176 receipt ``466dcca4`` (release wheel ``f378e4ce``), ``0585d9c6``. The
auxiliary is the qualification attempt id, its private marker and the in-tree flat worker closure.

``build_rank_capsule`` builds only that qualification render: any other render refuses as
``w5_rank_capsule_entry_pin``. ``build_operational_rank_capsule`` (CALLER6) builds the operational held-out rank
capsule. Its auxiliary names the run's attempt id and private markers, which are known only per run, so its entry
cannot be a map pin. ``operational_rank_source`` therefore checks everything else against the reviewed map (map
digest, the map's own qualification manifest, every tracked member through the in-tree reader), renders the entry
from the same template, bootstrap and held_out-capable mode set with the run's runtime receipt and auxiliary, and
derives the operational manifest: the map's rank rows with only ``entry/rank.py`` replaced. The reviewed runtime
envelope pins that manifest as ``rank_source`` and the command shape it implies as ``rank_command_shape``; the
operational role-program stager re-derives both from the staged origin before the primary slot is spent.

Every check raises ``ValueError`` through ``require_match``; nothing depends on ``assert``.
"""

import argparse
import ast
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import symtable
from types import MappingProxyType

from retrieval_body_study_files import read_member
from retrieval_public_text_contracts import PrivateMarkerScope
from retrieval_public_text_sources import worker_closure
from retrieval_semantic_generator_worker_contracts import ATTEMPT_ID_PATTERN
from retrieval_supplement_primitives import canonical_bytes, strict_json
from retrieval_w5_matched_inputs import require_match
from w5_native_source_projection import project_role_source
from w5_rank_auxiliary import read_rank_auxiliary
from w5_role_command_envelope import reviewed_command_shape_sha256, role_command_template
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
AUXILIARY_FIELDS = ("attempt_id", "private_markers", "worker_source_closure")
# ``w5_generated_role_config.CREDENTIAL_MEMBER``, repeated so the renderer needs no database driver; a unit test
# pins the two equal.
RANK_CREDENTIAL = "pgpass.secret"
_MAX_MARKERS = 64 * 1024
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
        # Scope analysis without code generation (CI175-FIXES3); the entry runs only in its guest.
        symtable.symtable(rendered.decode("utf-8"), ENTRY, "exec")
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


def _rank_census(map_raw: bytes, expected_map_sha256: str) -> tuple[dict, str]:
    """The map's rank rows and rank manifest pin, from map bytes that hash to the reviewed digest."""
    require_match(type(map_raw) is bytes and sha(map_raw) == _hex(expected_map_sha256, "w5_rank_capsule_map"),
                  "w5_rank_capsule_map")
    mapping = strict_json(map_raw, maximum_bytes=_MAX_MAP)
    require_match(type(mapping) is dict and type(mapping.get("roles")) is dict
                  and type(mapping.get("manifest_sha256")) is dict and type(mapping["roles"].get("rank")) is dict,
                  "w5_rank_capsule_map")
    rows, manifest_pin = mapping["roles"]["rank"], _hex(mapping["manifest_sha256"].get("rank"), "w5_rank_capsule_map")
    require_match(all(type(row) is dict and type(row.get("sha256")) is str for row in rows.values()),
                  "w5_rank_capsule_manifest")
    return rows, manifest_pin


def _manifest(rows: Mapping[str, dict], entry_sha256: str | None = None) -> bytes:
    """The canonical member-to-digest manifest of the rows; ``entry_sha256`` replaces the entry row only."""
    members = {member: "sha256:" + row["sha256"] for member, row in rows.items()}
    if entry_sha256 is not None:
        require_match(ENTRY in members, "w5_rank_capsule_manifest")
        members[ENTRY] = "sha256:" + entry_sha256
    return canonical_bytes(members)


def _tracked(repo: Path, map_raw: bytes, expected_map_sha256: str, rows: Mapping[str, dict],
             manifest_pin: str) -> dict[str, bytes]:
    """The map's own rank manifest must be its pin; the in-tree reader then reads every tracked member."""
    manifest = _manifest(rows)
    require_match(sha(manifest) == manifest_pin, "w5_rank_capsule_manifest")
    return project_role_source(repo, map_raw, expected_map_sha256=expected_map_sha256, role="rank",
                               manifest_bytes=manifest, expected_manifest_sha256=manifest_pin)


def _installed(rows: Mapping[str, dict], members: dict[str, bytes], installed: Path) -> dict[str, bytes]:
    for member, row in sorted(rows.items()):
        if member not in members:
            require_match(member.startswith("installed/") and row.get("artifact_source") == "release_wheel",
                          "w5_rank_capsule_member")
            members[member] = read_member(installed, member.removeprefix("installed/"), max_bytes=MEMBER_LIMIT,
                                          expected_sha256="sha256:" + row["sha256"])
    require_match(set(members) == set(rows), "w5_rank_capsule_member")
    return members


def _write_capsule(output: Path, members: Mapping[str, bytes], *, auxiliary: bytes, runtime_receipt: bytes,
                   manifest: bytes, attempt_id: str) -> None:
    require_match(isinstance(output, Path) and output.is_absolute() and not output.is_symlink() and not output.exists()
                  and output.parent.resolve(strict=True) == output.parent, "w5_rank_capsule_output")
    output.mkdir(mode=0o700)
    for member, raw in sorted(members.items()):
        _write(output / "source" / member, raw)
    controls = {"rank-auxiliary.json": auxiliary, "role-runtime.json": runtime_receipt,
                "role-source-manifest.json": manifest}
    for name, raw in controls.items():
        _write(output / "controls" / name, raw)
    verify_source(output / "source", manifest, "sha256:" + sha(manifest), "rank")
    require_match(read_rank_auxiliary(output / "controls", sha(auxiliary)).attempt == attempt_id,
                  "w5_rank_capsule_auxiliary")


def build_rank_capsule(repo: Path, map_raw: bytes, *, expected_map_sha256: str, installed: Path,
                       runtime_receipt: bytes, output: Path, attempt_id: str = QUALIFICATION_ATTEMPT_ID,
                       private_markers: tuple[str, ...] = QUALIFICATION_PRIVATE_MARKERS,
                       diagnostic_modes: tuple[str, ...] = QUALIFICATION_MODES) -> dict:
    """Render, check against the map and the in-tree reader, and write one new rank role capsule."""
    rows, manifest_pin = _rank_census(map_raw, expected_map_sha256)
    runtime_pin = _runtime_receipt(runtime_receipt)
    auxiliary = render_rank_auxiliary(repo, attempt_id=attempt_id, private_markers=private_markers)
    entry = render_rank_entry(
        read_template(repo), bootstrap_sha256=sha(read_member(repo, BOOTSTRAP, max_bytes=MEMBER_LIMIT)),
        runtime_receipt_sha256=runtime_pin, rank_auxiliary_sha256=sha(auxiliary), diagnostic_modes=diagnostic_modes,
    )
    require_match(rows.get(ENTRY) == {"artifact_source": "rendered_entry", "sha256": sha(entry)},
                  "w5_rank_capsule_entry_pin")
    manifest = _manifest(rows)
    tracked = _tracked(repo, map_raw, expected_map_sha256, rows, manifest_pin)
    members = _installed(rows, {ENTRY: entry} | tracked, installed)
    _write_capsule(output, members, auxiliary=auxiliary, runtime_receipt=runtime_receipt, manifest=manifest,
                   attempt_id=attempt_id)
    return {"entry_sha256": sha(entry), "members": len(members), "rank_auxiliary_sha256": sha(auxiliary),
            "runtime_receipt_sha256": runtime_pin, "source_manifest_sha256": manifest_pin,
            "diagnostic_modes": list(diagnostic_modes)}


@dataclass(frozen=True, slots=True)
class OperationalRankSource:
    """The operational rank render: entry, manifest, tracked member bytes and the rows they came from."""

    entry: bytes
    manifest: bytes
    tracked: Mapping[str, bytes]
    rows: Mapping[str, dict]
    bootstrap: bytes
    attempt_id: str

    @property
    def manifest_sha256(self) -> str:
        return sha(self.manifest)


def _operational_auxiliary(repo: Path, auxiliary: bytes) -> str:
    """The canonical operational auxiliary: a non-qualification attempt, valid markers, the in-tree closure."""
    require_match(type(auxiliary) is bytes, "w5_rank_capsule_operational_auxiliary")
    row = strict_json(auxiliary, maximum_bytes=MANIFEST_LIMIT)
    require_match(type(row) is dict and tuple(sorted(row)) == AUXILIARY_FIELDS and canonical_bytes(row) == auxiliary,
                  "w5_rank_capsule_operational_auxiliary")
    attempt, markers = row["attempt_id"], row["private_markers"]
    require_match(type(attempt) is str and ATTEMPT_ID_PATTERN.fullmatch(attempt) is not None
                  and attempt != QUALIFICATION_ATTEMPT_ID, "w5_rank_capsule_operational_attempt")
    require_match(type(markers) is list, "w5_rank_capsule_operational_markers")
    operational_markers(tuple(markers))
    require_match(render_rank_auxiliary(repo, attempt_id=attempt, private_markers=tuple(markers)) == auxiliary,
                  "w5_rank_capsule_operational_auxiliary")
    return str(attempt)


def operational_markers(markers: object) -> tuple[str, ...]:
    """1 to 128 non-blank markers, as the guest's ``PrivateMarkerScope`` admits them."""
    try:
        PrivateMarkerScope.create(markers)
    except ValueError:
        pass
    else:
        if isinstance(markers, tuple):  # always true: the scope admits only a tuple of strings
            return markers
    require_match(False, "w5_rank_capsule_operational_markers")
    raise AssertionError("unreachable: require_match refuses")


def operational_rank_source(repo: Path, map_raw: bytes, *, expected_map_sha256: str, runtime_receipt: bytes,
                            auxiliary: bytes) -> OperationalRankSource:
    """Render the operational rank entry from the reviewed map and checkout; nothing is written."""
    rows, manifest_pin = _rank_census(map_raw, expected_map_sha256)
    require_match(type(rows.get(ENTRY)) is dict and rows[ENTRY].get("artifact_source") == "rendered_entry",
                  "w5_rank_capsule_manifest")
    tracked = _tracked(repo, map_raw, expected_map_sha256, rows, manifest_pin)
    runtime_pin = _runtime_receipt(runtime_receipt)
    attempt = _operational_auxiliary(repo, auxiliary)
    bootstrap = read_member(repo, BOOTSTRAP, max_bytes=MEMBER_LIMIT)
    entry = render_rank_entry(read_template(repo), bootstrap_sha256=sha(bootstrap), runtime_receipt_sha256=runtime_pin,
                              rank_auxiliary_sha256=sha(auxiliary), diagnostic_modes=QUALIFICATION_MODES)
    return OperationalRankSource(entry, _manifest(rows, sha(entry)), MappingProxyType(tracked),
                                 MappingProxyType(dict(rows)), bootstrap, attempt)


def rank_command_shape(bootstrap: bytes, source_manifest_sha256: str) -> str:
    """The ``sha256:``-prefixed ``rank_command_shape`` pin a reviewed envelope gives this rank source."""
    template = role_command_template(
        role="rank", bootstrap=bootstrap, bootstrap_sha256=sha(bootstrap),
        source_sha256="sha256:" + _hex(source_manifest_sha256, "w5_rank_capsule_command_shape"),
        policy_sha256="0" * 64, mode="held_out", credential=RANK_CREDENTIAL,
    )
    return reviewed_command_shape_sha256(template, "rank")


def build_operational_rank_capsule(repo: Path, map_raw: bytes, *, expected_map_sha256: str, installed: Path,
                                   runtime_receipt: bytes, output: Path, attempt_id: str,
                                   private_markers: tuple[str, ...]) -> dict:
    """Write one operational rank capsule; its manifest digest is the ``rank_source`` a reviewer pins."""
    require_match(attempt_id != QUALIFICATION_ATTEMPT_ID, "w5_rank_capsule_operational_attempt")
    require_match(type(private_markers) is tuple, "w5_rank_capsule_operational_markers")
    operational_markers(private_markers)
    auxiliary = render_rank_auxiliary(repo, attempt_id=attempt_id, private_markers=private_markers)
    source = operational_rank_source(repo, map_raw, expected_map_sha256=expected_map_sha256,
                                     runtime_receipt=runtime_receipt, auxiliary=auxiliary)
    members = _installed(source.rows, {ENTRY: source.entry} | dict(source.tracked), installed)
    _write_capsule(output, members, auxiliary=auxiliary, runtime_receipt=runtime_receipt, manifest=source.manifest,
                   attempt_id=attempt_id)
    return {"entry_sha256": sha(source.entry), "members": len(members), "rank_auxiliary_sha256": sha(auxiliary),
            "runtime_receipt_sha256": sha(runtime_receipt), "source_manifest_sha256": source.manifest_sha256,
            "rank_command_shape": rank_command_shape(source.bootstrap, source.manifest_sha256),
            "diagnostic_modes": list(QUALIFICATION_MODES)}


def read_private_markers(path: Path) -> tuple[str, ...]:
    """A canonical JSON list of marker strings, read once and bounded; the markers are never printed."""
    raw = read_member(path.parent, path.name, max_bytes=_MAX_MARKERS)
    markers = strict_json(raw, maximum_bytes=_MAX_MARKERS)
    require_match(type(markers) is list and canonical_bytes(markers) == raw
                  and all(type(marker) is str for marker in markers), "w5_rank_capsule_operational_markers")
    return operational_markers(tuple(markers))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--map-sha256", required=True, help="reviewed digest of the role-source map")
    parser.add_argument("--installed", required=True, type=Path, help="release-wheel installed tree for the rank role")
    parser.add_argument("--runtime-receipt", required=True, type=Path, help="rank role-runtime.json")
    parser.add_argument("--output", required=True, type=Path, help="new capsule directory (must not exist)")
    parser.add_argument("--operational-attempt-id", help="operational held-out attempt id (the owner plan's phase)")
    parser.add_argument("--private-markers", type=Path,
                        help="canonical JSON list of the run's private markers (with --operational-attempt-id)")
    args = parser.parse_args(argv)
    if (args.operational_attempt_id is None) != (args.private_markers is None):
        parser.error("--operational-attempt-id and --private-markers are required together")
    inputs = dict(expected_map_sha256=args.map_sha256, installed=args.installed,
                  runtime_receipt=args.runtime_receipt.read_bytes(), output=args.output)
    map_raw = (SOURCE / MAP).read_bytes()
    if args.operational_attempt_id is None:
        report = build_rank_capsule(SOURCE, map_raw, **inputs)
    else:
        report = build_operational_rank_capsule(
            SOURCE, map_raw, **inputs, attempt_id=args.operational_attempt_id,
            private_markers=read_private_markers(args.private_markers.absolute()),
        )
    print(json.dumps(report, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
