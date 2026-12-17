"""Source capsules of the P and V containers of the W5 preflight diagnostic (ADR 0244; spec G.10 reading R5).

Each capsule is the static import closure of its entry module (``w5_preflight_diagnostic_guest`` for P,
``w5_preflight_diagnostic_child`` for V) over ``tools`` and ``src/main/python`` of H, packed as one deterministic zip
with a manifest of every member's SHA-256. Both are staged as two direct members of the guest's ``/source`` root by
the frozen guest-owned publisher. The envelope pins each manifest's digest; the role-source map, the host import
census and every role key are unchanged. ``BOOTSTRAP`` runs inside the container: it verifies the manifest against
its pin, the archive against the manifest and every member against its digest, then imports from the archive only.
Third-party packages come from the pinned image, as for the roles.
"""

from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

from retrieval_w5_matched_inputs import digest_value, require_match
from w5_guest_member_publisher import bind_guest_member_publisher
from w5_static_import_closure import static_closure

ARCHIVE_MEMBER = "capsule.zip"
MANIFEST_MEMBER = "capsule-manifest.json"
MANIFEST_SCHEMA = "cloe-w5-heldout-preflight-diagnostic-capsule-v1"
ENTRIES = {"measurement": "w5_preflight_diagnostic_guest", "verifier": "w5_preflight_diagnostic_child"}
ROOTS = ("tools", "src/main/python")
LAYOUT = {"tools/": "tools/", "src/main/python/": "python/"}
ARCHIVE_LIMIT = 16 * 1024 * 1024
BOOTSTRAP = (
    "import hashlib,json,runpy,sys,zipfile\n"
    "root='/source';pin=sys.argv[1]\n"
    "raw=open(root+'/" + MANIFEST_MEMBER + "','rb').read()\n"
    "assert 'sha256:'+hashlib.sha256(raw).hexdigest()==pin\n"
    "manifest=json.loads(raw)\n"
    "archive=root+'/" + ARCHIVE_MEMBER + "'\n"
    "assert hashlib.sha256(open(archive,'rb').read()).hexdigest()==manifest['archive_sha256']\n"
    "with zipfile.ZipFile(archive) as packed:\n"
    "    assert sorted(packed.namelist())==sorted(manifest['members'])\n"
    "    for name in packed.namelist():\n"
    "        assert hashlib.sha256(packed.read(name)).hexdigest()==manifest['members'][name]\n"
    "sys.path[:0]=[archive+'/tools',archive+'/python']\n"
    "sys.argv=[manifest['entry'],*sys.argv[2:]]\n"
    "runpy.run_module(manifest['entry'],run_name='__main__',alter_sys=True)\n"
)


def capsule_members(repo: Path, kind: str) -> dict[str, bytes]:
    """``{capsule path: bytes}`` for the entry's static closure on ``repo``."""
    require_match(kind in ENTRIES and isinstance(repo, Path) and repo.is_absolute(), "w5_diagnostic_capsule_kind")
    members = {}
    for path, raw in static_closure(repo, ROOTS, (ENTRIES[kind],)).items():
        prefix = next((item for item in LAYOUT if path.startswith(item)), None)
        require_match(prefix is not None, "w5_diagnostic_capsule_member")
        assert prefix is not None
        members[LAYOUT[prefix] + path.removeprefix(prefix)] = raw
    return members


def build_capsule(kind: str, members: dict[str, bytes]) -> tuple[bytes, bytes]:
    """The deterministic archive and its canonical manifest."""
    require_match(kind in ENTRIES and bool(members), "w5_diagnostic_capsule_kind")
    buffer = io.BytesIO()
    # Stored, not deflated: the manifest pin must not depend on the zlib build of the host that computes it.
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as packed:
        for name in sorted(members):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o444 << 16
            packed.writestr(info, members[name])
    archive = buffer.getvalue()
    require_match(0 < len(archive) <= ARCHIVE_LIMIT, "w5_diagnostic_capsule_size")
    manifest = json.dumps({
        "schema": MANIFEST_SCHEMA, "kind": kind, "entry": ENTRIES[kind], "archive_sha256": sha256(archive).hexdigest(),
        "members": {name: sha256(members[name]).hexdigest() for name in sorted(members)},
    }, sort_keys=True, separators=(",", ":")).encode("ascii")
    return archive, manifest


def capsule_manifest_sha256(repo: Path, kind: str) -> str:
    """The envelope's ``capsules[kind]`` pin, recomputed from a checkout."""
    return sha256(build_capsule(kind, capsule_members(repo, kind))[1]).hexdigest()


def stage_capsule(root: Path, *, repo: Path, kind: str, expected_manifest_sha256: str, guest_uid: int,
                  guest_gid: int) -> None:
    """Stage both members on an empty guest-owned ``/source`` root after checking the manifest pin."""
    archive, manifest = build_capsule(kind, capsule_members(repo, kind))
    require_match(sha256(manifest).hexdigest() == digest_value(expected_manifest_sha256), "w5_diagnostic_capsule_pin")
    require_match(not any(root.iterdir()), "w5_diagnostic_capsule_root")
    publish = bind_guest_member_publisher(root, guest_uid=guest_uid, guest_gid=guest_gid, maximum=ARCHIVE_LIMIT)
    publish(ARCHIVE_MEMBER, archive)
    publish(MANIFEST_MEMBER, manifest)


def capsule_command(manifest_sha256: str, *arguments: str) -> tuple[str, ...]:
    """The container command: the bootstrap, the manifest pin, then the entry's own arguments."""
    return ("-I", "-B", "-c", BOOTSTRAP, "sha256:" + digest_value(manifest_sha256), *arguments)
