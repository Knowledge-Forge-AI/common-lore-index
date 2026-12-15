"""Prove the in-tree rank entry renderer reproduces the executed qualification render and builds checked capsules.

The golden digests are the executed NATIVE7 (v11) rank capsule: entry ``844a5184``, auxiliary ``e880c6af``,
executed manifest ``6cbc2a43``, runtime receipt ``8bf1c6b0`` (public artifact digests only), and the earlier
synthetic-only v1 qualification render ``faf64d18``. PRIOR-REFRESH1 pinned the map's entry to the render ``0585d9c6``
of the CI176 receipt ``466dcca4`` (v11 with wheel ``f378e4ce``); manifest ``c3bd3bb0`` (was ``791c2112``).
Builder behavior is proved on a synthetic census over a temporary checkout.

CALLER6: the operational render of the real map, for a fixed fabricated attempt and marker with the real v11
receipt, is golden (auxiliary ``1856a477``, entry ``368697c3``, manifest ``65befaa6``, command shape ``3ade30df``);
it differs from the map's qualification manifest in the entry row only. UNIT-REGRESSIONS1 and CI175-FIXES1 changed
three installed release-wheel rows of the map (executed manifest ``6cbc2a43``; operational ``49511f85``/``f311b26d``
before UNIT-REGRESSIONS1 and ``35b6c3d2``/``e41fccb1`` before CI175-FIXES1); the entry, auxiliary and tracked
members are unchanged. W5REC-R1B changed tracked rows: manifest ``20f387f4``, operational ``81478106``/``8e43f126``.
W5REC-R2 re-hashed the launch and floor rows: manifest ``66461233``, operational ``4a63e2f9``/``0029cd39``.
"""

import ast
import json
import shutil
import stat
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

import w5_rank_entry_render as render
from retrieval_semantic_generator_worker_contracts import WORKER_SOURCE_FILES
from retrieval_supplement_primitives import canonical_bytes
from w5_native_source_projection import project_role_source
from w5_rank_auxiliary import read_rank_auxiliary

REPO = Path(render.__file__).resolve().parents[1]
TEMPLATE_SHA256 = "55823c6727a13fa65838c517586a3002726548df680b817a2e76caff406d9ecd"
BOOTSTRAP_SHA256 = "83e5bb56ed9e29ee53c0e4ca1b529b126b2306cf46404ac3aaa6b07eee91e903"
AUXILIARY_SHA256 = "e880c6afce85851f618bf23f6c4f42c5b74cf128ad505c73b8fceb3a832d086f"
QUALIFICATION_ENTRY = "844a5184ceaca22f24dcf5e24bf43b374420e9fb08dca75b7e6a48db076cacd3"
SYNTHETIC_ENTRY = "faf64d18cb59c71d7580dc3a546a1dafd940eb8877b3ecd6ea0670842aa3b9c3"
# Executed as 6cbc2a43; since then installed, entry and W5REC-R1B and -R2 tracked rows changed
# (w5_native_source_projection; 20f387f4 before W5REC-R2).
RANK_MANIFEST = "6646123361cfb94d9d7c0abd9a3f8eb845490f351252b2a517df8c8e71594664"
CI176_ENTRY = "0585d9c67bc1fb4114735a544ce9c1594d53207bc300df701c8796c66d81d376"
CI176_RUNTIME_SHA256 = "466dcca411aad0ff6f9c0a747cce5625342130aefbca4ef4039bddf72eefe626"
CI176_WHEEL = "f378e4ce91fcf1d30af1b290036004a7c10ce6a8f2c395b762403548de8baf6a"
RUNTIME_RECEIPT = canonical_bytes({
    "artifact_profile_sha256": "033cf41ffc5ca108b6e26638573554bac64b84be744903809904ef3364722180",
    "release_wheel_sha256": "79ba7f7f9863f5d59e079bca1b131136a1eacdf0e578ed888153041f4fbd1905",
    "requirements_sha256": "0adf170008a08e879ad0b5df9eefbf5b3a054695a60b6b5dcc3b8f47cc41d92b",
    "role": "rank",
    "runtime_archive_sha256": "efa131b8123911f523845d4b36411936a2e63a66c15457cdc5ac86cd4c7a3a66",
})
RUNTIME_SHA256 = "8bf1c6b099d9e005661f849b1da06769ac5afd2f523e7f0e6827458a165fa74e"
OPERATIONAL_ATTEMPT = "rc010-w5-operational-golden1"
OPERATIONAL_MARKERS = ("GOLDEN_FIXTURE_PRIVATE_MARKER",)
OPERATIONAL_AUXILIARY = "1856a4772c4eff8b9f399c6a0c9085ee55bf048daf9b713192d87178bbaa3f1c"
OPERATIONAL_ENTRY = "368697c307e9b3ae30c5ec6f04835050f9ffdbd2698a7e80c532ddb754742d46"
OPERATIONAL_MANIFEST = "4a63e2f9e35217b2ab4caf6bdf8ec2a412583c67cb87187bf3e436243a92dbc1"
OPERATIONAL_SHAPE = "sha256:0029cd39772f17bfdfff6f4549bc86de0815bf281b0ce499981b86bb939c9d22"


def sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def rendered(modes=render.QUALIFICATION_MODES, template: bytes | None = None, **digests) -> bytes:
    values = dict(bootstrap_sha256=BOOTSTRAP_SHA256, runtime_receipt_sha256=RUNTIME_SHA256,
                  rank_auxiliary_sha256=AUXILIARY_SHA256) | digests
    return render.render_rank_entry(render.read_template(REPO) if template is None else template,
                                    diagnostic_modes=modes, **values)


def _real_map() -> tuple[bytes, dict]:
    raw = (REPO / render.MAP).read_bytes()
    return raw, json.loads(raw)


def test_every_embedded_input_derives_from_the_candidate(tmp_path: Path) -> None:
    assert sha((REPO / render.TEMPLATE).read_bytes()) == TEMPLATE_SHA256
    assert sha((REPO / render.BOOTSTRAP).read_bytes()) == BOOTSTRAP_SHA256
    assert sha(RUNTIME_RECEIPT) == RUNTIME_SHA256
    auxiliary = render.render_rank_auxiliary(REPO, attempt_id=render.QUALIFICATION_ATTEMPT_ID,
                                             private_markers=render.QUALIFICATION_PRIVATE_MARKERS)
    assert sha(auxiliary) == AUXILIARY_SHA256
    (tmp_path / "rank-auxiliary.json").write_bytes(auxiliary)
    observed = read_rank_auxiliary(tmp_path.resolve(), AUXILIARY_SHA256)
    assert observed.attempt == render.QUALIFICATION_ATTEMPT_ID and set(observed.closure) == set(WORKER_SOURCE_FILES)


def test_the_held_out_capable_render_is_the_map_pin_and_differs_from_synthetic_in_one_line() -> None:
    qualification, synthetic = rendered(), rendered(render.SYNTHETIC_MODES)
    assert sha(qualification) == QUALIFICATION_ENTRY and sha(synthetic) == SYNTHETIC_ENTRY
    ci176 = canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"release_wheel_sha256": CI176_WHEEL})
    assert sha(ci176) == CI176_RUNTIME_SHA256 == render._runtime_receipt(ci176)
    assert sha(rendered(runtime_receipt_sha256=CI176_RUNTIME_SHA256)) == CI176_ENTRY
    assert _real_map()[1]["roles"]["rank"][render.ENTRY] == {"artifact_source": "rendered_entry",
                                                              "sha256": CI176_ENTRY}
    changed = [(a, b) for a, b in zip(synthetic.splitlines(), qualification.splitlines(), strict=True) if a != b]
    assert changed == [(b"    if len(args) == 8 and args[2:4] == ['--mode', 'synthetic']:",
                        b"    if len(args) == 8 and args[2:4] in (['--mode', 'synthetic'], ['--mode', 'held_out']):")]


def test_the_real_map_rebuilds_the_candidate_manifest_and_the_reader_accepts_it() -> None:
    raw, mapping = _real_map()
    rows = mapping["roles"]["rank"]
    manifest = canonical_bytes({member: "sha256:" + row["sha256"] for member, row in rows.items()})
    assert sha(manifest) == RANK_MANIFEST == mapping["manifest_sha256"]["rank"]
    tracked = project_role_source(REPO, raw, expected_map_sha256=sha(raw), role="rank", manifest_bytes=manifest,
                                  expected_manifest_sha256=RANK_MANIFEST)
    assert set(tracked) == {member for member, row in rows.items() if "tracked_origin" in row}
    assert set(rows) - set(tracked) == {render.ENTRY} | {member for member in rows if member.startswith("installed/")}


