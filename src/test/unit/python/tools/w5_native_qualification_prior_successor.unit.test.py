"""Prove the prior-successor producer moves only reviewed pins and refuses every unreviewed or unbound drift.

The real inputs (prior bundle ``c8aae48c``, CI176 wheel ``f378e4ce``) are outside the repository; the produced set is
recorded in the operations note. Here a temporary Git checkout, a tiny wheel whose payload is that checkout's tracked
source, a synthetic map and small stand-in archives prove the producer, with the artifact-profile verifier stubbed.
The real map is checked directly: its rank and grade entries are the renders of the derived CI176 receipts, and the
same derivation reproduces the executed v11 receipts ``8bf1c6b0`` and ``97283454`` byte for byte.
"""

import base64
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

import w5_grade_entry_render as grade_render
import w5_native_qualification_prior_successor as producer
import w5_native_qualification_projection as projection
import w5_rank_entry_render as rank_render
from retrieval_supplement_primitives import canonical_bytes

REPO = Path(producer.__file__).resolve().parents[1]
DIST = "common_lore_index-0.1.0.dist-info"
PROFILE = "b" * 64
TRACKED = {"pyproject.toml": b"[project]\n", "LICENSE": b"license\n", "NOTICE": b"notice\n",
           "src/main/python/common_lore_index/__init__.py": b"VERSION = 1\n",
           "src/main/resources/rdbms/a.sql": b"select 1;\n",
           "tools/w5_generated_guest_ownership_probe.py": b"PROBE = 1\n",
           "tools/w5_role_source_bootstrap.py": b"BOOT = 1\n", "tools/w5_model_worker_preimport.py": b"MODEL = 1\n"}
MODEL = b"MODEL = 2\n"


def sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=repo,
                          check=True, capture_output=True, text=True).stdout.strip()


def _wheel(members: dict[str, bytes]) -> bytes:
    rows = [f"{name},sha256={base64.urlsafe_b64encode(sha256(raw).digest()).rstrip(b'=').decode()},{len(raw)}"
            for name, raw in members.items()] + [f"{DIST}/RECORD,,"]
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, raw in members.items():
            archive.writestr(name, raw)
        archive.writestr(f"{DIST}/RECORD", "\n".join(rows) + "\n")
    return buffer.getvalue()


def _payload(changes: dict[str, bytes | None] | None = None) -> dict[str, bytes]:
    members = {"common_lore_index/__init__.py": TRACKED["src/main/python/common_lore_index/__init__.py"],
               "common_lore_index-0.1.0.data/data/share/common-lore-index/rdbms/a.sql": TRACKED[
                   "src/main/resources/rdbms/a.sql"],
               f"{DIST}/licenses/LICENSE": b"license\n", f"{DIST}/licenses/NOTICE": b"notice\n",
               f"{DIST}/METADATA": b"Name: common-lore-index\n", f"{DIST}/WHEEL": b"Wheel-Version: 1.0\n"}
    for name, raw in (changes or {}).items():
        members.pop(name, None)
        if raw is not None:
            members[name] = raw
    return members


def _stub_profile(monkeypatch, identity: str = "sha256:" + PROFILE) -> None:
    requirements = lambda profile=None: "requirements\n"  # noqa: E731
    monkeypatch.setattr(producer, "verify_artifact_directory", lambda root: SimpleNamespace(
        source_identity_sha256=identity))
    monkeypatch.setattr(producer, "derive_offline_requirements", requirements)
    monkeypatch.setattr(projection, "derive_offline_requirements", requirements)


