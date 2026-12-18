"""Prove the owner and publisher capsule builders and the static import closure they share.

The real-repository check requires the owner closure at this checkout to be exactly the role-source map's owner
census (347 tracked members at NATIVE7, ``731b22d8``; 353 since CALLER2 re-rendered the owner capsule around the
held-out qualification owner; 342 since CALLER5 moved the shared cohort markers out of the operational caller,
re-rendered by FAILPOINT-TERMINAL1 for the failure terminal at the same 342 members; 343 since FAILPOINT-DIAG1
added the standard-library failure diagnostic and fixed the owner-probe engine; 236 since CI175-FIXES3 stopped
tools from importing test support; 237 since W5REC-R1B added the floor module that ``classify_preflight``
delegates to; 238 since W5REC-R3a added the rank-evidence custody module; 239 since W5REC-R7 added the generated floor
cohort, ``OWNER_MANIFEST``). Builder
behavior is proved on a synthetic Git checkout with the real publisher bootstrap, whose own
``verify_publisher_source`` re-verifies every written capsule.
"""

import ast
import json
import subprocess
from hashlib import sha256
from pathlib import Path

import pytest

import w5_native_qualification_capsules as capsules
from retrieval_supplement_primitives import canonical_bytes
from w5_role_capsule_io import MAP
from w5_static_import_closure import import_names, static_closure

REPO = Path(capsules.__file__).resolve().parents[1]
# Executed by NATIVE8 as 8dc6744a; UNIT-REGRESSIONS1 and CI175-FIXES1 changed only three installed release-wheel
# rows. CI175-FIXES3 (28b6009f before) re-rendered the tracked closure after the tools -> test-support layering
# fix; W5REC-R1B (905af806 before) re-hashed retrieval_w5_matched_attempt.py and added retrieval_w5_matched_floor.py;
# W5REC-R2 (589a268c before) re-hashed the launch, floor, interrupt-probe and qualification-owner rows;
# W5REC-R3a (316fe6f6 before) re-hashed five owner rows and added w5_rank_evidence_custody.py;
# W5REC-R3b (02baf469 before) re-hashed the custody, exit-witness, supervisor, handoff and docker-study rows;
# W5REC-R6b (f8d39a5f before; branch value fbd8838c) re-hashed the custody, control-issuer and role-staging rows;
# W5REC-R7 (f8d39a5f before; branch value 65a09ef5) re-hashed eleven owner rows and added w5_generated_floor_cohort.py;
# W5REC-R6m (65a09ef5 before) merged R6b onto R7: re-hashed the custody, control-issuer and role-staging rows;
# W5REC-R9 (71fc542d before) re-hashed the qualification-owner and exit-witness rows;
# W5REC-R10 (28082ec4 before) re-hashed the exit-witness and floor-cohort rows (rulings N10-1 and N10-2);
# w5_native_source_projection proves the map plus the recorded row deltas is the executed manifest.
OWNER_MANIFEST = "6a1f71fca89f8d57b340fd6118d9a0a32c880127c39d954adc90ff73a6486dea"


def sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _write(root: Path, files: dict[str, bytes]) -> None:
    for name, raw in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(raw)


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=root, check=True,
                   capture_output=True)


def test_the_owner_closure_at_this_checkout_is_the_map_owner_census() -> None:
    mapping = json.loads((REPO / MAP).read_bytes())
    rows = mapping["roles"]["owner"]
    members = capsules.closure_members(REPO, capsules.OWNER_ENTRIES)
    assert set(members) == {name for name in rows if name.startswith(("tools/", "support/"))} and len(members) == 239
    assert all(sha(raw) == rows[name]["sha256"] for name, raw in members.items())
    assert mapping["manifest_sha256"]["owner"] == OWNER_MANIFEST


HELDOUT_OWNER_MEMBERS = ("tools/w5_heldout_qualification_owner.py", "tools/w5_heldout_study_scope.py",
                         "tools/w5_heldout_role_provision.py", "tools/w5_heldout_role_staging.py",
                         "tools/w5_heldout_model_admission.py", "tools/w5_heldout_cohort_markers.py",
                         "tools/w5_heldout_qualification_diagnostic.py")