@pytest.mark.parametrize("modes", (("held_out",), ["synthetic"], ("held_out", "synthetic"), ()))
def test_the_mode_set_is_closed(modes) -> None:
    with pytest.raises(ValueError, match="w5_rank_entry_render_modes$"):
        rendered(modes)


@pytest.mark.parametrize("digest", ("A" * 64, "sha256:" + "a" * 64, "a" * 63, None))
def test_every_embedded_digest_is_bare_lower_hex(digest) -> None:
    with pytest.raises(ValueError, match="w5_rank_entry_render_digest$"):
        rendered(rank_auxiliary_sha256=digest)


def _altered(old: bytes, new: bytes) -> bytes:
    template = render.read_template(REPO)
    assert template.count(old) == 1
    return template.replace(old, new)


@pytest.mark.parametrize("template, code", (
    (lambda: _altered(b"'@BOOTSTRAP_SHA256@'", b"''"), "template"),
    (lambda: _altered(b"@MODE_CONDITION@:", b"@MODE_CONDITION@ or @MODE_CONDITION@:"), "template"),
    (lambda: render.read_template(REPO) + b"# stray @\n", "template"),
    (lambda: _altered(b"try:\n", b"try\n"), "syntax"),
    (lambda: _altered(b"run_rank_guest(sys.argv[1:], ", b"run_rank_guest(sys.argv[1:], extra='x', "), "call"),
    (lambda: render.read_template(REPO) + b"if args[2:4]:\n    pass\n", "mode"),
    (lambda: "text", "template"),
))
def test_the_template_must_carry_each_sentinel_once_and_render_one_call_and_one_mode_test(template, code) -> None:
    with pytest.raises(ValueError, match="w5_rank_entry_render_" + code + "$"):
        rendered(template=template())


_INSTALLED = b"INSTALLED = 'generated rank wheel member'\n"
_TRACKED = b"TRACKED = 'generated rank runtime'\n"


def _checkout(root: Path) -> Path:
    repo = root / "repo"
    (repo / "tools/w5_role_templates").mkdir(parents=True)
    for name in (*(f"tools/{name}" for name in WORKER_SOURCE_FILES), render.TEMPLATE, render.BOOTSTRAP):
        shutil.copyfile(REPO / name, repo / name)
    (repo / "tools/generated_runtime.py").write_bytes(_TRACKED)
    return repo


def _map(entry_sha256: str, *, rank_pin: str | None = None) -> bytes:
    rank = {render.ENTRY: {"artifact_source": "rendered_entry", "sha256": entry_sha256},
            "installed/pkg/generated.py": {"artifact_source": "release_wheel", "sha256": sha(_INSTALLED)},
            "tools/generated_runtime.py": {"sha256": sha(_TRACKED), "tracked_origin": "tools/generated_runtime.py"}}
    manifest = canonical_bytes({member: "sha256:" + row["sha256"] for member, row in rank.items()})
    other = {"tools/generated_runtime.py": rank["tools/generated_runtime.py"]}
    roles = {"rank": rank, "grade": other, "owner": other, "model": {"generated_runtime.py": other[
        "tools/generated_runtime.py"]}}
    pins = dict.fromkeys(("grade", "owner", "model"), "0" * 64) | {"rank": rank_pin or sha(manifest)}
    value = {"base_head": "0" * 40, "manifest_sha256": pins, "roles": roles, "schema": "cloe-w5-role-source-map-v1"}
    return json.dumps(value, indent=2, sort_keys=True).encode() + b"\n"


@pytest.fixture
def capsule(tmp_path: Path):
    root = tmp_path.resolve()
    repo = _checkout(root)
    installed = root / "installed/pkg"
    installed.mkdir(parents=True)
    (installed / "generated.py").write_bytes(_INSTALLED)
    mapping = _map(sha(rendered()))

    def build(map_raw: bytes = mapping, *, receipt: bytes = RUNTIME_RECEIPT, output: Path | None = None,
              operational: bool = False, **options) -> dict:
        builder: Any = render.build_rank_capsule
        if operational:
            builder = render.build_operational_rank_capsule
            options = {"attempt_id": OPERATIONAL_ATTEMPT, "private_markers": OPERATIONAL_MARKERS} | options
        return builder(repo, map_raw, expected_map_sha256=options.pop("map_sha256", sha(map_raw)),
                       installed=root / "installed", runtime_receipt=receipt, output=output or root / "capsule",
                       **options)
    return root, repo, build


