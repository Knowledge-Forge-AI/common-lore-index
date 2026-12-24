"""W5 recovery R5b3 and R9: ``prepare_run``, step 1 of the controller; every refusal before a container.

Spec sections 5.2, 5.4, 5.6 and 9 (the O4 gate). Generated records, ledgers, custody and model root only (fixtures in
``w5_preflight_diagnostic_plan_fixtures``). W5REC-R9 adds the pre-spend checks of
``w5_preflight_diagnostic_prespend``: the database arguments start the envelope's database image (O2 findings B1 and
m18), and the on-disk worker sources and model root equal the envelope pins (finding M6). Every refusal here leaves no
run root and makes no engine call, so no approval, publication or held-out index is spent. W5REC-R12 adds
``bind_host.publish``'s handoff of the publication members to the guest (spec 8.3 finding, Appendix K.7).
"""

from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import replace
import functools
import hashlib
import io
import json
import os
from pathlib import Path
import stat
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
import w5_generated_publication_ownership as ownership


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
    found: tuple[frozenset[str], frozenset[str]]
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
    host = Host(tmp_path)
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


# W5REC-R12: ``bind_host.publish`` on fakes for the database, its supervision and the publisher child. The real
# ``guest_root``, guest member publisher and publication handoff run. Under euid 0 the guest is the envelope's
# 1000:1000, so the handoff really changes each member's owner, as on the native host. Otherwise the guest is the
# test's own uid and gid, and the handoff can only change the members' modes.
_MEMBERS = {"sqlite-local/state/graph.sqlite": b"sqlite", "sqlite-attempts/attempt/portable-result.json": b"{}",
            "postgres-attempts/attempt/portable-result.json": b"{}"}
_DATABASE = "d" * 64


def _guest() -> tuple[int, int]:
    return (1000, 1000) if os.geteuid() == 0 else (os.getuid(), os.getgid())


def _owners(root: Path) -> set[tuple[int, int, int]]:
    infos = [path.lstat() for path in root.rglob("*")]
    return {(info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) for info in infos}


class _Publish:
    """One diagnostic ``publish`` whose publisher child writes the three members the way euid 0 leaves them."""

    def __init__(self, base: Path, monkeypatch: pytest.MonkeyPatch, *, stray: bool = False) -> None:
        host = Host(base)
        prepared = host.prepare(Census(), monkeypatch)
        self.guest = _guest()
        runtime = replace(prepared.authority.runtime, guest_uid=self.guest[0], guest_gid=self.guest[1])
        self.prepared = replace(prepared, authority=replace(prepared.authority, runtime=runtime))
        self.inputs = entry.read_host_inputs(host.config)
        self.events: list[str] = []
        self.handoffs: list[tuple[Path, dict[str, int]]] = []
        self.retired: set[tuple[int, int, int]] = set()
        self.stray = stray
        record = self.events.append
        monkeypatch.setattr(entry, "run_owned_database",
                            lambda **kwargs: kwargs["run_rehearsal"](SimpleNamespace(identifier=_DATABASE)))
        monkeypatch.setattr(entry, "verify_admin_route", lambda *args: None)
        monkeypatch.setattr(entry, "prepare_generated_postgres", lambda *args, **kwargs: "route")
        monkeypatch.setattr(entry, "publication_inputs_record", lambda *args: None)
        monkeypatch.setattr(entry, "read_publication_program", lambda repo: ())
        monkeypatch.setattr(entry, "check_published_files", lambda *args: record("check"))
        monkeypatch.setattr(entry, "retire_generated_publisher", lambda *args, **kwargs: self.retire())
        monkeypatch.setattr(entry, "grant_measurement_login", lambda *args, **kwargs: record("grant"))
        monkeypatch.setattr(entry, "read_member", lambda *args, **kwargs: b"template")
        monkeypatch.setattr(entry, "prepare_measurement_configuration", lambda *args, **kwargs: (
            record("config"), SimpleNamespace(authority=SimpleNamespace(configuration_sha256="a" * 64)))[1])
        # ``raising=False``: at H3 the entry has no such name, so the spy is never called and the test fails.
        monkeypatch.setattr(entry, "give_generated_publications_to_guest", self.handoff, raising=False)

    def handoff(self, root: Path, **guest: int) -> int:
        self.events.append("handoff")
        self.handoffs.append((root, guest))
        return ownership.give_generated_publications_to_guest(root, **guest)

    def retire(self) -> None:
        self.events.append("retire")
        self.retired = _owners(self.prepared.root / "publication" / "publications")

    def publisher(self, **_kwargs: Any):
        def publish_catalog(*, mounts, **_ignored: Any):
            self.events.append("publisher")
            publications = mounts["rank"]["/publications"]
            for name, raw in _MEMBERS.items():
                path = publications / name
                for parent in reversed(path.relative_to(publications).parents[:-1]):
                    (publications / parent).mkdir(mode=0o755, exist_ok=True)
                    (publications / parent).chmod(0o755)
                path.write_bytes(raw)
                path.chmod(0o644)
            if self.stray:
                (publications / "stray").mkdir()
            files = SimpleNamespace(recipe=b"recipe", sqlite_config=b"sqlite", profile=b"policy",
                                    sqlite_route_sha256="5" * 64)
            return SimpleNamespace(files=files)
        return publish_catalog

    def run(self):
        engine: dict[str, Callable[..., Any]] = {"ids": lambda: (), "inspect": lambda identifier: {}}
        connection = SimpleNamespace()

        def supervise(**_kwargs: Any):
            return (lambda: nullcontext(connection)), (lambda *args: None)

        host = entry.bind_host(self.prepared, self.inputs, engine=engine, repo=REPO, supervise=supervise,
                               bind_publisher=self.publisher)
        published = []

        def body(database: str) -> bytes:
            published.append(host.publish(database, self.prepared.root))
            return b"done"

        host.own_database(body)
        return published[0]


def test_publish_hands_the_publications_to_the_guest_before_retiring_the_publisher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """NATIVE10-C on H3: P-requests (uid 1000, cap-drop ALL) could not read the members the publisher wrote as euid 0,
    so it ended ``measurement_guest_requests``. The members now belong to the guest before the publisher is retired."""
    run = _Publish(tmp_path, monkeypatch)
    publication = run.run()
    root = run.prepared.root / "publication" / "publications"
    assert run.events == ["publisher", "check", "handoff", "retire", "grant", "config"]
    assert run.handoffs == [(root, {"guest_uid": run.guest[0], "guest_gid": run.guest[1]})]
    assert publication.publications == root
    uid, gid = run.guest
    expected = {(uid, gid, 0o700), (uid, gid, 0o600)}
    assert run.retired == expected and _owners(root) == expected
    assert {path.name for path in root.iterdir()} == {"sqlite-local", "sqlite-attempts", "postgres-attempts"}


def test_publish_refuses_a_stray_publication_member_before_retirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The handoff validates the whole tree first: a fourth member refuses the publication and nothing is retired."""
    run = _Publish(tmp_path, monkeypatch, stray=True)
    refused("w5_generated_publication_guest_root", run.run)
    assert run.events == ["publisher", "check", "handoff"]
    root = run.prepared.root / "publication" / "publications"
    assert (root / "sqlite-local").lstat().st_mode & 0o777 == 0o755