@pytest.fixture
def case(tmp_path: Path, monkeypatch):
    root = tmp_path.resolve()
    repo = root / "checkout"
    for name, raw in TRACKED.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_bytes(raw)
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "source")
    source = _git(repo, "rev-parse", "HEAD")
    (repo / "tools/w5_model_worker_preimport.py").write_bytes(MODEL)
    _git(repo, "commit", "-qam", "bootstrap")
    _stub_profile(monkeypatch)
    wheel_raw = _wheel(_payload())
    (root / "new.whl").write_bytes(wheel_raw)
    prior = root / "prior"
    for name, raw in (("sdk.tar", b"sdk"), ("postgres.tar", b"postgres"), ("grant.json", b"{}"),
                      (projection.WHEEL, b"old wheel"), ("worker/worker-source-manifest.json", b"manifest"),
                      ("worker/source/w.py", b"W = 1\n"), ("artifacts/model/m.bin", b"model")):
        (prior / name).parent.mkdir(parents=True, exist_ok=True)
        (prior / name).write_bytes(raw)
    (prior / "sdk.tar").chmod(0o400)
    old = {"release_wheel_sha256": sha(b"old wheel"), "postgres": {"archive_sha256": "sha256:" + sha(b"postgres")},
           "child_sdk": {"archive_sha256": "sha256:" + sha(b"sdk")}, "model_artifact_profile_sha256": "sha256:"
           + PROFILE, "model_manifest_sha256": sha(b"manifest")} | {
        name: sha(TRACKED["tools/" + file]) for name, file in projection.CARRIED_FILES.items()}
    receipts = projection.prior_receipts(old, sha(b"old wheel"))
    for role, raw in receipts.items():
        (prior / "guest" / role / "controls").mkdir(parents=True)
        (prior / "guest" / role / "controls/role-runtime.json").write_bytes(raw)
    old["roles"] = {role: {"host_runtime_receipt_sha256": sha(raw)} for role, raw in receipts.items()}
    (prior / "bundle.json").write_bytes(canonical_bytes(old))
    with ZipFile(io.BytesIO(wheel_raw)) as archive:
        record = archive.read(f"{DIST}/RECORD")
    installed = {"installed/common_lore_index/__init__.py": TRACKED["src/main/python/common_lore_index/__init__.py"],
                 f"installed/{DIST}/RECORD": record}
    rows = {name: {"artifact_source": "release_wheel", "sha256": sha(raw)} for name, raw in installed.items()}
    (repo / producer.MAP).parent.mkdir(parents=True)
    (repo / producer.MAP).write_bytes(canonical_bytes({"roles": {"rank": rows, "grade": rows, "model": {}}}))
    entries = {"rank": {"entry_sha256": "1" * 64}}
    monkeypatch.setattr(producer, "entry_pins", lambda repo, mapping, receipts: entries)
    draft = {"schema": producer.DRAFT_SCHEMA, "predecessor_prior": str(prior),
             "predecessor_bundle_sha256": sha(canonical_bytes(old)), "release_wheel": str(root / "new.whl"),
             "release_wheel_sha256": sha(wheel_raw), "wheel_source_commit": source,
             "carried_member_changes": {"model_bootstrap_sha256": {"sha256": sha(MODEL), "reason": "import rewrite"}},
             "map_sha256": sha((repo / producer.MAP).read_bytes()), "output": str(root / "out")}
    return SimpleNamespace(root=root, repo=repo, prior=prior, old=old, draft=draft, wheel=wheel_raw)


def test_the_producer_writes_the_successor_set_and_a_record_the_projection_accepts(case) -> None:
    report = producer.produce_prior_successor(case.draft, case.repo)
    out = case.root / "out"
    raw = (out / "prior" / projection.SUCCESSOR_NAME).read_bytes()
    assert report["prior_successor_sha256"] == sha(raw) and report["release_wheel_sha256"] == sha(case.wheel)
    pins = projection.read_prior_successor(raw, case.old, case.draft["predecessor_bundle_sha256"],
                                           case.draft["wheel_source_commit"])
    receipts = projection.prior_receipts(case.old, sha(case.wheel))
    assert pins.wheel == sha(case.wheel) and pins.receipts == {role: sha(raw) for role, raw in receipts.items()}
    assert pins.carried["model_bootstrap_sha256"] == sha(MODEL) and json.loads(raw)["carried_members"] == {
        "model_bootstrap_sha256": {"predecessor_sha256": sha(b"MODEL = 1\n"), "sha256": sha(MODEL),
                                   "reason": "import rewrite"}}
    for role, receipt in receipts.items():
        assert (out / "receipts" / f"{role}-role-runtime.json").read_bytes() == receipt
        assert json.loads(receipt)["release_wheel_sha256"] == sha(case.wheel)
    assert rank_render._runtime_receipt(receipts["rank"]) and grade_render.runtime_receipt_sha256(receipts["grade"])
    copied = sorted(path.relative_to(out / "prior").as_posix() for path in (out / "prior").rglob("*") if path.is_file())
    assert copied == sorted(["artifacts/model/m.bin", "bundle.json", "grant.json", "postgres.tar", "sdk.tar",
                             projection.SUCCESSOR_NAME, projection.WHEEL, "worker/source/w.py",
                             "worker/worker-source-manifest.json"])
    assert all((out / "prior" / name).read_bytes() == (case.prior / name).read_bytes() for name in copied
               if name not in (projection.SUCCESSOR_NAME, projection.WHEEL))
    assert (out / "prior" / projection.WHEEL).read_bytes() == case.wheel
    assert oct((out / "prior/sdk.tar").stat().st_mode & 0o777) == oct(0o400)
    assert (out / "installed/share/common-lore-index/rdbms/a.sql").read_bytes() == b"select 1;\n"
    assert (out / f"installed/{DIST}/RECORD").is_file() and not (out / "prior/guest").exists()