def test_the_builder_writes_one_verified_capsule(capsule) -> None:
    root, _repo, build = capsule
    report = build()
    assert report == {"entry_sha256": QUALIFICATION_ENTRY, "members": 3, "rank_auxiliary_sha256": AUXILIARY_SHA256,
                      "runtime_receipt_sha256": RUNTIME_SHA256, "source_manifest_sha256": report["source_manifest_sha256"],
                      "diagnostic_modes": ["synthetic", "held_out"]}
    output = root / "capsule"
    assert sorted(path.name for path in (output / "controls").iterdir()) == list(render.CONTROLS)
    assert (output / "controls/role-runtime.json").read_bytes() == RUNTIME_RECEIPT
    assert sha((output / "controls/role-source-manifest.json").read_bytes()) == report["source_manifest_sha256"]
    assert (output / "source/installed/pkg/generated.py").read_bytes() == _INSTALLED
    assert (output / "source/tools/generated_runtime.py").read_bytes() == _TRACKED
    assert sha((output / "source/entry/rank.py").read_bytes()) == QUALIFICATION_ENTRY
    files = [path for path in output.rglob("*") if path.is_file()]
    assert len(files) == 6 and all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in files)


def test_the_builder_refuses_an_occupied_output(capsule) -> None:
    root, _repo, build = capsule
    (root / "capsule").mkdir()
    with pytest.raises(ValueError, match="w5_rank_capsule_output$"):
        build()
    with pytest.raises(ValueError, match="w5_rank_capsule_output$"):
        build(output=Path("relative-capsule"))


def test_the_builder_refuses_drifted_installed_and_tracked_members(capsule) -> None:
    root, repo, build = capsule
    (root / "installed/pkg/generated.py").write_bytes(_INSTALLED + b"# drift\n")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        build()
    (root / "installed/pkg/generated.py").write_bytes(_INSTALLED)
    (repo / "tools/generated_runtime.py").write_bytes(_TRACKED + b"# drift\n")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        build()
    assert not (root / "capsule").exists()


def test_the_builder_refuses_a_render_the_map_does_not_pin(capsule) -> None:
    _root, repo, build = capsule
    with pytest.raises(ValueError, match="w5_rank_capsule_entry_pin$"):
        build(diagnostic_modes=render.SYNTHETIC_MODES)
    with pytest.raises(ValueError, match="w5_rank_capsule_entry_pin$"):
        build(attempt_id="rc010-w5-native-qualification2")
    with pytest.raises(ValueError, match="w5_rank_capsule_entry_pin$"):
        build(_map(SYNTHETIC_ENTRY))
    (repo / render.BOOTSTRAP).write_bytes((REPO / render.BOOTSTRAP).read_bytes() + b"\n")
    with pytest.raises(ValueError, match="w5_rank_capsule_entry_pin$"):
        build()


def test_the_builder_refuses_a_map_or_manifest_it_was_not_given(capsule) -> None:
    _root, _repo, build = capsule
    with pytest.raises(ValueError, match="w5_rank_capsule_map$"):
        build(map_sha256="0" * 64)
    with pytest.raises(ValueError, match="w5_rank_capsule_map$"):
        build(map_sha256="sha256:" + "0" * 64)
    with pytest.raises(ValueError, match="w5_rank_capsule_manifest$"):
        build(_map(sha(rendered()), rank_pin="1" * 64))


@pytest.mark.parametrize("receipt", (
    canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"role": "grade"}),
    canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"extra_sha256": "0" * 64}),
    canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"requirements_sha256": "sha256:" + "0" * 64}),
    json.dumps(json.loads(RUNTIME_RECEIPT), indent=2).encode(),
))
def test_the_builder_refuses_any_runtime_receipt_but_the_exact_rank_shape(capsule, receipt: bytes) -> None:
    _root, _repo, build = capsule
    with pytest.raises(ValueError, match="w5_rank_capsule_runtime_receipt$"):
        build(receipt=receipt)


def test_the_renderer_contains_no_assert_statement() -> None:
    tree = ast.parse(Path(render.__file__).read_bytes())
    assert not [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assert)]


# Operational rank capsule (CALLER6) ----------------------------------------------------------------------------

