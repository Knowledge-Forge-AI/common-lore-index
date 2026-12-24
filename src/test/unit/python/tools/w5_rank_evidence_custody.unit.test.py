"""Prove the R3a rank-evidence copy before teardown and the host's read-back of only the copies after it.

ADR 0244, W5 recovery spec section 3.3. Generated data only: a synthetic attempt root, rank authority and terminal.
"""

import json
import os
from pathlib import Path
import shutil
import stat

import pytest

from retrieval_supplement_primitives import canonical_bytes
from src.test.unit.python.tools.w5_rank_evidence_fixtures import (
    PLAN, TERMINAL_V1, TERMINAL_V2, identity, private, rank_world, terminal_bytes, write_private,
)
import w5_rank_evidence_custody as custody
from w5_rank_evidence_custody import (
    JOURNAL, LOCK, MANIFEST, MANIFEST_SCHEMA, TERMINAL, bind_evidence_root, describe_rank_evidence, parse_manifest,
    read_rank_evidence, require_persisted_journal,
)

OTHER = "b" * 64


def _read(root: Path):
    return read_rank_evidence(root, expected_identity=identity(root))


def _modes(root: Path) -> dict[str, int]:
    return {path.relative_to(root).as_posix(): stat.S_IMODE(path.lstat().st_mode) for path in root.rglob("*")}


@pytest.mark.parametrize("terminal", (TERMINAL_V1, TERMINAL_V2))
def test_the_copies_are_exact_private_and_survive_teardown(tmp_path: Path, terminal: str) -> None:
    world = rank_world(tmp_path / "w", events=3, terminal=terminal)
    evidence = world.persist()
    sources = {JOURNAL: world.attempt / JOURNAL, LOCK: world.attempt / LOCK} | {
        f"ranking/events/{index:05d}.json": world.attempt / f"ranking/events/{index:05d}.json" for index in range(3)}
    # Ruling H1 (W5REC-R6b): the terminal's bytes are the last member, under the manifest's terminal digest.
    sources[TERMINAL] = world.authority / f"terminal-{PLAN}.json"
    assert [path for path, _ in evidence.members] == sorted(sources) and evidence.members[-1][0] == TERMINAL
    for path, source in sources.items():
        assert (world.evidence / path).read_bytes() == source.read_bytes()
    assert _modes(world.evidence) == {MANIFEST: 0o600, "ranking": 0o700, "ranking/events": 0o700} | dict.fromkeys(
        sources, 0o600)
    manifest = json.loads((world.evidence / MANIFEST).read_bytes())
    assert manifest["schema"] == MANIFEST_SCHEMA and manifest["plan_sha256"] == PLAN
    assert manifest["journal_sha256"] == world.journal_sha256 == evidence.journal_sha256
    terminal_raw = (world.authority / f"terminal-{PLAN}.json").read_bytes()
    assert evidence.terminal_sha256 == custody.sha256(terminal_raw).hexdigest() == dict(evidence.members)[TERMINAL]
    # Teardown removes every source; the host re-reads only the copies.
    shutil.rmtree(world.attempt)
    shutil.rmtree(world.authority)
    assert _read(world.evidence) == evidence
    assert require_persisted_journal(world.evidence, expected_identity=identity(world.evidence),
                                     plan_sha256=PLAN) == evidence
    assert describe_rank_evidence(world.evidence, expected_identity=identity(world.evidence)) == (
        "w5_rank_evidence:" + evidence.manifest_sha256)


def test_no_journal_is_recorded_with_only_the_terminal_member(tmp_path: Path) -> None:
    world = rank_world(tmp_path / "w", journal=False)
    evidence = world.persist()
    assert (evidence.journal_sha256, evidence.members) == (None, ((TERMINAL, evidence.terminal_sha256),))
    # A terminal-only manifest has no ranking/ directory (ruling H1).
    assert sorted(os.listdir(world.evidence)) == [MANIFEST, TERMINAL] and _read(world.evidence) == evidence
    with pytest.raises(ValueError, match="w5_rank_evidence_journal_required"):
        require_persisted_journal(world.evidence, expected_identity=identity(world.evidence), plan_sha256=PLAN)


