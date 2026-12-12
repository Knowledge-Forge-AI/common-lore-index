"""Build the W5 native qualification owner and publisher capsules from the candidate checkout.

Adopted from the NATIVE7 (v11) owner/publisher recipe. Each capsule's tracked members are the reviewed static
import closure over ``tools/`` then ``src/test/support/python/`` (owner entries: the qualification startup and the
guest ownership probe; publisher entry: the publisher entry), plus the generator pins JSON when the artifact module
is reached. Every tracked member must equal its HEAD blob. The owner adds ``verify-source.py`` (the publisher
bootstrap with ``ENTRY`` switched to the startup); the publisher adds ``bootstrap.py`` (the bootstrap itself).

Provenance change from v11: v11 copied the ``installed/`` and ``resources/`` members from the previous capsule,
checked against that capsule's manifest. Here they come from the reviewed role-source map's owner census: each
``installed/`` member is read from the operator's installed tree against its map pin, and each ``resources/rdbms``
member from its tracked ``src/main/resources/rdbms`` origin. The owner capsule must equal the map's owner census
exactly; the publisher carries the same ``installed/`` and ``resources/`` members. Manifests are canonical JSON of
member name to bare hex digest. Every check raises ``ValueError`` through ``require_match``.
"""

from pathlib import Path

from retrieval_body_study_files import read_member
from retrieval_supplement_primitives import canonical_bytes
from retrieval_w5_matched_inputs import require_match
from w5_native_qualification_attempt import git, git_blob_id
from w5_native_source_projection import project_role_source
from w5_role_capsule_io import installed_members, require_new_output, role_census, sha, write_private
from w5_role_source_bootstrap import MEMBER_LIMIT
from w5_static_import_closure import static_closure
import w5_native_qualification_publisher_bootstrap as host_bootstrap

CAPSULE_ROOTS = ("tools", "src/test/support/python")
SUPPORT = "src/test/support/python/"
RESOURCES = "src/main/resources/"
OWNER_ENTRIES = ("w5_native_qualification_startup", "w5_generated_guest_ownership_probe")
PUBLISHER_ENTRIES = ("w5_native_qualification_publisher_entry",)
PINS = "tools/retrieval_semantic_generator_pins.json"
ARTIFACTS = "tools/retrieval_semantic_generator_artifacts.py"
BOOTSTRAP = "tools/w5_native_qualification_publisher_bootstrap.py"
PUBLISHER_ENTRY_LINE = b'ENTRY = "tools/w5_native_qualification_publisher_entry.py"\n'
OWNER_ENTRY_LINE = b'ENTRY = "tools/w5_native_qualification_startup.py"\n'
OWNER_ENTRY = "tools/w5_native_qualification_startup.py"


def origin(member: str) -> str:
    """The checkout path of a tracked capsule member (``support/`` and ``resources/`` are re-rooted)."""
    if member.startswith("support/"):
        return SUPPORT + member.removeprefix("support/")
    return RESOURCES + member.removeprefix("resources/") if member.startswith("resources/") else member


def head_blob_ids(repo: Path, paths) -> dict[str, str]:
    """HEAD blob ids for exactly the requested checkout paths, from one ``git ls-tree`` call."""
    wanted = set(paths)
    rows = {}
    for entry in git(repo, "ls-tree", "-r", "-z", "--full-tree", "HEAD", "--", *sorted(wanted)).split(b"\0"):
        if entry:
            meta, name = entry.split(b"\t", 1)
            rows[name.decode("utf-8")] = meta.decode("ascii").split(" ")[2]
    return {name: rows[name] for name in wanted if name in rows}


def require_head(repo: Path, members: dict[str, bytes], code: str) -> None:
    """Every tracked member's bytes are its HEAD blob (so no edit can enter a capsule unreviewed)."""
    tracked = {name: raw for name, raw in members.items() if not name.startswith("installed/")}
    blobs = head_blob_ids(repo, (origin(name) for name in tracked))
    for name, raw in sorted(tracked.items()):
        require_match(blobs.get(origin(name)) == git_blob_id(raw), code + ":" + name)


def closure_members(repo: Path, entries: tuple[str, ...]) -> dict[str, bytes]:
    """The static closure as capsule members, plus the pins JSON when the artifact module is reached."""
    files = static_closure(repo, CAPSULE_ROOTS, entries)
    members = {("support/" + path.removeprefix(SUPPORT) if path.startswith(SUPPORT) else path): raw
               for path, raw in files.items()}
    if ARTIFACTS in members:
        members[PINS] = read_member(repo, PINS, max_bytes=MEMBER_LIMIT)
    return members


def publisher_bootstrap(repo: Path) -> bytes:
    raw = read_member(repo, BOOTSTRAP, max_bytes=MEMBER_LIMIT)
    require_match(raw.count(PUBLISHER_ENTRY_LINE) == 1, "w5_native_capsule_bootstrap")
    require_head(repo, {BOOTSTRAP: raw}, "w5_native_capsule_head")
    return raw


