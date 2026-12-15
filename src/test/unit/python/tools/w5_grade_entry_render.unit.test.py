"""Prove the in-tree grade entry renderer reproduces the executed grade render and builds checked capsules.

The golden digests are the executed NATIVE7 (v11) grade capsule: template ``9dbecc4c``, bootstrap ``83e5bb56``,
runtime receipt ``97283454`` (public artifact digests only, null model profile and requirements), entry
``d0ee688c`` and executed manifest ``35d3109e``. Builder behavior is proved on a synthetic census over a temporary
checkout. UNIT-REGRESSIONS1 and CI175-FIXES1 changed three installed release-wheel rows of the map, so the map's
candidate manifest became ``c35af327`` (``14da5f85`` before CI175-FIXES1). PRIOR-REFRESH1 then re-pinned the entry
row to the render of the CI176 receipt ``de9069f1`` (the v11 receipt with only the release wheel replaced by
``f378e4ce``): entry ``b9cba1fa``, candidate manifest ``d30123c1``. W5REC-R1B then re-hashed the tracked
``retrieval_w5_matched_attempt.py`` row and added ``retrieval_w5_matched_floor.py``: candidate manifest ``76abf6dd``.
W5REC-R2 re-hashed the launch and floor rows: candidate manifest ``7e939051``.
The entry and the other tracked members are unchanged.
"""

import ast
import json
import shutil
import stat
from hashlib import sha256
from pathlib import Path

import pytest

import w5_grade_entry_render as render
from retrieval_supplement_primitives import canonical_bytes
from w5_native_source_projection import project_role_source
from w5_role_capsule_io import MAP

REPO = Path(render.__file__).resolve().parents[1]
TEMPLATE_SHA256 = "9dbecc4c5b0efc8d75b596676ff14cc1a0c146f10bf27e1077a25a9c25e455dd"
BOOTSTRAP_SHA256 = "83e5bb56ed9e29ee53c0e4ca1b529b126b2306cf46404ac3aaa6b07eee91e903"
GRADE_ENTRY = "d0ee688c3e535dd705bbcb9e6feaa872ce8b415cf6a30e215004bb6cec917703"
# Executed as 35d3109e; UNIT-REGRESSIONS1 and CI175-FIXES1 changed only three installed release-wheel rows (proved
# against the executed manifest in w5_native_source_projection), PRIOR-REFRESH1 only the entry row, and W5REC-R1B
# (d30123c1 before) the attempt row and the added floor row, and W5REC-R2 (76abf6dd before) the launch and floor rows.
GRADE_MANIFEST = "7e9390514c1e3a35cdbb3e461d71635a32847479ad044ef5161fd084446f0c21"
CI176_ENTRY = "b9cba1fa3a40b693bdcbdb003688fcd4ed5659f2dd76df0efd12808fbc1b1fff"
CI176_RUNTIME_SHA256 = "de9069f15b1a61e80d1269b6ecb0915871d2733956417fc10ce19f3068eee5d6"
CI176_WHEEL = "f378e4ce91fcf1d30af1b290036004a7c10ce6a8f2c395b762403548de8baf6a"
RUNTIME_RECEIPT = canonical_bytes({
    "artifact_profile_sha256": None,
    "release_wheel_sha256": "79ba7f7f9863f5d59e079bca1b131136a1eacdf0e578ed888153041f4fbd1905",
    "requirements_sha256": None,
    "role": "grade",
    "runtime_archive_sha256": "efa131b8123911f523845d4b36411936a2e63a66c15457cdc5ac86cd4c7a3a66",
})
RUNTIME_SHA256 = "97283454f868512da1c1702cd1ad52e42ccac9f69d94b7c74afd26c00df18042"


def sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def rendered(template: bytes | None = None, **digests) -> bytes:
    values = dict(bootstrap_sha256=BOOTSTRAP_SHA256, runtime_receipt_sha256=RUNTIME_SHA256) | digests
    return render.render_grade_entry(render.read_template(REPO) if template is None else template, **values)