def _refused(case, code: str, *, written: bool = False) -> None:
    with pytest.raises(ValueError, match=code + "$"):
        producer.produce_prior_successor(case.draft, case.repo)
    out = case.root / "out"
    assert out.exists() is written and not (out / "prior" / projection.SUCCESSOR_NAME).exists()


def _new_wheel(case, members: dict[str, bytes]) -> None:
    case.wheel = _wheel(members)
    (case.root / "new.whl").write_bytes(case.wheel)
    case.draft["release_wheel_sha256"] = sha(case.wheel)


def test_an_unreviewed_or_unbound_wheel_is_refused(case) -> None:
    case.draft["release_wheel_sha256"] = "0" * 64
    _refused(case, "w5_heldout_release_wheel_digest")
    case.draft.update(release_wheel=str(case.prior / projection.WHEEL), release_wheel_sha256=sha(b"old wheel"))
    _refused(case, "w5_prior_successor_wheel")
    case.draft["release_wheel"] = str(case.root / "new.whl")
    _new_wheel(case, _payload({"common_lore_index/__init__.py": b"VERSION = 2\n"}))
    _refused(case, "w5_prior_successor_wheel_source_member")
    _new_wheel(case, _payload({"common_lore_index-0.1.0.data/data/share/common-lore-index/rdbms/a.sql": None}))
    _refused(case, "w5_prior_successor_wheel_source_member")


def test_the_source_commit_must_be_the_last_clean_packaged_commit(case) -> None:
    case.draft["wheel_source_commit"] = _git(case.repo, "rev-parse", "HEAD")
    _refused(case, "w5_prior_successor_wheel_commit")
    case.draft["wheel_source_commit"] = _git(case.repo, "rev-parse", "HEAD~1")
    (case.repo / "src/main/python/common_lore_index/extra.py").write_bytes(b"")
    _refused(case, "w5_prior_successor_source_dirty")


@pytest.mark.parametrize("changes", (
    {}, {"model_bootstrap_sha256": {"sha256": "0" * 64, "reason": "wrong digest"}},
    {"model_bootstrap_sha256": {"sha256": sha(MODEL), "reason": " "}},
    {"model_bootstrap_sha256": {"sha256": sha(MODEL), "reason": "r"},
     "ownership_probe_sha256": {"sha256": sha(b"PROBE = 1\n"), "reason": "unchanged"}},
    {"unknown_sha256": {"sha256": "0" * 64, "reason": "r"}},
))
def test_carried_drift_moves_only_through_an_exact_reviewed_row(case, changes) -> None:
    case.draft["carried_member_changes"] = changes
    _refused(case, "w5_prior_successor_carried_member")


def test_a_carried_bootstrap_must_be_its_head_blob(case) -> None:
    (case.repo / "tools/w5_generated_guest_ownership_probe.py").write_bytes(b"PROBE = 2\n")
    _refused(case, "w5_prior_successor_carried_source")


def test_predecessor_receipt_digest_or_field_drift_is_refused(case) -> None:
    path = case.prior / "guest/grade/controls/role-runtime.json"
    path.write_bytes(path.read_bytes().replace(b"grade", b"grade "))
    _refused(case, "w5_prior_successor_receipt")
    drifted = canonical_bytes(json.loads(projection.prior_receipts(case.old, sha(b"old wheel"))["grade"])
                              | {"runtime_archive_sha256": "0" * 64})
    path.write_bytes(drifted)
    old = case.old | {"roles": case.old["roles"] | {"grade": {"host_runtime_receipt_sha256": sha(drifted)}}}
    (case.prior / "bundle.json").write_bytes(canonical_bytes(old))
    case.draft["predecessor_bundle_sha256"] = sha(canonical_bytes(old))
    _refused(case, "w5_prior_successor_receipt")


