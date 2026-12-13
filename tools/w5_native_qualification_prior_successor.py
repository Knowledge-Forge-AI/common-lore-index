"""Produce one reviewed W5 prior-successor input set: the prior inputs rebound to a new release wheel (PRIOR-REFRESH1).

The NATIVE7-era prior inputs (bundle ``c8aae48c``) pin release wheel ``79ba7f7f``, the rank and grade role-runtime
receipts that name it, and the three guest bootstraps the projection carries. This producer moves exactly those pins
and nothing else, and refuses before writing unless every moved pin is bound:

- the wheel by digest (``read_release_wheel``: digest and RECORD binding) and by its exact source commit: that commit
  is the last one touching ``src/main`` or ``pyproject.toml`` at ``HEAD``, neither path is dirty, and every package
  and data member of the wheel is the commit's tracked blob (``src/main/python/common_lore_index``,
  ``src/main/resources``, ``LICENSE``, ``NOTICE``; only the generated ``dist-info`` files are exempt), both ways;
- every ``installed/`` row of the reviewed role-source map (named by digest) to the wheel payload, RECORD included;
- the receipts by derivation: the in-tree receipt derivation must reproduce both predecessor receipts byte for byte
  from the prior bundle's wheel, PostgreSQL archive and model profile and the derived offline requirements; the
  successor receipts are the same derivation with only the wheel replaced. The map's rank and grade entry rows and
  manifests must already be the renders of those successor receipts;
- each carried bootstrap to its ``HEAD`` blob; a changed one only through a draft row naming its new digest and a
  reason; an unlisted one must still equal the prior bundle.

It then writes ``<output>/prior`` (the prior bundle, grant, SDK and PostgreSQL archives, model worker and artifacts,
each copied and checked against its bundle pin, and the new wheel), ``<output>/receipts`` and ``<output>/installed``
(the wheel payload), and last ``prior/prior-successor.json``, which the projection then reads back. A failure after the
output exists leaves it without a record, so the projection cannot use it, and a rerun refuses the occupied output.
Nothing is started: no Docker, no network, no runner. Every refusal raises ``ValueError`` (``w5_prior_successor_*``);
a missing or unreadable input file raises ``OSError`` instead. The producer is single-hop: its predecessor is always an
original prior input set (bundle plus ``guest/<role>/controls/role-runtime.json``), never an earlier successor output.
"""

import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
from zipfile import ZipFile

from retrieval_semantic_generator_artifacts import derive_offline_requirements, verify_artifact_directory
from retrieval_supplement_primitives import canonical_bytes, digest_json, strict_json
from retrieval_w5_matched_inputs import require_match
from w5_grade_entry_render import read_template as grade_template, render_grade_entry
from w5_heldout_release_identity import DATA, DIST_INFO, WheelPayload, read_release_wheel
from w5_native_qualification_attempt import git, git_blob_id
from w5_native_qualification_projection import (
    CARRIED_FILES, GUEST_ROLES, SUCCESSOR_NAME, SUCCESSOR_SCHEMA, WHEEL, prior_receipts, read_prior_successor,
    wheel_lineage,
)
from w5_rank_entry_render import (
    QUALIFICATION_ATTEMPT_ID, QUALIFICATION_MODES, QUALIFICATION_PRIVATE_MARKERS, read_template as rank_template,
    render_rank_auxiliary, render_rank_entry,
)
from w5_role_capsule_io import MAP, bare_hex, sha, write_private

SOURCE = Path(__file__).resolve().parents[1]
DRAFT_SCHEMA = "cloe-w5-native-qualification-prior-successor-draft-v1"
DRAFT_FIELDS = frozenset({"schema", "predecessor_prior", "predecessor_bundle_sha256", "release_wheel",
                          "release_wheel_sha256", "wheel_source_commit", "carried_member_changes", "map_sha256",
                          "output"})
PACKAGED = ("src/main", "pyproject.toml")
WHEEL_ORIGINS = ("src/main/python/common_lore_index", "src/main/resources", "LICENSE", "NOTICE")
GENERATED = frozenset(DIST_INFO + "/" + name for name in ("METADATA", "WHEEL", "entry_points.txt", "top_level.txt",
                                                          "RECORD"))