def test_the_render_from_candidate_inputs_is_the_executed_render_and_the_ci176_render_the_map_pin() -> None:
    assert sha((REPO / render.TEMPLATE).read_bytes()) == TEMPLATE_SHA256
    assert sha((REPO / render.BOOTSTRAP).read_bytes()) == BOOTSTRAP_SHA256
    assert sha(RUNTIME_RECEIPT) == RUNTIME_SHA256 == render.runtime_receipt_sha256(RUNTIME_RECEIPT)
    assert sha(rendered()) == GRADE_ENTRY
    ci176 = canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"release_wheel_sha256": CI176_WHEEL})
    assert sha(ci176) == CI176_RUNTIME_SHA256 == render.runtime_receipt_sha256(ci176)
    assert sha(rendered(runtime_receipt_sha256=CI176_RUNTIME_SHA256)) == CI176_ENTRY
    assert json.loads((REPO / MAP).read_bytes())["roles"]["grade"][render.ENTRY] == {
        "artifact_source": "rendered_entry", "sha256": CI176_ENTRY}


def test_the_real_map_rebuilds_the_candidate_manifest_and_the_reader_accepts_it() -> None:
    raw = (REPO / MAP).read_bytes()
    rows = json.loads(raw)["roles"]["grade"]
    manifest = canonical_bytes({member: "sha256:" + row["sha256"] for member, row in rows.items()})
    assert sha(manifest) == GRADE_MANIFEST == json.loads(raw)["manifest_sha256"]["grade"]
    tracked = project_role_source(REPO, raw, expected_map_sha256=sha(raw), role="grade", manifest_bytes=manifest,
                                  expected_manifest_sha256=GRADE_MANIFEST)
    assert set(rows) - set(tracked) == {render.ENTRY} | {member for member in rows if member.startswith("installed/")}


@pytest.mark.parametrize("digest", ("A" * 64, "sha256:" + "a" * 64, "a" * 63, None))
def test_every_embedded_digest_is_bare_lower_hex(digest) -> None:
    with pytest.raises(ValueError, match="w5_grade_entry_render_digest$"):
        rendered(runtime_receipt_sha256=digest)


def _altered(old: bytes, new: bytes) -> bytes:
    template = render.read_template(REPO)
    assert template.count(old) == 1
    return template.replace(old, new)


@pytest.mark.parametrize("template, code", (
    (lambda: _altered(b"'@BOOTSTRAP_SHA256@'", b"''"), "template"),
    (lambda: _altered(b"'@RUNTIME_RECEIPT_SHA256@'", b"'@RUNTIME_RECEIPT_SHA256@@BOOTSTRAP_SHA256@'"), "template"),
    (lambda: render.read_template(REPO) + b"# stray @\n", "template"),
    (lambda: _altered(b"try:\n", b"try\n"), "syntax"),
    (lambda: _altered(b"run_grade_guest(sys.argv[1:], ", b"run_grade_guest(sys.argv[1:], extra='x', "), "call"),
    (lambda: _altered(b"run_grade_guest(sys.argv[1:], ", b"run_grade_guest(sys.argv, "), "call"),
    (lambda: render.read_template(REPO) + b"run_grade_guest([], bootstrap_sha256='', runtime_receipt_sha256='')\n",
     "call"),
    (lambda: "text", "template"),
))
def test_the_template_must_carry_each_sentinel_once_and_render_one_call(template, code) -> None:
    with pytest.raises(ValueError, match="w5_grade_entry_render_" + code + "$"):
        rendered(template=template())


_INSTALLED = b"INSTALLED = 'generated grade wheel member'\n"
_TRACKED = b"TRACKED = 'generated grade runtime'\n"


def _map(entry_sha256: str, *, grade_pin: str | None = None) -> bytes:
    grade = {render.ENTRY: {"artifact_source": "rendered_entry", "sha256": entry_sha256},
             "installed/pkg/generated.py": {"artifact_source": "release_wheel", "sha256": sha(_INSTALLED)},
             "tools/generated_runtime.py": {"sha256": sha(_TRACKED), "tracked_origin": "tools/generated_runtime.py"}}
    manifest = canonical_bytes({member: "sha256:" + row["sha256"] for member, row in grade.items()})
    other = {"tools/generated_runtime.py": grade["tools/generated_runtime.py"]}
    roles = {"grade": grade, "rank": other, "owner": other,
             "model": {"generated_runtime.py": other["tools/generated_runtime.py"]}}
    pins = dict.fromkeys(("rank", "owner", "model"), "0" * 64) | {"grade": grade_pin or sha(manifest)}
    value = {"base_head": "0" * 40, "manifest_sha256": pins, "roles": roles, "schema": "cloe-w5-role-source-map-v1"}
    return json.dumps(value, indent=2, sort_keys=True).encode() + b"\n"


