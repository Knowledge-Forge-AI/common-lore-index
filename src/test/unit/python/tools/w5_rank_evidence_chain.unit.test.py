"""W5 recovery R3b, prompter ruling (a): a journal-less partial event chain IS copied (spec section 3.3, Appendix F).

When the rank guest stops before it writes the journal, the supervisor still copies every existing event-chain
member (``.lock`` and the contiguous ``NNNNN.json`` chain) and the manifest records the journal as absent. Such a
copy never satisfies the complete path (``require_persisted_journal``) and, through the witness, never a floor.
A chain that ``MatchedJournal`` could not have written still refuses the copy, leaving the root empty. Since
W5REC-R6b (ruling H1) a copied terminal is the last member, ``terminal.json``, beside ``ranking/``.
"""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from retrieval_supplement_primitives import canonical_bytes
from src.test.unit.python.tools.w5_rank_evidence_fixtures import (
    PLAN, TERMINAL_V2, identity, private, rank_world, terminal_bytes, write_event_chain, write_private,
)
import w5_native_sequential_supervisor as supervisor
from w5_rank_evidence_custody import (
    EVENTS, JOURNAL, LOCK, MANIFEST, MANIFEST_SCHEMA, TERMINAL, describe_rank_evidence, parse_manifest, read_rank_evidence,
    require_persisted_journal,
)


def _chain_world(tmp_path: Path, events: int, *, terminal: bool = True):
    world = rank_world(tmp_path / "w", journal=False, terminal=None)
    if events >= 0:
        write_event_chain(private(world.attempt / "ranking"), events)
    if terminal:
        write_private(world.authority / f"terminal-{PLAN}.json", terminal_bytes(PLAN, None))
    return world


@pytest.mark.parametrize("events", (0, 1, 2, 5))
@pytest.mark.parametrize("terminal", (True, False), ids=("v2-terminal", "no-terminal"))
def test_a_journal_less_chain_is_copied_with_the_journal_recorded_absent(tmp_path: Path, events: int,
                                                                         terminal: bool) -> None:
    world = _chain_world(tmp_path, events, terminal=terminal)
    evidence = world.persist()
    chain = [f"{EVENTS}/{index:05d}.json" for index in range(events)]
    copied = [TERMINAL] if terminal else []
    assert evidence.journal_sha256 is None and [path for path, _ in evidence.members] == [LOCK, *chain, *copied]
    assert (evidence.terminal_sha256 is None) is (not terminal)
    for path, _digest in evidence.members:
        source = world.authority / f"terminal-{PLAN}.json" if path == TERMINAL else world.attempt / path
        assert (world.evidence / path).read_bytes() == source.read_bytes()
    reread = read_rank_evidence(world.evidence, expected_identity=identity(world.evidence))
    assert reread == evidence and sorted(os.listdir(world.evidence)) == [MANIFEST, "ranking", *copied]
    assert sorted(os.listdir(world.evidence / "ranking")) == ["events"]
    assert describe_rank_evidence(world.evidence, expected_identity=identity(world.evidence)) == (
        "w5_rank_evidence:" + evidence.manifest_sha256)
    with pytest.raises(ValueError, match="w5_rank_evidence_journal_required"):
        require_persisted_journal(world.evidence, expected_identity=identity(world.evidence), plan_sha256=PLAN)


@pytest.mark.parametrize("layout", ("no-ranking", "empty-ranking", "empty-events"))
def test_no_chain_means_no_member(tmp_path: Path, layout: str) -> None:
    world = _chain_world(tmp_path, -1)
    if layout != "no-ranking":
        ranking = private(world.attempt / "ranking")
        if layout == "empty-events":
            private(ranking / "events")
    evidence = world.persist()
    assert evidence.members == ((TERMINAL, evidence.terminal_sha256),) and evidence.journal_sha256 is None
    assert sorted(os.listdir(world.evidence)) == [MANIFEST, TERMINAL]
    assert read_rank_evidence(world.evidence, expected_identity=identity(world.evidence)) == evidence


def _rows_without_lock(events: Path) -> None:
    os.unlink(events / ".lock")


def _unknown(events: Path) -> None:
    write_private(events / "notes.txt", b"x")


def _gap(events: Path) -> None:
    os.unlink(events / "00001.json")


def _symlink(events: Path) -> None:
    target = events.parent / "elsewhere"
    events.rename(target)
    events.symlink_to(target)


@pytest.mark.parametrize("forge", (_rows_without_lock, _unknown, _gap, _symlink),
                         ids=("rows-without-lock", "unknown-member", "gap", "symlinked-events"))
def test_a_chain_matched_journal_could_not_write_refuses_the_copy(tmp_path: Path, forge) -> None:
    world = _chain_world(tmp_path, 3)
    forge(world.attempt / "ranking/events")
    with pytest.raises(ValueError, match="w5_rank_evidence_events"):
        world.persist()
    assert not os.listdir(world.evidence)