_SHARE = DATA + "/data/share/common-lore-index/"
_COMMIT = re.compile(r"[0-9a-f]{40}")
_CHUNK = 1024 * 1024
_MAX_DRAFT = 16384
_MAX_MAP = 1024 * 1024


def _require(condition: object, code: str) -> None:
    require_match(bool(condition), "w5_prior_successor_" + code)


def _canonical(value: object, code: str, *, directory: bool) -> Path:
    _require(type(value) is str and Path(str(value)).is_absolute(), code)
    path = Path(str(value))
    try:
        resolved = path.resolve(strict=True)
    except OSError:
        resolved = None
    _require(resolved == path and (path.is_dir() if directory else path.is_file()), code)
    return path


def _draft(draft: object) -> tuple[dict, Path, Path, Path, dict]:
    if not (isinstance(draft, dict) and set(draft) == DRAFT_FIELDS and draft["schema"] == DRAFT_SCHEMA):
        raise ValueError("matched_input:w5_prior_successor_draft")
    prior = _canonical(draft["predecessor_prior"], "draft_prior", directory=True)
    wheel = _canonical(draft["release_wheel"], "draft_wheel", directory=False)
    _require(type(draft["output"]) is str and Path(draft["output"]).is_absolute(), "output")
    output = Path(draft["output"])
    _canonical(str(output.parent), "output", directory=True)
    _require(not output.exists() and not output.is_symlink(), "output")
    changes = draft["carried_member_changes"]
    _require(type(changes) is dict and set(changes) <= set(CARRIED_FILES)
             and all(type(row) is dict and set(row) == {"sha256", "reason"} and type(row["reason"]) is str
                     and row["reason"].strip() for row in changes.values()), "carried_member")
    commit = draft["wheel_source_commit"]
    _require(type(commit) is str and _COMMIT.fullmatch(commit) is not None, "wheel_commit")
    return draft, prior, wheel, output, changes


def _lineage(repo: Path, commit: str) -> None:
    """No packaged path is dirty, and ``commit`` is the last commit touching one at ``HEAD``."""
    _require(not git(repo, "status", "--porcelain", "--", *PACKAGED), "source_dirty")
    head = git(repo, "rev-parse", "HEAD").decode().strip()
    _require(git(repo, "log", "-1", "--format=%H", head, "--", *PACKAGED).decode().strip() == commit, "wheel_commit")
    wheel_lineage(repo, commit, head)


def _origin(name: str) -> str | None:
    if name.startswith("common_lore_index/"):
        return "src/main/python/" + name
    if name.startswith(_SHARE):
        return "src/main/resources/" + name.removeprefix(_SHARE)
    return {DIST_INFO + "/licenses/LICENSE": "LICENSE", DIST_INFO + "/licenses/NOTICE": "NOTICE"}.get(name)


def _wheel(repo: Path, path: Path, pin: str, commit: str) -> tuple[bytes, WheelPayload]:
    """The pinned wheel whose every package, data and license member is its source commit's tracked blob."""
    payload = read_release_wheel(path, bare_hex(pin, "w5_prior_successor_wheel"))
    raw = path.read_bytes()
    _require(sha(raw) == pin, "wheel")
    tracked = {}
    for entry in git(repo, "ls-tree", "-r", "-z", "--full-tree", commit, "--", *WHEEL_ORIGINS).split(b"\0"):
        if entry:
            meta, name = entry.split(b"\t", 1)
            tracked[name.decode()] = meta.decode().split(" ")[2]
    seen = set()
    with ZipFile(BytesIO(raw)) as archive:
        for info in archive.infolist():
            if info.filename not in GENERATED:
                origin = _origin(info.filename)
                _require(origin is not None and tracked.get(origin) == git_blob_id(archive.read(info)),
                         "wheel_source_member")
                seen.add(origin)
    _require(seen == set(tracked), "wheel_source_member")
    return raw, payload


