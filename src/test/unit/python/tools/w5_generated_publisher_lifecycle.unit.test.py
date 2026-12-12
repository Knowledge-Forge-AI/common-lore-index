"""Regression coverage for the generated publisher credential and owned cleanup."""

from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from retrieval_supplement_primitives import canonical_bytes


@pytest.mark.parametrize("qualification", (False, True))
def test_publisher_plan_precedes_credential_and_preserves_dry_route(
    tmp_path: Path, monkeypatch, qualification: bool,
) -> None:
    import os
    from hashlib import sha256

    import w5_generated_postgres_child as child
    import w5_generated_postgres_publication as publication
    from w5_generated_postgres_bootstrap import GeneratedCredentials
    from w5_generated_role_roots import allocate_generated_role_roots
    from w5_generated_study_inputs import stage_generated_study_inputs, stage_native_qualification_study_inputs
    from w5_owned_postgres_network import OwnedNetwork

    root = tmp_path.resolve()
    root.chmod(0o700)
    backings, captured = root / "backings", root / "captured"
    for path in (backings, captured):
        path.mkdir(mode=0o700)
    owner = {"guest_uid": os.getuid(), "guest_gid": os.getgid()}
    mounts = allocate_generated_role_roots(backings, **owner)
    stage_inputs = stage_native_qualification_study_inputs if qualification else stage_generated_study_inputs
    inputs, *_ = stage_inputs(mounts=mounts, captured=captured, **owner)
    fixture = SimpleNamespace(inputs=inputs, postgres_home=root / "postgres-publisher", mounts=mounts,
                              credentials=GeneratedCredentials("1" * 48, "2" * 48, "3" * 48))
    psql, catalog_identity = Path("/generated/psql"), "sha256:" + "a" * 64
    stage = child.stage_native_qualification_publisher if qualification else child.stage_generated_publisher
    launch = child.run_native_qualification_publisher_child if qualification else child.run_generated_publisher_child
    reject_other = child.run_generated_publisher_child if qualification else child.run_native_qualification_publisher_child
    original_write = child._write_passfile

    def write_after_plan(path, raw):
        assert (root / child.PLAN_NAME).is_file()
        original_write(path, raw)

    monkeypatch.setattr(child, "_write_passfile", write_after_plan)
    passfile, plan_pin = stage(root, fixture, psql=psql, catalog_identity=catalog_identity)
    plan = (root / child.PLAN_NAME).read_bytes()
    assert sha256(plan).hexdigest() == plan_pin
    for name in tuple(os.environ):
        if name.startswith("PG"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("PGPASSFILE", str(passfile))
    monkeypatch.setattr(OwnedNetwork, "matches_current", lambda *_: True)
    publish = Mock(return_value="generated publication")
    monkeypatch.setattr(publication, "_prepare_generated_publication", publish)
    monkeypatch.setattr(child, "publish_generated_postgres_result", lambda value, output: value)
    network = OwnedNetwork(10, 1, 2)
    with pytest.raises(ValueError, match="w5_pg_publisher_child_plan"):
        reject_other(root, plan_pin, network)
    assert launch(root, plan_pin, network) == "generated publication"
    assert publish.call_count == 1
    (root / child.REPORT_DIR).rmdir()
    passfile.unlink()
    with pytest.raises(ValueError, match="io:destination_exists"):
        stage(root, fixture, psql=psql, catalog_identity=catalog_identity)
    assert not passfile.exists()


@pytest.mark.parametrize("qualification", (False, True))
@pytest.mark.parametrize("failure", (None, "stage", "launch", "retire"))
def test_owned_publisher_cleanup_on_success_and_failure(tmp_path: Path, monkeypatch, qualification, failure) -> None:
    from contextlib import nullcontext
    from hashlib import sha256

    from common_lore_index_test_support.retrieval_w5_matched_fixture import make_synthetic_archives
    import w5_generated_owned_postgres_setup as setup
    import w5_native_qualification_publisher_bootstrap as bootstrap
    from w5_native_qualification_authority import native_qualification_commitment
    from w5_native_qualification_publisher_entry import main as entry

    capsule = tmp_path / "capsule"
    source = capsule / "source"
    (source / "tools").mkdir(parents=True)
    program = Path(bootstrap.__file__).read_bytes()
    member = Path(entry.__code__.co_filename).read_bytes()
    (capsule / "bootstrap.py").write_bytes(program)
    (source / bootstrap.ENTRY).write_bytes(member)
    inventory = canonical_bytes({bootstrap.ENTRY: sha256(member).hexdigest()})
    (capsule / "source-manifest.json").write_bytes(inventory)
    runtime = setup.PublisherRuntime(
        capsule, sha256(inventory).hexdigest(), sha256(program).hexdigest(),
        Path("/fixture/python"), Path("/fixture/nsenter"), Path("/fixture/psql"), setup.PORT, 999,
    )
    commitment = native_qualification_commitment() if qualification else make_synthetic_archives().write(tmp_path / "dry")
    fixture = SimpleNamespace(inputs=SimpleNamespace(commitment=commitment), credentials=object())
    owned = {"fixture": fixture, "root": tmp_path, "database": object(), "inspect": Mock()}
    catalog_identity = "sha256:" + "a" * 64
    events = []
    passfile = tmp_path / "publisher.pass"

    def stage(*args, **kwargs):
        assert (args[0], args[1]) == (tmp_path, fixture)
        events.append("stage")
        assert not passfile.exists()
        if failure == "stage":
            raise ValueError("test stage failure")
        passfile.write_bytes(b"test-only passfile")
        return passfile, "1" * 64

    def launch(**kwargs):
        assert kwargs["passfile"] == passfile and passfile.is_file()
        events.append("launch")
        if failure == "launch":
            raise ValueError("test launch failure")

    def retire(*args, **kwargs):
        assert passfile.exists() == (failure != "stage")
        events.append("retire")
        if failure == "retire":
            raise ValueError("test retire failure")

    def controls(*args, **kwargs):
        assert not passfile.exists()
        events.append("bind")
        return "controls"

    monkeypatch.setattr(setup, "bind_postgres_supervision",
                        Mock(return_value=(lambda: nullcontext(object()), lambda *_: True)))
    monkeypatch.setattr(setup, "verify_admin_route", Mock())
    monkeypatch.setattr(setup, "prepare_generated_postgres", Mock(return_value="study"))
    chosen = "stage_native_qualification_publisher" if qualification else "stage_generated_publisher"
    other = "stage_generated_publisher" if qualification else "stage_native_qualification_publisher"
    rejected = Mock(side_effect=AssertionError("wrong publisher stager"))
    monkeypatch.setattr(setup, chosen, stage)
    monkeypatch.setattr(setup, other, rejected)
    monkeypatch.setattr(setup, "run_generated_postgres_publisher", launch)
    monkeypatch.setattr(setup, "retire_generated_publisher", retire)
    monkeypatch.setattr(setup, "admit_generated_rank", lambda *_, **__: events.append("admit"))
    monkeypatch.setattr(setup, "bind_generated_publication_controls", controls)
    output = tmp_path / setup.REPORT_DIR
    output.mkdir()
    (output / "publisher-result.json").write_bytes(b"{}")
    owner = setup.prepare_owned_native_qualification_postgres if qualification else setup.prepare_owned_generated_postgres
    prepare = partial(owner, **owned, publisher=runtime, catalog_identity=catalog_identity)
    if failure:
        with pytest.raises(ValueError, match=f"test {failure} failure"):
            prepare()
        assert events == (["stage", "retire"] if failure == "stage" else ["stage", "launch", "retire"])
    else:
        route, files, admit = prepare()
        assert (route, files) == ("study", "controls")
        admit()
        assert events == ["stage", "launch", "retire", "bind", "admit"]
    rejected.assert_not_called()
    assert not passfile.exists()


def test_ephemeral_passfile_failure_removes_only_the_new_file(tmp_path: Path, monkeypatch) -> None:
    import os

    import w5_generated_postgres_child as child

    passfile = tmp_path / "publisher.pass"
    monkeypatch.setattr(os, "fsync", Mock(side_effect=OSError("test sync failure")))
    with pytest.raises(OSError, match="test sync failure"):
        child._write_passfile(passfile, b"generated credential")
    assert not passfile.exists()

    passfile.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        child._write_passfile(passfile, b"unauthorized rewrite")
    assert passfile.read_bytes() == b"existing"