def test_map_rows_bundle_profile_and_output_are_bound(case, monkeypatch) -> None:
    case.draft["predecessor_bundle_sha256"] = "0" * 64
    _refused(case, "w5_prior_successor_bundle")
    case.draft["predecessor_bundle_sha256"] = sha(canonical_bytes(case.old))
    case.draft["map_sha256"] = "0" * 64
    _refused(case, "w5_prior_successor_map")
    original = (case.repo / producer.MAP).read_bytes()
    mapping = json.loads(original)
    mapping["roles"]["grade"]["installed/common_lore_index/other.py"] = {"artifact_source": "release_wheel",
                                                                         "sha256": "0" * 64}
    (case.repo / producer.MAP).write_bytes(canonical_bytes(mapping))
    case.draft["map_sha256"] = sha(canonical_bytes(mapping))
    _refused(case, "w5_prior_successor_installed")
    (case.repo / producer.MAP).write_bytes(original)
    case.draft["map_sha256"] = sha(original)
    _stub_profile(monkeypatch, "sha256:" + "0" * 64)
    _refused(case, "w5_prior_successor_profile")
    _stub_profile(monkeypatch)
    (case.root / "out").mkdir()
    _refused(case, "w5_prior_successor_output", written=True)


def test_a_copy_that_does_not_match_its_bundle_pin_leaves_no_record(case) -> None:
    (case.prior / "postgres.tar").write_bytes(b"other")
    _refused(case, "w5_prior_successor_copy", written=True)


def _native7() -> dict:
    return {"release_wheel_sha256": "79ba7f7f9863f5d59e079bca1b131136a1eacdf0e578ed888153041f4fbd1905",
            "postgres": {"archive_sha256": "sha256:efa131b8123911f523845d4b36411936a2e63a66c15457cdc5ac86cd4c7a3a66"},
            "model_artifact_profile_sha256": "sha256:033cf41ffc5ca108b6e26638573554bac64b84be744903809904ef3364722180"}


def test_the_derivation_reproduces_the_v11_receipts_and_the_map_pins_the_ci176_renders() -> None:
    old = _native7()
    v11 = projection.prior_receipts(old, old["release_wheel_sha256"])
    assert {role: sha(raw) for role, raw in v11.items()} == {
        "rank": "8bf1c6b099d9e005661f849b1da06769ac5afd2f523e7f0e6827458a165fa74e",
        "grade": "97283454f868512da1c1702cd1ad52e42ccac9f69d94b7c74afd26c00df18042"}
    ci176 = projection.prior_receipts(old, "f378e4ce91fcf1d30af1b290036004a7c10ce6a8f2c395b762403548de8baf6a")
    assert {role: sha(raw) for role, raw in ci176.items()} == {
        "rank": "466dcca411aad0ff6f9c0a747cce5625342130aefbca4ef4039bddf72eefe626",
        "grade": "de9069f15b1a61e80d1269b6ecb0915871d2733956417fc10ce19f3068eee5d6"}
    mapping = json.loads((REPO / producer.MAP).read_bytes())
    assert producer.entry_pins(REPO, mapping, ci176) == {
        "rank": {"entry_sha256": "0585d9c67bc1fb4114735a544ce9c1594d53207bc300df701c8796c66d81d376",
                 "source_manifest_sha256": "c3bd3bb02b44860f38eac1338e4734d4fb713be2879ce228f1c98cc222414840"},
        "grade": {"entry_sha256": "b9cba1fa3a40b693bdcbdb003688fcd4ed5659f2dd76df0efd12808fbc1b1fff",
                  "source_manifest_sha256": "d30123c162b83d38ac7e91376f18d521beab4ce000e47f968f45bd37528bd0bb"}}
    with pytest.raises(ValueError, match="w5_prior_successor_entry_pin$"):
        producer.entry_pins(REPO, mapping, v11)