def _operational(repo: Path = REPO, map_raw: bytes | None = None, *, receipt: bytes = RUNTIME_RECEIPT,
                 auxiliary: bytes | None = None, map_sha256: str | None = None):
    raw = _real_map()[0] if map_raw is None else map_raw
    aux = render.render_rank_auxiliary(repo, attempt_id=OPERATIONAL_ATTEMPT, private_markers=OPERATIONAL_MARKERS) \
        if auxiliary is None else auxiliary
    return render.operational_rank_source(repo, raw, expected_map_sha256=map_sha256 or sha(raw),
                                          runtime_receipt=receipt, auxiliary=aux)


def test_the_operational_render_of_the_real_map_is_golden_and_replaces_only_the_entry_row() -> None:
    raw, mapping = _real_map()
    source = _operational()
    auxiliary = render.render_rank_auxiliary(REPO, attempt_id=OPERATIONAL_ATTEMPT, private_markers=OPERATIONAL_MARKERS)
    assert sha(auxiliary) == OPERATIONAL_AUXILIARY
    assert sha(source.entry) == OPERATIONAL_ENTRY != QUALIFICATION_ENTRY
    assert source.entry == rendered(rank_auxiliary_sha256=OPERATIONAL_AUXILIARY)
    assert source.manifest_sha256 == OPERATIONAL_MANIFEST and source.attempt_id == OPERATIONAL_ATTEMPT
    assert render.rank_command_shape(source.bootstrap, source.manifest_sha256) == OPERATIONAL_SHAPE
    qualification = json.loads(canonical_bytes({m: "sha256:" + r["sha256"] for m, r in mapping["roles"]["rank"].items()}))
    operational = json.loads(source.manifest)
    assert {m for m in operational if operational[m] != qualification[m]} == {render.ENTRY}
    assert set(source.tracked) == {m for m, r in mapping["roles"]["rank"].items() if "tracked_origin" in r}


def test_the_rank_credential_is_the_generated_role_configuration_member() -> None:
    from w5_generated_role_config import CREDENTIAL_MEMBER
    assert render.RANK_CREDENTIAL == CREDENTIAL_MEMBER


@pytest.mark.parametrize("attempt, markers, code", (
    (render.QUALIFICATION_ATTEMPT_ID, OPERATIONAL_MARKERS, "operational_attempt"),
    ("bad attempt id", OPERATIONAL_MARKERS, "operational_attempt"),
    (OPERATIONAL_ATTEMPT, [], "operational_markers"),
    (OPERATIONAL_ATTEMPT, ["  "], "operational_markers"),
    (OPERATIONAL_ATTEMPT, ["bad\u0000marker"], "operational_markers"),
    (OPERATIONAL_ATTEMPT, "MARKER", "operational_markers"),
))
def test_the_operational_auxiliary_names_a_new_attempt_and_valid_markers(attempt, markers, code) -> None:
    raw = canonical_bytes({"attempt_id": attempt, "private_markers": markers,
                           "worker_source_closure": dict(render.worker_closure(REPO).digests)})
    with pytest.raises(ValueError, match="w5_rank_capsule_" + code + "$"):
        _operational(auxiliary=raw)


def test_the_operational_auxiliary_must_be_the_in_tree_canonical_render() -> None:
    good = json.loads(render.render_rank_auxiliary(REPO, attempt_id=OPERATIONAL_ATTEMPT,
                                                   private_markers=OPERATIONAL_MARKERS))
    stale = dict(good, worker_source_closure=dict(good["worker_source_closure"],
                                                  **{WORKER_SOURCE_FILES[0]: "sha256:" + "0" * 64}))
    for raw in (canonical_bytes(stale), json.dumps(good, indent=1).encode(),
                canonical_bytes(dict(good, extra="x"))):
        with pytest.raises(ValueError, match="w5_rank_capsule_operational_auxiliary$"):
            _operational(auxiliary=raw)


def test_the_operational_render_refuses_map_receipt_and_manifest_drift() -> None:
    raw, mapping = _real_map()
    with pytest.raises(ValueError, match="w5_rank_capsule_map$"):
        _operational(map_sha256="0" * 64)
    mapping["manifest_sha256"]["rank"] = "1" * 64
    drifted = json.dumps(mapping, indent=2, sort_keys=True).encode() + b"\n"
    with pytest.raises(ValueError, match="w5_rank_capsule_manifest$"):
        _operational(map_raw=drifted)
    with pytest.raises(ValueError, match="w5_rank_capsule_runtime_receipt$"):
        _operational(receipt=canonical_bytes(json.loads(RUNTIME_RECEIPT) | {"role": "grade"}))


