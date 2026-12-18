"""W5 recovery R5b3 and R9: ``prepare_run``, step 1 of the controller; every refusal before a container.

Spec sections 5.2, 5.4, 5.6 and 9 (the O4 gate). Generated records, ledgers, custody and model root only (fixtures in
``w5_preflight_diagnostic_plan_fixtures``). W5REC-R9 adds the pre-spend checks of
``w5_preflight_diagnostic_prespend``: the database arguments start the envelope's database image (O2 findings B1 and
m18), and the on-disk worker sources and model root equal the envelope pins (finding M6). Every refusal here leaves no
run root and makes no engine call, so no approval, publication or held-out index is spent.
"""

from dataclasses import replace
import functools
import hashlib
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import zipfile

import pytest

import run_w5_heldout_preflight_diagnostic as entry
from retrieval_supplement_primitives import canonical_bytes
from src.test.unit.python.tools.w5_preflight_diagnostic_plan_fixtures import (
    CAPSULES, COHORT, DATABASE_ARGS, DATABASE_IMAGE, GUEST_IMAGE, MANIFEST, PIN, REPO, REQUIREMENTS, SOURCES, WORKER_CLOSURE,
    Census, Host, Records, computed, fake_artifacts, model_root, refused, worker_sources,
)
from w5_preflight_diagnostic_capsule import ENTRIES, build_capsule, capsule_members
from w5_preflight_diagnostic_prespend import check_database_image, check_worker_sources


def test_prepare_run_binds_everything_before_any_container(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    host = Host(tmp_path)
    census = Census()
    prepared = host.prepare(census, monkeypatch)
    assert census.calls == 1 and prepared.authority.index == 1
    assert [path.name for path in host.runs.iterdir()] == [prepared.root.name]


def test_prepare_run_takes_the_next_index_and_refuses_a_replay(tmp_path: Path,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    host = Host(tmp_path, index=2)
    assert host.prepare(Census(), monkeypatch).authority.index == 2
    # The same approval again (a killed controller's or a replay): the run root exists, nothing else runs.
    refused("w5_diagnostic_run_root_exists", host.prepare, Census(), monkeypatch)


def test_prepare_run_refuses_an_approval_for_another_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    host = Host(tmp_path, records=Records(index=1), index=2)
    refused("w5_diagnostic_approval_index", host.prepare, Census(), monkeypatch)
    assert not any(host.runs.iterdir())


def test_prepare_run_refuses_stale_diagnostic_resources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for found in ((frozenset({"cloe-w5-diag-worker-query-" + "0" * 32}), frozenset()),
                  (frozenset(), frozenset({"cloe-w5-diag-response-query-" + "0" * 32}))):
        base = tmp_path / str(len(list(tmp_path.iterdir())))
        base.mkdir()
        host = Host(base)
        refused("w5_diagnostic_stale_resources", host.prepare, Census(*found), monkeypatch)
        assert not any(host.runs.iterdir())


@pytest.mark.parametrize(("change", "code"), [
    ({"publication_inputs_sha256": "0" * 64}, "w5_diagnostic_envelope_publication_inputs_sha256"),
    # R5b3 closeout F1: a capsule manifest off its pin refuses before any container, not inside the run.
    ({"capsules": CAPSULES | {"measurement": "0" * 64}}, "w5_diagnostic_envelope_capsules"),
])
def test_prepare_run_refuses_a_recomputed_value_off_the_envelope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                  change: dict[str, Any], code: str) -> None:
    host = Host(tmp_path)
    census = Census()
    refused(code, host.prepare, census, monkeypatch, values=computed(**change))
    assert census.calls == 0 and not any(host.runs.iterdir())


def test_prepare_run_refuses_a_worker_closure_off_its_pin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """R5b3 closeout F3: the worker closure is checked before the run root, so the approval is not used up."""
    host = Host(tmp_path)
    census = Census()
    value = json.loads(host.config)
    config = canonical_bytes(value | {"worker_source_closure": {"other.py": "sha256:" + "2" * 64}})
    refused("w5_diagnostic_worker_closure", host.prepare, census, monkeypatch, config=config)
    assert census.calls == 0 and not any(host.runs.iterdir())


def test_prepare_run_refuses_a_model_bootstrap_off_its_pin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    host = Host(tmp_path)
    census = Census()
    monkeypatch.setattr(entry, "MODEL_BOOTSTRAP", "tools/w5_preflight_diagnostic_plan.py")
    refused("w5_diagnostic_model_bootstrap", host.prepare, census, monkeypatch)
    assert census.calls == 0 and not any(host.runs.iterdir())


def test_the_recomputed_capsule_pins_are_the_stored_archives_of_this_checkout() -> None:
    """F1: ``recompute`` carries both capsule manifests; the archive is stored, so no zlib build can move the pin."""
    for kind in ENTRIES:
        archive, _manifest = build_capsule(kind, capsule_members(REPO, kind))
        with zipfile.ZipFile(io.BytesIO(archive)) as packed:
            assert {info.compress_type for info in packed.infolist()} == {zipfile.ZIP_STORED}


def test_the_host_configuration_is_closed(tmp_path: Path) -> None:
    host = Host(tmp_path)
    value = json.loads(host.config)
    for changed in (value | {"extra": 1}, value | {"cohort_sha256": COHORT},
                    value | {"custody": "relative/path"}, value | {"private_markers": []},
                    value | {"work_root": str(tmp_path)}):
        with pytest.raises(ValueError):
            entry.read_host_inputs(canonical_bytes(changed))


def test_main_refuses_before_any_engine_call_on_a_bad_configuration(tmp_path: Path) -> None:
    path = tmp_path / "host.json"
    path.write_bytes(b"{}")
    assert entry.main([str(path)], bind_engine=pytest.fail) == 2
    assert entry.main([], bind_engine=pytest.fail) == 2


def _untouched(host: Host, census: Census) -> None:
    """No census call, no run root: nothing after the pre-spend checks ran."""
    assert census.calls == 0 and not any(host.runs.iterdir())


def _config(host: Host, **changes: Any) -> bytes:
    return canonical_bytes(json.loads(host.config) | changes)


@pytest.mark.parametrize(("args", "code"), [
    # The pinned digest is over DATABASE_ARGS; any other argv is off its pin.
    ((*DATABASE_ARGS[:-1], "exec other"), "w5_diagnostic_database_args"),
    (DATABASE_ARGS[:4], "w5_diagnostic_database_args"),
])
def test_prepare_run_refuses_database_arguments_off_their_pin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                               args: tuple[str, ...], code: str) -> None:
    host, census = Host(tmp_path), Census()
    value = json.loads(host.config)
    config = _config(host, database={"args": list(args), "environment": value["database"]["environment"]})
    refused(code, host.prepare, census, monkeypatch, config=config)
    _untouched(host, census)