def test_a_terminal_naming_an_absent_journal_still_refuses(tmp_path: Path) -> None:
    world = rank_world(tmp_path / "w", journal=False, terminal=None)
    write_event_chain(private(world.attempt / "ranking"), 2)
    write_private(world.authority / f"terminal-{PLAN}.json", terminal_bytes(PLAN, "c" * 64))
    with pytest.raises(ValueError, match="w5_rank_evidence_journal_unbound"):
        world.persist()
    assert not os.listdir(world.evidence)


def _manifest(members: list[str], journal: str | None = None) -> bytes:
    return canonical_bytes({"schema": MANIFEST_SCHEMA, "plan_sha256": PLAN, "terminal_sha256": None,
                            "journal_sha256": journal, "members": [{"path": path, "sha256": "d" * 64}
                                                                   for path in members]})


@pytest.mark.parametrize("members", ([], [LOCK], [LOCK, f"{EVENTS}/00000.json", f"{EVENTS}/00001.json"]))
def test_the_parser_accepts_a_chain_only_manifest(members: list[str]) -> None:
    assert [path for path, _ in parse_manifest(_manifest(members)).members] == members


@pytest.mark.parametrize("members", (
    [JOURNAL, LOCK, f"{EVENTS}/00000.json"],
    [f"{EVENTS}/00000.json"],
    [LOCK, f"{EVENTS}/00001.json"],
    [f"{EVENTS}/00000.json", LOCK],
    [LOCK, f"{EVENTS}/00000.json", f"{EVENTS}/00000.json"],
    [LOCK, "ranking/other.json"],
), ids=("journal-row", "no-lock", "gap", "unsorted", "duplicate", "unknown"))
def test_the_parser_refuses_any_other_journal_less_manifest(members: list[str]) -> None:
    with pytest.raises(ValueError, match="w5_rank_evidence_manifest"):
        parse_manifest(_manifest(members))


class _Plan:
    mode, split_runtime = "synthetic", object()

    def identity(self) -> str:
        return PLAN


def _supervisor(tmp_path: Path, monkeypatch, guest):
    base = tmp_path.resolve()
    roots = supervisor.NativeStudyRoots(private(base / "rank-authority"), private(base / "grade-authority"),
                                        private(base / "attempt"))
    evidence = private(base / "rank-evidence")

    def run_role(launch, template, plan, **kwargs):
        return guest(roots)

    monkeypatch.setattr(supervisor, "MatchedLaunchPlan", _Plan)
    monkeypatch.setattr(supervisor, "_run_role", run_role)
    monkeypatch.setattr(supervisor, "run_separate_roles",
                        lambda *, bind_rank, start_and_close_rank, **_: start_and_close_rank(bind_rank()))
    kwargs = dict.fromkeys((
        "owned_runtime", "rank_template", "load_grade_template", "launch", "drive_rank", "exact_container_absent",
        "verify_worker_cleanup", "open_database_supervisor", "database_route", "catalog_identity",
        "verify_owned_database", "verify_observer", "observe_grade_database_sha256", "await_grade_authorization",
        "load_grade_plan", "reviewed_grade_owner"))
    kwargs |= {"runtime": SimpleNamespace(uid=os.getuid(), image="sha256:" + "e" * 64, phase="generated"),
               "roots": roots, "rank_plan": _Plan(), "rank_approval_sha256": PLAN, "reviewed_grade_source": "d" * 64}
    return roots, evidence, kwargs


@pytest.mark.parametrize("terminal", (False, True), ids=("no-terminal", "v2-terminal"))
def test_an_interrupted_guest_with_events_and_no_journal_is_copied_and_keeps_its_error(
        tmp_path: Path, monkeypatch, terminal: bool) -> None:
    error = ValueError("matched_input:w5_generated_rank_interrupted_mid_chain")

    def guest(roots):
        write_event_chain(private(roots.attempt / "ranking"), 3)
        if terminal:
            write_private(roots.rank_authority / f"terminal-{PLAN}.json", terminal_bytes(PLAN, None, schema=TERMINAL_V2))
        raise error

    roots, evidence_root, kwargs = _supervisor(tmp_path, monkeypatch, guest)
    with pytest.raises(ValueError) as raised:
        supervisor.run_native_supervisor(**kwargs, evidence_root=evidence_root)
    assert raised.value is error and not getattr(error, "__notes__", None)
    evidence = read_rank_evidence(evidence_root, expected_identity=identity(evidence_root))
    assert evidence is not None and evidence.journal_sha256 is None
    assert [path for path, _ in evidence.members] == [LOCK, *(f"{EVENTS}/{index:05d}.json" for index in range(3)),
                                                      *([TERMINAL] if terminal else [])]
    assert describe_rank_evidence(evidence_root, expected_identity=identity(evidence_root)).endswith(
        evidence.manifest_sha256)
    with pytest.raises(ValueError, match="w5_rank_evidence_journal_required"):
        require_persisted_journal(evidence_root, expected_identity=identity(evidence_root), plan_sha256=PLAN)