def test_a_missing_terminal_still_copies_the_journal(tmp_path: Path) -> None:
    world = rank_world(tmp_path / "w", terminal=None)
    evidence = world.persist()
    assert evidence.terminal_sha256 is None and evidence.journal_sha256 == world.journal_sha256
    assert _read(world.evidence) == evidence
    with pytest.raises(ValueError, match="w5_rank_evidence_journal_required"):
        require_persisted_journal(world.evidence, expected_identity=identity(world.evidence), plan_sha256=PLAN)


def test_a_missing_terminal_and_journal_writes_only_the_manifest(tmp_path: Path) -> None:
    world = rank_world(tmp_path / "w", journal=False, terminal=None)
    evidence = world.persist()
    assert (evidence.terminal_sha256, evidence.journal_sha256, evidence.members) == (None, None, ())


def test_the_approved_plan_is_required(tmp_path: Path) -> None:
    world = rank_world(tmp_path / "w")
    world.persist()
    with pytest.raises(ValueError, match="w5_rank_evidence_journal_required"):
        require_persisted_journal(world.evidence, expected_identity=identity(world.evidence), plan_sha256=OTHER)


def _replace(path: Path, raw: bytes) -> None:
    path.unlink()
    write_private(path, raw)


def _displace(path: Path) -> None:
    """Replace a directory with a new one whose identity really differs.

    Deleting and recreating lets Linux reuse the freed inode, so the "replacement" keeps the pinned (st_dev,
    st_ino). Renaming the original aside keeps its inode allocated while the replacement is created.
    """
    before = identity(path)
    path.rename(path.with_name(path.name + "-displaced"))
    private(path)
    assert identity(path) != before


def _fault(world, fault: str) -> None:
    terminal = world.authority / f"terminal-{PLAN}.json"
    events = world.attempt / "ranking/events"
    if fault == "journal-digest":
        _replace(world.attempt / JOURNAL, b'{"generated":"other journal"}')
    elif fault == "journal-unbound":
        _replace(terminal, terminal_bytes(PLAN, None))
    elif fault == "journal-missing":
        (world.attempt / JOURNAL).unlink()
    elif fault == "terminal-noncanonical":
        _replace(terminal, terminal.read_bytes() + b"\n")
    elif fault == "terminal-plan":
        _replace(terminal, terminal_bytes(OTHER, world.journal_sha256))
    elif fault == "terminal-schema":
        _replace(terminal, terminal_bytes(PLAN, world.journal_sha256, schema="cloe-w5-matched-ranking-terminal-v9"))
    elif fault == "event-name":
        write_private(events / "extra.json", b"{}")
    elif fault == "event-gap":
        (events / "00000.json").unlink()
    elif fault == "event-lock":
        (events / ".lock").unlink()
    elif fault == "attempt-teardown":
        shutil.rmtree(world.attempt)
    elif fault == "authority-replaced":
        _displace(world.authority)
    elif fault == "evidence-replaced":
        _displace(world.evidence)