def test_the_database_arguments_must_start_the_database_image_not_the_guest_image() -> None:
    """O2 finding B1: the pinned argv names the database image at ``args[-3]``; the guest image is never there."""
    authority = Records().bind()
    check_database_image(authority, DATABASE_ARGS)
    for args in ((*DATABASE_ARGS[:6], GUEST_IMAGE, *DATABASE_ARGS[7:]),
                 (*DATABASE_ARGS[:2], "--label", GUEST_IMAGE, *DATABASE_ARGS[2:])):
        runtime = replace(authority.runtime, database_args_sha256=hashlib.sha256(
            canonical_bytes(list(args))).hexdigest())
        refused("w5_diagnostic_database_image", check_database_image, replace(authority, runtime=runtime), args)
    assert DATABASE_ARGS[-3] == DATABASE_IMAGE


def _tamper(kind: str):
    def change(host: Host) -> None:
        root = host.model
        if kind == "file":
            (root / "source" / "retrieval_evaluation_attempts.py").write_bytes(b"# tampered\n")
        elif kind == "extra":
            (root / "source" / "extra_module.py").write_bytes(b"# extra\n")
        elif kind == "manifest":
            (root / "worker-source-manifest.json").write_bytes(MANIFEST + b" ")
        elif kind == "missing":
            (root / "worker-source-manifest.json").unlink()
        elif kind == "source":
            for path in (root / "source").iterdir():
                path.unlink()
            (root / "source").rmdir()
    return change


@pytest.mark.parametrize("kind", ["file", "extra", "manifest", "missing", "source"])
def test_prepare_run_refuses_worker_sources_off_the_envelope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                              kind: str) -> None:
    """O2 finding M6: a tampered, extra or missing source file, or a manifest off its pin, refuses before the spend."""
    host, census = Host(tmp_path), Census()
    _tamper(kind)(host)
    refused("w5_diagnostic_worker_sources", host.prepare, census, monkeypatch)
    _untouched(host, census)


def test_prepare_run_refuses_a_closure_entry_the_manifest_does_not_carry(tmp_path: Path,
                                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """The closure's own pin still holds, but its file is not a manifest member with that digest."""
    host, census = Host(tmp_path), Census()
    closure = WORKER_CLOSURE | {"retrieval_semantic_generator_inputs.py": "sha256:" + "2" * 64}
    pins = PIN | {"worker_closure": entry.closure_identity("worker", closure)}
    authority = replace(Records().bind(), pins=pins)
    refused("w5_diagnostic_worker_sources", worker_sources, authority, model_root=host.model, closure=closure)


@pytest.mark.parametrize(("profile", "requirements"), [
    (SimpleNamespace(source_identity_sha256="sha256:" + "0" * 64), REQUIREMENTS),
    (SimpleNamespace(source_identity_sha256=PIN["model"]), "other requirements\n"),
    (SimpleNamespace(), REQUIREMENTS),
])
def test_prepare_run_refuses_a_model_root_off_its_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                          profile: SimpleNamespace, requirements: str) -> None:
    host, census = Host(tmp_path), Census()
    sources = functools.partial(check_worker_sources, verify_artifacts=lambda _root: profile,
                                requirements=lambda _profile: requirements)
    refused("w5_diagnostic_model_root", host.prepare, census, monkeypatch, sources=sources)
    _untouched(host, census)


def test_prepare_run_refuses_artifacts_the_verifier_refuses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    host, census = Host(tmp_path), Census()
    (host.model / "artifacts").rmdir()
    refused("w5_diagnostic_model_root", host.prepare, census, monkeypatch)
    _untouched(host, census)


def test_the_real_artifact_verifier_refuses_a_generated_directory(tmp_path: Path) -> None:
    """The default seam is the frozen verifier: a generated artifacts directory is not the production profile."""
    root = model_root(tmp_path.resolve())
    refused("w5_diagnostic_model_root", check_worker_sources, Records().bind(), model_root=root,
            closure=WORKER_CLOSURE)


def test_the_generated_model_root_matches_the_pins() -> None:
    assert set(SOURCES) >= set(WORKER_CLOSURE) and fake_artifacts(REPO).source_identity_sha256 == PIN["model"]