def owner_verifier(bootstrap: bytes) -> bytes:
    """The publisher bootstrap with its entry switched to the qualification startup, exactly once."""
    require_match(bootstrap.count(PUBLISHER_ENTRY_LINE) == 1, "w5_native_capsule_bootstrap")
    return bootstrap.replace(PUBLISHER_ENTRY_LINE, OWNER_ENTRY_LINE)


def verify_emitted(extra: bytes, root: Path, manifest_path: Path, expected: str) -> None:
    """Re-verify a capsule with the host verifier, only when it is the emitted verifier's exact bytes.

    The emitted ``bootstrap.py`` must equal the imported bootstrap module's source and ``verify-source.py`` must
    equal that source with its entry switched to the startup; the matching entry is passed explicitly.
    """
    host = Path(host_bootstrap.__file__).read_bytes()
    entries = {host: host_bootstrap.ENTRY, owner_verifier(host): OWNER_ENTRY}
    require_match(extra in entries, "w5_native_capsule_verifier_identity")
    host_bootstrap.verify_publisher_source(root, manifest_path, expected, entry=entries[extra])


def _emit(output: Path, members: dict[str, bytes], extra: tuple[str, bytes], code: str) -> bytes:
    manifest = canonical_bytes({name: sha(raw) for name, raw in members.items()})
    require_new_output(output, code)
    output.mkdir(mode=0o700)
    for name, raw in sorted(members.items()):
        write_private(output / "source" / name, raw)
    write_private(output / "source-manifest.json", manifest)
    write_private(output / extra[0], extra[1])
    verify_emitted(extra[1], output / "source", output / "source-manifest.json", sha(manifest))
    return manifest


def _wheel_members(repo: Path, rows: dict, installed: Path, code: str) -> dict[str, bytes]:
    """The census ``installed/`` members from the installed tree and ``resources/`` members from their origins."""
    members = installed_members(rows, installed, code)
    for member, row in sorted(rows.items()):
        if member.startswith("resources/"):
            require_match(type(row.get("tracked_origin")) is str, code)
            members[member] = read_member(repo, row["tracked_origin"], max_bytes=MEMBER_LIMIT,
                                          expected_sha256="sha256:" + row["sha256"])
    return members


def build_owner_capsule(repo: Path, map_raw: bytes, *, expected_map_sha256: str, installed: Path,
                        output: Path) -> dict:
    """The owner projection: exactly the map's owner census, the closure at HEAD, and the entry verifier."""
    rows, manifest_pin = role_census(map_raw, expected_map_sha256, "owner", "w5_owner_capsule_map")
    closure = closure_members(repo, OWNER_ENTRIES)
    census = {name for name in rows if name.startswith(("tools/", "support/"))}
    require_match(set(closure) == census, "w5_owner_capsule_closure")
    manifest = canonical_bytes({member: row["sha256"] for member, row in rows.items()})
    require_match(sha(manifest) == manifest_pin, "w5_owner_capsule_manifest")
    tracked = project_role_source(repo, map_raw, expected_map_sha256=expected_map_sha256, role="owner",
                                  manifest_bytes=manifest, expected_manifest_sha256=manifest_pin)
    require_match(all(tracked[name] == raw for name, raw in closure.items()), "w5_owner_capsule_closure")
    require_head(repo, tracked, "w5_native_capsule_head")
    members = tracked | installed_members(rows, installed, "w5_owner_capsule_member")
    require_match(set(members) == set(rows), "w5_owner_capsule_member")
    verifier = owner_verifier(publisher_bootstrap(repo))
    written = _emit(output, members, ("verify-source.py", verifier), "w5_owner_capsule_output")
    require_match(written == manifest, "w5_owner_capsule_manifest")
    startup = members["tools/w5_native_qualification_startup.py"]
    return {"manifest_sha256": manifest_pin, "members": len(members), "source_members": len(closure),
            "installed_members": len(members) - len(closure), "verifier_sha256": sha(verifier),
            "startup_sha256": sha(startup)}


def build_publisher_capsule(repo: Path, map_raw: bytes, *, expected_map_sha256: str, installed: Path,
                            output: Path) -> dict:
    """The publisher capsule: its entry's closure at HEAD, the owner census wheel members, and the bootstrap."""
    rows, _manifest_pin = role_census(map_raw, expected_map_sha256, "owner", "w5_publisher_capsule_map")
    closure = closure_members(repo, PUBLISHER_ENTRIES)
    require_head(repo, closure, "w5_native_capsule_head")
    wheel = _wheel_members(repo, rows, installed, "w5_publisher_capsule_member")
    require_match(set(wheel).isdisjoint(closure) and bool(wheel), "w5_publisher_capsule_member")
    require_head(repo, wheel, "w5_native_capsule_head")
    bootstrap = publisher_bootstrap(repo)
    manifest = _emit(output, closure | wheel, ("bootstrap.py", bootstrap), "w5_publisher_capsule_output")
    return {"manifest_sha256": sha(manifest), "members": len(closure) + len(wheel), "source_members": len(closure),
            "installed_members": len(wheel), "bootstrap_sha256": sha(bootstrap)}
