"""The PostgreSQL archive and the release wheel are verified directly against the envelope pins (CALLER6, c).

Fabricated only: a tiny ``docker save``-shaped tar (manifest, config, one layer carrying ``etc/passwd``), a fake
``docker image inspect`` answer, and a tiny wheel from the role-program origins fixture. No Docker, no network.
"""

from dataclasses import replace
from hashlib import sha256
import io
import json
from pathlib import Path
import tarfile
from types import SimpleNamespace
from typing import Any

import pytest

from common_lore_index_test_support.w5_heldout_role_program_origins import (
    DIST, WHEEL_MEMBERS, installed_members, record_hash, write_wheel,
)
from retrieval_supplement_primitives import canonical_bytes
import w5_heldout_native_owner as owner
import w5_heldout_release_identity as identity

ENVIRONMENT = ("PATH=/usr/local/bin:/usr/bin:/bin", "PGDATA=/var/lib/postgresql/data")


def sha(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _tar(members: dict[str, bytes]) -> bytes:
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, raw in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
    return stream.getvalue()


class Archive:
    """One fabricated PostgreSQL runtime archive, its plan and the matching image inspection."""

    def __init__(self, root: Path, *, uid: int = 999, environment=ENVIRONMENT, platform=("linux", "arm64")):
        layer = _tar({"etc/passwd": f"root:x:0:0::/root:/bin/sh\npostgres:x:{uid}:{uid}::/var/lib:/bin/sh\n".encode()})
        self.diff_ids = ["sha256:" + sha(layer)]
        config = json.dumps({"os": platform[0], "architecture": platform[1], "rootfs": {"diff_ids": self.diff_ids},
                             "config": {"Env": list(environment)}}).encode()
        self.image = "sha256:" + sha(config)
        raw = _tar({"manifest.json": json.dumps([{"Config": "config.json", "Layers": ["layer.tar"]}]).encode(),
                    "config.json": config, "layer.tar": layer})
        self.path = root / "postgres.tar"
        self.path.write_bytes(raw)
        self.path.chmod(0o600)
        self.pin = "sha256:" + sha(raw)
        self.plan = owner.HeldOutDatabasePlan(self.image, "rc010-w5-operational-fixture", ("fixture",), "0" * 64,
                                              ENVIRONMENT, 5432, 999, "sha256:" + "2" * 64, 1000, 1000)
        self.inspection: list[dict[str, Any]] = [{"Id": self.image, "Os": "linux", "Architecture": "arm64",
                                                  "RootFS": {"Layers": list(self.diff_ids)}}]

    def inspect(self, image: str) -> bytes:
        assert image == self.plan.image
        return json.dumps(self.inspection).encode()

    def verify(self, *, pin=None, plan=None, inspect=None):
        identity.verify_runtime_archive(self.path, pin or self.pin, plan or self.plan, inspect or self.inspect)


def test_the_pinned_archive_meets_its_plan_and_loaded_image(tmp_path):
    archive = Archive(tmp_path)
    archive.verify()
    archive.verify(pin=archive.pin.removeprefix("sha256:"))


@pytest.mark.parametrize(("case", "code"), [
    ("digest", "w5_heldout_release_archive_digest"),
    ("image", "w5_heldout_release_archive_config"),
    ("platform", "w5_heldout_release_archive_config"),
    ("uid", "w5_heldout_release_archive_process"),
    ("environment", "w5_heldout_release_archive_process"),
    ("loaded_id", "w5_heldout_release_archive_loaded"),
    ("loaded_layers", "w5_heldout_release_archive_loaded"),
    ("loaded_arch", "w5_heldout_release_archive_loaded"),
    ("inspect_failed", "w5_heldout_release_archive_loaded"),
])
def test_each_archive_mismatch_refuses(tmp_path, case, code):
    archive = Archive(tmp_path)
    options: dict[str, Any] = {}
    if case == "digest":
        options["pin"] = "sha256:" + "0" * 64
    elif case == "image":
        options["plan"] = replace(archive.plan, image="sha256:" + "1" * 64)
    elif case == "platform":
        archive = Archive(tmp_path, platform=("linux", "amd64"))
    elif case == "uid":
        options["plan"] = replace(archive.plan, postgres_uid=70)
    elif case == "environment":
        options["plan"] = replace(archive.plan, environment=("PATH=/bin",))
    elif case == "loaded_id":
        archive.inspection[0]["Id"] = "sha256:" + "3" * 64
    elif case == "loaded_layers":
        archive.inspection[0]["RootFS"]["Layers"] = ["sha256:" + "4" * 64]
    elif case == "loaded_arch":
        archive.inspection[0]["Architecture"] = "amd64"
    elif case == "inspect_failed":
        options["inspect"] = lambda image: b"not json"
    with pytest.raises(ValueError, match=code + "$"):
        archive.verify(**options)


@pytest.mark.parametrize("mode", [0o620, 0o602])
def test_a_writable_or_linked_release_file_refuses(tmp_path, mode):
    archive = Archive(tmp_path)
    archive.path.chmod(mode)
    with pytest.raises(ValueError, match="w5_heldout_release_archive_path$"):
        archive.verify()
    archive.path.chmod(0o600)
    link = tmp_path / "link.tar"
    link.symlink_to(archive.path)
    with pytest.raises(ValueError, match="w5_heldout_release_archive_path$"):
        identity.verify_runtime_archive(link, archive.pin, archive.plan, archive.inspect)


def test_the_bound_inspection_runs_one_bounded_docker_command():
    seen = []

    def run(argv, **kwargs):
        seen.append((argv, kwargs["timeout"]))
        return SimpleNamespace(returncode=0, stdout=b"[]")

    inspect = identity.bind_image_inspection(Path("/usr/bin/docker"), Path("/run/docker.sock"), run=run)
    assert inspect("sha256:" + "a" * 64) == b"[]"
    assert seen == [(("/usr/bin/docker", "--host", "unix:///run/docker.sock", "image", "inspect",
                      "sha256:" + "a" * 64), 35)]
    with pytest.raises(ValueError, match="w5_heldout_release_archive_loaded$"):
        inspect("postgres:latest")
    failing = identity.bind_image_inspection(Path("/usr/bin/docker"), Path("/run/docker.sock"),
                                             run=lambda argv, **kw: SimpleNamespace(returncode=1, stdout=b""))
    with pytest.raises(ValueError, match="w5_heldout_release_archive_loaded$"):
        failing("sha256:" + "a" * 64)


# Release wheel ---------------------------------------------------------------------------------------------

class Wheel:
    def __init__(self, root: Path, members=WHEEL_MEMBERS, *, record: bytes | None = None):
        self.path = root / f"{DIST}-py3-none-any.whl"
        self.record = write_wheel(self.path, members, record=record)
        self.pin = "sha256:" + sha(self.path.read_bytes())
        self.installed = installed_members(self.record, members) if record is None else {}

    def payload(self):
        return identity.read_release_wheel(self.path, self.pin)


def _manifest(members: dict[str, bytes]) -> bytes:
    return canonical_bytes({name: "sha256:" + sha(raw) for name, raw in members.items()})


def test_wheel_members_map_to_their_installed_paths(tmp_path):
    wheel = Wheel(tmp_path)
    payload = wheel.payload()
    assert {name: digest for name, (digest, _size) in payload.installed.items()} == {
        name: sha(raw) for name, raw in wheel.installed.items()}
    assert "installed/share/common-lore-index/fixture.sql" in payload.installed
    capsule = wheel.installed | {"entry/rank.py": b"ENTRY = 1\n"}
    assert identity.require_installed_members(_manifest(capsule), payload, capsule.__getitem__) == len(wheel.installed)


@pytest.mark.parametrize(("case", "code"), [
    ("pin", "w5_heldout_release_wheel_digest"),
    ("record_binding", "w5_heldout_release_wheel_record"),
    ("scheme", "w5_heldout_release_wheel_scheme"),
    ("top", "w5_heldout_release_wheel_member"),
])
def test_each_wheel_defect_refuses(tmp_path, case, code):
    if case == "pin":
        wheel = Wheel(tmp_path)
        with pytest.raises(ValueError, match=code + "$"):
            identity.read_release_wheel(wheel.path, "sha256:" + "0" * 64)
        return
    members = dict(WHEEL_MEMBERS)
    record = None
    if case == "record_binding":
        rows = [f"{name},{record_hash(b'other')},{len(raw)}" for name, raw in members.items()]
        record = ("\n".join([*rows, f"{DIST}.dist-info/RECORD,,"]) + "\n").encode()
    elif case == "scheme":
        members[f"{DIST}.data/scripts/cloe"] = b"#!/bin/sh\n"
    elif case == "top":
        members["other_package/__init__.py"] = b"X = 1\n"
    wheel = Wheel(tmp_path, members, record=record)
    with pytest.raises(ValueError, match=code + "$"):
        wheel.payload()


@pytest.mark.parametrize("case", ["drifted", "foreign"])
def test_an_installed_member_that_is_not_the_wheels_refuses(tmp_path, case):
    wheel = Wheel(tmp_path)
    capsule = dict(wheel.installed)
    if case == "drifted":
        capsule["installed/common_lore_index/__init__.py"] = b"FIXTURE_PACKAGE = 2\n"
    else:
        capsule["installed/common_lore_index/foreign.py"] = b"FOREIGN = 1\n"
    with pytest.raises(ValueError, match="w5_heldout_release_wheel_installed$"):
        identity.require_installed_members(_manifest(capsule), wheel.payload(), capsule.__getitem__)


def _installer_record(wheel: Wheel, *, sql_hash: str | None = None, drop: str | None = None) -> bytes:
    """A RECORD as an installer might rewrite it: data paths relative to site-packages and extra rows."""
    rows = []
    for name, raw in WHEEL_MEMBERS.items():
        path = name
        if name.startswith(f"{DIST}.data/data/"):
            path = "../../../" + name.split("/", 2)[2]
        if path == drop:
            continue
        digest = sql_hash if sql_hash is not None and path.endswith(".sql") else record_hash(raw)
        rows.append(f"{path},{digest},{len(raw)}")
    rows += [f"{DIST}.dist-info/INSTALLER,{record_hash(b'pip')},4", f"{DIST}.dist-info/RECORD,,",
             "common_lore_index/__pycache__/__init__.cpython-313.pyc,,"]
    return ("\n".join(rows) + "\n").encode()


def test_a_rewritten_installed_record_must_stay_row_consistent(tmp_path):
    wheel = Wheel(tmp_path)
    payload = wheel.payload()
    record = f"installed/{DIST}.dist-info/RECORD"
    capsule = dict(wheel.installed, **{record: _installer_record(wheel)})
    assert identity.require_installed_members(_manifest(capsule), payload, capsule.__getitem__) == 4
    for bad in (_installer_record(wheel, sql_hash=record_hash(b"other")),
                _installer_record(wheel, drop="common_lore_index/__init__.py"), b"not,a\n"):
        capsule = dict(wheel.installed, **{record: bad})
        with pytest.raises(ValueError, match="w5_heldout_release_wheel_installed_record$"):
            identity.require_installed_members(_manifest(capsule), payload, capsule.__getitem__)