def entry_pins(repo: Path, mapping: dict, receipts: dict[str, bytes]) -> dict[str, dict]:
    """The map's rank and grade entry rows and manifests must be the qualification renders of ``receipts``."""
    bootstrap = sha((repo / "tools" / CARRIED_FILES["role_bootstrap_sha256"]).read_bytes())
    auxiliary = render_rank_auxiliary(repo, attempt_id=QUALIFICATION_ATTEMPT_ID,
                                      private_markers=QUALIFICATION_PRIVATE_MARKERS)
    entries = {
        "rank": render_rank_entry(rank_template(repo), bootstrap_sha256=bootstrap,
                                  runtime_receipt_sha256=sha(receipts["rank"]), rank_auxiliary_sha256=sha(auxiliary),
                                  diagnostic_modes=QUALIFICATION_MODES),
        "grade": render_grade_entry(grade_template(repo), bootstrap_sha256=bootstrap,
                                    runtime_receipt_sha256=sha(receipts["grade"])),
    }
    pins = {}
    for role, entry in entries.items():
        rows = mapping["roles"][role]
        manifest = canonical_bytes({member: "sha256:" + row["sha256"] for member, row in rows.items()})
        _require(rows.get(f"entry/{role}.py") == {"artifact_source": "rendered_entry", "sha256": sha(entry)}
                 and mapping["manifest_sha256"][role] == sha(manifest), "entry_pin")
        pins[role] = {"entry_sha256": sha(entry), "source_manifest_sha256": sha(manifest)}
    return pins


def _map(repo: Path, pin: str, payload: WheelPayload) -> dict:
    """The reviewed map, every ``installed/`` row of which is the wheel payload's."""
    raw = (repo / MAP).read_bytes()
    _require(sha(raw) == bare_hex(pin, "w5_prior_successor_map"), "map")
    mapping = strict_json(raw, maximum_bytes=_MAX_MAP)
    _require(type(mapping) is dict and type(mapping.get("roles")) is dict, "map")
    for rows in mapping["roles"].values():
        for member, row in rows.items():
            if member.startswith("installed/"):
                _require(member in payload.installed and row == {
                    "artifact_source": "release_wheel", "sha256": payload.installed[member][0]}, "installed")
    return mapping


def _carried(repo: Path, old: dict, changes: dict) -> dict:
    """Each carried bootstrap is its ``HEAD`` blob and equals the prior bundle unless a reviewed row moves it."""
    rows = {}
    for name, file in CARRIED_FILES.items():
        raw = (repo / "tools" / file).read_bytes()
        _require(raw == git(repo, "show", "HEAD:tools/" + file), "carried_source")
        change = changes.get(name)
        if change is None:
            _require(sha(raw) == old[name], "carried_member")
        else:
            _require(change["sha256"] == sha(raw) != old[name], "carried_member")
            rows[name] = {"predecessor_sha256": old[name], "sha256": sha(raw), "reason": change["reason"]}
    return rows


def _copy(source: Path, target: Path, mode: int | None = None) -> str:
    """Copy one regular, not group- or world-writable file to a new path; return the digest of the bytes written."""
    try:
        descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        raise ValueError("matched_input:w5_prior_successor_copy") from None
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022:
        os.close(descriptor)
        _require(False, "copy")
    digest = sha256()
    out = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "rb") as reader, os.fdopen(out, "wb") as writer:
        while chunk := reader.read(_CHUNK):
            digest.update(chunk)
            writer.write(chunk)
    os.chmod(target, stat.S_IMODE(info.st_mode) if mode is None else mode)
    return digest.hexdigest()


def _copy_tree(source: Path, target: Path) -> str:
    """Copy a tree of regular files and directories, keeping modes; return the digest of its path-to-digest map."""
    rows, directories = {}, []
    for parent, names, files in os.walk(source, followlinks=False):
        here = Path(parent)
        out = target / here.relative_to(source)
        mode = stat.S_IMODE(here.lstat().st_mode)
        _require(not here.is_symlink() and not mode & 0o022
                 and not any((here / name).is_symlink() for name in names), "copy")
        out.mkdir(mode=0o700)
        directories.append((out, mode))
        for name in sorted(files):
            rows[(here / name).relative_to(source).as_posix()] = _copy(here / name, out / name)
    for out, mode in reversed(directories):
        os.chmod(out, mode)
    return digest_json(rows)


def _installed(raw: bytes, payload: WheelPayload, target: Path) -> str:
    """Write the wheel payload at its installed paths; the result must be exactly the payload map."""
    written = {}
    with ZipFile(BytesIO(raw)) as archive:
        for info in archive.infolist():
            name = info.filename.removeprefix(DATA + "/data/")
            data = archive.read(info)
            write_private(target / name, data)
            written["installed/" + name] = (sha(data), len(data))
    _require(written == dict(payload.installed), "installed")
    return digest_json({name: value[0] for name, value in sorted(written.items())})