@pytest.mark.parametrize(("fault", "code"), (
    ("journal-digest", "w5_rank_evidence_journal_digest"),
    ("journal-unbound", "w5_rank_evidence_journal_unbound"),
    ("journal-missing", "w5_rank_evidence_journal_unbound"),
    ("terminal-noncanonical", "w5_rank_evidence_terminal"),
    ("terminal-plan", "w5_rank_evidence_terminal"),
    ("terminal-schema", "w5_rank_evidence_terminal"),
    ("event-name", "w5_rank_evidence_events"),
    ("event-gap", "w5_rank_evidence_events"),
    ("event-lock", "w5_rank_evidence_events"),
    ("attempt-teardown", "w5_rank_evidence_attempt"),
    ("authority-replaced", "w5_rank_evidence_authority"),
    ("evidence-replaced", "w5_rank_evidence_root"),
))
def test_the_copy_refuses_before_writing_anything(tmp_path: Path, fault: str, code: str) -> None:
    world = rank_world(tmp_path / "w")
    identities = identity(world.attempt), identity(world.authority), identity(world.evidence)
    _fault(world, fault)
    if fault.endswith("-replaced"):
        assert (identity(world.authority), identity(world.evidence)) != identities[1:]
    with pytest.raises(ValueError, match=code):
        custody.copy_rank_evidence(
            evidence_root=world.evidence, evidence_identity=identities[2], attempt=world.attempt,
            attempt_identity=identities[0], authority=world.authority, authority_identity=identities[1],
            plan_sha256=PLAN)
    assert not os.listdir(world.evidence)


def test_the_copy_refuses_a_used_root_and_a_malformed_plan(tmp_path: Path) -> None:
    world = rank_world(tmp_path / "w")
    world.persist()
    with pytest.raises(ValueError, match="w5_rank_evidence_root_not_empty"):
        world.persist()
    fresh = rank_world(tmp_path / "x", plan="A" * 64)
    with pytest.raises(ValueError, match="w5_rank_evidence_plan"):
        fresh.persist()


def test_a_root_run_copy_hands_every_member_to_the_evidence_root_owner(tmp_path: Path, monkeypatch) -> None:
    world = rank_world(tmp_path / "w")
    owner = world.evidence.stat().st_uid, world.evidence.stat().st_gid
    chowned: list[tuple[int, int]] = []
    monkeypatch.setattr(custody.os, "geteuid", lambda: 0)
    monkeypatch.setattr(custody.os, "fchown", lambda fd, uid, gid: chowned.append((uid, gid)))
    evidence = world.persist()
    assert chowned == [owner] * (2 + len(evidence.members) + 1)


def _tamper(world, fault: str) -> None:
    root = world.evidence
    if fault == "extra-file":
        write_private(root / "ranking/extra.json", b"{}")
    elif fault == "extra-directory":
        private(root / "ranking/extra")
    elif fault == "symlink":
        os.symlink(world.attempt / JOURNAL, root / "ranking/link.json")
    elif fault == "file-mode":
        (root / JOURNAL).chmod(0o644)
    elif fault == "directory-mode":
        (root / "ranking/events").chmod(0o755)
    elif fault == "hardlink":
        os.link(root / JOURNAL, world.attempt / "linked.json")
    elif fault == "member-bytes":
        _replace(root / JOURNAL, b'{"generated":"tampered"}')
    elif fault == "missing-member":
        (root / LOCK).unlink()
    elif fault == "manifest":
        manifest = json.loads((root / MANIFEST).read_bytes())
        _replace(root / MANIFEST, canonical_bytes(manifest | {"journal_sha256": "c" * 64}))
    elif fault == "manifest-missing":
        (root / MANIFEST).unlink()
    elif fault == "root-mode":
        root.chmod(0o750)


@pytest.mark.parametrize(("fault", "code"), (
    ("extra-file", "w5_rank_evidence_census"),
    ("extra-directory", "w5_rank_evidence_census"),
    ("symlink", "w5_rank_evidence_member_type"),
    ("file-mode", "w5_rank_evidence_member_mode"),
    ("directory-mode", "w5_rank_evidence_member_mode"),
    ("hardlink", "w5_rank_evidence_member_mode"),
    ("member-bytes", "io:member_digest_mismatch"),
    ("missing-member", "w5_rank_evidence_census"),
    ("manifest", "w5_rank_evidence_manifest"),
    ("manifest-missing", "w5_rank_evidence_census"),
    ("root-mode", "w5_rank_evidence_root_owner"),
))
def test_the_read_back_refuses_anything_but_the_exact_copies(tmp_path: Path, fault: str, code: str) -> None:
    world = rank_world(tmp_path / "w")
    world.persist()
    pinned = identity(world.evidence)
    _tamper(world, fault)
    with pytest.raises(ValueError, match=code):
        read_rank_evidence(world.evidence, expected_identity=pinned)
    assert describe_rank_evidence(world.evidence, expected_identity=pinned).startswith("w5_rank_evidence_unverified:")