def test_the_owner_capsule_enters_the_heldout_qualification_owner_under_its_home() -> None:
    rows = json.loads((REPO / MAP).read_bytes())["roles"]["owner"]
    assert all(member in rows for member in HELDOUT_OWNER_MEMBERS)
    # The operational entrypoint and provisioner never enter the qualification capsule.
    assert "tools/run_w5_heldout_primary.py" not in rows and "tools/w5_heldout_operational_provisioner.py" not in rows
    # Finding 4 (CALLER5): the shared constants moved to a neutral module, so the operational caller is not reached.
    assert "tools/w5_heldout_operational_caller.py" not in rows
    inner = ast.parse((REPO / "tools/w5_native_qualification_inner.py").read_text(encoding="utf-8"))
    called = {node.func.id for node in ast.walk(inner) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    assert {"run_heldout_qualification", "create_qualification_home", "StudyScopeCloser"} <= called
    assert "run_generated_native_qualification" not in called
    import w5_native_qualification_inner as inner_module

    startup = (REPO / "tools/w5_native_qualification_startup.py").read_text(encoding="utf-8")
    for name in ("ledger", "approvals"):
        assert f'Path("{inner_module.QUALIFICATION_HOME / name}")' in startup
    assert "ledger.mkdir" not in startup


def test_the_closure_follows_runtime_root_order_packages_and_function_imports(tmp_path: Path) -> None:
    repo = tmp_path.resolve()
    _write(repo, {
        "tools/a.py": b"import json\nimport b\n\ndef later():\n    import ns.mod\n",
        "tools/b.py": b"from pkg import sub\n",
        "support/b.py": b"SHADOWED = True\n",
        "support/pkg/__init__.py": b"from . import rel\n",
        "support/pkg/sub.py": b"VALUE = 1\n",
        "support/pkg/rel.py": b"VALUE = 2\n",
        "tools/ns/mod.py": b"VALUE = 3\n",
        "tools/unused.py": b"VALUE = 4\n",
    })
    assert set(static_closure(repo, ("tools", "support"), ("a",))) == {
        "tools/a.py", "tools/b.py", "support/pkg/__init__.py", "support/pkg/sub.py", "support/pkg/rel.py",
        "tools/ns/mod.py"}
    assert set(static_closure(repo, ("support", "tools"), ("b",))) == {"support/b.py"}
    with pytest.raises(ValueError, match="w5_static_closure_entry$"):
        static_closure(repo, ("tools",), ("absent",))
    assert sorted(import_names(b"from .x import y\nfrom .z import *\n", "pkg.mod", False)) == [
        "pkg.x", "pkg.x.y", "pkg.z"]


_BOOTSTRAP = (REPO / capsules.BOOTSTRAP).read_bytes()
_INSTALLED = b"INSTALLED = 'generated wheel member'\n"
_SQL = b"-- generated changelog\n"
_FILES = {
    "tools/w5_native_qualification_startup.py": b"import helper\nimport support_mod\n",
    "tools/w5_generated_guest_ownership_probe.py": b"PROBE = 1\n",
    "tools/w5_native_qualification_publisher_entry.py": b"import helper\n",
    "tools/helper.py": b"HELPER = 1\n",
    "tools/unrelated.py": b"UNRELATED = 1\n",
    "src/test/support/python/support_mod.py": b"SUPPORT = 1\n",
    "src/main/resources/rdbms/x.sql": _SQL,
    capsules.BOOTSTRAP: _BOOTSTRAP,
}
_OWNER_TRACKED = {"tools/w5_native_qualification_startup.py", "tools/w5_generated_guest_ownership_probe.py",
                  "tools/helper.py", "support/support_mod.py"}


def _map(owner_tracked=_OWNER_TRACKED, files=_FILES) -> bytes:
    owner = {name: {"sha256": sha(files[capsules.origin(name)]), "tracked_origin": capsules.origin(name)}
             for name in owner_tracked}
    owner["resources/rdbms/x.sql"] = {"sha256": sha(_SQL), "tracked_origin": "src/main/resources/rdbms/x.sql"}
    owner["installed/pkg/m.py"] = {"artifact_source": "release_wheel", "sha256": sha(_INSTALLED)}
    manifest = canonical_bytes({name: row["sha256"] for name, row in owner.items()})
    other = {"tools/helper.py": owner["tools/helper.py"]}
    value = {"base_head": "0" * 40, "schema": "cloe-w5-role-source-map-v1",
             "manifest_sha256": dict.fromkeys(("rank", "grade", "model"), "0" * 64) | {"owner": sha(manifest)},
             "roles": {"owner": owner, "rank": other, "grade": other, "model": {"helper.py": other["tools/helper.py"]}}}
    return json.dumps(value, indent=2, sort_keys=True).encode() + b"\n"


@pytest.fixture
def checkout(tmp_path: Path):
    root = tmp_path.resolve()
    repo = root / "repo"
    repo.mkdir()
    _write(repo, _FILES)
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    _write(root / "installed", {"pkg/m.py": _INSTALLED})

    def build(kind: str, map_raw: bytes | None = None, output: Path | None = None) -> dict:
        raw = _map() if map_raw is None else map_raw
        builder = capsules.build_owner_capsule if kind == "owner" else capsules.build_publisher_capsule
        return builder(repo, raw, expected_map_sha256=sha(raw), installed=root / "installed",
                       output=output or root / kind)
    return root, repo, build


def test_the_owner_capsule_is_the_census_with_the_startup_verifier(checkout) -> None:
    root, _repo, build = checkout
    report = build("owner")
    output = root / "owner"
    manifest = json.loads((output / "source-manifest.json").read_bytes())
    assert set(manifest) == _OWNER_TRACKED | {"resources/rdbms/x.sql", "installed/pkg/m.py"}
    assert report["manifest_sha256"] == sha((output / "source-manifest.json").read_bytes())
    assert (report["source_members"], report["installed_members"], report["members"]) == (4, 2, 6)
    verifier = (output / "verify-source.py").read_bytes()
    assert verifier == _BOOTSTRAP.replace(capsules.PUBLISHER_ENTRY_LINE, capsules.OWNER_ENTRY_LINE) != _BOOTSTRAP
    assert (output / "source/support/support_mod.py").read_bytes() == b"SUPPORT = 1\n"
    assert not (output / "source/tools/unrelated.py").exists()


def test_the_publisher_capsule_is_its_entry_closure_and_the_census_wheel_members(checkout) -> None:
    root, _repo, build = checkout
    report = build("publisher")
    output = root / "publisher"
    manifest = json.loads((output / "source-manifest.json").read_bytes())
    assert set(manifest) == {"tools/w5_native_qualification_publisher_entry.py", "tools/helper.py",
                             "resources/rdbms/x.sql", "installed/pkg/m.py"}
    assert (output / "bootstrap.py").read_bytes() == _BOOTSTRAP and report["bootstrap_sha256"] == sha(_BOOTSTRAP)


def test_a_closure_that_differs_from_the_owner_census_is_refused(checkout) -> None:
    root, _repo, build = checkout
    with pytest.raises(ValueError, match="w5_owner_capsule_closure$"):
        build("owner", _map(_OWNER_TRACKED - {"support/support_mod.py"}))
    with pytest.raises(ValueError, match="w5_owner_capsule_closure$"):
        build("owner", _map(_OWNER_TRACKED | {"tools/unrelated.py"}))
    assert not (root / "owner").exists()


@pytest.mark.parametrize("kind", ("owner", "publisher"))
def test_a_member_that_is_not_its_head_blob_is_refused(checkout, kind: str) -> None:
    root, repo, build = checkout
    (repo / "tools/helper.py").write_bytes(b"HELPER = 2\n")
    raw = _map(files=_FILES | {"tools/helper.py": b"HELPER = 2\n"})
    with pytest.raises(ValueError, match="w5_native_capsule_head:tools/helper.py$"):
        build(kind, raw)
    assert not (root / kind).exists()


@pytest.mark.parametrize("kind", ("owner", "publisher"))
def test_drifted_wheel_members_and_occupied_outputs_are_refused(checkout, kind: str) -> None:
    root, _repo, build = checkout
    (root / "installed/pkg/m.py").write_bytes(_INSTALLED + b"# drift\n")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        build(kind)
    (root / "installed/pkg/m.py").write_bytes(_INSTALLED)
    (root / kind).mkdir()
    with pytest.raises(ValueError, match=f"w5_{kind}_capsule_output$"):
        build(kind)


def test_the_bootstrap_entry_line_must_occur_exactly_once(checkout) -> None:
    _root, repo, build = checkout
    with pytest.raises(ValueError, match="w5_native_capsule_bootstrap$"):
        capsules.owner_verifier(_BOOTSTRAP + capsules.PUBLISHER_ENTRY_LINE)
    (repo / capsules.BOOTSTRAP).write_bytes(_BOOTSTRAP.replace(capsules.PUBLISHER_ENTRY_LINE, b"ENTRY = None\n"))
    with pytest.raises(ValueError, match="w5_native_capsule_bootstrap$"):
        build("publisher")


@pytest.mark.parametrize("name", ("w5_native_qualification_capsules.py", "w5_static_import_closure.py"))
def test_the_builders_contain_no_assert_statement(name: str) -> None:
    tree = ast.parse((REPO / "tools" / name).read_bytes())
    assert not [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assert)]