def test_the_operational_builder_writes_a_capsule_the_map_does_not_pin(capsule) -> None:
    root, repo, build = capsule
    report = build(operational=True)
    output = root / "capsule"
    entry = (output / "source/entry/rank.py").read_bytes()
    manifest = (output / "controls/role-source-manifest.json").read_bytes()
    assert report["entry_sha256"] == sha(entry) != QUALIFICATION_ENTRY
    assert report["source_manifest_sha256"] == sha(manifest) and report["members"] == 3
    assert report["rank_command_shape"] == render.rank_command_shape((repo / render.BOOTSTRAP).read_bytes(), sha(manifest))
    observed = read_rank_auxiliary(output / "controls", report["rank_auxiliary_sha256"])
    assert observed.attempt == OPERATIONAL_ATTEMPT and observed.markers == OPERATIONAL_MARKERS
    files = [path for path in output.rglob("*") if path.is_file()]
    assert len(files) == 6 and all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in files)


def test_the_operational_builder_refuses_drift_and_the_qualification_attempt(capsule) -> None:
    root, repo, build = capsule
    with pytest.raises(ValueError, match="w5_rank_capsule_operational_attempt$"):
        build(operational=True, attempt_id=render.QUALIFICATION_ATTEMPT_ID)
    with pytest.raises(ValueError, match="w5_rank_capsule_operational_markers$"):
        build(operational=True, private_markers=())
    (root / "installed/pkg/generated.py").write_bytes(_INSTALLED + b"# drift\n")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        build(operational=True)
    (root / "installed/pkg/generated.py").write_bytes(_INSTALLED)
    (repo / "tools/generated_runtime.py").write_bytes(_TRACKED + b"# drift\n")
    with pytest.raises(ValueError, match="member_digest_mismatch"):
        build(operational=True)
    (repo / "tools/generated_runtime.py").write_bytes(_TRACKED)
    template = repo / render.TEMPLATE
    template.write_bytes(template.read_bytes().replace(b"@BOOTSTRAP_SHA256@", b"", 1))
    with pytest.raises(ValueError, match="w5_rank_entry_render_template$"):
        build(operational=True)
    assert not (root / "capsule").exists()


def test_a_drifted_checkout_renders_another_operational_entry(capsule) -> None:
    """Bootstrap, template or worker drift cannot be pinned silently: the render, and so ``rank_source``, change."""
    _root, repo, _build = capsule
    mapping = _map(sha(rendered()))
    receipt = RUNTIME_RECEIPT
    auxiliary = render.render_rank_auxiliary(repo, attempt_id=OPERATIONAL_ATTEMPT, private_markers=OPERATIONAL_MARKERS)
    before = _operational(repo, mapping, receipt=receipt, auxiliary=auxiliary)
    (repo / render.BOOTSTRAP).write_bytes((REPO / render.BOOTSTRAP).read_bytes() + b"\n")
    after = _operational(repo, mapping, receipt=receipt, auxiliary=auxiliary)
    assert after.entry != before.entry and after.manifest_sha256 != before.manifest_sha256
    (repo / "tools" / WORKER_SOURCE_FILES[0]).write_bytes(b"# drifted worker\n")
    with pytest.raises(ValueError, match="w5_rank_capsule_operational_auxiliary$"):
        _operational(repo, mapping, receipt=receipt, auxiliary=auxiliary)


def test_the_cli_requires_both_operational_options_and_reads_canonical_markers(tmp_path: Path, capsys) -> None:
    with pytest.raises(SystemExit) as exited:
        render.main(["--map-sha256", "0" * 64, "--installed", str(tmp_path), "--runtime-receipt", str(tmp_path / "r"),
                     "--output", str(tmp_path / "o"), "--operational-attempt-id", OPERATIONAL_ATTEMPT])
    assert exited.value.code == 2 and "required together" in capsys.readouterr().err
    markers = tmp_path.resolve() / "markers.json"
    markers.write_bytes(canonical_bytes(list(OPERATIONAL_MARKERS)))
    assert render.read_private_markers(markers) == OPERATIONAL_MARKERS
    for raw in (b'[ "A"]', canonical_bytes([]), canonical_bytes(["A", 1])):
        markers.write_bytes(raw)
        with pytest.raises(ValueError, match="w5_rank_capsule_operational_markers$"):
            render.read_private_markers(markers)