@pytest.fixture
def capsule(tmp_path: Path):
    root = tmp_path.resolve()
    repo = root / "repo"
    (repo / "tools/w5_role_templates").mkdir(parents=True)
    for name in (render.TEMPLATE, render.BOOTSTRAP):
        shutil.copyfile(REPO / name, repo / name)
    (repo / "tools/generated_runtime.py").write_bytes(_TRACKED)
    (root / "installed/pkg").mkdir(parents=True)
    (root / "installed/pkg/generated.py").write_bytes(_INSTALLED)
    mapping = _map(GRADE_ENTRY)

    def build(map_raw: bytes = mapping, *, receipt: bytes = RUNTIME_RECEIPT, output: Path | None = None,
              map_sha256: str | None = None) -> dict:
        return render.build_grade_capsule(repo, map_raw, expected_map_sha256=map_sha256 or sha(map_raw),
                                          installed=root / "installed", runtime_receipt=receipt,
                                          output=output or root / "capsule")
    return root, repo, build


def test_the_builder_writes_one_verified_capsule(capsule) -> None:
    root, _repo, build = capsule
    report = build()
    assert report == {"entry_sha256": GRADE_ENTRY, "members": 3, "runtime_receipt_sha256": RUNTIME_SHA256,
                      "source_manifest_sha256": report["source_manifest_sha256"]}
    output = root / "capsule"
    assert sorted(path.name for path in (output / "controls").iterdir()) == list(render.CONTROLS)
    assert (output / "controls/role-runtime.json").read_bytes() == RUNTIME_RECEIPT
    assert sha((output / "source/entry/grade.py").read_bytes()) == GRADE_ENTRY
    assert (output / "source/installed/pkg/generated.py").read_bytes() == _INSTALLED
    files = [path for path in output.rglob("*") if path.is_file()]
    assert len(files) == 5 and all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in files)
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o700 for path in output.rglob("*") if path.is_dir())


def test_the_builder_refuses_an_occupied_output_and_drifted_members(capsule) -> None:
    root, repo, build = capsule
    (root / "capsule").mkdir()
    with pytest.raises(ValueError, match="w5_grade_capsule_output$"):
        build()
    with pytest.raises(ValueError, match="w5_grade_capsule_output$"):
        build(output=Path("relative-capsule"))
    (root / "installed/pkg/generated.py").write_bytes(_INSTALLED + b"# drift\n")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        build(output=root / "other")
    (root / "installed/pkg/generated.py").write_bytes(_INSTALLED)
    (repo / "tools/generated_runtime.py").write_bytes(_TRACKED + b"# drift\n")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        build(output=root / "other")
    assert not (root / "other").exists()


def test_the_builder_refuses_a_render_map_or_manifest_it_was_not_given(capsule) -> None:
    _root, repo, build = capsule
    with pytest.raises(ValueError, match="w5_grade_capsule_entry_pin$"):
        build(_map("0" * 64))
    with pytest.raises(ValueError, match="w5_grade_capsule_map$"):
        build(map_sha256="0" * 64)
    with pytest.raises(ValueError, match="w5_grade_capsule_manifest$"):
        build(_map(GRADE_ENTRY, grade_pin="1" * 64))
    (repo / render.BOOTSTRAP).write_bytes((REPO / render.BOOTSTRAP).read_bytes() + b"\n")
    with pytest.raises(ValueError, match="w5_grade_capsule_entry_pin$"):
        build()


@pytest.mark.parametrize("receipt", (
    canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"role": "rank"}),
    canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"artifact_profile_sha256": "0" * 64}),
    canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"requirements_sha256": "0" * 64}),
    canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"release_wheel_sha256": "sha256:" + "0" * 64}),
    canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"extra_sha256": "0" * 64}),
    json.dumps(json.loads(RUNTIME_RECEIPT), indent=2).encode(),
))
def test_the_builder_refuses_any_runtime_receipt_but_the_exact_grade_shape(capsule, receipt: bytes) -> None:
    _root, _repo, build = capsule
    with pytest.raises(ValueError, match="w5_grade_capsule_runtime_receipt$"):
        build(receipt=receipt)


@pytest.mark.parametrize("name", ("w5_grade_entry_render.py", "w5_role_capsule_io.py"))
def test_the_renderer_contains_no_assert_statement(name: str) -> None:
    tree = ast.parse((REPO / "tools" / name).read_bytes())
    assert not [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assert)]