def test_the_read_back_refuses_another_owner_or_identity(tmp_path: Path, monkeypatch) -> None:
    world = rank_world(tmp_path / "w")
    world.persist()
    with pytest.raises(ValueError, match="w5_rank_evidence_root_owner"):
        read_rank_evidence(world.evidence, expected_identity=identity(world.attempt))
    with pytest.raises(ValueError, match="w5_rank_evidence_root"):
        read_rank_evidence(Path("relative"), expected_identity=identity(world.evidence))
    monkeypatch.setattr(custody.os, "geteuid", lambda: os.getuid() + 1)
    with pytest.raises(ValueError, match="w5_rank_evidence_root_owner"):
        _read(world.evidence)


def test_an_empty_root_reads_as_none(tmp_path: Path) -> None:
    root = private(tmp_path.resolve() / "evidence")
    assert _read(root) is None
    assert describe_rank_evidence(root, expected_identity=identity(root)) == "w5_rank_evidence:empty"


def test_the_manifest_parser_refuses_an_inconsistent_member_list() -> None:
    journal = "d" * 64
    lock = {"path": "ranking/events/.lock", "sha256": "e" * 64}
    event = {"path": "ranking/events/00000.json", "sha256": "f" * 64}
    row = {"path": JOURNAL, "sha256": journal}
    good: dict[str, object] = {"schema": MANIFEST_SCHEMA, "plan_sha256": PLAN, "terminal_sha256": None,
                               "journal_sha256": journal, "members": [lock, event, row]}
    assert parse_manifest(canonical_bytes(good)).journal_sha256 == journal
    for bad in (good | {"members": [lock, row]}, good | {"journal_sha256": None},
                good | {"members": [lock, event | {"path": "ranking/events/00001.json"}, row]},
                good | {"members": [lock, event, row, {"path": "ranking/other.json", "sha256": "f" * 64}]},
                good | {"members": [event, lock, row]}, good | {"journal_sha256": "c" * 64},
                good | {"schema": "cloe-w5-rank-evidence-manifest-v0"}, good | {"extra": True}):
        with pytest.raises(ValueError, match="w5_rank_evidence_manifest"):
            parse_manifest(canonical_bytes(bad))
    with pytest.raises(ValueError, match="w5_rank_evidence_manifest"):
        parse_manifest(canonical_bytes(good) + b"\n")


def test_binding_requires_a_fresh_private_root_apart_from_every_avoided_root(tmp_path: Path) -> None:
    base = tmp_path.resolve()
    root, other = private(base / "evidence"), private(base / "attempt")
    assert bind_evidence_root(root, avoid=(other,)) == identity(root)
    nested = private(other / "nested")
    for path, avoid, code in (
        (Path("evidence"), (), "w5_rank_evidence_root$"),
        (base / "missing", (), "w5_rank_evidence_root$"),
        (root, (root,), "w5_rank_evidence_root_overlap"),
        (nested, (other,), "w5_rank_evidence_root_overlap"),
        (root, (base / "missing",), "w5_rank_evidence_root_overlap"),
    ):
        with pytest.raises(ValueError, match=code):
            bind_evidence_root(path, avoid=avoid)
    root.chmod(0o755)
    with pytest.raises(ValueError, match="w5_rank_evidence_root$"):
        bind_evidence_root(root, avoid=())
    root.chmod(0o700)
    write_private(root / "litter", b"")
    with pytest.raises(ValueError, match="w5_rank_evidence_root_not_empty"):
        bind_evidence_root(root, avoid=())
    link = base / "link"
    link.symlink_to(other)
    with pytest.raises(ValueError, match="w5_rank_evidence_root$"):
        bind_evidence_root(link, avoid=())