def _profile(artifacts: Path, old: dict) -> None:
    profile = verify_artifact_directory(artifacts)
    _require(profile.source_identity_sha256 == old["model_artifact_profile_sha256"]
             and derive_offline_requirements(profile) == derive_offline_requirements(), "profile")


def produce_prior_successor(draft: object, repo: Path = SOURCE) -> dict:
    """Check every moved and carried pin, then write one new prior-successor input set and its record."""
    draft, prior, wheel_path, output, changes = _draft(draft)
    commit = draft["wheel_source_commit"]
    _lineage(repo, commit)
    old_raw = (prior / "bundle.json").read_bytes()
    _require(sha(old_raw) == bare_hex(draft["predecessor_bundle_sha256"], "w5_prior_successor_bundle"), "bundle")
    old = strict_json(old_raw, maximum_bytes=65536)
    pin = bare_hex(draft["release_wheel_sha256"], "w5_prior_successor_wheel")
    _require(pin != old["release_wheel_sha256"], "wheel")
    raw, payload = _wheel(repo, wheel_path, pin, commit)
    mapping = _map(repo, draft["map_sha256"], payload)
    carried = _carried(repo, old, changes)
    predecessor = {role: (prior / "guest" / role / "controls/role-runtime.json").read_bytes() for role in GUEST_ROLES}
    _require(all(sha(predecessor[role]) == old["roles"][role]["host_runtime_receipt_sha256"] for role in GUEST_ROLES)
             and prior_receipts(old, old["release_wheel_sha256"]) == predecessor, "receipt")
    receipts = prior_receipts(old, pin)
    entries = entry_pins(repo, mapping, receipts)
    _profile(prior / "artifacts", old)
    output.mkdir(mode=0o700)
    target = output / "prior"
    target.mkdir(mode=0o700)
    copied = {name: _copy(prior / name, target / name) for name in ("bundle.json", "grant.json", "sdk.tar",
                                                                     "postgres.tar")}
    _require((copied["bundle.json"], "sha256:" + copied["sdk.tar"], "sha256:" + copied["postgres.tar"])
             == (sha(old_raw), old["child_sdk"]["archive_sha256"], old["postgres"]["archive_sha256"]), "copy")
    _require(_copy(wheel_path, target / WHEEL, stat.S_IMODE((prior / WHEEL).lstat().st_mode)) == pin, "copy")
    trees = {name: _copy_tree(prior / name, target / name) for name in ("worker", "artifacts")}
    _require(sha((target / "worker/worker-source-manifest.json").read_bytes()) == old["model_manifest_sha256"], "copy")
    _profile(target / "artifacts", old)
    for role, receipt in receipts.items():
        write_private(output / "receipts" / f"{role}-role-runtime.json", receipt)
    installed = _installed(raw, payload, output / "installed")
    record = canonical_bytes({
        "schema": SUCCESSOR_SCHEMA, "predecessor_bundle_sha256": sha(old_raw),
        "release_wheel": {"predecessor_sha256": old["release_wheel_sha256"], "sha256": pin, "source_commit": commit},
        "role_runtime_receipts": {role: {"predecessor_sha256": sha(predecessor[role]), "sha256": sha(receipt)}
                                  for role, receipt in receipts.items()},
        "carried_members": carried,
        "producer_attested_inputs": {"copied_sha256": copied, "trees_sha256": trees, "installed_sha256": installed,
                                     "map_sha256": draft["map_sha256"], "roles": entries},
    })
    read_prior_successor(record, old, sha(old_raw), commit)
    write_private(target / SUCCESSOR_NAME, record)
    os.chmod(target, stat.S_IMODE(prior.lstat().st_mode))
    return {"output": str(output), "prior_successor_sha256": sha(record), "release_wheel_sha256": pin,
            "wheel_source_commit": commit, "role_runtime_receipts": {role: sha(raw) for role, raw in receipts.items()},
            "roles": entries, "carried_members": carried, "installed_sha256": installed}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--draft", type=Path, required=True, help="prior-successor draft JSON")
    args = parser.parse_args(argv)
    report = produce_prior_successor(strict_json(args.draft.read_bytes(), maximum_bytes=_MAX_DRAFT))
    print(json.dumps(report, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
